"""core/evolution/gaps.py — capability inventory and duplicate prevention.

Before OMEGA researches or builds anything it must answer one question: do we
already have this? The registry below is the inventory of capabilities that ship
in this repository, each tied to the module that implements it. ``assess`` turns
a candidate technology into one of three outcomes:

    duplicate  — a shipping capability already covers this; do not build it
    partial    — the capability is declared but its module is absent, so the
                 right work is a repair, not a new feature
    new        — nothing in the inventory covers it; a proposal is legitimate

Matching is deterministic token overlap. It is deliberately conservative: a
weak match is reported as ``new`` with a low confidence note rather than blocking
legitimate work, but an exact capability match always wins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib import util as importlib_util
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

_STOPWORDS = {
    "a", "an", "the", "for", "and", "or", "of", "to", "in", "on", "with", "via",
    "using", "based", "library", "project", "tool", "framework", "support",
    "system", "module", "package", "python", "javascript", "api", "server",
}


@dataclass(frozen=True)
class Capability:
    name: str
    summary: str
    modules: Sequence[str]
    keywords: Sequence[str]

    def as_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "summary": self.summary,
            "modules": list(self.modules),
            "keywords": list(self.keywords),
        }


CAPABILITIES: Sequence[Capability] = (
    Capability("self_healing", "Diagnose and repair runtime failures with bounded patches",
               ("actions.auto_heal_engine",), ("heal", "repair", "patch", "traceback", "exception", "crash")),
    Capability("healing_intelligence", "Root-cause classification, prediction and health scoring",
               ("core.heal_intelligence",), ("root", "cause", "diagnosis", "prediction", "health", "incident")),
    Capability("self_backup", "Atomic verified backup and safe restore",
               ("core.self_backup",), ("backup", "restore", "snapshot", "archive", "integrity", "manifest")),
    Capability("self_evolution", "Research, evaluate and prototype new technology",
               ("core.evolution",), ("evolution", "research", "technology", "scouting", "discovery")),
    Capability("skill_forge", "Generate new Python skills from a goal",
               ("core.skill_forge",), ("skill", "generate", "forge", "synthesize", "codegen")),
    Capability("skill_crucible", "Validate generated code and dependencies in a sandbox",
               ("core.skill_crucible",), ("validate", "sandbox", "dependency", "crucible", "ast")),
    Capability("voice", "Speech recognition and synthesis, live voice sessions",
               ("actions.attention_monitor", "core.live_voice_engine"),
               ("voice", "speech", "tts", "stt", "audio", "microphone", "transcription")),
    Capability("vision", "Screen capture, OCR and visual understanding",
               ("actions.screen_processor", "core.sensorium"),
               ("vision", "image", "ocr", "detection", "object", "camera", "screen")),
    Capability("memory", "Long-term episodic memory and habit graph",
               ("core.memory_cortex",), ("memory", "recall", "episodic", "knowledge", "habit")),
    Capability("planning", "Multi-step goal decomposition and orchestration",
               ("core.omni_planner", "agent.planner"), ("planner", "plan", "dag", "orchestration", "multi-step")),
    Capability("network_diagnostics", "Wi-Fi radar, router inspection and host discovery",
               ("core.net_sentinel",), ("network", "wifi", "scanner", "lan", "router", "packet")),
    Capability("resource_management", "RAM purge, disk cleanup and space management",
               ("core.mem_reduct", "core.space_cleaner"), ("memory", "ram", "cleanup", "disk", "space", "optimize")),
    Capability("automation", "Desktop, browser and app automation",
               ("actions.computer_control", "actions.browser_control"),
               ("automation", "macro", "click", "browser", "desktop", "ui")),
    Capability("mcp", "Model Context Protocol server management",
               ("core.mcp_manager",), ("mcp", "server", "protocol", "tool-server")),
    Capability("workflow", "Workspace snapshot and flow restoration",
               ("core.flowstate",), ("workspace", "flow", "restore", "session")),
    Capability("ambient_monitoring", "Anticipatory watcher and passive sensorium",
               ("core.anticipatory_watcher",), ("monitor", "watch", "ambient", "proactive", "anticipate")),
    Capability("android_bridge", "Phone pairing and remote control",
               ("omega_connect",), ("android", "phone", "mobile", "pairing", "remote")),
    Capability("home_automation", "Smart home integrations",
               ("smart_home",), ("smart", "home", "iot", "light", "thermostat")),
    Capability("music_control", "Spotify playback control",
               ("actions.spotify_controller",), ("spotify", "music", "playlist", "playback")),
    Capability("scheduling", "Calendar scheduling and reminders",
               ("actions.calendar_scheduler", "actions.reminder"), ("calendar", "reminder", "schedule", "alarm")),
    Capability("security_gate", "Native security policy, approvals and audit chain",
               ("core.security_gateway",), ("security", "audit", "vulnerability", "gateway", "policy")),
)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 1 and w not in _STOPWORDS}


@dataclass
class GapAssessment:
    gap: str                       # "new" | "partial" | "duplicate"
    matches: List[str] = field(default_factory=list)
    confidence: float = 0.0
    reason: str = ""
    matched_modules: List[str] = field(default_factory=list)

    @property
    def build_allowed(self) -> bool:
        return self.gap == "new"

    def as_dict(self) -> Dict[str, object]:
        return {
            "gap": self.gap,
            "matches": list(self.matches),
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "matched_modules": list(self.matched_modules),
        }


class CapabilityRegistry:
    """Inventory of shipping capabilities with optional module presence probes."""

    def __init__(self, capabilities: Optional[Sequence[Capability]] = None) -> None:
        self.capabilities = list(capabilities if capabilities is not None else CAPABILITIES)
        self._present: Optional[Dict[str, bool]] = None

    def _probe(self, module: str) -> bool:
        name = module.split(":")[0]
        try:
            return importlib_util.find_spec(name) is not None
        except (ImportError, ValueError, ModuleNotFoundError):
            # A namespace-style module path is not importable, but its directory
            # exists on disk and the capability is shipped with the project.
            try:
                from pathlib import Path

                return (Path(__file__).resolve().parents[2] / name).exists()
            except Exception:
                return False

    def present(self) -> Dict[str, bool]:
        if self._present is None:
            self._present = {
                cap.name: all(self._probe(module) for module in cap.modules)
                for cap in self.capabilities
            }
        return dict(self._present)

    def find(self, query: str, limit: int = 3) -> List[Tuple[Capability, float]]:
        query_tokens = _tokens(query)
        scored: List[Tuple[Capability, float]] = []
        for cap in self.capabilities:
            cap_tokens = _tokens(" ".join([cap.name.replace("_", " "), cap.summary, *cap.keywords]))
            if not cap_tokens:
                continue
            overlap = len(query_tokens & cap_tokens)
            if not overlap:
                continue
            score = overlap / max(1, len(query_tokens))
            if any(token in cap_tokens for token in query_tokens if len(token) >= 4):
                score = max(score, 0.5)
            scored.append((cap, round(min(1.0, score), 3)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    def assess(self, capability: str, description: str = "") -> GapAssessment:
        text = f"{capability} {description}".strip()
        if not text:
            return GapAssessment("new", [], 0.0, "No capability text supplied.")
        ranked = self.find(text)
        if not ranked:
            return GapAssessment("new", [], 0.1, "No shipping capability covers this.")

        best, score = ranked[0]
        present = self.present().get(best.name, False)
        matches = [cap.name for cap, _ in ranked if _ >= 0.5]

        if score >= 0.6:
            if present:
                return GapAssessment(
                    "duplicate",
                    [best.name],
                    score,
                    f"'{capability}' is already covered by {best.name} "
                    f"({', '.join(best.modules)}).",
                    list(best.modules),
                )
            return GapAssessment(
                "partial",
                [best.name],
                score,
                f"{best.name} is declared in the inventory but its module is missing; "
                "repair it instead of adding a new capability.",
                list(best.modules),
            )

        if matches and present:
            return GapAssessment(
                "partial",
                matches,
                0.45,
                "Adjacent capabilities exist; confirm the missing behavior before research.",
                [m for m in matches],
            )
        return GapAssessment(
            "new", matches, max(0.15, score), "No strong coverage found; research is justified."
        )


_REGISTRY: Optional[CapabilityRegistry] = None


def get_capability_registry() -> CapabilityRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = CapabilityRegistry()
    return _REGISTRY


def inventory() -> Dict[str, object]:
    registry = get_capability_registry()
    present = registry.present()
    return {
        "capabilities": [
            {**cap.as_dict(), "present": present.get(cap.name, False)}
            for cap in registry.capabilities
        ],
        "present_count": sum(1 for value in present.values() if value),
        "total": len(registry.capabilities),
    }
