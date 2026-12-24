"""Credit, token, cache, deduplication, and observability guardrails for Hybrid AI.

Pure stdlib so every policy can be unit-tested independently of Flask/SQLAlchemy.
Key guarantees:
- Live marketplace facts (stock, price, order, cart, inventory, private analytics)
  are NEVER served from cache as live truth (TTL = 0).
- Private/role-scoped entries include identity, role, and scope in the cache key.
- Token counters record ONLY actual usage returned by a provider (never fabricated).
- No prompts, PII, credentials, or secrets are stored in metrics or logs.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field


# Cache TTL defaults (seconds). Zero means NEVER cache as live truth.
DEFAULT_CACHE_TTLS: dict[str, int] = {
    "STOCK_QUERY": 0,
    "ORDER_QUERY": 0,
    "DATABASE_QUERY": 0,
    "COMPLEX_REASONING": 0,
    "MULTI_STEP_TASK": 0,
    "AMBIGUOUS_QUERY": 0,
    "UNSUPPORTED_QUERY": 0,
    "PRODUCT_SEARCH": 30,     # Short freshness for public catalog discovery only; price/stock always re-verified when mutated
    "SHOP_QUERY": 60,         # Public shop metadata only
    "POLICY_QUERY": 300,      # Marketplace policy text
    "FAQ_QUERY": 600,         # Static deterministic FAQ entries
    "GENERAL_KNOWLEDGE": 900, # Safe non-private general answers
}

# Categories that carry live mutable financial/inventory/private state.
NEVER_CACHE_CATEGORIES = frozenset({
    "STOCK_QUERY",
    "ORDER_QUERY",
    "CART_QUERY",
    "PRIVATE_ANALYTICS",
    "COMPLEX_REASONING",
    "MULTI_STEP_TASK",
})

# Cache namespaces mapped to invalidation triggers.
_PRICE_SENSITIVE_CATEGORIES = frozenset({"PRODUCT_SEARCH", "DATABASE_QUERY"})
_STOCK_SENSITIVE_CATEGORIES = frozenset({"STOCK_QUERY", "PRODUCT_SEARCH", "DATABASE_QUERY"})
_PRODUCT_SENSITIVE_CATEGORIES = frozenset({"PRODUCT_SEARCH", "SHOP_QUERY", "DATABASE_QUERY"})
_CATEGORY_SENSITIVE_CATEGORIES = frozenset({"PRODUCT_SEARCH", "DATABASE_QUERY"})


def make_scoped_cache_key(
    *,
    category: str,
    scope: str,
    role: str = "guest",
    user_id: int | str | None = None,
    normalized_query: str = "",
    language: str = "en",
    include_identity: bool = True,
) -> str:
    """Build a collision-resistant SHA-256 cache key isolating scope, role, and identity."""
    clean_query = " ".join(str(normalized_query or "").strip().lower().split())[:600]
    identity = str(user_id) if (include_identity and user_id is not None) else "public"
    raw = f"hybrid-v1|{category}|{scope}|{role}|{identity}|{language}|{clean_query}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def make_request_fingerprint(*, scope: str, user_id: int | str | None, prompt: str) -> str:
    """Build a short-window deduplication key for repeated identical requests."""
    clean = " ".join(str(prompt or "").strip().lower().split())[:1000]
    principal = f"user:{user_id}" if user_id is not None else "guest"
    return hashlib.sha256(f"dedup-v1|{scope}|{principal}|{clean}".encode("utf-8")).hexdigest()


@dataclass
class _CacheEntry:
    value: dict
    category: str
    expires_at: float
    created_at: float


class ScopedAICache:
    """Thread-safe bounded TTL cache with targeted stock/price/product invalidation."""

    def __init__(self, *, max_entries: int = 512, ttls: dict[str, int] | None = None):
        self._max_entries = max(16, int(max_entries))
        self._ttls = dict(DEFAULT_CACHE_TTLS)
        if ttls:
            for k, v in ttls.items():
                self._ttls[k] = 0 if k in NEVER_CACHE_CATEGORIES else max(0, int(v))
        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        self._version = 0

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def ttl_for(self, category: str) -> int:
        if category in NEVER_CACHE_CATEGORIES:
            return 0
        return max(0, int(self._ttls.get(category, 0)))

    def get(self, key: str, *, category: str) -> dict | None:
        if self.ttl_for(category) <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry.expires_at <= now or entry.category != category:
                self._entries.pop(key, None)
                return None
            self._entries.move_to_end(key)
            return dict(entry.value)

    def set(self, key: str, value: dict, *, category: str, ttl_override: int | None = None) -> bool:
        ttl = self.ttl_for(category)
        if ttl_override is not None:
            ttl = 0 if category in NEVER_CACHE_CATEGORIES else max(0, min(int(ttl_override), ttl or int(ttl_override)))
        if ttl <= 0:
            return False
        now = time.monotonic()
        with self._lock:
            if key in self._entries:
                self._entries.pop(key, None)
            self._entries[key] = _CacheEntry(
                value=dict(value),
                category=category,
                expires_at=now + ttl,
                created_at=now,
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return True

    def _invalidate_categories(self, categories: frozenset[str]) -> int:
        removed = 0
        with self._lock:
            to_delete = [k for k, v in self._entries.items() if v.category in categories]
            for k in to_delete:
                self._entries.pop(k, None)
                removed += 1
            self._version += 1
        return removed

    def invalidate_stock(self) -> int:
        return self._invalidate_categories(_STOCK_SENSITIVE_CATEGORIES)

    def invalidate_price(self) -> int:
        return self._invalidate_categories(_PRICE_SENSITIVE_CATEGORIES)

    def invalidate_products(self) -> int:
        return self._invalidate_categories(_PRODUCT_SENSITIVE_CATEGORIES)

    def invalidate_categories(self) -> int:
        return self._invalidate_categories(_CATEGORY_SENSITIVE_CATEGORIES)

    def invalidate_all(self) -> int:
        with self._lock:
            count = len(self._entries)
            self._entries.clear()
            self._version += 1
            return count


class RequestDeduplicator:
    """Prevents repeated identical requests from double-billing online AI providers."""

    def __init__(self, *, window_seconds: float = 8.0, max_entries: int = 256):
        self._window = max(1.0, float(window_seconds))
        self._max_entries = max(16, int(max_entries))
        self._entries: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._lock = threading.Lock()

    def get_recent(self, fingerprint: str) -> dict | None:
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(fingerprint)
            if item is None:
                return None
            expires_at, payload = item
            if expires_at <= now:
                self._entries.pop(fingerprint, None)
                return None
            self._entries.move_to_end(fingerprint)
            return dict(payload)

    def store(self, fingerprint: str, payload: dict) -> None:
        now = time.monotonic()
        with self._lock:
            self._entries[fingerprint] = (now + self._window, dict(payload))
            self._entries.move_to_end(fingerprint)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


@dataclass
class _BudgetBucket:
    window_start: float
    escalations: int = 0
    reported_tokens: int = 0


class TokenBudgetGuard:
    """Enforces per-user and global budgets for online AI escalations."""

    def __init__(
        self,
        *,
        user_hourly_escalations: int = 20,
        global_hourly_escalations: int = 500,
        user_hourly_token_cap: int = 40_000,
        global_hourly_token_cap: int = 500_000,
        window_seconds: float = 3600.0,
    ):
        self.user_hourly_escalations = max(1, int(user_hourly_escalations))
        self.global_hourly_escalations = max(1, int(global_hourly_escalations))
        self.user_hourly_token_cap = max(100, int(user_hourly_token_cap))
        self.global_hourly_token_cap = max(1000, int(global_hourly_token_cap))
        self.window_seconds = max(60.0, float(window_seconds))
        self._users: dict[str, _BudgetBucket] = {}
        self._global = _BudgetBucket(window_start=time.monotonic())
        self._lock = threading.Lock()

    def _roll(self, bucket: _BudgetBucket, now: float) -> None:
        if now - bucket.window_start >= self.window_seconds:
            bucket.window_start = now
            bucket.escalations = 0
            bucket.reported_tokens = 0

    def allow_escalation(self, user_key: str) -> tuple[bool, str]:
        now = time.monotonic()
        with self._lock:
            self._roll(self._global, now)
            if self._global.escalations >= self.global_hourly_escalations:
                return False, "global_escalation_limit"
            if self._global.reported_tokens >= self.global_hourly_token_cap:
                return False, "global_token_budget"

            user_bucket = self._users.get(user_key)
            if user_bucket is None:
                user_bucket = _BudgetBucket(window_start=now)
                self._users[user_key] = user_bucket
            else:
                self._roll(user_bucket, now)
            if user_bucket.escalations >= self.user_hourly_escalations:
                return False, "user_escalation_limit"
            if user_bucket.reported_tokens >= self.user_hourly_token_cap:
                return False, "user_token_budget"
            return True, "ok"

    def record_escalation(self, user_key: str, *, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        now = time.monotonic()
        total = max(0, int(prompt_tokens or 0)) + max(0, int(completion_tokens or 0))
        with self._lock:
            self._roll(self._global, now)
            self._global.escalations += 1
            self._global.reported_tokens += total
            bucket = self._users.get(user_key)
            if bucket is None:
                bucket = _BudgetBucket(window_start=now)
                self._users[user_key] = bucket
            else:
                self._roll(bucket, now)
            bucket.escalations += 1
            bucket.reported_tokens += total

    def reset(self) -> None:
        with self._lock:
            self._users.clear()
            self._global = _BudgetBucket(window_start=time.monotonic())


@dataclass
class AIUsageMetrics:
    """Thread-safe counters distinguishing measured metrics from estimates."""

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    total_requests: int = 0
    local_answers: int = 0
    database_answers: int = 0
    online_escalations: int = 0
    provider_errors: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    dedup_hits: int = 0
    rate_limit_events: int = 0
    authorization_denials: int = 0
    injection_blocked: int = 0
    total_latency_ms: int = 0
    reported_prompt_tokens: int = 0
    reported_completion_tokens: int = 0
    token_reports_count: int = 0
    by_category: dict[str, int] = field(default_factory=dict)
    by_scope: dict[str, int] = field(default_factory=dict)

    def record_request(
        self,
        *,
        scope: str,
        category: str,
        source: str,
        latency_ms: int = 0,
        cache_hit: bool = False,
        dedup_hit: bool = False,
        escalated: bool = False,
        provider_error: bool = False,
        permission_denied: bool = False,
        injection_flagged: bool = False,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
    ) -> None:
        with self._lock:
            self.total_requests += 1
            self.total_latency_ms += max(0, int(latency_ms or 0))
            self.by_category[category] = self.by_category.get(category, 0) + 1
            self.by_scope[scope] = self.by_scope.get(scope, 0) + 1
            if source == "database":
                self.database_answers += 1
                self.local_answers += 1
            elif source in {"local_faq", "local_policy", "local_deterministic", "local_fallback"}:
                self.local_answers += 1
            if escalated:
                self.online_escalations += 1
            if provider_error:
                self.provider_errors += 1
            if cache_hit:
                self.cache_hits += 1
            if dedup_hit:
                self.dedup_hits += 1
            if permission_denied:
                self.authorization_denials += 1
            if injection_flagged:
                self.injection_blocked += 1
            if isinstance(prompt_tokens, int) and prompt_tokens >= 0:
                self.reported_prompt_tokens += prompt_tokens
                self.token_reports_count += 1
            if isinstance(completion_tokens, int) and completion_tokens >= 0:
                self.reported_completion_tokens += completion_tokens

    def record_cache_miss(self) -> None:
        with self._lock:
            self.cache_misses += 1

    def record_rate_limit(self) -> None:
        with self._lock:
            self.rate_limit_events += 1

    def record_auth_denial(self) -> None:
        with self._lock:
            self.authorization_denials += 1

    def record_provider_error(self) -> None:
        with self._lock:
            self.provider_errors += 1

    def snapshot(self) -> dict:
        with self._lock:
            total_cache_lookups = self.cache_hits + self.cache_misses
            avg_latency = (
                round(self.total_latency_ms / self.total_requests, 1)
                if self.total_requests > 0
                else 0.0
            )
            cache_hit_rate = (
                round((self.cache_hits / total_cache_lookups) * 100.0, 1)
                if total_cache_lookups > 0
                else 0.0
            )
            local_ratio = (
                round((self.local_answers / self.total_requests) * 100.0, 1)
                if self.total_requests > 0
                else 0.0
            )
            return {
                "measurement_type": "measured_in_process",
                "token_source": "provider_reported_only",
                "total_requests": self.total_requests,
                "local_answers": self.local_answers,
                "database_answers": self.database_answers,
                "online_escalations": self.online_escalations,
                "local_answer_rate_percent": local_ratio,
                "provider_errors": self.provider_errors,
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                "cache_hit_rate_percent": cache_hit_rate,
                "deduplicated_hits": self.dedup_hits,
                "rate_limit_events": self.rate_limit_events,
                "authorization_denials": self.authorization_denials,
                "injection_blocked": self.injection_blocked,
                "average_latency_ms": avg_latency,
                "reported_prompt_tokens": self.reported_prompt_tokens,
                "reported_completion_tokens": self.reported_completion_tokens,
                "reported_total_tokens": self.reported_prompt_tokens + self.reported_completion_tokens,
                "token_reports_count": self.token_reports_count,
                "estimated_credit_savings": None,  # Never fabricate savings estimates.
                "by_category": dict(self.by_category),
                "by_scope": dict(self.by_scope),
            }

    def reset(self) -> None:
        with self._lock:
            self.total_requests = 0
            self.local_answers = 0
            self.database_answers = 0
            self.online_escalations = 0
            self.provider_errors = 0
            self.cache_hits = 0
            self.cache_misses = 0
            self.dedup_hits = 0
            self.rate_limit_events = 0
            self.authorization_denials = 0
            self.injection_blocked = 0
            self.total_latency_ms = 0
            self.reported_prompt_tokens = 0
            self.reported_completion_tokens = 0
            self.token_reports_count = 0
            self.by_category.clear()
            self.by_scope.clear()


# Shared process-local singletons (safe for tests via reset/invalidate methods).
hybrid_cache = ScopedAICache()
request_deduplicator = RequestDeduplicator()
token_budget_guard = TokenBudgetGuard()
ai_usage_metrics = AIUsageMetrics()


def invalidate_stock_cache() -> int:
    """Invalidate stock-sensitive cached entries after inventory changes."""
    return hybrid_cache.invalidate_stock()


def invalidate_price_cache() -> int:
    """Invalidate price-sensitive cached entries after pricing/discount changes."""
    return hybrid_cache.invalidate_price()


def invalidate_product_cache() -> int:
    """Invalidate product/shop cached entries after catalog updates."""
    return hybrid_cache.invalidate_products()
