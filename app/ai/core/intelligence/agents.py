"""Agent discovery, routing and delegation — one interface over `core/tasks`.

WHAT AN AGENT ALREADY IS HERE
    A Markdown file in `agents/` with a header (name, tools, budget) and
    instructions. `core/tasks/agents.py` parses them, `core/tasks/engine.py` runs
    one in a worker with its own tool set and tool budget, and
    `core/tasks/desktop.py` is the desktop's single attached engine.

    None of that needed rebuilding. What was missing was a way to ask three
    questions without knowing those four modules exist:

        which agents are there?
        which one should take this task?
        run it, and tell me how to stop it

WHY ROUTING IS KEYWORD-BASED AND SAYS SO
    There is no second model call here to pick an agent. A classifier call would
    cost a round trip on the quota pool that already runs dry, to choose between
    three roles whose own descriptions are three sentences long. Scoring the
    task against the profile's name, title, description and instructions is
    instant, auditable and wrong in a way the user can see and fix by editing a
    Markdown file. `why` carries the score breakdown so the choice is never a
    mystery.

GUARDS THAT MATTER
    * Duplicate execution: the same task text delegated twice while the first
      is still queued returns the existing id rather than starting a second
      copy. Two copies of a research task is not twice the research, it is
      twice the quota.
    * Recursion: delegation records its ancestry, so an agent that somehow
      delegates back to itself is refused instead of running until the budget
      ends.
    * Cancellation: `cancel()` goes through the engine, which is the only thing
      that can stop a round already in flight.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field

# How deep a chain of agents may go. Two is enough for "researcher → writer" and
# small enough that a mistake costs seconds rather than a budget.
MAX_DEPTH = 2

_STOPWORDS = frozenset("""
a an the and or of for to in on with without by from is are be do does did this
that these those it its as at into over under then than so if not no you your
""".split())


@dataclass
class AgentInfo:
    name: str
    title: str = ""
    description: str = ""
    tools: list[str] = field(default_factory=list)
    minutes: int = 10
    rounds: int = 40
    mode: str = ""
    file: str = ""

    def as_dict(self) -> dict:
        return dict(name=self.name, title=self.title, description=self.description,
                    tools=list(self.tools), minutes=self.minutes,
                    rounds=self.rounds, mode=self.mode, file=self.file)


@dataclass
class Delegation:
    """A started (or refused) agent task."""

    ok: bool
    task_id: str = ""
    agent: str = ""
    reason: str = ""
    depth: int = 0

    def as_dict(self) -> dict:
        return dict(ok=self.ok, task_id=self.task_id, agent=self.agent,
                    reason=self.reason, depth=self.depth)


class AgentRegistry:
    """The agent profiles on this install, and the guard rails around running one."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._profiles: dict[str, AgentInfo] = {}
        self._loaded = False
        self._running: dict[str, str] = {}        # fingerprint -> task id
        self._ancestry: dict[str, list[str]] = {}  # task id -> chain of agent names

    # ── inventory ────────────────────────────────────────────────────────────
    def all(self, *, refresh: bool = False) -> list[AgentInfo]:
        with self._lock:
            if not self._loaded or refresh:
                self._load()
            return list(self._profiles.values())

    def get(self, name: str) -> AgentInfo | None:
        with self._lock:
            if not self._loaded:
                self._load()
            return self._profiles.get((name or "").lower())

    def register(self, info: AgentInfo) -> None:
        """Add or replace one profile without touching the Markdown files."""
        with self._lock:
            self._profiles[info.name.lower()] = info
            self._loaded = True

    def _load(self) -> None:
        self._loaded = True
        self._profiles = {}
        try:
            from app.ai.core.tasks.agents import load
            from app.ai.core.tasks.desktop import agents_dir
            profiles = load([agents_dir()], log=lambda *_a, **_k: None)
        except Exception:                            # noqa: BLE001
            return
        for name, prof in profiles.items():
            self._profiles[name] = AgentInfo(
                name=prof.name, title=prof.title, description=prof.description,
                tools=list(prof.tools), minutes=prof.minutes,
                rounds=prof.rounds, mode=prof.mode, file=prof.file)

    # ── routing ──────────────────────────────────────────────────────────────
    def choose(self, task: str, *, prefer: str = "") -> tuple[AgentInfo | None, str]:
        """The best agent for a task, and why. Never raises, never calls a model."""
        agents = self.all()
        if not agents:
            return None, "no agent profiles are installed"
        if prefer:
            hit = self.get(prefer)
            if hit:
                return hit, f"{prefer} was requested by name"
            return None, f"there is no agent called {prefer!r}"

        words = _words(task)
        if not words:
            general = self.get("general") or agents[0]
            return general, "the task has no words to match on; using the general agent"

        scored: list[tuple[float, AgentInfo, list[str]]] = []
        for agent in agents:
            hay = _words(" ".join((agent.name, agent.title, agent.description,
                                   " ".join(agent.tools), agent.mode)))
            hits = sorted(words & hay)
            if not hits:
                scored.append((0.0, agent, []))
                continue
            # The name outweighs everything, and a task word that is a stem of
            # the name counts as the name: "research" must reach `researcher`
            # even though both profiles mention research in their description.
            # `mode` is the profile's own statement of what it is for, so a
            # match there is the next strongest signal.
            name_words = _words(agent.name)
            mode_words = _words(agent.mode)
            score = 0.0
            for word in hits:
                if word in name_words:
                    score += 3.0
                elif any(len(word) >= 5 and other.startswith(word)
                         for other in name_words):
                    score += 2.5
                elif word in mode_words:
                    score += 2.0
                else:
                    score += 1.0
            score /= 1.0 + len(hay) / 40.0        # long descriptions do not win by length
            scored.append((score, agent, hits))

        scored.sort(key=lambda row: (-row[0], row[1].name))
        best_score, best, hits = scored[0]
        if best_score <= 0.0:
            general = self.get("general") or best
            return general, "nothing in the task matched a specialised agent"
        return best, f"matched {', '.join(hits)} → {best.name}"

    # ── delegation ───────────────────────────────────────────────────────────
    def delegate(self, task: str, *, agent: str = "", player=None,
                 minutes: int | None = None, rounds: int | None = None,
                 deliver: str = "voice", depth: int = 0,
                 parent: str = "", dedupe: bool = True) -> Delegation:
        """Start one agent task on the desktop engine.

        Returns at once — the engine runs it in its own worker and reports
        through `player` when it is done, exactly as `background_tasks` already
        does. That is why this returns an id rather than a result.
        """
        task = (task or "").strip()
        if not task:
            return Delegation(False, reason="the task is empty")

        if depth > MAX_DEPTH:
            return Delegation(False, reason=f"delegation is deeper than {MAX_DEPTH} levels")

        chosen, why = self.choose(task, prefer=agent)
        if chosen is None:
            return Delegation(False, reason=why)

        if parent:
            chain = self._ancestry.get(parent, [])
            if chosen.name in chain:
                return Delegation(
                    False, agent=chosen.name, depth=depth,
                    reason=f"{chosen.name} is already working on this chain "
                           f"({' → '.join([*chain, chosen.name])})")

        fingerprint = f"{chosen.name}|{(minutes or chosen.minutes)}|{_norm(task)}"
        with self._lock:
            existing = self._running.get(fingerprint)
        if existing and dedupe:
            try:
                from app.ai.core.tasks.desktop import ensure
                found = ensure(player).get(existing)
                if found and found.get("status") in ("queued", "scheduled", "running"):
                    return Delegation(True, existing, chosen.name,
                                      f"already running as {existing}", depth)
            except Exception:                        # noqa: BLE001
                pass

        try:
            from app.ai.core.tasks.desktop import ensure
            engine = ensure(player)
            doc = engine.start(task, agent=chosen.name,
                               minutes=minutes or chosen.minutes,
                               rounds=rounds or chosen.rounds,
                               deliver=deliver, origin="intelligence")
        except Exception as e:                       # noqa: BLE001
            return Delegation(False, agent=chosen.name, depth=depth,
                              reason=f"{type(e).__name__}: {e}")

        tid = str(doc.get("id") or "")
        with self._lock:
            if tid:
                self._running[fingerprint] = tid
                self._ancestry[tid] = [*self._ancestry.get(parent, []), chosen.name]
        return Delegation(True, tid, chosen.name, why, depth)

    def cancel(self, task_id: str, *, finish: bool = False, player=None) -> bool:
        try:
            from app.ai.core.tasks.desktop import ensure
            ok = bool(ensure(player).cancel(task_id, finish=finish))
        except Exception:                            # noqa: BLE001
            return False
        if ok:
            with self._lock:
                for key, value in list(self._running.items()):
                    if value == task_id:
                        del self._running[key]
        return ok

    def get_task(self, task_id: str, player=None) -> dict | None:
        try:
            from app.ai.core.tasks.desktop import ensure
            return ensure(player).get(task_id)
        except Exception:                            # noqa: BLE001
            return None

    def list_tasks(self, limit: int = 20, player=None) -> list[dict]:
        try:
            from app.ai.core.tasks.desktop import ensure
            return ensure(player).list(limit)
        except Exception:                            # noqa: BLE001
            return []


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) > 2 and w not in _STOPWORDS}


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


agents = AgentRegistry()
