"""Lazy, safe wrapper around Google's official `google-genai` Python SDK.

Security & reliability:
    - Reads API key and model configuration exclusively from `app.config.settings`.
    - Initializes the client lazily and reuses it safely per API key fingerprint.
    - Never logs, prints, or returns raw API keys, headers, or private candidate text.
    - Enforces configurable request timeouts and bounded retries for transient errors.
    - Requests structured JSON output and strictly validates responses via Pydantic.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from typing import Any, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_CLIENT_LOCK = threading.Lock()
_client_instance: Any = None
_client_key_fingerprint: Optional[str] = None


class GeminiServiceError(Exception):
    """Base error for Gemini API integration failures."""


class GeminiNotConfiguredError(GeminiServiceError):
    """Raised when GEMINI_API_KEY is missing or blank."""


class GeminiTimeoutError(GeminiServiceError):
    """Raised when a Gemini API request exceeds the configured timeout."""


class GeminiRateLimitError(GeminiServiceError):
    """Raised when Gemini returns a rate-limit / quota error (HTTP 429)."""


class GeminiAPIError(GeminiServiceError):
    """Raised when Gemini returns a non-retryable or unexpected API error."""

    def __init__(self, message: str, *, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def is_permanent_gemini_error(exc: GeminiServiceError) -> bool:
    """Return True for configuration or non-retryable HTTP client errors (400/401/403/404)."""
    if isinstance(exc, GeminiNotConfiguredError):
        return True
    if isinstance(exc, GeminiAPIError) and exc.status_code in (400, 401, 403, 404):
        return True
    return False


class GeminiResponseError(GeminiServiceError):
    """Raised when Gemini returns empty, malformed JSON, or schema-invalid output."""


def _fingerprint_key(api_key: str) -> str:
    """Return a non-reversible SHA-256 fingerprint for safe cache invalidation."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def is_gemini_configured() -> bool:
    """Return True when a non-blank Gemini API key is configured."""
    return bool((settings.GEMINI_API_KEY or "").strip())


def get_gemini_client() -> Any:
    """Return a lazily initialized, thread-safe `google.genai.Client` singleton."""
    global _client_instance, _client_key_fingerprint

    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise GeminiNotConfiguredError(
            "GEMINI_API_KEY is not configured. AI explanations are unavailable."
        )

    fingerprint = _fingerprint_key(api_key)
    if _client_instance is not None and _client_key_fingerprint == fingerprint:
        return _client_instance

    with _CLIENT_LOCK:
        if _client_instance is not None and _client_key_fingerprint == fingerprint:
            return _client_instance

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise GeminiAPIError(
                "The google-genai SDK is not installed in this environment."
            ) from exc

        timeout_ms = int(settings.GEMINI_TIMEOUT_SECONDS * 1000)
        try:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )
        except Exception as exc:
            logger.error("Failed to initialize Gemini client (%s).", type(exc).__name__)
            raise GeminiAPIError(
                f"Failed to initialize Gemini client ({type(exc).__name__})."
            ) from exc

        _client_instance = client
        _client_key_fingerprint = fingerprint
        logger.info("Initialized Gemini client (model=%s).", settings.GEMINI_MODEL_NAME)
        return _client_instance


def reset_gemini_client() -> None:
    """Clear the cached Gemini client singleton (primarily for isolated tests)."""
    global _client_instance, _client_key_fingerprint
    with _CLIENT_LOCK:
        _client_instance = None
        _client_key_fingerprint = None


def _is_timeout_error(exc: Exception) -> bool:
    """Detect timeout exceptions cleanly across HTTP/SDK error types."""
    if isinstance(exc, TimeoutError):
        return True
    name = type(exc).__name__.lower()
    return "timeout" in name or "timedout" in name


def _extract_status_code(exc: Exception) -> Optional[int]:
    """Extract an HTTP status code from a google-genai APIError if present."""
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    return None


def generate_structured_json(
    prompt: str,
    response_schema: type[T],
    *,
    system_instruction: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
    max_retries: Optional[int] = None,
    max_output_tokens: int = 512,
    temperature: float = 0.2,
) -> T:
    """Invoke Gemini requesting structured JSON and validate output via Pydantic."""
    client = get_gemini_client()

    try:
        from google.genai import types
    except ImportError as exc:
        raise GeminiAPIError(
            "The google-genai SDK is not installed in this environment."
        ) from exc

    effective_timeout = (
        settings.GEMINI_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
    )
    effective_retries = (
        settings.GEMINI_MAX_RETRIES if max_retries is None else max_retries
    )
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        http_options=types.HttpOptions(timeout=int(effective_timeout * 1000)),
    )

    last_error: Optional[GeminiServiceError] = None
    for attempt in range(effective_retries + 1):
        try:
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL_NAME,
                contents=prompt,
                config=config,
            )
        except Exception as exc:
            status_code = _extract_status_code(exc)
            if _is_timeout_error(exc):
                last_error = GeminiTimeoutError(
                    "Gemini request timed out before returning a response."
                )
                retryable = True
            elif status_code == 429:
                last_error = GeminiRateLimitError(
                    "Gemini API rate limit or quota exceeded. Please try again later."
                )
                retryable = True
            elif status_code in (500, 502, 503, 504):
                last_error = GeminiAPIError(
                    f"Gemini service temporarily unavailable (HTTP {status_code}).",
                    status_code=status_code,
                )
                retryable = True
            else:
                logger.warning(
                    "Gemini API call failed (error=%s, status=%s).",
                    type(exc).__name__,
                    status_code,
                )
                raise GeminiAPIError(
                    f"Gemini API request failed ({type(exc).__name__}).",
                    status_code=status_code,
                ) from exc

            if retryable and attempt < effective_retries:
                backoff = 0.5 * (2**attempt)
                logger.warning(
                    "Transient Gemini failure (%s); retrying in %.1fs (attempt %d/%d).",
                    type(last_error).__name__,
                    backoff,
                    attempt + 1,
                    effective_retries,
                )
                time.sleep(backoff)
                continue
            raise last_error from exc

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise GeminiResponseError("Gemini returned an empty response.")

        try:
            return response_schema.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            logger.warning(
                "Gemini structured response failed schema validation (%s).",
                type(exc).__name__,
            )
            raise GeminiResponseError(
                "Gemini returned malformed or schema-invalid JSON output."
            ) from exc

    if last_error is not None:
        raise last_error
    raise GeminiAPIError("Gemini request failed unexpectedly.")
