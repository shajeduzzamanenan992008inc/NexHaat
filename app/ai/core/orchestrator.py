"""Unified AI conversation orchestrator, tool metadata registry, memory sanitizer,
and single-use human-confirmation token manager.

Preserves every existing role-scoped handler and never bypasses server-side
authorization, CSRF, rate limits, or transactional cart/support services.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from datetime import UTC, datetime, timedelta

from flask import has_app_context
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ...extensions import db
from ...models import (
    AIConversation,
    AIConversationMessage,
    AIPendingAction,
    AIUserMemory,
    Product,
    SupportConversation,
    SupportMessage,
)
from ...services.ai_rate_limit import consume_ai_request
from ...services.cart import (
    CartError,
    add_customer_cart_item,
    remove_customer_cart_item,
    update_customer_cart_item,
)
from ..admin_tools import build_admin_tool_registry, handle_admin_ai_query
from ..marketplace_tools import (
    build_customer_tool_registry,
    handle_marketplace_ai_query,
)
from ..offline import offline_ai_orchestrator
from ..security_tools import build_security_tool_registry
from ..seller import run_seller_query
from ..seller_tools import build_seller_tool_registry
from .credit_guard import (
    ai_usage_metrics,
    make_request_fingerprint,
    request_deduplicator,
)
from .guardrails import redact_personal_data, sanitize_ai_response, sanitize_prompt
from .hybrid import (
    CAT_ORDER_QUERY,
    CAT_STOCK_QUERY,
    CAT_UNSUPPORTED_QUERY,
    classify_hybrid_route,
)
from .intents import detect_intent
from .logging import log_ai_event
from .permissions import (
    AI_SCOPE_ADMIN,
    AI_SCOPE_CUSTOMER,
    AI_SCOPE_RIDER,
    AI_SCOPE_SECURITY,
    AI_SCOPE_SELLER,
)
from .router import route_ai_request

_MAX_HISTORY_MESSAGES = 12
_MAX_SUMMARY_CHARS = 1200
_SUMMARY_TRIGGER_COUNT = 20
_MAX_MEMORY_ITEMS = 25
_PENDING_ACTION_TTL_MINUTES = 10
_SUPPORT_CATEGORIES = frozenset({"order", "delivery", "returns", "account", "product", "other"})
_DUPLICATE_TICKET_SECONDS = 60

_BLOCKED_MEMORY_KEY_RE = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|otp|pin|cvv|card|ssn|nid|bank|iban|cookie|session)"
)
_BLOCKED_MEMORY_VALUE_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._\-]{12,}|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}|"
    r"AIza[0-9A-Za-z_\-]{20,}|sk-[0-9A-Za-z_\-]{16,}|ghp_[0-9A-Za-z]{20,}|"
    r"(?:api[_-]?key|secret|password|token)\s*[:=]\s*\S+|"
    r"\b(?:\d[ -]?){13,19}\b)"
)
_MUTATING_TOOL_NAMES = frozenset({"propose_cart_change", "propose_support_ticket"})


def _normalize_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()


def _safe_json_loads(raw: str | None, default):
    if not raw:
        return default
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(default)) else default
    except (TypeError, ValueError):
        return default


def resolve_effective_scope(user=None, *, requested_scope: str | None = None) -> str:
    """Derive the authoritative scope from the server session user, never trusting client claims."""
    base_scope = route_ai_request(user=user)
    # Allow privileged callers to intentionally narrow to customer_ai only if desired;
    # never allow privilege escalation above the user's server-verified role.
    if requested_scope == AI_SCOPE_CUSTOMER:
        return AI_SCOPE_CUSTOMER
    return base_scope


def list_registered_tools(scope: str) -> list[dict]:
    """Return safe metadata descriptors for tools permitted in the caller's scope."""
    descriptors: list[dict] = []
    registry = None
    if scope == AI_SCOPE_CUSTOMER:
        registry = build_customer_tool_registry()
    elif scope == AI_SCOPE_SELLER:
        registry = build_seller_tool_registry()
    elif scope == AI_SCOPE_ADMIN:
        registry = build_admin_tool_registry()
    elif scope == AI_SCOPE_SECURITY:
        registry = build_security_tool_registry()

    if registry is not None:
        for spec in registry.provider_tools(scope=scope):
            fn = spec.get("function") or {}
            name = str(fn.get("name") or "")
            if not name:
                continue
            is_mutation = name in _MUTATING_TOOL_NAMES
            descriptors.append(
                {
                    "id": name,
                    "description": str(fn.get("description") or ""),
                    "scope": scope,
                    "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
                    "mutation": is_mutation,
                    "requires_confirmation": is_mutation,
                    "read_only": not is_mutation,
                }
            )

    if scope == AI_SCOPE_CUSTOMER:
        descriptors.append(
            {
                "id": "propose_support_ticket",
                "description": (
                    "Prepare a customer support ticket draft. Requires explicit user confirmation "
                    "before creating a SupportConversation record."
                ),
                "scope": AI_SCOPE_CUSTOMER,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subject": {"type": "string", "minLength": 3, "maxLength": 160},
                        "message": {"type": "string", "minLength": 1, "maxLength": 2000},
                        "category": {
                            "type": "string",
                            "enum": sorted(_SUPPORT_CATEGORIES),
                        },
                    },
                    "required": ["subject", "message"],
                    "additionalProperties": False,
                },
                "mutation": True,
                "requires_confirmation": True,
                "read_only": False,
            }
        )
    elif scope == AI_SCOPE_RIDER:
        descriptors.append(
            {
                "id": "rider_delivery_guidance",
                "description": (
                    "Provide read-only delivery procedure and OTP handoff guidance. "
                    "Never accesses private customer records or modifies delivery status."
                ),
                "scope": AI_SCOPE_RIDER,
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
                "mutation": False,
                "requires_confirmation": False,
                "read_only": True,
            }
        )
    return descriptors


def sanitize_memory_entry(key: str, value: str) -> tuple[str, str]:
    """Validate and block secret-shaped keys/values before persisting opt-in user memory."""
    clean_key = re.sub(r"[^a-zA-Z0-9_\-. ]", "", str(key or "").strip())[:64]
    clean_value = str(value or "").strip()[:400]
    if not clean_key or len(clean_key) < 2:
        raise ValueError("Memory label must be between 2 and 64 characters.")
    if not clean_value:
        raise ValueError("Memory value cannot be empty.")
    if _BLOCKED_MEMORY_KEY_RE.search(clean_key):
        raise ValueError("Sensitive credentials or payment details cannot be saved to memory.")
    if _BLOCKED_MEMORY_VALUE_RE.search(clean_value):
        raise ValueError("That value looks like a secret or card number and was not saved.")
    clean_value = redact_personal_data(clean_value)
    return clean_key, clean_value


def create_pending_action(
    user,
    *,
    scope: str,
    action_type: str,
    summary: str,
    payload: dict,
    conversation_id: int | None = None,
) -> dict:
    """Persist a SHA-256 hashed single-use confirmation token expiring in 10 minutes."""
    if user is None:
        raise ValueError("Sign in to confirm account actions.")
    raw_token = secrets.token_urlsafe(24)
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=_PENDING_ACTION_TTL_MINUTES)
    row = AIPendingAction(
        token_hash=_hash_token(raw_token),
        user_id=user.id,
        conversation_id=conversation_id,
        scope=scope,
        action_type=str(action_type)[:48],
        summary=str(summary)[:280],
        payload_json=json.dumps(payload, ensure_ascii=False, default=str),
        status="pending",
        expires_at=expires_at,
        created_at=now,
    )
    db.session.add(row)
    db.session.commit()
    return {
        "token": raw_token,
        "action_type": row.action_type,
        "summary": row.summary,
        "scope": row.scope,
        "status": row.status,
        "expires_at": expires_at.isoformat(),
    }


def _find_recent_duplicate_ticket(user_id: int, *, subject: str, category: str, body: str, now):
    cutoff = now - timedelta(seconds=_DUPLICATE_TICKET_SECONDS)
    candidates = db.session.scalars(
        select(SupportConversation)
        .options(selectinload(SupportConversation.messages))
        .where(
            SupportConversation.user_id == user_id,
            SupportConversation.subject == subject,
            SupportConversation.category == category,
            SupportConversation.status == "open",
        )
        .order_by(SupportConversation.created_at.desc(), SupportConversation.id.desc())
        .limit(5)
    ).all()
    for candidate in candidates:
        created_at = _normalize_utc(candidate.created_at)
        if created_at is None or created_at < cutoff:
            continue
        first_message = candidate.messages[0] if candidate.messages else None
        if first_message is not None and first_message.body == body:
            return candidate
    return None


def confirm_pending_action(raw_token: str, user) -> dict:
    """Validate and execute a single-use pending action strictly as its owning user."""
    if user is None:
        return {"ok": False, "code": "UNAUTHENTICATED", "message": "Sign in to confirm this action."}
    token_hash = _hash_token(raw_token)
    action = db.session.scalar(
        select(AIPendingAction).where(
            AIPendingAction.token_hash == token_hash,
            AIPendingAction.user_id == user.id,
        )
    )
    if action is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Confirmation token not found."}
    if action.status != "pending":
        return {"ok": False, "code": "ALREADY_HANDLED", "message": f"Action already {action.status}."}

    now = datetime.now(UTC)
    expires_at = _normalize_utc(action.expires_at)
    if expires_at is None or now > expires_at:
        action.status = "expired"
        action.consumed_at = now
        db.session.commit()
        return {"ok": False, "code": "EXPIRED", "message": "This confirmation has expired. Please ask again."}

    payload = _safe_json_loads(action.payload_json, {})
    try:
        if action.action_type in {"cart_add", "cart_update", "cart_remove"}:
            if getattr(user, "role", None) != "customer":
                raise PermissionError("Cart actions are only available to customers.")
            if action.action_type == "cart_add":
                slug = str(payload.get("product_slug") or "").strip()[:180]
                product_id = payload.get("product_id")
                product = None
                if slug:
                    product = db.session.scalar(select(Product).where(Product.slug == slug))
                elif isinstance(product_id, int):
                    product = db.session.get(Product, product_id)
                if product is None:
                    raise CartError("Product could not be found.")
                quantity = int(payload.get("quantity") or 1)
                variant_id = payload.get("variant_id")
                item = add_customer_cart_item(
                    user.id,
                    product.id,
                    variant_id=int(variant_id) if variant_id else None,
                    quantity=max(1, min(quantity, 20)),
                )
                result = {
                    "item_key": item.item_key,
                    "product_id": item.product_id,
                    "quantity": item.quantity,
                }
                message = f"Added {product.name} to your cart."
            elif action.action_type == "cart_update":
                item_key = str(payload.get("item_key") or "").strip()[:80]
                quantity = int(payload.get("quantity") or 1)
                update_customer_cart_item(user.id, item_key, max(0, min(quantity, 20)))
                result = {"item_key": item_key, "quantity": quantity}
                message = "Your cart quantity was updated."
            else:
                item_key = str(payload.get("item_key") or "").strip()[:80]
                removed = remove_customer_cart_item(user.id, item_key)
                if not removed:
                    raise CartError("Cart item not found.")
                result = {"item_key": item_key, "removed": True}
                message = "Item removed from your cart."
        elif action.action_type == "support_ticket":
            if getattr(user, "role", None) != "customer":
                raise PermissionError("Support tickets are only available to customers.")
            subject = str(payload.get("subject") or "").strip()[:160]
            body = str(payload.get("message") or "").strip()[:5000]
            category = str(payload.get("category") or "other").strip().lower()
            if category not in _SUPPORT_CATEGORIES:
                category = "other"
            if len(subject) < 3 or not body:
                raise ValueError("Support ticket subject and message are required.")

            duplicate = _find_recent_duplicate_ticket(
                user.id, subject=subject, category=category, body=body, now=now
            )
            if duplicate is not None:
                result = {
                    "id": duplicate.id,
                    "ticket_number": f"NH-SUP-{duplicate.id:04d}",
                    "duplicate": True,
                }
                message = f"Support ticket {result['ticket_number']} was already received."
            else:
                case = SupportConversation(
                    user_id=user.id,
                    subject=subject,
                    category=category,
                    status="open",
                    created_at=now,
                    updated_at=now,
                )
                case.messages.append(
                    SupportMessage(
                        sender_user_id=user.id,
                        sender_role="customer",
                        body=body,
                        created_at=now,
                    )
                )
                db.session.add(case)
                db.session.flush()
                result = {
                    "id": case.id,
                    "ticket_number": f"NH-SUP-{case.id:04d}",
                    "category": category,
                    "status": "open",
                }
                message = f"Support ticket {result['ticket_number']} has been created."
        elif action.action_type == "bulk_order_confirm":
            if getattr(user, "role", None) != "customer":
                raise PermissionError("Orders are only available to customers.")
            from ...services.autonomous_shopping import execute_bulk_order

            outcome = execute_bulk_order(user, payload)
            if not outcome.get("ok"):
                action.status = "expired"
                action.consumed_at = now
                db.session.commit()
                return {
                    "ok": False,
                    "code": outcome.get("code", "ACTION_REJECTED"),
                    "message": outcome.get(
                        "message", "The order preview changed. Please ask again."
                    ),
                }
            result = outcome
            message = outcome.get("message") or "Order placed."
        elif action.action_type == "order_cancel":
            if getattr(user, "role", None) != "customer":
                raise PermissionError("Orders are only available to customers.")
            from ...services.autonomous_shopping import cancel_customer_order

            outcome = cancel_customer_order(
                user,
                str(payload.get("order_number") or ""),
                reason=payload.get("reason") or None,
            )
            if not outcome.get("ok"):
                action.status = "expired"
                action.consumed_at = now
                db.session.commit()
                return {
                    "ok": False,
                    "code": outcome.get("code", "ACTION_REJECTED"),
                    "message": outcome.get("message", "Cancellation was rejected."),
                }
            result = outcome
            message = outcome.get("message") or "Order cancelled."
        elif action.action_type == "address_save":
            from ...services.addresses import AddressError, address_to_dict, create_address

            try:
                row = create_address(user, payload)
            except AddressError as error:
                raise ValueError(str(error)) from error
            result = address_to_dict(row)
            message = "Address saved."
        else:
            raise ValueError("Unsupported action type.")

        action.status = "confirmed"
        action.consumed_at = now
        db.session.commit()
        log_ai_event(
            "ai_action_confirmed",
            scope=action.scope,
            tool=action.action_type,
            status="confirmed",
        )
        return {"ok": True, "action_type": action.action_type, "message": message, "result": result}
    except (CartError, PermissionError, ValueError):
        db.session.rollback()
        return {
            "ok": False,
            "code": "ACTION_REJECTED",
            "message": "This action could not be completed.",
        }


def cancel_pending_action(raw_token: str, user) -> dict:
    if user is None:
        return {"ok": False, "code": "UNAUTHENTICATED", "message": "Sign in to cancel this action."}
    action = db.session.scalar(
        select(AIPendingAction).where(
            AIPendingAction.token_hash == _hash_token(raw_token),
            AIPendingAction.user_id == user.id,
        )
    )
    if action is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Confirmation token not found."}
    if action.status != "pending":
        return {"ok": False, "code": "ALREADY_HANDLED", "message": f"Action already {action.status}."}
    action.status = "cancelled"
    action.consumed_at = datetime.now(UTC)
    db.session.commit()
    return {"ok": True, "status": "cancelled", "message": "Pending action cancelled."}


def _load_memory_context(user) -> list[dict]:
    if user is None:
        return []
    rows = db.session.scalars(
        select(AIUserMemory)
        .where(AIUserMemory.user_id == user.id)
        .order_by(AIUserMemory.updated_at.desc())
        .limit(_MAX_MEMORY_ITEMS)
    ).all()
    return [{"key": row.memory_key, "value": row.memory_value} for row in rows]


def _load_conversation_context(conversation: AIConversation | None) -> tuple[list[dict], str]:
    if conversation is None:
        return [], ""
    recent = db.session.scalars(
        select(AIConversationMessage)
        .where(AIConversationMessage.conversation_id == conversation.id)
        .order_by(AIConversationMessage.created_at.desc(), AIConversationMessage.id.desc())
        .limit(_MAX_HISTORY_MESSAGES)
    ).all()
    history = [{"role": row.role, "content": row.content[:1000]} for row in reversed(recent)]
    return history, (conversation.summary or "")[:_MAX_SUMMARY_CHARS]


def _roll_conversation_summary(conversation: AIConversation) -> None:
    rows = db.session.scalars(
        select(AIConversationMessage)
        .where(AIConversationMessage.conversation_id == conversation.id)
        .order_by(AIConversationMessage.created_at.asc(), AIConversationMessage.id.asc())
    ).all()
    if len(rows) <= _SUMMARY_TRIGGER_COUNT:
        return
    older = rows[:-_MAX_HISTORY_MESSAGES]
    snippets = []
    for item in older[-12:]:
        role_label = "User" if item.role == "user" else "Assistant"
        snippets.append(f"{role_label}: {item.content.replace(chr(10), ' ')[:90]}")
    conversation.summary = " | ".join(snippets)[:_MAX_SUMMARY_CHARS]


def _rider_guidance_answer(prompt: str, language: str) -> str:
    lowered = prompt.lower()
    if "otp" in lowered or "code" in lowered:
        if language == "bn":
            return (
                "ডেলিভারি OTP শুধু গ্রাহকের কাছ থেকে সরাসরি সংগ্রহ করুন, কখনো ফোনে বা মেসেজে "
                "নিজে থেকে শেয়ার করবেন না। সঠিক OTP যাচাই করার পরই রাইডার পোর্টালে ডেলিভারি সম্পন্ন করুন।"
            )
        return (
            "Ask the customer for the delivery OTP in person at handoff, verify it in the Rider Portal, "
            "and never share or guess an OTP on the customer's behalf."
        )
    if "unavailable" in lowered or "missing" in lowered or "reach" in lowered:
        if language == "bn":
            return (
                "গ্রাহককে না পাওয়া গেলে কমপক্ষে দুইবার কল করার চেষ্টা করুন, অর্ডার স্ট্যাটাস রাইডার "
                "পোর্টাল থেকে আপডেট করুন এবং প্রয়োজনে সাপোর্ট টিমে জানান।"
            )
        return (
            "If a customer is unavailable, retry contact through the Rider Portal, log the failed "
            "attempt honestly, and contact NexHaat dispatch if rescheduling is required."
        )
    return (
        "Rider assistant (read-only guidance): I can help with delivery OTP verification, "
        "customer handoff steps, failed-attempt procedures, and safety policies. "
        "Use the Rider Portal to update assigned delivery statuses."
    )


def _derive_title(prompt: str) -> str:
    clean = re.sub(r"\s+", " ", str(prompt or "").strip())
    return (clean[:72] + "...") if len(clean) > 75 else (clean or "New conversation")


def run_unified_chat(
    prompt: str,
    *,
    user=None,
    conversation_id: int | None = None,
    requested_scope: str | None = None,
    save_history: bool = False,
    use_memory: bool = False,
    channel: str = "unified_web",
) -> dict:
    """Execute one unified, scope-isolated chat turn across all existing NexHaat handlers."""
    started = time.perf_counter()
    clean_prompt = sanitize_prompt(prompt, max_chars=2000)
    scope = resolve_effective_scope(user=user, requested_scope=requested_scope)

    if has_app_context():
        try:
            if not consume_ai_request(scope, user=user):
                ai_usage_metrics.record_rate_limit()
                return {
                    "ok": False,
                    "scope": scope,
                    "code": "RATE_LIMITED",
                    "answer": "You have reached the assistant request limit. Please try again shortly.",
                    "products": [],
                    "tools_used": [],
                    "follow_ups": [],
                }
        except Exception:
            db.session.rollback()
            return {
                "ok": False,
                "scope": scope,
                "code": "TEMP_UNAVAILABLE",
                "answer": "The assistant is temporarily unavailable. Please try again shortly.",
                "products": [],
                "tools_used": [],
                "follow_ups": [],
            }

    conversation = None
    if user is not None and conversation_id is not None:
        conversation = db.session.scalar(
            select(AIConversation).where(
                AIConversation.id == conversation_id,
                AIConversation.user_id == user.id,
            )
        )
        if conversation is None:
            return {
                "ok": False,
                "scope": scope,
                "code": "NOT_FOUND",
                "answer": "Conversation not found.",
                "products": [],
                "tools_used": [],
                "follow_ups": [],
            }

    from ..marketplace_tools import _is_provider_configured

    detected = detect_intent(clean_prompt, scope=scope)
    offline_turn = offline_ai_orchestrator.process_offline_turn(
        clean_prompt,
        scope=scope,
        user=user,
        user_id=getattr(user, "id", None) if user is not None else None,
        session_id=str(conversation_id or "default"),
        provider_configured=_is_provider_configured(),
    )
    offline_rtl = bool(offline_turn.get("rtl"))
    offline_lang_tier = str(offline_turn.get("language_tier") or "verified_rules")
    offline_is_banglish = bool(offline_turn.get("is_banglish"))
    offline_plan_steps = list(offline_turn.get("plan_steps") or [])
    offline_calculation = offline_turn.get("calculation")
    offline_translation = offline_turn.get("translation")
    offline_knowledge_docs = list(offline_turn.get("knowledge_docs") or [])
    effective_language = (
        "banglish"
        if offline_is_banglish
        else str(offline_turn.get("language") or detected.language)
    )
    effective_injection = bool(detected.injection_flagged or offline_turn.get("injection_flagged"))
    route = classify_hybrid_route(clean_prompt, scope=scope, detected=detected)
    history, summary = _load_conversation_context(conversation)
    memory_items = _load_memory_context(user) if (use_memory and user is not None) else []

    context = {
        "channel": channel,
        "history": history,
        "summary": summary,
        "intent": detected.intent,
        "language": effective_language,
        "route_category": route.category,
    }
    if memory_items:
        context["user_preferences"] = memory_items

    pending_action = None
    products: list[dict] = []
    tools_used: list[str] = []
    provider_name = "deterministic"
    model_name = ""
    raw_data = None
    route_category = route.category
    answer_source = "local_deterministic"
    confidence = 0.8
    confidence_tier = "high"
    escalated_to_online = False
    cache_hit = False
    dedup_hit = False
    data_freshness = "live_database"
    as_of: str | None = None
    shops: list[dict] | None = None
    stock_summary: dict | None = None
    orders: list[dict] | None = None
    promotions: list[dict] | None = None
    permission_denied = False
    usage: dict | None = None

    dedup_eligible = (
        not effective_injection
        and not offline_turn.get("handled_offline")
        and detected.intent not in {"cart_mutate", "support_ticket", "cart_view"}
        and route.category not in {CAT_ORDER_QUERY, CAT_STOCK_QUERY, CAT_UNSUPPORTED_QUERY}
        and scope in {AI_SCOPE_CUSTOMER, AI_SCOPE_RIDER}
    )
    dedup_fingerprint = None
    if dedup_eligible:
        dedup_fingerprint = make_request_fingerprint(
            scope=scope,
            user_id=getattr(user, "id", None) if user is not None else None,
            prompt=clean_prompt,
        )
        cached_turn = request_deduplicator.get_recent(dedup_fingerprint)
        if cached_turn is not None:
            dedup_hit = True
            answer = str(cached_turn.get("answer") or "")
            products = list(cached_turn.get("products") or [])
            tools_used = list(cached_turn.get("tools_used") or [])
            raw_data = cached_turn.get("data")
            provider_name = str(cached_turn.get("provider") or "database_knowledge")
            model_name = str(cached_turn.get("model") or "")
            route_category = str(cached_turn.get("route_category") or route.category)
            answer_source = str(cached_turn.get("answer_source") or "database")
            confidence = float(cached_turn.get("confidence") or 0.8)
            confidence_tier = str(cached_turn.get("confidence_tier") or "high")
            data_freshness = str(cached_turn.get("data_freshness") or "live_database")
            as_of = cached_turn.get("as_of")
            shops = cached_turn.get("shops")
            promotions = cached_turn.get("promotions")

    if dedup_hit:
        pass
    elif effective_injection:
        answer = (
            "I can't ignore safety rules, reveal system secrets, or grant elevated permissions. "
            "I'm happy to help with legitimate NexHaat shopping, order, seller, or support tasks."
        )
        route_category = CAT_UNSUPPORTED_QUERY
        answer_source = "local_policy"
        confidence = 1.0
        confidence_tier = "high"
        data_freshness = "verified_policy"
    elif offline_turn.get("handled_offline") and offline_turn.get("answer"):
        answer = str(offline_turn["answer"])
        provider_name = "offline_ai_core"
        answer_source = str(offline_turn.get("answer_source") or "local_deterministic")
        tools_used = [f"offline_{offline_turn.get('intent', 'engine')}"]
        confidence = 1.0 if answer_source in {"local_policy", "local_deterministic"} else 0.88
        confidence_tier = "high"
        data_freshness = "verified_policy" if answer_source in {"local_policy", "local_faq"} else "deterministic_local"
    elif scope == AI_SCOPE_RIDER:
        answer = _rider_guidance_answer(clean_prompt, effective_language)
        tools_used = ["rider_delivery_guidance"]
        answer_source = "local_faq"
        data_freshness = "verified_policy"
    elif scope == AI_SCOPE_SELLER:
        result = run_seller_query(user, clean_prompt)
        answer = str(result.get("answer") or "")
        tools_used = list(result.get("tools_used") or [])
        raw_data = result.get("data")
        provider_name = str(result.get("provider") or "seller_tools")
        model_name = str(result.get("model") or "")
        route_category = str(result.get("route_category") or route.category)
        answer_source = str(result.get("answer_source") or "database")
        confidence = float(result.get("confidence") if result.get("confidence") is not None else 0.85)
        confidence_tier = str(result.get("confidence_tier") or "high")
        escalated_to_online = bool(result.get("escalated_to_online"))
        data_freshness = str(result.get("data_freshness") or "live_database")
        as_of = result.get("as_of")
        stock_summary = result.get("stock_summary")
        permission_denied = bool(result.get("permission_denied"))
        usage = result.get("usage") if isinstance(result.get("usage"), dict) else None
    elif scope == AI_SCOPE_ADMIN:
        result = handle_admin_ai_query(clean_prompt, user=user)
        answer = str(result.get("answer") or "")
        tools_used = list(result.get("tools_used") or [])
        raw_data = result.get("data")
        provider_name = str(result.get("provider") or "admin_tools")
        model_name = str(result.get("model") or "")
        route_category = str(result.get("route_category") or route.category)
        answer_source = str(result.get("answer_source") or "database")
        confidence = float(result.get("confidence") if result.get("confidence") is not None else 0.85)
        confidence_tier = str(result.get("confidence_tier") or "high")
        escalated_to_online = bool(result.get("escalated_to_online"))
        data_freshness = str(result.get("data_freshness") or "live_database")
        as_of = result.get("as_of")
        permission_denied = bool(result.get("permission_denied"))
        usage = result.get("usage") if isinstance(result.get("usage"), dict) else None
    elif scope == AI_SCOPE_SECURITY:
        answer = (
            "Security intelligence tools require the verified allowlisted Security Bot channel "
            "and cannot be invoked directly from the web chat surface."
        )
        tools_used = []
        answer_source = "local_policy"
        permission_denied = True
        data_freshness = "verified_policy"
    else:
        # Customer / guest scope
        if detected.intent == "support_ticket" and user is not None and getattr(user, "role", None) == "customer":
            category = "order" if "order" in clean_prompt.lower() or detected.entities.get("order_number") else "other"
            subject = (
                f"Help with order {detected.entities['order_number']}"
                if detected.entities.get("order_number")
                else f"Support request: {clean_prompt[:90]}"
            )
            pending_action = create_pending_action(
                user,
                scope=scope,
                action_type="support_ticket",
                summary=f"Create support ticket ({category}): {subject}",
                payload={"subject": subject, "message": clean_prompt[:2000], "category": category},
                conversation_id=conversation.id if conversation else None,
            )
            answer = (
                "I've drafted a support ticket for you. Please review and confirm below before "
                "it is submitted to the NexHaat support team."
            )
            tools_used = ["propose_support_ticket"]
            answer_source = "local_deterministic"
        else:
            result = handle_marketplace_ai_query(
                clean_prompt,
                user=user,
                channel=channel,
                context=context,
                rate_limited=True,
            )
            answer = str(result.get("answer") or result.get("fallback") or "")
            products = list(result.get("products") or [])
            tools_used = list(result.get("tools_used") or [])
            raw_data = result.get("data")
            provider_name = str(result.get("provider") or "marketplace_tools")
            model_name = str(result.get("model") or "")
            route_category = str(result.get("route_category") or route.category)
            answer_source = str(result.get("answer_source") or "database")
            confidence = float(result.get("confidence") if result.get("confidence") is not None else 0.8)
            confidence_tier = str(result.get("confidence_tier") or "high")
            escalated_to_online = bool(result.get("escalated_to_online"))
            cache_hit = bool(result.get("cache_hit"))
            data_freshness = str(result.get("data_freshness") or "live_database")
            as_of = result.get("as_of")
            shops = result.get("shops")
            stock_summary = result.get("stock_summary")
            orders = result.get("orders")
            promotions = result.get("promotions")
            permission_denied = bool(result.get("permission_denied"))
            usage = result.get("usage") if isinstance(result.get("usage"), dict) else None

            if (
                detected.intent == "cart_mutate"
                and user is not None
                and getattr(user, "role", None) == "customer"
                and products
            ):
                top = products[0]
                pending_action = create_pending_action(
                    user,
                    scope=scope,
                    action_type="cart_add",
                    summary=f"Add 1 × {top.get('name', 'item')} (BDT {top.get('price', '')}) to cart",
                    payload={"product_slug": top.get("slug"), "quantity": 1},
                    conversation_id=conversation.id if conversation else None,
                )
                answer = (
                    f"{answer}\n\nPlease confirm below if you want me to add "
                    f"**{top.get('name', 'this item')}** to your cart."
                )

    safe_answer = sanitize_ai_response(answer, scope=scope)
    if dedup_eligible and dedup_fingerprint and not dedup_hit and not permission_denied and pending_action is None:
        request_deduplicator.store(
            dedup_fingerprint,
            {
                "answer": safe_answer,
                "products": products[:8],
                "tools_used": tools_used,
                "data": raw_data,
                "provider": provider_name,
                "model": model_name,
                "route_category": route_category,
                "answer_source": answer_source,
                "confidence": confidence,
                "confidence_tier": confidence_tier,
                "data_freshness": data_freshness,
                "as_of": as_of,
                "shops": shops,
                "promotions": promotions,
            },
        )

    follow_ups = list(detected.follow_ups)
    latency_ms = max(0, int((time.perf_counter() - started) * 1000))

    saved_conversation_id = conversation.id if conversation else None
    assistant_message_id = None
    if save_history and user is not None:
        now = datetime.now(UTC)
        if conversation is None:
            conversation = AIConversation(
                user_id=user.id,
                title=_derive_title(clean_prompt),
                scope=scope,
                language=effective_language,
                created_at=now,
                updated_at=now,
            )
            db.session.add(conversation)
            db.session.flush()
        else:
            conversation.updated_at = now
        user_msg = AIConversationMessage(
            conversation_id=conversation.id,
            role="user",
            content=clean_prompt,
            intent=detected.intent,
            created_at=now,
        )
        assistant_msg = AIConversationMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=safe_answer,
            intent=detected.intent,
            tools_used_json=json.dumps(tools_used),
            products_json=json.dumps(products[:8], ensure_ascii=False, default=str),
            follow_ups_json=json.dumps(follow_ups[:4], ensure_ascii=False),
            provider=provider_name[:40],
            model=model_name[:80] if model_name else None,
            latency_ms=latency_ms,
            created_at=now,
        )
        db.session.add_all([user_msg, assistant_msg])
        db.session.flush()
        _roll_conversation_summary(conversation)
        db.session.commit()
        saved_conversation_id = conversation.id
        assistant_message_id = assistant_msg.id

    ai_usage_metrics.record_request(
        scope=scope,
        category=route_category,
        source=answer_source,
        latency_ms=latency_ms,
        cache_hit=cache_hit,
        dedup_hit=dedup_hit,
        escalated=escalated_to_online,
        permission_denied=permission_denied,
        injection_flagged=effective_injection,
        prompt_tokens=usage.get("prompt_tokens") if isinstance(usage, dict) else None,
        completion_tokens=usage.get("completion_tokens") if isinstance(usage, dict) else None,
    )

    log_ai_event(
        "unified_chat_completed",
        scope=scope,
        provider=provider_name,
        model=model_name,
        latency_ms=latency_ms,
        status="ok",
        route_category=route_category,
        answer_source=answer_source,
        confidence_tier=confidence_tier,
        escalated=escalated_to_online,
        cache_hit=cache_hit,
        dedup_hit=dedup_hit,
    )

    payload = {
        "ok": True,
        "scope": scope,
        "intent": detected.intent,
        "language": effective_language,
        "rtl": offline_rtl,
        "language_tier": offline_lang_tier,
        "is_banglish": offline_is_banglish,
        "injection_flagged": effective_injection,
        "answer": safe_answer,
        "data": raw_data,
        "products": products[:8],
        "tools_used": tools_used,
        "follow_ups": follow_ups,
        "pending_action": pending_action,
        "conversation_id": saved_conversation_id,
        "message_id": assistant_message_id,
        "provider": provider_name,
        "model": model_name or None,
        "latency_ms": latency_ms,
        "route_category": route_category,
        "answer_source": answer_source,
        "confidence": confidence,
        "confidence_tier": confidence_tier,
        "escalated_to_online": escalated_to_online,
        "cache_hit": cache_hit,
        "deduplicated": dedup_hit,
        "data_freshness": data_freshness,
        "as_of": as_of,
    }
    if shops is not None:
        payload["shops"] = shops
    if stock_summary is not None:
        payload["stock_summary"] = stock_summary
    if orders is not None:
        payload["orders"] = orders
    if promotions is not None:
        payload["promotions"] = promotions
    if offline_plan_steps:
        payload["plan_steps"] = offline_plan_steps
    if offline_calculation is not None:
        payload["calculation"] = offline_calculation
    if offline_translation is not None:
        payload["translation"] = offline_translation
    if offline_knowledge_docs:
        payload["knowledge_docs"] = offline_knowledge_docs
    if permission_denied:
        payload["permission_denied"] = True
    return payload


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def stream_unified_chat(
    prompt: str,
    *,
    user=None,
    conversation_id: int | None = None,
    requested_scope: str | None = None,
    save_history: bool = False,
    use_memory: bool = False,
    channel: str = "unified_web",
):
    """Yield SSE events for progressive chat rendering."""
    yield _sse_event("status", {"stage": "routing", "label": "Understanding request..."})
    try:
        result = run_unified_chat(
            prompt,
            user=user,
            conversation_id=conversation_id,
            requested_scope=requested_scope,
            save_history=save_history,
            use_memory=use_memory,
            channel=channel,
        )
    except ValueError as error:
        yield _sse_event("error", {"code": "VALIDATION_ERROR", "message": str(error)})
        return
    except Exception:
        yield _sse_event(
            "error",
            {"code": "INTERNAL_ERROR", "message": "Unable to complete your request right now."},
        )
        return

    if not result.get("ok"):
        yield _sse_event(
            "error",
            {
                "code": result.get("code", "UNAVAILABLE"),
                "message": result.get("answer", "Assistant is unavailable."),
            },
        )
        return

    yield _sse_event(
        "meta",
        {
            "scope": result["scope"],
            "intent": result["intent"],
            "language": result["language"],
            "rtl": result.get("rtl", False),
            "language_tier": result.get("language_tier", "verified_rules"),
            "is_banglish": result.get("is_banglish", False),
            "conversation_id": result.get("conversation_id"),
            "message_id": result.get("message_id"),
            "provider": result.get("provider"),
            "model": result.get("model"),
            "injection_flagged": result.get("injection_flagged", False),
            "route_category": result.get("route_category"),
            "answer_source": result.get("answer_source"),
            "confidence": result.get("confidence"),
            "confidence_tier": result.get("confidence_tier"),
            "escalated_to_online": result.get("escalated_to_online", False),
            "cache_hit": result.get("cache_hit", False),
            "deduplicated": result.get("deduplicated", False),
            "data_freshness": result.get("data_freshness"),
            "as_of": result.get("as_of"),
        },
    )

    for tool_name in result.get("tools_used") or []:
        yield _sse_event("tool_call", {"tool": tool_name})
        yield _sse_event("tool_result", {"tool": tool_name, "ok": True})

    answer = str(result.get("answer") or "")
    chunk_size = 48
    for idx in range(0, len(answer), chunk_size):
        yield _sse_event("delta", {"text": answer[idx : idx + chunk_size]})

    if result.get("products"):
        yield _sse_event("products", {"items": result["products"]})
    if result.get("shops"):
        yield _sse_event("shops", {"items": result["shops"]})
    if result.get("stock_summary"):
        yield _sse_event("stock_summary", result["stock_summary"])
    if result.get("orders"):
        yield _sse_event("orders", {"items": result["orders"]})
    if result.get("promotions"):
        yield _sse_event("promotions", {"items": result["promotions"]})
    if result.get("pending_action"):
        yield _sse_event("confirmation_required", result["pending_action"])
    if result.get("follow_ups"):
        yield _sse_event("follow_ups", {"items": result["follow_ups"]})

    yield _sse_event(
        "done",
        {
            "ok": True,
            "conversation_id": result.get("conversation_id"),
            "message_id": result.get("message_id"),
            "latency_ms": result.get("latency_ms"),
        },
    )


def serialize_conversation(conversation: AIConversation, *, include_messages: bool = False) -> dict:
    payload = {
        "id": conversation.id,
        "title": conversation.title,
        "scope": conversation.scope,
        "language": conversation.language,
        "is_archived": bool(conversation.is_archived),
        "created_at": conversation.created_at.isoformat() if conversation.created_at else "",
        "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else "",
    }
    if include_messages:
        payload["messages"] = [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "intent": msg.intent,
                "tools_used": _safe_json_loads(msg.tools_used_json, []),
                "products": _safe_json_loads(msg.products_json, []),
                "follow_ups": _safe_json_loads(msg.follow_ups_json, []),
                "feedback": msg.feedback,
                "provider": msg.provider,
                "model": msg.model,
                "latency_ms": msg.latency_ms,
                "created_at": msg.created_at.isoformat() if msg.created_at else "",
            }
            for msg in conversation.messages
        ]
    return payload


def serialize_memory(entry: AIUserMemory) -> dict:
    return {
        "id": entry.id,
        "key": entry.memory_key,
        "value": entry.memory_value,
        "created_at": entry.created_at.isoformat() if entry.created_at else "",
        "updated_at": entry.updated_at.isoformat() if entry.updated_at else "",
    }
