"""Read-only local index over records from the unified memory bridge.

Matching is lexical. Duplicate and conflict reports preserve record references
and never change either underlying store.
"""
from __future__ import annotations

import math
import time
import unicodedata
from collections import defaultdict


def _normal(value) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def _tokens(value) -> set[str]:
    text = _normal(value)
    chars = (char if char.isalnum() or unicodedata.category(char).startswith("M") else " "
             for char in text)
    return set("".join(chars).split())


def _ref(row: dict) -> str:
    return str(row.get("record_id") or f"{row.get('category', '')}/{row.get('key', '')}")


def _expired(row: dict, now: float) -> bool:
    expires = row.get("expires_at")
    if expires is None or expires == "":
        return False
    try:
        value = float(expires)
        return not math.isfinite(value) or value <= now
    except (TypeError, ValueError, OverflowError):
        return True


class KnowledgeIndex:
    """Snapshot view. Rebuild after memory changes to see new records."""

    def __init__(self, records: list[dict], *, now: float | None = None):
        self.now = time.time() if now is None else now
        self.records = [dict(row) for row in records if isinstance(row, dict)
                        and row.get("key") and row.get("value")]

    def search(self, query: str, *, limit: int = 8) -> list[dict]:
        """Find local records with provenance, grouping identical values."""
        words = _tokens(query)
        if not words:
            return []
        ranked = []
        for row in self.records:
            if _expired(row, self.now) or row.get("conflict_status") == "conflict_detected":
                continue
            key, value, category = (_tokens(row.get(field)) for field in ("key", "value", "category"))
            score = 3 * len(words & key) + 2 * len(words & value) + len(words & category)
            if score:
                ranked.append((score, row))
        ranked.sort(key=lambda item: (-item[0], item[1].get("verified") is not True, _ref(item[1])))
        grouped = {}
        for score, row in ranked:
            value = _normal(row["value"])
            if value in grouped:
                grouped[value]["related_refs"].append(_ref(row))
            else:
                grouped[value] = {"record": dict(row), "score": score, "related_refs": []}
        return list(grouped.values())[:max(1, min(100, int(limit)))]

    def audit(self) -> dict:
        """Report exact duplicates and conflicting keys for local review."""
        values, keys = defaultdict(list), defaultdict(list)
        declared = []
        for row in self.records:
            ref = _ref(row)
            values[_normal(row["value"])].append(ref)
            keys[(_normal(row.get("category")), _normal(row.get("key")))].append(row)
            if row.get("conflict_status") == "conflict_detected":
                declared.append({"ref": ref, "conflicts_with": list(row.get("conflicts_with") or [])})
        conflicts = [[_ref(row) for row in group] for group in keys.values()
                     if len({_normal(row["value"]) for row in group}) > 1]
        return {"record_count": len(self.records),
                "expired_count": sum(_expired(row, self.now) for row in self.records),
                "duplicate_groups": [refs for refs in values.values() if len(refs) > 1],
                "key_conflicts": conflicts, "declared_conflicts": declared}
