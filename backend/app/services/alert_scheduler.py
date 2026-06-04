"""Periodic job alert processing."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import SessionLocal
from app.models.alert import JobAlert, SentJobNotification
from app.schemas.alert import AlertRunNowResponse
from app.schemas.job import JobSearchResult
from app.services import (
    alert_service,
    auto_save_service,
    job_exclusion_service,
    job_match_service,
    job_search_service,
    telegram_notifier,
    telegram_service,
)
from app.services.job_normalization import normalize_job_url
from app.services import telegram_alert_action_service
from app.services.alert_match_filter import (
    alert_min_fit_score,
    filter_jobs_by_min_fit_score,
    job_fit_score,
)
from app.services.alert_service import alert_keywords, alert_sources
from app.services.telegram_alert_formatter import (
    MAX_JOBS_DIGEST,
    MAX_JOBS_INSTANT,
    fit_score,
)
from app.services.telegram_notifier import AlertBatchSendResult

logger = logging.getLogger(__name__)

_scheduler = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_url(url: str) -> str:
    return normalize_job_url(url)


def _parse_digest_hour(value: str) -> int:
    return int(value.split(":")[0])


def _sent_urls(db: Session, user_id: int, alert_id: int) -> set[str]:
    rows = (
        db.query(SentJobNotification.job_url)
        .filter(
            SentJobNotification.user_id == user_id,
            SentJobNotification.alert_id == alert_id,
        )
        .all()
    )
    return {_normalize_url(row[0]) for row in rows}


def _record_sent(
    db: Session,
    *,
    user_id: int,
    alert_id: int,
    job: JobSearchResult,
) -> bool:
    existing = (
        db.query(SentJobNotification)
        .filter(
            SentJobNotification.user_id == user_id,
            SentJobNotification.alert_id == alert_id,
            SentJobNotification.job_url == job.url,
        )
        .first()
    )
    if existing is not None:
        return False

    db.add(
        SentJobNotification(
            user_id=user_id,
            alert_id=alert_id,
            job_url=job.url,
            job_title=job.title,
            company=job.company,
        )
    )
    db.commit()
    return True


def _search_for_alert(
    db: Session,
    alert: JobAlert,
) -> tuple[list[JobSearchResult], dict[str, int]]:
    keywords = alert_keywords(alert)
    sources = alert_sources(alert)
    keywords_param = "|".join(keywords)

    try:
        response = job_search_service.search_jobs(
            keywords=keywords_param,
            search_mode=alert.search_mode,  # type: ignore[arg-type]
            seniority=alert.seniority,  # type: ignore[arg-type]
            min_salary=alert.min_salary,
            salary_currency=alert.salary_currency,  # type: ignore[arg-type]
            salary_period=alert.salary_period,  # type: ignore[arg-type]
            include_unknown_salary=alert.include_unknown_salary,
            sources=",".join(sources) if sources else None,
            source_preset="all",
        )
        relevance = response.relevance_by_url or {}
        enriched = job_match_service.attach_resume_matches(
            db,
            alert.user_id,
            response.results,
            relevance,
        )
        return enriched, relevance
    except Exception:
        logger.exception("Alert search failed for alert_id=%s", alert.id)
        return [], {}


def _collect_fresh_jobs(
    jobs: list[JobSearchResult],
    already_sent: set[str],
    *,
    relevance_by_url: dict[str, int],
) -> list[JobSearchResult]:
    fresh: list[JobSearchResult] = []
    for job in jobs:
        if _normalize_url(job.url) in already_sent:
            continue
        fresh.append(job)

    def _sort_key(item: JobSearchResult) -> tuple[int, int]:
        rank = item.country_rank if item.country_rank is not None else 9
        fit = job_fit_score(item, relevance_by_url) + (item.country_score_bonus or 0)
        return (rank, -fit)

    fresh.sort(key=_sort_key)
    return fresh


def _select_jobs_for_delivery(
    jobs: list[JobSearchResult],
    already_sent: set[str],
    *,
    min_fit_score: int,
    limit: int,
    relevance_by_url: dict[str, int],
) -> tuple[list[JobSearchResult], int, bool]:
    fresh = _collect_fresh_jobs(jobs, already_sent, relevance_by_url=relevance_by_url)
    matched = filter_jobs_by_min_fit_score(
        fresh,
        min_fit_score,
        relevance_by_url=relevance_by_url,
    )
    return matched[:limit], len(matched), bool(fresh)


def _digest_is_due(alert: JobAlert) -> bool:
    if getattr(alert, "delivery_mode", "instant") != "digest":
        return False

    now = _utcnow()
    target_hour = _parse_digest_hour(getattr(alert, "digest_hour", "08:00") or "08:00")
    if now.hour != target_hour:
        return False

    last_digest = getattr(alert, "last_digest_at", None)
    if last_digest is None:
        return True
    if last_digest.tzinfo is None:
        last_digest = last_digest.replace(tzinfo=timezone.utc)
    return last_digest.date() < now.date() or last_digest.hour != target_hour


def _alert_is_due(alert: JobAlert, *, force: bool = False) -> bool:
    if not alert.is_active:
        return False
    if force:
        return True

    delivery_mode = getattr(alert, "delivery_mode", "instant") or "instant"
    if delivery_mode == "digest":
        return _digest_is_due(alert)

    if alert.last_run_at is None:
        return True
    last_run = alert.last_run_at
    if last_run.tzinfo is None:
        last_run = last_run.replace(tzinfo=timezone.utc)
    return _utcnow() >= last_run + timedelta(minutes=alert.frequency_minutes)


def _jobs_by_url(jobs: list[JobSearchResult]) -> dict[str, JobSearchResult]:
    return {job.url.strip(): job for job in jobs}


def _finalize_delivery(
    db: Session,
    *,
    alert: JobAlert,
    jobs_to_send: list[JobSearchResult],
    send_result: AlertBatchSendResult,
    relevance_by_url: dict[str, int],
    jobs_found: int,
    jobs_after_match_filter: int,
    delivery_mode: str,
) -> AlertRunNowResponse:
    by_url = _jobs_by_url(jobs_to_send)
    auto_saved_count = 0

    for url in send_result.successful_urls:
        job = by_url.get(url.strip())
        if job is None:
            continue
        if _record_sent(db, user_id=alert.user_id, alert_id=alert.id, job=job):
            saved = auto_save_service.maybe_auto_save_from_alert(
                db,
                user_id=alert.user_id,
                alert=alert,
                job=job,
                relevance_by_url=relevance_by_url,
            )
            if saved is not None:
                auto_saved_count += 1

    alert_service.mark_alert_run(
        db,
        alert,
        digest=delivery_mode == "digest",
        jobs_found=jobs_found,
        jobs_sent=send_result.jobs_sent,
        auto_saved=auto_saved_count,
        error=(
            f"{send_result.jobs_failed} Telegram delivery failure(s)"
            if send_result.jobs_failed
            else None
        ),
    )

    selected = send_result.jobs_selected
    sent = send_result.jobs_sent
    failed = send_result.jobs_failed
    after_filter = jobs_after_match_filter

    if sent == 0 and selected > 0:
        message = (
            f"Found {jobs_found}, passed match filter {after_filter}, "
            f"sent 0 (delivery failed)."
        )
    elif selected == 0 and after_filter == 0 and jobs_found > 0:
        message = (
            f"Found {jobs_found} jobs, but 0 passed your minimum match score."
        )
    elif selected == 0:
        message = f"Found {jobs_found}, passed match filter {after_filter}, sent 0."
    else:
        message = (
            f"Found {jobs_found}, passed match filter {after_filter}, sent {sent}."
        )
        if failed:
            message += f" {failed} failed."

    return AlertRunNowResponse(
        alert_id=alert.id,
        jobs_found=jobs_found,
        jobs_after_match_filter=after_filter,
        jobs_selected=selected,
        jobs_sent=sent,
        jobs_failed=failed,
        message=message,
    )


def process_alert(db: Session, alert: JobAlert, *, force: bool = False) -> AlertRunNowResponse:
    if not _alert_is_due(alert, force=force):
        return AlertRunNowResponse(
            alert_id=alert.id,
            jobs_sent=0,
            jobs_found=0,
            jobs_after_match_filter=0,
            jobs_selected=0,
            jobs_failed=0,
            message="Alert is not due yet.",
        )

    connection = telegram_service.get_verified_connection(db, alert.user_id)
    if connection is None or not connection.telegram_chat_id:
        alert_service.mark_alert_run(
            db,
            alert,
            jobs_found=0,
            jobs_sent=0,
            error="Telegram not connected",
        )
        return AlertRunNowResponse(
            alert_id=alert.id,
            jobs_sent=0,
            jobs_found=0,
            jobs_after_match_filter=0,
            jobs_selected=0,
            jobs_failed=0,
            message="Telegram is not connected or notifications are disabled.",
        )

    results, relevance_by_url = _search_for_alert(db, alert)
    exclusion = job_exclusion_service.load_exclusion_context(db, alert.user_id)
    results = job_exclusion_service.filter_job_results(
        results,
        exclusion,
        show_saved=False,
    )
    already_sent = _sent_urls(db, alert.user_id, alert.id)
    jobs_found = len(results)

    delivery_mode = getattr(alert, "delivery_mode", "instant") or "instant"
    job_limit = MAX_JOBS_DIGEST if delivery_mode == "digest" else MAX_JOBS_INSTANT
    min_score = alert_min_fit_score(alert)
    new_jobs, jobs_after_match_filter, has_fresh_unsent = _select_jobs_for_delivery(
        results,
        already_sent,
        min_fit_score=min_score,
        limit=job_limit,
        relevance_by_url=relevance_by_url,
    )

    if jobs_after_match_filter == 0:
        alert_service.mark_alert_run(
            db,
            alert,
            digest=delivery_mode == "digest",
            jobs_found=jobs_found,
            jobs_sent=0,
            auto_saved=0,
        )
        if not has_fresh_unsent:
            message = "No new jobs to send."
        else:
            message = (
                f"Found {jobs_found} jobs, but 0 passed your minimum match score."
            )
        return AlertRunNowResponse(
            alert_id=alert.id,
            jobs_sent=0,
            jobs_found=jobs_found,
            jobs_after_match_filter=0,
            jobs_selected=0,
            jobs_failed=0,
            message=message,
        )

    action_ids = telegram_alert_action_service.create_pending_actions(
        db,
        user_id=alert.user_id,
        alert_id=alert.id,
        jobs=new_jobs,
    )

    send_result = telegram_notifier.send_alert_batch_sync(
        chat_id=connection.telegram_chat_id,
        alert_name=alert.name,
        jobs=new_jobs,
        relevance_by_url=relevance_by_url,
        delivery_mode=delivery_mode,
        action_ids=action_ids,
    )

    return _finalize_delivery(
        db,
        alert=alert,
        jobs_to_send=new_jobs,
        send_result=send_result,
        relevance_by_url=relevance_by_url,
        jobs_found=jobs_found,
        jobs_after_match_filter=jobs_after_match_filter,
        delivery_mode=delivery_mode,
    )


def run_pending_alerts(db: Session) -> None:
    if not settings.ALERTS_ENABLED:
        return

    alerts = db.query(JobAlert).filter(JobAlert.is_active.is_(True)).all()
    for alert in alerts:
        try:
            if _alert_is_due(alert):
                process_alert(db, alert)
        except Exception:
            logger.exception("Failed processing alert_id=%s", alert.id)


def _scheduler_tick() -> None:
    db = SessionLocal()
    try:
        run_pending_alerts(db)
    except Exception:
        logger.exception("Alert scheduler tick failed")
    finally:
        db.close()


def start_scheduler():
    global _scheduler
    if not settings.ALERTS_ENABLED:
        logger.info("Job alerts scheduler disabled (ALERTS_ENABLED=false)")
        return None

    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _scheduler_tick,
        "interval",
        minutes=settings.ALERT_CHECK_INTERVAL_MINUTES,
        id="job_alerts",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info(
        "Job alerts scheduler started (every %s minutes)",
        settings.ALERT_CHECK_INTERVAL_MINUTES,
    )
    return scheduler


def stop_scheduler(scheduler) -> None:
    global _scheduler
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    _scheduler = None
