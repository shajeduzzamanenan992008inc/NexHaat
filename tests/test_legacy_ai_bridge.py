"""Tests for the bridge that connects legacy desktop AI modules to NexHaat AI tools."""

from app.ai.core.legacy_bridge import (
    capability_catalog,
    legacy_ai_summary,
    legacy_module_catalog,
    run_capability,
)
from app.ai.core.permissions import AI_SCOPE_CUSTOMER
from app.ai.marketplace_tools import build_customer_tool_registry


def test_legacy_catalog_is_honest_and_lists_connected_modules():
    summary = legacy_ai_summary()
    catalog = legacy_module_catalog()
    assert summary["legacy_modules_total"] == catalog["total_modules"]
    assert "intelligence.planning" in summary["connected_modules"]
    assert "intelligence.quantitative" in summary["connected_modules"]
    statuses = {item["module"]: item["status"] for item in catalog["modules"]}
    assert statuses["intelligence.planning"] == "connected"
    assert statuses["intelligence.quantitative"] == "connected"
    assert all(item["status"] in {"connected", "available", "unavailable"} for item in catalog["modules"])


def test_capability_catalog_lists_bounded_read_only_capabilities():
    catalog = capability_catalog()
    names = {item["name"] for item in catalog["connected_capabilities"]}
    assert {
        "plan_tasks",
        "infer_hypotheses",
        "solve_quantitative",
        "verify_quantitative",
        "search_knowledge_index",
        "audit_knowledge_index",
    } <= names
    assert all(item["read_only"] for item in catalog["connected_capabilities"])


def test_solve_quantitative_returns_verified_result():
    result = run_capability(
        "solve_quantitative",
        {
            "problem": {
                "inputs": {"quantity": 3, "price": "2.5"},
                "steps": [{"id": "total", "op": "multiply", "args": ["quantity", "price"]}],
                "target": "total",
                "constraints": [],
            }
        },
    )
    assert result["ok"] is True
    assert result["result"]["value"] == "15/2"
    assert result["result"]["verification"]["valid"] is True


def test_plan_tasks_reports_ready_and_waiting():
    result = run_capability(
        "plan_tasks",
        {
            "tasks": [
                {"id": "a", "description": "First step"},
                {"id": "b", "description": "Second step", "depends_on": ["a"]},
            ]
        },
    )
    assert result["ok"] is True
    assert result["result"]["layers"] == [["a"], ["b"]]
    assert result["result"]["ready"] == ["a"]
    assert result["result"]["waiting"] == {"b": ["a"]}


def test_infer_hypotheses_keeps_evidence_provenance():
    result = run_capability(
        "infer_hypotheses",
        {
            "problem": {
                "evidence": [
                    {
                        "id": "e1",
                        "kind": "observation",
                        "verified": True,
                        "source": "test",
                        "proposition": "in_stock",
                        "positive": True,
                    }
                ],
                "rules": [],
                "hypotheses": [{"id": "h1", "proposition": "in_stock", "positive": True}],
            }
        },
    )
    assert result["ok"] is True
    assert result["result"]["hypotheses"][0]["status"] == "supported"
    assert result["result"]["hypotheses"][0]["support"]["sources"] == ["test"]


def test_knowledge_index_search_and_audit_are_read_only():
    records = [
        {"record_id": "r1", "key": "return_policy", "value": "7 days return"},
        {"record_id": "r2", "key": "return_policy", "value": "10 days return"},
    ]
    audit = run_capability("audit_knowledge_index", {"records": records})
    assert audit["ok"] is True
    assert audit["result"]["record_count"] == 2
    assert audit["result"]["key_conflicts"] == [["r1", "r2"]]
    search = run_capability(
        "search_knowledge_index", {"records": records, "query": "return policy", "limit": 5}
    )
    assert search["ok"] is True
    assert search["result"]["results"]


def test_unknown_capability_and_invalid_input_are_rejected():
    assert run_capability("unknown_capability", {})["code"] == "UNKNOWN_CAPABILITY"
    assert run_capability("solve_quantitative", {"problem": "not-an-object"})["code"] == "INVALID_INPUT"
    assert run_capability("plan_tasks", {"tasks": "not-a-list"})["code"] == "INVALID_INPUT"


def test_legacy_ai_tools_are_registered_for_customer_scope():
    registry = build_customer_tool_registry()
    assert "legacy_ai_capabilities" in registry.names
    assert "legacy_ai_capability" in registry.names
    listed = registry.call("legacy_ai_capabilities", scope=AI_SCOPE_CUSTOMER, arguments={})
    assert listed["ok"] is True
    called = registry.call(
        "legacy_ai_capability",
        scope=AI_SCOPE_CUSTOMER,
        arguments={
            "capability": "solve_quantitative",
            "payload": {
                "problem": {
                    "inputs": {"a": 2, "b": 4},
                    "steps": [{"id": "sum", "op": "add", "args": ["a", "b"]}],
                    "target": "sum",
                    "constraints": [],
                }
            },
        },
    )
    assert called["ok"] is True
    assert called["result"]["result"]["value"] == "6"


def test_legacy_capabilities_endpoint_reports_catalog(client):
    response = client.get("/api/v1/ai/legacy")
    assert response.status_code == 200
    payload = response.get_json()
    data = payload.get("data", payload)
    assert data["summary"]["legacy_modules_total"] >= 4
    assert "intelligence.planning" in data["summary"]["connected_modules"]
