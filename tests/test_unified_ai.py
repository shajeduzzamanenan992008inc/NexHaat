"""Flask/pytest integration tests for the Unified AI Assistant (/api/v1/ai/*).

Requires the full Flask + SQLAlchemy + pytest environment. Verified syntactically
with `python3 -m compileall`; runtime execution is tracked as BLOCKED when pytest
and Flask dependencies are absent from the local container.
"""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def customer_headers(client, customer_user):
    token_res = client.get("/api/v1/auth/csrf")
    csrf = token_res.get_json()["data"]["csrf_token"]
    client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "Password123!"},
        headers={"X-CSRFToken": csrf},
    )
    return {"X-CSRFToken": csrf}


def test_ai_capabilities_and_tools_guest(client):
    res = client.get("/api/v1/ai/capabilities")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["data"]["scope"] == "customer_ai"
    assert body["data"]["human_confirmation_required"] is True

    tools = client.get("/api/v1/ai/tools?scope=admin_ai")
    assert tools.status_code == 200
    # Privilege escalation via client query parameter must be ignored.
    assert tools.get_json()["data"]["scope"] == "customer_ai"


def test_conversations_require_auth_and_isolate_owners(client, customer_headers, customer_user, second_customer_user):
    client.post("/api/v1/auth/logout", headers=customer_headers)
    unauth = client.get("/api/v1/ai/conversations")
    assert unauth.status_code == 401
    csrf = client.get("/api/v1/auth/csrf").get_json()["data"]["csrf_token"]
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "Password123!"},
        headers={"X-CSRFToken": csrf},
    )
    assert relogin.status_code == 200

    created = client.post(
        "/api/v1/ai/conversations",
        json={"title": "Budget audio search"},
        headers=customer_headers,
    )
    assert created.status_code == 201
    conv_id = created.get_json()["data"]["id"]

    listed = client.get("/api/v1/ai/conversations?q=audio", headers=customer_headers)
    assert listed.status_code == 200
    assert any(item["id"] == conv_id for item in listed.get_json()["data"]["conversations"])

    renamed = client.patch(
        f"/api/v1/ai/conversations/{conv_id}",
        json={"title": "Headphones under 2k", "is_archived": True},
        headers=customer_headers,
    )
    assert renamed.status_code == 200
    assert renamed.get_json()["data"]["is_archived"] is True

    # Log in as another user and verify cross-owner isolation.
    client.post("/api/v1/auth/logout", headers=customer_headers)
    csrf2 = client.get("/api/v1/auth/csrf").get_json()["data"]["csrf_token"]
    client.post(
        "/api/v1/auth/login",
        json={"email": second_customer_user.email, "password": "Password123!"},
        headers={"X-CSRFToken": csrf2},
    )
    denied = client.get(f"/api/v1/ai/conversations/{conv_id}")
    assert denied.status_code == 404


def test_memory_blocks_secrets_and_supports_crud(client, customer_headers):
    bad_key = client.post(
        "/api/v1/ai/memory",
        json={"key": "api_key", "value": "secret-value"},
        headers=customer_headers,
    )
    assert bad_key.status_code == 422

    bad_val = client.post(
        "/api/v1/ai/memory",
        json={"key": "card note", "value": "4111 1111 1111 1111"},
        headers=customer_headers,
    )
    assert bad_val.status_code == 422

    ok = client.post(
        "/api/v1/ai/memory",
        json={"key": "Preferred language", "value": "Prefer Bangla replies"},
        headers=customer_headers,
    )
    assert ok.status_code == 201
    mem_id = ok.get_json()["data"]["id"]

    deleted = client.delete(f"/api/v1/ai/memory/{mem_id}", headers=customer_headers)
    assert deleted.status_code == 200


def test_support_ticket_confirmation_is_single_use_and_deduplicated(client, customer_headers):
    chat = client.post(
        "/api/v1/ai/chat",
        json={"message": "create support ticket for my late order", "save_history": True},
        headers=customer_headers,
    )
    assert chat.status_code == 200
    pending = chat.get_json()["data"]["pending_action"]
    assert pending is not None
    assert pending["action_type"] == "support_ticket"

    confirm1 = client.post(
        f"/api/v1/ai/actions/{pending['token']}/confirm",
        json={},
        headers=customer_headers,
    )
    assert confirm1.status_code == 200
    assert confirm1.get_json()["data"]["result"]["ticket_number"].startswith("NH-SUP-")

    # Replay must fail as single-use token.
    confirm2 = client.post(
        f"/api/v1/ai/actions/{pending['token']}/confirm",
        json={},
        headers=customer_headers,
    )
    assert confirm2.status_code == 409


def test_sse_stream_endpoint_returns_event_stream(client, customer_headers):
    res = client.post(
        "/api/v1/ai/chat/stream",
        data=json.dumps({"message": "return policy"}),
        content_type="application/json",
        headers=customer_headers,
    )
    assert res.status_code == 200
    assert "text/event-stream" in res.content_type
    payload = res.get_data(as_text=True)
    assert "event: meta" in payload
    assert "event: delta" in payload
    assert "event: done" in payload
