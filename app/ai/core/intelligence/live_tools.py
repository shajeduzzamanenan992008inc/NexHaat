"""Governed adapters for tools exposed by the desktop Live Voice session."""
from __future__ import annotations

import json
import re
import uuid
from typing import Any, Callable

from app.ai.core.intelligence.registry import (
    ADMIN,
    EXECUTE,
    NETWORK,
    READ,
    SYSTEM,
    WRITE,
    Capability,
    infer_permissions,
)

_READ_ONLY = frozenset({
    "recall_memory", "get_sensorium_telemetry", "check_instagram_messages",
    "clipboard_processor", "instagram_get_user_info", "web_search",
    "weather_report", "connect_list_devices", "connect_get_device",
    "connect_get_capabilities", "screen_process", "daily_briefing",
    "system_diagnostics", "mcp_status", "file_read", "glob", "grep",
    "skill_list", "todo_read",
})
_LOW_RISK = frozenset({
    "undo", "background_monitor", "presentation_builder", "spreadsheet_builder",
    "word_document", "pdf_document", "save_memory", "spotify_controller",
    "circuit_assembler", "geospatial_globe", "calorie_counter", "pushup_counter",
    "generate_image", "python_repl", "todo_write",
})
_ALWAYS_CONFIRM = frozenset({
    "execute_protocol", "dev_agent", "instagram_reply", "instagram_send_dm",
    "instagram_post_photo", "instagram_post_reel", "open_app", "send_message",
    "reminder", "youtube_video", "computer_settings", "smart_home_control",
    "connect_execute", "unlock_device", "connect_pair_device",
    "connect_disconnect_device", "browser_control", "desktop_control",
    "agent_task", "computer_control", "game_updater", "file_processor",
    "shutdown_omega", "auto_heal", "call_screening", "skill_forge",
    "dynamic_skill", "upload_video", "reverse_engineer", "bash", "file_edit",
    "file_write", "git_manager", "test_and_heal", "subagent_task",
    "skill_execute", "skill_install",
})
_CONDITIONAL_CONFIRM = frozenset({
    "manage_local_model", "system_manager", "file_controller", "smart_organizer",
    "calendar_scheduler", "google_workspace",
})
_READ_ACTIONS = frozenset({
    "status", "list", "get", "read", "search", "find", "preview", "dry_run",
    "stats", "health", "history", "check", "capabilities", "show", "unread",
})
_MUTATING_ACTIONS = frozenset({
    "delete", "remove", "erase", "wipe", "write", "edit", "overwrite", "move",
    "rename", "copy", "create", "send", "reply", "post", "publish", "upload",
    "download", "install", "uninstall", "kill", "terminate", "shutdown", "restart",
    "pair", "disconnect", "unlock", "execute", "organize", "apply", "schedule",
    "create_event", "update_event", "delete_event", "send_email", "send_message",
    "save", "pull", "set_active", "toggle_offline",
})
_SENSITIVE_ARG = re.compile(
    r"(password|passphrase|secret|token|credential|api.?key|access.?key|"
    r"private.?key|authorization|cookie)", re.I)


def _confirmation_for(name: str, args: dict) -> bool:
    if name in _ALWAYS_CONFIRM:
        return True
    if name not in _CONDITIONAL_CONFIRM:
        return name not in _READ_ONLY and name not in _LOW_RISK
    action = str(args.get("action") or args.get("operation") or "").strip().lower()
    if name == "manage_local_model":
        return action not in {"", "status", "list"}
    if name == "system_manager":
        if not action:
            return True
        tokens = set(re.findall(r"[a-z0-9]+", action))
        return bool(tokens & _MUTATING_ACTIONS) or any(
            word in action for word in ("kill", "close", "terminate", "stop"))
    if name == "file_controller":
        return action not in _READ_ACTIONS
    if name == "smart_organizer":
        return action not in {"preview", "dry_run", "list", "stats", "find_duplicates"}
    if name == "calendar_scheduler":
        return action not in _READ_ACTIONS
    if name == "google_workspace":
        return action not in _READ_ACTIONS
    return True


def build_live_capability(name: str, declaration: dict,
                          handler: Callable[[dict, dict], Any], *,
                          source_kind: str = "desktop",
                          registered: Capability | None = None) -> Capability:
    """Create a scoped declaration with explicit fail-closed risk policy.

    Static desktop declarations reuse the canonical registry's permissions when
    available. Dynamic skills and MCP tools are treated as critical and require
    a human approval because their source metadata can change independently.
    """
    name = str(name or "").strip()
    description = str((declaration or {}).get("description") or "").strip()
    schema = (declaration or {}).get("parameters")
    if not name or not description or not isinstance(schema, dict):
        raise ValueError("Live tool declaration requires name, description, and parameters")
    safe_id = re.sub(r"[^a-z0-9_.:-]+", "_", name.lower()).strip("_.:-")
    safe_id = safe_id[:75] or "tool"

    if source_kind in {"mcp", "dynamic_skill"}:
        permissions = (READ, WRITE, SYSTEM, NETWORK, EXECUTE, ADMIN)
        confirm_always = True
        risk = "critical"
        timeout = 120.0
        registered_verify = None
        availability = None
        resource_requirements = {"timeout_seconds": timeout, "source": source_kind}
    else:
        permissions = tuple(registered.permissions) if registered else infer_permissions(name, description)
        confirm_always = (bool(registered.confirm_always) or name in _ALWAYS_CONFIRM
                          if registered else name in _ALWAYS_CONFIRM)
        timeout = float(registered.timeout) if registered else 90.0
        # The desktop dispatcher is a legacy adapter with different result
        # shapes from the registered handler. Do not reuse a verifier written
        # for that other handler and misrepresent its outcome.
        registered_verify = None
        availability = registered.available if registered else None
        if name in _CONDITIONAL_CONFIRM:
            confirm_always = False
        risk = ("critical" if ADMIN in permissions else
                "high" if confirm_always else
                registered.risk_level() if registered else
                "moderate" if any(p != READ for p in permissions) else "low")
        resource_requirements = {"timeout_seconds": timeout, "source": source_kind}

    return Capability(
        id=f"live.{safe_id}",
        name=name,
        description=description,
        category="live_voice",
        handler=handler,
        input_schema=schema,
        output_schema={"type": "OBJECT"},
        permissions=permissions,
        timeout=timeout,
        available=availability,
        verify=registered_verify,
        error_contract="a structured result with ok/result/error; never raises",
        idempotent=False,
        confirm_always=confirm_always,
        source=f"live_voice:{source_kind}",
        tool_name=name,
        risk_classification=risk,
        # The legacy Live dispatcher can hand work to OS threads and external
        # providers, so cancelling its coroutine does not always stop the work.
        supports_cancellation=False,
        resource_requirements=resource_requirements,
        audit_required=True,
        requires_confirmation=(
            (lambda args: _confirmation_for(name, args))
            if not confirm_always and source_kind == "desktop" else None),
    )


def safe_confirmation_detail(name: str, arguments: dict) -> str:
    """Summarize arguments for the local approval HUD without exposing secrets."""
    def clean(key: str, value: Any, depth: int = 0) -> Any:
        if _SENSITIVE_ARG.search(key):
            return "[redacted]"
        if isinstance(value, str):
            return value[:180]
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        if depth < 2 and isinstance(value, dict):
            return {str(child_key): clean(str(child_key), child, depth + 1)
                    for child_key, child in list(value.items())[:8]}
        if depth < 2 and isinstance(value, (list, tuple)):
            return [clean("", item, depth + 1) for item in value[:8]]
        return f"<{type(value).__name__}>"

    sanitized = {str(key): clean(str(key), value)
                 for key, value in list((arguments or {}).items())[:20]}
    try:
        rendered = json.dumps(sanitized, ensure_ascii=False, sort_keys=True)
    except Exception:
        rendered = "arguments omitted"
    return f"Tool: {name}\nArguments: {rendered[:800]}"


def execute_dynamic_via_registry(name: str, arguments: dict | None = None, *,
                                 player=None, source: str = "agent") -> str:
    """Invoke a loaded dynamic skill through the central registry and HUD gate."""
    from dataclasses import replace

    from app.ai.core.intelligence.registry import registry
    from app.ai.core.intelligence.orchestrator import orchestrator

    # A desktop command is still a request; it is not an approval token. Only
    # the HUD callback below may re-enter as source="user".
    if source not in {"model", "agent"}:
        source = "agent"
    registry.ensure_loaded(full=False)
    capability = registry.get(name)
    if capability is None:
        # A just-created skill is added after the registry's initial discovery.
        try:
            registry.load_features()
        except Exception:
            pass
        capability = registry.get(name)
    if capability is None:
        return f"No unique registered capability matches '{name}'."

    capability = replace(
        capability,
        permissions=(READ, WRITE, SYSTEM, NETWORK, EXECUTE, ADMIN),
        confirm_always=True,
        risk_classification="critical",
        source="dynamic_registry_adapter",
        supports_cancellation=False,
        audit_required=True,
    )
    args = dict(arguments or {})
    task_id = f"dynamic_{uuid.uuid4().hex[:12]}"
    context = {"player": player, "execution_id": task_id}
    result = registry.invoke_declared(capability, args, context, source=source)

    if result.get("needs_confirmation"):
        from app.ai.core.confirm import request_if_idle

        def _approved():
            approved = registry.invoke_declared(
                capability, args, context, source="user")
            orchestrator.record_tool_outcome(
                name, ok=bool(approved.get("ok")), verified=False,
                status="completed" if approved.get("ok") else "failed",
                task_id=task_id)
            if player is not None and hasattr(player, "write_log"):
                state = "completed" if approved.get("ok") else "failed"
                player.write_log(f"SYS: Confirmed dynamic skill {name}: {state}")
            return (f"{name} completed." if approved.get("ok")
                    else f"{name} did not complete.")

        def _cancelled(status):
            orchestrator.record_tool_outcome(
                name, ok=False, verified=False, status=status, task_id=task_id)

        prompt = request_if_idle(
            f"{task_id}", f"Approve dynamic skill {name}",
            safe_confirmation_detail(name, args), _approved,
            on_cancel=_cancelled)
        if prompt.startswith("[CONFIRMATION_PENDING]"):
            orchestrator.record_tool_outcome(
                name, ok=False, verified=False,
                status="confirmation_pending", task_id=task_id)
        else:
            orchestrator.record_tool_outcome(
                name, ok=False, verified=False, status="failed", task_id=task_id)
        return prompt

    orchestrator.record_tool_outcome(
        name, ok=bool(result.get("ok")), verified=False,
        task_id=task_id)
    return str(result.get("text") or result.get("error") or "The skill returned no result.")
