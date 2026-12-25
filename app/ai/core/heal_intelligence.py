"""core/heal_intelligence.py — diagnosis, root cause, prediction and health.

WHY THIS EXISTS
    ``actions/auto_heal_engine.py`` decides *whether* a repair may run (bounded
    attempts, cooldown, circuit breaker, single-flight). It does not answer the
    questions that make a repair worth running: what class of failure is this,
    how confident are we, has this happened before, which subsystem is
    degrading, and did the last repair actually fix anything.

    This module is the reasoning layer around that governor. It never applies a
    patch and never restarts anything — it observes, classifies, scores and
    recommends. ``AutoHealEngine`` remains the only component allowed to mutate
    code.

SCOPE
    * Static rule-based classification. No model inference, so no claim of "AI
      prediction": every risk carries the numeric evidence that produced it.
    * Bounded, local, append-only incident history (rotated at 256 KB).
    * Diagnostics are cheap: psutil counters plus a few file checks. Nothing
      here blocks startup or touches the network unless explicitly asked.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.ai.core.user_paths import get_user_data_dir

CONFIG_DIR = get_user_data_dir() / "config"
INCIDENT_FILE = CONFIG_DIR / "heal_incidents.jsonl"
SAFE_MODE_FILE = CONFIG_DIR / "safe_mode.json"
INCIDENT_MAX_BYTES = 256 * 1024
INCIDENT_KEEP_LINES = 400
PREDICTION_WINDOW_SECONDS = 3600.0
REPEAT_THRESHOLD = 3

CATEGORIES = (
    "dependency",
    "permission",
    "resource",
    "network",
    "configuration",
    "data",
    "hardware",
    "unknown",
)

_CATEGORY_HINTS: Dict[str, List[str]] = {
    "dependency": [
        "Verify the package is installed in the active virtual environment.",
        "Pin the dependency range; run pip check before repairing code.",
    ],
    "permission": [
        "Re-run with the required privilege or avoid the protected path.",
        "Do not auto-elevate: ask the user before requesting administrator rights.",
    ],
    "resource": [
        "Release memory with the existing mem_reduct engine, then retry once.",
        "Lower worker concurrency instead of retrying under pressure.",
    ],
    "network": [
        "Check connectivity and the target endpoint before retrying.",
        "Treat repeated timeouts as offline and degrade gracefully.",
    ],
    "configuration": [
        "Validate the configuration file parses and required keys exist.",
        "Restore the last verified configuration backup.",
    ],
    "data": [
        "Validate the input shape before processing.",
        "Keep the source file untouched; restore from self-backup if corrupted.",
    ],
    "hardware": [
        "Check the device is connected and not held by another process.",
        "Fail over to the fallback device path rather than retrying blindly.",
    ],
    "unknown": [
        "Collect a fuller traceback before attempting any repair.",
        "Default to no repair; escalate to the user with the diagnosis.",
    ],
}

_PATTERNS: Sequence[Tuple[re.Pattern[str], str, str, float]] = (
    (re.compile(r"no module named|modulenotfounderror", re.I), "dependency",
     "A required Python module is not importable in this environment.", 0.95),
    (re.compile(r"importerror|cannot import name", re.I), "dependency",
     "A module exists but the expected symbol is missing (version mismatch).", 0.9),
    (re.compile(r"permissionerror|access is denied|winerror 5\b", re.I), "permission",
     "The operation was denied by filesystem or OS permissions.", 0.95),
    (re.compile(r"\b401\b|\b403\b|unauthorized|forbidden", re.I), "permission",
     "The remote service rejected the credential or scope.", 0.8),
    (re.compile(r"memoryerror|cannot allocate memory|out of memory", re.I), "resource",
     "Memory allocation failed.", 0.95),
    (re.compile(r"no space left|disk full|errno 28", re.I), "resource",
     "The volume has insufficient free space.", 0.95),
    (re.compile(r"timeout|timed out|connectionreset|connection refused|gaierror", re.I),
     "network", "A network operation could not complete.", 0.85),
    (re.compile(r"jsondecodeerror|yaml\.|configparser|invalid config", re.I),
     "configuration", "A configuration or serialized document could not be parsed.", 0.9),
    (re.compile(r"keyerror|indexerror|valueerror|typeerror", re.I), "data",
     "The data shape did not match the code's expectation.", 0.7),
    (re.compile(r"oserror.*device|no such device|device not found|\bcuda\b", re.I),
     "hardware", "A device or driver operation failed.", 0.75),
)

_DIAGNOSTIC_TIMEOUT_HINTS = ("timeout", "timed out", "deadline")


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class RootCause:
    category: str
    confidence: float
    explanation: str
    repair_hints: List[str] = field(default_factory=list)
    fingerprint: str = ""
    evidence: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "confidence": round(self.confidence, 3),
            "explanation": self.explanation,
            "repair_hints": list(self.repair_hints),
            "fingerprint": self.fingerprint,
            "evidence": list(self.evidence),
        }


class RootCauseAnalyzer:
    """Deterministic, evidence-carrying failure classification."""

    @staticmethod
    def classify(
        exception_type: str = "",
        message: str = "",
        traceback_text: str = "",
    ) -> RootCause:
        haystack = " ".join(filter(None, [exception_type, message, traceback_text]))
        best: Optional[Tuple[str, str, float, str]] = None
        for pattern, category, explanation, weight in _PATTERNS:
            match = pattern.search(haystack)
            if match:
                if best is None or weight > best[2]:
                    best = (category, explanation, weight, match.group(0))

        if best is None:
            category, explanation, confidence = "unknown", (
                "No known failure signature matched this incident."
            ), 0.25
            evidence: List[str] = []
        else:
            category, explanation, confidence, matched = best
            evidence = [f"matched:{matched}"]

        if exception_type:
            evidence.append(f"exception:{exception_type}")
        if traceback_text and "Traceback" not in traceback_text:
            confidence = min(confidence, 0.6)

        fingerprint = RootCauseAnalyzer.fingerprint(exception_type, message, traceback_text)
        return RootCause(
            category=category,
            confidence=round(confidence, 3),
            explanation=explanation,
            repair_hints=list(_CATEGORY_HINTS.get(category, _CATEGORY_HINTS["unknown"])),
            fingerprint=fingerprint,
            evidence=evidence,
        )

    @staticmethod
    def fingerprint(exception_type: str, message: str, traceback_text: str) -> str:
        """Stable per-signature id: exception class, message shape, first frame."""
        normalized = re.sub(r"0x[0-9a-fA-F]+", "0x?", message or "")
        normalized = re.sub(r"\d+", "N", normalized)
        frame = ""
        for line in (traceback_text or "").splitlines():
            stripped = line.strip()
            if stripped.startswith('File "') and ", line " in stripped:
                frame = re.sub(r"line \d+", "line N", stripped)
                break
        payload = "|".join([exception_type or "", normalized, frame])
        return hashlib.sha256(payload.encode("utf-8", "replace")).hexdigest()[:16]


@dataclass
class SubsystemHealth:
    name: str
    status: str
    score: int
    detail: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "score": self.score,
            "detail": self.detail,
            "evidence": self.evidence,
        }


@dataclass
class Risk:
    title: str
    severity: str
    confidence: float
    evidence: str
    recommendation: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "severity": self.severity,
            "confidence": round(self.confidence, 3),
            "evidence": self.evidence,
            "recommendation": self.recommendation,
        }


@dataclass
class HealthReport:
    at: float
    overall_score: int
    status: str
    subsystems: List[SubsystemHealth] = field(default_factory=list)
    risks: List[Risk] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "at": self.at,
            "at_iso": _iso(self.at),
            "overall_score": self.overall_score,
            "status": self.status,
            "subsystems": [s.as_dict() for s in self.subsystems],
            "risks": [r.as_dict() for r in self.risks],
            "recommendations": list(self.recommendations),
        }


@dataclass
class RecoveryVerification:
    verified: bool
    attempts: int
    detail: str
    evidence: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "verified": self.verified,
            "attempts": self.attempts,
            "detail": self.detail,
            "evidence": self.evidence,
        }


class HealIntelligence:
    """Bounded local history + diagnostics + heuristics for the heal governor."""

    def __init__(
        self,
        incident_file: Optional[Path] = None,
        *,
        clock: Callable[[], float] = time.time,
        max_bytes: int = INCIDENT_MAX_BYTES,
    ) -> None:
        self.incident_file = Path(incident_file) if incident_file else INCIDENT_FILE
        self._clock = clock
        self._max_bytes = int(max_bytes)
        self._lock = threading.RLock()

    # ── incident history ────────────────────────────────────────────────
    def record_incident(
        self,
        *,
        category: str,
        fingerprint: str,
        target: str = "",
        detail: str = "",
        healed: Optional[bool] = None,
        duration_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        record = {
            "at": self._clock(),
            "at_iso": _iso(self._clock()),
            "category": category if category in CATEGORIES else "unknown",
            "fingerprint": fingerprint,
            "target": target[:240],
            "detail": detail[:500],
            "healed": healed,
            "duration_seconds": duration_seconds,
        }
        with self._lock:
            self.incident_file.parent.mkdir(parents=True, exist_ok=True)
            try:
                if (
                    self.incident_file.exists()
                    and self.incident_file.stat().st_size > self._max_bytes
                ):
                    self._rotate_locked()
                with self.incident_file.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(record) + "\n")
            except OSError:
                # History is an optimisation, never a reason to fail a repair.
                pass
        return record

    def _rotate_locked(self) -> None:
        try:
            lines = self.incident_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        # Line count alone does not bound bytes: each record can be ~200 bytes,
        # so also cap by the configured size budget.
        limit = min(INCIDENT_KEEP_LINES, max(5, self._max_bytes // 256))
        kept = lines[-limit:]
        try:
            self.incident_file.write_text("\n".join(kept) + "\n", encoding="utf-8")
        except OSError:
            pass

    def incidents(self, limit: int = 50) -> List[Dict[str, Any]]:
        if not self.incident_file.exists():
            return []
        try:
            lines = self.incident_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        records: List[Dict[str, Any]] = []
        for line in lines[-max(1, limit * 4):]:
            try:
                records.append(json.loads(line))
            except ValueError:
                continue
        return records[-limit:]

    def success_rate(self, category: Optional[str] = None, limit: int = 40) -> Optional[float]:
        records = [
            r
            for r in self.incidents(limit)
            if isinstance(r.get("healed"), bool)
            and (category is None or r.get("category") == category)
        ]
        if not records:
            return None
        return sum(1 for r in records if r["healed"]) / len(records)

    # ── diagnostics ─────────────────────────────────────────────────────
    def diagnose(
        self,
        *,
        check_network: bool = False,
        memory_threshold: float = 88.0,
        disk_floor_bytes: int = 1024 * 1024 * 1024,
    ) -> List[SubsystemHealth]:
        results: List[SubsystemHealth] = []
        results.append(self._diagnose_resources(memory_threshold, disk_floor_bytes))
        results.append(self._diagnose_configuration())
        results.append(self._diagnose_core_files())
        results.append(self._diagnose_backups())
        results.append(self._diagnose_heal_governor())
        if check_network:
            results.append(self._diagnose_network())
        return results

    def _diagnose_resources(self, memory_threshold: float, disk_floor: int) -> SubsystemHealth:
        evidence: Dict[str, Any] = {}
        try:
            import psutil  # local import keeps module import cheap

            evidence["cpu_percent"] = psutil.cpu_percent(interval=0.15)
            memory = psutil.virtual_memory()
            evidence["ram_percent"] = round(float(memory.percent), 1)
            evidence["ram_available_mb"] = int(memory.available / (1024 * 1024))
            disk = psutil.disk_usage(str(get_user_data_dir().anchor or "C:\\"))
            evidence["disk_free_mb"] = int(disk.free / (1024 * 1024))
        except Exception:
            return SubsystemHealth(
                "resources", "unknown", 60, "Resource counters are unavailable."
            )

        score = 100
        problems: List[str] = []
        if evidence["ram_percent"] >= memory_threshold:
            score -= 35
            problems.append(f"RAM at {evidence['ram_percent']}%")
        if evidence["disk_free_mb"] * 1024 * 1024 < disk_floor:
            score -= 35
            problems.append(f"disk free {evidence['disk_free_mb']} MB")

        status = "ok" if score >= 80 else ("degraded" if score >= 50 else "critical")
        detail = ", ".join(problems) if problems else "CPU, memory and disk within bounds."
        return SubsystemHealth("resources", status, max(0, score), detail, evidence)

    def _diagnose_configuration(self) -> SubsystemHealth:
        evidence: Dict[str, Any] = {}
        api_keys = CONFIG_DIR / "api_keys.json"
        if not api_keys.exists():
            return SubsystemHealth(
                "configuration", "ok", 90, "No API key file present (optional)."
            )
        try:
            data = json.loads(api_keys.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            evidence["keys"] = sorted(k for k in data if isinstance(k, str))[:12]
            evidence["key_count"] = len(data)
        except (OSError, ValueError):
            return SubsystemHealth(
                "configuration", "critical", 20,
                "api_keys.json exists but is not a valid JSON object.",
                {"invalid": True},
            )
        return SubsystemHealth(
            "configuration", "ok", 100, "Configuration parses correctly.", evidence
        )

    def _diagnose_core_files(self) -> SubsystemHealth:
        try:
            from actions.auto_heal_engine import PROTECTED_CORE_FILES, BASE_DIR

            missing = [
                name for name in sorted(PROTECTED_CORE_FILES)
                if not (Path(BASE_DIR) / name).exists()
            ]
        except Exception:
            return SubsystemHealth(
                "core_files", "unknown", 60, "Core file inventory is unavailable."
            )
        if missing:
            return SubsystemHealth(
                "core_files", "critical", 25,
                "Protected core files are missing: " + ", ".join(missing[:5]),
                {"missing": missing},
            )
        return SubsystemHealth(
            "core_files", "ok", 100, "All protected core files are present.",
            {"checked": len(PROTECTED_CORE_FILES)},
        )

    def _diagnose_backups(self) -> SubsystemHealth:
        try:
            from app.ai.core.self_backup import get_self_backup_engine

            status = get_self_backup_engine().status()
        except Exception:
            return SubsystemHealth(
                "backups", "unknown", 60, "Backup engine is unavailable."
            )
        age = status.get("age_seconds")
        if status.get("count", 0) == 0:
            return SubsystemHealth(
                "backups", "degraded", 55, "No verified backup exists yet.",
                {"count": 0},
            )
        if age is not None and age > 14 * 24 * 3600:
            return SubsystemHealth(
                "backups", "degraded", 65,
                f"Newest backup is {age / 86400:.1f} days old.",
                {"count": status["count"], "age_seconds": age},
            )
        return SubsystemHealth(
            "backups", "ok", 100, f"{status['count']} backup(s) available.",
            {"count": status["count"], "age_seconds": age},
        )

    def _diagnose_heal_governor(self) -> SubsystemHealth:
        try:
            from actions.auto_heal_engine import get_heal_governor

            snapshot = get_heal_governor().snapshot()
        except Exception:
            return SubsystemHealth(
                "heal_governor", "unknown", 60, "Heal governor state is unavailable."
            )
        breaker = snapshot.get("circuit_open")
        if breaker:
            return SubsystemHealth(
                "heal_governor", "degraded", 45,
                "Repair circuit breaker is open; automatic healing is paused.",
                snapshot,
            )
        return SubsystemHealth(
            "heal_governor", "ok", 100, "Repair governor is accepting repairs.", snapshot
        )

    def _diagnose_network(self) -> SubsystemHealth:
        from app.ai.core.safe_http import safe_get

        started = self._clock()
        try:
            response = safe_get(
                "https://api.github.com/rate_limit", timeout=5.0, max_bytes=64 * 1024
            )
            elapsed = self._clock() - started
            return SubsystemHealth(
                "network", "ok", 100, f"HTTPS reachable in {elapsed:.2f}s.",
                {"status": response.status, "latency_seconds": round(elapsed, 3)},
            )
        except Exception as exc:
            return SubsystemHealth(
                "network", "degraded", 40, f"Network probe failed: {type(exc).__name__}.",
            )

    # ── prediction ──────────────────────────────────────────────────────
    def predict(
        self,
        *,
        diagnostics: Optional[Sequence[SubsystemHealth]] = None,
        now: Optional[float] = None,
    ) -> List[Risk]:
        """Heuristic risks with the numbers that produced them (no ML claim)."""
        current = self._clock() if now is None else now
        risks: List[Risk] = []
        history = self.incidents(limit=100)
        window = [
            r for r in history
            if isinstance(r.get("at"), (int, float))
            and current - float(r["at"]) <= PREDICTION_WINDOW_SECONDS
        ]

        counts: Dict[str, int] = {}
        for record in window:
            key = str(record.get("fingerprint") or "")
            if key:
                counts[key] = counts.get(key, 0) + 1
        repeated = sorted(counts.items(), key=lambda item: item[1], reverse=True)
        if repeated and repeated[0][1] >= REPEAT_THRESHOLD:
            fingerprint, count = repeated[0]
            risks.append(
                Risk(
                    title="Repeated failure signature",
                    severity="high" if count >= REPEAT_THRESHOLD * 2 else "medium",
                    confidence=min(0.95, 0.55 + 0.1 * count),
                    evidence=(
                        f"fingerprint {fingerprint} occurred {count} times in the "
                        f"last {int(PREDICTION_WINDOW_SECONDS // 60)} minutes"
                    ),
                    recommendation=(
                        "Stop retrying this signature and escalate with the "
                        "recorded root cause instead of applying another patch."
                    ),
                )
            )

        failures = [r for r in window if r.get("healed") is False]
        if len(window) >= 6 and len(failures) / len(window) >= 0.6:
            risks.append(
                Risk(
                    title="Repair success rate is low",
                    severity="medium",
                    confidence=0.7,
                    evidence=f"{len(failures)}/{len(window)} recent repairs failed",
                    recommendation="Compare recovery strategies before the next attempt.",
                )
            )

        for health in diagnostics or []:
            if health.name == "resources":
                ram = health.evidence.get("ram_percent")
                disk_mb = health.evidence.get("disk_free_mb")
                if isinstance(ram, (int, float)) and ram >= 90:
                    risks.append(
                        Risk(
                            title="Memory exhaustion risk",
                            severity="high",
                            confidence=0.85,
                            evidence=f"RAM utilisation {ram}%",
                            recommendation=(
                                "Run the mem_reduct purge and defer optional background "
                                "engines before starting new work."
                            ),
                        )
                    )
                if isinstance(disk_mb, (int, float)) and disk_mb < 512:
                    risks.append(
                        Risk(
                            title="Disk space exhaustion risk",
                            severity="critical",
                            confidence=0.9,
                            evidence=f"Only {disk_mb} MB free",
                            recommendation=(
                                "Prune old backups and caches; block new backups until "
                                "free space recovers."
                            ),
                        )
                    )
            if health.status == "critical":
                risks.append(
                    Risk(
                        title=f"Subsystem critical: {health.name}",
                        severity="high",
                        confidence=0.8,
                        evidence=health.detail or "diagnostic reported critical",
                        recommendation="Investigate this subsystem before autonomous repairs.",
                    )
                )
        return risks

    # ── recommendations ─────────────────────────────────────────────────
    def recommend(self, category: str, *, limit: int = 3) -> List[Dict[str, Any]]:
        rate = self.success_rate(category)
        base = 0.5 if rate is None else 0.3 + 0.6 * rate
        recommendations = []
        for index, hint in enumerate(_CATEGORY_HINTS.get(category, _CATEGORY_HINTS["unknown"])[:limit]):
            recommendations.append(
                {
                    "strategy": hint,
                    "confidence": round(max(0.1, min(0.95, base - 0.05 * index)), 3),
                    "historical_success_rate": rate,
                }
            )
        return recommendations

    def simulate_recovery(self, category: str, steps: Sequence[str] = ()) -> Dict[str, Any]:
        """Estimate a repair's outcome without touching the system."""
        rate = self.success_rate(category)
        expected = 0.5 if rate is None else rate
        try:
            from app.ai.core.self_backup import get_self_backup_engine

            backup_ready = bool(get_self_backup_engine().status().get("count"))
        except Exception:
            backup_ready = False
        risk = "high" if not backup_ready or expected < 0.4 else "medium" if expected < 0.7 else "low"
        return {
            "category": category,
            "expected_success": round(expected, 3),
            "risk": risk,
            "backup_ready": backup_ready,
            "steps": list(steps),
            "recommendation": (
                "Take a verified backup first."
                if not backup_ready
                else "A verified backup exists; proceed with bounded repair."
            ),
        }

    # ── verification ────────────────────────────────────────────────────
    def verify_recovery(
        self,
        check: Callable[[], bool],
        *,
        attempts: int = 2,
        delay_seconds: float = 0.25,
    ) -> RecoveryVerification:
        """Confirm a repair actually restored the expected state."""
        attempts = max(1, min(int(attempts), 5))
        last_error = ""
        for index in range(attempts):
            try:
                if check():
                    return RecoveryVerification(
                        True, index + 1, "Recovery verified by post-condition check."
                    )
                last_error = "post-condition returned False"
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            if index + 1 < attempts and delay_seconds > 0:
                time.sleep(delay_seconds)
        return RecoveryVerification(
            False, attempts, f"Recovery could not be verified ({last_error})."
        )

    # ── summary ─────────────────────────────────────────────────────────
    def report(self, *, check_network: bool = False) -> HealthReport:
        subsystems = self.diagnose(check_network=check_network)
        scored = [s.score for s in subsystems if s.status != "unknown"]
        overall = int(sum(scored) / len(scored)) if scored else 50
        risks = self.predict(diagnostics=subsystems)
        status = "ok" if overall >= 80 and not risks else (
            "degraded" if overall >= 55 else "critical"
        )
        recommendations = [r.recommendation for r in risks][:5]
        return HealthReport(
            at=self._clock(),
            overall_score=overall,
            status=status,
            subsystems=subsystems,
            risks=risks,
            recommendations=recommendations,
        )

    def snapshot(self) -> Dict[str, Any]:
        report = self.report()
        return {
            "health": report.as_dict(),
            "incidents": self.incidents(limit=10),
            "success_rate": self.success_rate(),
            "safe_mode": safe_mode_state(),
        }


# ── emergency safe mode ─────────────────────────────────────────────────
def request_safe_mode(reason: str) -> Dict[str, Any]:
    """Record a safe-mode request; read by startup before optional engines start."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"active": True, "reason": str(reason)[:300], "at": _iso(time.time())}
    SAFE_MODE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def clear_safe_mode() -> None:
    try:
        SAFE_MODE_FILE.unlink()
    except OSError:
        pass


def safe_mode_state() -> Dict[str, Any]:
    if not SAFE_MODE_FILE.exists():
        return {"active": False}
    try:
        data = json.loads(SAFE_MODE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"active": True, "reason": "unreadable safe-mode marker"}
    if not isinstance(data, dict):
        return {"active": True, "reason": "invalid safe-mode marker"}
    data.setdefault("active", True)
    return data


_INTELLIGENCE: Optional[HealIntelligence] = None
_LOCK = threading.Lock()


def get_heal_intelligence() -> HealIntelligence:
    global _INTELLIGENCE
    with _LOCK:
        if _INTELLIGENCE is None:
            _INTELLIGENCE = HealIntelligence()
        return _INTELLIGENCE


def set_heal_intelligence(instance: Optional[HealIntelligence]) -> None:
    global _INTELLIGENCE
    with _LOCK:
        _INTELLIGENCE = instance
