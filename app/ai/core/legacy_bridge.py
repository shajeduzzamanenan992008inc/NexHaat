"""Bridge from NexHaat's AI core to the legacy desktop AI modules in this folder.

The legacy modules under ``app/ai/core`` were written for a separate desktop
assistant ("OMEGA NEXUS PRIME"). Most of them need desktop libraries (PyQt6,
numpy, screen capture, audio, ...) or the legacy ``core.*`` package root, so they
cannot run inside the Flask marketplace process.

This bridge:

* scans those modules without importing them and reports honest availability;
* loads a small allowlist of pure, read-only reasoning modules directly from
  their files (bypassing the legacy package ``__init__``);
* exposes bounded, validated capability calls that the NexHaat AI tools can use.

No legacy module is imported at import time. No module is imported unless a
capability is actually called and its declared dependencies are present.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
import threading
from functools import lru_cache
from pathlib import Path

_CORE_DIR = Path(__file__).resolve().parent
_MAX_RECORDS = 200
_MAX_QUERY_CHARS = 200

# Files that belong to NexHaat's own AI core, not to the legacy desktop project.
_NEXHAAT_CORE_FILES = frozenset(
    {
        "__init__.py",
        "context.py",
        "credit_guard.py",
        "guardrails.py",
        "hybrid.py",
        "intents.py",
        "legacy_bridge.py",
        "logging.py",
        "memory.py",
        "orchestrator.py",
        "permissions.py",
        "prompts.py",
        "provider.py",
        "router.py",
        "tools.py",
    }
)

# Legacy absolute imports that only work when ``app/ai/core`` is the package root.
_LEGACY_INTERNAL_ROOTS = frozenset(
    {"core", "actions", "memory", "providers", "agent", "smart_home", "omega_connect"}
)

# module id -> (relative file, callable factory label, description)
_CONNECTED_MODULES = {
    "intelligence.planning": "intelligence/planning.py",
    "intelligence.reasoning": "intelligence/reasoning.py",
    "intelligence.quantitative": "intelligence/quantitative.py",
    "intelligence.knowledge_index": "intelligence/knowledge_index.py",
}

_CAPABILITY_SCHEMAS = {
    "plan_tasks": {
        "module": "intelligence.planning",
        "description": (
            "Order a bounded task list with dependencies and report which tasks are ready, "
            "waiting, or blocked based on caller-supplied progress."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tasks": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 256,
                    "items": {"type": "object"},
                },
                "progress": {"type": "object"},
            },
            "required": ["tasks"],
            "additionalProperties": False,
        },
    },
    "infer_hypotheses": {
        "module": "intelligence.reasoning",
        "description": (
            "Evaluate bounded propositional hypotheses from supplied evidence and rules, "
            "with explicit evidence provenance."
        ),
        "parameters": {
            "type": "object",
            "properties": {"problem": {"type": "object"}},
            "required": ["problem"],
            "additionalProperties": False,
        },
    },
    "solve_quantitative": {
        "module": "intelligence.quantitative",
        "description": (
            "Solve a structured quantity problem with add/subtract/multiply/divide/min/max "
            "steps and return a verified arithmetic certificate."
        ),
        "parameters": {
            "type": "object",
            "properties": {"problem": {"type": "object"}},
            "required": ["problem"],
            "additionalProperties": False,
        },
    },
    "verify_quantitative": {
        "module": "intelligence.quantitative",
        "description": "Verify a structured quantitative problem, its certificate, and constraints.",
        "parameters": {
            "type": "object",
            "properties": {
                "problem": {"type": "object"},
                "certificate": {"type": "array", "maxItems": 128, "items": {"type": "object"}},
                "value": {"type": "string", "maxLength": 320},
            },
            "required": ["problem", "certificate", "value"],
            "additionalProperties": False,
        },
    },
    "search_knowledge_index": {
        "module": "intelligence.knowledge_index",
        "description": "Lexically search a caller-supplied read-only record snapshot with provenance.",
        "parameters": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "maxItems": _MAX_RECORDS, "items": {"type": "object"}},
                "query": {"type": "string", "minLength": 1, "maxLength": _MAX_QUERY_CHARS},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["records", "query"],
            "additionalProperties": False,
        },
    },
    "audit_knowledge_index": {
        "module": "intelligence.knowledge_index",
        "description": "Report duplicates, expired rows, and key conflicts in a record snapshot.",
        "parameters": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "maxItems": _MAX_RECORDS, "items": {"type": "object"}},
            },
            "required": ["records"],
            "additionalProperties": False,
        },
    },
}

_CATALOG_CAPABILITIES = [
    {
        "name": name,
        "module": spec["module"],
        "description": spec["description"],
        "read_only": True,
    }
    for name, spec in _CAPABILITY_SCHEMAS.items()
]

_module_lock = threading.Lock()
_module_cache: dict[str, object] = {}


def _module_file(module_id: str) -> Path:
    return _CORE_DIR / _CONNECTED_MODULES[module_id]


def _load_module(module_id: str):
    """Load one allowlisted pure module straight from its file, bypassing package __init__."""
    with _module_lock:
        cached = _module_cache.get(module_id)
        if cached is not None:
            return cached
        if module_id not in _CONNECTED_MODULES:
            raise ValueError("Capability module is not allowlisted.")
        path = _module_file(module_id)
        if not path.is_file():
            raise FileNotFoundError(f"Legacy module file is unavailable: {module_id}")
        safe_name = "nexhaat_legacy_" + module_id.replace(".", "_")
        spec = importlib.util.spec_from_file_location(safe_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Legacy module could not be loaded: {module_id}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[safe_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(safe_name, None)
            raise
        _module_cache[module_id] = module
        return module


def _as_dict(value, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object.")
    return value


def _records(payload: dict) -> list[dict]:
    records = payload.get("records")
    if not isinstance(records, list) or len(records) > _MAX_RECORDS:
        raise ValueError(f"records must be a list of at most {_MAX_RECORDS} objects.")
    if any(not isinstance(item, dict) for item in records):
        raise ValueError("Every record must be an object.")
    return records


def _knowledge_index(payload: dict):
    module = _load_module("intelligence.knowledge_index")
    return module.KnowledgeIndex(_records(payload))


def _capability_plan_tasks(payload: dict) -> dict:
    tasks = payload.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("tasks must be a list.")
    progress = payload.get("progress")
    if progress is not None and not isinstance(progress, dict):
        raise ValueError("progress must be an object.")
    module = _load_module("intelligence.planning")
    return module.plan(tasks, progress)


def _capability_infer(payload: dict) -> dict:
    module = _load_module("intelligence.reasoning")
    return module.infer(_as_dict(payload.get("problem"), "problem"))


def _capability_solve(payload: dict) -> dict:
    module = _load_module("intelligence.quantitative")
    return module.solve(_as_dict(payload.get("problem"), "problem"))


def _capability_verify(payload: dict) -> dict:
    certificate = payload.get("certificate")
    if not isinstance(certificate, list):
        raise ValueError("certificate must be a list.")
    module = _load_module("intelligence.quantitative")
    return module.verify(
        _as_dict(payload.get("problem"), "problem"),
        certificate,
        payload.get("value"),
    )


def _capability_search_index(payload: dict) -> dict:
    query = payload.get("query")
    if not isinstance(query, str) or not query.strip() or len(query) > _MAX_QUERY_CHARS:
        raise ValueError(f"query must be a non-empty string of at most {_MAX_QUERY_CHARS} characters.")
    limit = payload.get("limit", 8)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit must be an integer between 1 and 20.")
    index = _knowledge_index(payload)
    return {"query": query, "results": index.search(query, limit=limit), "audit": index.audit()}


def _capability_audit_index(payload: dict) -> dict:
    return _knowledge_index(payload).audit()


_CAPABILITY_HANDLERS = {
    "plan_tasks": _capability_plan_tasks,
    "infer_hypotheses": _capability_infer,
    "solve_quantitative": _capability_solve,
    "verify_quantitative": _capability_verify,
    "search_knowledge_index": _capability_search_index,
    "audit_knowledge_index": _capability_audit_index,
}


def capability_catalog() -> dict:
    """Report which legacy capabilities are connected and usable right now."""
    connected = []
    for name, spec in _CAPABILITY_SCHEMAS.items():
        module_id = spec["module"]
        path = _module_file(module_id)
        available = path.is_file()
        connected.append(
            {
                "name": name,
                "module": module_id,
                "description": spec["description"],
                "read_only": True,
                "status": "available" if available else "unavailable",
                "reason": None if available else "Legacy module file is missing.",
            }
        )
    return {
        "connected_capabilities": connected,
        "connected_modules": sorted(_CONNECTED_MODULES),
        "note": (
            "Connected capabilities are pure, read-only reasoning modules loaded on demand from "
            "app/ai/core. Other legacy desktop modules are catalogued in the legacy_modules report "
            "and stay unavailable until their desktop libraries and package root are provided."
        ),
    }


def run_capability(name: str, payload=None) -> dict:
    """Validate and run one allowlisted legacy capability. Never raises."""
    handler = _CAPABILITY_HANDLERS.get(str(name or ""))
    if handler is None:
        return {
            "ok": False,
            "code": "UNKNOWN_CAPABILITY",
            "capability": str(name or "")[:64],
            "error": "This legacy AI capability is not available.",
        }
    data = payload if payload is None else payload
    if not isinstance(data, dict):
        return {
            "ok": False,
            "code": "INVALID_INPUT",
            "capability": name,
            "error": "Capability input must be an object.",
        }
    if len(json.dumps(data, ensure_ascii=False, default=str)) > 16000:
        return {
            "ok": False,
            "code": "INVALID_INPUT",
            "capability": name,
            "error": "Capability input is too large.",
        }
    try:
        result = handler(data)
    except FileNotFoundError:
        return {
            "ok": False,
            "code": "UNAVAILABLE",
            "capability": name,
            "error": "The legacy module for this capability is not present.",
        }
    except ImportError:
        return {
            "ok": False,
            "code": "UNAVAILABLE",
            "capability": name,
            "error": "The legacy module dependency is not installed.",
        }
    except (TypeError, ValueError) as error:
        return {
            "ok": False,
            "code": "INVALID_INPUT",
            "capability": name,
            "error": str(error)[:300],
        }
    except Exception:
        return {
            "ok": False,
            "code": "FAILED",
            "capability": name,
            "error": "The legacy capability failed to complete.",
        }
    return {
        "ok": True,
        "capability": name,
        "module": _CAPABILITY_SCHEMAS[name]["module"],
        "result": result,
    }


def _legacy_module_paths() -> list[Path]:
    if not _CORE_DIR.is_dir():
        return []
    paths = []
    for path in sorted(_CORE_DIR.rglob("*.py")):
        relative = path.relative_to(_CORE_DIR).as_posix()
        if relative in _NEXHAAT_CORE_FILES:
            continue
        paths.append(path)
    return paths


def _local_module_names() -> tuple[set[str], set[str]]:
    names: set[str] = set()
    packages: set[str] = set()
    for path in _CORE_DIR.iterdir():
        if path.is_dir() and (path / "__init__.py").is_file():
            packages.add(path.name)
        elif path.suffix == ".py":
            names.add(path.stem)
    return names, packages


def _available_modules() -> set[str]:
    names, packages = _local_module_names()
    names |= packages | set(_LEGACY_INTERNAL_ROOTS)
    return names


def _scan_imports(path: Path) -> tuple[set[str], set[str]]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return {"<unreadable>"}, set()
    internal: set[str] = set()
    third_party: set[str] = set()
    available = _available_modules()
    stdlib = sys.stdlib_module_names
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module.split(".")[0] in _LEGACY_INTERNAL_ROOTS:
                internal.add(node.module.split(".")[0])
                continue
            names = [node.module]
        for full_name in names:
            top = full_name.split(".")[0]
            if top in available or top in stdlib:
                continue
            try:
                found = importlib.util.find_spec(top) is not None
            except (ImportError, ValueError):
                found = False
            if not found:
                third_party.add(top)
    return internal, third_party


@lru_cache(maxsize=1)
def legacy_module_catalog() -> dict:
    """Static, no-import report of the legacy desktop AI modules in this folder."""
    modules = []
    counts = {"connected": 0, "available": 0, "unavailable": 0}
    connected_files = set(_CONNECTED_MODULES.values())
    for path in _legacy_module_paths():
        relative = path.relative_to(_CORE_DIR).as_posix()
        if relative.endswith("__init__.py"):
            continue
        module_id = relative[:-3].replace("/", ".")
        internal, third_party = _scan_imports(path)
        missing = []
        if internal:
            missing.append("legacy package root: " + ", ".join(sorted(internal)))
        if third_party:
            missing.append("missing libraries: " + ", ".join(sorted(third_party)))
        if not path.is_file():
            status, reason = "unavailable", "File missing."
        elif internal or third_party:
            status, reason = "unavailable", "; ".join(missing)
        elif relative in connected_files:
            status, reason = "connected", None
        else:
            status, reason = "available", "Pure Python module; not exposed as an AI tool."
        counts[status] = counts.get(status, 0) + 1
        modules.append(
            {
                "module": module_id,
                "status": status,
                "reason": reason,
                "missing": sorted(internal | third_party),
            }
        )
    return {
        "total_modules": len(modules),
        "counts": counts,
        "connected_modules": sorted(_CONNECTED_MODULES),
        "modules": modules,
    }


def legacy_ai_summary() -> dict:
    catalog = legacy_module_catalog()
    capabilities = capability_catalog()
    return {
        "legacy_modules_total": catalog["total_modules"],
        "legacy_module_status_counts": catalog["counts"],
        "connected_capabilities": [item["name"] for item in capabilities["connected_capabilities"]],
        "connected_modules": catalog["connected_modules"],
    }
