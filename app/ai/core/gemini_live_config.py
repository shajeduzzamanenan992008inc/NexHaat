"""Verified Gemini Live model selection, retry policy, and error classification.

Model IDs are taken from the official Live API documentation
(https://ai.google.dev/gemini-api/docs/live-guide). Operators can override the
primary model and fallbacks without editing code:

    OMEGA_GEMINI_LIVE_MODEL=gemini-3.8-live
    OMEGA_GEMINI_LIVE_FALLBACKS=gemini-3.1-flash-live-preview,gemini-2.5-flash-native-audio-preview-12-2025
    OMEGA_GEMINI_API_VERSION=v1beta

Settings keys ``gemini_live_model`` and ``gemini_live_fallbacks`` are also read
when the environment variables are absent.
"""

from __future__ import annotations

import os
import random
import re
import time
from typing import Any, Iterable, List, Sequence

# Live API currently requires the v1beta surface.
DEFAULT_API_VERSION = "v1beta"

# Official Live API model IDs, ordered newest first.
#
# Verified against https://ai.google.dev/gemini-api/docs/deprecations on
# 2026-11-11:
#   gemini-3.8-live                              GA, no shutdown date
#   gemini-3.1-flash-live-preview                preview, shuts down 2026-11-17
#   gemini-2.5-flash-native-audio-preview-12-2025 preview, shuts down 2026-11-17
# The two preview fallbacks therefore only buy a short grace period; the GA
# primary is the supported long-term choice. A 404 from a retired fallback is
# treated as a permanent error for that model and the next candidate is tried.
DEFAULT_LIVE_MODELS: tuple[str, ...] = (
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
)

LIVE_CONNECT_TIMEOUT_SECONDS = 12.0
LIVE_STABLE_SESSION_SECONDS = 30.0
MAX_LIVE_CONSECUTIVE_FAILURES = 8
LIVE_MAX_RECONNECT_DELAY_SECONDS = 60.0

_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_API_VERSION_RE = re.compile(r"^v[0-9]+(?:alpha|beta)?[0-9]*$")

# Model IDs verified against the official Live API documentation. An operator
# can opt into a newer ID with OMEGA_GEMINI_LIVE_ALLOW_UNVERIFIED=1.
KNOWN_LIVE_MODELS = frozenset(DEFAULT_LIVE_MODELS)

# HTTP statuses that will not succeed by retrying the same request.
_PERMANENT_STATUSES = frozenset({400, 401, 403, 404, 405, 406, 410, 422})
# Statuses that are transient but deserve a longer cool-down.
_RATE_LIMIT_STATUSES = frozenset({429})
_TRANSIENT_STATUSES = frozenset({408, 425, 500, 502, 503, 504})

_STATUS_TOKENS = (
    (401, ("UNAUTHENTICATED", "INVALID API KEY", "API KEY NOT VALID")),
    (403, ("PERMISSION_DENIED", "PERMISSION DENIED", "FORBIDDEN")),
    (404, ("NOT_FOUND", "NOT FOUND", "MODEL NOT FOUND")),
    (429, ("RESOURCE_EXHAUSTED", "RATE LIMIT", "TOO MANY REQUESTS", "QUOTA")),
    (400, ("INVALID_ARGUMENT", "INVALID ARGUMENT", "BAD REQUEST")),
)


def normalize_live_model(name: Any, allow_unverified: bool | None = None) -> str:
    """Return a bare, verified model ID or an empty string."""
    value = str(name or "").strip()
    if value.startswith("models/"):
        value = value[len("models/"):]
    if not value or not _MODEL_RE.match(value):
        return ""
    if allow_unverified is None:
        allow_unverified = os.environ.get(
            "OMEGA_GEMINI_LIVE_ALLOW_UNVERIFIED", ""
        ).strip().lower() in {"1", "true", "yes", "on"}
    if not allow_unverified and value not in KNOWN_LIVE_MODELS:
        return ""
    return value


def _settings_value(key: str) -> Any:
    try:
        from memory.config_manager import get_setting
        return get_setting(key, None)
    except Exception:
        return None


def _split_fallbacks(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts: Iterable[Any] = re.split(r"[,;\s]+", value)
    elif isinstance(value, (list, tuple, set)):
        parts = value
    else:
        return []
    result: List[str] = []
    for part in parts:
        cleaned = normalize_live_model(part)
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def live_api_version() -> str:
    raw = str(os.environ.get("OMEGA_GEMINI_API_VERSION", "") or "").strip()
    if raw and _API_VERSION_RE.match(raw):
        return raw
    return DEFAULT_API_VERSION


def live_model_candidates(primary: Any = None,
                          fallbacks: Any = None) -> tuple[str, ...]:
    """Resolve the primary model and ordered fallbacks, de-duplicated."""
    primary_raw = primary
    if primary_raw is None:
        primary_raw = os.environ.get("OMEGA_GEMINI_LIVE_MODEL", "")
    if not str(primary_raw or "").strip():
        primary_raw = _settings_value("gemini_live_model")
    resolved_primary = normalize_live_model(primary_raw) or DEFAULT_LIVE_MODELS[0]

    if fallbacks is None:
        fallbacks = os.environ.get("OMEGA_GEMINI_LIVE_FALLBACKS", "")
    if not fallbacks:
        fallbacks = _settings_value("gemini_live_fallbacks")

    ordered: List[str] = [resolved_primary]
    for model in _split_fallbacks(fallbacks):
        if model not in ordered:
            ordered.append(model)
    # Always retain at least one known-good fallback.
    for model in DEFAULT_LIVE_MODELS[1:]:
        if model not in ordered:
            ordered.append(model)
    return tuple(ordered[:5])


def supports_thinking_budget(model: str) -> bool:
    """Gemini 2.5 Live models accept thinking_budget; 3.x models do not."""
    name = normalize_live_model(model)
    return name.startswith("gemini-2.5-")


def _status_code(exc: BaseException) -> int:
    for attr in ("code", "status_code", "status"):
        value = getattr(exc, attr, None)
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if 100 <= number <= 599:
            return number
    try:
        response = getattr(exc, "response", None)
        number = int(getattr(response, "status_code", 0) or 0)
        if 100 <= number <= 599:
            return number
    except (TypeError, ValueError):
        pass
    message = str(exc).upper()
    for status, tokens in _STATUS_TOKENS:
        if any(token in message for token in tokens):
            return status
    match = re.search(r"\b(4[0-9]{2}|5[0-9]{2})\b", message)
    if match:
        return int(match.group(1))
    return 0


def exception_leaves(exc: BaseException) -> List[BaseException]:
    """Flatten ExceptionGroup/TaskGroup failures into individual exceptions."""
    leaves: List[BaseException] = []
    stack: List[BaseException] = [exc]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        children = getattr(current, "exceptions", None)
        if children:
            stack.extend([child for child in children if isinstance(child, BaseException)])
        else:
            leaves.append(current)
    return leaves


def is_permanent_live_error(exc: BaseException) -> bool:
    """True when retrying the same request cannot succeed."""
    leaves = exception_leaves(exc)
    if not leaves:
        return False
    return all(_status_code(leaf) in _PERMANENT_STATUSES for leaf in leaves)


def is_rate_limited_live_error(exc: BaseException) -> bool:
    return any(_status_code(leaf) in _RATE_LIMIT_STATUSES
               for leaf in exception_leaves(exc))


def is_transient_live_error(exc: BaseException) -> bool:
    leaves = exception_leaves(exc)
    if not leaves:
        return True
    for leaf in leaves:
        status = _status_code(leaf)
        if status in _TRANSIENT_STATUSES or status in _RATE_LIMIT_STATUSES:
            return True
        if status == 0:
            # Network, DNS, TLS, timeout and WebSocket failures.
            return True
        if isinstance(leaf, (asyncio_timeout_types())):
            return True
    return False


def asyncio_timeout_types() -> tuple[type[BaseException], ...]:
    import asyncio
    return (asyncio.TimeoutError, TimeoutError)


def live_retry_delay(consecutive_failures: int,
                     rate_limited: bool = False,
                     jitter: float | None = None) -> float:
    """Exponential backoff with bounded jitter, never below one second."""
    attempt = max(1, int(consecutive_failures))
    base = min(LIVE_MAX_RECONNECT_DELAY_SECONDS, float(2 ** min(attempt, 6)))
    if rate_limited:
        base = max(base, 30.0)
    if jitter is None:
        jitter = random.uniform(0.75, 1.25)
    return max(1.0, min(LIVE_MAX_RECONNECT_DELAY_SECONDS, base * float(jitter)))
