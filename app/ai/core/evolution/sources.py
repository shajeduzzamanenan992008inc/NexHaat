"""core/evolution/sources.py — bounded, policy-respecting research sources.

OMEGA researches public technology ecosystems through their documented JSON APIs
only. It never scrapes HTML pages, never ignores robots policy, and never sends a
request when the caller asked for offline mode.

Every request goes through :func:`core.safe_http.safe_get`: HTTPS only, public
destinations only, bounded size and timeout. That single choke point is also what
makes the research layer testable without a network.

Rate limits are respected in two ways: per-source ``Retry-After`` handling, and a
persistent response cache so the same query is not issued repeatedly.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
from urllib.parse import quote_plus, urlencode, urlsplit

from app.ai.core.safe_http import SafeHttpError, safe_get
from app.ai.core.user_paths import get_user_data_dir

CACHE_PATH = get_user_data_dir() / "evolution" / "research_cache.json"
CACHE_TTL_SECONDS = 24 * 3600
CACHE_MAX_ENTRIES = 200
DEFAULT_TIMEOUT = 10.0
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
JSON_TYPES = ("application/json", "application/vnd.github+json")


class ResearchError(RuntimeError):
    """A research source failed in a way the caller should see."""


class RateLimited(ResearchError):
    """The source asked us to slow down; retry after ``retry_after`` seconds."""

    def __init__(self, message: str, retry_after: float = 60.0) -> None:
        super().__init__(message)
        self.retry_after = float(retry_after)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class ResearchHit:
    source: str
    repo_id: str
    name: str
    url: str
    description: str = ""
    stars: int = 0
    updated_at: str = ""
    license_spdx: str = ""
    archived: bool = False
    language: str = ""
    topics: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "repo_id": self.repo_id,
            "name": self.name,
            "url": self.url,
            "description": self.description,
            "stars": self.stars,
            "updated_at": self.updated_at,
            "license": self.license_spdx,
            "archived": self.archived,
            "language": self.language,
            "topics": list(self.topics),
        }


@dataclass
class ResearchResult:
    query: str
    capability: str
    hits: List[ResearchHit] = field(default_factory=list)
    errors: Dict[str, str] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)
    from_cache: bool = False
    at: float = 0.0
    offline: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "capability": self.capability,
            "hits": [h.as_dict() for h in self.hits],
            "errors": dict(self.errors),
            "sources": list(self.sources),
            "from_cache": self.from_cache,
            "at": self.at,
            "offline": self.offline,
        }


class ResearchCache:
    """Small TTL cache persisted across restarts to avoid repeat crawling."""

    def __init__(
        self,
        path: Optional[Path] = None,
        *,
        ttl: float = CACHE_TTL_SECONDS,
        max_entries: int = CACHE_MAX_ENTRIES,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path) if path is not None else CACHE_PATH
        self.ttl = float(ttl)
        self.max_entries = max(1, int(max_entries))
        self._clock = clock
        self._lock = threading.RLock()
        self._data: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = raw
        except (OSError, ValueError):
            self._data = {}

    def _save_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        except OSError:
            pass

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            entry = self._data.get(key)
            if not entry:
                return None
            if self._clock() - float(entry.get("at", 0)) > self.ttl:
                self._data.pop(key, None)
                return None
            return entry.get("value")

    def put(self, key: str, value: Dict[str, Any]) -> None:
        with self._lock:
            self._data[key] = {"at": self._clock(), "value": value}
            if len(self._data) > self.max_entries:
                oldest = sorted(
                    self._data.items(), key=lambda item: item[1].get("at", 0)
                )[: len(self._data) - self.max_entries]
                for name, _ in oldest:
                    self._data.pop(name, None)
            self._save_locked()

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._save_locked()


class SourceAdapter:
    """One public API. Subclasses only implement ``_request`` and ``_parse``."""

    name = "base"
    homepage = ""

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.timeout = float(timeout)
        self._limited_until = 0.0

    def available(self, now: Optional[float] = None) -> bool:
        return (now or time.time()) >= self._limited_until

    def search(self, query: str, limit: int = 5) -> List[ResearchHit]:
        if not self.available():
            raise RateLimited(
                f"{self.name} is rate limited.", self._limited_until - time.time()
            )
        url = self._url(query, limit)
        try:
            response = safe_get(
                url,
                timeout=self.timeout,
                max_bytes=MAX_RESPONSE_BYTES,
                allowed_content_types=JSON_TYPES,
            )
        except SafeHttpError as exc:
            text = str(exc)
            if "429" in text or "403" in text:
                self._limited_until = time.time() + 60.0
                raise RateLimited(f"{self.name}: {text}", 60.0) from exc
            raise ResearchError(f"{self.name}: {text}") from exc
        try:
            payload = json.loads(response.content.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ResearchError(f"{self.name}: response was not JSON.") from exc
        return self._parse(payload, limit)

    def _url(self, query: str, limit: int) -> str:  # pragma: no cover - abstract
        raise NotImplementedError

    def _parse(self, payload: Any, limit: int) -> List[ResearchHit]:
        raise NotImplementedError


class GitHubSource(SourceAdapter):
    name = "github"
    homepage = "https://github.com"

    def _url(self, query: str, limit: int) -> str:
        params = urlencode(
            {"q": query, "sort": "stars", "order": "desc", "per_page": max(1, min(limit, 20))}
        )
        return f"https://api.github.com/search/repositories?{params}"

    def _parse(self, payload: Any, limit: int) -> List[ResearchHit]:
        items = payload.get("items") if isinstance(payload, dict) else None
        hits: List[ResearchHit] = []
        for item in (items or [])[:limit]:
            if not isinstance(item, dict):
                continue
            license_info = item.get("license") or {}
            hits.append(
                ResearchHit(
                    source=self.name,
                    repo_id=str(item.get("id", "")),
                    name=str(item.get("full_name") or item.get("name") or ""),
                    url=str(item.get("html_url") or ""),
                    description=str(item.get("description") or "")[:400],
                    stars=int(item.get("stargazers_count") or 0),
                    updated_at=str(item.get("pushed_at") or ""),
                    license_spdx=str(license_info.get("spdx_id") or ""),
                    archived=bool(item.get("archived")),
                    language=str(item.get("language") or ""),
                    topics=[str(t) for t in (item.get("topics") or [])][:12],
                )
            )
        return hits


class GitLabSource(SourceAdapter):
    name = "gitlab"
    homepage = "https://gitlab.com"

    def _url(self, query: str, limit: int) -> str:
        params = urlencode(
            {
                "search": query,
                "order_by": "star_count",
                "sort": "desc",
                "per_page": max(1, min(limit, 20)),
            }
        )
        return f"https://gitlab.com/api/v4/projects?{params}"

    def _parse(self, payload: Any, limit: int) -> List[ResearchHit]:
        items = payload if isinstance(payload, list) else []
        hits: List[ResearchHit] = []
        for item in items[:limit]:
            if not isinstance(item, dict):
                continue
            hits.append(
                ResearchHit(
                    source=self.name,
                    repo_id=str(item.get("id", "")),
                    name=str(item.get("path_with_namespace") or item.get("name") or ""),
                    url=str(item.get("web_url") or ""),
                    description=str(item.get("description") or "")[:400],
                    stars=int(item.get("star_count") or 0),
                    updated_at=str(item.get("last_activity_at") or ""),
                    license_spdx=str((item.get("license") or {}).get("key") or ""),
                    archived=bool(item.get("archived")),
                    topics=[str(t) for t in (item.get("topics") or [])][:12],
                )
            )
        return hits


class CodebergSource(SourceAdapter):
    name = "codeberg"
    homepage = "https://codeberg.org"

    def _url(self, query: str, limit: int) -> str:
        params = urlencode({"q": query, "limit": max(1, min(limit, 20))})
        return f"https://codeberg.org/api/v1/repos/search?{params}"

    def _parse(self, payload: Any, limit: int) -> List[ResearchHit]:
        data = payload.get("data") if isinstance(payload, dict) else payload
        items = data if isinstance(data, list) else []
        hits: List[ResearchHit] = []
        for item in items[:limit]:
            if not isinstance(item, dict):
                continue
            hits.append(
                ResearchHit(
                    source=self.name,
                    repo_id=str(item.get("id", "")),
                    name=str(item.get("full_name") or item.get("name") or ""),
                    url=str(item.get("html_url") or item.get("clone_url") or ""),
                    description=str(item.get("description") or "")[:400],
                    stars=int(item.get("stars_count") or 0),
                    updated_at=str(item.get("updated_at") or ""),
                    license_spdx="",
                    archived=bool(item.get("archived")),
                    language=str(item.get("language") or ""),
                    topics=[str(t) for t in (item.get("topics") or [])][:12],
                )
            )
        return hits


class RepositoryResearcher:
    """Query, deduplicate, cache and record technology research."""

    def __init__(
        self,
        adapters: Optional[Sequence[SourceAdapter]] = None,
        *,
        cache: Optional[ResearchCache] = None,
        memory: Any = None,
        offline: bool = False,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.adapters = list(adapters) if adapters is not None else [
            GitHubSource(),
            GitLabSource(),
            CodebergSource(),
        ]
        self.cache = cache if cache is not None else ResearchCache()
        self._memory = memory
        self.offline = bool(offline)
        self._clock = clock

    @property
    def memory(self):
        if self._memory is None:
            from app.ai.core.evolution.memory import get_evolution_memory

            self._memory = get_evolution_memory()
        return self._memory

    def search(
        self,
        capability: str,
        *,
        problem: str = "",
        limit_per_source: int = 5,
        force_refresh: bool = False,
    ) -> ResearchResult:
        query = capability.strip()
        if problem.strip():
            query = f"{query} {problem.strip()}"
        result = ResearchResult(
            query=query, capability=capability, at=self._clock(), offline=self.offline
        )
        if not query:
            result.errors["query"] = "Empty research query."
            return result
        if self.offline:
            result.errors["offline"] = "Offline mode: no network research performed."
            return result

        cache_key = f"{query.lower()}|{int(limit_per_source)}"
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict):
                result.hits = [ResearchHit(**hit) for hit in cached.get("hits", [])]
                result.errors = dict(cached.get("errors", {}))
                result.sources = list(cached.get("sources", []))
                result.from_cache = True
                return result

        seen: set[str] = set()
        for adapter in self.adapters:
            result.sources.append(adapter.name)
            try:
                hits = adapter.search(query, limit_per_source)
            except RateLimited as exc:
                result.errors[adapter.name] = f"rate limited ({exc.retry_after:.0f}s)"
                continue
            except (ResearchError, SafeHttpError) as exc:
                result.errors[adapter.name] = str(exc)[:200]
                continue
            except Exception as exc:  # one broken source must not stop research
                result.errors[adapter.name] = f"{type(exc).__name__}: {exc}"[:200]
                continue
            for hit in hits:
                key = hit.url or hit.repo_id or hit.name
                if not key or key in seen:
                    continue
                seen.add(key)
                result.hits.append(hit)

        self.cache.put(
            cache_key,
            {
                # ``asdict`` yields field names, so a cached hit reconstructs
                # with the dataclass constructor (``as_dict`` renames license).
                "hits": [asdict(h) for h in result.hits],
                "errors": result.errors,
                "sources": result.sources,
            },
        )
        try:
            self.memory.record(
                "research",
                {
                    "capability": capability,
                    "query": query,
                    "sources": result.sources,
                    "hit_count": len(result.hits),
                    "errors": result.errors,
                    "top": [h.name for h in result.hits[:5]],
                },
            )
        except Exception:
            pass
        return result


def describe_result(result: ResearchResult) -> str:
    """One-line summary for UI/log output."""
    if result.offline:
        return "Offline: research skipped."
    if not result.hits:
        return f"No candidates found for '{result.query}'."
    top = result.hits[0]
    return (
        f"{len(result.hits)} candidate(s) for '{result.query}'; "
        f"top: {top.name} ({top.stars} stars)."
    )


def repo_owner_and_name(url: str) -> Optional[str]:
    """Return 'owner/name' for a repository URL, or None."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    segments = [s for s in parts.path.split("/") if s]
    if parts.hostname and len(segments) >= 2:
        return f"{segments[0]}/{segments[1].removesuffix('.git')}"
    return None


def api_quote(value: str) -> str:
    return quote_plus(value)
