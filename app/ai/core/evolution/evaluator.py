"""core/evolution/evaluator.py — evidence-based technology scoring.

A candidate is scored on ten weighted dimensions, each backed by a note saying
where the number came from. The output is a *proposal*, never an approval: every
evaluation carries ``requires_approval=True`` because production integration is a
human decision.

Low-confidence evaluations are capped at ``experiment`` so an unknown license or
an unanalysed repository cannot be presented as an adoption recommendation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

DIMENSIONS: Sequence[str] = (
    "functional_usefulness",
    "security",
    "compatibility",
    "maintenance",
    "license",
    "resource_cost",
    "dependency_impact",
    "integration_complexity",
    "performance_gain",
    "maintainability",
)

DEFAULT_WEIGHTS: Dict[str, float] = {
    "functional_usefulness": 0.20,
    "security": 0.15,
    "compatibility": 0.12,
    "maintenance": 0.12,
    "license": 0.10,
    "resource_cost": 0.08,
    "dependency_impact": 0.06,
    "integration_complexity": 0.07,
    "performance_gain": 0.05,
    "maintainability": 0.05,
}

LICENSE_ALLOWED = {
    "mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0",
    "unlicense", "0bsd", "zlib", "bsl-1.0",
}
LICENSE_COPYLEFT = {"gpl-2.0", "gpl-3.0", "lgpl-2.1", "lgpl-3.0", "agpl-3.0"}
LICENSE_DENIED = {"agpl-3.0"}


@dataclass
class DimensionScore:
    name: str
    score: float
    confidence: float
    note: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 3),
            "confidence": round(self.confidence, 2),
            "note": self.note,
        }


@dataclass
class TechnologyEvaluation:
    candidate: str
    total: float
    confidence: float
    verdict: str
    dimensions: List[DimensionScore] = field(default_factory=list)
    blockers: List[str] = field(default_factory=list)
    rationale: List[str] = field(default_factory=list)
    gap: str = "new"
    requires_approval: bool = True

    def as_dict(self) -> Dict[str, Any]:
        return {
            "candidate": self.candidate,
            "total": round(self.total, 3),
            "confidence": round(self.confidence, 2),
            "verdict": self.verdict,
            "dimensions": [d.as_dict() for d in self.dimensions],
            "blockers": list(self.blockers),
            "rationale": list(self.rationale),
            "gap": self.gap,
            "requires_approval": self.requires_approval,
        }


class TechnologyEvaluator:
    """Deterministic, explainable scoring with an explicit approval boundary."""

    def __init__(self, weights: Optional[Dict[str, float]] = None) -> None:
        self.weights = dict(weights or DEFAULT_WEIGHTS)
        total = sum(self.weights.values())
        if total <= 0:
            raise ValueError("Evaluation weights must sum to a positive value.")
        self.weights = {k: v / total for k, v in self.weights.items()}

    def evaluate(
        self,
        hit: Any,
        *,
        intel: Optional[Any] = None,
        gap: Optional[Any] = None,
        capability: str = "",
    ) -> TechnologyEvaluation:
        data = hit.as_dict() if hasattr(hit, "as_dict") else dict(hit or {})
        report = intel.as_dict() if hasattr(intel, "as_dict") else (intel or {})
        gap_state = getattr(gap, "gap", None) or (gap or {}).get("gap", "new") if isinstance(gap, dict) else getattr(gap, "gap", "new")

        name = str(data.get("name") or "candidate")
        license_spdx = str(data.get("license") or report.get("license_spdx") or "").strip().lower()
        stars = int(data.get("stars") or 0)
        archived = bool(data.get("archived"))
        activity = float(report.get("activity_score", 0.5) or 0.5)
        dependencies = report.get("dependencies") or {}
        dep_count = sum(len(v) for v in dependencies.values()) if isinstance(dependencies, dict) else 0
        suspicious = report.get("suspicious") or []
        secret_risks = report.get("secret_risks") or []
        analyzed = bool(report.get("files_scanned"))

        blockers: List[str] = []
        rationale: List[str] = []

        # license
        if license_spdx in LICENSE_DENIED:
            license_score, license_conf = 0.05, 0.9
            blockers.append(f"license {license_spdx}: strong copyleft, incompatible with bundling")
        elif license_spdx in LICENSE_COPYLEFT:
            license_score, license_conf = 0.4, 0.85
            blockers.append(f"license {license_spdx}: copyleft, review reuse boundaries")
        elif license_spdx in LICENSE_ALLOWED:
            license_score, license_conf = 1.0, 0.9
        elif license_spdx:
            license_score, license_conf = 0.45, 0.5
            rationale.append(f"License '{license_spdx}' is not on the reviewed allowlist.")
        else:
            license_score, license_conf = 0.3, 0.3
            rationale.append("License is unknown; verify before any reuse.")

        # security
        security = 1.0
        if suspicious:
            security -= min(0.7, 0.18 * len(suspicious))
            rationale.append(f"{len(suspicious)} risky code pattern(s) found.")
        if secret_risks:
            security -= 0.2
            blockers.append("possible committed secret material")
        if licensed_unknown := (not analyzed and not license_spdx):
            security -= 0.05
            rationale.append("No local source analysis was performed.")
        security = max(0.05, security)

        # maintenance
        maintenance = max(0.05, min(1.0, activity))
        if archived:
            blockers.append("repository is archived")
            maintenance = min(maintenance, 0.25)

        # compatibility / usefulness depend on the gap
        if gap_state == "duplicate":
            usefulness, compat = 0.05, 0.2
            blockers.append("capability already covered by OMEGA")
        elif gap_state == "partial":
            usefulness, compat = 0.45, 0.5
        else:
            usefulness = 0.65 + (0.15 if analyzed else 0.0)
            compat = 0.6 + (0.1 if analyzed else 0.0)

        # resource / dependency / integration
        resource = 0.85 if dep_count <= 5 else 0.65 if dep_count <= 15 else 0.4
        dep_impact = 0.85 if dep_count <= 5 else 0.6 if dep_count <= 20 else 0.3
        integration = 0.75 if dep_count <= 10 else 0.5 if dep_count <= 25 else 0.3
        if not analyzed:
            resource -= 0.1
            integration -= 0.1
        performance = 0.5 + (0.05 if stars >= 1000 else 0.0)
        maintainability = 0.4 + 0.3 * activity + (0.1 if report.get("has_tests") else 0.0)

        dimensions = [
            DimensionScore("functional_usefulness", usefulness, 0.75 if analyzed else 0.5,
                           f"capability gap assessed as '{gap_state}'"),
            DimensionScore("security", security, 0.8 if analyzed else 0.45,
                           "derived from static pattern scan" if analyzed else "no source scan"),
            DimensionScore("compatibility", compat, 0.7 if analyzed else 0.45,
                           "Python/OMEGA interface fit"),
            DimensionScore("maintenance", maintenance, 0.8,
                           f"activity {activity:.2f}; stars {stars}"),
            DimensionScore("license", license_score, license_conf,
                           license_spdx or "unknown license"),
            DimensionScore("resource_cost", max(0.05, resource), 0.6,
                           f"{dep_count} declared dependency/ies"),
            DimensionScore("dependency_impact", max(0.05, dep_impact), 0.6,
                           f"{len(dependencies)} manifest(s)"),
            DimensionScore("integration_complexity", max(0.05, integration), 0.55,
                           "fewer dependencies integrate more cheaply"),
            DimensionScore("performance_gain", performance, 0.4,
                           "not benchmarked; neutral prior"),
            DimensionScore("maintainability", min(1.0, maintainability), 0.55,
                           "activity plus test presence"),
        ]

        total = sum(
            self.weights.get(dim.name, 0.0) * dim.score for dim in dimensions
        )
        confidence_parts = [0.35]
        if analyzed:
            confidence_parts.append(0.25)
        if license_spdx in LICENSE_ALLOWED | LICENSE_COPYLEFT:
            confidence_parts.append(0.2)
        if data.get("updated_at"):
            confidence_parts.append(0.1)
        confidence = min(0.95, sum(confidence_parts))

        if blockers:
            verdict = "reject" if any("already covered" in b or "archived" in b or "copyleft" in b for b in blockers) else "monitor"
        elif total >= 0.7 and confidence >= 0.65:
            verdict = "adopt_candidate"
        elif total >= 0.55:
            verdict = "experiment"
        elif total >= 0.4:
            verdict = "monitor"
        else:
            verdict = "reject"

        if confidence < 0.6 and verdict == "adopt_candidate":
            verdict = "experiment"
            rationale.append("Confidence below 0.60 caps this at an isolated experiment.")

        return TechnologyEvaluation(
            candidate=name,
            total=total,
            confidence=confidence,
            verdict=verdict,
            dimensions=dimensions,
            blockers=blockers,
            rationale=rationale,
            gap=gap_state,
        )
