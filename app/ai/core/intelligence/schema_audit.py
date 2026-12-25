"""Strict structural checks for capability JSON Schema declarations.

Some existing tool declarations use ``OBJECT`` while newer declarations use
the JSON Schema spelling ``object``.  The audit treats only that spelling as
case-insensitive; it still validates the schema's shape and nested types.
"""
from __future__ import annotations

from typing import Any

_SCHEMA_TYPES = frozenset({"null", "boolean", "object", "array", "number", "integer", "string"})


def schema_problems(schema: Any, *, path: str = "$", require_type: bool = True) -> list[str]:
    """Return structural problems without coercing or mutating the schema."""
    if not isinstance(schema, dict):
        return [f"{path}: schema must be an object"]

    problems: list[str] = []
    raw_type = schema.get("type")
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    if raw_type is None:
        if require_type:
            problems.append(f"{path}.type: required")
        normalized: set[str] = set()
    else:
        if not types or any(not isinstance(item, str) for item in types):
            problems.append(f"{path}.type: must be a known type name or list of type names")
            normalized = set()
        else:
            normalized = {item.lower() for item in types}
            unknown = sorted(normalized - _SCHEMA_TYPES)
            if unknown:
                problems.append(f"{path}.type: unknown type(s): {', '.join(unknown)}")

    if "properties" in schema:
        props = schema["properties"]
        if not isinstance(props, dict):
            problems.append(f"{path}.properties: must be an object")
        else:
            for name, child in props.items():
                if not isinstance(name, str) or not name:
                    problems.append(f"{path}.properties: property names must be non-empty strings")
                    continue
                problems.extend(schema_problems(child, path=f"{path}.properties.{name}", require_type=True))

    if "required" in schema:
        required = schema["required"]
        if not isinstance(required, list) or any(not isinstance(name, str) for name in required):
            problems.append(f"{path}.required: must be a list of strings")
        elif len(required) != len(set(required)):
            problems.append(f"{path}.required: duplicate property names")
        elif isinstance(schema.get("properties", {}), dict):
            undeclared = sorted(set(required) - set(schema.get("properties", {})))
            if undeclared:
                problems.append(f"{path}.required: undeclared properties: {', '.join(undeclared)}")

    for keyword in ("patternProperties", "definitions", "$defs"):
        if keyword in schema:
            mapping = schema[keyword]
            if not isinstance(mapping, dict):
                problems.append(f"{path}.{keyword}: must be an object")
            else:
                for name, child in mapping.items():
                    problems.extend(schema_problems(child, path=f"{path}.{keyword}.{name}", require_type=False))

    if "items" in schema:
        items = schema["items"]
        item_schemas = items if isinstance(items, list) else [items]
        if not item_schemas or any(not isinstance(item, dict) for item in item_schemas):
            problems.append(f"{path}.items: must be a schema object or list of schema objects")
        else:
            for index, child in enumerate(item_schemas):
                problems.extend(schema_problems(child, path=f"{path}.items[{index}]", require_type=True))

    if "additionalProperties" in schema and isinstance(schema["additionalProperties"], dict):
        problems.extend(schema_problems(schema["additionalProperties"], path=f"{path}.additionalProperties", require_type=False))

    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        problems.append(f"{path}.enum: must be a non-empty list")

    return problems
