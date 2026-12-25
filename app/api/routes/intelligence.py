"""Read-only marketplace intelligence API routes."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from flask import Blueprint, request

from ...security import current_session_user
from ...services.marketplace_intelligence import (
    budget_recommendations,
    cheapest_available_for_query,
    compare_products,
    delivery_estimate,
    failed_delivery_summary,
    product_alternatives,
    review_sentiment,
    seller_low_stock,
    suspicious_orders,
    voice_language_matrix,
    watchlist_status,
)
from ..errors import ApiError
from ..responses import success_response

intelligence_api = Blueprint("api_intelligence", __name__)


def _require_user():
    user = current_session_user()
    if user is None:
        raise ApiError("Sign in to continue.", "UNAUTHENTICATED", 401)
    return user


def _money_arg(name: str, *, required: bool = False):
    raw = request.args.get(name, "").strip()
    if not raw:
        if required:
            raise ApiError(f"{name} is required.", "VALIDATION_ERROR", 422)
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise ApiError(f"{name} must be a valid decimal amount.", "VALIDATION_ERROR", 422) from error
    if not value.is_finite() or value < 0 or value > Decimal("99999999.99"):
        raise ApiError(f"{name} is outside the supported range.", "VALIDATION_ERROR", 422)
    return value


def _limit_arg(default: int, maximum: int) -> int:
    raw = request.args.get("limit", str(default))
    try:
        limit = int(raw)
    except (TypeError, ValueError) as error:
        raise ApiError("limit must be a whole number.", "VALIDATION_ERROR", 422) from error
    if not 1 <= limit <= maximum:
        raise ApiError(f"limit must be between 1 and {maximum}.", "VALIDATION_ERROR", 422)
    return limit


def _json_dict():
    payload = request.get_json(silent=True)
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ApiError("The request body must be a JSON object.", "VALIDATION_ERROR", 422)
    return payload


@intelligence_api.get("/intelligence/voice/languages")
def intelligence_voice_languages():
    return success_response(voice_language_matrix())


@intelligence_api.get("/intelligence/budget")
def intelligence_budget():
    max_price = _money_arg("max_price", required=True)
    min_price = _money_arg("min_price")
    query = request.args.get("q", "").strip()[:100]
    limit = _limit_arg(8, 20)
    try:
        result = budget_recommendations(max_price, query=query, min_price=min_price, limit=limit)
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    return success_response(result)


@intelligence_api.get("/intelligence/products/cheapest")
def intelligence_cheapest():
    query = request.args.get("q", "").strip()[:100]
    if not query:
        raise ApiError("Provide a product search term.", "VALIDATION_ERROR", 422)
    try:
        result = cheapest_available_for_query(query, limit=_limit_arg(5, 10))
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    return success_response(result)


@intelligence_api.get("/intelligence/products/alternatives/<int:product_id>")
def intelligence_alternatives(product_id: int):
    try:
        result = product_alternatives(product_id, limit=_limit_arg(6, 12))
    except ValueError as error:
        raise ApiError(str(error), "NOT_FOUND", 404) from error
    return success_response(result)


@intelligence_api.post("/intelligence/products/compare")
def intelligence_compare():
    payload = _json_dict()
    slugs = payload.get("slugs")
    if not isinstance(slugs, list) or not all(isinstance(slug, str) for slug in slugs):
        raise ApiError("slugs must be a list of product slugs.", "VALIDATION_ERROR", 422)
    if any(len(slug) > 180 for slug in slugs):
        raise ApiError("A product slug is too long.", "VALIDATION_ERROR", 422)
    try:
        result = compare_products(slugs)
    except ValueError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    return success_response(result)


@intelligence_api.get("/intelligence/reviews/sentiment/<slug>")
def intelligence_review_sentiment(slug: str):
    try:
        result = review_sentiment(slug)
    except ValueError as error:
        raise ApiError(str(error), "NOT_FOUND", 404) from error
    return success_response(result)


@intelligence_api.get("/intelligence/delivery/estimate/<order_number>")
def intelligence_delivery_estimate(order_number: str):
    user = _require_user()
    try:
        result = delivery_estimate(user, order_number)
    except ValueError as error:
        raise ApiError(str(error), "NOT_FOUND", 404) from error
    return success_response(result)


@intelligence_api.get("/intelligence/delivery/exceptions")
def intelligence_delivery_exceptions():
    user = _require_user()
    try:
        result = failed_delivery_summary(user, limit=_limit_arg(20, 50))
    except PermissionError as error:
        raise ApiError(str(error), "FORBIDDEN", 403) from error
    return success_response(result)


@intelligence_api.get("/intelligence/suspicious-orders")
def intelligence_suspicious_orders():
    user = _require_user()
    try:
        result = suspicious_orders(user, limit=_limit_arg(10, 25))
    except PermissionError as error:
        raise ApiError(str(error), "FORBIDDEN", 403) from error
    return success_response(result)


@intelligence_api.get("/intelligence/seller/low-stock")
def intelligence_seller_low_stock():
    user = _require_user()
    raw_threshold = request.args.get("threshold", "5")
    try:
        threshold = int(raw_threshold)
    except (TypeError, ValueError) as error:
        raise ApiError("threshold must be a whole number.", "VALIDATION_ERROR", 422) from error
    if not 0 <= threshold <= 1000:
        raise ApiError("threshold must be between 0 and 1000.", "VALIDATION_ERROR", 422)
    try:
        result = seller_low_stock(user, threshold=threshold)
    except PermissionError as error:
        raise ApiError(str(error), "FORBIDDEN", 403) from error
    return success_response(result)


@intelligence_api.get("/intelligence/watchlist")
def intelligence_watchlist():
    user = _require_user()
    return success_response(watchlist_status(user))
