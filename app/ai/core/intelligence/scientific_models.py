"""Small SI-unit scientific calculations with explicit model assumptions.

Consistency checks test the equations numerically. They do not establish that
the model describes an actual experiment or observation.
"""
from __future__ import annotations

import math

MOLAR_GAS_CONSTANT = 8.31446261815324  # J mol^-1 K^-1, exact in SI
SPEED_OF_LIGHT = 299792458  # m/s, exact in SI

MODELS = {
    "kinetic_energy": {
        "inputs": {"mass_kg": "kg", "speed_m_s": "m/s"},
        "outputs": {"energy_j": "J"},
        "assumptions": ["Classical, nonrelativistic translational motion."],
        "source": "https://openstax.org/books/university-physics-volume-1/pages/7-2-kinetic-energy",
    },
    "ideal_gas_pressure": {
        "inputs": {"amount_mol": "mol", "temperature_k": "K", "volume_m3": "m³"},
        "outputs": {"pressure_pa": "Pa"},
        "assumptions": ["Ideal gas at thermodynamic equilibrium.", "Temperature is absolute."],
        "source": "https://physics.nist.gov/cgi-bin/cuu/Value?r=",
    },
    "circular_orbit": {
        "inputs": {"mu_m3_s2": "m³/s²", "radius_m": "m"},
        "outputs": {"speed_m_s": "m/s", "period_s": "s"},
        "assumptions": ["Newtonian circular orbit around a dominant central body.",
                        "Radius is measured from the central body's center.",
                        "Perturbations and the orbiting body's mass are neglected."],
        "source": "https://openstax.org/books/university-physics-volume-1/pages/13-4-satellite-orbits-and-energy",
    },
    "resistor_power": {
        "inputs": {"current_a": "A", "resistance_ohm": "Ω"},
        "outputs": {"power_w": "W", "voltage_v": "V"},
        "assumptions": ["Ideal ohmic resistor with constant resistance."],
        "source": "https://openstax.org/books/university-physics-volume-2/pages/9-key-equations",
    },
}


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Inputs must be numeric SI values.")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Input is outside the supported range.") from exc
    if not math.isfinite(result) or (result and not 1e-50 <= abs(result) <= 1e50):
        raise ValueError("Inputs must be finite and within the supported range.")
    return result


def describe_models() -> dict:
    """Return model names, SI units and assumptions."""
    from copy import deepcopy
    return deepcopy(MODELS)


def calculate(model: str, inputs: dict) -> dict:
    """Evaluate a named model and report equation consistency checks."""
    try:
        if not isinstance(model, str) or model not in MODELS:
            raise ValueError("Unknown scientific model.")
        spec = MODELS[model]
        if not isinstance(inputs, dict) or set(inputs) != set(spec["inputs"]):
            raise ValueError("Input fields must match the model's SI schema.")
        x = {key: _number(value) for key, value in inputs.items()}
        warnings = []
        if model == "kinetic_energy":
            m, v = x["mass_kg"], x["speed_m_s"]
            if m <= 0 or v < 0:
                raise ValueError("Mass must be positive and speed nonnegative.")
            if v >= SPEED_OF_LIGHT:
                raise ValueError("A massive object's speed must be below the speed of light.")
            if v > 0.01 * SPEED_OF_LIGHT:
                warnings.append("Relativistic corrections may be significant.")
            energy = 0.5 * m * v**2
            output = {"energy_j": energy}
            checks = {"twice_energy_equals_mass_speed_squared": math.isclose(2*energy, m*v*v, rel_tol=1e-12)}
        elif model == "ideal_gas_pressure":
            n, t, v = x["amount_mol"], x["temperature_k"], x["volume_m3"]
            if min(n, t, v) <= 0:
                raise ValueError("Amount, temperature and volume must be positive.")
            pressure = n * MOLAR_GAS_CONSTANT * t / v
            output = {"pressure_pa": pressure}
            checks = {"pv_equals_nrt": math.isclose(pressure*v, n*MOLAR_GAS_CONSTANT*t, rel_tol=1e-12)}
        elif model == "circular_orbit":
            mu, radius = x["mu_m3_s2"], x["radius_m"]
            if min(mu, radius) <= 0:
                raise ValueError("Gravitational parameter and radius must be positive.")
            speed = math.sqrt(mu / radius)
            if speed >= 0.01 * SPEED_OF_LIGHT:
                warnings.append("The Newtonian orbit approximation may be inaccurate at this speed.")
            period = 2 * math.pi * radius / speed
            output = {"speed_m_s": speed, "period_s": period}
            checks = {"speed_squared_radius_equals_mu": math.isclose(speed**2*radius, mu, rel_tol=1e-12),
                      "distance_equals_speed_times_period": math.isclose(speed*period, 2*math.pi*radius, rel_tol=1e-12)}
        else:
            current, resistance = x["current_a"], x["resistance_ohm"]
            if resistance <= 0:
                raise ValueError("Resistance must be positive.")
            voltage = current * resistance
            power = current**2 * resistance
            output = {"power_w": power, "voltage_v": voltage}
            checks = {"power_equals_voltage_times_current": math.isclose(power, voltage*current, rel_tol=1e-12)}
        return {"ok": all(checks.values()), "model": model, "inputs": x, "outputs": output,
                "units": dict(spec["outputs"]), "checks": checks, "assumptions": list(spec["assumptions"]),
                "warnings": warnings,
                "verification_scope": "Equation consistency only; empirical validity requires observations."}
    except ValueError as exc:
        return {"ok": False, "status": "invalid", "error": str(exc)}
