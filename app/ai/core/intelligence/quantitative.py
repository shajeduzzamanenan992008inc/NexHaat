"""Deterministic, bounded reasoning for structured quantitative problems.

The certificate contains arithmetic operations and values, not model reasoning.
It verifies the supplied problem, without interpreting natural-language claims.
"""
from __future__ import annotations

import json
import math
import operator
import re
from dataclasses import dataclass
from fractions import Fraction
from functools import reduce
from typing import Any

MAX_ITEMS = 128
MAX_ARGS = 16
MAX_BITS = 512
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}", re.ASCII)
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|[0-9]+/[0-9]+)", re.ASCII)
OPERATIONS = frozenset({"add", "subtract", "multiply", "divide", "min", "max"})
COMPARISONS = {
    "eq": operator.eq, "ne": operator.ne, "lt": operator.lt,
    "le": operator.le, "gt": operator.gt, "ge": operator.ge,
}


@dataclass(frozen=True)
class Step:
    id: str
    op: str
    args: tuple[str, ...]


@dataclass(frozen=True)
class Constraint:
    left: str
    op: str
    right: str


@dataclass(frozen=True)
class Problem:
    inputs: dict[str, Fraction]
    steps: dict[str, Step]
    target: str
    constraints: tuple[Constraint, ...]


def _name(value: Any) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError("Names must be identifiers of at most 64 characters.")
    return value


def _bounded(value: Fraction) -> Fraction:
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_BITS:
        raise ValueError(f"Numeric values must fit within {MAX_BITS} bits.")
    return value


def _number(value: Any) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("Numbers must be integers or decimal/fraction strings.")
    if isinstance(value, int):
        return _bounded(Fraction(value))
    # A reduced fraction with two 512-bit parts can exceed 300 characters.
    # Accept the full serialized range used by calculation certificates.
    if len(value) > 320 or not NUMBER.fullmatch(value):
        raise ValueError("Invalid numeric value.")
    try:
        return _bounded(Fraction(value))
    except ZeroDivisionError as exc:
        raise ValueError("A fraction denominator cannot be zero.") from exc


def _parse(data: Any) -> Problem:
    if not isinstance(data, dict):
        raise ValueError("Problem must be an object.")
    raw_inputs = data.get("inputs")
    raw_steps = data.get("steps")
    raw_constraints = data.get("constraints", [])
    if not isinstance(raw_inputs, dict) or len(raw_inputs) > MAX_ITEMS:
        raise ValueError(f"inputs must be an object with at most {MAX_ITEMS} entries.")
    if not isinstance(raw_steps, list) or len(raw_steps) > MAX_ITEMS:
        raise ValueError(f"steps must be a list with at most {MAX_ITEMS} entries.")
    if not isinstance(raw_constraints, list) or len(raw_constraints) > MAX_ITEMS:
        raise ValueError(f"constraints must be a list with at most {MAX_ITEMS} entries.")
    inputs = {_name(key): _number(value) for key, value in raw_inputs.items()}
    steps: dict[str, Step] = {}
    for row in raw_steps:
        if not isinstance(row, dict):
            raise ValueError("Each step must be an object.")
        name, op, args = _name(row.get("id")), row.get("op"), row.get("args")
        if name in inputs or name in steps:
            raise ValueError(f"Duplicate name: {name}.")
        if not isinstance(op, str) or op not in OPERATIONS:
            raise ValueError(f"Unsupported operation for {name}.")
        if not isinstance(args, list) or not 2 <= len(args) <= MAX_ARGS:
            raise ValueError(f"Invalid argument count for {name}.")
        if op in {"subtract", "divide"} and len(args) != 2:
            raise ValueError(f"{op} requires exactly two arguments.")
        steps[name] = Step(name, op, tuple(_name(arg) for arg in args))
    known = inputs.keys() | steps.keys()
    target = _name(data.get("target"))
    if target not in known:
        raise ValueError(f"Unknown target: {target}.")
    for step in steps.values():
        if any(arg not in known for arg in step.args):
            raise ValueError(f"Unknown reference in step {step.id}.")
    constraints = []
    for row in raw_constraints:
        if not isinstance(row, dict):
            raise ValueError("Each constraint must be an object.")
        left, op, right = _name(row.get("left")), row.get("op"), _name(row.get("right"))
        if not isinstance(op, str) or op not in COMPARISONS or left not in known or right not in known:
            raise ValueError("Invalid constraint operation or reference.")
        constraints.append(Constraint(left, op, right))
    return Problem(inputs, steps, target, tuple(constraints))


def _calculate(op: str, args: list[Fraction]) -> Fraction:
    if op == "add":
        return _bounded(sum(args, Fraction(0)))
    if op == "subtract":
        return _bounded(args[0] - args[1])
    if op == "multiply":
        result = Fraction(1)
        for arg in args:
            result = _bounded(result * arg)
        return result
    if op == "divide":
        if not args[1]:
            raise ValueError("Division by zero.")
        return _bounded(args[0] / args[1])
    return min(args) if op == "min" else max(args)


def _identity_holds(op: str, args: list[Fraction], value: Fraction) -> bool:
    """Check an arithmetic identity independently of the calculation routine."""
    if op == "add":
        return value - sum(args, Fraction(0)) == 0
    if op == "subtract":
        return value + args[1] == args[0]
    if op == "multiply":
        numerator = math.prod(arg.numerator for arg in args)
        denominator = math.prod(arg.denominator for arg in args)
        return value.numerator * denominator == value.denominator * numerator
    if op == "divide":
        return bool(args[1]) and value * args[1] == args[0]
    if op == "min":
        return value in args and all(value <= arg for arg in args)
    return value in args and all(value >= arg for arg in args)


def formulation_prompt(question: str) -> str:
    """Ask a model for a structured calculation without requesting reasoning traces."""
    example = {
        "inputs": {"quantity": 3, "price": "2.5"},
        "steps": [{"id": "total", "op": "multiply", "args": ["quantity", "price"]}],
        "target": "total", "constraints": [],
    }
    return (
        "Formulate the quantitative question as a JSON object in the following format. "
        "Use only quantities and relationships supported by the question. "
        "Use integers or decimal or fraction strings for inputs. "
        "Supported operations are add, subtract, multiply, divide, min and max. "
        "Constraints use left, op and right with eq, ne, lt, le, gt or ge. "
        "References must name an input or a step. Return only JSON. "
        "If the question cannot be represented or lacks information, return an object "
        "with an error field explaining the limitation.\n"
        f"Format example: {json.dumps(example, ensure_ascii=False)}\n"
        f"Question: {json.dumps(question, ensure_ascii=False)}"
    )


def verify(data: dict, certificate: list[dict], value: Any) -> dict:
    """Verify every supplied step, the target value and all constraints."""
    checks: list[dict] = []
    try:
        problem = _parse(data)
        if not isinstance(certificate, list) or len(certificate) != len(problem.steps):
            raise ValueError("Certificate must contain every step exactly once.")
        values = dict(problem.inputs)
        for row in certificate:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ValueError("Invalid certificate entry.")
            name = row["id"]
            step = problem.steps.get(name)
            if step is None or name in values or row.get("op") != step.op or row.get("args") != list(step.args):
                raise ValueError("Certificate step does not match the problem.")
            if any(arg not in values for arg in step.args):
                raise ValueError("Certificate is not in dependency order.")
            actual = _number(row.get("value"))
            if not _identity_holds(step.op, [values[arg] for arg in step.args], actual):
                raise ValueError(f"Arithmetic identity failed for {name}.")
            values[name] = actual
        if _number(value) != values[problem.target]:
            raise ValueError("Target value does not match the certificate.")
        for constraint in problem.constraints:
            satisfied = COMPARISONS[constraint.op](values[constraint.left], values[constraint.right])
            checks.append({"left": constraint.left, "op": constraint.op,
                           "right": constraint.right, "satisfied": satisfied})
    except (ValueError, KeyError) as exc:
        return {"valid": False, "constraints_satisfied": None, "checks": checks, "errors": [str(exc)]}
    return {"valid": True, "constraints_satisfied": all(c["satisfied"] for c in checks),
            "checks": checks, "errors": []}


def solve(data: dict) -> dict:
    """Calculate a structured problem and verify its arithmetic certificate."""
    try:
        problem = _parse(data)
        values = dict(problem.inputs)
        visiting: set[str] = set()
        certificate: list[dict] = []

        def visit(name: str) -> Fraction:
            if name in values:
                return values[name]
            if name in visiting:
                raise ValueError(f"Dependency cycle at {name}.")
            visiting.add(name)
            step = problem.steps[name]
            result = _calculate(step.op, [visit(arg) for arg in step.args])
            visiting.remove(name)
            values[name] = result
            certificate.append({"id": name, "op": step.op, "args": list(step.args), "value": str(result)})
            return result

        for name in problem.steps:
            visit(name)
        value = str(values[problem.target])
        verification = verify(data, certificate, value)
        status = ("verification_failed" if not verification["valid"] else
                  "verified" if verification["constraints_satisfied"] else "constraint_failed")
        return {"ok": status == "verified", "status": status, "value": value,
                "certificate": certificate, "verification": verification, "error": ""}
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "value": None,
                "certificate": [], "verification": None, "error": str(exc)}
