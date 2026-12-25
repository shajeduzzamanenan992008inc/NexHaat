"""Bounded propositional inference with explicit evidence provenance.

Rules are forward implications over signed propositions. Contradictions remain
local and never imply unrelated propositions. Verification labels describe the
caller's evidence and are not independently established by this module.
"""
from __future__ import annotations

from typing import Any

MAX_ITEMS = 128
MAX_PREMISES = 16


def _label(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Labels must be nonempty strings of at most 160 characters.")
    return value


def _literal(value: Any) -> tuple[str, bool]:
    if not isinstance(value, dict) or type(value.get("positive")) is not bool:
        raise ValueError("A literal requires proposition and boolean positive fields.")
    return _label(value.get("proposition")), value["positive"]


def _render(literal: tuple[str, bool]) -> dict:
    return {"proposition": literal[0], "positive": literal[1]}


def infer(problem: dict) -> dict:
    """Evaluate hypotheses under verified, observed and assumed premises.

    Each tier includes the preceding tier. Predictions can be queried but never
    serve as premises. A proof lists source IDs and the rules used to derive it.
    """
    try:
        if not isinstance(problem, dict):
            raise ValueError("Problem must be an object.")
        evidence, rules, hypotheses = (problem.get(key) for key in ("evidence", "rules", "hypotheses"))
        for rows in (evidence, rules, hypotheses):
            if not isinstance(rows, list) or len(rows) > MAX_ITEMS:
                raise ValueError(f"evidence, rules and hypotheses must be lists of at most {MAX_ITEMS}.")
        ids = set()

        def unique_id(row: Any) -> str:
            if not isinstance(row, dict):
                raise ValueError("Entries must be objects.")
            name = _label(row.get("id"))
            if name in ids:
                raise ValueError(f"Duplicate id: {name}.")
            ids.add(name)
            return name

        observations = []
        for row in evidence:
            name = unique_id(row)
            kind = row.get("kind")
            if kind not in ("observation", "assumption", "prediction"):
                raise ValueError("Evidence kind must be observation, assumption or prediction.")
            verified = row.get("verified", False)
            if type(verified) is not bool or (verified and kind != "observation"):
                raise ValueError("Only observations can be marked verified.")
            source = _label(row.get("source"))
            observations.append((name, _literal(row), kind, verified, source))
        implications = []
        for row in rules:
            name = unique_id(row)
            premises = row.get("if")
            if not isinstance(premises, list) or not 1 <= len(premises) <= MAX_PREMISES:
                raise ValueError(f"Rules require 1–{MAX_PREMISES} premises.")
            implications.append((name, tuple(_literal(p) for p in premises), _literal(row.get("then"))))
        goals = [(unique_id(row), _literal(row)) for row in hypotheses]

        proofs: dict[tuple[str, bool], dict] = {}
        for tier in ("verified", "observed", "assumed"):
            for name, literal, kind, verified, source in observations:
                eligible = (kind == "observation" and (verified or tier != "verified")) or (
                    kind == "assumption" and tier == "assumed")
                if eligible and literal not in proofs:
                    proofs[literal] = {"tier": tier, "evidence_ids": [name], "sources": [source], "rule_ids": []}
            changed = True
            while changed:
                changed = False
                for name, premises, conclusion in implications:
                    if conclusion in proofs or not all(p in proofs for p in premises):
                        continue
                    parents = [proofs[p] for p in premises]
                    proofs[conclusion] = {
                        "tier": tier,
                        "evidence_ids": sorted({x for p in parents for x in p["evidence_ids"]}),
                        "sources": sorted({x for p in parents for x in p["sources"]}),
                        "rule_ids": sorted({name} | {x for p in parents for x in p["rule_ids"]}),
                    }
                    changed = True
        results = []
        for name, literal in goals:
            opposite = (literal[0], not literal[1])
            support, refutation = proofs.get(literal), proofs.get(opposite)
            status = ("contested" if support and refutation else "supported" if support else
                      "refuted" if refutation else "undetermined")
            results.append({"id": name, **_render(literal), "status": status,
                            "support": support, "refutation": refutation})
        conflicts = sorted({name for name, positive in proofs if positive and (name, False) in proofs})
        return {"ok": True, "status": "evaluated", "hypotheses": results,
                "contradictions": conflicts, "derived_literals": len(proofs),
                "limitations": ["Conclusions depend on the supplied evidence and rules.",
                                "Verification labels are supplied by the caller."]}
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "error": str(exc)}
