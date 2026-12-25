"""Dependency planning for structured research and engineering tasks.

This module calculates scheduling readiness. Execution remains with the
existing task engine and result verification is supplied by its caller.
"""
from __future__ import annotations

MAX_TASKS = 256
STATES = {"pending", "running", "done", "failed", "cancelled"}


def plan(tasks: list[dict], progress: dict | None = None) -> dict:
    """Order tasks and identify those whose prerequisites have been verified."""
    try:
        if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
            raise ValueError(f"tasks must contain 1–{MAX_TASKS} entries.")
        nodes = {}
        for task in tasks:
            if not isinstance(task, dict):
                raise ValueError("Each task must be an object.")
            name, description, deps = task.get("id"), task.get("description"), task.get("depends_on", [])
            if not isinstance(name, str) or not name.strip() or len(name) > 160 or name in nodes:
                raise ValueError("Task ids must be unique nonempty strings of at most 160 characters.")
            if not isinstance(description, str) or not description.strip():
                raise ValueError(f"Task {name} requires a description.")
            if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps) or len(set(deps)) != len(deps):
                raise ValueError(f"Invalid dependencies for {name}.")
            nodes[name] = {"description": description, "depends_on": deps}
        for name, node in nodes.items():
            if any(dep not in nodes for dep in node["depends_on"]):
                raise ValueError(f"Unknown dependency for {name}.")
        remaining, layers, ordered = set(nodes), [], set()
        while remaining:
            layer = [name for name in nodes if name in remaining and
                     all(dep in ordered for dep in nodes[name]["depends_on"])]
            if not layer:
                raise ValueError("Task dependencies contain a cycle.")
            layers.append(layer)
            ordered.update(layer)
            remaining.difference_update(layer)

        if progress is None:
            progress = {}
        if not isinstance(progress, dict) or any(name not in nodes for name in progress):
            raise ValueError("Progress must refer to known tasks.")
        status = {}
        for name in nodes:
            item = progress.get(name, {"state": "pending"})
            if not isinstance(item, dict) or item.get("state") not in STATES:
                raise ValueError(f"Invalid progress for {name}.")
            state = item["state"]
            if state == "done" and item.get("verified") is not True:
                state = "unverified"
            status[name] = state
        for name, node in nodes.items():
            if status[name] in {"running", "done", "unverified"} and any(
                status[dep] != "done" for dep in node["depends_on"]
            ):
                raise ValueError(f"Task {name} started before its prerequisites were verified.")
        ready, waiting, blocked = [], {}, {}
        for name in (name for layer in layers for name in layer):
            node = nodes[name]
            if status[name] != "pending":
                continue
            missing = [dep for dep in node["depends_on"] if status[dep] != "done"]
            if not missing:
                ready.append(name)
            elif any(status[dep] in {"failed", "cancelled", "unverified"} or dep in blocked for dep in missing):
                blocked[name] = missing
            else:
                waiting[name] = missing
        return {"ok": True, "layers": layers, "states": status, "ready": ready,
                "waiting": waiting, "blocked": blocked}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "status": "invalid", "error": str(exc)}
