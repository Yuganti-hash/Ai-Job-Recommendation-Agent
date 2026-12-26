"""Jooble India live job search service.

Official API reference: https://in.jooble.org/api/about
Endpoint pattern: POST https://in.jooble.org/api/{JOOBLE_API_KEY}

Security guarantees:
    - API key is read exclusively from backend settings and is NEVER logged,
      included in error messages, or returned in API responses.
    - Because Jooble authenticates via a key inside the URL path, outbound HTTP
      exception strings are NEVER surfaced verbatim to callers or logs.
    - Outbound application URLs (`link`) are validated strictly as http(s) URLs
      with a valid hostname and without embedded credentials.
    - Never fabricates job listings or application URLs.
"""

from __future__ import annotations

import hashlib
import html
import logging
import re
import threading
import time
from collections import OrderedDict
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.schemas.live_job import LiveJobItem, LiveJobsResponse

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")

_MAX_CACHE_ENTRIES = 128
_CACHE_LOCK = threading.Lock()
_RESPONSE_CACHE: OrderedDict[tuple[str, str, int, int], tuple[float, LiveJobsResponse]] = OrderedDict()

# Known non-Indian locations rejected explicitly to keep searches restricted to India.
_NON_INDIA_MARKERS: frozenset[str] = frozenset(
    {
        "united states",
        "usa",
        "u.s.",
        "u.s.a.",
        "new york",
        "san francisco",
        "seattle",
        "austin",
        "chicago",
        "boston",
        "los angeles",
        "california",
        "texas",
        "united kingdom",
        "uk",
        "london",
        "manchester",
        "canada",
        "toronto",
        "vancouver",
        "montreal",
        "germany",
        "berlin",
        "munich",
        "frankfurt",
        "france",
        "paris",
        "australia",
        "sydney",
        "melbourne",
        "singapore",
        "uae",
        "dubai",
        "abu dhabi",
        "ireland",
        "dublin",
        "netherlands",
        "amsterdam",
        "japan",
        "tokyo",
        "china",
        "beijing",
        "shanghai",
        "pakistan",
        "lahore",
        "karachi",
        "europe",
    }
)


class JoobleServiceError(Exception):
    """Base exception for Jooble integration errors (messages must never include secrets)."""


class JoobleNotConfiguredError(JoobleServiceError):
    """Raised when JOOBLE_API_KEY is missing or blank."""


class JoobleInvalidLocationError(JoobleServiceError):
    """Raised when a requested location is outside India."""


class JoobleRateLimitError(JoobleServiceError):
    """Raised when Jooble responds with HTTP 429 Too Many Requests."""


class JoobleTimeoutError(JoobleServiceError):
    """Raised when Jooble does not respond within the configured timeout."""


class JoobleProviderError(JoobleServiceError):
    """Raised when Jooble returns an HTTP error, network error, or malformed payload."""


def is_jooble_configured() -> bool:
    """Return True when a non-blank Jooble API key is configured."""
    return bool((settings.JOOBLE_API_KEY or "").strip())


def clear_jooble_cache() -> None:
    """Clear the in-memory Jooble response cache (used in tests or maintenance)."""
    with _CACHE_LOCK:
        _RESPONSE_CACHE.clear()


def normalize_indian_location(raw_location: Optional[str]) -> str:
    """Validate and normalize a location string for India-restricted searches."""
    if raw_location is None or not raw_location.strip():
        return "India"

    cleaned = _WHITESPACE_RE.sub(" ", raw_location.strip())
    lowered = cleaned.lower()

    if "india" in lowered:
        return cleaned

    for marker in _NON_INDIA_MARKERS:
        # Match whole word/phrase to avoid false positives (e.g., "uk" inside "lucknow").
        if re.search(rf"(?<![a-z]){re.escape(marker)}(?![a-z])", lowered):
            raise JoobleInvalidLocationError(
                "Live job search is restricted to locations in India. "
                "Please enter an Indian city, state, 'Remote India', or 'India'."
            )

    if lowered in {"remote", "work from home", "wfh", "anywhere"}:
        return "Remote, India"

    return f"{cleaned}, India"


def _strip_html(raw_text: Any, max_chars: int = 420) -> Optional[str]:
    """Convert HTML snippets from Jooble into safe, concise plain text."""
    if not isinstance(raw_text, str):
        return None
    unescaped = html.unescape(raw_text)
    stripped = _HTML_TAG_RE.sub(" ", unescaped)
    normalized = _WHITESPACE_RE.sub(" ", stripped).strip()
    if not normalized:
        return None
    if len(normalized) <= max_chars:
        return normalized
    return normalized[: max_chars - 3].rstrip() + "..."


def _clean_optional_str(value: Any) -> Optional[str]:
    """Return a trimmed non-empty string or None."""
    if not isinstance(value, str):
        return None
    cleaned = _WHITESPACE_RE.sub(" ", value.strip())
    return cleaned if cleaned else None


def validate_outbound_url(raw_url: Any) -> Optional[str]:
    """Validate an external job application URL strictly.

    Allows only http/https schemes with a valid hostname and no embedded credentials.
    Returns None if the URL is missing or unsafe.
    """
    if not isinstance(raw_url, str):
        return None
    candidate = raw_url.strip()
    if not candidate:
        return None
    try:
        parsed = urlparse(candidate)
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"}:
        return None
    if not parsed.netloc or not parsed.hostname:
        return None
    if parsed.username or parsed.password:
        return None
    return candidate


def _sanitize_secret(text: str, api_key: str) -> str:
    """Ensure the API key can never appear in any string."""
    if api_key and api_key in text:
        return text.replace(api_key, "[REDACTED]")
    return text


def normalize_jooble_job(raw_job: dict[str, Any], api_key: str = "") -> Optional[LiveJobItem]:
    """Normalize a single raw Jooble job dict into a safe LiveJobItem."""
    if not isinstance(raw_job, dict):
        return None

    title = _clean_optional_str(raw_job.get("title"))
    if not title:
        return None
    # Strip any occasional HTML emphasis tags from Jooble titles too.
    title_clean = _strip_html(title, max_chars=240)
    if not title_clean:
        return None

    raw_id = raw_job.get("id")
    apply_url = validate_outbound_url(raw_job.get("link"))
    if raw_id is not None and str(raw_id).strip():
        job_id = str(raw_id).strip()
    else:
        digest_input = f"{title_clean}|{raw_job.get('company', '')}|{apply_url or ''}"
        job_id = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:16]

    company = _clean_optional_str(raw_job.get("company"))
    location = _clean_optional_str(raw_job.get("location")) or "India"
    salary = _clean_optional_str(raw_job.get("salary"))
    employment_type = _clean_optional_str(raw_job.get("type"))
    description = _strip_html(raw_job.get("snippet"))
    posted_at = _clean_optional_str(raw_job.get("updated"))
    source_name = _clean_optional_str(raw_job.get("source"))
    source = f"{source_name} (via Jooble India)" if source_name else "Jooble India"

    # Defensive check so no key string can ever leak through upstream fields.
    if apply_url and api_key and api_key in apply_url:
        apply_url = None

    return LiveJobItem(
        id=_sanitize_secret(job_id, api_key),
        title=_sanitize_secret(title_clean, api_key),
        company_name=_sanitize_secret(company, api_key) if company else None,
        location=_sanitize_secret(location, api_key),
        salary=_sanitize_secret(salary, api_key) if salary else None,
        employment_type=_sanitize_secret(employment_type, api_key) if employment_type else None,
        description=_sanitize_secret(description, api_key) if description else None,
        posted_at=_sanitize_secret(posted_at, api_key) if posted_at else None,
        source=_sanitize_secret(source, api_key),
        provider="jooble_india",
        apply_url=apply_url,
        is_external=True,
    )


def _get_cached_response(
    cache_key: tuple[str, str, int, int],
) -> Optional[LiveJobsResponse]:
    ttl = settings.JOOBLE_CACHE_TTL_SECONDS
    if ttl <= 0:
        return None
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _RESPONSE_CACHE.get(cache_key)
        if entry is None:
            return None
        expires_at, response = entry
        if now >= expires_at:
            _RESPONSE_CACHE.pop(cache_key, None)
            return None
        _RESPONSE_CACHE.move_to_end(cache_key)
        return response.model_copy(update={"cached": True})


def _set_cached_response(
    cache_key: tuple[str, str, int, int],
    response: LiveJobsResponse,
) -> None:
    ttl = settings.JOOBLE_CACHE_TTL_SECONDS
    if ttl <= 0:
        return
    expires_at = time.monotonic() + ttl
    with _CACHE_LOCK:
        _RESPONSE_CACHE[cache_key] = (expires_at, response)
        _RESPONSE_CACHE.move_to_end(cache_key)
        while len(_RESPONSE_CACHE) > _MAX_CACHE_ENTRIES:
            _RESPONSE_CACHE.popitem(last=False)


def search_jooble_jobs(
    *,
    keyword: str,
    location: Optional[str] = "India",
    page: int = 1,
    limit: int = 20,
) -> LiveJobsResponse:
    """Search real Indian job postings via Jooble India REST API."""
    cleaned_keyword = _WHITESPACE_RE.sub(" ", (keyword or "").strip())
    if not cleaned_keyword:
        raise ValueError("keyword cannot be empty.")

    if page < 1 or page > 50:
        raise ValueError("page must be between 1 and 50.")
    if limit < 1 or limit > 50:
        raise ValueError("limit must be between 1 and 50.")

    normalized_location = normalize_indian_location(location)

    api_key = (settings.JOOBLE_API_KEY or "").strip()
    if not api_key:
        raise JoobleNotConfiguredError(
            "Live job search is not configured on the server (missing JOOBLE_API_KEY)."
        )

    cache_key = (cleaned_keyword.lower(), normalized_location.lower(), page, limit)
    cached = _get_cached_response(cache_key)
    if cached is not None:
        logger.info(
            "Jooble cache hit (location=%s, page=%d, limit=%d, returned=%d).",
            normalized_location,
            page,
            limit,
            cached.returned_count,
        )
        return cached

    base_url = settings.JOOBLE_API_BASE_URL.rstrip("/")
    endpoint = f"{base_url}/{api_key}"
    payload = {
        "keywords": cleaned_keyword,
        "location": normalized_location,
        "page": page,
        "ResultOnPage": limit,
    }

    max_retries = settings.JOOBLE_MAX_RETRIES
    timeout = httpx.Timeout(settings.JOOBLE_TIMEOUT_SECONDS)

    response: Optional[httpx.Response] = None
    last_error: Optional[JoobleServiceError] = None

    with httpx.Client(timeout=timeout) as client:
        for attempt in range(max_retries + 1):
            try:
                response = client.post(
                    endpoint,
                    json=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                )
            except httpx.TimeoutException as exc:
                last_error = JoobleTimeoutError(
                    "Jooble India API request timed out. Please try again shortly."
                )
                if attempt < max_retries:
                    time.sleep(0.4 * (2**attempt))
                    continue
                logger.warning("Jooble request timed out after %d attempt(s).", attempt + 1)
                raise last_error from exc
            except httpx.HTTPError as exc:
                # Do NOT log str(exc) because httpx errors can contain the secret URL path.
                last_error = JoobleProviderError(
                    "Unable to reach the Jooble India API right now. Please try again later."
                )
                if attempt < max_retries:
                    time.sleep(0.4 * (2**attempt))
                    continue
                logger.warning(
                    "Jooble network error (type=%s, attempts=%d).",
                    type(exc).__name__,
                    attempt + 1,
                )
                raise last_error from exc

            status_code = response.status_code
            if status_code == 200:
                break
            if status_code == 429:
                logger.warning("Jooble API returned HTTP 429 rate limit.")
                raise JoobleRateLimitError(
                    "Jooble India API rate limit reached. Please wait a moment and try again."
                )
            if status_code in (401, 403):
                logger.warning("Jooble API rejected credentials (HTTP %d).", status_code)
                raise JoobleProviderError(
                    "Jooble India API authentication failed. Verify server API key configuration."
                )
            if 500 <= status_code < 600:
                last_error = JoobleProviderError(
                    f"Jooble India API is temporarily unavailable (HTTP {status_code})."
                )
                if attempt < max_retries:
                    time.sleep(0.4 * (2**attempt))
                    continue
                logger.warning(
                    "Jooble API returned HTTP %d after %d attempt(s).",
                    status_code,
                    attempt + 1,
                )
                raise last_error
            logger.warning("Jooble API returned unexpected HTTP %d.", status_code)
            raise JoobleProviderError(
                f"Jooble India API returned an unexpected status (HTTP {status_code})."
            )

    if response is None:
        raise last_error or JoobleProviderError("Jooble India API did not return a response.")

    try:
        raw_data = response.json()
    except ValueError as exc:
        logger.warning("Jooble API returned invalid JSON payload.")
        raise JoobleProviderError(
            "Jooble India API returned a malformed JSON response."
        ) from exc

    if not isinstance(raw_data, dict):
        raise JoobleProviderError("Jooble India API returned an unexpected response structure.")

    raw_jobs = raw_data.get("jobs")
    if raw_jobs is None:
        raw_jobs = []
    if not isinstance(raw_jobs, list):
        raise JoobleProviderError("Jooble India API returned an invalid jobs list.")

    normalized_jobs: list[LiveJobItem] = []
    for entry in raw_jobs:
        item = normalize_jooble_job(entry, api_key=api_key)
        if item is not None:
            normalized_jobs.append(item)
        if len(normalized_jobs) >= limit:
            break

    raw_total = raw_data.get("totalCount", len(normalized_jobs))
    try:
        total_count = max(0, int(raw_total))
    except (TypeError, ValueError):
        total_count = len(normalized_jobs)

    result = LiveJobsResponse(
        provider="jooble_india",
        source_attribution="Live listings provided by Jooble India (in.jooble.org).",
        country="India",
        keyword=cleaned_keyword,
        location=normalized_location,
        page=page,
        limit=limit,
        total_count=total_count,
        returned_count=len(normalized_jobs),
        cached=False,
        is_external_live_data=True,
        jobs=normalized_jobs,
    )
    _set_cached_response(cache_key, result)
    logger.info(
        "Jooble search succeeded (location=%s, page=%d, limit=%d, returned=%d, total=%d).",
        normalized_location,
        page,
        limit,
        result.returned_count,
        result.total_count,
    )
    return result
