"""Constrained HTTPS client for generated and untrusted skill code.

Skill Forge code must never disable certificate validation or fetch arbitrary
internal addresses. This module provides the single network entry point that
forged skills are allowed to use:

* HTTPS only, with the platform trust store checked by default.
* Bounded timeout and response size.
* Rejects loopback, private, link-local and other non-global destinations
  (including DNS names that resolve to them).
* Revalidates every redirect target and caps redirect depth.
* Enforces an explicit content-type allowlist.

The API is intentionally small: ``safe_get`` returns a :class:`SafeResponse`.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urljoin, urlsplit

DEFAULT_TIMEOUT = 8.0
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 3

DEFAULT_ALLOWED_CONTENT_TYPES = (
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "application/rss+xml",
    "application/atom+xml",
    "text/plain",
    "text/csv",
    "image/",
)

_BLOCKED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home.arpa")
_REDIRECT_CODES = {301, 302, 303, 307, 308}


class SafeHttpError(RuntimeError):
    """Raised for policy violations or bounded network failures."""


@dataclass(frozen=True)
class SafeResponse:
    url: str
    status: int
    content_type: str
    content: bytes
    headers: dict[str, str] = field(default_factory=dict)

    def json(self):
        return json.loads(self.content.decode("utf-8"))


def _is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    return bool(ip.is_global)


def validate_url_syntax(url: str) -> str:
    """Validate scheme/host without performing DNS resolution."""
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise SafeHttpError("Malformed URL.") from exc

    if parts.scheme.lower() != "https":
        raise SafeHttpError("Only HTTPS URLs are allowed.")
    if parts.username or parts.password:
        raise SafeHttpError("URL credentials are not allowed.")
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise SafeHttpError("URL must include a host.")
    if host == "localhost" or host.endswith(_BLOCKED_HOST_SUFFIXES):
        raise SafeHttpError("Local network destinations are not allowed.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise SafeHttpError("Private or reserved IP destinations are not allowed.")
    return url


def _resolve_public_host(host: str, port: int) -> None:
    """Reject DNS names that resolve to a local/private address (SSRF)."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError) as exc:
        raise SafeHttpError("Host could not be resolved.") from exc
    if not infos:
        raise SafeHttpError("Host could not be resolved.")
    for info in infos:
        address = info[4][0]
        if not _is_public_ip(address):
            raise SafeHttpError("Destination resolves to a non-public address.")


def validate_url(url: str) -> str:
    """Validate URL syntax and ensure every resolved address is public."""
    validate_url_syntax(url)
    parts = urlsplit(url)
    try:
        port = parts.port or 443
    except ValueError as exc:
        raise SafeHttpError("Invalid URL port.") from exc
    _resolve_public_host(parts.hostname or "", port)
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # pragma: no cover
        return None


def _open(url: str, timeout: float):
    ctx = ssl.create_default_context()
    # ``OpenerDirector.open`` does not accept a ``context`` keyword; the TLS
    # context must be attached to an HTTPSHandler when the opener is built.
    opener = urllib.request.build_opener(
        _NoRedirect(), urllib.request.HTTPSHandler(context=ctx)
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "OMEGA-NEXUS-PRIME-SafeHTTP/1.0"},
        method="GET",
    )
    return opener.open(request, timeout=timeout)


def _content_type_allowed(content_type: str, allowed: Iterable[str]) -> bool:
    content_type = (content_type or "").split(";", 1)[0].strip().lower()
    if not content_type:
        return False
    for pattern in allowed:
        pattern = pattern.lower()
        if pattern.endswith("/"):
            if content_type.startswith(pattern):
                return True
        elif content_type == pattern:
            return True
    return False


def safe_get(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    allowed_content_types: Iterable[str] | None = None,
    max_redirects: int = MAX_REDIRECTS,
) -> SafeResponse:
    """Fetch one HTTPS resource under strict SSRF/TLS/size/content policy."""
    if timeout <= 0 or timeout > 30:
        raise SafeHttpError("Timeout must be between 0 and 30 seconds.")
    if max_bytes <= 0 or max_bytes > 25 * 1024 * 1024:
        raise SafeHttpError("Size limit must be between 0 and 25 MB.")
    if max_redirects < 0 or max_redirects > 5:
        raise SafeHttpError("Redirect limit must be between 0 and 5.")
    allowed = tuple(allowed_content_types or DEFAULT_ALLOWED_CONTENT_TYPES)

    current = url
    for redirect_count in range(max_redirects + 1):
        validate_url(current)
        try:
            response = _open(current, timeout)
        except urllib.error.HTTPError as exc:
            location = (exc.headers.get("Location") or "").strip() if exc.headers else ""
            if exc.code in _REDIRECT_CODES and location:
                if redirect_count >= max_redirects:
                    raise SafeHttpError("Too many redirects.") from exc
                current = urljoin(current, location)
                continue
            raise SafeHttpError(f"HTTPS request failed with status {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, OSError, ssl.SSLError) as exc:
            raise SafeHttpError("HTTPS request failed.") from exc

        try:
            content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip()
            if not _content_type_allowed(content_type, allowed):
                raise SafeHttpError("Response content type is not allowed.")

            length_header = (response.headers.get("Content-Length") or "").strip()
            if length_header:
                try:
                    if int(length_header) > max_bytes:
                        raise SafeHttpError("Response exceeds the size limit.")
                except ValueError:
                    raise SafeHttpError("Invalid Content-Length header.")

            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = response.read(min(65536, max_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise SafeHttpError("Response exceeds the size limit.")
                chunks.append(chunk)

            return SafeResponse(
                url=current,
                status=int(getattr(response, "status", 200) or 200),
                content_type=content_type,
                content=b"".join(chunks),
                headers={k: v for k, v in response.headers.items()},
            )
        finally:
            try:
                response.close()
            except Exception:
                pass

    raise SafeHttpError("Too many redirects.")
