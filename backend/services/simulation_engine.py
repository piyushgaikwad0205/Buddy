"""Registered Computational Simulation Engine for Buddy Canvas.

Every registered operation executes REAL algorithms, physics, engineering,
chemistry, or biology math. ZERO fabricated outputs, ZERO mocks.
"""

from __future__ import annotations

import math
from typing import Any, Callable

from pydantic import BaseModel, Field


class SimulationEvent(BaseModel):
    step: int
    event_type: str
    sim_time: float = 0.0
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class SimulationResult(BaseModel):
    operation: str
    status: str = "completed"
    summary: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    series: dict[str, list[dict[str, float]]] = Field(default_factory=dict)
    events: list[SimulationEvent] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


def _require_num(inputs: dict[str, Any], key: str, default: float, min_val: float | None = None, max_val: float | None = None) -> float:
    raw = inputs.get(key, default)
    if raw is None or raw == "":
        val = float(default)
    else:
        val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"Input '{key}' must be a finite number.")
    if min_val is not None and val < min_val:
        raise ValueError(f"Input '{key}' must be >= {min_val} (got {val}).")
    if max_val is not None and val > max_val:
        raise ValueError(f"Input '{key}' must be <= {max_val} (got {val}).")
    return val


def _parse_int_array(raw: Any) -> list[int]:
    if isinstance(raw, list):
        return [int(x) for x in raw]
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace("[", "").replace("]", "").split(",") if p.strip()]
        if not parts:
            raise ValueError("Array input cannot be empty.")
        return [int(float(p)) for p in parts]
    raise ValueError("Array input must be a list or comma-separated numbers.")


# ---------------------------------------------------------------------------
# 1. DSA: two_sum.solve
# ---------------------------------------------------------------------------
def _op_two_sum(inputs: dict[str, Any]) -> SimulationResult:
    arr = _parse_int_array(inputs.get("array", [2, 7, 11, 15]))
    target = int(_require_num(inputs, "target", 9))
    seen: dict[int, int] = {}
    events: list[SimulationEvent] = []

    for idx, num in enumerate(arr):
        complement = target - num
        events.append(
            SimulationEvent(
                step=len(events) + 1,
                event_type="comparison",
                sim_time=float(idx),
                message=f"Index {idx} (value {num}): need complement {complement}",
                data={"values": arr, "pointers": {"curr": idx}, "complement": complement},
            )
        )
        if complement in seen:
            prev = seen[complement]
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="found",
                    sim_time=float(idx + 1),
                    message=f"FOUND! arr[{prev}]={arr[prev]} + arr[{idx}]={num} == {target}",
                    data={"values": arr, "pointers": {"low": prev, "high": idx}, "found": idx},
                )
            )
            return SimulationResult(
                operation="two_sum.solve",
                summary=f"Found pair: indices ({prev}, {idx}) with values ({arr[prev]}, {num}) = {target}.",
                metrics={"found": True, "indices": [prev, idx], "values": [arr[prev], num], "target": target, "array": arr},
                events=events,
                assumptions=["Single-pass hash map O(n) time, O(n) space.", "Returns the first valid index pair."],
            )
        seen[num] = idx

    events.append(
        SimulationEvent(
            step=len(events) + 1,
            event_type="completed",
            sim_time=float(len(arr)),
            message=f"No valid pair in {arr} sums to {target}.",
            data={"values": arr, "pointers": {}},
        )
    )
    return SimulationResult(
        operation="two_sum.solve",
        summary=f"No valid pair found in {arr} that sums to {target}.",
        metrics={"found": False, "indices": None, "values": None, "target": target, "array": arr},
        events=events,
        assumptions=["Single-pass hash map O(n) time, O(n) space."],
    )


# ---------------------------------------------------------------------------
# 2. DSA: sorting.merge_sort
# ---------------------------------------------------------------------------
def _op_merge_sort(inputs: dict[str, Any]) -> SimulationResult:
    arr = _parse_int_array(inputs.get("array", [38, 27, 43, 3, 9, 82, 10]))
    if len(arr) > 20:
        raise ValueError("Merge sort visualizer supports up to 20 elements for clear step traces.")
    working = list(arr)
    events: list[SimulationEvent] = []
    comparisons = 0
    merges = 0

    def merge_sort(lo: int, hi: int) -> None:
        nonlocal comparisons, merges
        if hi - lo <= 1:
            return
        mid = (lo + hi) // 2
        merge_sort(lo, mid)
        merge_sort(mid, hi)
        left = working[lo:mid]
        right = working[mid:hi]
        i = j = 0
        k = lo
        while i < len(left) and j < len(right):
            comparisons += 1
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="comparison",
                    sim_time=float(len(events)),
                    message=f"Compare {left[i]} and {right[j]} (range [{lo}..{hi - 1}])",
                    data={"values": list(working), "pointers": {"low": lo, "mid": k, "high": hi - 1}},
                )
            )
            if left[i] <= right[j]:
                working[k] = left[i]
                i += 1
            else:
                working[k] = right[j]
                j += 1
            k += 1
        while i < len(left):
            working[k] = left[i]
            i += 1
            k += 1
        while j < len(right):
            working[k] = right[j]
            j += 1
            k += 1
        merges += 1
        events.append(
            SimulationEvent(
                step=len(events) + 1,
                event_type="merge",
                sim_time=float(len(events)),
                message=f"Merged [{lo}..{hi - 1}] → {working[lo:hi]}",
                data={"values": list(working), "pointers": {"low": lo, "high": hi - 1}},
            )
        )

    merge_sort(0, len(working))
    events.append(
        SimulationEvent(
            step=len(events) + 1,
            event_type="completed",
            sim_time=float(len(events)),
            message=f"Sorted result: {working}",
            data={"values": list(working), "pointers": {}},
        )
    )
    return SimulationResult(
        operation="sorting.merge_sort",
        summary=f"Sorted {arr} → {working} in {comparisons} comparisons and {merges} merges.",
        metrics={"input": arr, "sorted": working, "comparisons": comparisons, "merges": merges},
        events=events,
        assumptions=["Stable top-down recursive merge sort, O(n log n) time."],
    )


# ---------------------------------------------------------------------------
# 3. Physics: physics.projectile_motion
# ---------------------------------------------------------------------------
def _op_projectile_motion(inputs: dict[str, Any]) -> SimulationResult:
    v0 = _require_num(inputs, "velocity", 20.0, min_val=0.1, max_val=200.0)
    angle_deg = _require_num(inputs, "angle", 45.0, min_val=1.0, max_val=89.0)
    g = _require_num(inputs, "gravity", 9.81, min_val=0.5, max_val=30.0)
    y0 = _require_num(inputs, "initial_height", 0.0, min_val=0.0, max_val=500.0)

    theta = math.radians(angle_deg)
    vx = v0 * math.cos(theta)
    vy0 = v0 * math.sin(theta)
    disc = vy0 * vy0 + 2 * g * y0
    t_flight = (vy0 + math.sqrt(max(0.0, disc))) / g
    t_peak = vy0 / g
    max_height = y0 + vy0 * t_peak - 0.5 * g * t_peak * t_peak
    horiz_range = vx * t_flight

    n = 40
    traj: list[dict[str, float]] = []
    vel_series: list[dict[str, float]] = []
    events: list[SimulationEvent] = []
    for i in range(n + 1):
        t = (t_flight * i) / n
        x = vx * t
        y = max(0.0, y0 + vy0 * t - 0.5 * g * t * t)
        vy = vy0 - g * t
        speed = math.hypot(vx, vy)
        traj.append({"x": round(x, 3), "y": round(y, 3), "t": round(t, 3)})
        vel_series.append({"t": round(t, 3), "speed": round(speed, 3), "vy": round(vy, 3)})
        if i % 5 == 0 or i == n:
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="position_updated",
                    sim_time=round(t, 3),
                    message=f"t={t:.2f}s → x={x:.2f}m, y={y:.2f}m, |v|={speed:.2f}m/s",
                    data={"x": round(x, 3), "y": round(y, 3), "vx": round(vx, 3), "vy": round(vy, 3)},
                )
            )

    return SimulationResult(
        operation="physics.projectile_motion",
        summary=f"Range: {horiz_range:.2f} m · Max Height: {max_height:.2f} m · Flight Time: {t_flight:.2f} s",
        metrics={
            "range_m": round(horiz_range, 3),
            "max_height_m": round(max_height, 3),
            "flight_time_s": round(t_flight, 3),
            "initial_vx_ms": round(vx, 3),
            "initial_vy_ms": round(vy0, 3),
        },
        units={"range_m": "m", "max_height_m": "m", "flight_time_s": "s", "velocity": "m/s", "angle": "deg"},
        series={"trajectory": traj, "velocity": vel_series},
        events=events,
        assumptions=["No air drag (ideal vacuum kinematics).", "Uniform gravitational field g."],
    )


# ---------------------------------------------------------------------------
# 4. Electrical Engineering: electrical.rc_circuit
# ---------------------------------------------------------------------------
def _op_rc_circuit(inputs: dict[str, Any]) -> SimulationResult:
    v_source = _require_num(inputs, "voltage", 5.0, min_val=0.1, max_val=100.0)
    r_ohm = _require_num(inputs, "resistance", 1000.0, min_val=1.0, max_val=1e6)
    c_uf = _require_num(inputs, "capacitance_uf", 100.0, min_val=0.1, max_val=100000.0)
    c_farad = c_uf * 1e-6
    tau = r_ohm * c_farad
    t_end = 5.0 * tau

    n = 40
    voltage_curve: list[dict[str, float]] = []
    current_curve: list[dict[str, float]] = []
    events: list[SimulationEvent] = []
    for i in range(n + 1):
        t = (t_end * i) / n
        vc = v_source * (1.0 - math.exp(-t / tau))
        current_ma = (v_source / r_ohm) * math.exp(-t / tau) * 1000.0
        voltage_curve.append({"t": round(t, 4), "voltage": round(vc, 4)})
        current_curve.append({"t": round(t, 4), "current_ma": round(current_ma, 4)})
        if i % 8 == 0 or i == n:
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="voltage_updated",
                    sim_time=round(t, 4),
                    message=f"t={t:.3f}s ({t / tau:.1f}τ): Vc={vc:.2f}V, I={current_ma:.2f}mA",
                    data={"vc": round(vc, 4), "current_ma": round(current_ma, 4)},
                )
            )

    return SimulationResult(
        operation="electrical.rc_circuit",
        summary=f"Time Constant τ = {tau:.4f} s · Initial Current = {(v_source / r_ohm) * 1000:.2f} mA · 99.3% charged at {t_end:.3f} s",
        metrics={
            "tau_s": round(tau, 5),
            "initial_current_ma": round((v_source / r_ohm) * 1000.0, 4),
            "voltage_at_1tau_v": round(v_source * (1 - math.exp(-1)), 4),
            "voltage_at_5tau_v": round(v_source * (1 - math.exp(-5)), 4),
        },
        units={"tau_s": "s", "voltage": "V", "resistance": "Ω", "capacitance_uf": "µF", "current_ma": "mA"},
        series={"voltage": voltage_curve, "current": current_curve},
        events=events,
        assumptions=["Ideal series RC circuit with zero initial capacitor charge Vc(0) = 0V.", "Constant DC step input source."],
        warnings=["Educational model only — not a certified electrical design or safety assessment."],
    )


# ---------------------------------------------------------------------------
# 5. Civil Engineering: civil.simply_supported_beam
# ---------------------------------------------------------------------------
def _op_simply_supported_beam(inputs: dict[str, Any]) -> SimulationResult:
    length = _require_num(inputs, "length", 6.0, min_val=0.5, max_val=50.0)
    load_kn = _require_num(inputs, "load", 10.0, min_val=0.1, max_val=1000.0)
    a_pos = _require_num(inputs, "load_position", length / 2.0, min_val=0.0, max_val=length)
    b_pos = length - a_pos

    r_a = load_kn * b_pos / length
    r_b = load_kn * a_pos / length
    m_max = r_a * a_pos

    n = 40
    shear: list[dict[str, float]] = []
    moment: list[dict[str, float]] = []
    for i in range(n + 1):
        x = (length * i) / n
        if x < a_pos:
            v_x = r_a
            m_x = r_a * x
        elif x == a_pos:
            v_x = r_a
            m_x = r_a * a_pos
        else:
            v_x = r_a - load_kn
            m_x = r_a * x - load_kn * (x - a_pos)
        shear.append({"x": round(x, 3), "shear_kn": round(v_x, 3)})
        moment.append({"x": round(x, 3), "moment_knm": round(m_x, 3)})

    events = [
        SimulationEvent(
            step=1,
            event_type="reaction_calculated",
            sim_time=0.0,
            message=f"Support reactions: Ra = {r_a:.2f} kN, Rb = {r_b:.2f} kN (ΣF = {r_a + r_b - load_kn:.4f} kN)",
            data={"ra_kn": round(r_a, 3), "rb_kn": round(r_b, 3)},
        ),
        SimulationEvent(
            step=2,
            event_type="bending_moment_updated",
            sim_time=round(a_pos, 3),
            message=f"Peak bending moment at x = {a_pos:.2f} m: Mmax = {m_max:.2f} kN·m",
            data={"m_max_knm": round(m_max, 3)},
        ),
    ]
    return SimulationResult(
        operation="civil.simply_supported_beam",
        summary=f"Ra = {r_a:.2f} kN · Rb = {r_b:.2f} kN · Max Moment = {m_max:.2f} kN·m at x = {a_pos:.2f} m",
        metrics={
            "reaction_a_kn": round(r_a, 3),
            "reaction_b_kn": round(r_b, 3),
            "max_moment_knm": round(m_max, 3),
            "max_shear_kn": round(max(abs(r_a), abs(r_b)), 3),
        },
        units={"length": "m", "load": "kN", "reaction_a_kn": "kN", "max_moment_knm": "kN·m"},
        series={"shear": shear, "moment": moment},
        events=events,
        assumptions=["Weightless, prismatic, linearly elastic simply supported beam.", "Single vertical concentrated point load P."],
        warnings=["Educational statics model only — NOT a certified structural design or safety assessment."],
    )


# ---------------------------------------------------------------------------
# 6. Mechanical Engineering: mechanical.pendulum
# ---------------------------------------------------------------------------
def _op_pendulum(inputs: dict[str, Any]) -> SimulationResult:
    length = _require_num(inputs, "length", 1.5, min_val=0.2, max_val=10.0)
    g = _require_num(inputs, "gravity", 9.81, min_val=0.5, max_val=30.0)
    angle_deg = _require_num(inputs, "amplitude_deg", 30.0, min_val=1.0, max_val=85.0)
    damping = _require_num(inputs, "damping", 0.05, min_val=0.0, max_val=1.0)

    theta0 = math.radians(angle_deg)
    period = 2.0 * math.pi * math.sqrt(length / g)
    omega = math.sqrt(g / length)
    t_end = 2.0 * period

    n = 60
    dt = t_end / n
    theta = theta0
    vel = 0.0
    angle_series: list[dict[str, float]] = []
    events: list[SimulationEvent] = []
    for i in range(n + 1):
        t = i * dt
        angle_series.append({"t": round(t, 3), "angle_deg": round(math.degrees(theta), 2), "omega": round(vel, 3)})
        if i % 10 == 0:
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="angular_velocity_updated",
                    sim_time=round(t, 3),
                    message=f"t={t:.2f}s → θ={math.degrees(theta):.1f}°, ω={vel:.2f} rad/s",
                    data={"theta_rad": round(theta, 4), "omega": round(vel, 4)},
                )
            )
        # RK4 step for nonlinear damped pendulum: d²θ/dt² = -(g/L)sin(θ) - c*dθ/dt
        def f_acc(th: float, w: float) -> float:
            return -(g / length) * math.sin(th) - damping * w

        k1_th, k1_w = vel, f_acc(theta, vel)
        k2_th, k2_w = vel + 0.5 * dt * k1_w, f_acc(theta + 0.5 * dt * k1_th, vel + 0.5 * dt * k1_w)
        k3_th, k3_w = vel + 0.5 * dt * k2_w, f_acc(theta + 0.5 * dt * k2_th, vel + 0.5 * dt * k2_w)
        k4_th, k4_w = vel + dt * k3_w, f_acc(theta + dt * k3_th, vel + dt * k3_w)
        theta += (dt / 6.0) * (k1_th + 2 * k2_th + 2 * k3_th + k4_th)
        vel += (dt / 6.0) * (k1_w + 2 * k2_w + 2 * k3_w + k4_w)

    return SimulationResult(
        operation="mechanical.pendulum",
        summary=f"Small-angle Period T ≈ {period:.2f} s · ω₀ = {omega:.2f} rad/s · L = {length:.2f} m",
        metrics={"period_s": round(period, 3), "omega_rads": round(omega, 3), "initial_angle_deg": angle_deg, "length_m": length},
        units={"period_s": "s", "length_m": "m", "angle_deg": "deg"},
        series={"angle": angle_series},
        events=events,
        assumptions=["Nonlinear equation integrated with 4th-order Runge-Kutta (RK4).", "Massless rigid rod, frictionless pivot except linear viscous damping."],
    )


# ---------------------------------------------------------------------------
# 7. Chemistry: chemistry.stoichiometry (2 H2 + O2 -> 2 H2O)
# ---------------------------------------------------------------------------
def _op_stoichiometry(inputs: dict[str, Any]) -> SimulationResult:
    h2_moles = _require_num(inputs, "h2_moles", 4.0, min_val=0.0, max_val=1000.0)
    o2_moles = _require_num(inputs, "o2_moles", 3.0, min_val=0.0, max_val=1000.0)
    h2_reactions = h2_moles / 2.0
    o2_reactions = o2_moles / 1.0
    limiting_ext = min(h2_reactions, o2_reactions)
    limiting = "H2" if h2_reactions <= o2_reactions else "O2"
    h2o_moles = 2.0 * limiting_ext
    h2o_grams = h2o_moles * 18.015

    return SimulationResult(
        operation="chemistry.stoichiometry",
        summary=f"Limiting Reagent: {limiting} · Yields {h2o_moles:.2f} mol H₂O ({h2o_grams:.2f} g)",
        metrics={
            "limiting_reagent": limiting,
            "h2o_moles": round(h2o_moles, 4),
            "h2o_grams": round(h2o_grams, 3),
            "excess_h2_mol": round(h2_moles - 2.0 * limiting_ext, 4),
            "excess_o2_mol": round(o2_moles - limiting_ext, 4),
        },
        units={"h2o_moles": "mol", "h2o_grams": "g"},
        events=[
            SimulationEvent(step=1, event_type="completed", message=f"2 H₂ + O₂ → 2 H₂O | Limiting: {limiting}, Water formed: {h2o_moles:.2f} mol ({h2o_grams:.2f} g)")
        ],
        assumptions=["Balanced reaction: 2 H₂ + O₂ → 2 H₂O at 100% theoretical yield.", "Molar mass of H₂O = 18.015 g/mol."],
    )


# ---------------------------------------------------------------------------
# 8. Biology: biology.logistic_growth
# ---------------------------------------------------------------------------
def _op_logistic_growth(inputs: dict[str, Any]) -> SimulationResult:
    p0 = _require_num(inputs, "initial_population", 10.0, min_val=0.1, max_val=1e6)
    r = _require_num(inputs, "growth_rate", 0.35, min_val=0.01, max_val=5.0)
    k = _require_num(inputs, "carrying_capacity", 500.0, min_val=1.0, max_val=1e7)
    t_end = _require_num(inputs, "duration", 30.0, min_val=1.0, max_val=200.0)

    n = 40
    pop_series: list[dict[str, float]] = []
    events: list[SimulationEvent] = []
    for i in range(n + 1):
        t = (t_end * i) / n
        # Analytical solution: P(t) = K / (1 + ((K - P0)/P0) * e^(-rt))
        pt = k / (1.0 + ((k - p0) / p0) * math.exp(-r * t))
        pop_series.append({"t": round(t, 2), "population": round(pt, 2)})
        if i % 8 == 0 or i == n:
            events.append(
                SimulationEvent(
                    step=len(events) + 1,
                    event_type="population_updated",
                    sim_time=round(t, 2),
                    message=f"t={t:.1f}: P(t) = {pt:.1f} ({(pt / k) * 100:.1f}% of K)",
                    data={"population": round(pt, 2)},
                )
            )
    inflection_t = math.log(max(1e-6, (k - p0) / p0)) / r if k > p0 else 0.0
    return SimulationResult(
        operation="biology.logistic_growth",
        summary=f"Carrying Capacity K={k:.0f} · Inflection (max growth) at t={max(0.0, inflection_t):.2f} · Final P={pop_series[-1]['population']:.1f}",
        metrics={
            "carrying_capacity": k,
            "final_population": pop_series[-1]["population"],
            "inflection_time": round(max(0.0, inflection_t), 3),
        },
        series={"population": pop_series},
        events=events,
        assumptions=["Analytical Verhulst logistic model: dP/dt = rP(1 - P/K).", "Constant growth rate r and carrying capacity K."],
    )


OPERATION_REGISTRY: dict[str, Callable[[dict[str, Any]], SimulationResult]] = {
    "two_sum.solve": _op_two_sum,
    "sorting.merge_sort": _op_merge_sort,
    "physics.projectile_motion": _op_projectile_motion,
    "electrical.rc_circuit": _op_rc_circuit,
    "civil.simply_supported_beam": _op_simply_supported_beam,
    "mechanical.pendulum": _op_pendulum,
    "chemistry.stoichiometry": _op_stoichiometry,
    "biology.logistic_growth": _op_logistic_growth,
}


def execute_simulation_operation(operation: str, inputs: dict[str, Any]) -> SimulationResult:
    fn = OPERATION_REGISTRY.get(operation)
    if fn is None:
        raise KeyError(
            f"Unsupported simulation operation '{operation}'. Registered: {sorted(OPERATION_REGISTRY.keys())}"
        )
    return fn(inputs)


def list_registered_operations() -> list[str]:
    return sorted(OPERATION_REGISTRY.keys())
