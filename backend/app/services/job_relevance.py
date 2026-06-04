"""
Strict keyword and role relevance scoring for job search.

Relevance is evaluated before resume AI matching. Jobs below the threshold
are excluded entirely regardless of resume match potential.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from app.services.job_providers.base import NormalizedJob

MIN_RELEVANCE_THRESHOLD = 45

# Weights for final score
WEIGHT_KEYWORD = 0.45
WEIGHT_ROLE = 0.35
WEIGHT_TECH = 0.20


class QueryIntent(str, Enum):
    PYTHON_BACKEND = "python_backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    MOBILE = "mobile"
    DEVOPS = "devops"
    DATA_ML = "data_ml"
    GENERAL = "general"


# Hard-exclude if any of these appear in the job title (all intents).
GLOBAL_EXCLUDED_TITLE_TERMS: tuple[str, ...] = (
    "sales",
    "marketing",
    "customer support",
    "customer service",
    "writer",
    "copywriter",
    "recruiter",
    "recruitment",
    "video editor",
    "lead generation",
    "lead generator",
    "business development",
    "account executive",
    "revenue operations",
    "graphic designer",
    "ux designer",
    "ui designer",
    "product manager",
    "product owner",
    "scrum master",
)

# Penalize heavily in title (may still pass if keyword alignment is very strong).
NEGATIVE_TITLE_PENALTIES: tuple[tuple[str, int], ...] = (
    ("ios", 50),
    ("android", 50),
    ("swift", 45),
    ("kotlin", 45),
    ("react native", 45),
    ("flutter", 45),
    ("mobile developer", 40),
    ("mobile engineer", 40),
    ("devops", 45),
    ("sre", 45),
    ("site reliability", 45),
    ("data analyst", 40),
    ("business analyst", 35),
    ("designer", 35),
    ("electrician", 50),
    ("teacher", 40),
    ("docente", 40),
    ("visualiser", 40),
    ("cgi ", 40),
)

INTENT_EXCLUDED_TITLE_TERMS: dict[QueryIntent, tuple[str, ...]] = {
    QueryIntent.PYTHON_BACKEND: (
        "ios",
        "android",
        "swift",
        "kotlin",
        "react native",
        "flutter",
        "mobile developer",
        "mobile engineer",
        "devops",
        "sre",
        "site reliability",
        "data analyst",
        "ux designer",
        "ui designer",
        "product manager",
    ),
    QueryIntent.FRONTEND: (
        "devops",
        "sre",
        "python backend",
        "django developer",
        "fastapi developer",
        "ios",
        "android",
        "swift",
        "kotlin",
        "flutter",
        "data analyst",
        "product manager",
    ),
    QueryIntent.FULLSTACK: (
        "ios",
        "android",
        "swift",
        "kotlin",
        "flutter",
        "devops",
        "sre",
        "data analyst",
        "product manager",
        "sales",
        "marketing",
    ),
    QueryIntent.MOBILE: (
        "python backend",
        "django",
        "fastapi",
        "devops",
        "data analyst",
    ),
    QueryIntent.DEVOPS: (
        "frontend developer",
        "react developer",
        "ios",
        "android",
        "product manager",
        "sales",
    ),
    QueryIntent.DATA_ML: (
        "frontend developer",
        "ios",
        "android",
        "devops",
        "sales",
        "marketing",
    ),
    QueryIntent.GENERAL: (),
}

INTENT_STRONG_TITLE_TERMS: dict[QueryIntent, tuple[str, ...]] = {
    QueryIntent.PYTHON_BACKEND: (
        "python",
        "backend",
        "back-end",
        "software engineer",
        "software developer",
        "fastapi",
        "django",
        "flask",
        "api engineer",
        "server engineer",
    ),
    QueryIntent.FRONTEND: (
        "frontend",
        "front-end",
        "front end",
        "react",
        "next.js",
        "nextjs",
        "vue",
        "angular",
        "typescript",
        "javascript",
        "ui engineer",
        "web developer",
    ),
    QueryIntent.FULLSTACK: (
        "fullstack",
        "full stack",
        "full-stack",
        "software engineer",
        "software developer",
    ),
    QueryIntent.MOBILE: (
        "ios",
        "android",
        "mobile",
        "swift",
        "kotlin",
        "react native",
        "flutter",
    ),
    QueryIntent.DEVOPS: (
        "devops",
        "sre",
        "site reliability",
        "platform engineer",
        "infrastructure",
        "cloud engineer",
    ),
    QueryIntent.DATA_ML: (
        "data scientist",
        "machine learning",
        "ml engineer",
        "ai engineer",
        "data engineer",
    ),
    QueryIntent.GENERAL: (
        "software engineer",
        "software developer",
        "developer",
        "engineer",
    ),
}

INTENT_TECH_TERMS: dict[QueryIntent, tuple[str, ...]] = {
    QueryIntent.PYTHON_BACKEND: (
        "python",
        "django",
        "fastapi",
        "flask",
        "postgresql",
        "postgres",
        "sqlalchemy",
        "celery",
        "rest api",
        "graphql",
        "backend",
    ),
    QueryIntent.FRONTEND: (
        "react",
        "next.js",
        "nextjs",
        "typescript",
        "javascript",
        "tailwind",
        "css",
        "html",
        "vue",
        "angular",
        "frontend",
    ),
    QueryIntent.FULLSTACK: (
        "react",
        "node",
        "typescript",
        "python",
        "django",
        "fastapi",
        "postgresql",
        "next.js",
        "fullstack",
    ),
    QueryIntent.MOBILE: (
        "swift",
        "kotlin",
        "ios",
        "android",
        "flutter",
        "react native",
    ),
    QueryIntent.DEVOPS: (
        "kubernetes",
        "docker",
        "terraform",
        "aws",
        "gcp",
        "azure",
        "ci/cd",
        "linux",
    ),
    QueryIntent.DATA_ML: (
        "python",
        "pytorch",
        "tensorflow",
        "pandas",
        "numpy",
        "machine learning",
        "nlp",
    ),
    QueryIntent.GENERAL: (
        "python",
        "javascript",
        "typescript",
        "api",
        "backend",
        "frontend",
    ),
}

FALLBACK_KEYWORDS: dict[QueryIntent, tuple[str, ...]] = {
    QueryIntent.PYTHON_BACKEND: ("Python", "Backend", "Django", "FastAPI", "Flask"),
    QueryIntent.FRONTEND: ("React", "Frontend", "Next.js", "TypeScript"),
    QueryIntent.FULLSTACK: ("Fullstack", "Full stack", "React", "Node"),
    QueryIntent.MOBILE: ("iOS", "Android", "Mobile"),
    QueryIntent.DEVOPS: ("DevOps", "SRE", "Platform Engineer"),
    QueryIntent.DATA_ML: ("Data Engineer", "Machine Learning", "ML Engineer"),
    QueryIntent.GENERAL: ("Software Engineer", "Developer"),
}

PRIMARY_TECH_TOKENS = frozenset(
    {
        "python",
        "django",
        "fastapi",
        "flask",
        "react",
        "nextjs",
        "next",
        "vue",
        "angular",
        "typescript",
        "javascript",
        "node",
        "ios",
        "android",
        "swift",
        "kotlin",
        "flutter",
        "devops",
        "kubernetes",
        "backend",
        "frontend",
        "fullstack",
    }
)

GENERIC_WEAK_TERMS = frozenset(
    {
        "api",
        "backend",
        "server",
        "cloud",
        "software",
        "engineering",
        "developer",
        "engineer",
    }
)

PYTHON_STACK_SIGNALS: tuple[str, ...] = (
    "python",
    "django",
    "fastapi",
    "flask",
)

PYTHON_BACKEND_SIGNALS: tuple[str, ...] = (
    *PYTHON_STACK_SIGNALS,
    "backend",
    "back-end",
    "api",
    "server",
)

FRONTEND_ONLY_TITLE_TERMS: tuple[str, ...] = (
    "frontend engineer",
    "frontend developer",
    "front-end engineer",
    "front-end developer",
    "front end engineer",
    "front end developer",
    "ui engineer",
    "react developer",
    "vue developer",
    "angular developer",
    "next.js developer",
    "nextjs developer",
)

PREFERRED_PYTHON_TITLE_TERMS: tuple[str, ...] = (
    "python",
    "backend",
    "django",
    "fastapi",
    "flask",
    "software engineer",
    "software developer",
)

NON_DEVELOPER_TITLE_WORDS: tuple[str, ...] = (
    "trainer",
    "tutor",
    "teacher",
    "instructor",
    "annotator",
    "evaluator",
)

NON_DEVELOPER_PHRASES: tuple[str, ...] = (
    "ai trainer",
    "freelance trainer",
    "training project",
    "data annotation",
    "data annotator",
    "labeling",
    "labeler",
    "3d modeling",
    "3d modelling",
    "3d modeler",
    "video editor",
    "video producer",
    "creative director",
    "content creator",
)

KEYWORD_ALLOWS_NON_DEV_ROLES: tuple[str, ...] = (
    "trainer",
    "tutor",
    "teacher",
    "instructor",
    "annotation",
    "annotator",
    "labeling",
    "labeler",
    "evaluator",
    "3d",
    "modeling",
    "modelling",
    "video",
    "creative",
)

DEVELOPER_SEARCH_INTENTS: frozenset[QueryIntent] = frozenset(
    {
        QueryIntent.PYTHON_BACKEND,
        QueryIntent.FRONTEND,
        QueryIntent.FULLSTACK,
        QueryIntent.GENERAL,
        QueryIntent.MOBILE,
        QueryIntent.DEVOPS,
        QueryIntent.DATA_ML,
    }
)


@dataclass(frozen=True)
class RelevanceAssessment:
    keyword_relevance_score: int
    role_relevance_score: int
    tech_relevance_score: int
    final_relevance_score: int
    relevance_reason: str | None
    excluded_reason: str | None
    passes_gate: bool
    matched_keyword: str | None = None


def detect_query_intent(keyword: str) -> QueryIntent:
    """Infer search intent from the user's keyword phrase."""
    text = f" {keyword.lower().strip()} "

    if any(
        term in text
        for term in (
            " fullstack",
            " full stack",
            " full-stack",
        )
    ):
        return QueryIntent.FULLSTACK

    if any(
        term in text
        for term in (
            " frontend",
            " front-end",
            " front end",
            " react",
            " next.js",
            " nextjs",
            " vue",
            " angular",
            " ui engineer",
        )
    ):
        return QueryIntent.FRONTEND

    if any(
        term in text
        for term in (
            " ios",
            " android",
            " mobile",
            " swift",
            " kotlin",
            " flutter",
            " react native",
        )
    ):
        return QueryIntent.MOBILE

    if any(
        term in text
        for term in (
            " devops",
            " sre",
            " site reliability",
            " platform engineer",
        )
    ):
        return QueryIntent.DEVOPS

    if any(
        term in text
        for term in (
            " data scientist",
            " data engineer",
            " machine learning",
            " ml engineer",
            " ai engineer",
        )
    ):
        return QueryIntent.DATA_ML

    if any(
        term in text
        for term in (
            " python",
            " django",
            " fastapi",
            " flask",
            " backend",
        )
    ):
        return QueryIntent.PYTHON_BACKEND

    return QueryIntent.GENERAL


def get_fallback_keywords(keyword: str, intent: QueryIntent) -> list[str]:
    """Intent-safe fallback terms — never broaden to unrelated generic roles."""
    base = keyword.strip()
    options = list(FALLBACK_KEYWORDS.get(intent, FALLBACK_KEYWORDS[QueryIntent.GENERAL]))
    result: list[str] = []
    seen: set[str] = set()
    for term in [base, *options]:
        key = term.lower().strip()
        if key and key not in seen:
            seen.add(key)
            result.append(term)
    return result


def _tokenize(text: str) -> list[str]:
    return [token for token in re.split(r"\W+", text.lower()) if len(token) > 2]


def _padded(text: str) -> str:
    return f" {text.lower()} "


def _contains_phrase(text: str, phrase: str) -> bool:
    return phrase.lower() in _padded(text)


def _contains_any(text: str, terms: Iterable[str]) -> bool:
    padded = _padded(text)
    return any(term.lower() in padded for term in terms)


def _contains_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text, flags=re.IGNORECASE) is not None


def _job_title(job: NormalizedJob) -> str:
    return job.title.lower()


def _job_body(job: NormalizedJob) -> str:
    return f"{job.description} {' '.join(job.tags)}".lower()


def _check_global_excluded(title: str) -> str | None:
    for term in GLOBAL_EXCLUDED_TITLE_TERMS:
        if _contains_phrase(title, term):
            return f"excluded role: {term}"
    return None


def _check_intent_excluded(title: str, intent: QueryIntent) -> str | None:
    for term in INTENT_EXCLUDED_TITLE_TERMS.get(intent, ()):
        if _contains_phrase(title, term):
            return f"conflicts with {intent.value}: {term}"
    return None


def _keyword_allows_non_dev_roles(keyword: str) -> bool:
    text = _padded(keyword.lower())
    return any(term in text for term in KEYWORD_ALLOWS_NON_DEV_ROLES)


def _has_python_stack_signal(text: str) -> bool:
    return _contains_any(text, PYTHON_STACK_SIGNALS)


def _has_python_backend_signal(text: str) -> bool:
    """Broader stack/context match (used for frontend-only exceptions)."""
    return _contains_any(text, PYTHON_BACKEND_SIGNALS)


def _meets_python_developer_bar(job: NormalizedJob) -> bool:
    """Minimum bar for python/backend developer searches."""
    title = _job_title(job)
    body = _job_body(job)
    combined = f"{title} {body}"
    if _has_python_stack_signal(combined):
        return True
    if _contains_phrase(title, "software engineer") and _has_python_stack_signal(body):
        return True
    if _contains_phrase(title, "software developer") and _has_python_stack_signal(body):
        return True
    return False


def _is_frontend_only_title(title: str) -> bool:
    if _contains_any(title, FRONTEND_ONLY_TITLE_TERMS):
        return True
    if _contains_phrase(title, "frontend") and (
        _contains_phrase(title, "engineer") or _contains_phrase(title, "developer")
    ):
        return True
    return False


def _check_frontend_only_exclusion(
    job: NormalizedJob,
    intent: QueryIntent,
) -> str | None:
    """Exclude frontend-only roles for python/backend searches unless stack overlap exists."""
    if intent != QueryIntent.PYTHON_BACKEND:
        return None

    title = _job_title(job)
    combined = f"{title} {_job_body(job)}"
    if not _is_frontend_only_title(title):
        return None
    if _has_python_backend_signal(combined):
        return None
    return "frontend-only role without python/backend signals"


def _check_fullstack_python_exclusion(
    job: NormalizedJob,
    intent: QueryIntent,
) -> str | None:
    """Full-stack listings for a Python search must mention Python/backend stack."""
    if intent != QueryIntent.PYTHON_BACKEND:
        return None

    title = _job_title(job)
    combined = f"{title} {_job_body(job)}"
    is_fullstack_title = any(
        term in title for term in ("fullstack", "full stack", "full-stack")
    )
    if not is_fullstack_title:
        return None
    if _has_python_stack_signal(combined):
        return None
    return "fullstack role without python/backend signals"


def _check_non_developer_role(
    job: NormalizedJob,
    keyword: str,
    intent: QueryIntent,
) -> str | None:
    if intent not in DEVELOPER_SEARCH_INTENTS:
        return None
    if _keyword_allows_non_dev_roles(keyword):
        return None

    title = _job_title(job)
    body = _job_body(job)
    haystack = f"{title} {body}"

    for word in NON_DEVELOPER_TITLE_WORDS:
        if _contains_word(title, word):
            return f"non-developer role: {word}"

    for phrase in NON_DEVELOPER_PHRASES:
        if _contains_phrase(haystack, phrase):
            return f"non-developer role: {phrase}"

    return None


def _negative_title_penalty(title: str, intent: QueryIntent) -> int:
    """Apply penalties for mismatched role families (e.g. iOS for Python search)."""
    penalty = 0
    for term, amount in NEGATIVE_TITLE_PENALTIES:
        if _contains_phrase(title, term):
            # Mobile penalties don't apply when user searched for mobile roles.
            if intent == QueryIntent.MOBILE and term in {
                "ios",
                "android",
                "swift",
                "kotlin",
                "react native",
                "flutter",
                "mobile developer",
                "mobile engineer",
            }:
                continue
            penalty += amount
    return penalty


def _compute_keyword_relevance(
    job: NormalizedJob,
    keyword: str,
    intent: QueryIntent,
) -> tuple[int, list[str]]:
    title = _job_title(job)
    body = _job_body(job)
    keyword_lower = keyword.lower().strip()
    tokens = _tokenize(keyword)
    primary_tokens = [t for t in tokens if t in PRIMARY_TECH_TOKENS]
    secondary_tokens = [t for t in tokens if t not in PRIMARY_TECH_TOKENS]

    score = 0
    reasons: list[str] = []

    if keyword_lower and keyword_lower in title:
        score += 40
        reasons.append("title contains full keyword")

    strong_terms = INTENT_STRONG_TITLE_TERMS[intent]
    matched_strong = [term for term in strong_terms if term in title]
    if matched_strong:
        score += min(30, 12 + len(matched_strong) * 8)
        reasons.append(f"title aligned: {matched_strong[0]}")

    for token in primary_tokens:
        if token in title:
            score += 28
            reasons.append(f"title contains {token}")
        elif token in body:
            score += 10
            reasons.append(f"{token} in description/tags")

    for token in secondary_tokens:
        if token in title:
            score += 12
            reasons.append(f"title contains {token}")
        elif token in body and token in {"developer", "engineer"}:
            score += 4

    if intent == QueryIntent.PYTHON_BACKEND:
        for term in PREFERRED_PYTHON_TITLE_TERMS:
            if term in title:
                score += 8
                reasons.append(f"preferred title signal: {term}")

    # Python/backend intent: require primary tech signal for weak-only matches.
    if intent == QueryIntent.PYTHON_BACKEND:
        has_primary_in_title = any(t in title for t in primary_tokens) or _has_python_stack_signal(
            title
        )
        has_primary_in_body = any(t in body for t in primary_tokens) or _has_python_stack_signal(
            body
        )
        if not has_primary_in_title and not has_primary_in_body:
            generic_in_body = any(t in body for t in GENERIC_WEAK_TERMS)
            unrelated_title = not any(term in title for term in strong_terms)
            if generic_in_body and unrelated_title:
                return 0, ["generic backend/api wording only"]

        if not has_primary_in_title and has_primary_in_body:
            score = min(score, 22)
            reasons.append("weak: primary tech only in description")

    # Frontend intent: reject python-only backend titles without frontend signals.
    if intent == QueryIntent.FRONTEND:
        if any(
            t in title
            for t in ("react", "vue", "angular", "next", "nextjs", "typescript")
        ):
            score += 15
            reasons.append("frontend stack in title")

        frontend_in_title = any(
            t in title
            for t in (
                "frontend",
                "front-end",
                "front end",
                "react",
                "vue",
                "angular",
                "next",
                "ui",
                "web",
            )
        )
        python_only = any(t in title for t in ("python", "django", "fastapi")) and (
            not frontend_in_title
        )
        if python_only:
            return 0, ["python-only backend title for frontend search"]

    if score == 0 and not tokens:
        return 0, ["no keyword signal"]

    return min(score, 100), reasons


def _compute_role_relevance(
    job: NormalizedJob,
    intent: QueryIntent,
) -> tuple[int, list[str]]:
    title = _job_title(job)
    score = 40
    reasons: list[str] = []

    aligned = [term for term in INTENT_STRONG_TITLE_TERMS[intent] if term in title]
    if aligned:
        score += min(40, len(aligned) * 15)
        reasons.append(f"role match: {aligned[0]}")
    else:
        score -= 15
        reasons.append("title not aligned with intent")

    penalty = _negative_title_penalty(title, intent)
    if penalty:
        score -= penalty
        reasons.append(f"role penalty -{penalty}")

    if intent == QueryIntent.FULLSTACK:
        combined = f"{title} {_job_body(job)}"
        has_fe = any(
            t in title for t in ("react", "frontend", "vue", "angular", "next")
        )
        has_be = _has_python_stack_signal(combined) or any(
            t in title for t in ("backend", "node", "api")
        )
        if has_fe and has_be:
            score += 20
            reasons.append("fullstack title overlap")
        elif has_fe and not _has_python_stack_signal(combined):
            score -= 25
            reasons.append("frontend-heavy fullstack without python/backend")

    return max(0, min(score, 100)), reasons


def _compute_tech_relevance(
    job: NormalizedJob,
    intent: QueryIntent,
) -> tuple[int, list[str]]:
    haystack = f"{_job_title(job)} {_job_body(job)}"
    terms = INTENT_TECH_TERMS[intent]
    matched = [term for term in terms if term in haystack]
    if not matched:
        return 10, ["low tech overlap"]
    score = min(100, 20 + len(matched) * 12)
    return score, [f"tech: {matched[0]}"]


def assess_job_relevance(
    job: NormalizedJob,
    keyword: str,
    intent: QueryIntent | None = None,
) -> RelevanceAssessment:
    """Score a job and decide if it passes the strict relevance gate."""
    intent = intent or detect_query_intent(keyword)
    title = _job_title(job)

    excluded = _check_global_excluded(title)
    if excluded:
        return RelevanceAssessment(
            keyword_relevance_score=0,
            role_relevance_score=0,
            tech_relevance_score=0,
            final_relevance_score=0,
            relevance_reason=None,
            excluded_reason=excluded,
            passes_gate=False,
        )

    excluded = _check_intent_excluded(title, intent)
    if excluded:
        return RelevanceAssessment(
            keyword_relevance_score=0,
            role_relevance_score=0,
            tech_relevance_score=0,
            final_relevance_score=0,
            relevance_reason=None,
            excluded_reason=excluded,
            passes_gate=False,
        )

    for checker in (
        lambda: _check_non_developer_role(job, keyword, intent),
        lambda: _check_frontend_only_exclusion(job, intent),
        lambda: _check_fullstack_python_exclusion(job, intent),
    ):
        excluded = checker()
        if excluded:
            return RelevanceAssessment(
                keyword_relevance_score=0,
                role_relevance_score=0,
                tech_relevance_score=0,
                final_relevance_score=0,
                relevance_reason=None,
                excluded_reason=excluded,
                passes_gate=False,
            )

    kw_score, kw_reasons = _compute_keyword_relevance(job, keyword, intent)
    role_score, role_reasons = _compute_role_relevance(job, intent)
    tech_score, tech_reasons = _compute_tech_relevance(job, intent)

    final = int(
        kw_score * WEIGHT_KEYWORD
        + role_score * WEIGHT_ROLE
        + tech_score * WEIGHT_TECH
    )

    reasons = kw_reasons + role_reasons + tech_reasons
    excluded_reason: str | None = None

    # Hard secondary gates for high-precision intents.
    if intent == QueryIntent.PYTHON_BACKEND:
        combined = f"{title} {_job_body(job)}"
        if _is_frontend_only_title(title) and not _has_python_backend_signal(combined):
            excluded_reason = "frontend-only role without python/backend signals"
        elif not _meets_python_developer_bar(job):
            excluded_reason = "missing python stack signals"
        elif not _has_python_stack_signal(combined) and kw_score < 18:
            excluded_reason = "insufficient python/backend alignment"
        elif kw_score < 12 and role_score < 20:
            excluded_reason = "insufficient python/backend alignment"
        elif _contains_any(
            title,
            ("ios", "android", "swift", "kotlin", "flutter", "devops", "sre"),
        ):
            excluded_reason = "non-python role family in title"

    if intent == QueryIntent.FRONTEND and kw_score < 10 and role_score < 18:
        excluded_reason = "insufficient frontend alignment"

    if kw_score == 0 and role_score < 25:
        excluded_reason = excluded_reason or "no keyword or role alignment"

    if (
        intent == QueryIntent.PYTHON_BACKEND
        and excluded_reason is None
        and _meets_python_developer_bar(job)
        and final < MIN_RELEVANCE_THRESHOLD
    ):
        final = MIN_RELEVANCE_THRESHOLD

    passes = final >= MIN_RELEVANCE_THRESHOLD and excluded_reason is None

    return RelevanceAssessment(
        keyword_relevance_score=kw_score,
        role_relevance_score=role_score,
        tech_relevance_score=tech_score,
        final_relevance_score=final,
        relevance_reason="; ".join(reasons[:4]) if passes else None,
        excluded_reason=excluded_reason,
        passes_gate=passes,
    )
