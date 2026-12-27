"""Versioned JSON REST API routes for the unified NexHaat AI assistant."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime

from flask import Blueprint, Response, current_app, request, stream_with_context
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from ...ai.core.credit_guard import ai_usage_metrics
from ...ai.core.legacy_bridge import capability_catalog, legacy_ai_summary, legacy_module_catalog
from ...ai.core.orchestrator import (
    _MAX_MEMORY_ITEMS,
    cancel_pending_action,
    confirm_pending_action,
    list_registered_tools,
    resolve_effective_scope,
    run_unified_chat,
    sanitize_memory_entry,
    serialize_conversation,
    serialize_memory,
    stream_unified_chat,
)
from ...ai.core.permissions import AI_SCOPE_CUSTOMER
from ...ai.offline import LANGUAGE_REGISTRY, offline_ai_orchestrator
from ...extensions import db
from ...models import AIConversation, AIConversationMessage, AIUserMemory
from ...security import current_session_user
from ..errors import ApiError
from ..responses import created_response, success_response

ai_api = Blueprint("api_ai", __name__)


def _require_user():
    user = current_session_user()
    if user is None:
        raise ApiError("Sign in to manage saved AI conversations and memory.", "UNAUTHENTICATED", 401)
    return user


def _json_dict() -> dict:
    payload = request.get_json(silent=True)
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ApiError("The request body must be a JSON object.", "VALIDATION_ERROR", 422)
    return payload


@ai_api.get("/ai/capabilities")
def ai_capabilities():
    user = current_session_user()
    scope = resolve_effective_scope(user=user)
    provider = str(current_app.config.get("AI_PROVIDER") or "disabled").strip().lower()
    configured = bool(
        current_app.config.get("AI_ENABLED")
        and provider not in {"", "disabled", "none"}
        and current_app.config.get("AI_API_KEY")
        and current_app.config.get("AI_MODEL")
        and current_app.config.get("AI_BASE_URL")
    )
    offline_summary = offline_ai_orchestrator.capabilities_summary()
    caps_summary = offline_summary.get("capabilities", {})
    offline_ready = bool(caps_summary.get("ready_count", 0) > 0)
    return success_response(
        {
            "authenticated": user is not None,
            "scope": scope,
            "provider_configured": configured,
            "streaming": True,
            "history_opt_in": True,
            "memory_opt_in": True,
            "human_confirmation_required": True,
            "hybrid_mode": "database_first",
            "credit_protection": True,
            "online_escalation_enabled": configured,
            "metrics_endpoint_admin_only": True,
            "data_source_authority": "flask_authoritative",
            "offline_ai_initialized": True,
            "offline_ai": offline_ready,
            "offline_ai_status": "ready" if offline_ready else "not_verified",
            "offline_languages_total": offline_summary["languages"]["total_languages"],
            "offline_models_registered": offline_summary["models"]["total_registered"],
            "voice_first": True,
            "offline_capabilities": offline_summary,
            "languages": ["en", "bn", "banglish", "hi"],
            "tool_count": len(list_registered_tools(scope)),
            "legacy_ai": legacy_ai_summary(),
        }
    )


@ai_api.get("/ai/legacy")
def ai_legacy_capabilities():
    """Report connected legacy AI capabilities and the honest legacy module catalog."""
    return success_response(
        {
            "capabilities": capability_catalog(),
            "modules": legacy_module_catalog(),
            "summary": legacy_ai_summary(),
        }
    )


@ai_api.get("/ai/offline/languages")
def ai_offline_languages():
    """Return the honest 56-language offline capability registry metadata."""
    summary = offline_ai_orchestrator.translator.registry_summary()
    return success_response(
        {
            "total": summary["total_languages"],
            "summary": summary,
            "languages": offline_ai_orchestrator.translator.list_languages(),
        }
    )


@ai_api.get("/ai/offline/models")
def ai_offline_models():
    """Return safe public metadata for CPU-only local/browser/optional models."""
    return success_response(
        {
            "summary": offline_ai_orchestrator.models.summary(),
            "models": offline_ai_orchestrator.models.list_models(),
        }
    )


@ai_api.get("/ai/offline/capabilities")
def ai_offline_capabilities():
    """Return the declared Offline Capability Registry with execution-tested statuses."""
    return success_response(
        {
            "runtime": "flask_backend",
            "data_source_authority": "flask_authoritative",
            "summary": offline_ai_orchestrator.capability_registry.summary(),
            "capabilities": offline_ai_orchestrator.capability_registry.list_capabilities(),
        }
    )


@ai_api.get("/ai/offline/diagnostics")
def ai_offline_diagnostics():
    """Return non-secret runtime diagnostics for the offline AI orchestrator and DB layer."""
    from sqlalchemy import text as sql_text

    db_available = False
    retrieval_ok = False
    db_reason = None
    try:
        db.session.execute(sql_text("SELECT 1"))
        db_available = True
        from ...ai.knowledge import search_products_knowledge

        search_products_knowledge(query="", in_stock_only=False, limit=1)
        retrieval_ok = True
    except Exception:
        with contextlib.suppress(Exception):
            db.session.rollback()
        db_reason = "database_check_failed" if db_available else "database_unavailable"

    db_dialect = "unknown"
    try:
        if db.engine is not None and db.engine.dialect is not None:
            db_dialect = str(db.engine.dialect.name)
    except Exception:
        db_dialect = "unknown"

    payload = offline_ai_orchestrator.diagnostics_snapshot(
        db_probe={
            "available": db_available,
            "retrieval_operational": retrieval_ok,
            "engine": db_dialect,
            "reason": db_reason or "ok",
        }
    )
    payload["runtime"] = "flask_backend"
    payload["data_source_authority"] = "flask_authoritative"
    payload["authoritative_for_production"] = True
    return success_response(payload)


@ai_api.post("/ai/offline/translate")
def ai_offline_translate():
    """Best-effort offline commerce phrase translation with zero paid AI calls."""
    payload = _json_dict()
    text = str(payload.get("text") or "").strip()
    if not text:
        raise ApiError("Text is required for translation.", "VALIDATION_ERROR", 422)
    if len(text) > 1000:
        raise ApiError("Translation input is limited to 1000 characters.", "VALIDATION_ERROR", 422)
    source_lang = payload.get("source_lang")
    target_lang = str(payload.get("target_lang") or "bn").strip().lower()[:16]
    result = offline_ai_orchestrator.resources.run_bounded(
        offline_ai_orchestrator.translator.translate_local,
        text,
        source_lang=str(source_lang).strip().lower()[:16] if isinstance(source_lang, str) and source_lang.strip() else None,
        target_lang=target_lang,
    )
    if not result.get("ok"):
        status = 503 if result.get("code") == "RESOURCE_BUSY" else 422
        raise ApiError(result.get("error", "Translation failed."), result.get("code", "VALIDATION_ERROR"), status)
    return success_response(result)


@ai_api.post("/ai/offline/analyze-text")
def ai_offline_analyze_text():
    """Bounded offline TXT/CSV/JSON analysis (no code execution, no raw SQL)."""
    payload = _json_dict()
    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ApiError("Text content is required for offline analysis.", "VALIDATION_ERROR", 422)
    kind = str(payload.get("kind") or "txt").strip().lower()[:16]
    filename = str(payload.get("filename") or f"document.{kind}").strip()[:80]
    result = offline_ai_orchestrator.resources.run_bounded(
        offline_ai_orchestrator.documents.analyze_text_payload,
        content,
        kind=kind,
        filename=filename,
    )
    if not result.get("ok"):
        status = 503 if result.get("code") == "RESOURCE_BUSY" else 422
        raise ApiError(result.get("error", "Unable to analyze document."), result.get("code", "VALIDATION_ERROR"), status)
    return success_response(result)


@ai_api.get("/ai/metrics")
def ai_metrics():
    """Return measured in-process hybrid AI usage metrics strictly to admins."""
    user = _require_user()
    if getattr(user, "role", None) not in {"admin", "super_admin"}:
        raise ApiError("Administrator access is required to view AI metrics.", "FORBIDDEN", 403)
    return success_response(ai_usage_metrics.snapshot())


@ai_api.get("/ai/tools")
def ai_tools():
    user = current_session_user()
    scope = resolve_effective_scope(user=user, requested_scope=request.args.get("scope"))
    return success_response({"scope": scope, "tools": list_registered_tools(scope)})


@ai_api.get("/ai/conversations")
def list_conversations():
    user = _require_user()
    query = (request.args.get("q") or "").strip()[:120]
    archived_raw = (request.args.get("archived") or "0").strip()
    show_archived = archived_raw in {"1", "true", "yes"}
    stmt = select(AIConversation).where(
        AIConversation.user_id == user.id,
        AIConversation.is_archived.is_(show_archived),
    )
    if query:
        like_term = f"%{query}%"
        stmt = stmt.where(
            or_(
                AIConversation.title.ilike(like_term),
                AIConversation.summary.ilike(like_term),
            )
        )
    rows = db.session.scalars(
        stmt.order_by(AIConversation.updated_at.desc(), AIConversation.id.desc()).limit(100)
    ).all()
    return success_response({"conversations": [serialize_conversation(item) for item in rows]})


@ai_api.post("/ai/conversations")
def create_conversation():
    user = _require_user()
    payload = _json_dict()
    title = str(payload.get("title") or "New conversation").strip()[:160] or "New conversation"
    language = str(payload.get("language") or "en").strip().lower()[:16]
    if language not in LANGUAGE_REGISTRY and language != "banglish":
        language = "en"
    scope = resolve_effective_scope(user=user, requested_scope=payload.get("scope"))
    now = datetime.now(UTC)
    row = AIConversation(
        user_id=user.id,
        title=title,
        scope=scope,
        language=language,
        created_at=now,
        updated_at=now,
    )
    db.session.add(row)
    db.session.commit()
    return created_response(serialize_conversation(row), "Conversation created.")


@ai_api.get("/ai/conversations/<int:conversation_id>")
def get_conversation(conversation_id: int):
    user = _require_user()
    row = db.session.scalar(
        select(AIConversation)
        .options(selectinload(AIConversation.messages))
        .where(
            AIConversation.id == conversation_id,
            AIConversation.user_id == user.id,
        )
    )
    if row is None:
        raise ApiError("Conversation not found.", "NOT_FOUND", 404)
    return success_response(serialize_conversation(row, include_messages=True))


@ai_api.patch("/ai/conversations/<int:conversation_id>")
def update_conversation(conversation_id: int):
    user = _require_user()
    row = db.session.scalar(
        select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.user_id == user.id,
        )
    )
    if row is None:
        raise ApiError("Conversation not found.", "NOT_FOUND", 404)
    payload = _json_dict()
    if "title" in payload:
        title = str(payload.get("title") or "").strip()[:160]
        if not title:
            raise ApiError("Conversation title cannot be empty.", "VALIDATION_ERROR", 422)
        row.title = title
    if "is_archived" in payload:
        row.is_archived = bool(payload.get("is_archived"))
    row.updated_at = datetime.now(UTC)
    db.session.commit()
    return success_response(serialize_conversation(row), "Conversation updated.")


@ai_api.delete("/ai/conversations/<int:conversation_id>")
def delete_conversation(conversation_id: int):
    user = _require_user()
    row = db.session.scalar(
        select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.user_id == user.id,
        )
    )
    if row is None:
        raise ApiError("Conversation not found.", "NOT_FOUND", 404)
    db.session.delete(row)
    db.session.commit()
    return success_response({"id": conversation_id, "deleted": True}, "Conversation deleted.")


@ai_api.post("/ai/chat")
def ai_chat():
    user = current_session_user()
    payload = _json_dict()
    message = payload.get("message") or payload.get("prompt")
    raw_conv_id = payload.get("conversation_id")
    conversation_id = None
    if raw_conv_id is not None:
        if isinstance(raw_conv_id, bool) or not isinstance(raw_conv_id, int):
            raise ApiError("conversation_id must be an integer.", "VALIDATION_ERROR", 422)
        conversation_id = raw_conv_id

    try:
        result = run_unified_chat(
            message,
            user=user,
            conversation_id=conversation_id,
            requested_scope=payload.get("scope"),
            save_history=bool(payload.get("save_history", False)) and user is not None,
            use_memory=bool(payload.get("use_memory", False)) and user is not None,
        )
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    except SQLAlchemyError as error:
        db.session.rollback()
        raise ApiError("Unable to process AI request right now.", "INTERNAL_ERROR", 500) from error

    if not result.get("ok"):
        status = 429 if result.get("code") == "RATE_LIMITED" else 404 if result.get("code") == "NOT_FOUND" else 503
        raise ApiError(result.get("answer", "Assistant unavailable."), result.get("code", "UNAVAILABLE"), status)
    return success_response(result)


@ai_api.post("/ai/chat/stream")
def ai_chat_stream():
    user = current_session_user()
    payload = _json_dict()
    message = payload.get("message") or payload.get("prompt")
    raw_conv_id = payload.get("conversation_id")
    conversation_id = None
    if raw_conv_id is not None:
        if isinstance(raw_conv_id, bool) or not isinstance(raw_conv_id, int):
            raise ApiError("conversation_id must be an integer.", "VALIDATION_ERROR", 422)
        conversation_id = raw_conv_id

    generator = stream_unified_chat(
        message,
        user=user,
        conversation_id=conversation_id,
        requested_scope=payload.get("scope"),
        save_history=bool(payload.get("save_history", False)) and user is not None,
        use_memory=bool(payload.get("use_memory", False)) and user is not None,
    )
    return Response(
        stream_with_context(generator),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@ai_api.post("/ai/messages/<int:message_id>/feedback")
def ai_message_feedback(message_id: int):
    user = _require_user()
    payload = _json_dict()
    raw_feedback = str(payload.get("feedback") or "none").strip().lower()
    if raw_feedback not in {"up", "down", "none"}:
        raise ApiError("Feedback must be 'up', 'down', or 'none'.", "VALIDATION_ERROR", 422)
    message = db.session.scalar(
        select(AIConversationMessage)
        .join(AIConversation, AIConversation.id == AIConversationMessage.conversation_id)
        .where(
            AIConversationMessage.id == message_id,
            AIConversation.user_id == user.id,
        )
    )
    if message is None:
        raise ApiError("Message not found.", "NOT_FOUND", 404)
    message.feedback = None if raw_feedback == "none" else raw_feedback
    db.session.commit()
    return success_response({"id": message.id, "feedback": message.feedback}, "Feedback saved.")


@ai_api.post("/ai/actions/<string:token>/confirm")
def ai_confirm_action(token: str):
    user = _require_user()
    result = confirm_pending_action(token, user)
    if not result.get("ok"):
        status = 404 if result.get("code") == "NOT_FOUND" else 409 if result.get("code") in {"ALREADY_HANDLED", "EXPIRED"} else 422
        raise ApiError(result.get("message", "Unable to confirm action."), result.get("code", "ACTION_FAILED"), status)
    return success_response(result, result.get("message", "Action confirmed."))


@ai_api.post("/ai/actions/<string:token>/cancel")
def ai_cancel_action(token: str):
    user = _require_user()
    result = cancel_pending_action(token, user)
    if not result.get("ok"):
        status = 404 if result.get("code") == "NOT_FOUND" else 409
        raise ApiError(result.get("message", "Unable to cancel action."), result.get("code", "ACTION_FAILED"), status)
    return success_response(result, result.get("message", "Action cancelled."))


@ai_api.get("/ai/memory")
def list_memory():
    user = _require_user()
    rows = db.session.scalars(
        select(AIUserMemory)
        .where(AIUserMemory.user_id == user.id)
        .order_by(AIUserMemory.updated_at.desc())
        .limit(_MAX_MEMORY_ITEMS)
    ).all()
    return success_response({"items": [serialize_memory(item) for item in rows]})


@ai_api.post("/ai/memory")
def upsert_memory():
    user = _require_user()
    payload = _json_dict()
    try:
        key, value = sanitize_memory_entry(payload.get("key", ""), payload.get("value", ""))
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    existing = db.session.scalar(
        select(AIUserMemory).where(
            AIUserMemory.user_id == user.id,
            AIUserMemory.memory_key == key,
        )
    )
    now = datetime.now(UTC)
    if existing is not None:
        existing.memory_value = value
        existing.updated_at = now
        db.session.commit()
        return success_response(serialize_memory(existing), "Memory updated.")
    current_count = db.session.scalars(
        select(AIUserMemory.id).where(AIUserMemory.user_id == user.id)
    ).all()
    if len(current_count) >= _MAX_MEMORY_ITEMS:
        raise ApiError(f"You can store up to {_MAX_MEMORY_ITEMS} memory entries.", "LIMIT_REACHED", 422)
    entry = AIUserMemory(
        user_id=user.id,
        memory_key=key,
        memory_value=value,
        created_at=now,
        updated_at=now,
    )
    db.session.add(entry)
    db.session.commit()
    return created_response(serialize_memory(entry), "Memory saved.")


@ai_api.patch("/ai/memory/<int:memory_id>")
def update_memory(memory_id: int):
    user = _require_user()
    entry = db.session.scalar(
        select(AIUserMemory).where(
            AIUserMemory.id == memory_id,
            AIUserMemory.user_id == user.id,
        )
    )
    if entry is None:
        raise ApiError("Memory entry not found.", "NOT_FOUND", 404)
    payload = _json_dict()
    try:
        key, value = sanitize_memory_entry(
            payload.get("key", entry.memory_key),
            payload.get("value", entry.memory_value),
        )
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    entry.memory_key = key
    entry.memory_value = value
    entry.updated_at = datetime.now(UTC)
    db.session.commit()
    return success_response(serialize_memory(entry), "Memory updated.")


@ai_api.delete("/ai/memory/<int:memory_id>")
def delete_memory(memory_id: int):
    user = _require_user()
    entry = db.session.scalar(
        select(AIUserMemory).where(
            AIUserMemory.id == memory_id,
            AIUserMemory.user_id == user.id,
        )
    )
    if entry is None:
        raise ApiError("Memory entry not found.", "NOT_FOUND", 404)
    db.session.delete(entry)
    db.session.commit()
    return success_response({"id": memory_id, "deleted": True}, "Memory deleted.")


@ai_api.delete("/ai/memory")
def clear_memory():
    user = _require_user()
    db.session.execute(delete(AIUserMemory).where(AIUserMemory.user_id == user.id))
    db.session.commit()
    return success_response({"cleared": True}, "All saved memory cleared.")


@ai_api.post("/ai/shopping/preview")
def ai_shopping_preview():
    """Parse a shopping list, verify stock, and prepare a confirmable order preview."""
    user = _require_user()
    payload = _json_dict()
    text = payload.get("text") or payload.get("message") or ""
    if not isinstance(text, str) or not text.strip():
        raise ApiError("Send a shopping list.", "VALIDATION_ERROR", 422)
    raw_address_id = payload.get("address_id")
    address_id = None
    if raw_address_id is not None:
        if isinstance(raw_address_id, bool) or not isinstance(raw_address_id, int):
            raise ApiError("address_id must be an integer.", "VALIDATION_ERROR", 422)
        address_id = raw_address_id
    from ...services.autonomous_shopping import create_bulk_order_action

    result = create_bulk_order_action(
        user,
        text,
        address_id=address_id,
        customer_name=str(payload.get("customer_name") or ""),
        phone=str(payload.get("phone") or ""),
        address=str(payload.get("address") or ""),
        city=str(payload.get("city") or ""),
        payment_method=str(payload.get("payment_method") or "cod").lower(),
    )
    if not result.get("ok"):
        code = result.get("code", "SHOPPING_PREVIEW_REJECTED")
        status = 403 if code == "FORBIDDEN" else 409
        raise ApiError(result.get("message", "Could not prepare this order."), code, status)
    return success_response(result, result.get("message") or "Shopping preview ready.")


@ai_api.post("/ai/navigation")
def ai_navigation():
    """Resolve an allowlisted marketplace route; never returns arbitrary URLs."""
    user = current_session_user()
    payload = _json_dict()
    destination = str(payload.get("destination") or "").strip().lower()
    text = str(payload.get("text") or "").strip()
    from ...services.autonomous_shopping import navigate_from_text, resolve_navigation

    result = resolve_navigation(destination, user) if destination else navigate_from_text(text, user)
    if not result.get("ok"):
        code = result.get("code", "UNKNOWN_ROUTE")
        status = 403 if code == "FORBIDDEN" else 401 if code == "AUTH_REQUIRED" else 404
        raise ApiError(result.get("message", "That page is not available."), code, status)
    return success_response(result, f"Opening {result['label']}.")


@ai_api.post("/ai/support/handoff")
def ai_support_handoff():
    """Create or queue an asynchronous human-support ticket with verified status."""
    user = _require_user()
    if getattr(user, "role", None) != "customer":
        raise ApiError("Support handoff is only available to customers.", "FORBIDDEN", 403)
    payload = _json_dict()
    order_number = str(payload.get("order_number") or "").strip()[:40] or None
    category = str(payload.get("category") or ("delivery" if order_number else "other")).lower()
    issue = str(payload.get("message") or payload.get("issue") or "").strip()
    from ...services.autonomous_shopping import request_human_support

    result = request_human_support(user, issue, category=category, order_number=order_number)
    if not result.get("ok"):
        raise ApiError(
            result.get("message", "Support handoff is unavailable."),
            result.get("code", "SUPPORT_UNAVAILABLE"),
            422,
        )
    return success_response(result, result.get("message") or "Support ticket queued.")


@ai_api.get("/ai/support/status/<int:ticket_id>")
def ai_support_status(ticket_id: int):
    user = _require_user()
    from ...services.autonomous_shopping import support_status

    result = support_status(user, ticket_id)
    if not result.get("ok"):
        raise ApiError(result.get("message", "Support ticket not found."), result.get("code", "NOT_FOUND"), 404)
    return success_response(result)


@ai_api.post("/ai/orders/cancel")
def ai_order_cancel_request():
    """Stage a confirmed-cancellation request for one owned, eligible order."""
    user = _require_user()
    if getattr(user, "role", None) != "customer":
        raise ApiError("Order cancellation is only available to customers.", "FORBIDDEN", 403)
    payload = _json_dict()
    order_number = str(payload.get("order_number") or "").strip()[:40]
    if not order_number:
        raise ApiError("Provide an order number.", "VALIDATION_ERROR", 422)
    from ...models import Order
    from ...services.autonomous_shopping import cancel_eligibility

    order = db.session.scalar(
        select(Order).where(Order.order_number == order_number, Order.user_id == user.id)
    )
    if order is None:
        raise ApiError("Order not found.", "NOT_FOUND", 404)
    eligibility = cancel_eligibility(order)
    if not eligibility["eligible"]:
        raise ApiError(eligibility["reason"], "NOT_ELIGIBLE", 409)
    from ...ai.core.orchestrator import create_pending_action

    pending = create_pending_action(
        user,
        scope=AI_SCOPE_CUSTOMER,
        action_type="order_cancel",
        summary=f"Cancel order {order.order_number}",
        payload={"order_number": order.order_number,
                 "reason": str(payload.get("reason") or "")[:255]},
    )
    return success_response(
        {"order_number": order.order_number, "pending_action": pending,
         "message": "Confirm to cancel this order."},
        "Confirmation required to cancel this order.",
    )


@ai_api.post("/ai/orders/reorder")
def ai_order_reorder():
    user = _require_user()
    if getattr(user, "role", None) != "customer":
        raise ApiError("Reordering is only available to customers.", "FORBIDDEN", 403)
    payload = _json_dict()
    order_number = str(payload.get("order_number") or "").strip()[:40]
    if not order_number:
        raise ApiError("Provide an order number.", "VALIDATION_ERROR", 422)
    from ...services.autonomous_shopping import reorder_customer_order

    result = reorder_customer_order(user, order_number)
    if not result.get("ok"):
        raise ApiError(result.get("message", "Order not found."), result.get("code", "NOT_FOUND"), 404)
    return success_response(result, result.get("message"))


@ai_api.get("/ai/delivery/<order_number>")
def ai_delivery_track(order_number: str):
    user = current_session_user()
    from ...services.autonomous_shopping import track_delivery

    result = track_delivery(user, order_number)
    if not result.get("ok"):
        code = result.get("code", "NOT_FOUND")
        status = 401 if code == "UNAUTHENTICATED" else 404
        raise ApiError(result.get("message", "Order not found."), code, status)
    return success_response(result)


@ai_api.post("/ai/address/draft")
def ai_address_draft():
    """Turn natural-language address text into a validated, confirmable draft."""
    user = _require_user()
    payload = _json_dict()
    text = str(payload.get("text") or "").strip()
    if not text or len(text) > 1500:
        raise ApiError("Send a short address description.", "VALIDATION_ERROR", 422)
    from ...services.addresses import AddressError, parse_natural_address, validate_address_payload

    parsed = parse_natural_address(text, user=user)
    draft = dict(parsed)
    if payload.get("full_name"):
        draft["full_name"] = str(payload.get("full_name")).strip()[:120]
    if payload.get("phone"):
        draft["phone"] = str(payload.get("phone")).strip()[:30]
    if payload.get("label"):
        draft["label"] = str(payload.get("label")).strip()[:20]
    missing = []
    if not (draft.get("full_name") or "").strip():
        missing.append("full_name")
    if not (draft.get("phone") or "").strip():
        missing.append("phone")
    if not (draft.get("address_line") or "").strip():
        missing.append("address_line")
    if missing:
        return success_response(
            {"requires_clarification": True, "missing_fields": missing, "draft": draft},
            "More details are needed before this address can be saved.",
        )
    try:
        cleaned = validate_address_payload(draft)
    except AddressError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    from ...ai.core.orchestrator import create_pending_action

    pending = create_pending_action(
        user,
        scope=AI_SCOPE_CUSTOMER,
        action_type="address_save",
        summary=f"Save {cleaned['label']} address",
        payload=cleaned,
    )
    return success_response(
        {"requires_confirmation": True, "draft": cleaned, "pending_action": pending},
        "Review and confirm to save this address.",
    )
