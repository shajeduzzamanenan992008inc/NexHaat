"""Owner-scoped saved-address API routes (Smart Address system)."""

from __future__ import annotations

from flask import Blueprint, request

from ...security import current_session_user
from ...services.addresses import (
    AddressError,
    GeocodingUnavailable,
    create_address,
    delete_address,
    format_address,
    geocode_address,
    get_default_address,
    list_addresses,
    parse_natural_address,
    reverse_geocode,
    set_default_address,
    update_address,
    validate_delivery_destination,
)
from ..errors import ApiError
from ..responses import created_response, success_response

addresses_api = Blueprint("api_addresses", __name__)


def _require_user():
    user = current_session_user()
    if user is None or not getattr(user, "is_active", True):
        raise ApiError("Sign in to manage delivery addresses.", "UNAUTHENTICATED", 401)
    return user


def _account_address(row):
    return {
        "id": row.id,
        "label": row.label,
        "full_name": row.full_name,
        "phone": row.phone,
        "country": row.country,
        "division": row.division,
        "district": row.district,
        "upazila": row.upazila,
        "area": row.area,
        "address_line": row.address_line,
        "postal_code": row.postal_code,
        "landmark": row.landmark,
        "delivery_instructions": row.delivery_instructions,
        "latitude": f"{row.latitude}" if row.latitude is not None else None,
        "longitude": f"{row.longitude}" if row.longitude is not None else None,
        "place_id": row.place_id,
        "is_default": bool(row.is_default),
        "formatted_address": format_address(row),
    }


def _owned_address_response(user, address_id):
    from sqlalchemy import select

    from ...extensions import db
    from ...models import CustomerSavedAddress

    row = db.session.scalar(
        select(CustomerSavedAddress).where(
            CustomerSavedAddress.id == address_id,
            CustomerSavedAddress.user_id == user.id,
        )
    )
    if row is None:
        raise ApiError("Address not found.", "NOT_FOUND", 404)
    return row


def _json_dict():
    payload = request.get_json(silent=True)
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ApiError("The request body must be a JSON object.", "VALIDATION_ERROR", 422)
    return payload


@addresses_api.get("/addresses")
def addresses_list():
    user = _require_user()
    rows = list_addresses(user)
    default = get_default_address(user)
    return success_response({
        "addresses": [_account_address(row) for row in rows],
        "default_address_id": default.id if default is not None else None,
    })


@addresses_api.post("/addresses")
def addresses_create():
    user = _require_user()
    payload = _json_dict()
    try:
        row = create_address(user, payload)
    except AddressError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    return created_response(_account_address(row), "Address saved.")


@addresses_api.get("/addresses/<int:address_id>")
def addresses_detail(address_id: int):
    user = _require_user()
    row = _owned_address_response(user, address_id)
    return success_response(_account_address(row))


@addresses_api.patch("/addresses/<int:address_id>")
def addresses_update(address_id: int):
    user = _require_user()
    payload = _json_dict()
    try:
        row = update_address(user, address_id, payload)
    except AddressError as error:
        if str(error) == "Address not found.":
            raise ApiError(str(error), "NOT_FOUND", 404) from error
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    return success_response(_account_address(row), "Address updated.")


@addresses_api.delete("/addresses/<int:address_id>")
def addresses_delete(address_id: int):
    user = _require_user()
    try:
        delete_address(user, address_id)
    except AddressError as error:
        raise ApiError(str(error), "NOT_FOUND", 404) from error
    return success_response({"id": address_id, "deleted": True}, "Address deleted.")


@addresses_api.post("/addresses/<int:address_id>/default")
def addresses_set_default(address_id: int):
    user = _require_user()
    try:
        row = set_default_address(user, address_id)
    except AddressError as error:
        raise ApiError(str(error), "NOT_FOUND", 404) from error
    return success_response(_account_address(row), "Default address updated.")


@addresses_api.post("/addresses/validate")
def addresses_validate():
    _require_user()
    payload = _json_dict()
    result = validate_delivery_destination(payload)
    return success_response(result)


@addresses_api.post("/addresses/geocode")
def addresses_geocode():
    _require_user()
    payload = _json_dict()
    try:
        if payload.get("latitude") is not None or payload.get("longitude") is not None:
            result = reverse_geocode(payload.get("latitude"), payload.get("longitude"))
        else:
            result = geocode_address(str(payload.get("address") or ""))
    except AddressError as error:
        raise ApiError(str(error), "VALIDATION_ERROR", 422) from error
    except GeocodingUnavailable as error:
        raise ApiError(
            str(error),
            "GEOCODING_UNAVAILABLE",
            503,
        ) from error
    return success_response(result)


@addresses_api.post("/addresses/parse")
def addresses_parse():
    user = _require_user()
    payload = _json_dict()
    result = parse_natural_address(str(payload.get("text") or ""), user=user)
    return success_response(result)
