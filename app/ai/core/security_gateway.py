"""core/security_gateway.py - OMEGA NEXUS PRIME's native security gateway.

OMEGA NEXUS PRIME is self-contained: policy evaluation, single-use approvals,
the tamper-evident audit trail and execution isolation are all implemented in
this module.  Nothing here imports, probes or requires an external security
installation.

`core/self_backup.py`, `core/evolution/*`, `core/autonomy_core.py`,
`actions/auto_heal_engine.py` and `dashboard/server.py` all reach this module
through :func:`require` / :func:`evaluate` / :func:`check_action`, so a denied
decision stops the caller instead of being advisory.

The audit ledger and approval store live in the user data directory as
``security/audit.jsonl``, ``security/audit.key`` and ``security/approvals.json``.
Their names are data-file names, kept stable so an audit chain written by an
earlier build still verifies; they are not product branding and are never part
of the repository.

Design rules:

* Fail closed.  An unreadable policy, unusable audit key or failed audit write
  denies the operation.
* No override API.  `SecurityDenied` is raised for deny, require-approval,
  quarantine and escalate decisions alike; callers cannot opt out.
* Every decision is audited in an HMAC-SHA256 hash chain stored outside the
  repository, so editing or deleting individual records is detectable.
* Approvals are single-use, operation/target scoped and time limited.  They are
  issued explicitly through :func:`issue_approval`; the authenticated dashboard
  is the intended issuer.
* Execution is only offered through a Docker sandbox with a pinned image.  When
  Docker or the image is unavailable, this module refuses execution rather than
  falling back to an unconfined subprocess.
* Writes are confined: `is_within` / `assert_within` implement the workspace
  boundary used by the sandbox and by callers that write on the user's behalf.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.ai.core.user_paths import get_user_data_dir

BASE_DIR = Path(__file__).resolve().parent.parent
POLICY_PATH = BASE_DIR / "config" / "security_policy.json"
POLICY_DISPLAY = "config/security_policy.json"

SECURITY_DIR = get_user_data_dir() / "security"
AUDIT_PATH = SECURITY_DIR / "audit.jsonl"
AUDIT_KEY_PATH = SECURITY_DIR / "audit.key"
APPROVALS_PATH = SECURITY_DIR / "approvals.json"
EMERGENCY_STOP_PATH = SECURITY_DIR / "emergency_stop.json"
AUDIT_MAX_BYTES = 2 * 1024 * 1024
AUDIT_SEGMENTS = 3

# Ledger files written before the gateway was renamed.  The audit key is
# unchanged by the rename, so moving a legacy ledger to its current name keeps
# the HMAC chain verifiable instead of starting a silent second history.
_LEGACY_DATA_NAMES = {
    "guardian_audit.jsonl": AUDIT_PATH.name,
    "guardian_audit.key": AUDIT_KEY_PATH.name,
    "guardian_approvals.json": APPROVALS_PATH.name,
}
_MIGRATION_LOCK = threading.Lock()
_migrated = False


def _migrate_legacy_data_files() -> None:
    """One-time in-place rename of ledger files created by earlier builds."""
    global _migrated
    if _migrated:
        return
    with _MIGRATION_LOCK:
        if _migrated:
            return
        try:
            if not SECURITY_DIR.is_dir():
                _migrated = True
                return
            for legacy_name, current_name in _LEGACY_DATA_NAMES.items():
                candidates = [(legacy_name, current_name)] + [
                    (f"{legacy_name}.{index}", f"{current_name}.{index}")
                    for index in range(1, AUDIT_SEGMENTS + 1)
                ]
                for legacy, current in candidates:
                    source = SECURITY_DIR / legacy
                    target = SECURITY_DIR / current
                    if source.exists() and not target.exists():
                        os.replace(source, target)
        except OSError:
            return  # a locked file is retried on the next call
        _migrated = True

ALLOW = "allow"
DENY = "deny"
REQUIRE_APPROVAL = "require_approval"
QUARANTINE = "quarantine"
ESCALATE = "escalate"
DECISIONS = {ALLOW, DENY, REQUIRE_APPROVAL, QUARANTINE, ESCALATE}

# operation -> (policy capability, approval always required)
# ``None`` means the operation is read-only and needs no capability grant.
OPERATIONS: Dict[str, tuple[Optional[str], bool]] = {
    "read": (None, False),
    "diagnose": (None, False),
    "analyze_source": (None, False),
    "report": (None, False),
    "status": (None, False),
    "network_research": ("network", False),
    "repository_acquisition": ("network", True),
    "repository_clone": ("network", True),
    "file_write": ("writes", False),
    "lab_workspace_create": ("writes", False),
    "lab_write": ("writes", False),
    "code_generation": ("network", False),
    "config_change": ("writes", True),
    "dependency_install": ("execution", True),
    "process_execution": ("execution", True),
    "lab_execute": ("execution", False),
    "dashboard_control": ("writes", False),
    "backup_create": ("writes", False),
    "backup_verify": (None, False),
    "backup_restore": ("writes", False),
    "backup_prune": ("writes", False),
    "recovery": ("writes", False),
    "production_integration": ("writes", True),
    "security_policy_change": ("writes", True),
    "privileged_engine": ("writes", True),
}

_APPROVED_ACTIONS = {
    "integrate": "production_integration",
    "deploy": "production_integration",
    "publish": "production_integration",
    "modify_security": "security_policy_change",
    "replace_credentials": "security_policy_change",
    "disable_security": "privileged_engine",
    "restore_production": "backup_restore",
}
_ACTION_MAP = {
    "diagnose": "diagnose",
    "research": "network_research",
    "read_public_docs": "network_research",
    "analyze_source": "analyze_source",
    "evaluate": "analyze_source",
    "propose": "report",
    "report": "report",
    "backup_create": "backup_create",
    "backup_verify": "backup_verify",
    "lab_create": "lab_workspace_create",
    "lab_write": "lab_write",
    "lab_validate": "analyze_source",
    "lab_test": "lab_execute",
}

# ── native policy ──────────────────────────────────────────────────────────
# Shipped defaults.  Execution is off unless a pinned sandbox image is
# configured and the user turns it on deliberately in config/security_policy.json.
DEFAULT_POLICY: Dict[str, Any] = {
    "mode": "project-policy",
    "allow_file_writes": True,
    "allow_network": True,
    "allow_execution": False,
    "sandbox_image": "",
}
_POLICY_FLAGS = ("allow_file_writes", "allow_network", "allow_execution")

_SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|passwd|"
    r"authorization|cookie|private[_-]?key)\s*[:=]\s*([^\s,;]+)"
)

_SANDBOX_IMAGE_RE = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?/)*"
    r"[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?"
    r"(?::[A-Za-z0-9._-]{1,128})?"
    r"(?:@sha256:[0-9a-f]{64})?$"
)


class SecurityError(RuntimeError):
    """Base class for security-gateway failures."""


class SecurityUnavailable(SecurityError):
    """The gateway cannot decide safely; sensitive work must stop."""


class SecurityAuditError(SecurityError):
    """The protected audit trail is unavailable or failed verification."""


class SecurityDenied(SecurityError):
    """An authoritative security decision refused the operation."""

    def __init__(self, decision: "SecurityDecision") -> None:
        self.decision = decision
        super().__init__(f"{decision.operation}: {decision.decision} - {decision.reason}")


class EmergencyStopError(SecurityError):
    """The emergency stop could not be changed or its audit could not be saved."""


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _canonical(payload: Dict[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str
    ).encode("utf-8")


def _sanitize(value: Any, depth: int = 0) -> Any:
    """Keep audit evidence useful without copying secrets or huge payloads."""
    if depth > 3:
        return "<truncated>"
    if isinstance(value, dict):
        clean: Dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= 24:
                clean["_truncated"] = True
                break
            name = str(key)[:64]
            if _SECRET_RE.search(name):
                clean[name] = "<redacted>"
            else:
                clean[name] = _sanitize(item, depth + 1)
        return clean
    if isinstance(value, (list, tuple, set)):
        return [_sanitize(item, depth + 1) for item in list(value)[:16]]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    text = str(value)
    text = _SECRET_RE.sub(lambda m: f"{m.group(1)}=<redacted>", text)
    text = text.replace("\r", " ").replace("\n", " ")
    return text[:400]


def _safe_target(target: Any) -> str:
    text = str(target or "").replace("\x00", "").replace("\r", " ").replace("\n", " ")
    return _SECRET_RE.sub(lambda m: f"{m.group(1)}=<redacted>", text)[:300]


@dataclass(frozen=True)
class SecurityDecision:
    operation: str
    engine: str
    target: str
    decision: str
    reason: str
    policy: Dict[str, Any]
    evidence: Dict[str, Any] = field(default_factory=dict)
    approval_ref: str = ""
    operation_id: str = ""
    at: float = 0.0

    @property
    def allowed(self) -> bool:
        return self.decision == ALLOW

    def as_dict(self, *, include_evidence: bool = True) -> Dict[str, Any]:
        payload = {
            "operation_id": self.operation_id,
            "at": self.at,
            "at_iso": _iso(self.at) if self.at else "",
            "operation": self.operation,
            "engine": self.engine,
            "target": self.target,
            "decision": self.decision,
            "reason": self.reason,
            "policy": dict(self.policy),
            "approval_ref": self.approval_ref,
        }
        if include_evidence:
            payload["evidence"] = dict(self.evidence)
        return payload


# ── policy loading ─────────────────────────────────────────────────────────
_POLICY_LOCK = threading.RLock()
_POLICY_CACHE: Optional[Dict[str, Any]] = None
_POLICY_STAMP: Optional[tuple] = None


def _fail_closed_policy(error: str) -> Dict[str, Any]:
    policy = {key: DEFAULT_POLICY[key] for key in DEFAULT_POLICY}
    policy["mode"] = "fail-closed"
    for flag in _POLICY_FLAGS:
        policy[flag] = False
    policy["error"] = error
    return policy


def _validate_policy(document: Any) -> tuple[Dict[str, Any], str]:
    """Return (policy, error). An invalid document yields the fail-closed policy."""
    if not isinstance(document, dict):
        return {}, "policy document must be a JSON object"
    policy = {key: DEFAULT_POLICY[key] for key in DEFAULT_POLICY}
    mode = document.get("mode", DEFAULT_POLICY["mode"])
    if not isinstance(mode, str) or not mode.strip():
        return {}, "policy 'mode' must be a non-empty string"
    policy["mode"] = mode.strip()[:64]
    for flag in _POLICY_FLAGS:
        value = document.get(flag, DEFAULT_POLICY[flag])
        if not isinstance(value, bool):
            return {}, f"policy '{flag}' must be true or false"
        policy[flag] = value
    image = document.get("sandbox_image", DEFAULT_POLICY["sandbox_image"])
    if not isinstance(image, str):
        return {}, "policy 'sandbox_image' must be a string"
    image = image.strip()
    if image and not _SANDBOX_IMAGE_RE.match(image):
        return {}, "policy 'sandbox_image' is not a valid image reference"
    policy["sandbox_image"] = image
    return policy, ""


def _policy() -> Dict[str, Any]:
    """Load the project policy, re-reading the file when it changes on disk."""
    global _POLICY_CACHE, _POLICY_STAMP
    with _POLICY_LOCK:
        try:
            stat = POLICY_PATH.stat()
            stamp = (str(POLICY_PATH), stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if _POLICY_CACHE is not None and stamp == _POLICY_STAMP:
            return _POLICY_CACHE
        if stamp is None:
            loaded = {
                "policy": dict(DEFAULT_POLICY),
                "source": "built-in defaults (no config/security_policy.json)",
                "error": "",
            }
        else:
            try:
                document = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                error = f"security policy unreadable: {type(exc).__name__}"
                loaded = {
                    "policy": _fail_closed_policy(error),
                    "source": str(POLICY_PATH),
                    "error": error,
                }
            else:
                policy, error = _validate_policy(document)
                loaded = {
                    "policy": policy if not error else _fail_closed_policy(error),
                    "source": str(POLICY_PATH),
                    "error": error,
                }
        _POLICY_CACHE = loaded
        _POLICY_STAMP = stamp
        return loaded


# ── protected audit trail ──────────────────────────────────────────────────
_AUDIT_LOCK = threading.RLock()
_AUDIT_KEY_CACHE: Optional[tuple[str, bytes]] = None


def _audit_segments_exist() -> bool:
    return AUDIT_PATH.exists() or any(
        AUDIT_PATH.with_name(f"{AUDIT_PATH.name}.{index}").exists()
        for index in range(1, AUDIT_SEGMENTS + 1)
    )


def _audit_key() -> bytes:
    global _AUDIT_KEY_CACHE
    with _AUDIT_LOCK:
        _migrate_legacy_data_files()
        cache_id = str(AUDIT_KEY_PATH.expanduser().resolve(strict=False))
        if _AUDIT_KEY_CACHE is not None and _AUDIT_KEY_CACHE[0] == cache_id:
            return _AUDIT_KEY_CACHE[1]
        SECURITY_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if AUDIT_KEY_PATH.is_file():
                key = AUDIT_KEY_PATH.read_bytes()
                if len(key) != 32:
                    # A crash during first-run key creation leaves an empty
                    # file.  Recover only when no audit records depend on it.
                    if _audit_segments_exist():
                        raise SecurityAuditError(
                            "security audit key has an invalid length."
                        )
                    try:
                        AUDIT_KEY_PATH.unlink()
                    except OSError as exc:
                        raise SecurityAuditError(
                            f"security audit key is unusable: {exc}"
                        ) from exc
                else:
                    _AUDIT_KEY_CACHE = (cache_id, key)
                    return key
            key = secrets.token_bytes(32)
            descriptor = os.open(
                str(AUDIT_KEY_PATH),
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | getattr(os, "O_BINARY", 0),
                0o600,
            )
            written = 0
            try:
                while written < len(key):
                    chunk = os.write(descriptor, key[written:])
                    if chunk <= 0:
                        raise SecurityAuditError(
                            "security audit key write was short."
                        )
                    written += chunk
                os.fsync(descriptor)
                if os.fstat(descriptor).st_size != 32:
                    raise SecurityAuditError(
                        "security audit key write did not complete."
                    )
            finally:
                os.close(descriptor)
            try:
                os.chmod(AUDIT_KEY_PATH, 0o600)
            except OSError:
                pass
            _AUDIT_KEY_CACHE = (cache_id, key)
            return key
        except SecurityAuditError:
            raise
        except OSError as exc:
            raise SecurityAuditError(f"security audit key unavailable: {exc}") from exc


def _mac(key: bytes, payload: Dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "mac"}
    return hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()


def _last_mac(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return "0" * 64
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        value = str(record.get("mac", ""))
        if len(value) == 64:
            return value
    return "0" * 64


def _rotate_audit_locked() -> None:
    for index in range(AUDIT_SEGMENTS - 1, 0, -1):
        source = AUDIT_PATH.with_name(f"{AUDIT_PATH.name}.{index}")
        target = AUDIT_PATH.with_name(f"{AUDIT_PATH.name}.{index + 1}")
        if source.exists():
            try:
                os.replace(source, target)
            except OSError:
                pass
    if AUDIT_PATH.exists():
        try:
            os.replace(AUDIT_PATH, AUDIT_PATH.with_name(f"{AUDIT_PATH.name}.1"))
        except OSError as exc:
            raise SecurityAuditError(f"security audit rotation failed: {exc}") from exc


def _append_audit(record: Dict[str, Any]) -> Dict[str, Any]:
    """Append one hash-chained record; never silently drop an entry."""
    with _AUDIT_LOCK:
        key = _audit_key()
        SECURITY_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if AUDIT_PATH.exists() and AUDIT_PATH.stat().st_size > AUDIT_MAX_BYTES:
                _rotate_audit_locked()
            previous = _last_mac(AUDIT_PATH)
            body = dict(record)
            body["prev"] = previous
            body["mac"] = _mac(key, body)
            line = json.dumps(body, ensure_ascii=True, sort_keys=True, default=str)
            with AUDIT_PATH.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            return body
        except SecurityAuditError:
            raise
        except OSError as exc:
            raise SecurityAuditError(f"security audit write failed: {exc}") from exc


def verify_audit(limit_paths: Optional[int] = None) -> Dict[str, Any]:
    """Verify every audit segment's HMAC chain."""
    with _AUDIT_LOCK:
        try:
            key = _audit_key()
        except SecurityAuditError as exc:
            return {"ok": False, "reason": str(exc), "segments": 0, "records": 0}
        # Oldest first, so each segment's first record can be checked against
        # the MAC of the previous segment's last record.
        numbered = [
            AUDIT_PATH.with_name(f"{AUDIT_PATH.name}.{i}")
            for i in range(AUDIT_SEGMENTS, 0, -1)
        ]
        started = False
        for path in numbered:
            if path.exists():
                started = True
            elif started:
                # Rotation always fills the window from the newest end, so a
                # hole between existing segments means records were deleted.
                return {
                    "ok": False,
                    "reason": f"audit segment missing: {path.name}",
                    "segments": sum(1 for item in numbered if item.exists()),
                    "records": 0,
                }
        paths = numbered + [AUDIT_PATH]
        checked = 0
        segments = 0
        previous: Optional[str] = None
        for path in paths:
            if not path.exists():
                continue
            segments += 1
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                return {"ok": False, "reason": str(exc), "segments": segments, "records": checked}
            for number, line in enumerate(lines, start=1):
                try:
                    record = json.loads(line)
                except ValueError:
                    return {
                        "ok": False,
                        "reason": f"malformed record in {path.name}:{number}",
                        "segments": segments,
                        "records": checked,
                    }
                if record.get("mac") != _mac(key, record):
                    return {
                        "ok": False,
                        "reason": f"HMAC mismatch in {path.name}:{number}",
                        "segments": segments,
                        "records": checked,
                    }
                if previous is not None and record.get("prev") != previous:
                    return {
                        "ok": False,
                        "reason": f"broken hash chain in {path.name}:{number}",
                        "segments": segments,
                        "records": checked,
                    }
                previous = str(record.get("mac"))
                checked += 1
        return {"ok": True, "reason": "verified", "segments": segments, "records": checked}


# ── approvals ──────────────────────────────────────────────────────────────
_APPROVAL_LOCK = threading.RLock()


def _load_approvals() -> List[Dict[str, Any]]:
    _migrate_legacy_data_files()
    if not APPROVALS_PATH.is_file():
        return []
    try:
        data = json.loads(APPROVALS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_approvals(entries: List[Dict[str, Any]]) -> None:
    SECURITY_DIR.mkdir(parents=True, exist_ok=True)
    temp = APPROVALS_PATH.with_name(f".{APPROVALS_PATH.name}.tmp")
    temp.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    os.replace(temp, APPROVALS_PATH)
    try:
        os.chmod(APPROVALS_PATH, 0o600)
    except OSError:
        pass


def _issue_approval_unlocked(
    operation: str,
    *,
    target: str = "*",
    engine: str = "dashboard",
    reason: str = "",
    ttl_seconds: float = 900.0,
    issued_by: str = "user",
) -> str:
    """Issue a single-use approval token. Callers must authenticate first."""
    if operation not in OPERATIONS:
        raise SecurityDenied(
            _decision(
                operation,
                engine,
                target,
                DENY,
                "unknown operation cannot be approved",
                {},
            )
        )
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with _APPROVAL_LOCK:
        entries = [
            entry
            for entry in _load_approvals()
            if float(entry.get("expires", 0)) > now and not entry.get("used")
        ][-100:]
        entries.append(
            {
                "digest": digest,
                "operation": str(operation),
                "target": _safe_target(target) or "*",
                "engine": str(engine)[:80],
                "reason": _sanitize(reason),
                "issued_by": str(issued_by)[:80],
                "issued_at": now,
                "expires": now + max(15.0, min(float(ttl_seconds), 86400.0)),
                "used": False,
            }
        )
        entry = entries[-1]
        _save_approvals(entries)
        try:
            _append_audit(
                {
                    "operation_id": uuid.uuid4().hex,
                    "at": now,
                    "at_iso": _iso(now),
                    "event": "approval_issued",
                    "operation": entry["operation"],
                    "engine": entry["engine"],
                    "target": entry["target"],
                    "decision": "approval_issued",
                    "reason": "explicit user authorization",
                    "approval_ref": digest[:16],
                    "issued_by": entry["issued_by"],
                }
            )
        except SecurityAuditError:
            entry["used"] = True
            _save_approvals(entries)
            raise
    return token


def issue_approval(
    operation: str,
    *,
    target: str = "*",
    engine: str = "dashboard",
    reason: str = "",
    ttl_seconds: float = 900.0,
    issued_by: str = "user",
) -> str:
    """Issue a single-use approval unless the global emergency stop is active."""
    with _EMERGENCY_STOP_LOCK:
        stop = emergency_stop_status()
        if stop["active"]:
            decision = _decision(
                operation, engine, target, DENY, "global emergency stop is active",
                {"emergency_stop_active": True}, evidence={"reason": str(reason or "")[:200]},
            )
            _append_audit(decision.as_dict())
            raise SecurityDenied(decision)
        return _issue_approval_unlocked(
            operation, target=target, engine=engine, reason=reason,
            ttl_seconds=ttl_seconds, issued_by=issued_by,
        )


def _consume_approval(token: str, operation: str, target: str, engine: str) -> bool:
    if not token:
        return False
    digest = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    now = time.time()
    with _APPROVAL_LOCK:
        entries = _load_approvals()
        for entry in entries:
            if entry.get("used") or entry.get("digest") != digest:
                continue
            if float(entry.get("expires", 0)) <= now:
                return False
            if entry.get("operation") != operation:
                return False
            expected_target = str(entry.get("target", "*"))
            if expected_target != "*" and expected_target != _safe_target(target):
                return False
            entry["used"] = True
            entry["used_at"] = now
            entry["used_by_engine"] = str(engine)[:80]
            _save_approvals(entries)
            return True
        return False


# ── workspace boundaries ───────────────────────────────────────────────────
def _allowed_roots() -> List[Path]:
    roots = [BASE_DIR, get_user_data_dir()]
    try:
        roots.append(Path(tempfile.gettempdir()))
    except OSError:
        pass
    return roots


def is_within(root: Path, path: Path) -> bool:
    """True when ``path`` resolves to ``root`` itself or a descendant of it."""
    try:
        resolved_root = Path(root).expanduser().resolve(strict=False)
        resolved = Path(path).expanduser().resolve(strict=False)
    except (OSError, ValueError):
        return False
    return resolved == resolved_root or resolved_root in resolved.parents


def assert_within(root: Path, path: Path, *, reason: str = "path escapes its workspace") -> Path:
    """Raise :class:`SecurityDenied` unless ``path`` stays inside ``root``."""
    if not is_within(root, path):
        raise SecurityDenied(
            _decision("file_write", "boundary", str(path), DENY, reason, {})
        )
    return Path(path)


def _is_allowed_root(path: Path) -> bool:
    return any(is_within(root, path) for root in _allowed_roots())


def _is_production_target(target: str) -> bool:
    if not target or target == "*":
        return False
    try:
        resolved = Path(target).expanduser().resolve(strict=False)
        project = BASE_DIR.resolve()
        return resolved == project or project in resolved.parents
    except (OSError, ValueError):
        return True


# ── decisions ──────────────────────────────────────────────────────────────
def _decision(
    operation: str,
    engine: str,
    target: str,
    decision: str,
    reason: str,
    policy: Dict[str, Any],
    *,
    evidence: Optional[Dict[str, Any]] = None,
    approval_ref: str = "",
) -> SecurityDecision:
    return SecurityDecision(
        operation=str(operation)[:80],
        engine=str(engine)[:80],
        target=_safe_target(target),
        decision=decision if decision in DECISIONS else DENY,
        reason=str(reason)[:400],
        policy=dict(policy),
        evidence=_sanitize(evidence or {}),
        approval_ref=str(approval_ref)[:64],
        operation_id=uuid.uuid4().hex,
        at=time.time(),
    )


_EMERGENCY_STOP_LOCK = threading.RLock()
_EMERGENCY_STOP_ACTORS = {"desktop_ui", "authenticated_dashboard"}


def emergency_stop_status() -> Dict[str, Any]:
    """Read the durable global stop latch; unreadable state fails closed."""
    try:
        document = json.loads(EMERGENCY_STOP_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"active": False, "reason": "", "actor": "", "at": 0.0}
    except (OSError, ValueError) as exc:
        return {"active": True, "reason": f"stop state unreadable: {type(exc).__name__}",
                "actor": "unknown", "at": 0.0, "fail_closed": True}
    if not isinstance(document, dict) or document.get("active") is not True:
        return {"active": True, "reason": "stop state is invalid; failing closed",
                "actor": "unknown", "at": 0.0, "fail_closed": True}
    try:
        stamp = float(document.get("at") or 0.0)
        if not math.isfinite(stamp) or stamp < 0:
            raise ValueError("invalid timestamp")
    except (TypeError, ValueError):
        return {"active": True, "reason": "stop state is invalid; failing closed",
                "actor": "unknown", "at": 0.0, "fail_closed": True}
    return {"active": True, "reason": str(document.get("reason") or "")[:240],
            "actor": str(document.get("actor") or "")[:64], "at": stamp}


def _write_emergency_stop(document: Dict[str, Any]) -> None:
    SECURITY_DIR.mkdir(parents=True, exist_ok=True)
    temp = SECURITY_DIR / f".{EMERGENCY_STOP_PATH.name}.{uuid.uuid4().hex}.tmp"
    try:
        with temp.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, EMERGENCY_STOP_PATH)
        try:
            os.chmod(EMERGENCY_STOP_PATH, 0o600)
        except OSError:
            pass
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _invalidate_pending_approvals(at: float) -> None:
    """Revoke unused approvals before allowing work after an emergency stop."""
    with _APPROVAL_LOCK:
        entries = _load_approvals()
        pending = [entry for entry in entries if not entry.get("used")]
        if not pending:
            return
        for entry in pending:
            entry["used"] = True
            entry["invalidated_at"] = at
            entry["invalidated_by"] = "emergency_stop"
        try:
            _save_approvals(entries)
            _append_audit({
                "operation_id": uuid.uuid4().hex,
                "at": at,
                "at_iso": _iso(at),
                "event": "approvals_invalidated",
                "operation": "emergency_stop",
                "engine": "security_gateway",
                "target": "pending_approvals",
                "decision": "approvals_invalidated",
                "reason": "emergency stop release invalidated unused approvals",
                "count": len(pending),
            })
        except (OSError, SecurityError) as exc:
            raise EmergencyStopError(f"could not invalidate pending approvals: {exc}") from exc


def set_emergency_stop(active: bool, *, actor: str, reason: str = "") -> Dict[str, Any]:
    """Engage or release the global stop from an authenticated human control.

    `actor` is an internal trust-boundary label. The model/tool registry does
    not expose this function; dashboard callers must authenticate before they
    invoke it. If auditing fails, activation stays active and release is refused.
    """
    actor = str(actor or "").strip()
    if not isinstance(active, bool):
        raise EmergencyStopError("active must be a boolean")
    if actor not in _EMERGENCY_STOP_ACTORS:
        raise EmergencyStopError("a trusted desktop or authenticated dashboard control is required")
    want_active = bool(active)
    now = time.time()
    with _EMERGENCY_STOP_LOCK:
        current = emergency_stop_status()
        if current["active"] == want_active and not current.get("fail_closed"):
            return {"ok": True, **current, "changed": False}
        if want_active:
            document = {"version": 1, "active": True, "actor": actor,
                        "reason": str(reason or "human emergency stop")[:240], "at": now}
            try:
                _write_emergency_stop(document)
            except OSError as exc:
                raise EmergencyStopError(f"could not persist emergency stop: {exc}") from exc
        else:
            _invalidate_pending_approvals(now)
        event = _decision(
            "emergency_stop", actor, "global", ALLOW,
            "engaged by a human control" if want_active else "released by a human control",
            {"active": want_active}, evidence={"reason": str(reason or "")[:240]},
        )
        try:
            _append_audit(event.as_dict())
        except SecurityAuditError as exc:
            # A stop must remain latched if its audit record cannot be trusted.
            if want_active:
                _stop_active_work()
                raise EmergencyStopError(f"stop engaged; audit unavailable: {exc}") from exc
            raise EmergencyStopError(f"release refused; audit unavailable: {exc}") from exc
        if not want_active:
            try:
                EMERGENCY_STOP_PATH.unlink(missing_ok=True)
            except OSError as exc:
                raise EmergencyStopError(f"release was audited but the latch remains active: {exc}") from exc

    if want_active:
        _stop_active_work()
    return {"ok": True, "active": want_active, "reason": str(reason or "")[:240],
            "actor": actor, "at": now, "changed": True}


def _stop_active_work() -> None:
    """Best-effort cancellation after the durable latch already blocks new work."""
    try:
        from app.ai.core.intelligence.orchestrator import orchestrator
        orchestrator.emergency_stop()
    except Exception:
        pass
    try:
        from app.ai.core.tasks.engine import emergency_stop_all
        emergency_stop_all()
    except Exception:
        pass
    try:
        from app.ai.core.live_voice_engine import LiveVoiceEngine
        engine = LiveVoiceEngine._instance
        if engine is not None:
            engine.trigger_interruption(source="global_emergency_stop")
    except Exception:
        pass


def evaluate(
    operation: str,
    *,
    engine: str,
    target: str = "",
    approval_ref: str = "",
    evidence: Optional[Dict[str, Any]] = None,
) -> SecurityDecision:
    """Evaluate one operation without writing the audit record."""
    op = str(operation or "").strip()
    meta = OPERATIONS.get(op)
    if meta is None:
        return _decision(
            op or "<empty>", engine, target, DENY, "unknown operation denied by default", {}
        )
    capability, needs_approval = meta
    loaded = _policy()
    policy = dict(loaded.get("policy") or {})
    policy_public = {
        "source": str(loaded.get("source", "unknown")),
        "mode": str(policy.get("mode", "unknown")),
        "allow_file_writes": bool(policy.get("allow_file_writes", False)),
        "allow_network": bool(policy.get("allow_network", False)),
        "allow_execution": bool(policy.get("allow_execution", False)),
    }
    policy_error = str(loaded.get("error") or "")
    if policy_error:
        policy_public["error"] = policy_error

    stop = emergency_stop_status()
    policy_public["emergency_stop_active"] = bool(stop["active"])
    if stop["active"] and capability is not None:
        return _decision(
            op, engine, target, DENY,
            "global emergency stop is active" + (f": {stop['reason']}" if stop.get("reason") else ""),
            policy_public, evidence=evidence,
        )

    if capability is None:
        return _decision(op, engine, target, ALLOW, "read-only operation", policy_public,
                         evidence=evidence)

    if policy_error:
        return _decision(
            op, engine, target, DENY, policy_error, policy_public, evidence=evidence
        )

    flag = {
        "writes": "allow_file_writes",
        "network": "allow_network",
        "execution": "allow_execution",
    }[capability]
    if not policy_public.get(flag, False):
        return _decision(
            op, engine, target, DENY, f"security policy disables {flag}", policy_public,
            evidence=evidence,
        )

    # A restore becomes a production integration when it targets the live tree.
    if (
        op == "backup_restore"
        and _is_production_target(target)
        and not (evidence or {}).get("dry_run")
    ):
        needs_approval = True

    if needs_approval:
        if _consume_approval(approval_ref, op, target, engine):
            return _decision(
                op, engine, target, ALLOW, "explicit single-use approval verified",
                policy_public, evidence=evidence, approval_ref="consumed",
            )
        return _decision(
            op, engine, target, REQUIRE_APPROVAL,
            "this operation requires explicit user approval",
            policy_public, evidence=evidence,
        )

    return _decision(op, engine, target, ALLOW, "permitted by the project security policy",
                     policy_public, evidence=evidence)


def guard(
    operation: str,
    *,
    engine: str,
    target: str = "",
    approval_ref: str = "",
    evidence: Optional[Dict[str, Any]] = None,
) -> SecurityDecision:
    """Evaluate and audit an operation. Audit failure forces a denial."""
    decision = evaluate(
        operation,
        engine=engine,
        target=target,
        approval_ref=approval_ref,
        evidence=evidence,
    )
    try:
        _append_audit(decision.as_dict())
    except SecurityAuditError as exc:
        decision = _decision(
            decision.operation,
            decision.engine,
            decision.target,
            DENY,
            f"audit trail unavailable: {exc}",
            decision.policy,
            evidence=decision.evidence,
        )
    return decision


def require(
    operation: str,
    *,
    engine: str,
    target: str = "",
    approval_ref: str = "",
    evidence: Optional[Dict[str, Any]] = None,
) -> SecurityDecision:
    """Enforce a decision, raising on anything except ``allow``."""
    decision = guard(
        operation,
        engine=engine,
        target=target,
        approval_ref=approval_ref,
        evidence=evidence,
    )
    if not decision.allowed:
        raise SecurityDenied(decision)
    return decision


def record_denial(
    operation: str,
    *,
    engine: str,
    target: str = "",
    reason: str = "",
    evidence: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Append one refusal to the tamper-evident ledger. Never raises.

    `guard` audits the operations that reach it. A refusal that happens
    *before* policy evaluation — an unknown capability, arguments that do not
    match the declaration, a caller without the permission class — used to be
    recorded only in the caller's in-memory log, so the audit trail could not
    answer "was anything refused?". This writes that record through the same
    hash chain, without pretending a policy decision was made.
    """
    decision = _decision(
        str(operation or "capability_invoke"), engine, target, DENY,
        str(reason or "refused before execution"), {}, evidence=evidence,
    )
    try:
        record = _append_audit(decision.as_dict())
    except SecurityAuditError as exc:
        return {"ok": False, "error": f"audit trail unavailable: {exc}"}
    return {"ok": True, "mac": str(record.get("mac", ""))[:16]}


def check_action(action: str, *, engine: str, target: str = "") -> SecurityDecision:
    """Map an autonomy-core action name onto a policy operation."""
    name = str(action or "").strip().lower()
    operation = _APPROVED_ACTIONS.get(name) or _ACTION_MAP.get(name)
    if operation is None:
        return _decision(
            name or "<empty>", engine, target, DENY,
            "autonomy action has no policy mapping and is denied", {},
        )
    return evaluate(operation, engine=engine, target=target, evidence={"action": name})


# ── container sandbox ──────────────────────────────────────────────────────
def validate_image_ref(image: str) -> str:
    """Accept a plain repository/tag or a sha256-pinned reference only."""
    text = str(image or "").strip()
    if not text or len(text) > 255 or not _SANDBOX_IMAGE_RE.match(text):
        raise ValueError(f"invalid sandbox image reference: {text[:80]!r}")
    return text


def _docker_executable() -> Optional[str]:
    return shutil.which("docker")


def _configured_image() -> str:
    image = str(os.environ.get("OMEGA_SANDBOX_IMAGE", "")).strip()
    if image:
        return image
    return str((_policy().get("policy") or {}).get("sandbox_image", "")).strip()


def sandbox_status() -> Dict[str, Any]:
    """Report execution isolation without claiming more than exists."""
    docker = _docker_executable()
    image = _configured_image()
    image_valid = False
    if image:
        try:
            validate_image_ref(image)
            image_valid = True
        except ValueError:
            image_valid = False
    available = bool(docker and image_valid)
    if not docker:
        reason = "Docker executable not found on PATH"
    elif not image_valid:
        reason = "no pinned sandbox image configured (OMEGA_SANDBOX_IMAGE / security_policy.json)"
    else:
        reason = ""
    return {
        "engine": "docker",
        "docker_available": bool(docker),
        "pinned_image_configured": image_valid,
        "execution_available": available,
        "isolation": {
            "filesystem": "bind mount of the workspace only",
            "process": "container with dropped capabilities and a pids limit",
            "network": "--network none",
        },
        "limitations": [
            "a container shares the host kernel; this is not a virtual machine",
            "the sandbox image is only as trustworthy as its source",
        ],
        "fallback": "static-analysis-only" if not available else "sandbox",
        **({"error": reason} if reason else {}),
    }


def run_sandboxed(
    root: Path,
    command: List[str],
    *,
    engine: str,
    target: str = "",
    approval_ref: str = "",
    operation: str = "process_execution",
    timeout: int = 300,
    memory: str = "768m",
    cpus: str = "1",
) -> Dict[str, Any]:
    """Run reviewed code only inside a pinned Docker sandbox."""
    image = _configured_image()
    if not image:
        raise SecurityDenied(
            _decision(
                operation, engine, target, DENY,
                "no pinned sandbox image configured (OMEGA_SANDBOX_IMAGE)",
                {}, evidence={"command": command[:4]},
            )
        )
    try:
        validate_image_ref(image)
    except ValueError as exc:
        raise SecurityDenied(
            _decision(operation, engine, target, DENY, str(exc), {})
        ) from exc
    docker = _docker_executable()
    if not docker:
        raise SecurityUnavailable("Docker is not installed; execution is unavailable.")
    if not isinstance(command, (list, tuple)) or not command:
        raise SecurityUnavailable("sandbox command must be a non-empty argument list.")
    workspace = Path(root).expanduser().resolve(strict=False)
    if not workspace.is_dir():
        raise SecurityUnavailable(f"sandbox workspace does not exist: {workspace}")
    if not _is_allowed_root(workspace):
        raise SecurityDenied(
            _decision(
                operation, engine, str(workspace), DENY,
                "sandbox workspace is outside the permitted roots",
                {}, evidence={"command": list(command)[:4]},
            )
        )
    decision = require(
        operation,
        engine=engine,
        target=target or str(workspace),
        approval_ref=approval_ref,
        evidence={"command": list(command)[:4], "timeout": timeout, "sandbox": "docker"},
    )
    argv = [
        docker,
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--pids-limit",
        "128",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        f"--memory={memory}",
        f"--cpus={cpus}",
        "--tmpfs",
        "/tmp:rw,size=64m",
        "-v",
        f"{workspace}:/work",
        "-w",
        "/work",
        image,
        *[str(part) for part in command],
    ]
    started = time.time()
    timed_out = False
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=max(5, int(timeout)),
            check=False,
        )
        exit_code = completed.returncode
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = None
        stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        stderr += f"\nsandbox timed out after {timeout}s"
    except OSError as exc:
        raise SecurityUnavailable(f"sandbox could not start: {exc}") from exc
    return {
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": timed_out,
        "duration_seconds": round(time.time() - started, 2),
        "image": image,
        "isolation": sandbox_status().get("isolation"),
        "decision": decision.as_dict(include_evidence=False),
    }


def status() -> Dict[str, Any]:
    """Safe, non-secret security status for the dashboard and diagnostics."""
    loaded = _policy()
    policy = dict(loaded.get("policy") or {})
    policy_public = {
        "mode": str(policy.get("mode", "unknown")),
        "allow_file_writes": bool(policy.get("allow_file_writes", False)),
        "allow_network": bool(policy.get("allow_network", False)),
        "allow_execution": bool(policy.get("allow_execution", False)),
    }
    error = str(loaded.get("error") or "")
    audit = verify_audit()
    return {
        "security": {
            "available": not error,
            "engine": "omega-native",
            "version": "2.0",
            "policy_source": str(loaded.get("source", "")),
            "policy_display": POLICY_DISPLAY,
            "policy": policy_public,
            "error": error,
        },
        "audit": {
            "ok": bool(audit.get("ok")),
            "reason": str(audit.get("reason", "")),
            "records": int(audit.get("records", 0)),
            "segments": int(audit.get("segments", 0)),
            "protected": True,
        },
        "sandbox": sandbox_status(),
        "emergency_stop": emergency_stop_status(),
        "production_integration": "approval-gated",
        "fail_closed": True,
    }


def audit_tail(limit: int = 20) -> List[Dict[str, Any]]:
    """Read recent records from the active audit segment only."""
    if not AUDIT_PATH.exists():
        return []
    try:
        lines = AUDIT_PATH.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    records: List[Dict[str, Any]] = []
    for line in lines[-max(1, int(limit)):]:
        try:
            records.append(json.loads(line))
        except ValueError:
            continue
    return records
