"""Reproducible, consent-gated benchmark loading and held-out evaluation.

This module provides evaluation infrastructure only. It does not train models,
collect user conversations, claim ASI capability, or create benchmark scores
without an explicitly human-approved dataset and evaluator.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

MANIFEST_SCHEMA_VERSION = 1
HUMAN_SOURCES = frozenset({"user", "ui", "human", "desktop"})
REQUIRED_SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class BenchmarkDataset:
    manifest: dict[str, Any]
    cases: tuple[dict[str, Any], ...]
    dataset_sha256: str
    raw_bytes: bytes = b""

    @classmethod
    def load(cls, manifest_path: str | Path,
             cases_path: str | Path) -> "BenchmarkDataset":
        manifest_file = Path(manifest_path)
        cases_file = Path(cases_path)
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        raw_cases = cases_file.read_bytes()
        cases = tuple(json.loads(line) for line in raw_cases.decode("utf-8").splitlines()
                      if line.strip())
        return cls(manifest=manifest, cases=cases,
                   dataset_sha256=hashlib.sha256(raw_cases).hexdigest(),
                   raw_bytes=raw_cases)

    def validate(self) -> list[str]:
        """Return every manifest, consent, integrity, and split error."""
        problems: list[str] = []
        manifest = self.manifest
        if not isinstance(manifest, dict):
            return ["manifest must be an object"]
        if manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
            problems.append("unsupported manifest schema_version")
        for field in ("benchmark_id", "version", "data_source", "evaluator_id"):
            if not str(manifest.get(field) or "").strip():
                problems.append(f"{field} is required")
        if manifest.get("human_approved") is not True:
            problems.append("dataset has no explicit human approval")
        if not isinstance(manifest.get("dataset_sha256"), str):
            problems.append("dataset_sha256 is required")
        elif manifest["dataset_sha256"].lower() != self.dataset_sha256:
            problems.append("dataset_sha256 does not match the dataset bytes")
        if hashlib.sha256(self.raw_bytes).hexdigest() != self.dataset_sha256:
            problems.append("dataset bytes do not match the declared dataset_sha256")
        try:
            parsed_bytes = tuple(
                json.loads(line) for line in self.raw_bytes.decode("utf-8").splitlines()
                if line.strip())
            if parsed_bytes != tuple(self.cases):
                problems.append("parsed cases do not match the hashed dataset bytes")
        except (UnicodeDecodeError, json.JSONDecodeError):
            problems.append("dataset bytes are not valid UTF-8 JSONL")

        case_ids: list[str] = []
        for index, case in enumerate(self.cases):
            if not isinstance(case, dict):
                problems.append(f"case {index} must be an object")
                continue
            case_id = str(case.get("id") or "").strip()
            if not case_id:
                problems.append(f"case {index} has no id")
            elif case_id in case_ids:
                problems.append(f"duplicate case id: {case_id}")
            else:
                case_ids.append(case_id)
            if "input" not in case or "expected" not in case:
                problems.append(f"case {case_id or index} requires input and expected")

        splits = manifest.get("splits")
        if not isinstance(splits, dict):
            problems.append("splits must be an object")
            return problems
        membership: dict[str, str] = {}
        for split in REQUIRED_SPLITS:
            ids = splits.get(split)
            if not isinstance(ids, list):
                problems.append(f"split {split} must be a list")
                continue
            for case_id in ids:
                if not isinstance(case_id, str) or case_id not in case_ids:
                    problems.append(f"split {split} references unknown case {case_id!r}")
                    continue
                if case_id in membership:
                    problems.append(
                        f"case {case_id} leaks across {membership[case_id]} and {split}")
                else:
                    membership[case_id] = split
        for case_id in case_ids:
            if case_id not in membership:
                problems.append(f"case {case_id} is not assigned to a split")
        return problems


@dataclass(frozen=True)
class BenchmarkResult:
    status: str
    benchmark_id: str
    version: str
    dataset_sha256: str
    split: str
    evaluator_id: str
    sample_count: int
    accuracy: float | None
    error_count: int | None
    limitations: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class BenchmarkRunner:
    """Evaluate only an approved held-out split; store summaries, not examples."""

    def __init__(self, max_samples: int = 5000):
        self.max_samples = max(1, int(max_samples))

    def run(self, dataset: BenchmarkDataset, predictor: Callable[[Any], Any],
            evaluator: Callable[[Any, Any], bool], *, evaluator_id: str,
            source: str = "model", split: str = "test") -> BenchmarkResult:
        manifest = dataset.manifest if isinstance(dataset.manifest, dict) else {}
        base = dict(
            benchmark_id=str(manifest.get("benchmark_id") or ""),
            version=str(manifest.get("version") or ""),
            dataset_sha256=dataset.dataset_sha256,
            split=split,
            evaluator_id=str(evaluator_id or ""),
        )
        if source.lower() not in HUMAN_SOURCES:
            return BenchmarkResult(
                status="not_run", sample_count=0, accuracy=None, error_count=None,
                limitations=("An explicit human invocation is required.",), **base)
        if split != "test":
            return BenchmarkResult(
                status="not_run", sample_count=0, accuracy=None, error_count=None,
                limitations=("Only the held-out test split may be scored.",), **base)
        problems = dataset.validate()
        if evaluator_id != manifest.get("evaluator_id"):
            problems.append("evaluator_id does not match the approved manifest")
        if not callable(predictor) or not callable(evaluator):
            problems.append("predictor and evaluator must be callable")
        if problems:
            return BenchmarkResult(
                status="invalid_dataset", sample_count=0, accuracy=None,
                error_count=None, limitations=tuple(problems), **base)

        by_id = {str(case["id"]): case for case in dataset.cases}
        test_cases = [by_id[item] for item in manifest["splits"]["test"]]
        if not test_cases:
            return BenchmarkResult(
                status="not_run", sample_count=0, accuracy=None, error_count=None,
                limitations=("The approved held-out test split is empty.",), **base)
        if len(test_cases) > self.max_samples:
            return BenchmarkResult(
                status="not_run", sample_count=0, accuracy=None, error_count=None,
                limitations=(f"Test split exceeds the configured {self.max_samples}-sample limit.",),
                **base)

        errors = 0
        for case in test_cases:
            try:
                if evaluator(predictor(case["input"]), case["expected"]) is not True:
                    errors += 1
            except Exception:
                errors += 1
        accuracy = (len(test_cases) - errors) / len(test_cases)
        if not math.isfinite(accuracy):
            return BenchmarkResult(
                status="evaluation_error", sample_count=len(test_cases),
                accuracy=None, error_count=errors,
                limitations=("Evaluator produced a non-finite metric.",), **base)
        return BenchmarkResult(
            status="completed", sample_count=len(test_cases), accuracy=accuracy,
            error_count=errors,
            limitations=("Score applies only to this dataset version and evaluator.",),
            **base)
