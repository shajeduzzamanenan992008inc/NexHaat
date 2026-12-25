"""Paired devices become ordinary capabilities of the one AI.

WHY THIS EXISTS
    `omega_connect.gateway` can already pair a phone and route one typed
    command to it. That is transport. The assistant still had no way to *find*
    a phone feature: the gateway's device list was not in the capability
    registry, so "check my phone's battery" had no capability to select and no
    permission row to check.

    This module is the adapter, and only the adapter. For every capability a
    paired device reported, it registers one row:

        device.android_4f2a1c.battery_status

    The row's handler calls `gateway.command_router.route(...)`, which is the
    same authenticated, capability-checked, timed-out path every other device
    command uses. Nothing here talks to a phone directly and nothing here
    decides anything: the registry owns validation, permission and
    verification.

HONESTY RULES THIS MODULE FOLLOWS
    * A device that is offline makes its rows unavailable, with a reason. A
      row is never "ready" because a device was paired yesterday.
    * A capability the device did not report is not registered at all.
    * Sensitive phone operations (SMS, calls, camera, microphone, location,
      screen capture) are `confirm_always`: only a human in the desktop app can
      approve them, and a device-side request can never approve itself.
    * No gateway, no rows. `attach()` is called by the gateway itself, so an
      install without OMEGA Connect reports "not attached" instead of a table
      of capabilities that cannot run.

    `sync()` is cheap and in-memory: it re-reads the gateway's device records
    and re-registers rows. Call it after pairing, after authentication and
    before answering a discovery request.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import re
import threading
import time
from typing import Any

from app.ai.core.intelligence.registry import (
    ADMIN, Capability, NETWORK, READ, SYSTEM, WRITE, registry,
)

# Phone operations a person must approve each time. The gateway also checks the
# device's own permission list; this is the model-facing half of the rule.
_SENSITIVE = {
    "sms", "send_sms", "call", "make_call", "dial", "camera", "photo",
    "microphone", "record", "location", "get_location", "screen_capture",
    "screen", "notifications", "contacts", "files", "install", "uninstall",
    "accessibility", "tap", "swipe",
}

_SECRET_WORDS = re.compile(r"(secret|token|password|credential|otp|pin)", re.I)
_SLUG = re.compile(r"[^a-z0-9]+")


def _slug(value: str) -> str:
    return _SLUG.sub("_", str(value or "").strip().lower()).strip("_") or "unknown"


_GATEWAY: Any = None
_LOCK = threading.RLock()
_REGISTERED: set[str] = set()
_LAST_SYNC = 0.0


# ── attachment ───────────────────────────────────────────────────────────────
def attach(gateway: Any) -> None:
    """Bind this adapter to a live `OmegaGateway` (or a test double)."""
    global _GATEWAY
    with _LOCK:
        _GATEWAY = gateway


def detach() -> None:
    global _GATEWAY
    with _LOCK:
        _GATEWAY = None


def attached() -> bool:
    return _GATEWAY is not None


def gateway() -> Any:
    return _GATEWAY


# ── reading devices ──────────────────────────────────────────────────────────
def paired_devices() -> list[dict]:
    """The gateway's device records, as public dicts. Never raises."""
    gw = _GATEWAY
    if gw is None:
        return []
    try:
        manager = getattr(gw, "device_manager", None)
        rows = manager.list_devices() if manager is not None else []
        return [r for r in rows if isinstance(r, dict) and not r.get("revoked")]
    except Exception:                                    # noqa: BLE001
        return []


def _record(device_id: str) -> dict | None:
    gw = _GATEWAY
    if gw is None:
        return None
    try:
        manager = getattr(gw, "device_manager", None)
        found = manager.get(device_id) if manager is not None else None
        if found is None:
            return None
        data = found.to_dict() if hasattr(found, "to_dict") else dict(found)
        return data if not data.get("revoked") else None
    except Exception:                                    # noqa: BLE001
        return None


# ── one call ─────────────────────────────────────────────────────────────────
def execute(device_id: str, action: str, parameters: dict | None = None, *,
            timeout: float = 30.0) -> dict:
    """Route one typed operation to one paired device. Never raises.

    Runs `command_router.route` on the gateway's own event loop and waits for
    the answer on this thread, so it is safe to call from a tool worker (which
    is where capability handlers run).
    """
    gw = _GATEWAY
    if gw is None:
        return dict(ok=False, error="no device gateway is attached to this process")
    loop = getattr(gw, "_loop", None)
    router = getattr(gw, "command_router", None)
    if router is None:
        return dict(ok=False, error="the device gateway has no command router")
    if loop is None or loop.is_closed() or not loop.is_running():
        return dict(ok=False, error="the device gateway is not running in this process")

    started = time.monotonic()
    try:
        future = asyncio.run_coroutine_threadsafe(
            router.route(device_id, action, dict(parameters or {}), timeout=timeout),
            loop)
    except Exception as e:                               # noqa: BLE001
        return dict(ok=False, error=f"the device call could not be scheduled: {e}")

    try:
        payload = future.result(timeout=timeout + 5.0)
    except concurrent.futures.TimeoutError:
        future.cancel()
        return dict(ok=False, error=f"{device_id} did not answer within {timeout:g}s",
                    timeout=True,
                    latency=round(time.monotonic() - started, 3))
    except Exception as e:                               # noqa: BLE001
        return dict(ok=False, error=f"{type(e).__name__}: {e}",
                    latency=round(time.monotonic() - started, 3))

    latency = round(time.monotonic() - started, 3)
    if not isinstance(payload, dict):
        return dict(ok=True, result=payload, device=device_id, action=action,
                    latency=latency)
    ok = bool(payload.get("success", payload.get("ok", False)))
    data = payload.get("data", payload.get("result"))
    error = str(payload.get("error") or "")
    if ok and data is None:
        data = payload
    out = dict(ok=ok, result=data, device=device_id, action=action,
               latency=latency, error="" if ok else (error or "the device refused the call"))
    for key in ("error_code", "request_id", "missing"):
        if key in payload:
            out[key] = payload[key]
    return out


# ── rows ─────────────────────────────────────────────────────────────────────
def _make_available(device_id: str):
    def check() -> tuple[bool, str]:
        record = _record(device_id)
        if record is None:
            return False, "the device is no longer paired"
        if not record.get("online"):
            return False, f"{record.get('name') or device_id} is offline"
        if _GATEWAY is None:
            return False, "no device gateway is attached"
        return True, ""
    return check


def _make_handler(device_id: str, action: str, timeout: float):
    def run(args: dict, ctx: dict) -> dict:
        payload = dict(args or {})
        # Never forward a caller's confirmation flag to the device: a device
        # call is authorised here, by the gateway and the registry, not by an
        # argument a model supplied.
        payload.pop("confirmed", None)
        return execute(device_id, action, payload, timeout=timeout)
    return run


def _capability_for(record: dict, action: str) -> Capability:
    device_id = str(record.get("device_id") or "")
    platform = _slug(record.get("platform") or "device")
    name = str(record.get("name") or device_id)
    cap_slug = _slug(action)
    category = "device"
    sensitive = cap_slug in _SENSITIVE or any(w in cap_slug for w in ("sms", "call", "camera"))
    permissions = (SYSTEM, NETWORK) + ((ADMIN,) if sensitive else ())
    description = (
        f"{action.replace('_', ' ')} on the user's {platform} device "
        f"({name}). Runs through the paired-device adapter; availability is "
        f"reported honestly when the device is offline.")
    return Capability(
        id=f"device.{_slug(device_id)}.{cap_slug}",
        name=f"{action.replace('_', ' ')} ({name})",
        description=description,
        category=category,
        handler=_make_handler(device_id, action, 30.0),
        input_schema={"type": "OBJECT", "properties": {},
                      "additionalProperties": True},
        output_schema={"type": "OBJECT"},
        permissions=tuple(dict.fromkeys(permissions)),
        timeout=35.0,
        available=_make_available(device_id),
        confirm_always=sensitive,
        source="device",
        tags=(platform, name.lower(), "phone", "android", cap_slug),
    )


def sync() -> dict:
    """Register one row per paired-device capability, and retire stale rows.

    Returns `{ok, registered, removed, devices}`. Cheap: no imports, no I/O
    beyond the gateway's already-loaded device records.
    """
    global _LAST_SYNC
    with _LOCK:
        devices = paired_devices()
        wanted: dict[str, Capability] = {}
        skipped: list[str] = []
        for record in devices:
            if not record.get("online"):
                # Offline devices keep no rows: a capability that cannot run
                # must not appear in discovery at all. The device row is
                # re-added the moment the device authenticates again.
                continue
            for raw in record.get("capabilities") or []:
                action = str(raw or "").strip()
                if not action or _SECRET_WORDS.search(action):
                    skipped.append(action)
                    continue
                cap = _capability_for(record, action)
                wanted[cap.id] = cap

        removed = 0
        for cap_id in sorted(_REGISTERED - set(wanted)):
            if registry.unregister(cap_id):
                removed += 1
            _REGISTERED.discard(cap_id)

        added = 0
        for cap_id, cap in wanted.items():
            result = registry.register(cap, replace=True)
            if result.get("ok"):
                added += 1
                _REGISTERED.add(cap_id)

        _LAST_SYNC = time.time()
        return dict(ok=True, registered=added, removed=removed,
                    devices=len(devices), skipped=skipped)


def last_sync() -> float:
    return _LAST_SYNC


def summary() -> dict:
    return dict(attached=_GATEWAY is not None, rows=len(_REGISTERED),
                devices=len(paired_devices()), last_sync=_LAST_SYNC)
