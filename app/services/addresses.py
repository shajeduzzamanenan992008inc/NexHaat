"""Owner-scoped saved delivery addresses, validation, parsing, and geocoding.

Additive to the legacy single ``addresses`` profile row. Never exposes one
user's addresses to another user. Google Maps calls are optional and fail
closed to the manual/offline path when no server credential is configured.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

import requests
from flask import current_app
from sqlalchemy import select, update

from ..extensions import db
from ..models import CustomerSavedAddress

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_LABELS = {"home", "work", "other"}
_LABEL_CANONICAL = {"home": "Home", "work": "Work", "other": "Other"}

# A small curated mapping of common Bangladesh division/district keywords in
# English, Bangla and Banglish. Used only for extracting known components from
# free text; unknown text stays in the free-form address line and is never
# fabricated into a district.
_DIVISION_KEYWORDS = {
    "Dhaka": ("dhaka", "ঢাকা", "dhaka"),
    "Chattogram": ("chattogram", "chittagong", "চট্টগ্রাম", "ctg"),
    "Khulna": ("khulna", "খুলনা"),
    "Rajshahi": ("rajshahi", "রাজশাহী"),
    "Sylhet": ("sylhet", "সিলেট"),
    "Barishal": ("barishal", "barisal", "বরিশাল"),
    "Rangpur": ("rangpur", "রংপুর"),
    "Mymensingh": ("mymensingh", "ময়মনসিংহ", "mymensingh"),
}
_DISTRICT_KEYWORDS = {
    "Dhaka": ("dhaka", "ঢাকা"),
    "Gazipur": ("gazipur", "গাজীপুর"),
    "Narayanganj": ("narayanganj", "নারায়ণগঞ্জ"),
    "Chattogram": ("chattogram", "chittagong", "চট্টগ্রাম"),
    "Khulna": ("khulna", "খুলনা"),
    "Rajshahi": ("rajshahi", "রাজশাহী"),
    "Sylhet": ("sylhet", "সিলেট"),
    "Barishal": ("barishal", "barisal", "বরিশাল"),
    "Rangpur": ("rangpur", "রংপুর"),
    "Mymensingh": ("mymensingh", "ময়মনসিংহ"),
}
_SUPPORTED_COUNTRY = "bangladesh"


class AddressError(ValueError):
    """A safe, user-facing address validation error."""


class GeocodingUnavailable(RuntimeError):
    """Google Maps credentials are not configured or the provider failed."""


def normalize_digits(value) -> str:
    return str(value or "").translate(_BANGLA_DIGITS)


def normalize_phone(raw: str) -> str:
    """Validate a delivery phone number. Accepts Bangladesh and international."""
    text = normalize_digits(raw).strip()
    cleaned = re.sub(r"[\s\-().]+", "", text)
    if not cleaned:
        raise AddressError("Phone number is required.")
    digits = cleaned[1:] if cleaned.startswith("+") else cleaned
    if not digits.isdigit() or not 7 <= len(digits) <= 15:
        raise AddressError("Enter a valid phone number (7 to 15 digits).")
    # Bangladesh local formats: 01XXXXXXXXX or 8801XXXXXXXXX.
    if cleaned.startswith("01") and len(cleaned) == 11 and cleaned[2] in "3456789":
        return f"+880{cleaned[1:]}"
    if cleaned.startswith("8801") and len(cleaned) == 13:
        return f"+{cleaned}"
    if cleaned.startswith("+8801") and len(cleaned) == 14:
        return cleaned
    return cleaned if cleaned.startswith("+") else f"+{cleaned}"


def _clean_text(data: dict, key: str, *, max_length: int, required: bool = False) -> str | None:
    raw = data.get(key)
    if raw is None:
        if required:
            raise AddressError(f"{key.replace('_', ' ').title()} is required.")
        return None
    if not isinstance(raw, str):
        raise AddressError(f"{key.replace('_', ' ').title()} must be text.")
    value = raw.strip()
    if len(value) > max_length:
        raise AddressError(f"{key.replace('_', ' ').title()} is too long (max {max_length}).")
    if required and not value:
        raise AddressError(f"{key.replace('_', ' ').title()} is required.")
    return value or None


def _coordinate(raw, *, limit: Decimal, field: str):
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool):
        raise AddressError(f"{field} must be a number.")
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        raise AddressError(f"{field} must be a number.") from None
    if not value.is_finite() or value < -limit or value > limit:
        raise AddressError(f"{field} is out of range.")
    return value.quantize(Decimal("0.0000001"))


def validate_address_payload(data: dict, *, partial: bool = False) -> dict:
    """Validate and normalize saved-address fields. Returns a cleaned dict."""
    if not isinstance(data, dict):
        raise AddressError("Address data must be an object.")
    cleaned: dict = {}
    label_raw = data.get("label", "Home")
    if label_raw is None:
        label_raw = "Home"
    if not isinstance(label_raw, str) or label_raw.strip().lower() not in _LABELS:
        raise AddressError("Address label must be Home, Work, or Other.")
    cleaned["label"] = _LABEL_CANONICAL[label_raw.strip().lower()]

    cleaned["full_name"] = _clean_text(data, "full_name", max_length=120, required=not partial)
    if data.get("phone") is not None or not partial:
        cleaned["phone"] = normalize_phone(str(data.get("phone") or ""))
    else:
        cleaned["phone"] = None

    country = _clean_text(data, "country", max_length=80) or "Bangladesh"
    cleaned["country"] = country
    cleaned["division"] = _clean_text(data, "division", max_length=100)
    cleaned["district"] = _clean_text(data, "district", max_length=100)
    cleaned["upazila"] = _clean_text(data, "upazila", max_length=100)
    cleaned["area"] = _clean_text(data, "area", max_length=200)
    cleaned["address_line"] = _clean_text(data, "address_line", max_length=1000)
    cleaned["postal_code"] = _clean_text(data, "postal_code", max_length=20)
    cleaned["landmark"] = _clean_text(data, "landmark", max_length=200)
    cleaned["delivery_instructions"] = _clean_text(data, "delivery_instructions", max_length=500)
    cleaned["place_id"] = _clean_text(data, "place_id", max_length=255)

    latitude = _coordinate(data.get("latitude"), limit=Decimal("90"), field="Latitude")
    longitude = _coordinate(data.get("longitude"), limit=Decimal("180"), field="Longitude")
    if (latitude is None) != (longitude is None):
        raise AddressError("Provide both latitude and longitude, or neither.")
    cleaned["latitude"] = latitude
    cleaned["longitude"] = longitude

    if not partial and not any(
        cleaned.get(field)
        for field in ("address_line", "area", "upazila", "district", "division")
    ):
        raise AddressError("Add a street address, area, upazila, district, or division.")
    return cleaned


def format_address(row: CustomerSavedAddress) -> str:
    parts = [
        row.address_line,
        row.area,
        row.upazila,
        row.district,
        row.division,
        row.postal_code,
        row.country,
    ]
    seen: list[str] = []
    for part in parts:
        text = (part or "").strip()
        if text and text.casefold() not in {item.casefold() for item in seen}:
            seen.append(text)
    return ", ".join(seen)


def address_to_dict(row: CustomerSavedAddress) -> dict:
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


def _owned(user, address_id):
    if user is None:
        raise AddressError("Sign in to manage your addresses.")
    row = db.session.scalar(
        select(CustomerSavedAddress).where(
            CustomerSavedAddress.id == address_id,
            CustomerSavedAddress.user_id == user.id,
        )
    )
    if row is None:
        raise AddressError("Address not found.")
    return row


def _duplicate_exists(user, cleaned: dict, *, exclude_id: int | None = None) -> bool:
    stmt = select(CustomerSavedAddress.id).where(CustomerSavedAddress.user_id == user.id)
    if exclude_id is not None:
        stmt = stmt.where(CustomerSavedAddress.id != exclude_id)
    rows = db.session.scalars(stmt).all()
    target = (
        (cleaned.get("phone") or "").casefold(),
        (cleaned.get("address_line") or "").strip().casefold(),
        (cleaned.get("area") or "").strip().casefold(),
        (cleaned.get("district") or "").strip().casefold(),
    )
    for row_id in rows:
        row = db.session.get(CustomerSavedAddress, row_id)
        if row is None:
            continue
        key = (
            (row.phone or "").casefold(),
            (row.address_line or "").strip().casefold(),
            (row.area or "").strip().casefold(),
            (row.district or "").strip().casefold(),
        )
        if key == target and target[1]:
            return True
    return False


def list_addresses(user) -> list[CustomerSavedAddress]:
    if user is None:
        return []
    return list(
        db.session.scalars(
            select(CustomerSavedAddress)
            .where(CustomerSavedAddress.user_id == user.id)
            .order_by(
                CustomerSavedAddress.is_default.desc(),
                CustomerSavedAddress.created_at.asc(),
                CustomerSavedAddress.id.asc(),
            )
        ).all()
    )


def create_address(user, data: dict) -> CustomerSavedAddress:
    if user is None:
        raise AddressError("Sign in to manage your addresses.")
    cleaned = validate_address_payload(data)
    if _duplicate_exists(user, cleaned):
        raise AddressError("This address already exists in your address book.")
    has_any = db.session.scalar(
        select(CustomerSavedAddress.id).where(CustomerSavedAddress.user_id == user.id).limit(1)
    )
    row = CustomerSavedAddress(
        user_id=user.id,
        is_default=not bool(has_any) or bool(data.get("is_default")),
        **cleaned,
    )
    db.session.add(row)
    db.session.flush()
    if row.is_default:
        db.session.execute(
            update(CustomerSavedAddress)
            .where(
                CustomerSavedAddress.user_id == user.id,
                CustomerSavedAddress.id != row.id,
            )
            .values(is_default=False)
        )
    db.session.commit()
    return row


def update_address(user, address_id: int, data: dict) -> CustomerSavedAddress:
    row = _owned(user, address_id)
    cleaned = validate_address_payload(data, partial=False)
    if _duplicate_exists(user, cleaned, exclude_id=row.id):
        raise AddressError("This address already exists in your address book.")
    for key, value in cleaned.items():
        setattr(row, key, value)
    if data.get("is_default"):
        row.is_default = True
        db.session.execute(
            update(CustomerSavedAddress)
            .where(
                CustomerSavedAddress.user_id == user.id,
                CustomerSavedAddress.id != row.id,
            )
            .values(is_default=False)
        )
    db.session.commit()
    return row


def delete_address(user, address_id: int) -> bool:
    row = _owned(user, address_id)
    was_default = bool(row.is_default)
    db.session.delete(row)
    db.session.flush()
    if was_default:
        replacement = db.session.scalar(
            select(CustomerSavedAddress)
            .where(CustomerSavedAddress.user_id == user.id)
            .order_by(CustomerSavedAddress.created_at.asc(), CustomerSavedAddress.id.asc())
            .limit(1)
        )
        if replacement is not None:
            replacement.is_default = True
    db.session.commit()
    return True


def set_default_address(user, address_id: int) -> CustomerSavedAddress:
    row = _owned(user, address_id)
    db.session.execute(
        update(CustomerSavedAddress)
        .where(CustomerSavedAddress.user_id == user.id)
        .values(is_default=False)
    )
    row.is_default = True
    db.session.commit()
    return row


def get_default_address(user) -> CustomerSavedAddress | None:
    if user is None:
        return None
    return db.session.scalar(
        select(CustomerSavedAddress)
        .where(CustomerSavedAddress.user_id == user.id)
        .order_by(CustomerSavedAddress.is_default.desc(), CustomerSavedAddress.id.asc())
        .limit(1)
    )


def validate_delivery_destination(cleaned: dict) -> dict:
    """Validate delivery coverage against the configured flat-fee marketplace rule.

    The current marketplace applies a flat per-seller delivery fee to any
    address. This function only reports structured eligibility; it never
    invents a fee or an ETA.
    """
    country = (cleaned.get("country") or "Bangladesh").strip().casefold()
    division = (cleaned.get("division") or "").strip()
    district = (cleaned.get("district") or "").strip()
    if country == _SUPPORTED_COUNTRY:
        if not division or not district:
            return {
                "eligible": False,
                "reason": "Division and district are required for delivery in Bangladesh.",
                "fee_rule": "flat_per_seller",
            }
        return {"eligible": True, "reason": None, "fee_rule": "flat_per_seller"}
    return {
        "eligible": False,
        "reason": "Delivery coverage for this country is not configured yet.",
        "fee_rule": "flat_per_seller",
    }


def _match_keyword(text: str, table: dict[str, tuple[str, ...]]) -> str | None:
    lowered = text.casefold()
    for canonical, keywords in table.items():
        for keyword in keywords:
            if keyword.casefold() in lowered:
                return canonical
    return None


def parse_natural_address(text: str, *, user=None) -> dict:
    """Extract address components from free text (Bangla/English/Banglish).

    Missing components are returned as None and listed in ``missing_fields``.
    The parser never invents house numbers, roads, postal codes, or coordinates.
    """
    raw = normalize_digits(text or "").strip()
    if not raw or len(raw) > 1500:
        return {
            "ok": False,
            "reason": "Send a short address description to parse.",
            "missing_fields": ["address_line"],
        }
    phone_match = re.search(r"\+?\d[\d\s\-().]{6,}\d", raw)
    phone = None
    remainder = raw
    if phone_match:
        candidate = phone_match.group(0).strip()
        try:
            phone = normalize_phone(candidate)
            remainder = raw.replace(phone_match.group(0), " ").strip()
        except AddressError:
            phone = None

    division = _match_keyword(remainder, _DIVISION_KEYWORDS)
    district = _match_keyword(remainder, _DISTRICT_KEYWORDS)

    label = "Home"
    lowered = remainder.casefold()
    if any(word in lowered for word in ("office", "work", "অফিস", "কাজ")):
        label = "Work"
    elif any(word in lowered for word in ("home", "বাসা", "বাড়ি", "বাড়ি")):
        label = "Home"

    # Remove only generic instruction words; keep the meaningful street text.
    tokens = [
        token
        for token in re.split(r"[\s,।;]+", remainder)
        if token
        and token.casefold()
        not in {
            "amar", "আমার", "address", "ঠিকানা", "add", "save", "করো", "koro",
            "jonno", "জন্য", "home", "বাসা", "বাড়ি", "বাড়ি", "office", "অফিস",
        }
    ]
    address_line = " ".join(tokens).strip() or None

    missing = []
    if not phone:
        missing.append("phone")
    if not address_line:
        missing.append("address_line")
    if not district:
        missing.append("district")
    return {
        "ok": bool(address_line),
        "label": label,
        "full_name": (getattr(getattr(user, "customer_profile", None), "full_name", None) or ""),
        "phone": phone,
        "country": "Bangladesh",
        "division": division,
        "district": district,
        "address_line": address_line,
        "latitude": None,
        "longitude": None,
        "missing_fields": missing,
    }


def google_maps_configured() -> bool:
    return bool(str(current_app.config.get("GOOGLE_MAPS_SERVER_API_KEY") or "").strip())


def _google_request(url: str, params: dict) -> dict:
    key = str(current_app.config.get("GOOGLE_MAPS_SERVER_API_KEY") or "").strip()
    if not key:
        raise GeocodingUnavailable("Google Maps is not configured on the server.")
    safe_params = {**params, "key": key}
    try:
        response = requests.get(url, params=safe_params, timeout=8)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        raise GeocodingUnavailable("The location service is unavailable right now.") from error
    if str(payload.get("status") or "") != "OK":
        raise GeocodingUnavailable("The location service could not resolve this place.")
    return payload


def _extract_components(result: dict) -> dict:
    mapping = {"route": "address_line", "locality": "area",
               "sublocality": "area", "administrative_area_level_2": "district",
               "administrative_area_level_1": "division",
               "postal_code": "postal_code", "country": "country"}
    out = {}
    for component in result.get("address_components", []) or []:
        for kind in component.get("types", []) or []:
            if kind in mapping and mapping[kind] not in out:
                out[mapping[kind]] = component.get("long_name")
    coords = (result.get("geometry") or {}).get("location") or {}
    if coords:
        out["latitude"] = coords.get("lat")
        out["longitude"] = coords.get("lng")
    out["place_id"] = result.get("place_id")
    out["formatted_address"] = result.get("formatted_address")
    return out


def geocode_address(address: str) -> dict:
    if not isinstance(address, str) or not 3 <= len(address.strip()) <= 500:
        raise AddressError("Enter a location to search.")
    payload = _google_request(
        "https://maps.googleapis.com/maps/api/geocode/json", {"address": address.strip()}
    )
    return {"ok": True, "components": _extract_components(payload["results"][0])}


def reverse_geocode(latitude, longitude) -> dict:
    lat = _coordinate(latitude, limit=Decimal("90"), field="Latitude")
    lng = _coordinate(longitude, limit=Decimal("180"), field="Longitude")
    if lat is None or lng is None:
        raise AddressError("Provide both latitude and longitude.")
    payload = _google_request(
        "https://maps.googleapis.com/maps/api/geocode/json",
        {"latlng": f"{lat},{lng}"},
    )
    return {"ok": True, "components": _extract_components(payload["results"][0])}
