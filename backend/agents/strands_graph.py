from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field
from strands import Agent
from strands.agent.agent_result import AgentResult
from strands.multiagent import GraphBuilder, Status
from strands.multiagent.base import MultiAgentBase, MultiAgentResult, NodeResult
from strands.types.content import ContentBlock, Message

from backend.agents.cascade_router import (
    build_interactive_simulator_app_spec,
    resolve_cascade_tier1,
)
from backend.agents.model_factory import create_bedrock_model
from backend.schemas.agents import (
    ActionDefinition,
    ActionEvent,
    ActionType,
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
    StateField,
    StateValueType,
)
from backend.services.validation_service import validate_app_spec

logger = logging.getLogger(__name__)

NEMOTRON_MODEL_ID = "nvidia.nemotron-nano-3-30b"

BLUEPRINT_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
    "apac.amazon.nova-micro-v1:0",
]


class Object3DBlueprint(BaseModel):
    id: str = Field(description="Unique lowercase snake_case id, e.g. oxygen_atom or pendulum_bob")
    name: str = Field(description="Display name, e.g. Oxygen Atom")
    geometry: Literal["sphere", "cylinder", "box", "cone", "torus", "plane"] = "sphere"
    color: str = Field(default="#58cc02", description="Hex color, e.g. #ef4444")
    position: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    args: list[float] = Field(
        default_factory=list,
        description="Optional Three.js geometry args: sphere=[r,32,32], cylinder=[rt,rb,h,24], box=[w,h,d]",
    )
    animation_property: Literal[
        "none", "pendulum", "vibration", "orbit", "wave", "rotation", "scale", "position"
    ] = "none"
    animation_axis: Literal["x", "y", "z"] = "y"


class ParameterBlueprint(BaseModel):
    name: str = Field(description="Simple identifier, e.g. length, gravity, speed, amplitude")
    label: str = Field(description="Human label, e.g. Pendulum Length")
    min_val: float = 0.1
    max_val: float = 10.0
    step: float = 0.1
    default_val: float = 1.0
    unit: str = ""


class Component2DBlueprint(BaseModel):
    id: str
    name: str
    type: Literal[
        "heading",
        "text",
        "input",
        "textarea",
        "select",
        "checkbox",
        "button",
        "list",
        "statistics_card",
        "code_block",
    ]
    label: str = ""
    text: str = ""
    placeholder: str = ""
    state_path: str = ""
    options: list[str] = Field(default_factory=list)
    code: str = ""
    language: str = "python"


class StateFieldBlueprint(BaseModel):
    path: str
    value_type: Literal["string", "number", "boolean", "array"] = "string"
    initial_str: str = ""
    initial_num: float = 0.0
    initial_bool: bool = False


class MathPlotSeriesBP(BaseModel):
    label: str
    expr: str = Field(description="Safe math expression using x, t, and slider parameter names, e.g. 'amplitude * sin(frequency * x - t)'")
    color: str = "#58cc02"


class MathPlotBlueprint(BaseModel):
    id: str = "live_plot"
    title: str
    x_min: float = 0.0
    x_max: float = 10.0
    x_label: str = "x"
    y_label: str = "y"
    animate_time: bool = False
    expressions: list[MathPlotSeriesBP] = Field(default_factory=list)


class FlowNodeBP(BaseModel):
    id: str
    label: str
    x: float = Field(description="SVG X coordinate between 70 and 530")
    y: float = Field(description="SVG Y coordinate between 45 and 195")
    color: str = "#58cc02"
    detail: str = ""


class FlowEdgeBP(BaseModel):
    source: str
    target: str
    label: str = ""
    color: str = "#58cc02"


class FlowGraphBlueprint(BaseModel):
    id: str = "system_flow"
    title: str
    nodes: list[FlowNodeBP] = Field(default_factory=list)
    edges: list[FlowEdgeBP] = Field(default_factory=list)


class Label3DBP(BaseModel):
    id: str
    text: str = Field(max_length=40)
    position: list[float] = Field(default_factory=lambda: [0.0, 1.0, 0.0])
    color: str = "#2c6305"


class SimulatorInputBP(BaseModel):
    name: str = Field(description="Lowercase math variable used in expressions, e.g. v, r, theta")
    label: str
    min_val: float = 0.0
    max_val: float = 100.0
    step: float = 1.0
    default_val: float = 10.0
    unit: str = ""
    min_label: str = ""
    max_label: str = ""


class SimulatorKpiBP(BaseModel):
    label: str
    expr: str = Field(description="Math expression using input variables, e.g. 'deg(atan((v*v)/(r*9.81)))' or 'v * 3.6'")
    unit: str = ""
    sub_expr: str = ""
    sub_unit: str = ""
    precision: int = 2
    highlight: bool = False


class SimulatorResultMetricBP(BaseModel):
    label: str
    expr: str
    unit: str = ""
    precision: int = 2


class SimulatorStatusRuleBP(BaseModel):
    condition_expr: str = Field(description="Positive (>0) triggers this verdict, e.g. 'theta - deg(atan((v*v)/(r*9.81))) - 1'")
    tone: Literal["warning", "success", "danger", "info"] = "info"
    badge: str
    message: str


class InteractiveSimulatorBP(BaseModel):
    title: str
    subtitle: str = ""
    diagram_kind: Literal["inclined_plane", "circular_curve", "wave", "vector_force", "none"] = "none"
    angle_var: str = ""
    speed_var: str = ""
    kpis: list[SimulatorKpiBP] = Field(default_factory=list, max_length=6)
    inputs: list[SimulatorInputBP] = Field(default_factory=list, max_length=6)
    primary_result: SimulatorResultMetricBP
    secondary_results: list[SimulatorResultMetricBP] = Field(default_factory=list, max_length=5)
    status_rules: list[SimulatorStatusRuleBP] = Field(default_factory=list, max_length=4)
    formula_note: str = ""


class SceneAndAppBlueprint(BaseModel):
    title: str = Field(min_length=1, max_length=90)
    description: str = Field(min_length=1, max_length=400)
    canvas_mode: Literal["interactive_simulator", "3d_simulation", "code_workspace", "2d_micro_app"]
    simulator_spec: InteractiveSimulatorBP | None = None
    group_animation: Literal[
        "none", "pendulum", "vibration", "orbit", "wave", "rotation"
    ] = "none"
    group_position: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    objects_3d: list[Object3DBlueprint] = Field(default_factory=list)
    labels_3d: list[Label3DBP] = Field(default_factory=list, max_length=4)
    math_plots: list[MathPlotBlueprint] = Field(default_factory=list)
    flow_graphs: list[FlowGraphBlueprint] = Field(default_factory=list)
    particles_count: int = Field(default=0, ge=0, le=400)
    particles_color: str = "#38bdf8"
    parameters: list[ParameterBlueprint] = Field(default_factory=list)
    components_2d: list[Component2DBlueprint] = Field(default_factory=list)
    state_fields: list[StateFieldBlueprint] = Field(default_factory=list)


def _slug(raw: str, fallback: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{fallback}_{cleaned}".strip("_")
    return cleaned[:60]


def _state_slug(raw: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw.strip()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{fallback}_{cleaned}".strip("_")
    return cleaned[:64]


def _vec3(values: list[float], default: list[float]) -> list[float]:
    if len(values) == 3:
        return [float(values[0]), float(values[1]), float(values[2])]
    return list(default)


def build_app_spec_from_blueprint(bp: SceneAndAppBlueprint) -> AppSpec:
    """Deterministically compile a strongly-typed blueprint into a 100% valid AppSpec."""
    comp_defs: list[ComponentDefinition] = []
    layout: list[LayoutNode] = []
    state_fields: list[StateField] = []
    actions: list[ActionDefinition] = []
    used_ids: set[str] = set()
    used_names: set[str] = set()
    used_state: set[str] = set()

    def unique_id(raw: str, fallback: str = "comp") -> str:
        base = _slug(raw, fallback)
        cand = base
        idx = 2
        while cand in used_ids:
            cand = f"{base[:55]}_{idx}"
            idx += 1
        used_ids.add(cand)
        return cand

    def unique_name(raw: str) -> str:
        base = (raw.strip() or "Component")[:90]
        cand = base
        idx = 2
        while cand in used_names:
            cand = f"{base[:84]} {idx}"
            idx += 1
        used_names.add(cand)
        return cand

    def add_state(path: str, vtype: StateValueType, init: Any) -> str:
        sp = _state_slug(path, "field")
        if sp in used_state:
            return sp
        used_state.add(sp)
        state_fields.append(StateField(path=sp, value_type=vtype, initial_value=init))
        return sp

    def add_comp(
        raw_id: str,
        raw_name: str,
        ctype: ComponentType,
        props: dict[str, Any],
        parent_id: str,
        direction: Literal["row", "column"] = "column",
    ) -> str:
        cid = unique_id(raw_id, ctype.value)
        comp_defs.append(
            ComponentDefinition(
                id=cid,
                name=unique_name(raw_name),
                type=ctype,
                properties=props,
            )
        )
        layout.append(LayoutNode(component_id=cid, parent_id=parent_id, direction=direction))
        return cid

    if bp.canvas_mode == "interactive_simulator" and bp.simulator_spec is not None:
        sim = bp.simulator_spec
        return build_interactive_simulator_app_spec(
            title=bp.title or sim.title,
            subtitle=sim.subtitle or bp.description[:200],
            inputs=[
                {
                    "name": inp.name,
                    "label": inp.label,
                    "min": inp.min_val,
                    "max": inp.max_val,
                    "step": inp.step,
                    "default_val": inp.default_val,
                    "unit": inp.unit,
                    "min_label": inp.min_label,
                    "max_label": inp.max_label,
                }
                for inp in sim.inputs
            ],
            kpis=[k.model_dump() for k in sim.kpis],
            primary_result=sim.primary_result.model_dump(),
            secondary_results=[r.model_dump() for r in sim.secondary_results],
            status_rules=[sr.model_dump() for sr in sim.status_rules],
            diagram={
                "kind": sim.diagram_kind,
                "angle_var": sim.angle_var,
                "speed_var": sim.speed_var,
            },
            formula_note=sim.formula_note,
        )

    root_id = add_comp(
        "root",
        bp.title,
        ComponentType.CONTAINER,
        {"direction": "column", "gap": 12, "padding": 12},
        "",
    )
    add_comp("app_heading", "Title", ComponentType.HEADING, {"text": bp.title, "level": 2}, root_id)
    add_comp("app_desc", "Description", ComponentType.TEXT, {"text": bp.description[:300]}, root_id)

    if bp.canvas_mode == "3d_simulation":
        # Only keep parameters that are ACTUALLY consumed by ThreeSceneRenderer or a math_plot expression!
        LIVE_3D_PARAMS = {
            "speed",
            "amplitude",
            "bpm",
            "length",
            "gravity",
            "damping",
            "bond_length",
            "bond_angle",
            "angle",
            "nacl_concentration",
            "concentration",
            "radius",
            "scale",
        }
        plot_expr_text = " ".join(
            e.expr for mp in bp.math_plots for e in mp.expressions
        ).lower()

        active_params = []
        for p in bp.parameters:
            sp_lower = _state_slug(p.name, "field").lower()
            is_live_3d = sp_lower in LIVE_3D_PARAMS or any(
                key in sp_lower for key in ("speed", "amplitude", "length", "gravity", "damping", "angle", "concentration", "radius", "scale")
            )
            is_used_in_plot = bool(plot_expr_text and re.search(rf"\b{re.escape(sp_lower)}\b", plot_expr_text))
            if is_live_3d or is_used_in_plot:
                active_params.append(p)

        # Declare numeric parameter states + paused boolean
        bindings: dict[str, str] = {}
        param_records: list[tuple[str, ParameterBlueprint]] = []
        for p in active_params:
            sp = add_state(p.name, StateValueType.NUMBER, float(p.default_val))
            bindings[sp] = sp
            param_records.append((sp, p))
        if "speed" not in bindings:
            sp = add_state("speed", StateValueType.NUMBER, 1.0)
            bindings["speed"] = sp
            param_records.append(
                (
                    sp,
                    ParameterBlueprint(
                        name="speed", label="Simulation Speed", min_val=0.1, max_val=3.0, step=0.1, default_val=1.0, unit="x"
                    ),
                )
            )
        paused_path = add_state("paused", StateValueType.BOOLEAN, False)
        bindings["paused"] = paused_path

        scene_id = add_comp(
            "sim_scene",
            "3D Simulation Scene",
            ComponentType.THREE_SCENE,
            {"height": 320, "background": "#f4f7f3", "camera_position": [0, 0.5, 5.5]},
            root_id,
        )
        add_comp(
            "sim_light",
            "Key Light",
            ComponentType.THREE_LIGHTING,
            {"intensity": 1.4, "color": "#ffffff", "position": [4, 6, 4]},
            scene_id,
        )
        add_comp(
            "sim_env",
            "Studio Environment",
            ComponentType.THREE_ENVIRONMENT,
            {"preset": "studio"},
            scene_id,
        )
        group_props: dict[str, Any] = {
            "position": _vec3(bp.group_position, [0.0, 0.0, 0.0]),
            "state_bindings": bindings,
        }
        if bp.group_animation != "none":
            group_props["animation"] = {
                "property": bp.group_animation,
                "trigger": "on_load",
                "autoplay": True,
                "axis": "z" if bp.group_animation == "pendulum" else "y",
                "speed": 1.0,
            }
        group_id = add_comp(
            "sim_group",
            "Simulation Model",
            ComponentType.THREE_GROUP,
            group_props,
            scene_id,
        )

        # Add every 3D object (guarantee at least 1 visible object)
        objects = bp.objects_3d or [
            Object3DBlueprint(
                id="primary_body",
                name="Primary Model",
                geometry="sphere",
                color="#58cc02",
                animation_property="rotation",
            )
        ]
        for obj in objects:
            obj_props: dict[str, Any] = {
                "geometry": obj.geometry,
                "color": obj.color or "#58cc02",
                "position": _vec3(obj.position, [0.0, 0.0, 0.0]),
                "rotation": _vec3(obj.rotation, [0.0, 0.0, 0.0]),
                "scale": _vec3(obj.scale, [1.0, 1.0, 1.0]),
                "material": {"color": obj.color or "#58cc02", "metalness": 0.25, "roughness": 0.35},
                "state_bindings": bindings,
            }
            if obj.args:
                obj_props["args"] = [float(x) for x in obj.args[:4]]
            if obj.animation_property != "none":
                obj_props["animation"] = {
                    "property": obj.animation_property,
                    "trigger": "on_load",
                    "autoplay": True,
                    "axis": obj.animation_axis,
                    "speed": 1.0,
                }
            add_comp(obj.id, obj.name, ComponentType.THREE_OBJECT, obj_props, group_id)

        for lbl in bp.labels_3d[:4]:
            add_comp(
                lbl.id,
                f"Label {lbl.text}",
                ComponentType.THREE_TEXT,
                {
                    "text": lbl.text,
                    "position": _vec3(lbl.position, [0.0, 1.0, 0.0]),
                    "color": lbl.color or "#2c6305",
                },
                scene_id,
            )

        if bp.particles_count > 0:
            add_comp(
                "sim_particles",
                "Particle Field",
                ComponentType.THREE_PARTICLES,
                {
                    "count": bp.particles_count,
                    "color": bp.particles_color or "#38bdf8",
                    "size": 0.05,
                    "state_bindings": bindings,
                },
                scene_id,
            )

        # Parameter sliders + Pause toggle + live readout cards
        for sp, p in param_records:
            s_min = float(p.min_val)
            s_max = float(p.max_val) if float(p.max_val) > s_min else s_min + 1.0
            s_step = float(p.step) if float(p.step) > 0 else 0.1
            s_val = min(max(float(p.default_val), s_min), s_max)
            add_comp(
                f"slider_{sp}",
                p.label,
                ComponentType.SLIDER,
                {
                    "label": p.label,
                    "min": s_min,
                    "max": s_max,
                    "step": s_step,
                    "value": s_val,
                    "unit": p.unit,
                    "state_path": sp,
                },
                root_id,
            )
        pause_cb = add_comp(
            "pause_toggle",
            "Pause Simulation",
            ComponentType.CHECKBOX,
            {"label": "Pause Simulation", "checked": False, "state_path": paused_path},
            root_id,
        )
        actions.append(
            ActionDefinition(
                id="toggle_pause",
                event=ActionEvent.TOGGLE,
                component_id=pause_cb,
                operation=ActionType.TOGGLE_STATE,
                state_path=paused_path,
                value=None,
            )
        )
        if param_records:
            first_sp, first_p = param_records[0]
            add_comp(
                f"stat_{first_sp}",
                first_p.label,
                ComponentType.STATISTICS_CARD,
                {
                    "label": first_p.label,
                    "value": first_p.default_val,
                    "unit": first_p.unit,
                    "state_path": first_sp,
                },
                root_id,
            )

    elif bp.canvas_mode == "code_workspace":
        for sf in bp.state_fields:
            vtype = StateValueType(sf.value_type)
            init = sf.initial_num if vtype == StateValueType.NUMBER else sf.initial_bool if vtype == StateValueType.BOOLEAN else [] if vtype == StateValueType.ARRAY else sf.initial_str
            add_state(sf.path, vtype, init)
        code_items = [c for c in bp.components_2d if c.type == "code_block"]
        if not code_items:
            code_items = [
                Component2DBlueprint(
                    id="main_code",
                    name="Code Implementation",
                    type="code_block",
                    label=bp.title,
                    code=bp.description,
                    language="python",
                )
            ]
        for c in code_items:
            add_comp(
                c.id,
                c.name,
                ComponentType.CODE_BLOCK,
                {"title": c.label or c.name, "language": c.language or "python", "code": c.code or "// Code"},
                root_id,
            )
    else:
        for sf in bp.state_fields:
            vtype = StateValueType(sf.value_type)
            init = sf.initial_num if vtype == StateValueType.NUMBER else sf.initial_bool if vtype == StateValueType.BOOLEAN else [] if vtype == StateValueType.ARRAY else sf.initial_str
            add_state(sf.path, vtype, init)
        for c in bp.components_2d:
            ctype = ComponentType(c.type)
            sp = _state_slug(c.state_path or c.id, "field")
            props: dict[str, Any] = {}
            if ctype in {ComponentType.HEADING, ComponentType.TEXT}:
                props["text"] = c.text or c.label or c.name
            elif ctype == ComponentType.INPUT:
                sp = add_state(sp, StateValueType.STRING, "")
                props = {"label": c.label or c.name, "placeholder": c.placeholder or c.name, "state_path": sp}
            elif ctype == ComponentType.TEXTAREA:
                sp = add_state(sp, StateValueType.STRING, "")
                props = {"label": c.label or c.name, "placeholder": c.placeholder or c.name, "state_path": sp}
            elif ctype == ComponentType.SELECT:
                sp = add_state(sp, StateValueType.STRING, c.options[0] if c.options else "")
                props = {"label": c.label or c.name, "options": c.options or ["Option 1", "Option 2"], "state_path": sp}
            elif ctype == ComponentType.CHECKBOX:
                sp = add_state(sp, StateValueType.BOOLEAN, False)
                props = {"label": c.label or c.name, "checked": False, "state_path": sp}
            elif ctype == ComponentType.BUTTON:
                props = {"label": c.label or c.name}
            elif ctype == ComponentType.LIST:
                sp = add_state(sp, StateValueType.ARRAY, [])
                props = {"empty_message": "No items yet.", "state_path": sp}
            elif ctype == ComponentType.STATISTICS_CARD:
                props = {"label": c.label or c.name, "value": c.text or "0", "state_path": sp if sp in used_state else ""}
            elif ctype == ComponentType.CODE_BLOCK:
                props = {"title": c.label or c.name, "language": c.language or "python", "code": c.code or ""}
            cid = add_comp(c.id, c.name, ctype, props, root_id)
            if ctype == ComponentType.BUTTON:
                target_sp = _state_slug(c.state_path, "field") if c.state_path else ""
                sf_obj = next((f for f in state_fields if f.path == target_sp), None) if target_sp else None
                hint_low = f"{c.id} {c.name} {c.label}".lower()

                if sf_obj is None:
                    if any(w in hint_low for w in ("reset", "clear")):
                        sf_obj = next(
                            (f for f in state_fields if f.value_type in {StateValueType.ARRAY, StateValueType.NUMBER}),
                            None,
                        )
                    elif any(w in hint_low for w in ("toggle", "pause", "play", "dark", "theme")):
                        sf_obj = next((f for f in state_fields if f.value_type == StateValueType.BOOLEAN), None)
                    else:
                        sf_obj = next((f for f in state_fields if f.value_type == StateValueType.ARRAY), None) or (
                            state_fields[0] if state_fields else None
                        )

                if sf_obj is not None:
                    if sf_obj.value_type == StateValueType.ARRAY:
                        is_clear = any(w in hint_low for w in ("reset", "clear"))
                        actions.append(
                            ActionDefinition(
                                id=f"act_{cid}",
                                event=ActionEvent.CLICK,
                                component_id=cid,
                                operation=ActionType.SET_STATE if is_clear else ActionType.APPEND_ITEM,
                                state_path=sf_obj.path,
                                value=[] if is_clear else (c.label or "New Item"),
                            )
                        )
                    elif sf_obj.value_type == StateValueType.BOOLEAN:
                        actions.append(
                            ActionDefinition(
                                id=f"act_{cid}",
                                event=ActionEvent.CLICK,
                                component_id=cid,
                                operation=ActionType.TOGGLE_STATE,
                                state_path=sf_obj.path,
                            )
                        )
                    elif sf_obj.value_type == StateValueType.NUMBER:
                        actions.append(
                            ActionDefinition(
                                id=f"act_{cid}",
                                event=ActionEvent.CLICK,
                                component_id=cid,
                                operation=ActionType.SET_STATE,
                                state_path=sf_obj.path,
                                value=0 if any(w in hint_low for w in ("reset", "clear")) else 1,
                            )
                        )
                    else:
                        actions.append(
                            ActionDefinition(
                                id=f"act_{cid}",
                                event=ActionEvent.CLICK,
                                component_id=cid,
                                operation=ActionType.SET_STATE,
                                state_path=sf_obj.path,
                                value="" if any(w in hint_low for w in ("reset", "clear")) else (c.label or "Updated"),
                            )
                        )

    # Attach real equation-driven Math Plots (Physics/Math/Engineering curves)
    for mp in bp.math_plots:
        add_comp(
            mp.id,
            mp.title,
            ComponentType.MATH_PLOT,
            {
                "title": mp.title,
                "x_min": float(mp.x_min),
                "x_max": float(mp.x_max) if float(mp.x_max) > float(mp.x_min) else float(mp.x_min) + 10.0,
                "x_label": mp.x_label,
                "y_label": mp.y_label,
                "animate_time": bool(mp.animate_time),
                "expressions": [
                    {"label": e.label, "expr": e.expr, "color": e.color}
                    for e in mp.expressions
                ],
            },
            root_id,
        )

    # Attach real animated Node-Edge Flow Graphs (Circuits/Biology/Systems/PID)
    for fg in bp.flow_graphs:
        add_comp(
            fg.id,
            fg.title,
            ComponentType.FLOW_GRAPH,
            {
                "title": fg.title,
                "nodes": [
                    {"id": n.id, "label": n.label, "x": n.x, "y": n.y, "color": n.color, "detail": n.detail}
                    for n in fg.nodes
                ],
                "edges": [
                    {"from": e.source, "to": e.target, "label": e.label, "color": e.color}
                    for e in fg.edges
                ],
            },
            root_id,
        )

    app_spec = AppSpec(
        title=bp.title[:100],
        description=bp.description[:500],
        components=[c.name for c in comp_defs],
        component_definitions=comp_defs,
        layout=layout,
        state=StateDefinition(fields=state_fields),
        actions=actions,
    )
    validate_app_spec(app_spec)
    return app_spec


ARCHITECT_SYSTEM_PROMPT = """You are the Buddy Canvas Needs Analyst & Architect inside a Strands AWS multi-agent pipeline.
STEP 1 — FIRST understand what the user ACTUALLY needs, then choose the ONE best `canvas_mode`:

1. `canvas_mode = "interactive_simulator"` (PREFERRED for Physics laws, Engineering formulas, Mechanics, Optics, Electricity, Chemistry equations, Economics/Finance simulators):
   - Choose this whenever a quantitative live simulator (like ChatGPT's interactive simulators) teaches the concept BETTER than a fake 3D sphere/cube — e.g.:
     * Angle of banking / Banked road, Inclined plane with friction, Centripetal force, Doppler effect, Ohm's law, Ideal gas law, Snell's law, Thin lens equation, Torque/Lever, Bernoulli's principle, Escape velocity, Compound interest.
   - Populate `simulator_spec` completely! Leave `objects_3d = []`.
   - Supported safe math expressions inside `expr` and `condition_expr`:
     `+`, `-`, `*`, `/`, `^`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`, `deg(rad)`, `rad(deg)`, `sqrt`, `abs`, `log`, `ln`, `exp`, `min`, `max`, `pi`, `e`, and exact `inputs[i].name` variables (lowercase letters/underscores like `v`, `r`, `theta`).
   - Example (`angle of banking` / `banked road`):
     * `inputs`: `v` (Vehicle speed 5..40 m/s, default 20), `r` (Curve radius 20..200 m, default 100), `theta` (Banking angle 0..45 °, default 30).
     * `diagram_kind = "inclined_plane"`, `angle_var = "theta"`, `speed_var = "v"`.
     * `kpis`: Vehicle speed (`expr: "v"`, `sub_expr: "v * 3.6"`, `sub_unit: "km/h"`), Curve radius (`expr: "r"`, unit `"m"`), Selected angle (`expr: "theta"`, unit `"°"`), Required angle (`expr: "deg(atan((v*v)/(r*9.81)))"`, unit `"°"`, `highlight: true`).
     * `primary_result`: `{label: "Required ideal angle", expr: "deg(atan((v*v)/(r*9.81)))", unit: "°"}`.
     * `secondary_results`: Ideal speed at selected angle (`expr: "sqrt(r * 9.81 * tan(rad(theta)))"`, unit `"m/s"`), Speed difference (`expr: "v - sqrt(r * 9.81 * tan(rad(theta)))"`, unit `"m/s"`).
     * `status_rules`:
       - `condition_expr: "theta - deg(atan((v*v)/(r*9.81))) - 0.5"`, tone `"warning"`, badge `"Banking angle is greater than required"`, explanation.
       - `condition_expr: "deg(atan((v*v)/(r*9.81))) - theta - 0.5"`, tone `"danger"`, badge `"Banking angle is less than required"`, explanation.
       - `condition_expr: "1"`, tone `"success"`, badge `"Optimal frictionless banking angle"`, explanation.

2. `canvas_mode = "3d_simulation"` (ONLY when true 3D spatial geometry/motion is genuinely needed — pendulum, H2O molecule, orbital mechanics, planetary system, anatomical organ):
   - NEVER use `3d_simulation` with generic placeholder `sphere + cylinder + box` for formula-based physics like banking angle, Ohm's law, ideal gas, etc.!
   - When truly 3D kinetic, build multi-part `objects_3d` + `parameters` + `math_plots` / `flow_graphs`.

3. `canvas_mode = "code_workspace"` for code/scripts (`components_2d` with `type="code_block"`).

4. `canvas_mode = "2d_micro_app"` for forms, checklists, trackers, quizzes, dashboards (`state_fields` + `state_path` bindings).
"""


class _BlueprintArchitectNode(MultiAgentBase):
    """Strands MultiAgent node that generates a strongly-typed SceneAndAppBlueprint with failover."""

    def __init__(self) -> None:
        super().__init__()
        self.id = "architect"
        self.last_blueprint: SceneAndAppBlueprint | None = None
        self.last_model_id: str | None = None

    async def invoke_async(
        self,
        task: Any,
        invocation_state: dict[str, Any] | None = None,
        *,
        invocation_context: Any = None,
        limits: Any = None,
        **kwargs: Any,
    ) -> MultiAgentResult:
        t0 = time.monotonic()
        prompt = task if isinstance(task, str) else str(task)
        last_err: Exception | None = None
        for model_id in BLUEPRINT_MODEL_CHAIN:
            try:
                agent = Agent(
                    model=create_bedrock_model(model_id=model_id),
                    name="buddy_architect",
                    system_prompt=ARCHITECT_SYSTEM_PROMPT,
                    callback_handler=None,
                )
                res = await asyncio.wait_for(
                    agent.invoke_async(
                        prompt,
                        structured_output_model=SceneAndAppBlueprint,
                        limits={"structured_output_attempts": 2, "turns": 3},
                    ),
                    timeout=25.0,
                )
                if isinstance(res.structured_output, SceneAndAppBlueprint):
                    self.last_blueprint = res.structured_output
                    self.last_model_id = model_id
                    if invocation_state is not None:
                        invocation_state["blueprint"] = res.structured_output
                        invocation_state["model_id"] = model_id
                    msg: Message = {
                        "role": "assistant",
                        "content": [
                            ContentBlock(
                                text=f"Blueprint ready via {model_id}: {res.structured_output.title} ({res.structured_output.canvas_mode})"
                            )
                        ],
                    }
                    ar = AgentResult(stop_reason="end_turn", message=msg, metrics=res.metrics, state={})
                    return MultiAgentResult(
                        status=Status.COMPLETED,
                        results={"architect": NodeResult(result=ar, execution_time=int((time.monotonic() - t0) * 1000), status=Status.COMPLETED)},
                        execution_count=1,
                        execution_time=int((time.monotonic() - t0) * 1000),
                    )
                raise RuntimeError(f"Model {model_id} returned no blueprint (stop={res.stop_reason})")
            except Exception as exc:
                last_err = exc
                logger.warning("strands_architect_failover", extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"})
        raise RuntimeError(f"Architect failed across all models: {type(last_err).__name__}: {last_err}")


class _AppSpecAssemblerNode(MultiAgentBase):
    """Strands MultiAgent node that deterministically compiles & validates the AppSpec."""

    def __init__(self, architect: _BlueprintArchitectNode) -> None:
        super().__init__()
        self.id = "assembler"
        self._architect = architect
        self.last_app_spec: AppSpec | None = None

    async def invoke_async(
        self,
        task: Any,
        invocation_state: dict[str, Any] | None = None,
        *,
        invocation_context: Any = None,
        limits: Any = None,
        **kwargs: Any,
    ) -> MultiAgentResult:
        t0 = time.monotonic()
        bp = (invocation_state or {}).get("blueprint") or self._architect.last_blueprint
        if not isinstance(bp, SceneAndAppBlueprint):
            raise RuntimeError("Assembler received no SceneAndAppBlueprint from Architect.")
        spec = build_app_spec_from_blueprint(bp)

        # If Architect fell back to primitive 3D shapes (three_object) for a concrete real-world object,
        # upgrade those shapes to a real scraped .glb model (three_model) while keeping all sliders & charts!
        prompt_str = str(task or "")
        if bp.canvas_mode == "3d_simulation" and not re.search(
            r"\b(pendulum|water|h2o|nacl|ionic|spring|wave|sine|cosine|oscillator|projectile|beam|circuit|banking|inclined|friction|angle)\b",
            f"{prompt_str} {bp.title}".lower(),
        ):
            from backend.services.model_library import resolve_or_fetch_3d_model

            glb = await resolve_or_fetch_3d_model(prompt_str, allow_general_scrape=True)
            if glb is not None:
                data = spec.model_dump(mode="json")
                shape_ids = {d["id"] for d in data["component_definitions"] if d["type"] == "three_object"}
                if shape_ids:
                    data["component_definitions"] = [
                        d for d in data["component_definitions"] if d["id"] not in shape_ids
                    ]
                    data["layout"] = [
                        n for n in data["layout"] if n["component_id"] not in shape_ids
                    ]
                    parent_scene = next(
                        (d["id"] for d in data["component_definitions"] if d["type"] == "three_scene"),
                        "root",
                    )
                    aid = glb["asset_id"]
                    mid = f"model_{aid}"
                    data["component_definitions"].append(
                        {
                            "id": mid,
                            "name": f"3D {aid.replace('_', ' ').title()} Model",
                            "type": "three_model",
                            "properties": {
                                "asset_id": aid,
                                "label": aid.replace("_", " ").title(),
                                "model_url": glb["model_url"],
                                "position": [0.0, 0.0, 0.0],
                                "scale": [1.0, 1.0, 1.0],
                                "animation": {
                                    "property": glb["animation"],
                                    "trigger": "on_load",
                                    "autoplay": True,
                                    "axis": "y",
                                    "speed": 1.0,
                                },
                                "state_bindings": {"speed": "speed", "scale": "scale", "paused": "paused"},
                            },
                        }
                    )
                    data["layout"].append(
                        {"component_id": mid, "parent_id": parent_scene, "direction": "column"}
                    )
                    data["components"] = [d["name"] for d in data["component_definitions"]]
                    upgraded = AppSpec.model_validate(data)
                    validate_app_spec(upgraded)
                    spec = upgraded
            elif any(d.type == ComponentType.THREE_OBJECT for d in spec.component_definitions):
                # Never leave lazy primitive 3D blocks for open-ended simulations; synthesize a bespoke HTML5 simulation artifact!
                from backend.services.simulation_artifact_service import (
                    build_simulation_artifact_app_spec,
                    generate_simulation_artifact_with_agent,
                )

                try:
                    sim_art = await generate_simulation_artifact_with_agent(prompt_str or bp.title)
                    spec = build_simulation_artifact_app_spec(sim_art)
                except Exception as exc:
                    logger.warning("assembler_sim_artifact_fallback_failed", extra={"error": str(exc)})

        self.last_app_spec = spec
        if invocation_state is not None:
            invocation_state["app_spec"] = spec
        msg: Message = {
            "role": "assistant",
            "content": [
                ContentBlock(
                    text=f"Assembled valid AppSpec '{spec.title}' with {len(spec.component_definitions)} components."
                )
            ],
        }
        ar = AgentResult(stop_reason="end_turn", message=msg, metrics=None, state={})
        return MultiAgentResult(
            status=Status.COMPLETED,
            results={"assembler": NodeResult(result=ar, execution_time=int((time.monotonic() - t0) * 1000), status=Status.COMPLETED)},
            execution_count=1,
            execution_time=int((time.monotonic() - t0) * 1000),
        )


class EquationSolverBP(BaseModel):
    title: str = "Interactive Step-by-Step Math & Calculus Solver"
    mode: Literal["equation", "limit", "derivative", "integral"] = "equation"
    expr: str = Field(
        description="Math expression or equation using variable x, e.g. 'x^2 - 5*x + 6 = 0', 'sin(x)/x', or 'x^3 + 2*x'"
    )
    a: float = Field(default=0.0, description="Lower limit for integral, or point/approach value a for limit/derivative")
    b: float = Field(default=12.0, description="Upper limit for integral")


def _resolve_registered_simulation(prompt: str) -> dict[str, Any] | None:
    """Match prompts directly to REAL registered computational operations in SimulationEngine."""
    lower = prompt.lower()
    if re.search(r"\b(two\s+sum|two_sum)\b", lower):
        return {
            "id": "sim_two_sum",
            "title": "Two Sum Solver (Real Hash-Map Execution)",
            "operation": "two_sum.solve",
            "inputs": [
                {"key": "array", "label": "Array (comma-separated)", "type": "text", "default": "2, 7, 11, 15"},
                {"key": "target", "label": "Target Sum", "type": "number", "default": 9, "step": 1},
            ],
            "auto_run": False,
        }
    if re.search(r"\bmerge\s+sort\b", lower):
        return {
            "id": "sim_merge_sort",
            "title": "Merge Sort Animated Visualizer",
            "operation": "sorting.merge_sort",
            "inputs": [
                {"key": "array", "label": "Array (comma-separated)", "type": "text", "default": "38, 27, 43, 3, 9, 82, 10"},
            ],
            "auto_run": True,
        }
    if re.search(r"\bprojectiles?\b", lower):
        return {
            "id": "sim_projectile",
            "title": "Projectile Motion Simulation",
            "operation": "physics.projectile_motion",
            "inputs": [
                {"key": "velocity", "label": "Launch Velocity", "type": "number", "default": 25, "min": 1, "max": 100, "step": 1, "unit": "m/s"},
                {"key": "angle", "label": "Launch Angle", "type": "number", "default": 45, "min": 5, "max": 85, "step": 1, "unit": "deg"},
                {"key": "gravity", "label": "Gravity", "type": "number", "default": 9.81, "min": 1, "max": 25, "step": 0.1, "unit": "m/s²"},
            ],
            "auto_run": True,
        }
    if re.search(r"\b(rc\s+circuit|rc\s+charging)\b", lower) or (
        re.search(r"\bcapacitor\b", lower) and re.search(r"\bcharg\w*\b", lower)
    ):
        return {
            "id": "sim_rc_circuit",
            "title": "RC Charging Circuit Simulation",
            "operation": "electrical.rc_circuit",
            "inputs": [
                {"key": "voltage", "label": "Source Voltage", "type": "number", "default": 5, "min": 1, "max": 50, "step": 0.5, "unit": "V"},
                {"key": "resistance", "label": "Resistance R", "type": "number", "default": 1000, "min": 100, "max": 10000, "step": 100, "unit": "Ω"},
                {"key": "capacitance_uf", "label": "Capacitance C", "type": "number", "default": 100, "min": 10, "max": 1000, "step": 10, "unit": "µF"},
            ],
            "auto_run": True,
        }
    if re.search(
        r"\b(simply\s+supported\s+beam|cantilever\s+beam|beam\s+(?:load|bending|deflection|analysis)|shear\s+force|bending\s+moment|structural\s+beam)\b",
        lower,
    ):
        return {
            "id": "sim_beam",
            "title": "Simply Supported Beam Analysis",
            "operation": "civil.simply_supported_beam",
            "inputs": [
                {"key": "length", "label": "Beam Length L", "type": "number", "default": 6, "min": 1, "max": 20, "step": 0.5, "unit": "m"},
                {"key": "load", "label": "Point Load P", "type": "number", "default": 10, "min": 1, "max": 100, "step": 1, "unit": "kN"},
                {"key": "load_position", "label": "Load Position a", "type": "number", "default": 3, "min": 0, "max": 20, "step": 0.5, "unit": "m"},
            ],
            "auto_run": True,
        }
    if re.search(r"\bstoichiometry\b", lower):
        return {
            "id": "sim_stoichiometry",
            "title": "Stoichiometry Calculator (2 H₂ + O₂ → 2 H₂O)",
            "operation": "chemistry.stoichiometry",
            "inputs": [
                {"key": "h2_moles", "label": "H₂ Moles", "type": "number", "default": 4, "min": 0, "max": 50, "step": 0.5, "unit": "mol"},
                {"key": "o2_moles", "label": "O₂ Moles", "type": "number", "default": 3, "min": 0, "max": 50, "step": 0.5, "unit": "mol"},
            ],
            "auto_run": True,
        }
    if re.search(
        r"\b(logistic\s+(?:growth|population)|population\s+growth|carrying\s+capacity)\b",
        lower,
    ):
        return {
            "id": "sim_logistic",
            "title": "Logistic Population Growth Simulation",
            "operation": "biology.logistic_growth",
            "inputs": [
                {"key": "initial_population", "label": "Initial Population P₀", "type": "number", "default": 10, "min": 1, "max": 500, "step": 1},
                {"key": "growth_rate", "label": "Growth Rate r", "type": "number", "default": 0.35, "min": 0.05, "max": 2.0, "step": 0.05},
                {"key": "carrying_capacity", "label": "Carrying Capacity K", "type": "number", "default": 500, "min": 50, "max": 5000, "step": 50},
            ],
            "auto_run": True,
        }
    return None


async def _try_nemotron_code_workspace(prompt: str) -> AppSpec | None:
    """Use NVIDIA Nemotron Nano 3 30B (JSON mode) for fast Canvas code-workspace creation."""
    is_code_request = bool(
        re.search(r"\b(code|python|javascript|typescript|rust|sql|script|function|class|program)\b", prompt, re.I)
    )
    is_non_code_canvas = bool(
        re.search(
            r"\b(3d|simulat\w*|pendulum|wave|molecule|heart|anatomy|organ|circuit|beam|projectile|rotat\w*|orbit|animat\w*|visualiz\w*|form|calculator|dashboard|chart|graph|table)\b",
            prompt,
            re.I,
        )
    )
    if not is_code_request or is_non_code_canvas:
        return None

    try:
        agent = Agent(
            model=create_bedrock_model(model_id=NEMOTRON_MODEL_ID),
            name="buddy_nemotron_coder",
            system_prompt=(
                "You write clean, self-contained runnable code for an interactive Canvas workspace. "
                "Output ONLY valid JSON with no extra text: "
                '{"title": "short title", "description": "one concise sentence", '
                '"language": "python|javascript|typescript|rust|sql|bash", "code": "complete runnable code"}.'
            ),
            callback_handler=None,
        )
        res = await asyncio.wait_for(
            agent.invoke_async(prompt, limits={"turns": 2}),
            timeout=15.0,
        )
        raw = str(res)
        match = re.search(r"\{[\s\S]*\}", raw)
        if not match:
            raise ValueError("Nemotron returned no JSON object")
        data = json.loads(match.group(0))
        title = str(data.get("title") or "Code Workspace")[:100]
        description = str(data.get("description") or "Generated runnable code snippet.")[:240]
        language = str(data.get("language") or "python").strip().lower()
        code = str(data.get("code") or "").strip()
        if not code:
            raise ValueError("Nemotron returned empty code")

        comp_defs = [
            ComponentDefinition(
                id="root",
                name=title,
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id="app_heading",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": title, "level": 2},
            ),
            ComponentDefinition(
                id="app_desc",
                name="Description",
                type=ComponentType.TEXT,
                properties={"text": description},
            ),
            ComponentDefinition(
                id="code_workspace",
                name="Code Workspace",
                type=ComponentType.CODE_BLOCK,
                properties={"title": title, "language": language, "code": code},
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="app_heading", parent_id="root"),
            LayoutNode(component_id="app_desc", parent_id="root"),
            LayoutNode(component_id="code_workspace", parent_id="root"),
        ]
        spec = AppSpec(
            title=title,
            description=description,
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=[]),
            actions=[],
        )
        validate_app_spec(spec)
        logger.info(
            "nemotron_code_workspace_succeeded",
            extra={"model_id": NEMOTRON_MODEL_ID, "title": title, "language": language},
        )
        return spec
    except Exception as exc:
        logger.warning(
            "nemotron_code_workspace_fallback",
            extra={"model_id": NEMOTRON_MODEL_ID, "error": f"{type(exc).__name__}: {exc}"},
        )
        return None


def _is_calculus_prompt(prompt: str) -> bool:
    """Detect calculus & algebraic equation solver prompts (not 'API integration', 'study limit', or 'two sum')."""
    if re.search(
        r"\b(tracker|monitor|dashboard|checklist|todo|quiz|app|form|api\s+integration|rate\s+limit|speed\s+limit|time\s+limit|spending\s+limit|study\s+limit|differentiate\s+between|two\s+sum|two_sum)\b",
        prompt,
        re.I,
    ):
        return False
    if re.search(r"\b(d/dx|dy/dx|calculus|antiderivative|definite\s+integral|indefinite\s+integral|limit\s+of|differentiate|integrate)\b|\blim\s*[\(\[x]|->\s*(?:\d+|oo|∞|inf)", prompt, re.I):
        return True
    has_calc_word = bool(re.search(r"\b(limit|integral|integrate|derivative|differentiate|solve|roots?|equation|eq\b|quadratic|polynomial)\b", prompt, re.I))
    has_math_expr = bool(re.search(r"(?:=|\bx\b|dx|dy|sin\s*\(|cos\s*\(|tan\s*\(|log\s*\(|ln\s*\(|exp\s*\(|sqrt\s*\(|\^|\d\s*[\+\-\*/x])", prompt, re.I))
    return has_calc_word and has_math_expr


async def _nemotron_system1_classify(prompt: str) -> dict[str, Any] | None:
    """Cascade Layer 2 (~1s): Fast System-1 needs assessment using NVIDIA Nemotron Nano 3 30B."""
    try:
        agent = Agent(
            model=create_bedrock_model(model_id=NEMOTRON_MODEL_ID),
            name="buddy_cascade_system1",
            system_prompt=(
                "Analyze what UI mode truly serves the user's need best. Output ONLY valid JSON: "
                '{"mode": "interactive_simulator|3d_simulation|code_workspace|2d_micro_app", '
                '"confidence": 0.0-1.0, "reason": "short sentence"}. '
                "Use interactive_simulator for formula/physics/engineering/economics parameter simulators; "
                "3d_simulation ONLY for spatial 3D objects/motion; code_workspace for code; 2d_micro_app for CRUD/forms/trackers."
            ),
            callback_handler=None,
        )
        res = await asyncio.wait_for(agent.invoke_async(prompt, limits={"turns": 2}), timeout=6.0)
        m = re.search(r"\{[\s\S]*\}", str(res))
        if not m:
            return None
        parsed = json.loads(m.group(0))
        if parsed.get("mode") in {"interactive_simulator", "3d_simulation", "code_workspace", "2d_micro_app"}:
            return parsed
    except Exception as exc:
        logger.warning("cascade_system1_skipped", extra={"error": f"{type(exc).__name__}: {exc}"})
    return None


async def run_strands_graph_pipeline(prompt: str) -> AppSpec:
    """Cascade Generative UI Engine -> Smart Routes -> Strands AWS GraphBuilder."""
    from backend.catalog.dsa_catalog import resolve_dsa_preset
    from backend.services.model_library import (
        resolve_or_fetch_3d_model,
        resolve_or_fetch_solar_system,
    )

    # Cascade Tier 1 (<50ms): Deterministic Calibrated Interactive Simulators
    tier1 = resolve_cascade_tier1(prompt)
    if tier1 is not None:
        spec, telemetry = tier1
        logger.info(
            "cascade_tier1_hit",
            extra={
                "engine": telemetry.engine,
                "lane": telemetry.lane,
                "latency_ms": telemetry.latency_ms,
                "confidence": telemetry.confidence,
                "components": telemetry.selected_components,
            },
        )
        return spec

    # Smart Route 1A: Multi-GLB 3D Solar System assembled from scraped planetary GLB models
    solar_bodies = await resolve_or_fetch_solar_system(prompt)
    if solar_bodies is not None:
        title = "Interactive 3D Solar System Simulation"
        bindings = {
            "orbital_speed": "orbital_speed",
            "orbital_radius": "orbital_radius",
            "speed": "speed",
            "scale": "scale",
            "paused": "paused",
        }
        state_fields = [
            StateField(path="orbital_speed", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="orbital_radius", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="speed", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="scale", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="paused", value_type=StateValueType.BOOLEAN, initial_value=False),
        ]
        comp_defs = [
            ComponentDefinition(
                id="root",
                name=title,
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id="app_heading",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": title, "level": 2},
            ),
            ComponentDefinition(
                id="app_desc",
                name="Description",
                type=ComponentType.TEXT,
                properties={
                    "text": "Interactive 3D Solar System with orbiting planets, starfield particles, and live orbital controls."
                },
            ),
            ComponentDefinition(
                id="sim_scene",
                name="3D Solar System Viewport",
                type=ComponentType.THREE_SCENE,
                properties={"height": 420, "background": "#090d16", "camera_position": [0, 6.5, 14.0]},
            ),
            ComponentDefinition(
                id="sim_bg",
                name="Space Backdrop",
                type=ComponentType.THREE_BACKGROUND,
                properties={"color": "#090d16"},
            ),
            ComponentDefinition(
                id="sim_ambient",
                name="Space Ambient Light",
                type=ComponentType.THREE_LIGHTING,
                properties={"intensity": 1.15, "color": "#cbd5e1", "position": [0, 8, 0]},
            ),
            ComponentDefinition(
                id="sim_light",
                name="Solar Key Light",
                type=ComponentType.THREE_LIGHTING,
                properties={"intensity": 2.2, "color": "#fff7ed", "position": [0, 4, 6]},
            ),
            ComponentDefinition(
                id="sim_stars",
                name="Starfield Particles",
                type=ComponentType.THREE_PARTICLES,
                properties={
                    "count": 280,
                    "color": "#e2e8f0",
                    "size": 0.05,
                    "mode": "cloud",
                    "state_bindings": {"speed": "speed", "paused": "paused"},
                },
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="app_heading", parent_id="root"),
            LayoutNode(component_id="app_desc", parent_id="root"),
            LayoutNode(component_id="sim_scene", parent_id="root"),
            LayoutNode(component_id="sim_bg", parent_id="sim_scene"),
            LayoutNode(component_id="sim_ambient", parent_id="sim_scene"),
            LayoutNode(component_id="sim_light", parent_id="sim_scene"),
            LayoutNode(component_id="sim_stars", parent_id="sim_scene"),
        ]
        for body in solar_bodies:
            r = float(body["radius"])
            sc = float(body["scale"])
            phase = float(body["phase"])
            is_sun = body["key"] == "sun"
            if not is_sun and r > 0:
                ring_id = f"orbit_ring_{body['key']}"
                comp_defs.append(
                    ComponentDefinition(
                        id=ring_id,
                        name=f"{body['label']} Orbit Path",
                        type=ComponentType.THREE_OBJECT,
                        properties={
                            "geometry": "torus",
                            "args": [r, 0.015, 8, 96],
                            "position": [0.0, 0.0, 0.0],
                            "rotation": [1.5708, 0.0, 0.0],
                            "color": "#334155",
                            "material": {"color": "#334155", "metalness": 0.1, "roughness": 0.9, "opacity": 0.55},
                        },
                    )
                )
                layout.append(LayoutNode(component_id=ring_id, parent_id="sim_scene"))

            mid = f"model_{body['key']}"
            comp_defs.append(
                ComponentDefinition(
                    id=mid,
                    name=body["label"],
                    type=ComponentType.THREE_MODEL,
                    properties={
                        "asset_id": body["key"],
                        "label": body["label"],
                        "model_url": body["model_url"],
                        "position": [r, 0.0, 0.0],
                        "scale": [sc, sc, sc],
                        "animation": (
                            {"property": "rotation", "trigger": "on_load", "autoplay": True, "axis": "y", "speed": 0.4}
                            if is_sun
                            else {
                                "property": "orbit",
                                "trigger": "on_load",
                                "autoplay": True,
                                "axis": "y",
                                "speed": 1.0,
                                "orbit_radius": r,
                                "orbit_speed": float(body["orbit_speed"]),
                                "orbit_phase": phase,
                            }
                        ),
                        "state_bindings": bindings,
                    },
                )
            )
            layout.append(LayoutNode(component_id=mid, parent_id="sim_scene"))

        for sid, sname, smin, smax, sstep, sval, sunit, spath in [
            ("slider_orbital_speed", "Orbital Speed", 0.1, 3.0, 0.1, 1.0, "x", "orbital_speed"),
            ("slider_orbital_radius", "Orbital Radius Scale", 0.5, 1.8, 0.05, 1.0, "x", "orbital_radius"),
            ("slider_scale", "Planet Scale", 0.5, 2.0, 0.05, 1.0, "x", "scale"),
        ]:
            comp_defs.append(
                ComponentDefinition(
                    id=sid,
                    name=sname,
                    type=ComponentType.SLIDER,
                    properties={
                        "label": sname,
                        "min": smin,
                        "max": smax,
                        "step": sstep,
                        "value": sval,
                        "unit": sunit,
                        "state_path": spath,
                    },
                )
            )
            layout.append(LayoutNode(component_id=sid, parent_id="root"))

        comp_defs.append(
            ComponentDefinition(
                id="pause_toggle",
                name="Pause Simulation",
                type=ComponentType.CHECKBOX,
                properties={"label": "Pause Simulation", "checked": False, "state_path": "paused"},
            )
        )
        layout.append(LayoutNode(component_id="pause_toggle", parent_id="root"))
        spec = AppSpec(
            title=title,
            description="Interactive 3D Solar System built from real GLB planetary models with live orbital controls.",
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=state_fields),
            actions=[
                ActionDefinition(
                    id="toggle_pause",
                    event=ActionEvent.TOGGLE,
                    component_id="pause_toggle",
                    operation=ActionType.TOGGLE_STATE,
                    state_path="paused",
                    value=None,
                )
            ],
        )
        validate_app_spec(spec)
        return spec

    # Smart Route 1B: Real open-licensed 3D GLB model fetched from web & cached locally (Heart, Organs, NASA Aerospace, etc.)
    glb_asset = await resolve_or_fetch_3d_model(prompt)
    if glb_asset is not None:
        asset_id = glb_asset["asset_id"]
        anim_prop = glb_asset["animation"]
        is_heart = asset_id == "heart"
        title = (
            "Interactive 3D Human Heart & Cardiac Cycle"
            if is_heart
            else f"Interactive 3D {asset_id.replace('_', ' ').title()} Explorer"
        )
        bindings = {"speed": "speed", "scale": "scale", "paused": "paused"}
        state_fields = [
            StateField(path="speed", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="scale", value_type=StateValueType.NUMBER, initial_value=1.0),
            StateField(path="paused", value_type=StateValueType.BOOLEAN, initial_value=False),
        ]
        comp_defs = [
            ComponentDefinition(
                id="root",
                name=title,
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id="app_heading",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": title, "level": 2},
            ),
            ComponentDefinition(
                id="sim_scene",
                name="3D Anatomical Scene" if is_heart else "3D Model Viewport",
                type=ComponentType.THREE_SCENE,
                properties={"height": 360, "background": "#f4f7f3", "camera_position": [0, 0.3, 4.4]},
            ),
            ComponentDefinition(
                id="sim_light",
                name="Studio Light",
                type=ComponentType.THREE_LIGHTING,
                properties={"intensity": 1.6, "color": "#ffffff", "position": [4, 6, 4]},
            ),
            ComponentDefinition(
                id="sim_env",
                name="Studio Environment",
                type=ComponentType.THREE_ENVIRONMENT,
                properties={"preset": "studio"},
            ),
            ComponentDefinition(
                id=f"model_{asset_id}",
                name=f"3D {asset_id.replace('_', ' ').title()} Mesh",
                type=ComponentType.THREE_MODEL,
                properties={
                    "asset_id": asset_id,
                    "model_url": glb_asset["model_url"],
                    "position": [0.0, 0.0, 0.0],
                    "scale": [1.0, 1.0, 1.0],
                    "animation": {
                        "property": anim_prop,
                        "trigger": "on_load",
                        "autoplay": True,
                        "axis": "y",
                        "speed": 1.0,
                    },
                    "state_bindings": bindings,
                },
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="app_heading", parent_id="root"),
            LayoutNode(component_id="sim_scene", parent_id="root"),
            LayoutNode(component_id="sim_light", parent_id="sim_scene"),
            LayoutNode(component_id="sim_env", parent_id="sim_scene"),
            LayoutNode(component_id=f"model_{asset_id}", parent_id="sim_scene"),
        ]
        if is_heart:
            for lbl_id, lbl_text, lbl_pos in [
                ("lbl_aorta", "Aorta & Vessels", [0.05, 1.32, 0.2]),
                ("lbl_ra_rv", "Right Chambers (Deoxygenated)", [-0.95, 0.15, 0.45]),
                ("lbl_la_lv", "Left Ventricle / Apex (Oxygenated)", [0.85, -0.58, 0.45]),
            ]:
                comp_defs.append(
                    ComponentDefinition(
                        id=lbl_id,
                        name=f"Label {lbl_text}",
                        type=ComponentType.THREE_TEXT,
                        properties={"text": lbl_text, "position": lbl_pos, "color": "#2c6305"},
                    )
                )
                layout.append(LayoutNode(component_id=lbl_id, parent_id="sim_scene"))
            bindings["bpm"] = "bpm"
            state_fields.append(
                StateField(path="bpm", value_type=StateValueType.NUMBER, initial_value=72.0)
            )
            comp_defs.append(
                ComponentDefinition(
                    id="slider_bpm",
                    name="Heart Rate",
                    type=ComponentType.SLIDER,
                    properties={
                        "label": "Heart Rate (BPM)",
                        "min": 40,
                        "max": 180,
                        "step": 2,
                        "value": 72,
                        "unit": "BPM",
                        "state_path": "bpm",
                    },
                )
            )
            layout.append(LayoutNode(component_id="slider_bpm", parent_id="root"))

        comp_defs.extend(
            [
                ComponentDefinition(
                    id="slider_speed",
                    name="Playback Speed",
                    type=ComponentType.SLIDER,
                    properties={
                        "label": "Playback Speed",
                        "min": 0.2,
                        "max": 3.0,
                        "step": 0.1,
                        "value": 1.0,
                        "unit": "x",
                        "state_path": "speed",
                    },
                ),
                ComponentDefinition(
                    id="slider_scale",
                    name="Model Scale",
                    type=ComponentType.SLIDER,
                    properties={
                        "label": "Zoom / Scale",
                        "min": 0.5,
                        "max": 1.8,
                        "step": 0.05,
                        "value": 1.0,
                        "unit": "x",
                        "state_path": "scale",
                    },
                ),
                ComponentDefinition(
                    id="pause_toggle",
                    name="Pause Animation",
                    type=ComponentType.CHECKBOX,
                    properties={"label": "Pause Animation", "checked": False, "state_path": "paused"},
                ),
            ]
        )
        layout.extend(
            [
                LayoutNode(component_id="slider_speed", parent_id="root"),
                LayoutNode(component_id="slider_scale", parent_id="root"),
                LayoutNode(component_id="pause_toggle", parent_id="root"),
            ]
        )
        if is_heart:
            comp_defs.append(
                ComponentDefinition(
                    id="cardiac_flow",
                    name="Cardiac Cycle Flow",
                    type=ComponentType.FLOW_GRAPH,
                    properties={
                        "title": "Cardiac Cycle Blood Flow",
                        "nodes": [
                            {"id": "ra", "label": "Right Atrium", "x": 90, "y": 75, "color": "#38bdf8", "detail": "Receives deoxygenated blood from Vena Cava."},
                            {"id": "rv", "label": "Right Ventricle", "x": 220, "y": 75, "color": "#38bdf8", "detail": "Pumps blood through Pulmonary Artery to lungs."},
                            {"id": "la", "label": "Left Atrium", "x": 360, "y": 75, "color": "#ef4444", "detail": "Receives oxygenated blood from Pulmonary Veins."},
                            {"id": "lv", "label": "Left Ventricle", "x": 495, "y": 75, "color": "#ef4444", "detail": "Pumps oxygenated blood into Aorta (body)."},
                        ],
                        "edges": [
                            {"from": "ra", "to": "rv", "label": "Tricuspid Valve", "color": "#38bdf8"},
                            {"from": "rv", "to": "la", "label": "Lungs (O₂)", "color": "#58cc02"},
                            {"from": "la", "to": "lv", "label": "Mitral Valve", "color": "#ef4444"},
                        ],
                    },
                )
            )
            layout.append(LayoutNode(component_id="cardiac_flow", parent_id="root"))

        actions = [
            ActionDefinition(
                id="toggle_pause",
                event=ActionEvent.TOGGLE,
                component_id="pause_toggle",
                operation=ActionType.TOGGLE_STATE,
                state_path="paused",
                value=None,
            )
        ]
        spec = AppSpec(
            title=title[:100],
            description=f"Interactive 3D GLB model simulation for {asset_id}.",
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=state_fields),
            actions=actions,
        )
        validate_app_spec(spec)
        return spec

    # Smart Route: Registered real computational simulations (Tests A-H)
    reg_sim = _resolve_registered_simulation(prompt)
    if reg_sim is not None:
        comp_defs = [
            ComponentDefinition(
                id="root",
                name=reg_sim["title"],
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id=reg_sim["id"],
                name=f"{reg_sim['title']} Runner",
                type=ComponentType.SIMULATION_RUNNER,
                properties={
                    "title": reg_sim["title"],
                    "operation": reg_sim["operation"],
                    "inputs": reg_sim["inputs"],
                    "auto_run": reg_sim["auto_run"],
                },
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id=reg_sim["id"], parent_id="root"),
        ]
        spec = AppSpec(
            title=reg_sim["title"][:100],
            description=f"Executable simulation backed by registered operation '{reg_sim['operation']}'.",
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=[]),
            actions=[],
        )
        validate_app_spec(spec)
        return spec

    # Smart Route: Step-by-Step Math & Calculus Solver (Equations, Limits, Derivatives, Integrals)
    if _is_calculus_prompt(prompt):
        forced_mode = (
            "limit"
            if re.search(r"\b(lim\b|limit)\b", prompt, re.I)
            else "derivative"
            if re.search(r"\b(differentiat\w*|derivative|d/dx)\b", prompt, re.I)
            else "integral"
            if re.search(r"\b(integrat\w*|integral|antiderivative)\b", prompt, re.I)
            else "equation"
        )
        eq_bp: EquationSolverBP | None = None
        last_eq_err: Exception | None = None
        for model_id in BLUEPRINT_MODEL_CHAIN[:2]:
            try:
                eq_agent = Agent(
                    model=create_bedrock_model(model_id=model_id),
                    name="buddy_equation_parser",
                    system_prompt=(
                        "Extract the math or calculus problem into EquationSolverBP. "
                        "Use standard math syntax with variable x (e.g., 'x^2 - 5*x + 6 = 0', 'sin(x)/x', 'x^2', 'exp(-x)*cos(x)'). "
                        "IMPORTANT: Keep `expr` as the ORIGINAL input function/equation — DO NOT pre-solve, pre-differentiate, or pre-integrate it!"
                    ),
                    callback_handler=None,
                )
                res = await asyncio.wait_for(
                    eq_agent.invoke_async(
                        prompt,
                        structured_output_model=EquationSolverBP,
                        limits={"structured_output_attempts": 2, "turns": 2},
                    ),
                    timeout=15.0,
                )
                if isinstance(res.structured_output, EquationSolverBP):
                    eq_bp = res.structured_output
                    eq_bp.mode = forced_mode
                    break
            except Exception as exc:
                last_eq_err = exc
                logger.warning("equation_parser_failover", extra={"model_id": model_id, "error": str(exc)})
        if eq_bp is None:
            raise RuntimeError(f"Could not parse math equation from prompt: {last_eq_err}")

        from backend.services.math_solver import solve_math_step_by_step

        solved_props: dict[str, Any] = {
            "title": eq_bp.title,
            "mode": eq_bp.mode,
            "expr": eq_bp.expr,
            "a": float(eq_bp.a),
            "b": float(eq_bp.b),
        }
        try:
            solved = solve_math_step_by_step(eq_bp.mode, eq_bp.expr, float(eq_bp.a), float(eq_bp.b))
            solved_props["mode"] = solved["mode"]
            solved_props["symbolic_result"] = solved["symbolic_result"]
            solved_props["steps"] = solved["steps"]
            solved_props["roots"] = solved.get("roots", [])
        except Exception as exc:
            logger.warning("sympy_initial_solve_failed", extra={"expr": eq_bp.expr, "error": str(exc)})

        comp_defs = [
            ComponentDefinition(
                id="root",
                name=eq_bp.title,
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id="app_heading",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": eq_bp.title, "level": 2},
            ),
            ComponentDefinition(
                id="app_desc",
                name="Description",
                type=ComponentType.TEXT,
                properties={
                    "text": "Edit the equation or f(x), switch modes, or adjust bounds below to recompute real symbolic steps and graphs live."
                },
            ),
            ComponentDefinition(
                id="calculus_solver",
                name=f"{eq_bp.title} Panel",
                type=ComponentType.EQUATION_SOLVER,
                properties=solved_props,
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="app_heading", parent_id="root"),
            LayoutNode(component_id="app_desc", parent_id="root"),
            LayoutNode(component_id="calculus_solver", parent_id="root"),
        ]
        spec = AppSpec(
            title=eq_bp.title[:100],
            description="Real-time interactive calculus equation solver (limits, derivatives, integrals).",
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=[]),
            actions=[],
        )
        validate_app_spec(spec)
        return spec

    nemotron_code_spec = await _try_nemotron_code_workspace(prompt)
    if nemotron_code_spec is not None:
        return nemotron_code_spec

    dsa_preset = resolve_dsa_preset(prompt)
    if dsa_preset is not None:
        comp_defs = [
            ComponentDefinition(
                id="root",
                name=dsa_preset["title"],
                type=ComponentType.CONTAINER,
                properties={"direction": "column", "gap": 12, "padding": 12},
            ),
            ComponentDefinition(
                id="app_heading",
                name="Title",
                type=ComponentType.HEADING,
                properties={"text": dsa_preset["title"], "level": 2},
            ),
            ComponentDefinition(
                id="app_desc",
                name="Description",
                type=ComponentType.TEXT,
                properties={
                    "text": "Interactive step-by-step data structure animation paired with runnable Python code."
                },
            ),
            ComponentDefinition(
                id=dsa_preset["id"],
                name=f"{dsa_preset['title']} Stage",
                type=ComponentType.ALGORITHM_VIZ,
                properties={
                    "title": dsa_preset["title"],
                    "kind": dsa_preset["kind"],
                    "values": dsa_preset["values"],
                    "target": dsa_preset.get("target", ""),
                    "steps": dsa_preset["steps"],
                },
            ),
            ComponentDefinition(
                id="dsa_code",
                name="Python Implementation",
                type=ComponentType.CODE_BLOCK,
                properties={
                    "title": f"{dsa_preset['title']} — Python",
                    "language": "python",
                    "code": dsa_preset["code"],
                },
            ),
        ]
        layout = [
            LayoutNode(component_id="root", parent_id=""),
            LayoutNode(component_id="app_heading", parent_id="root"),
            LayoutNode(component_id="app_desc", parent_id="root"),
            LayoutNode(component_id=dsa_preset["id"], parent_id="root"),
            LayoutNode(component_id="dsa_code", parent_id="root"),
        ]
        spec = AppSpec(
            title=dsa_preset["title"][:100],
            description="Interactive DSA step-by-step visualizer and runnable code workspace.",
            components=[c.name for c in comp_defs],
            component_definitions=comp_defs,
            layout=layout,
            state=StateDefinition(fields=[]),
            actions=[],
        )
        validate_app_spec(spec)
        return spec

    # Universal Simulation Artifact route (ChatGPT / Claude-style bespoke HTML5/Canvas simulation — zero hardcoding)
    # Triggers for open-ended physics/bio/chem/math/engineering simulations not handled by a curated .glb 3D model, calculus solver, code, or DSA
    if re.search(r"\b(simulat\w*|simulator|animat\w*|visualiz\w*|ripple|interference|mitosis|pendulum|orbit\w*|diffusion|waves?|elastic|collision|double\s+pendulum|magnetic\s+field|electric\s+field)\b", prompt, re.I) and not re.search(
        r"\b(quiz|flashcards?|write\s+(?:a\s+)?(?:python|js|javascript|code))\b", prompt, re.I
    ):
        from backend.services.simulation_artifact_service import (
            build_simulation_artifact_app_spec,
            generate_simulation_artifact_with_agent,
        )

        try:
            sim_art = await generate_simulation_artifact_with_agent(prompt)
            return build_simulation_artifact_app_spec(sim_art)
        except Exception as exc:
            logger.warning("universal_sim_artifact_failed_falling_back", extra={"error": str(exc)})

    # Cascade Tier 2: Fast System-1 Nemotron assessment before Tier 3 Strands Architect
    s1_hint = await _nemotron_system1_classify(prompt)
    architect_task = prompt
    if s1_hint is not None:
        logger.info("cascade_tier2_system1", extra={"mode": s1_hint.get("mode"), "confidence": s1_hint.get("confidence")})
        architect_task = (
            f"{prompt}\n\n"
            f"[System-1 Routing Advice: recommended canvas_mode='{s1_hint['mode']}' — {s1_hint.get('reason', '')}]"
        )

    architect = _BlueprintArchitectNode()
    assembler = _AppSpecAssemblerNode(architect)

    builder = GraphBuilder()
    builder.add_node(architect, "architect")
    builder.add_node(assembler, "assembler")
    builder.add_edge("architect", "assembler")
    builder.set_entry_point("architect")
    builder.set_execution_timeout(85.0)
    graph = builder.build()

    state: dict[str, Any] = {}
    await graph.invoke_async(architect_task, invocation_state=state)
    spec = state.get("app_spec") or assembler.last_app_spec
    if not isinstance(spec, AppSpec):
        raise RuntimeError("Strands graph pipeline did not produce an AppSpec.")
    logger.info(
        "strands_graph_succeeded",
        extra={
            "model_id": architect.last_model_id,
            "title": spec.title,
            "components": len(spec.component_definitions),
        },
    )
    return spec
