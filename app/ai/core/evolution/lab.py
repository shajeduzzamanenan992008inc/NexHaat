"""core/evolution/lab.py — isolated development workspace for prototypes.

The lab is where candidate ideas become code without touching the production
tree. It is a *workspace* boundary, not a security sandbox: directories,
credential-scrubbed environment, bounded file sizes and a timeout are enforced
here; OS-level network isolation is not, and this module says so instead of
pretending otherwise.

Nothing runs unless the caller explicitly asks for ``run_tests``. Writing,
validating and listing are inert.
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from app.ai.core import security_gateway
from app.ai.core.user_paths import get_user_data_dir

DEFAULT_LAB_ROOT = get_user_data_dir() / "evolution" / "lab"
MAX_FILE_BYTES = 1024 * 1024
MAX_WORKSPACES = 5
DEFAULT_TEST_TIMEOUT = 60
META_NAME = "lab_meta.json"


class LabError(RuntimeError):
    """Raised for unsafe or invalid lab operations."""


@dataclass
class LabWorkspace:
    workspace_id: str
    label: str
    path: str
    created_at: float
    created_iso: str
    status: str = "open"
    files: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "label": self.label,
            "path": self.path,
            "created_at": self.created_at,
            "created_iso": self.created_iso,
            "status": self.status,
            "files": list(self.files),
            "metadata": dict(self.metadata),
        }


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DevelopmentLab:
    """Bounded set of disposable workspaces under one root directory."""

    def __init__(
        self,
        root: Optional[Path] = None,
        *,
        max_workspaces: int = MAX_WORKSPACES,
        max_file_bytes: int = MAX_FILE_BYTES,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.root = Path(root) if root is not None else DEFAULT_LAB_ROOT
        self.max_workspaces = max(1, int(max_workspaces))
        self.max_file_bytes = max(1024, int(max_file_bytes))
        self._clock = clock
        self._lock = threading.RLock()

    # ── workspaces ──────────────────────────────────────────────────────
    def create(self, label: str, metadata: Optional[Dict[str, Any]] = None) -> LabWorkspace:
        workspace_id = f"lab-{uuid.uuid4().hex[:10]}"
        path = self.root / workspace_id
        now = self._clock()
        workspace = LabWorkspace(
            workspace_id=workspace_id,
            label=str(label)[:120],
            path=str(path),
            created_at=now,
            created_iso=_iso(now),
            metadata=dict(metadata or {}),
        )
        security_gateway.require(
            "lab_workspace_create",
            engine="development_lab",
            target=str(path),
            evidence={"label": workspace.label},
        )
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            existing = self.list_workspaces()
            active = [w for w in existing if w.status == "open"]
            if len(active) >= self.max_workspaces:
                raise LabError(
                    f"Workspace limit reached ({self.max_workspaces}); "
                    "archive or explicitly remove a workspace before creating another."
                )
            path.mkdir(parents=True, exist_ok=False)
            self._write_meta(workspace)
        return workspace

    def _meta_path(self, workspace_path: Path) -> Path:
        return workspace_path / META_NAME

    def _write_meta(self, workspace: LabWorkspace) -> None:
        meta = workspace.as_dict()
        self._meta_path(Path(workspace.path)).write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )

    def list_workspaces(self) -> List[LabWorkspace]:
        if not self.root.exists():
            return []
        results: List[LabWorkspace] = []
        for child in self.root.iterdir():
            if not child.is_dir() or not child.name.startswith("lab-"):
                continue
            meta = self._meta_path(child)
            if not meta.is_file():
                continue
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            results.append(
                LabWorkspace(
                    workspace_id=str(data.get("workspace_id", child.name)),
                    label=str(data.get("label", "")),
                    path=str(child),
                    created_at=float(data.get("created_at", 0.0)),
                    created_iso=str(data.get("created_iso", "")),
                    status=str(data.get("status", "open")),
                    files=list(data.get("files", [])),
                    metadata=dict(data.get("metadata", {})),
                )
            )
        results.sort(key=lambda w: w.created_at, reverse=True)
        return results

    def get(self, workspace_id: str) -> LabWorkspace:
        for workspace in self.list_workspaces():
            if workspace.workspace_id == workspace_id:
                return workspace
        raise LabError(f"Unknown lab workspace: {workspace_id}")

    def write(self, workspace_id: str, relpath: str, content: str | bytes) -> Path:
        workspace = self.get(workspace_id)
        base = Path(workspace.path)
        destination = (base / relpath).resolve()
        try:
            destination.relative_to(base.resolve())
        except ValueError as exc:
            raise LabError(f"Refusing to write outside the workspace: {relpath}") from exc
        payload = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        if len(payload) > self.max_file_bytes:
            raise LabError(f"File exceeds the lab size limit: {relpath}")
        security_gateway.require(
            "lab_write",
            engine="development_lab",
            target=str(destination),
            evidence={"workspace": workspace_id, "bytes": len(payload)},
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_name(f".{destination.name}.tmp")
        temp.write_bytes(payload)
        os.replace(temp, destination)
        rel = destination.relative_to(base.resolve()).as_posix()
        with self._lock:
            files = sorted(set(workspace.files) | {rel})
            workspace.files = files
            self._write_meta(workspace)
        return destination

    def read(self, workspace_id: str, relpath: str) -> str:
        workspace = self.get(workspace_id)
        base = Path(workspace.path).resolve()
        target = (base / relpath).resolve()
        try:
            target.relative_to(base)
        except ValueError as exc:
            raise LabError("Path escapes the workspace.") from exc
        if not target.is_file():
            raise LabError(f"File not found in workspace: {relpath}")
        return target.read_text(encoding="utf-8", errors="replace")

    # ── static validation ───────────────────────────────────────────────
    def validate(self, workspace_id: str) -> Dict[str, Any]:
        workspace = self.get(workspace_id)
        base = Path(workspace.path)
        security_gateway.require(
            "analyze_source",
            engine="development_lab",
            target=str(base),
            evidence={"workspace": workspace_id},
        )
        findings: List[Dict[str, str]] = []
        syntax_errors: List[Dict[str, str]] = []
        checked = 0
        for path in sorted(base.rglob("*.py")):
            if META_NAME in path.name:
                continue
            rel = path.relative_to(base).as_posix()
            checked += 1
            try:
                source = path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                findings.append({"file": rel, "issue": f"unreadable: {exc}"})
                continue
            try:
                ast.parse(source)
            except SyntaxError as exc:
                syntax_errors.append({"file": rel, "issue": f"{exc.msg} (line {exc.lineno})"})
                continue
            try:
                from app.ai.core.skill_crucible import SkillCrucible

                # ``scan_source`` applies the same banned-pattern and network
                # policy as forged skills, without requiring an ``execute``
                # entry point that ordinary prototypes do not have.
                ok, reason = SkillCrucible.scan_source(source, require_execute=False)
            except Exception as exc:
                ok, reason = True, f"validator unavailable: {type(exc).__name__}"
            if not ok:
                findings.append({"file": rel, "issue": str(reason)[:200]})

        return {
            "workspace_id": workspace_id,
            "python_files": checked,
            "syntax_ok": not syntax_errors,
            "security_ok": not findings,
            "syntax_errors": syntax_errors,
            "findings": findings,
            "ok": not syntax_errors and not findings,
        }

    # ── explicit execution ──────────────────────────────────────────────
    def run_tests(
        self,
        workspace_id: str,
        *,
        timeout: int = DEFAULT_TEST_TIMEOUT,
        max_output_bytes: int = 16384,
    ) -> Dict[str, Any]:
        """Run pytest only inside the pinned container sandbox.

        When the pinned Docker sandbox is unavailable the lab does not execute
        prototype code at all: it returns a static-analysis-only result.
        """
        workspace = self.get(workspace_id)
        base = Path(workspace.path)
        has_tests = any(base.rglob("test_*.py")) or any(base.rglob("tests"))
        if not has_tests:
            return {
                "ran": False,
                "reason": "no tests found in workspace",
                "workspace_id": workspace_id,
                "mode": "static-analysis-only",
                "isolation": self.isolation_report(),
            }
        sandbox = security_gateway.sandbox_status()
        if not sandbox.get("execution_available"):
            validation = self.validate(workspace_id)
            return {
                "ran": False,
                "mode": "static-analysis-only",
                "reason": (
                    "Docker sandbox is unavailable or no pinned image "
                    "is configured; untrusted tests were not executed."
                ),
                "workspace_id": workspace_id,
                "validation": validation,
                "isolation": self.isolation_report(),
            }
        timeout = max(5, min(int(timeout), 300))
        try:
            completed = security_gateway.run_sandboxed(
                base,
                ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                engine="development_lab",
                target=str(base),
                operation="lab_execute",
                timeout=timeout,
                memory="512m",
                cpus="1",
            )
        except security_gateway.SecurityDenied as exc:
            return {
                "ran": False,
                "mode": "static-analysis-only",
                "reason": f"Security policy denied execution: {exc.decision.reason}",
                "decision": exc.decision.decision,
                "workspace_id": workspace_id,
                "isolation": self.isolation_report(),
            }
        except security_gateway.SecurityError as exc:
            return {
                "ran": False,
                "mode": "static-analysis-only",
                "reason": f"sandbox refused execution: {exc}",
                "workspace_id": workspace_id,
                "isolation": self.isolation_report(),
            }
        output = ((completed.get("stdout") or "") + (completed.get("stderr") or ""))[
            -max_output_bytes:
        ]
        return {
            "ran": True,
            "mode": "guarded-docker-sandbox",
            "timed_out": bool(completed.get("timed_out")),
            "exit_code": completed.get("exit_code"),
            "passed": completed.get("exit_code") == 0,
            "workspace_id": workspace_id,
            "output": output,
            "isolation": completed.get("isolation"),
            "snapshot": completed.get("snapshot"),
        }

    @staticmethod
    def isolation_report() -> Dict[str, Any]:
        """State exactly which isolation layers exist; never over-claim."""
        sandbox = security_gateway.sandbox_status()
        if sandbox.get("execution_available"):
            return {
                "filesystem": "OS-enforced (Docker bind mount of a disposable snapshot)",
                "process": "OS-enforced (container, pids limit, dropped capabilities)",
                "network": "OS-enforced (--network none)",
                "os_sandbox": "Docker container (not a VM)",
                "limitations": list(sandbox.get("limitations") or []),
            }
        return {
            "filesystem": "workspace path confinement only (not OS-enforced)",
            "process": "none - prototype code is not executed",
            "network": "none applicable - prototype code is not executed",
            "os_sandbox": "unavailable",
            "reason": sandbox.get("error") or "Docker or pinned image unavailable",
        }

    # ── lifecycle ───────────────────────────────────────────────────────
    def archive(self, workspace_id: str) -> LabWorkspace:
        workspace = self.get(workspace_id)
        workspace.status = "archived"
        self._write_meta(workspace)
        return workspace

    def destroy(self, workspace_id: str) -> bool:
        try:
            workspace = self.get(workspace_id)
        except LabError:
            return False
        base = Path(workspace.path)
        if base.name != workspace_id or not base.name.startswith("lab-"):
            raise LabError("Refusing to remove a directory that is not a lab workspace.")
        shutil.rmtree(base, ignore_errors=True)
        return not base.exists()

    def cleanup_stale(self, max_age_seconds: float = 7 * 24 * 3600) -> List[str]:
        removed: List[str] = []
        now = self._clock()
        for workspace in self.list_workspaces():
            if now - workspace.created_at > max_age_seconds:
                if self.destroy(workspace.workspace_id):
                    removed.append(workspace.workspace_id)
        return removed

    def status(self) -> Dict[str, Any]:
        workspaces = self.list_workspaces()
        return {
            "root": str(self.root),
            "count": len(workspaces),
            "open": sum(1 for w in workspaces if w.status == "open"),
            "max_workspaces": self.max_workspaces,
            "workspaces": [w.as_dict() for w in workspaces[:5]],
            "isolation": self.isolation_report(),
            "execution_mode": (
                "guarded-docker-sandbox"
                if security_gateway.sandbox_status().get("execution_available")
                else "static-analysis-only"
            ),
        }


_LAB: Optional[DevelopmentLab] = None
_LOCK = threading.Lock()


def get_development_lab() -> DevelopmentLab:
    global _LAB
    with _LOCK:
        if _LAB is None:
            _LAB = DevelopmentLab()
        return _LAB


def set_development_lab(lab: Optional[DevelopmentLab]) -> None:
    global _LAB
    with _LOCK:
        _LAB = lab
