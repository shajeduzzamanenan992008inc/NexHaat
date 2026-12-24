"""Regression tests for GET/POST /api/v1/support/tickets."""

from app.extensions import db
from app.models import SupportConversation, SupportMessage, User


def _create_user(email, role="customer", password="password123"):
    user = User(email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, email, password="password123"):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200
    return response


def test_support_tickets_require_customer_auth(client, app):
    assert client.get("/api/v1/support/tickets").status_code == 401
    assert (
        client.post(
            "/api/v1/support/tickets",
            json={"subject": "Order help", "message": "Need help with my order."},
        ).status_code
        == 401
    )

    with app.app_context():
        _create_user("seller-support@example.com", role="seller")
    _login(client, "seller-support@example.com")
    assert client.get("/api/v1/support/tickets").status_code == 403
    assert (
        client.post(
            "/api/v1/support/tickets",
            json={"subject": "Order help", "message": "Need help with my order."},
        ).status_code
        == 403
    )


def test_support_ticket_create_list_isolation_and_status_mapping(client, app):
    with app.app_context():
        alice = _create_user("alice-support@example.com")
        bob = _create_user("bob-support@example.com")
        pending_case = SupportConversation(
            user_id=alice.id,
            subject="Delayed parcel",
            category="delivery",
            status="pending",
        )
        pending_case.messages.append(
            SupportMessage(
                sender_user_id=alice.id,
                sender_role="customer",
                body="Tracking has not updated in two days.",
            )
        )
        bob_case = SupportConversation(
            user_id=bob.id,
            subject="Bob private issue",
            category="account",
            status="closed",
        )
        bob_case.messages.append(
            SupportMessage(
                sender_user_id=bob.id,
                sender_role="customer",
                body="Private message belonging to Bob.",
            )
        )
        db.session.add_all([pending_case, bob_case])
        db.session.commit()

    _login(client, "alice-support@example.com")
    created = client.post(
        "/api/v1/support/tickets",
        json={
            "subject": "Missing item in order",
            "message": "One item was missing from my delivered box.",
            "category": "order",
        },
    )
    assert created.status_code == 201
    created_data = created.get_json()["data"]
    assert created_data["ticket_number"].startswith("NH-SUP-")
    assert created_data["subject"] == "Missing item in order"
    assert created_data["message"] == "One item was missing from my delivered box."
    assert created_data["category"] == "order"
    assert created_data["status"] == "open"

    listed = client.get("/api/v1/support/tickets")
    assert listed.status_code == 200
    tickets = listed.get_json()["data"]["tickets"]
    assert len(tickets) == 2
    subjects = {item["subject"] for item in tickets}
    assert subjects == {"Missing item in order", "Delayed parcel"}
    assert "Bob private issue" not in subjects
    pending_ticket = next(item for item in tickets if item["subject"] == "Delayed parcel")
    assert pending_ticket["status"] == "in_review"


def test_support_ticket_validation_rejects_invalid_payloads(client, app):
    with app.app_context():
        _create_user("validator-support@example.com")
    _login(client, "validator-support@example.com")

    assert (
        client.post("/api/v1/support/tickets", json={"subject": "hi", "message": "valid message"}).status_code
        == 422
    )
    assert (
        client.post("/api/v1/support/tickets", json={"subject": "Valid subject", "message": "   "}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/support/tickets",
            json={"subject": "Valid subject", "message": "Need help", "category": "invalid"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/support/tickets",
            json={"subject": 123, "message": "Need help"},
        ).status_code
        == 422
    )


def test_support_ticket_pagination_and_empty_results(client, app):
    with app.app_context():
        _create_user("pager-support@example.com")
    _login(client, "pager-support@example.com")

    empty = client.get("/api/v1/support/tickets")
    assert empty.status_code == 200
    assert empty.get_json()["data"]["tickets"] == []
    assert empty.get_json()["pagination"] == {"page": 1, "limit": 20, "total": 0}

    for idx in range(3):
        created = client.post(
            "/api/v1/support/tickets",
            json={
                "subject": f"Support ticket {idx}",
                "message": f"Question details number {idx}.",
                "category": "order",
            },
        )
        assert created.status_code == 201

    page_one = client.get("/api/v1/support/tickets?page=1&limit=2")
    assert page_one.status_code == 200
    body = page_one.get_json()
    assert len(body["data"]["tickets"]) == 2
    assert body["pagination"] == {"page": 1, "limit": 2, "total": 3}

    page_two = client.get("/api/v1/support/tickets?page=2&limit=2")
    assert page_two.status_code == 200
    assert len(page_two.get_json()["data"]["tickets"]) == 1

    assert client.get("/api/v1/support/tickets?page=0&limit=20").status_code == 422
    assert client.get("/api/v1/support/tickets?page=1&limit=101").status_code == 422
    assert client.get("/api/v1/support/tickets?page=abc").status_code == 422


def test_support_ticket_duplicate_submission_is_idempotent(client, app):
    with app.app_context():
        _create_user("dup-support@example.com")
    _login(client, "dup-support@example.com")

    payload = {
        "subject": "Double click test",
        "message": "Submitted twice within a few seconds.",
        "category": "delivery",
    }
    first = client.post("/api/v1/support/tickets", json=payload)
    second = client.post("/api/v1/support/tickets", json=payload)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.get_json()["data"]["ticket_number"] == second.get_json()["data"]["ticket_number"]

    listed = client.get("/api/v1/support/tickets")
    assert listed.get_json()["pagination"]["total"] == 1


def test_support_ticket_db_failure_rolls_back_without_leaking_internals(client, app, monkeypatch):
    from sqlalchemy.exc import OperationalError

    with app.app_context():
        _create_user("dbfail-support@example.com")
    _login(client, "dbfail-support@example.com")

    def boom():
        raise OperationalError("SELECT 1", {}, Exception("sensitive db detail"))

    monkeypatch.setattr(db.session, "commit", boom)
    response = client.post(
        "/api/v1/support/tickets",
        json={"subject": "Database error test", "message": "Should return safe 500."},
    )
    assert response.status_code == 500
    err = response.get_json()["error"]
    assert err["code"] == "INTERNAL_ERROR"
    assert "sensitive db detail" not in err["message"]


def test_support_ticket_respects_csrf_when_enabled(app):
    app.config["WTF_CSRF_ENABLED"] = True
    csrf_client = app.test_client()
    with app.app_context():
        _create_user("csrf-support@example.com")
    csrf_token = csrf_client.get("/api/v1/auth/csrf").get_json()["data"]["csrf_token"]
    login = csrf_client.post(
        "/api/v1/auth/login",
        json={"email": "csrf-support@example.com", "password": "password123"},
        headers={"X-CSRFToken": csrf_token},
    )
    assert login.status_code == 200
    missing_csrf = csrf_client.post(
        "/api/v1/support/tickets",
        json={"subject": "CSRF check", "message": "Should be blocked without token."},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.get_json()["error"]["code"] == "CSRF_ERROR"
