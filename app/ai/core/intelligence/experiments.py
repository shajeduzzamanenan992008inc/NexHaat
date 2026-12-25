"""Reproducible analysis of paired numerical observations.

The caller supplies the study design and measurements. The resulting interval
describes resampling uncertainty under the assumption of independent pairs.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
from typing import Any

MAX_PAIRS = 5000
MAX_RESAMPLES = 5000


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Measurements and thresholds must be numbers.")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Number is outside the supported range.") from exc
    if not math.isfinite(result) or abs(result) > 1e100:
        raise ValueError("Numbers must be finite and within the supported range.")
    return result


def _percentile(values: list[float], fraction: float) -> float:
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def analyze_paired_study(study: dict) -> dict:
    """Compare candidate minus baseline against a declared improvement threshold.

    A positive difference is an improvement when direction is ``higher``.
    For ``lower``, the difference is reversed. No conclusion is inferred from
    a single pair or an interval that overlaps the threshold.
    """
    try:
        if not isinstance(study, dict):
            raise ValueError("Study must be an object.")
        for field in ("id", "version", "question", "hypothesis", "method", "source", "unit"):
            if not isinstance(study.get(field), str) or not study[field].strip() or len(study[field]) > 4000:
                raise ValueError(f"A nonempty {field} of at most 4000 characters is required.")
        direction = study.get("direction")
        if direction not in ("higher", "lower"):
            raise ValueError("direction must be higher or lower.")
        threshold = _number(study.get("threshold"))
        if threshold < 0:
            raise ValueError("The improvement threshold must be nonnegative.")
        seed = study.get("seed", 0)
        resamples = study.get("resamples", 1000)
        if type(seed) is not int or type(resamples) is not int or not 100 <= resamples <= MAX_RESAMPLES:
            raise ValueError(f"seed must be an integer and resamples must be 100–{MAX_RESAMPLES}.")
        rows = study.get("pairs")
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PAIRS:
            raise ValueError(f"pairs must contain 1–{MAX_PAIRS} observations.")
        baseline, candidate, improvements = [], [], []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
                raise ValueError("Each pair requires a nonempty string id.")
            if row["id"] in seen:
                raise ValueError("Pair ids must be unique.")
            seen.add(row["id"])
            a, b = _number(row.get("baseline")), _number(row.get("candidate"))
            baseline.append(a)
            candidate.append(b)
            improvements.append((b - a) if direction == "higher" else (a - b))
        try:
            encoded = json.dumps(study, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ValueError("Study must be JSON serializable.") from exc
        interval = None
        conclusion = "inconclusive"
        if len(rows) >= 2:
            rng = random.Random(seed)
            means = sorted(statistics.fmean(rng.choices(improvements, k=len(rows)))
                           for _ in range(resamples))
            interval = [_percentile(means, 0.025), _percentile(means, 0.975)]
            if interval[0] > threshold:
                conclusion = "supports"
            elif interval[1] < threshold:
                conclusion = "contradicts"
        return {
            "ok": True, "status": "analyzed", "study_id": study["id"],
            "version": study["version"], "study_sha256": hashlib.sha256(encoded).hexdigest(),
            "question": study["question"], "hypothesis": study["hypothesis"],
            "method": study["method"], "source": study["source"], "unit": study["unit"],
            "direction": direction, "threshold": threshold, "pair_count": len(rows),
            "baseline_mean": statistics.fmean(baseline), "candidate_mean": statistics.fmean(candidate),
            "mean_improvement": statistics.fmean(improvements),
            "improvement_stdev": statistics.stdev(improvements) if len(rows) > 1 else None,
            "interval_95": interval, "resamples": resamples, "seed": seed,
            "conclusion": conclusion,
            "limitations": ["Percentile bootstrap assumes independent, representative pairs.",
                            "The analysis does not verify the measurements or study design."],
        }
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "error": str(exc)}
