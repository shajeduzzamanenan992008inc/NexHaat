"""core/evolution/engine.py — the Self-Evolution orchestration layer.

The engine connects the pieces but owns no policy of its own:

    capability text ──► gap detector ──► researcher ──► repository intel
                             │                              │
                             └──────────► evaluator ◄───────┘
                                            │
                                     proposals (+ approval required)

It refuses to research a capability OMEGA already ships (the gap check runs
before any network call), refuses to propose an integration without an
evaluation, and records every decision in evolution memory.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from app.ai.core import security_gateway
from app.ai.core.evolution.evaluator import TechnologyEvaluator
from app.ai.core.evolution.gaps import CapabilityRegistry, GapAssessment, get_capability_registry
from app.ai.core.evolution.lab import DevelopmentLab, get_development_lab
from app.ai.core.evolution.memory import EvolutionMemory, get_evolution_memory
from app.ai.core.evolution.repository_intel import RepositoryAnalyzer, RepositoryReport
from app.ai.core.evolution.sources import RepositoryResearcher


@dataclass
class CandidateAssessment:
    name: str
    url: str
    source: str
    evaluation: Dict[str, Any]
    maintenance: Dict[str, Any]
    report: Optional[Dict[str, Any]] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "url": self.url,
            "source": self.source,
            "evaluation": self.evaluation,
            "maintenance": self.maintenance,
            "report": self.report,
        }


@dataclass
class Proposal:
    capability: str
    gap: Dict[str, Any]
    candidates: List[CandidateAssessment] = field(default_factory=list)
    recommendation: str = ""
    blocked: bool = False
    at: float = 0.0
    requires_approval: bool = True

    def as_dict(self) -> Dict[str, Any]:
        return {
            "capability": self.capability,
            "gap": self.gap,
            "candidates": [c.as_dict() for c in self.candidates],
            "recommendation": self.recommendation,
            "blocked": self.blocked,
            "at": self.at,
            "requires_approval": self.requires_approval,
        }


class EvolutionEngine:
    """Research → analyse → evaluate → propose. Never integrates by itself."""

    def __init__(
        self,
        *,
        researcher: Optional[RepositoryResearcher] = None,
        analyzer: Optional[RepositoryAnalyzer] = None,
        registry: Optional[CapabilityRegistry] = None,
        evaluator: Optional[TechnologyEvaluator] = None,
        lab: Optional[DevelopmentLab] = None,
        memory: Optional[EvolutionMemory] = None,
        offline: Optional[bool] = None,
    ) -> None:
        self.memory = memory or get_evolution_memory()
        self.researcher = researcher or RepositoryResearcher(memory=self.memory)
        if offline is not None:
            self.researcher.offline = bool(offline)
        self.analyzer = analyzer or RepositoryAnalyzer()
        self.registry = registry or get_capability_registry()
        self.evaluator = evaluator or TechnologyEvaluator()
        self.lab = lab or get_development_lab()
        self._lock = threading.RLock()

    # ── gap check ───────────────────────────────────────────────────────
    def assess_gap(self, capability: str, problem: str = "") -> GapAssessment:
        return self.registry.assess(capability, problem)

    # ── research ────────────────────────────────────────────────────────
    def research(
        self,
        capability: str,
        *,
        problem: str = "",
        limit_per_source: int = 5,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        gap = self.assess_gap(capability, problem)
        if gap.gap != "new":
            self.memory.record(
                "gap_blocked",
                {
                    "capability": capability,
                    "gap": gap.as_dict(),
                    "reason": gap.reason,
                },
            )
            return {
                "capability": capability,
                "blocked": True,
                "gap": gap.as_dict(),
                "reason": gap.reason,
                "candidates": [],
                "requires_approval": True,
            }

        try:
            security_gateway.require(
                "network_research",
                engine="evolution_engine",
                target=capability,
                evidence={"offline": bool(getattr(self.researcher, "offline", False))},
            )
        except security_gateway.SecurityDenied as exc:
            self.memory.record(
                "research_security_denied",
                {
                    "capability": capability,
                    "decision": exc.decision.decision,
                    "reason": exc.decision.reason,
                    "operation_id": exc.decision.operation_id,
                },
            )
            return {
                "capability": capability,
                "blocked": True,
                "security_denied": True,
                "reason": exc.decision.reason,
                "decision": exc.decision.decision,
                "candidates": [],
                "requires_approval": True,
            }

        result = self.researcher.search(
            capability,
            problem=problem,
            limit_per_source=limit_per_source,
            force_refresh=force_refresh,
        )

        assessments: List[CandidateAssessment] = []
        for hit in result.hits:
            maintenance = self.analyzer.assess_metadata(hit)
            evaluation = self.evaluator.evaluate(hit, intel=maintenance, gap=gap)
            assessments.append(
                CandidateAssessment(
                    name=hit.name,
                    url=hit.url,
                    source=hit.source,
                    evaluation=evaluation.as_dict(),
                    maintenance=maintenance,
                )
            )
        assessments.sort(key=lambda c: c.evaluation.get("total", 0.0), reverse=True)

        recommendation = self._recommend(assessments, result.errors)
        proposal = Proposal(
            capability=capability,
            gap=gap.as_dict(),
            candidates=assessments,
            recommendation=recommendation,
            blocked=False,
            at=time.time(),
        )
        self.memory.record(
            "proposal",
            {
                "capability": capability,
                "problem": problem,
                "candidate_count": len(assessments),
                "errors": result.errors,
                "top": [
                    {
                        "name": c.name,
                        "total": c.evaluation.get("total"),
                        "verdict": c.evaluation.get("verdict"),
                    }
                    for c in assessments[:3]
                ],
            },
        )
        self.memory.record(
            "research",
            {
                "capability": capability,
                "query": result.query,
                "hits": len(result.hits),
                "sources": result.sources,
                "from_cache": result.from_cache,
            },
        )
        payload = proposal.as_dict()
        payload["errors"] = result.errors
        payload["offline"] = result.offline
        payload["from_cache"] = result.from_cache
        return payload

    @staticmethod
    def _recommend(assessments: Sequence[CandidateAssessment], errors: Dict[str, str]) -> str:
        if not assessments:
            if errors:
                return "No usable candidates; research sources reported errors."
            return "No candidates found; refine the capability description."
        top = assessments[0]
        verdict = top.evaluation.get("verdict", "monitor")
        if verdict == "adopt_candidate":
            return (
                f"Propose an isolated prototype of {top.name}. "
                "Integration still requires backup, tests and user approval."
            )
        if verdict == "experiment":
            return f"Evaluate {top.name} in the development lab before proposing integration."
        if verdict == "reject":
            blockers = ", ".join(top.evaluation.get("blockers", [])) or "low score"
            return f"Do not use {top.name}: {blockers}."
        return f"Monitor {top.name}; evidence is not strong enough to prototype yet."

    # ── local candidate analysis ────────────────────────────────────────
    def analyze_local(
        self,
        path: str,
        *,
        capability: str = "",
        candidate_name: str = "",
    ) -> Dict[str, Any]:
        report: RepositoryReport = self.analyzer.analyze_local(path)
        gap = self.assess_gap(capability or candidate_name or path)
        metadata = {
            "name": candidate_name or path,
            "license": report.license_spdx,
            "stars": 0,
            "archived": False,
            "updated_at": "",
        }
        intel = {**report.as_dict(), **self.analyzer.assess_metadata_from_report(report)}
        evaluation = self.evaluator.evaluate(metadata, intel=intel, gap=gap)
        self.memory.record(
            "repository_analysis",
            {
                "path": str(path),
                "capability": capability,
                "license": report.license_spdx,
                "files": report.files_scanned,
                "suspicious": len(report.suspicious),
                "verdict": evaluation.verdict,
                "total": round(evaluation.total, 3),
            },
        )
        return {
            "report": report.as_dict(),
            "evaluation": evaluation.as_dict(),
            "gap": gap.as_dict(),
        }

    # ── lab ─────────────────────────────────────────────────────────────
    def open_lab(self, label: str, metadata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        workspace = self.lab.create(label, metadata)
        self.memory.record("lab_workspace", workspace.as_dict())
        return workspace.as_dict()

    # ── status ──────────────────────────────────────────────────────────
    def status(self) -> Dict[str, Any]:
        recent = self.memory.query("proposal", limit=5)
        return {
            "capabilities": {
                "total": len(self.registry.capabilities),
                "present": sum(1 for v in self.registry.present().values() if v),
            },
            "offline": bool(getattr(self.researcher, "offline", False)),
            "recent_proposals": recent,
            "lab": self.lab.status(),
            "memory": self.memory.stats(),
            "auto_integration": False,
            "integration_requires_approval": True,
        }


_ENGINE: Optional[EvolutionEngine] = None
_LOCK = threading.Lock()


def get_evolution_engine() -> EvolutionEngine:
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            _ENGINE = EvolutionEngine()
        return _ENGINE


def set_evolution_engine(engine: Optional[EvolutionEngine]) -> None:
    global _ENGINE
    with _LOCK:
        _ENGINE = engine
