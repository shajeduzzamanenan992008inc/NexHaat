"""Conversation context and memory — scoped, shared, and never over-shared.

TWO DIFFERENT THINGS, KEPT APART ON PURPOSE
    Context is what was said in this conversation. It is short-lived, it grows
    a turn at a time, and losing it costs a repetition. Memory is what the user
    told the assistant to keep. It is long-lived, it is written to disk, and
    losing it costs trust.

    They are handled by the same subsystem in this file because they are asked
    for together ("what do you know that is relevant here"), but they are not
    merged: context is dropped at the end of a session, memory survives it, and
    only memory is ever written back.

THE SCOPE RULE
    Every context has a key. Two keys never see each other's turns. The desktop
    uses one key for its conversation; the phone dashboard uses one per device;
    a background agent gets a child scope whose turns are its own. This is the
    isolation the prompt asked for, and it is enforced by the only structure
    that holds turns — there is no global list to leak through.

THE PRIVACY RULE
    A scope can be marked `local_only`. When it is, `export_for()` refuses to
    hand its turns to a cloud provider, and the refusal is returned rather than
    silently obeyed by dropping the turns — a caller that loses context should
    know it did.
"""
from __future__ import annotations

import threading
import time
import hashlib
import re
from dataclasses import dataclass, field

# Cloud vs local. Only two values on purpose: a third would have to be
# interpreted by every provider, and none of them can.
PRIVACY_CLOUD = "cloud"
PRIVACY_LOCAL = "local_only"

# A conversation longer than this is trimmed from the oldest end. The numbers
# come from what a Live session actually carries comfortably: about forty turns
# and roughly a page of text per turn.
MAX_TURNS = 60
MAX_CHARS = 48_000


@dataclass
class Turn:
    role: str                     # user | model | tool
    text: str
    at: float = field(default_factory=time.time)
    name: str = ""                # tool name, when role == "tool"
    meta: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        out = dict(role=self.role, text=self.text, at=self.at)
        if self.name:
            out["name"] = self.name
        if self.meta:
            out["meta"] = dict(self.meta)
        return out


class ContextSession:
    """One scope's conversation. Thread-safe; every mutation is a short lock."""

    def __init__(self, key: str, *, user: str = "", privacy: str = PRIVACY_CLOUD,
                 parent: str = "") -> None:
        self.key = key
        self.user = user
        self.privacy = privacy
        self.parent = parent
        self.created = time.time()
        self._turns: list[Turn] = []
        self._lock = threading.Lock()
        self._chars = 0

    # ── writing ──────────────────────────────────────────────────────────────
    def add_user(self, text: str, **meta) -> None:
        self._add(Turn("user", str(text or ""), meta=meta))

    def add_model(self, text: str, **meta) -> None:
        self._add(Turn("model", str(text or ""), meta=meta))

    def add_tool(self, name: str, result: str, **meta) -> None:
        self._add(Turn("tool", str(result or ""), name=str(name or ""), meta=meta))

    def _add(self, turn: Turn) -> None:
        with self._lock:
            self._turns.append(turn)
            self._chars += len(turn.text)
            while (len(self._turns) > MAX_TURNS or self._chars > MAX_CHARS) \
                    and len(self._turns) > 1:
                dropped = self._turns.pop(0)
                self._chars -= len(dropped.text)

    # ── reading ──────────────────────────────────────────────────────────────
    def turns(self, limit: int = 0) -> list[Turn]:
        with self._lock:
            return list(self._turns[-limit:] if limit else self._turns)

    def as_messages(self, limit: int = 0) -> list[dict]:
        """OpenAI-shaped messages, which is the shape every provider speaks."""
        return [{"role": "assistant" if t.role == "model" else t.role,
                 "content": t.text} for t in self.turns(limit)]

    def text(self, limit: int = 0) -> str:
        return "\n".join(f"{t.role}: {t.text}" for t in self.turns(limit))

    def last_user(self) -> str:
        with self._lock:
            for turn in reversed(self._turns):
                if turn.role == "user":
                    return turn.text
        return ""

    def clear(self) -> None:
        with self._lock:
            self._turns.clear()
            self._chars = 0

    def snapshot(self) -> dict:
        with self._lock:
            return dict(key=self.key, user=self.user, privacy=self.privacy,
                        parent=self.parent, turns=len(self._turns),
                        chars=self._chars, created=self.created,
                        last=self._turns[-1].as_dict() if self._turns else None)

    # ── the boundary ─────────────────────────────────────────────────────────
    def export_for(self, target: str, limit: int = 0) -> tuple[list[dict], str]:
        """Messages this scope may send to `target` ("cloud" | "local").

        Returns `(messages, refusal)`. `refusal` is empty when the export is
        allowed, and a sentence when it is not.
        """
        if self.privacy == PRIVACY_LOCAL and target != "local":
            return [], (f"scope {self.key!r} is local-only; its conversation is "
                        f"not sent to {target}")
        return self.as_messages(limit), ""


class UnifiedContextManager:
    """All live scopes, created on first use and isolated by key."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._scopes: dict[str, ContextSession] = {}

    def scope(self, key: str, *, user: str = "", privacy: str = PRIVACY_CLOUD,
              parent: str = "") -> ContextSession:
        key = (key or "main").strip() or "main"
        with self._lock:
            scope = self._scopes.get(key)
            if scope is None:
                scope = ContextSession(key, user=user, privacy=privacy, parent=parent)
                self._scopes[key] = scope
            else:
                # A later caller may know more than the creator did, and the
                # stricter privacy value wins: it is never safe to relax this.
                if user and not scope.user:
                    scope.user = user
                if privacy == PRIVACY_LOCAL:
                    scope.privacy = PRIVACY_LOCAL
            return scope

    def child(self, parent_key: str, suffix: str, *,
              privacy: str = "") -> ContextSession:
        """A scope that inherits its parent's privacy but shares no turns."""
        parent = self.scope(parent_key)
        return self.scope(f"{parent.key}/{suffix}",
                          user=parent.user,
                          privacy=privacy or parent.privacy,
                          parent=parent.key)

    def drop(self, key: str) -> bool:
        with self._lock:
            return self._scopes.pop(key, None) is not None

    def keys(self) -> list[str]:
        with self._lock:
            return list(self._scopes)

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [s.snapshot() for s in self._scopes.values()]


# ─────────────────────────────────────────────────────────────────────────────
#  Memory
# ─────────────────────────────────────────────────────────────────────────────
class UnifiedMemoryBridge:
    """The application memory interface over current and legacy stores.

    New facts go to the provenance-aware JSON store. Existing SQLite Cortex
    records remain intact and are available through the same recall/list/delete
    interface; this avoids a destructive one-shot migration of user data.
    """

    def backup_to(self, destination) -> dict:
        """Create an explicit local snapshot of the current memory stores."""
        try:
            from app.ai.core.intelligence.memory_backup import create_backup
            from app.ai.core.memory_cortex import MemoryCortex
            from app.ai.core.user_paths import get_user_data_dir
            from memory import memory_manager

            legacy = (MemoryCortex._instance.db_path if MemoryCortex._instance is not None else
                      get_user_data_dir() / "config" / "memory_cortex.db")
            return create_backup(memory_manager.MEMORY_PATH, legacy, destination,
                                 json_lock=memory_manager._lock)
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def recover_to(self, backup, destination) -> dict:
        """Recover a snapshot into a new directory for inspection."""
        from app.ai.core.intelligence.memory_backup import recover_backup
        return recover_backup(backup, destination)

    def local_knowledge_index(self):
        """Build a read-only local view for explicit search and review."""
        from app.ai.core.intelligence.knowledge_index import KnowledgeIndex
        return KnowledgeIndex(self.all_entries())

    def recall(self, query: str, *, limit: int = 8, target: str = "cloud") -> str:
        """The memory entries relevant to `query`, as prompt text.

        `target` gates the call: memory marked local-only is not retrieved for a
        cloud model. Retrieval itself is a local file read, so the gate is
        about where the returned text is about to go.
        """
        if target != "local" and self._local_only():
            return ""
        sensitive = {"network", "credential", "credentials", "password",
                     "passwords", "secret", "secrets", "api_key", "api_keys"}
        try:
            from memory.memory_manager import search_memory
            current = search_memory(query or "", limit=max(1, int(limit)),
                                    exclude_categories=sensitive) or ""
        except Exception:                            # noqa: BLE001
            current = ""
        legacy_rows = []
        try:
            from app.ai.core.memory_cortex import MemoryCortex
            legacy_rows = MemoryCortex.get_instance().recall(
                query or "", top_k=max(1, int(limit)), min_score=0.15)
        except Exception:                            # noqa: BLE001
            legacy_rows = []

        lines = [current.strip()] if current.strip() else []
        seen = {" ".join(current.lower().split())} if current.strip() else set()
        allowed_legacy = []
        for row in legacy_rows:
            category = str(row.get("category") or "").lower()
            content = str(row.get("content") or "").strip()
            if (category in sensitive or re.search(
                    r"\b(password|passphrase|api[ _-]?key|access[ _-]?token|secret|credential)\b",
                    content, re.I)):
                continue
            fingerprint = " ".join(content.lower().split())
            if content and fingerprint not in seen:
                seen.add(fingerprint)
                allowed_legacy.append(row)
        if allowed_legacy:
            lines.append("Legacy memory (provenance unclassified):")
            lines.extend(f"- ({row.get('category') or 'unknown'}) {row['content']}"
                         for row in allowed_legacy)
        return "\n".join(lines)[:4000]

    def remember(self, key: str, value: str, category: str = "notes", *,
                 provenance: str = "", confidence: float | None = None,
                 verified: bool = False, source_ref: str = "",
                 expires_at: float | None = None,
                 verification_method: str = "",
                 conflict_status: str = "unassessed",
                 conflicts_with: list[str] | tuple[str, ...] = ()) -> dict:
        """Store one fact, refusing to write a duplicate.

        `update_memory` is idempotent for the same value already — this check
        exists so a caller that asks twice in one turn does not read as "the
        assistant changed its mind", which is what an unconditional write looks
        like in the memory panel.
        """
        key, value = str(key or "").strip(), str(value or "").strip()
        if not key or not value:
            return dict(ok=False, reason="key and value are both required")
        try:
            from memory.memory_manager import load_memory, remember, update_memory
            current = (load_memory().get(category) or {})
            old = current.get(key, "")
            old_value = str(old.get("value", "") if isinstance(old, dict) else old).strip()
            if old_value == value and not any((provenance, confidence is not None,
                                               verified, source_ref, expires_at is not None,
                                               verification_method, conflicts_with,
                                               conflict_status != "unassessed")):
                return dict(ok=True, changed=False, reason="already stored")
            if (provenance or confidence is not None or verified or source_ref
                    or expires_at is not None or verification_method or conflicts_with
                    or conflict_status != "unassessed"):
                if provenance not in {"verified", "user_provided", "external_source",
                                      "model_inference", "hypothesis", "unverified"}:
                    provenance = "unverified"
                if conflict_status not in {"unassessed", "conflict_detected", "resolved"}:
                    conflict_status = "unassessed"
                metadata = {"provenance": provenance,
                            "verified": bool(verified and provenance == "verified"
                                             and str(verification_method or "").strip()),
                            "source_ref": str(source_ref or "")[:1000]}
                if confidence is not None:
                    metadata["confidence"] = max(0.0, min(1.0, float(confidence)))
                if expires_at is not None:
                    metadata["expires_at"] = float(expires_at)
                if verification_method:
                    metadata["verification_method"] = str(verification_method)[:160]
                metadata["conflict_status"] = conflict_status
                metadata["conflicts_with"] = [str(ref)[:160] for ref in
                                               list(conflicts_with)[:20] if str(ref).strip()]
                updated = update_memory({category: {key: {"value": value, **metadata}}})
                entry = (updated.get(category) or {}).get(key, {}) if isinstance(updated, dict) else {}
                result = f"Remembered: {category}/{key}"
                return dict(ok=True, changed=True, result=result,
                            version=entry.get("version"), record_id=entry.get("record_id"),
                            supersedes=entry.get("supersedes"),
                            conflict_status=entry.get("conflict_status", "unassessed"))
            else:
                result = remember(key, value, category=category)
            return dict(ok=True, changed=True, result=result)
        except Exception as e:                       # noqa: BLE001
            return dict(ok=False, reason=f"{type(e).__name__}: {e}")

    def prompt_context(self, query: str = "", *, target: str = "cloud") -> str:
        """Return a compact shared memory block after applying privacy filters."""
        if target != "local" and self._local_only():
            return ""
        blocks = []
        try:
            from memory.memory_manager import format_memory_for_prompt, load_memory
            block = format_memory_for_prompt(load_memory()).strip()
            if block:
                blocks.append(block)
        except Exception:                            # noqa: BLE001
            pass
        if query:
            legacy = self.recall(query, limit=5, target=target)
            legacy_lines = []
            in_legacy = False
            for line in legacy.splitlines():
                if line.startswith("Legacy memory (provenance unclassified):"):
                    in_legacy = True
                if in_legacy:
                    legacy_lines.append(line)
            if legacy_lines:
                blocks.append("\n".join(legacy_lines))
        return "\n\n".join(blocks)[:4500]

    def forget(self, key: str, category: str = "notes") -> dict:
        try:
            if str(key).startswith("cortex:"):
                from app.ai.core.memory_cortex import MemoryCortex
                raw_id = str(key).split(":", 1)[1]
                try:
                    memory_id = int(raw_id)
                except ValueError:
                    return dict(ok=False, result="Not found: legacy memory id is invalid")
                removed = MemoryCortex.get_instance().forget(memory_id)
                return dict(ok=removed, result=(f"Forgotten: legacy memory {memory_id}"
                                                if removed else "Not found: legacy memory"))
            from memory.memory_manager import forget
            return dict(ok=True, result=forget(key, category=category))
        except Exception as e:                       # noqa: BLE001
            return dict(ok=False, reason=f"{type(e).__name__}: {e}")

    def all_entries(self) -> list[dict]:
        try:
            from memory.memory_manager import all_entries_for_ui
            rows = all_entries_for_ui() or []
        except Exception:                            # noqa: BLE001
            rows = []
        try:
            from app.ai.core.memory_cortex import MemoryCortex
            rows.extend({"category": row.get("category") or "legacy",
                         "key": f"cortex:{row['id']}",
                         "value": row.get("content") or "",
                         "updated": "", "provenance": "legacy_unclassified",
                         "verified": False, "source_ref": "", "confidence": None,
                         "expires_at": None, "verification_method": "",
                         "version": None, "record_id": None, "supersedes": None,
                         "conflict_status": "unassessed", "conflicts_with": []}
                        for row in MemoryCortex.get_instance().all_memories())
        except Exception:                            # noqa: BLE001
            pass
        return rows

    def remember_many(self, updates: dict, *, provenance: str = "unverified",
                      verified: bool = False,
                      verification_method: str = "") -> dict:
        """Write extracted facts through the shared store with explicit origin."""
        allowed = {"verified", "user_provided", "external_source", "model_inference",
                   "hypothesis", "unverified"}
        if provenance not in allowed:
            provenance = "unverified"

        def annotate(value):
            if not isinstance(value, dict):
                entry = {"value": value, "provenance": provenance,
                         "verified": bool(verified and provenance == "verified"
                                          and verification_method)}
                if verification_method:
                    entry["verification_method"] = str(verification_method)[:160]
                return entry
            if "value" in value:
                entry = {**value, "provenance": provenance,
                         "verified": bool(verified and provenance == "verified"
                                          and verification_method)}
                if verification_method:
                    entry["verification_method"] = str(verification_method)[:160]
                return entry
            return {key: annotate(item) for key, item in value.items()}

        try:
            from memory.memory_manager import update_memory
            if not isinstance(updates, dict) or not updates:
                return dict(ok=True, changed=False, count=0)
            update_memory({key: annotate(value) for key, value in updates.items()})
            return dict(ok=True, changed=True, count=len(updates), provenance=provenance)
        except Exception as exc:                       # noqa: BLE001
            return dict(ok=False, reason=f"{type(exc).__name__}: {exc}")

    def learn_interaction(self, user_text: str, assistant_text: str = "") -> dict:
        """Extract heuristic memories and persist them through this boundary."""
        try:
            from memory.memory_manager import extract_interaction_facts
            updates = extract_interaction_facts(user_text or "", assistant_text or "")
            if not updates:
                return dict(ok=True, changed=False, count=0, updates={})
            result = self.remember_many(updates, provenance="user_provided", verified=False)
            result["updates"] = updates
            return result
        except Exception as exc:                       # noqa: BLE001
            return dict(ok=False, reason=f"{type(exc).__name__}: {exc}", updates={})

    def harvest_user_facts(self, text: str) -> list[str]:
        """Save explicitly stated facts through the unified, provenance-aware store."""
        try:
            from app.ai.core.memory_cortex import MemoryCortex
            facts = MemoryCortex.extract_facts(text or "")
            harvested = []
            category_map = {"preference": "preferences", "project": "projects",
                            "identity": "identity", "directive": "notes",
                            "hardware": "notes", "network": "notes"}
            for row in facts:
                if str(row.get("category") or "").lower() in {
                        "network", "credential", "credentials", "password", "secret"}:
                    continue
                content = str(row.get("content") or "").strip()
                if not content:
                    continue
                category = category_map.get(row.get("category"), "notes")
                digest = hashlib.sha256(content.lower().encode("utf-8")).hexdigest()[:12]
                key = "fact_" + re.sub(r"[^a-z0-9]+", "_", content.lower()).strip("_")[:36]
                key = f"{key}_{digest}"
                result = self.remember(key, content, category,
                                       provenance="user_provided", verified=False)
                if result.get("ok"):
                    harvested.append(content)
            return harvested
        except Exception:                            # noqa: BLE001
            return []

    def _local_only(self) -> bool:
        """Whether memory has been marked private for this install."""
        try:
            from memory import config_manager
            return bool(config_manager.load_api_keys().get("memory_local_only"))
        except Exception:                            # noqa: BLE001
            return False


contexts = UnifiedContextManager()
memory = UnifiedMemoryBridge()
