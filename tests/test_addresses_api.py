"""Tests for the Smart Address & AI location API and parsers."""

import pytest

from app.extensions import db
from app.models import CustomerSavedAddress, User
from app.services.addresses import (
    AddressError,
    normalize_phone,
    parse_natural_address,
    validate_delivery_destination,
)


def _make_user(email, password="password123"):
    user = User(email=email, role="customer")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, email, password="password123"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.get_json()


BASE_ADDRESS = {
    "label": "Home",
    "full_name": "Test Customer",
    "phone": "01712345678",
    "country": "Bangladesh",
    "division": "Dhaka",
    "district": "Dhaka",
    "area": "Mirpur 10",
    "address_line": "House 12, Road 4, Mirpur 10",
    "postal_code": "1216",
}


def test_address_api_requires_auth_and_creates_default(client, app):
    assert client.get("/api/v1/addresses").status_code == 401
    with app.app_context():
        _make_user("addr@example.com")
    _login(client, "addr@example.com")
    created = client.post("/api/v1/addresses", json=BASE_ADDRESS)
    assert created.status_code == 201, created.get_json()
    data = created.get_json()["data"]
    assert data["is_default"] is True
    assert data["phone"] == "+8801712345678"
    assert "Mirpur 10" in data["formatted_address"]

    listed = client.get("/api/v1/addresses").get_json()["data"]
    assert len(listed["addresses"]) == 1
    assert listed["default_address_id"] == data["id"]

    duplicate = client.post("/api/v1/addresses", json=BASE_ADDRESS)
    assert duplicate.status_code == 422


def test_address_validation_and_label_errors(client, app):
    with app.app_context():
        _make_user("validate@example.com")
    _login(client, "validate@example.com")
    missing = dict(BASE_ADDRESS)
    missing.pop("address_line")
    missing.pop("area")
    missing.pop("district")
    missing.pop("division")
    assert client.post("/api/v1/addresses", json=missing).status_code == 422
    bad_label = {**BASE_ADDRESS, "label": "Vacation"}
    assert client.post("/api/v1/addresses", json=bad_label).status_code == 422
    bad_coords = {**BASE_ADDRESS, "latitude": 500, "longitude": 90}
    assert client.post("/api/v1/addresses", json=bad_coords).status_code == 422
    half_coords = {**BASE_ADDRESS, "latitude": 23.8}
    assert client.post("/api/v1/addresses", json=half_coords).status_code == 422
    bad_phone = {**BASE_ADDRESS, "phone": "abc"}
    assert client.post("/api/v1/addresses", json=bad_phone).status_code == 422


def test_address_ownership_and_default_rotation(client, app):
    with app.app_context():
        _make_user("owner-addr@example.com")
        _make_user("other-addr@example.com")
    _login(client, "owner-addr@example.com")
    first = client.post("/api/v1/addresses", json=BASE_ADDRESS).get_json()["data"]
    second = client.post(
        "/api/v1/addresses",
        json={**BASE_ADDRESS, "label": "Work", "address_line": "Office 5, Banani, Dhaka"},
    ).get_json()["data"]
    assert first["is_default"] and not second["is_default"]

    promoted = client.post(f"/api/v1/addresses/{second['id']}/default")
    assert promoted.status_code == 200
    listed = client.get("/api/v1/addresses").get_json()["data"]
    assert listed["default_address_id"] == second["id"]

    edited = client.patch(
        f"/api/v1/addresses/{second['id']}",
        json={**BASE_ADDRESS, "label": "Work", "address_line": "Office 6, Banani, Dhaka"},
    )
    assert edited.status_code == 200
    assert "Office 6" in edited.get_json()["data"]["address_line"]

    # Another user cannot read, edit, or delete the address.
    client.post("/api/v1/auth/logout")
    _login(client, "other-addr@example.com")
    assert client.get(f"/api/v1/addresses/{first['id']}").status_code == 404
    assert client.patch(f"/api/v1/addresses/{first['id']}", json=BASE_ADDRESS).status_code == 404
    assert client.delete(f"/api/v1/addresses/{first['id']}").status_code == 404
    assert client.post(f"/api/v1/addresses/{first['id']}/default").status_code == 404
    assert client.get("/api/v1/addresses").get_json()["data"]["addresses"] == []

    client.post("/api/v1/auth/logout")
    _login(client, "owner-addr@example.com")
    deleted = client.delete(f"/api/v1/addresses/{second['id']}")
    assert deleted.status_code == 200
    listed = client.get("/api/v1/addresses").get_json()["data"]
    assert len(listed["addresses"]) == 1
    assert listed["addresses"][0]["is_default"] is True


def test_delivery_zone_validation(client, app):
    with app.app_context():
        _make_user("zone@example.com")
    _login(client, "zone@example.com")
    eligible = client.post("/api/v1/addresses/validate", json={"country": "Bangladesh", "division": "Dhaka", "district": "Dhaka"})
    assert eligible.status_code == 200
    assert eligible.get_json()["data"]["eligible"] is True
    missing = client.post("/api/v1/addresses/validate", json={"country": "Bangladesh"})
    assert missing.get_json()["data"]["eligible"] is False
    abroad = client.post("/api/v1/addresses/validate", json={"country": "Canada", "division": "ON", "district": "Toronto"})
    assert abroad.get_json()["data"]["eligible"] is False
    assert validate_delivery_destination({"country": "Bangladesh", "division": "Dhaka", "district": "Gazipur"})["eligible"] is True


def test_natural_language_and_voice_style_address_parsing():
    parsed = parse_natural_address("আমার বাসার ঠিকানা মিরপুর ১০, ঢাকা, ফোন ০১৭১২৩৪৫৬৭৮")
    assert parsed["district"] == "Dhaka"
    assert parsed["phone"] == "+8801712345678"
    assert parsed["address_line"]
    assert parsed["latitude"] is None and parsed["longitude"] is None

    banglish = parse_natural_address("amar office address Banani, Dhaka, 01712345678")
    assert banglish["label"] == "Work"
    assert banglish["district"] == "Dhaka"
    # Unknown district is never fabricated.
    unknown = parse_natural_address("1216, some unknown place")
    assert unknown["district"] is None
    assert "district" in unknown["missing_fields"]
    assert normalize_phone("০১৭১২৩৪৫৬৭৮") == "+8801712345678"
    with pytest.raises(AddressError):
        normalize_phone("not-a-phone")


def test_geocode_fails_closed_when_not_configured(client, app):
    with app.app_context():
        _make_user("geo@example.com")
    _login(client, "geo@example.com")
    response = client.post("/api/v1/addresses/geocode", json={"address": "Mirpur 10, Dhaka"})
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "GEOCODING_UNAVAILABLE"
    reverse = client.post("/api/v1/addresses/geocode", json={"latitude": 23.8, "longitude": 90.4})
    assert reverse.status_code == 503
    invalid = client.post("/api/v1/addresses/geocode", json={"latitude": 999, "longitude": 90})
    assert invalid.status_code == 422


def test_ai_address_draft_requires_clarification_then_confirms(client, app):
    with app.app_context():
        _make_user("draft@example.com")
    _login(client, "draft@example.com")
    clarification = client.post(
        "/api/v1/ai/address/draft",
        json={"text": "আমি মিরপুর ১০ ঢাকায় থাকি"},
    )
    assert clarification.status_code == 200
    body = clarification.get_json()["data"]
    assert body["requires_clarification"] is True
    assert "phone" in body["missing_fields"]
    with app.app_context():
        assert db.session.query(CustomerSavedAddress).count() == 0

    drafted = client.post(
        "/api/v1/ai/address/draft",
        json={
            "text": "আমি মিরপুর ১০ ঢাকায় থাকি",
            "full_name": "Draft User",
            "phone": "01712345678",
            "label": "Home",
        },
    )
    assert drafted.status_code == 200, drafted.get_json()
    draft_data = drafted.get_json()["data"]
    assert draft_data["requires_confirmation"] is True
    token = draft_data["pending_action"]["token"]
    confirmed = client.post(f"/api/v1/ai/actions/{token}/confirm")
    assert confirmed.status_code == 200, confirmed.get_json()
    assert confirmed.get_json()["data"]["result"]["formatted_address"]
    with app.app_context():
        assert db.session.query(CustomerSavedAddress).count() == 1
