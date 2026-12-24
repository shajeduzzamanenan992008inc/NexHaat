"""Versioned JSON API routes for customer-initiated support tickets."""

from datetime import UTC, datetime, timedelta

from flask import Blueprint, jsonify, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from ...extensions import db
from ...models import SupportConversation, SupportMessage
from ...security import current_session_user
from ...services.notifications import notify
from ..errors import ApiError
from ..responses import created_response, success_response

support_api = Blueprint("api_support", __name__)

_CATEGORIES = frozenset({"order", "delivery", "returns", "account", "product", "other"})
_DUPLICATE_WINDOW_SECONDS = 60
_DEFAULT_PAGE_LIMIT = 20
_MAX_PAGE_LIMIT = 100
_API_STATUS_BY_DB_STATUS = {
    "open": "open",
    "pending": "in_review",
    "closed": "resolved",
}


def _customer():
    user = current_session_user()
    if user is None:
        raise ApiError("Sign in as a customer to manage support tickets.", "UNAUTHENTICATED", 401)
    if user.role != "customer":
        raise ApiError("This action is only available to customers.", "FORBIDDEN", 403)
    return user


def _normalize_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _parse_pagination():
    raw_page = request.args.get("page")
    raw_limit = request.args.get("limit")
    try:
        page = int(raw_page) if raw_page is not None else 1
        limit = int(raw_limit) if raw_limit is not None else _DEFAULT_PAGE_LIMIT
    except ValueError as error:
        raise ApiError("Page and limit must be positive integers.", "VALIDATION_ERROR", 422) from error
    if page < 1 or not 1 <= limit <= _MAX_PAGE_LIMIT:
        raise ApiError(
            f"Page must be at least 1 and limit must be between 1 and {_MAX_PAGE_LIMIT}.",
            "VALIDATION_ERROR",
            422,
        )
    return page, limit, (page - 1) * limit


def _ticket_to_dict(case):
    first_message = case.messages[0] if case.messages else None
    return {
        "id": case.id,
        "ticket_number": f"NH-SUP-{case.id:04d}",
        "subject": case.subject,
        "message": first_message.body if first_message is not None else "",
        "category": case.category,
        "status": _API_STATUS_BY_DB_STATUS.get(case.status, "open"),
        "created_at": case.created_at.isoformat() if case.created_at else "",
        "updated_at": case.updated_at.isoformat() if case.updated_at else "",
    }


def _find_recent_duplicate(user_id, *, subject, category, body, now):
    cutoff = now - timedelta(seconds=_DUPLICATE_WINDOW_SECONDS)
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


@support_api.get("/support/tickets")
def list_support_tickets():
    user = _customer()
    page, limit, offset = _parse_pagination()
    base_query = select(SupportConversation).where(SupportConversation.user_id == user.id)
    try:
        total = db.session.scalar(
            select(func.count()).select_from(base_query.subquery())
        ) or 0
        cases = db.session.scalars(
            base_query.options(selectinload(SupportConversation.messages))
            .order_by(SupportConversation.updated_at.desc(), SupportConversation.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    except SQLAlchemyError as error:
        db.session.rollback()
        raise ApiError("Unable to load support tickets right now.", "INTERNAL_ERROR", 500) from error

    return (
        jsonify(
            success=True,
            data={"tickets": [_ticket_to_dict(case) for case in cases]},
            message="Success",
            pagination={"page": page, "limit": limit, "total": total},
        ),
        200,
    )


@support_api.post("/support/tickets")
def create_support_ticket():
    user = _customer()
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ApiError("The request body must be a JSON object.", "VALIDATION_ERROR", 422)

    raw_subject = payload.get("subject", "")
    raw_message = payload.get("message", "")
    raw_category = payload.get("category", "other")
    if not isinstance(raw_subject, str) or not isinstance(raw_message, str) or not isinstance(raw_category, str):
        raise ApiError("Subject, message, and category must be strings.", "VALIDATION_ERROR", 422)

    subject = raw_subject.strip()
    body = raw_message.strip()
    category = raw_category.strip().lower() or "other"

    if not 3 <= len(subject) <= 160:
        raise ApiError("Subject must be between 3 and 160 characters.", "VALIDATION_ERROR", 422)
    if not 1 <= len(body) <= 5000:
        raise ApiError("Message must be between 1 and 5000 characters.", "VALIDATION_ERROR", 422)
    if category not in _CATEGORIES:
        raise ApiError("Choose a valid support topic.", "VALIDATION_ERROR", 422)

    now = datetime.now(UTC)
    try:
        duplicate = _find_recent_duplicate(
            user.id,
            subject=subject,
            category=category,
            body=body,
            now=now,
        )
        if duplicate is not None:
            return success_response(_ticket_to_dict(duplicate), "Support ticket already received.")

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
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        raise ApiError("Unable to submit support ticket right now.", "INTERNAL_ERROR", 500) from error

    ticket = _ticket_to_dict(case)
    notify(
        user.id,
        f"Support ticket {ticket['ticket_number']} created: {case.subject[:80]}",
        type="system",
        link=url_for("support.customer_case", case_id=case.id),
    )
    return created_response(ticket, "Support ticket submitted.")
