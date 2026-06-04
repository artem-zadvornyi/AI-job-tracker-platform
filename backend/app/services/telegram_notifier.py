"""Telegram job alert message formatting and delivery."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from urllib.parse import urlparse

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.core.config import settings
from app.schemas.job import JobSearchResult
from app.services.telegram_alert_formatter import (
    MAX_JOBS_INSTANT,
    format_digest_html,
    format_instant_summary_html,
    format_job_detail_html,
)

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


@dataclass(frozen=True)
class AlertBatchSendResult:
    """Outcome of a Telegram alert delivery batch."""

    summary_sent: bool = False
    jobs_selected: int = 0
    detail_sent: int = 0
    detail_failed: int = 0
    successful_urls: list[str] = field(default_factory=list)

    @property
    def jobs_sent(self) -> int:
        return self.detail_sent

    @property
    def jobs_failed(self) -> int:
        return self.detail_failed


def resolve_app_public_url() -> str | None:
    """Return configured public app URL, or None when unset."""
    raw = settings.APP_PUBLIC_URL.strip()
    if not raw:
        return None
    return raw.rstrip("/")


def is_telegram_safe_public_url(url: str) -> bool:
    """
    Telegram inline URL buttons require a public HTTP(S) URL.
    localhost and non-HTTPS app URLs are rejected by the Bot API.
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False

    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host in _LOCAL_HOSTS:
        return False
    if host.endswith(".local"):
        return False

    return parsed.scheme == "https"


def can_use_app_inline_buttons() -> bool:
    app_url = resolve_app_public_url()
    return app_url is not None and is_telegram_safe_public_url(app_url)


def build_job_action_keyboard(
    job: JobSearchResult,
    *,
    action_id: int | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    if action_id is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Save",
                    callback_data=f"tg_save:{action_id}",
                ),
                InlineKeyboardButton(
                    text="Dismiss",
                    callback_data=f"tg_dismiss:{action_id}",
                ),
            ]
        )

    app_base = resolve_app_public_url()
    if app_base is not None and is_telegram_safe_public_url(app_base):
        rows.append(
            [
                InlineKeyboardButton(text="Open Job", url=job.url),
                InlineKeyboardButton(text="Open in App", url=f"{app_base}/applications"),
            ]
        )
    else:
        rows.append([InlineKeyboardButton(text="Open Job", url=job.url)])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_job_keyboard(job: JobSearchResult) -> InlineKeyboardMarkup | None:
    app_base = resolve_app_public_url()
    if app_base is None or not is_telegram_safe_public_url(app_base):
        return None

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Open Job", url=job.url),
                InlineKeyboardButton(text="Open in App", url=f"{app_base}/applications"),
            ],
        ]
    )


async def _send_html_message(
    *,
    chat_id: str,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        logger.warning("Telegram bot token missing; skipping alert delivery")
        return False

    try:
        from aiogram import Bot
        from aiogram.enums import ParseMode

        bot = Bot(token=token)
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                disable_web_page_preview=False,
            )
            return True
        finally:
            await bot.session.close()
    except Exception:
        logger.exception("Failed to send Telegram alert to chat_id=%s", chat_id)
        return False


async def send_job_alert_message(
    *,
    chat_id: str,
    job: JobSearchResult,
    alert_name: str,
    relevance_by_url: dict[str, int] | None = None,
    action_id: int | None = None,
) -> bool:
    if not settings.TELEGRAM_BOT_TOKEN.strip():
        logger.warning("Telegram bot token missing; skipping alert delivery")
        return False

    text = format_job_detail_html(
        job,
        alert_name=alert_name,
        relevance_by_url=relevance_by_url,
    )
    keyboard = build_job_action_keyboard(job, action_id=action_id)
    return await _send_html_message(
        chat_id=chat_id,
        text=text,
        reply_markup=keyboard,
    )


async def send_alert_batch(
    *,
    chat_id: str,
    alert_name: str,
    jobs: list[JobSearchResult],
    relevance_by_url: dict[str, int] | None,
    delivery_mode: str,
    action_ids: dict[str, int] | None = None,
) -> AlertBatchSendResult:
    """Send consolidated instant or digest delivery with per-job delivery tracking."""
    if not jobs:
        return AlertBatchSendResult()

    action_ids = action_ids or {}

    if delivery_mode == "digest":
        text = format_digest_html(
            jobs,
            alert_name=alert_name,
            relevance_by_url=relevance_by_url,
        )
        digest_ok = await _send_html_message(chat_id=chat_id, text=text)
        return AlertBatchSendResult(
            summary_sent=digest_ok,
            jobs_selected=len(jobs),
            detail_sent=len(jobs) if digest_ok else 0,
            detail_failed=0 if digest_ok else len(jobs),
            successful_urls=[job.url.strip() for job in jobs] if digest_ok else [],
        )

    detail_jobs = jobs[:MAX_JOBS_INSTANT]
    summary = format_instant_summary_html(
        detail_jobs,
        alert_name=alert_name,
        relevance_by_url=relevance_by_url,
    )
    summary_sent = await _send_html_message(chat_id=chat_id, text=summary)

    successful_urls: list[str] = []
    failed = 0

    for job in detail_jobs:
        action_id = action_ids.get(job.url.strip())
        ok = await send_job_alert_message(
            chat_id=chat_id,
            job=job,
            alert_name=alert_name,
            relevance_by_url=relevance_by_url,
            action_id=action_id,
        )
        if ok:
            successful_urls.append(job.url.strip())
        else:
            failed += 1

    return AlertBatchSendResult(
        summary_sent=summary_sent,
        jobs_selected=len(detail_jobs),
        detail_sent=len(successful_urls),
        detail_failed=failed,
        successful_urls=successful_urls,
    )


def send_alert_batch_sync(
    *,
    chat_id: str,
    alert_name: str,
    jobs: list[JobSearchResult],
    relevance_by_url: dict[str, int] | None,
    delivery_mode: str,
    action_ids: dict[str, int] | None = None,
) -> AlertBatchSendResult:
    import concurrent.futures

    def _run() -> AlertBatchSendResult:
        return asyncio.run(
            send_alert_batch(
                chat_id=chat_id,
                alert_name=alert_name,
                jobs=jobs,
                relevance_by_url=relevance_by_url,
                delivery_mode=delivery_mode,
                action_ids=action_ids,
            )
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_run).result(timeout=120)


def send_job_alert_message_sync(
    *,
    chat_id: str,
    job: JobSearchResult,
    alert_name: str,
    relevance_by_url: dict[str, int] | None = None,
    action_id: int | None = None,
) -> bool:
    """Send a single detailed job message from sync contexts."""
    import concurrent.futures

    def _run() -> bool:
        return asyncio.run(
            send_job_alert_message(
                chat_id=chat_id,
                job=job,
                alert_name=alert_name,
                relevance_by_url=relevance_by_url,
                action_id=action_id,
            )
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_run).result(timeout=30)
