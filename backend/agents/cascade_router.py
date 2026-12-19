"""Cascade Generative UI Engine (Sub-50ms Deterministic Tier 1 -> Strands Tier 2/3).

Adapts the Cascade Router pattern (Deterministic <50ms Rule & Simulator Engine ->
Fast System-1 Bedrock Classification -> Full Strands Architect & Assembler) on top
of Buddy's validated AppSpec, SimulationEngine, and Open-GLB scraping pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import time
from typing import Any

from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
    StateField,
    StateValueType,
)
from backend.services.validation_service import validate_app_spec


@dataclass(frozen=True)
class CascadeTelemetry:
    engine: str  # "deterministic-cascade" | "nemotron-system1" | "strands-architect"
    lane: str
    latency_ms: float
    confidence: float
    escalated: bool
    selected_components: list[str]


def build_interactive_simulator_app_spec(
    *,
    title: str,
    subtitle: str,
    inputs: list[dict[str, Any]],
    kpis: list[dict[str, Any]],
    primary_result: dict[str, Any],
    secondary_results: list[dict[str, Any]] | None = None,
    status_rules: list[dict[str, Any]] | None = None,
    diagram: dict[str, Any] | None = None,
    formula_note: str = "",
) -> AppSpec:
    """Shared deterministic compiler from a simulator specification into a validated AppSpec."""
    state_fields: list[StateField] = []
    norm_inputs: list[dict[str, Any]] = []
    used_names: set[str] = set()

    for idx, inp in enumerate(inputs):
        raw_name = re.sub(r"[^A-Za-z0-9_]+", "_", str(inp.get("name", f"p{idx}"))).strip("_")
        if not raw_name or not raw_name[0].isalpha():
            raw_name = f"var_{raw_name}".strip("_")
        vname = raw_name[:64]
        if vname in used_names:
            continue
        used_names.add(vname)

        smin = float(inp.get("min", inp.get("min_val", 0.0)))
        smax = float(inp.get("max", inp.get("max_val", 100.0)))
        if smax <= smin:
            smax = smin + 10.0
        sstep = float(inp.get("step", 1.0))
        if sstep <= 0:
            sstep = 1.0
        sdef = min(max(float(inp.get("default_val", (smin + smax) / 2.0)), smin), smax)

        state_fields.append(StateField(path=vname, value_type=StateValueType.NUMBER, initial_value=sdef))
        norm_inputs.append(
            {
                "name": vname,
                "label": str(inp.get("label", vname)),
                "min": smin,
                "max": smax,
                "step": sstep,
                "default_val": sdef,
                "unit": str(inp.get("unit", "")),
                "min_label": str(inp.get("min_label", "")),
                "max_label": str(inp.get("max_label", "")),
            }
        )

    comp_defs = [
        ComponentDefinition(
            id="root",
            name=title[:90],
            type=ComponentType.CONTAINER,
            properties={"direction": "column", "gap": 12, "padding": 12},
        ),
        ComponentDefinition(
            id="app_heading",
            name="Title",
            type=ComponentType.HEADING,
            properties={"text": title[:120], "level": 2},
        ),
        ComponentDefinition(
            id="app_desc",
            name="Description",
            type=ComponentType.TEXT,
            properties={"text": subtitle[:300]},
        ),
        ComponentDefinition(
            id="interactive_sim",
            name=f"{title[:70]} Simulator",
            type=ComponentType.INTERACTIVE_SIMULATOR,
            properties={
                "title": title[:120],
                "subtitle": subtitle[:300],
                "kpis": kpis,
                "inputs": norm_inputs,
                "diagram": diagram or {"kind": "none"},
                "primary_result": primary_result,
                "secondary_results": secondary_results or [],
                "status_rules": status_rules or [],
                "formula_note": formula_note,
            },
        ),
    ]
    layout = [
        LayoutNode(component_id="root", parent_id=""),
        LayoutNode(component_id="app_heading", parent_id="root"),
        LayoutNode(component_id="app_desc", parent_id="root"),
        LayoutNode(component_id="interactive_sim", parent_id="root"),
    ]
    spec = AppSpec(
        title=title[:100],
        description=subtitle[:450] or title,
        components=[c.name for c in comp_defs],
        component_definitions=comp_defs,
        layout=layout,
        state=StateDefinition(fields=state_fields),
        actions=[],
    )
    validate_app_spec(spec)
    return spec


# Calibrated Sub-50ms Deterministic Interactive Simulator Presets
_SIMULATOR_PRESETS: list[tuple[re.Pattern[str], dict[str, Any]]] = [
    (
        re.compile(r"\b(angle\s+of\s+banking|banked\s+road|banking\s+angle|superelevation)\b", re.I),
        {
            "title": "Banked Road & Angle of Banking Simulator",
            "subtitle": "Explore how vehicle speed, curve radius, and banking angle determine the ideal frictionless turn.",
            "diagram": {"kind": "inclined_plane", "angle_var": "theta", "speed_var": "v"},
            "inputs": [
                {"name": "v", "label": "Vehicle speed", "min": 5, "max": 40, "step": 1, "default_val": 20, "unit": "m/s", "min_label": "5 m/s", "max_label": "40 m/s"},
                {"name": "r", "label": "Radius of circular road", "min": 20, "max": 200, "step": 5, "default_val": 100, "unit": "m", "min_label": "20 m", "max_label": "200 m"},
                {"name": "theta", "label": "Banking angle", "min": 0, "max": 45, "step": 0.5, "default_val": 30, "unit": "°", "min_label": "0° (flat road)", "max_label": "45°"},
            ],
            "kpis": [
                {"label": "Vehicle speed", "expr": "v", "unit": "m/s", "sub_expr": "v * 3.6", "sub_unit": "km/h", "precision": 1, "highlight": False},
                {"label": "Curve radius", "expr": "r", "unit": "m", "precision": 0, "highlight": False},
                {"label": "Selected banking angle", "expr": "theta", "unit": "°", "precision": 1, "highlight": False},
                {"label": "Required banking angle", "expr": "deg(atan((v * v) / (r * 9.81)))", "unit": "°", "precision": 1, "highlight": True},
            ],
            "primary_result": {
                "label": "Ideal banking angle for your selected speed and radius",
                "expr": "deg(atan((v * v) / (r * 9.81)))",
                "unit": "°",
                "precision": 2,
            },
            "secondary_results": [
                {"label": "Ideal speed at selected angle", "expr": "sqrt(r * 9.81 * tan(rad(theta)))", "unit": "m/s", "precision": 2},
                {"label": "Speed difference (v - v_ideal)", "expr": "v - sqrt(r * 9.81 * tan(rad(theta)))", "unit": "m/s", "precision": 2},
                {"label": "Centripetal acceleration (v² / r)", "expr": "(v * v) / r", "unit": "m/s²", "precision": 2},
            ],
            "status_rules": [
                {
                    "condition_expr": "theta - deg(atan((v * v) / (r * 9.81))) - 0.5",
                    "tone": "warning",
                    "badge": "Banking angle is greater than required",
                    "message": "The road is banked more than required for this speed. Upward static friction is needed to prevent sliding inward.",
                },
                {
                    "condition_expr": "deg(atan((v * v) / (r * 9.81))) - theta - 0.5",
                    "tone": "danger",
                    "badge": "Banking angle is less than required",
                    "message": "The road is banked less than required for this speed. Inward friction is needed to prevent skidding outward.",
                },
                {
                    "condition_expr": "1",
                    "tone": "success",
                    "badge": "Optimal frictionless banking angle",
                    "message": "Horizontal component of normal reaction N·sin(θ) exactly supplies the centripetal force mv²/r with zero lateral friction.",
                },
            ],
            "formula_note": "tan(θ) = v² / (r · g),   v_ideal = √(r · g · tan(θ)),   g = 9.81 m/s²",
        },
    ),
    (
        re.compile(r"\b(ohm'?s?\s+law|voltage\s+current\s+resistance)\b", re.I),
        {
            "title": "Ohm's Law & DC Power Simulator",
            "subtitle": "Adjust supply voltage and resistance to inspect current, dissipated power, and circuit safety.",
            "diagram": {"kind": "none"},
            "inputs": [
                {"name": "v", "label": "Supply Voltage (V)", "min": 1, "max": 48, "step": 0.5, "default_val": 12, "unit": "V"},
                {"name": "r", "label": "Load Resistance (R)", "min": 5, "max": 500, "step": 5, "default_val": 100, "unit": "Ω"},
            ],
            "kpis": [
                {"label": "Voltage (V)", "expr": "v", "unit": "V", "precision": 1, "highlight": False},
                {"label": "Resistance (R)", "expr": "r", "unit": "Ω", "precision": 0, "highlight": False},
                {"label": "Current (I = V/R)", "expr": "(v / r) * 1000", "unit": "mA", "sub_expr": "v / r", "sub_unit": "A", "precision": 1, "highlight": True},
                {"label": "Power (P = V·I)", "expr": "(v * v) / r", "unit": "W", "precision": 2, "highlight": True},
            ],
            "primary_result": {"label": "Circuit Current I", "expr": "v / r", "unit": "A", "precision": 3},
            "secondary_results": [
                {"label": "Dissipated Thermal Power", "expr": "(v * v) / r", "unit": "W", "precision": 3},
                {"label": "Charge per minute (Q = I·60)", "expr": "(v / r) * 60", "unit": "C", "precision": 2},
            ],
            "status_rules": [
                {"condition_expr": "(v * v) / r - 5", "tone": "danger", "badge": "High Power Dissipation (> 5 W)", "message": "Power exceeds a standard 5W resistor rating; use a heatsink or higher resistance."},
                {"condition_expr": "1", "tone": "success", "badge": "Safe Operating Range", "message": "Current and thermal dissipation are within normal low-voltage DC circuit bounds."},
            ],
            "formula_note": "I = V / R,   P = V · I = V² / R",
        },
    ),
    (
        re.compile(r"\b(snell'?s?\s+law|refraction|refractive\s+index|critical\s+angle)\b", re.I),
        {
            "title": "Snell's Law & Optical Refraction Simulator",
            "subtitle": "Adjust incidence angle and refractive indices n₁, n₂ to compute refraction angle and total internal reflection.",
            "diagram": {"kind": "inclined_plane", "angle_var": "theta1", "speed_var": "n1"},
            "inputs": [
                {"name": "theta1", "label": "Angle of Incidence (θ₁)", "min": 0, "max": 85, "step": 1, "default_val": 35, "unit": "°"},
                {"name": "n1", "label": "Medium 1 Index (n₁)", "min": 1.0, "max": 2.5, "step": 0.05, "default_val": 1.5, "unit": ""},
                {"name": "n2", "label": "Medium 2 Index (n₂)", "min": 1.0, "max": 2.5, "step": 0.05, "default_val": 1.0, "unit": ""},
            ],
            "kpis": [
                {"label": "Incidence Angle θ₁", "expr": "theta1", "unit": "°", "precision": 1},
                {"label": "Index Ratio (n₁/n₂)", "expr": "n1 / n2", "unit": "", "precision": 2},
                {"label": "Critical Angle θc", "expr": "n1 > n2 ? deg(asin(n2 / n1)) : 90", "unit": "°", "precision": 1, "highlight": False},
                {"label": "Refracted Angle θ₂", "expr": "(n1 / n2) * sin(rad(theta1)) <= 1 ? deg(asin((n1 / n2) * sin(rad(theta1)))) : 90", "unit": "°", "precision": 2, "highlight": True},
            ],
            "primary_result": {"label": "Refraction / Reflection Output", "expr": "(n1 / n2) * sin(rad(theta1)) <= 1 ? deg(asin((n1 / n2) * sin(rad(theta1)))) : theta1", "unit": "°", "precision": 2},
            "secondary_results": [
                {"label": "sin(θ₁) · n₁", "expr": "n1 * sin(rad(theta1))", "unit": "", "precision": 3},
            ],
            "status_rules": [
                {"condition_expr": "(n1 / n2) * sin(rad(theta1)) - 1", "tone": "warning", "badge": "Total Internal Reflection (TIR)", "message": "Angle of incidence exceeds the critical angle θc = arcsin(n₂/n₁); light reflects completely inside Medium 1."},
                {"condition_expr": "1", "tone": "success", "badge": "Refraction into Medium 2", "message": "Ray transmits across the boundary obeying n₁·sin(θ₁) = n₂·sin(θ₂)."},
            ],
            "formula_note": "n₁ · sin(θ₁) = n₂ · sin(θ₂),   sin(θ_c) = n₂ / n₁ (for n₁ > n₂)",
        },
    ),
    (
        re.compile(r"\b(ideal\s+gas|boyle'?s?\s+law|charles'?s?\s+law|pv\s*=\s*nrt)\b", re.I),
        {
            "title": "Ideal Gas Law (PV = nRT) Simulator",
            "subtitle": "Vary moles (n), temperature (T), and volume (V) to observe live gas pressure and thermal energy.",
            "diagram": {"kind": "none"},
            "inputs": [
                {"name": "n", "label": "Amount of Gas (n)", "min": 0.2, "max": 10.0, "step": 0.2, "default_val": 2.0, "unit": "mol"},
                {"name": "t_k", "label": "Temperature (T)", "min": 150, "max": 900, "step": 10, "default_val": 300, "unit": "K"},
                {"name": "v_l", "label": "Container Volume (V)", "min": 1, "max": 100, "step": 1, "default_val": 24, "unit": "L"},
            ],
            "kpis": [
                {"label": "Temperature", "expr": "t_k", "unit": "K", "sub_expr": "t_k - 273.15", "sub_unit": "°C", "precision": 1},
                {"label": "Volume", "expr": "v_l", "unit": "L", "precision": 1},
                {"label": "Pressure (kPa)", "expr": "(n * 8.314 * t_k) / v_l", "unit": "kPa", "sub_expr": "((n * 8.314 * t_k) / v_l) / 101.325", "sub_unit": "atm", "precision": 1, "highlight": True},
                {"label": "Internal Energy (U)", "expr": "1.5 * n * 8.314 * t_k / 1000", "unit": "kJ", "precision": 2, "highlight": False},
            ],
            "primary_result": {"label": "Gas Pressure (P = nRT / V)", "expr": "(n * 8.314 * t_k) / v_l", "unit": "kPa", "precision": 2},
            "secondary_results": [
                {"label": "Pressure in Atmospheres", "expr": "((n * 8.314 * t_k) / v_l) / 101.325", "unit": "atm", "precision": 3},
                {"label": "Molar Concentration (n/V)", "expr": "n / v_l", "unit": "mol/L", "precision": 3},
            ],
            "status_rules": [
                {"condition_expr": "(n * 8.314 * t_k) / v_l - 500", "tone": "warning", "badge": "High Container Pressure (> 500 kPa)", "message": "Pressure exceeds ~5 atm; increasing volume or lowering temperature reduces vessel stress."},
                {"condition_expr": "1", "tone": "success", "badge": "Nominal Ideal Gas State", "message": "System behaves closely to the ideal gas approximation PV = nRT."},
            ],
            "formula_note": "P · V = n · R · T   (R = 8.314 kPa·L / (mol·K))",
        },
    ),
]


def resolve_cascade_tier1(prompt: str) -> tuple[AppSpec, CascadeTelemetry] | None:
    """Cascade Layer 1 (<50ms deterministic engine): resolves unambiguous simulator presets cleanly."""
    t0 = time.perf_counter()
    for pattern, cfg in _SIMULATOR_PRESETS:
        if pattern.search(prompt):
            spec = build_interactive_simulator_app_spec(
                title=cfg["title"],
                subtitle=cfg["subtitle"],
                inputs=cfg["inputs"],
                kpis=cfg["kpis"],
                primary_result=cfg["primary_result"],
                secondary_results=cfg.get("secondary_results"),
                status_rules=cfg.get("status_rules"),
                diagram=cfg.get("diagram"),
                formula_note=cfg.get("formula_note", ""),
            )
            ms = round((time.perf_counter() - t0) * 1000, 2)
            return spec, CascadeTelemetry(
                engine="deterministic-cascade",
                lane="interactive_simulator",
                latency_ms=ms,
                confidence=0.96,
                escalated=False,
                selected_components=[c.type.value for c in spec.component_definitions],
            )
    return None
