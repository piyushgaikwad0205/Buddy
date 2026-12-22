from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any, Literal

from pydantic import Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model
from backend.agents.specialist import (
    _compiler_correction_guidance,
    _normalize_compiler_output,
    _structured_output_error,
    create_specialist_agent,
)
from backend.schemas.agents import (
    ActionDefinition,
    AgentRole,
    AppSpec,
    ComponentDefinition,
    ComponentType,
    StateField,
    StrictModel,
)
from backend.services.validation_service import (
    AppSpecValidationError,
    CONTAINER_TYPES,
    PROPERTY_TYPES,
    validate_app_spec,
)

logger = logging.getLogger(__name__)

CanvasMode = Literal["3d_simulation", "code_workspace", "2d_micro_app"]

ROUTER_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
    "apac.amazon.nova-micro-v1:0",
]

COMPILER_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
    "apac.amazon.nova-micro-v1:0",
]


class ParameterSpec(StrictModel):
    name: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    min_val: float = 0.0
    max_val: float = 100.0
    step: float = 1.0
    default_val: float = 10.0
    unit: str = ""


class RouterDecision(StrictModel):
    canvas_mode: CanvasMode
    domain: str = Field(min_length=1, max_length=64)
    summary: str = Field(min_length=1, max_length=400)
    parameters: list[ParameterSpec] = Field(default_factory=list, max_length=8)


def _heuristic_route(prompt: str) -> RouterDecision:
    lower = prompt.lower()
    if re.search(r"\bpendulum\b", lower):
        return RouterDecision(
            canvas_mode="3d_simulation",
            domain="physics_pendulum",
            summary="Interactive 3D Pendulum simulation with length, gravity, amplitude, and speed controls.",
            parameters=[
                ParameterSpec(name="length", label="Pendulum Length", min_val=0.4, max_val=3.0, step=0.1, default_val=1.5, unit="m"),
                ParameterSpec(name="gravity", label="Gravity", min_val=1.0, max_val=25.0, step=0.1, default_val=9.81, unit="m/s²"),
                ParameterSpec(name="amplitude", label="Initial Angle", min_val=0.1, max_val=1.4, step=0.05, default_val=0.55, unit="rad"),
                ParameterSpec(name="speed", label="Simulation Speed", min_val=0.1, max_val=3.0, step=0.1, default_val=1.0, unit="x"),
            ],
        )
    if re.search(r"\b(water|h2o|molecule|molecular|atom|chemical)\b", lower):
        return RouterDecision(
            canvas_mode="3d_simulation",
            domain="chemistry_molecular",
            summary="Interactive 3D molecular simulation with thermal vibration and speed controls.",
            parameters=[
                ParameterSpec(name="speed", label="Thermal Vibration Speed", min_val=0.1, max_val=3.0, step=0.1, default_val=1.0, unit="x"),
                ParameterSpec(name="amplitude", label="Thermal Amplitude", min_val=0.01, max_val=0.25, step=0.01, default_val=0.06, unit="Å"),
            ],
        )
    if re.search(
        r"\b(simulat\w*|3d|solar|planet|orbit|"
        r"heart|organ|wave|physics|chemistry|biology|gravity|force|velocity|"
        r"circuit|spring|oscillat\w*|crystal|dna|protein|engine|diagram)\b",
        lower,
    ):
        return RouterDecision(
            canvas_mode="3d_simulation",
            domain="science_simulation",
            summary="Interactive 3D simulation with live parameter sliders and telemetry.",
            parameters=[
                ParameterSpec(
                    name="speed",
                    label="Simulation Speed",
                    min_val=0.1,
                    max_val=3.0,
                    step=0.1,
                    default_val=1.0,
                    unit="x",
                ),
                ParameterSpec(
                    name="amplitude",
                    label="Amplitude / Intensity",
                    min_val=0.1,
                    max_val=2.0,
                    step=0.05,
                    default_val=0.6,
                    unit="rad",
                ),
            ],
        )
    if re.search(
        r"\b(code|python|javascript|typescript|rust|sql|algorithm|function|script|snippet|html|css)\b",
        lower,
    ):
        return RouterDecision(
            canvas_mode="code_workspace",
            domain="programming",
            summary="Code workspace with syntax-highlighted code_block and explanation.",
            parameters=[],
        )
    return RouterDecision(
        canvas_mode="2d_micro_app",
        domain="micro_app",
        summary="Interactive 2D micro-app with state-bound inputs and actions.",
        parameters=[],
    )


async def route_prompt(prompt: str) -> RouterDecision:
    """Smart Router: classifies intent into 3d_simulation, code_workspace, or 2d_micro_app.

    Uses instant 0ms deterministic routing for clear simulation/code prompts to keep
    latency minimal, falling back to the fast LLM router only for ambiguous prompts.
    """
    fast_decision = _heuristic_route(prompt)
    if fast_decision.canvas_mode in {"3d_simulation", "code_workspace"}:
        logger.info(
            "smart_router_fast_decision",
            extra={"mode": fast_decision.canvas_mode, "domain": fast_decision.domain},
        )
        return fast_decision

    router_prompt = (
        "Classify this user request for the Buddy Canvas compiler:\n"
        f"USER PROMPT: {prompt}\n\n"
        "Rules:\n"
        "- Choose '3d_simulation' for any physical, chemical, biological, astronomical, "
        "mechanical, or 3D visual simulation/diagram (e.g., pendulum, water formulation/H2O molecule, "
        "heart, solar system, wave, spring, 3D model, animated system).\n"
        "- Choose 'code_workspace' when the user asks to write or show code, algorithms, or scripts.\n"
        "- Choose '2d_micro_app' for forms, trackers, quizzes, dashboards, calculators, or CRUD UIs.\n"
        "- For '3d_simulation', list 2 to 5 accurate adjustable parameters with realistic min_val, max_val, step, default_val, and unit."
    )
    for model_id in ROUTER_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id, max_tokens=512),
                name="buddy_smart_router",
                description="Classifies Canvas mode and extracts simulation parameters",
                system_prompt="You are a precise intent router for an interactive 2D/3D Canvas.",
                callback_handler=None,
            )
            result = await agent.invoke_async(
                router_prompt,
                structured_output_model=RouterDecision,
                limits={"structured_output_attempts": 2, "turns": 3, "output_tokens": 512},
            )
            if isinstance(result.structured_output, RouterDecision):
                logger.info(
                    "smart_router_decision",
                    extra={"model_id": model_id, "mode": result.structured_output.canvas_mode},
                )
                return result.structured_output
        except Exception as exc:
            logger.warning("smart_router_model_failed", extra={"model_id": model_id, "error": str(exc)})
            continue
    return _heuristic_route(prompt)


def _build_enriched_prompt(prompt: str, decision: RouterDecision) -> str:
    if decision.canvas_mode == "3d_simulation":
        param_lines = "\n".join(
            f"- {p.name} ({p.label}): min={p.min_val}, max={p.max_val}, step={p.step}, default={p.default_val} {p.unit}"
            for p in decision.parameters
        ) or "- speed (Simulation Speed): min=0.1, max=3.0, step=0.1, default=1.0 x"
        return (
            f"USER REQUEST: {prompt}\n\n"
            f"SMART ROUTE: 3D INTERACTIVE SIMULATION ({decision.domain})\n"
            "ARCHITECTURAL REQUIREMENTS:\n"
            "1. Root component MUST be a `container` with `direction: 'column'`.\n"
            "2. Include a `heading` and short `text` explaining the simulation.\n"
            "3. Include a `three_scene` component (parent_id=root) containing:\n"
            "   - `three_lighting` (intensity: 1.4, position: [4, 6, 4])\n"
            "   - `three_environment` (preset: 'studio')\n"
            "   - Domain-accurate `three_group` / `three_object` / `three_particles` / `three_text` components!\n"
            "     * Example for pendulum: `three_group` at [0, 1.4, 0] with `animation: {property: 'pendulum', trigger: 'on_load', autoplay: true, speed: 1.0, amplitude: 0.6}` containing a thin cylinder rod and sphere bob below the pivot.\n"
            "     * Example for water molecule (H2O): `three_group` with `animation: {property: 'vibration', trigger: 'on_load', autoplay: true}` containing red Oxygen sphere at [0,0,0], two white Hydrogen spheres at 104.5° angle ([0.95, 0.75, 0] and [-0.95, 0.75, 0]), two bond cylinders, and `three_particles` for electron/thermal motion.\n"
            "   - Bind 3D properties dynamically using `state_bindings` (e.g., `{'speed': 'speed', 'amplitude': 'amplitude', 'length': 'length', 'gravity': 'gravity', 'paused': 'paused'}`).\n"
            "4. Include `slider` components for EACH parameter below, with `properties.state_path` matching `state.fields`:\n"
            f"{param_lines}\n"
            "5. Include a `checkbox` (label='Pause Simulation', state_path='paused') and a `statistics_card` showing a live metric.\n"
            "6. NEVER output a generic 'Add Values' form. Build the actual 3D simulation + parameter sliders."
        )
    if decision.canvas_mode == "code_workspace":
        return (
            f"USER REQUEST: {prompt}\n\n"
            "SMART ROUTE: CODE WORKSPACE\n"
            "Include a root `container`, a `heading`, a brief `text` explanation, and one or more `code_block` "
            "components with `properties: {title, language, code}` containing the complete working code."
        )
    return (
        f"USER REQUEST: {prompt}\n\n"
        "SMART ROUTE: INTERACTIVE 2D MICRO-APP\n"
        "Ensure EVERY `input`, `textarea`, `select`, `checkbox`, and `slider` has `properties.state_path` "
        "pointing to a declared `state.fields` entry, and wire buttons/forms to valid state actions."
    )


def _audit_compiled_spec(spec: AppSpec, decision: RouterDecision) -> list[str]:
    """Critic gate for the agentic loop: verifies the AppSpec actually matches the routed Canvas mode."""
    critiques: list[str] = []
    types = {c.type for c in spec.component_definitions}

    if decision.canvas_mode == "3d_simulation":
        if ComponentType.THREE_SCENE not in types:
            critiques.append("Missing `three_scene` component for a 3D simulation.")
        if ComponentType.THREE_OBJECT not in types:
            critiques.append(
                "Missing visible `three_object` geometry (spheres/cylinders/boxes) inside `three_scene`/`three_group`."
            )
        if ComponentType.SLIDER not in types:
            critiques.append("Missing `slider` parameter controls bound via `state_path` for adjusting simulation parameters.")
    elif decision.canvas_mode == "code_workspace":
        if ComponentType.CODE_BLOCK not in types:
            critiques.append("Missing `code_block` component for a code workspace request.")

    # Ensure interactive inputs have state_path bindings
    declared_paths = {f.path for f in spec.state.fields}
    for comp in spec.component_definitions:
        if comp.type in {ComponentType.INPUT, ComponentType.TEXTAREA, ComponentType.SELECT, ComponentType.SLIDER}:
            sp = comp.properties.get("state_path") or comp.properties.get("bind")
            if not sp or sp not in declared_paths:
                critiques.append(f"Component '{comp.id}' ({comp.type.value}) is missing a valid `properties.state_path` matching state.fields.")
    return critiques


def _ensure_simulation_sliders(spec: AppSpec, decision: RouterDecision) -> AppSpec:
    """Deterministically attach missing parameter sliders for 3D simulations in 0ms."""
    if decision.canvas_mode != "3d_simulation" or not decision.parameters:
        return spec
    has_slider = any(c.type == ComponentType.SLIDER for c in spec.component_definitions)
    if has_slider:
        return spec

    data = spec.model_dump(mode="json")
    root_id = next(
        (n["component_id"] for n in data["layout"] if n.get("parent_id", "") == ""),
        data["component_definitions"][0]["id"],
    )
    existing_ids = {c["id"] for c in data["component_definitions"]}
    existing_paths = {f["path"] for f in data["state"]["fields"]}

    for param in decision.parameters:
        if param.name not in existing_paths:
            data["state"]["fields"].append(
                {
                    "path": param.name,
                    "value_type": "number",
                    "initial_value": param.default_val,
                    "required": False,
                }
            )
            existing_paths.add(param.name)
        slider_id = f"slider_{param.name}"
        if slider_id not in existing_ids:
            data["component_definitions"].append(
                {
                    "id": slider_id,
                    "name": param.label,
                    "type": "slider",
                    "properties": {
                        "label": param.label,
                        "min": param.min_val,
                        "max": param.max_val,
                        "step": param.step,
                        "value": param.default_val,
                        "unit": param.unit,
                        "state_path": param.name,
                    },
                }
            )
            data["layout"].append(
                {
                    "component_id": slider_id,
                    "parent_id": root_id,
                    "direction": "column",
                }
            )
            existing_ids.add(slider_id)

    data["components"] = [c["name"] for c in data["component_definitions"]]
    return AppSpec.model_validate(data)


async def run_agentic_compiler_pipeline(prompt: str) -> AppSpec:
    """Fault-tolerant multi-model agentic loop with Smart Routing and Critic refinement."""
    decision = await route_prompt(prompt)
    enriched_prompt = _build_enriched_prompt(prompt, decision)

    env_model = os.getenv("BEDROCK_MODEL_ID", "").strip()
    if decision.canvas_mode == "3d_simulation" or "gemma" in env_model.lower():
        base_chain = list(COMPILER_MODEL_CHAIN)
    else:
        base_chain = ([env_model] if env_model else []) + COMPILER_MODEL_CHAIN
    model_chain = list(dict.fromkeys(base_chain))

    last_error: Exception | None = None
    best_fallback_spec: AppSpec | None = None
    feedback_errors: list[str] = []

    for model_id in model_chain:
        attempt_prompt = enriched_prompt
        if feedback_errors:
            attempt_prompt = (
                f"{enriched_prompt}\n\n"
                "CRITIC & VALIDATION FEEDBACK TO FIX:\n"
                + "\n".join(f"- {err}" for err in feedback_errors)
                + "\n\n"
                + _compiler_correction_guidance(feedback_errors)
            )
        try:
            agent = create_specialist_agent(AgentRole.COMPILER, model_id=model_id)
            result = await asyncio.wait_for(
                agent.invoke_async(
                    attempt_prompt,
                    structured_output_model=AppSpec,
                    limits={
                        "structured_output_attempts": 2,
                        "turns": 4,
                    },
                ),
                timeout=25.0,
            )
            if not isinstance(result.structured_output, AppSpec):
                details = _structured_output_error(result.message)
                raise RuntimeError(
                    f"Model {model_id} did not return AppSpec"
                    + (f": {details}" if details else "")
                )

            app_spec = _normalize_compiler_output(result.structured_output, prompt)
            app_spec = _ensure_simulation_sliders(app_spec, decision)
            validate_app_spec(app_spec)
            best_fallback_spec = app_spec

            critiques = _audit_compiled_spec(app_spec, decision)
            if critiques:
                logger.warning(
                    "agentic_critic_requested_refinement",
                    extra={"model_id": model_id, "critiques": critiques},
                )
                feedback_errors = critiques
                continue

            logger.info(
                "agentic_pipeline_succeeded",
                extra={"model_id": model_id, "mode": decision.canvas_mode, "components": len(app_spec.component_definitions)},
            )
            return app_spec
        except AppSpecValidationError as exc:
            last_error = exc
            feedback_errors = exc.errors
            logger.warning(
                "agentic_validation_retry",
                extra={"model_id": model_id, "errors": exc.errors},
            )
        except Exception as exc:
            last_error = exc
            logger.warning(
                "agentic_model_failover",
                extra={"model_id": model_id, "error": str(exc)},
            )

    if best_fallback_spec is not None:
        logger.warning("agentic_pipeline_returning_best_validated_spec")
        return best_fallback_spec

    raise RuntimeError(
        f"All models in compiler pipeline failed: {type(last_error).__name__}: {last_error}"
    )


class TypedPropUpdate(StrictModel):
    component_id: str = Field(description="Exact existing component_id to update")
    text: str | None = None
    label: str | None = None
    color: str | None = None
    geometry: Literal["sphere", "cylinder", "box", "cone", "torus", "plane"] | None = None
    position: list[float] | None = None
    rotation: list[float] | None = None
    scale: list[float] | None = None
    animation_property: Literal[
        "none", "pendulum", "vibration", "orbit", "wave", "rotation", "scale", "position", "dissolve", "heartbeat"
    ] | None = None
    animation_speed: float | None = None
    min_val: float | None = None
    max_val: float | None = None
    step: float | None = None
    expr: str | None = None
    a: float | None = None
    b: float | None = None
    code: str | None = None
    language: str | None = None


class TypedAddObject3D(StrictModel):
    id: str = Field(description="Unique lowercase snake_case id")
    name: str
    geometry: Literal["sphere", "cylinder", "box", "cone", "torus", "plane"] = "sphere"
    color: str = "#58cc02"
    position: list[float] = Field(default_factory=lambda: [1.6, 0.0, 0.6])
    rotation: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    args: list[float] = Field(default_factory=list)
    animation_property: Literal[
        "none", "pendulum", "vibration", "orbit", "wave", "rotation", "scale", "position", "dissolve"
    ] = "vibration"


class TypedAddParticles(StrictModel):
    id: str = Field(default="flow_particles", description="Unique lowercase snake_case id")
    name: str = "Flow Particle Stream"
    count: int = Field(default=160, ge=20, le=400)
    color: str = "#ef4444"
    secondary_color: str = "#3b82f6"
    size: float = 0.11
    mode: Literal["cloud", "blood_flow", "stream"] = "stream"


class TypedAddLabel3D(StrictModel):
    id: str
    text: str = Field(max_length=40)
    position: list[float] = Field(default_factory=lambda: [0.0, 1.2, 0.3])
    color: str = "#2c6305"


class TypedAddSlider(StrictModel):
    state_path: str = Field(description="Simple snake_case state name")
    label: str
    min_val: float = 0.0
    max_val: float = 10.0
    step: float = 0.1
    default_val: float = 1.0
    unit: str = ""


class TypedAdd2DComponent(StrictModel):
    id: str
    name: str
    type: Literal["heading", "text", "input", "button", "checkbox", "statistics_card", "code_block"]
    label: str = ""
    text: str = ""
    code: str = ""
    language: str = "python"
    state_path: str = ""


class TypedMutationBlueprint(StrictModel):
    summary: str = Field(min_length=1, max_length=320)
    prop_updates: list[TypedPropUpdate] = Field(default_factory=list)
    add_objects_3d: list[TypedAddObject3D] = Field(default_factory=list)
    add_particles: list[TypedAddParticles] = Field(default_factory=list)
    add_labels_3d: list[TypedAddLabel3D] = Field(default_factory=list)
    add_sliders: list[TypedAddSlider] = Field(default_factory=list)
    add_components_2d: list[TypedAdd2DComponent] = Field(default_factory=list)
    remove_component_ids: list[str] = Field(default_factory=list)


def _slug_id(raw: str, prefix: str = "item") -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{prefix}_{cleaned}".strip("_")
    return cleaned[:60]


def _build_mutation_hitl_details(
    operations: list[dict[str, Any]],
    after_spec: AppSpec,
    summary: str,
) -> dict[str, Any]:
    """Build plain-English HITL explanation, bullet changes, and follow-up suggestions."""
    changes: list[str] = []
    for op in operations:
        kind = op.get("op", "")
        cid = op.get("component_id", "")
        if kind == "add_component":
            comp = op.get("component", {})
            ctype = str(comp.get("type", "component")).replace("_", " ")
            cname = comp.get("name") or cid
            changes.append(f"+ Add {ctype}: {cname} ({cid})")
        elif kind == "update_properties":
            keys = ", ".join(sorted((op.get("properties") or {}).keys()))
            changes.append(f"~ Update '{cid}': {keys or 'properties'}")
        elif kind == "remove_component":
            changes.append(f"- Remove '{cid}'")
        elif kind == "update_state_field":
            sf = op.get("state_field", {})
            changes.append(f"* Add state '{sf.get('path', cid)}' ({sf.get('value_type', 'any')})")

    has_3d = any(c.type.value.startswith("three_") for c in after_spec.component_definitions)
    suggestions = (
        [
            "Add anatomical or component 3D labels",
            "Add a slider to control animation speed or scale",
            "Change lighting or background color",
        ]
        if has_3d
        else [
            "Add a reset or clear button",
            "Update heading or card colors",
            "Add a statistics card to summarize progress",
        ]
    )
    explanation = (
        f"{summary} Approving will apply {len(operations)} atomic change"
        f"{'s' if len(operations) != 1 else ''} while preserving all other components and your current state."
    )
    return {
        "explanation": explanation,
        "changes": changes,
        "suggestions": suggestions,
    }


def _build_preset_mutation(
    preset_id: str, app_spec: AppSpec, app_version: int
) -> dict[str, Any] | None:
    """Deterministically build a multi-part atomic MutationPatch for a curated 3D preset."""
    from backend.catalog.scene3d_catalog import SCENE_3D_PRESETS

    preset = SCENE_3D_PRESETS.get(preset_id)
    if not preset:
        return None
    root_id = next(
        (n.component_id for n in app_spec.layout if n.parent_id == ""),
        app_spec.component_definitions[0].id,
    )
    scene_id = next(
        (c.id for c in app_spec.component_definitions if c.type == ComponentType.THREE_SCENE),
        None,
    )
    existing_ids = {c.id for c in app_spec.component_definitions}
    existing_paths = {f.path for f in app_spec.state.fields}
    ops: list[dict[str, Any]] = []

    if not scene_id:
        scene_id = "sim_scene"
        while scene_id in existing_ids:
            scene_id = f"{scene_id}_2"
        existing_ids.add(scene_id)
        ops.append(
            {
                "op": "add_component",
                "component_id": scene_id,
                "parent_id": root_id,
                "component": {
                    "id": scene_id,
                    "name": "3D Simulation Scene",
                    "type": "three_scene",
                    "properties": {"height": 340, "background": "#fafcf9", "camera_position": [0, 0.6, 5.5]},
                },
            }
        )
        ops.append(
            {
                "op": "add_component",
                "component_id": f"{scene_id}_light",
                "parent_id": scene_id,
                "component": {
                    "id": f"{scene_id}_light",
                    "name": "Key Light",
                    "type": "three_lighting",
                    "properties": {"intensity": 1.5, "color": "#ffffff", "position": [4, 6, 4]},
                },
            }
        )
        ops.append(
            {
                "op": "add_component",
                "component_id": f"{scene_id}_env",
                "parent_id": scene_id,
                "component": {
                    "id": f"{scene_id}_env",
                    "name": "Studio Environment",
                    "type": "three_environment",
                    "properties": {"preset": "studio"},
                },
            }
        )

    bindings: dict[str, str] = {"paused": "paused"}
    for param in preset.get("default_parameters", []):
        sp = param["name"]
        bindings[sp] = sp
        if sp not in existing_paths:
            ops.append(
                {
                    "op": "update_state_field",
                    "component_id": sp,
                    "state_field": {
                        "path": sp,
                        "value_type": "number",
                        "initial_value": param["default_val"],
                        "required": False,
                    },
                }
            )
            existing_paths.add(sp)
        slider_id = f"slider_{sp}"
        if slider_id not in existing_ids:
            ops.append(
                {
                    "op": "add_component",
                    "component_id": slider_id,
                    "parent_id": root_id,
                    "component": {
                        "id": slider_id,
                        "name": param["label"],
                        "type": "slider",
                        "properties": {
                            "label": param["label"],
                            "min": param["min_val"],
                            "max": param["max_val"],
                            "step": param["step"],
                            "value": param["default_val"],
                            "unit": param["unit"],
                            "state_path": sp,
                        },
                    },
                }
            )
            existing_ids.add(slider_id)

    group_id = _slug_id(f"group_{preset_id}", "group")
    idx = 2
    while group_id in existing_ids:
        group_id = f"{_slug_id(f'group_{preset_id}', 'group')}_{idx}"
        idx += 1
    existing_ids.add(group_id)
    ops.append(
        {
            "op": "add_component",
            "component_id": group_id,
            "parent_id": scene_id,
            "component": {
                "id": group_id,
                "name": preset["label"],
                "type": "three_group",
                "properties": {
                    "position": [0.0, 0.0, 0.0],
                    "state_bindings": bindings,
                },
            },
        }
    )

    for obj in preset.get("objects", []):
        oid = _slug_id(obj["id"], "ion")
        c_idx = 2
        while oid in existing_ids:
            oid = f"{_slug_id(obj['id'], 'ion')}_{c_idx}"
            c_idx += 1
        existing_ids.add(oid)
        ops.append(
            {
                "op": "add_component",
                "component_id": oid,
                "parent_id": group_id,
                "component": {
                    "id": oid,
                    "name": obj["name"],
                    "type": "three_object",
                    "properties": {
                        "geometry": obj["geometry"],
                        "color": obj["color"],
                        "position": obj["position"],
                        "rotation": obj["rotation"],
                        "scale": obj["scale"],
                        "args": obj["args"],
                        "material": {"color": obj["color"], "metalness": 0.25, "roughness": 0.3},
                        "animation": {
                            "property": obj["animation_property"],
                            "trigger": "on_load",
                            "autoplay": True,
                            "axis": obj["animation_axis"],
                            "speed": 1.0,
                        },
                        "state_bindings": bindings,
                    },
                },
            }
        )

    label_txt = preset.get("label") or preset.get("group_name") or preset_id
    summary = f"Added articulated {label_txt} with live physics/parameter controls."
    hitl = _build_mutation_hitl_details(ops, app_spec, summary)
    return {
        "base_version": app_version,
        "summary": summary,
        "explanation": hitl["explanation"],
        "changes": hitl["changes"],
        "suggestions": hitl["suggestions"],
        "operations": ops,
    }


async def propose_live_mutation(
    instruction: str, app_spec: AppSpec, app_version: int
) -> dict[str, Any]:
    """Propose targeted, strongly-typed atomic mutations against an existing AppSpec."""
    if not instruction.strip():
        raise ValueError("Mutation instruction must not be blank.")

    # Fast 0ms path: check curated multi-part 3D catalog presets first (e.g., NaCl ionic crystal)
    from backend.catalog.dsa_catalog import resolve_dsa_preset
    from backend.catalog.scene3d_catalog import resolve_catalog_preset

    preset_id = resolve_catalog_preset(f"{instruction} {app_spec.title}")
    if preset_id:
        preset_patch = _build_preset_mutation(preset_id, app_spec, app_version)
        if preset_patch:
            logger.info("live_mutation_catalog_preset", extra={"preset_id": preset_id})
            return preset_patch

    # Fast real-GLB path when mutating a 3D scene to add OR swap/replace a concrete 3D model
    scene_id_existing = next(
        (c.id for c in app_spec.component_definitions if c.type == ComponentType.THREE_SCENE),
        None,
    )
    sim_art_comp = next(
        (c for c in app_spec.component_definitions if c.type == ComponentType.SIMULATION_ARTIFACT),
        None,
    )
    if sim_art_comp is not None and not re.search(r"\b(3d\s+model|glb)\b", instruction, re.I):
        from backend.services.simulation_artifact_service import mutate_simulation_artifact_with_agent

        updated_art = await mutate_simulation_artifact_with_agent(
            str(sim_art_comp.properties.get("title", app_spec.title)),
            str(sim_art_comp.properties.get("html", "")),
            instruction,
        )
        ops = [
            {
                "op": "update_properties",
                "component_id": sim_art_comp.id,
                "properties": {
                    "title": updated_art.title,
                    "subtitle": updated_art.subtitle,
                    "html": updated_art.html,
                },
            }
        ]
        summary = f"Updated interactive simulation: {updated_art.title}"
        hitl = _build_mutation_hitl_details(ops, app_spec, summary)
        return {
            "base_version": app_version,
            "summary": summary,
            "explanation": hitl["explanation"],
            "changes": hitl["changes"],
            "suggestions": hitl["suggestions"],
            "operations": ops,
        }
    existing_model_comp = next(
        (c for c in app_spec.component_definitions if c.type == ComponentType.THREE_MODEL),
        None,
    )
    wants_add_3d = bool(re.search(r"\badd\b", instruction, re.I))
    wants_swap_3d = bool(
        existing_model_comp is not None
        and re.search(r"\b(replace|swap|switch|change\s+(?:the\s+)?(?:3d\s+)?model\s+to)\b", instruction, re.I)
    )
    if (
        scene_id_existing
        and (wants_add_3d or wants_swap_3d)
        and not re.search(r"\b(blood|flow|particles?|labels?|slider|speed|color|scale|size|orbit|ring|rotate|rotation|position|move)\b", instruction, re.I)
    ):
        from backend.services.model_library import resolve_or_fetch_3d_model

        glb_asset = await resolve_or_fetch_3d_model(f"{instruction} {app_spec.title}", allow_general_scrape=True)
        if glb_asset is not None:
            aid = glb_asset["asset_id"]
            label_title = aid.replace("_", " ").title()
            if wants_swap_3d and existing_model_comp is not None:
                ops = [
                    {
                        "op": "update_properties",
                        "component_id": existing_model_comp.id,
                        "properties": {
                            "asset_id": aid,
                            "label": label_title,
                            "model_url": glb_asset["model_url"],
                        },
                    }
                ]
                summary = f"Replaced 3D model '{existing_model_comp.id}' with web-scraped {label_title} (.glb)."
                hitl = _build_mutation_hitl_details(ops, app_spec, summary)
                return {
                    "base_version": app_version,
                    "summary": summary,
                    "explanation": hitl["explanation"],
                    "changes": hitl["changes"],
                    "suggestions": hitl["suggestions"],
                    "operations": ops,
                }
            existing_ids = {c.id for c in app_spec.component_definitions}
            cid = f"model_{aid}"
            idx = 2
            while cid in existing_ids:
                cid = f"model_{aid}_{idx}"
                idx += 1
            existing_models = sum(1 for c in app_spec.component_definitions if c.type == ComponentType.THREE_MODEL)
            offset_x = 2.6 + (existing_models % 3) * 1.4
            ops = [
                {
                    "op": "add_component",
                    "component_id": cid,
                    "parent_id": scene_id_existing,
                    "component": {
                        "id": cid,
                        "name": f"3D {label_title}",
                        "type": "three_model",
                        "properties": {
                            "asset_id": aid,
                            "label": label_title,
                            "model_url": glb_asset["model_url"],
                            "position": [offset_x, 0.0, 0.0],
                            "scale": [0.45, 0.45, 0.45],
                            "animation": {
                                "property": glb_asset["animation"],
                                "trigger": "on_load",
                                "autoplay": True,
                                "axis": "y",
                                "speed": 0.8,
                            },
                            "state_bindings": {"speed": "speed", "scale": "scale", "paused": "paused"},
                        },
                    },
                }
            ]
            summary = f"Added web-scraped 3D {label_title} GLB model to the scene."
            hitl = _build_mutation_hitl_details(ops, app_spec, summary)
            return {
                "base_version": app_version,
                "summary": summary,
                "explanation": hitl["explanation"],
                "changes": hitl["changes"],
                "suggestions": hitl["suggestions"],
                "operations": ops,
            }

    # Fast 0ms path: check DSA step-by-step animation presets (instruction OR existing app context)
    wants_algo_anim = bool(
        re.search(r"\b(animat\w*|step\s*by\s*step|visualiz\w*|array|tree|stack|queue|linked\s*list|sort|search|target)\b", instruction, re.I)
    )
    if wants_algo_anim:
        existing_viz = next(
            (c for c in app_spec.component_definitions if c.type == ComponentType.ALGORITHM_VIZ),
            None,
        )
        if existing_viz is not None:
            # Update the existing algorithm_viz with a real multi-step trace instead of spawning a random 3D sphere!
            from backend.catalog.dsa_catalog import build_binary_search_steps

            raw_vals = existing_viz.properties.get("values") or [1, 3, 5, 7, 9, 11, 13]
            int_vals = [int(v) for v in raw_vals if isinstance(v, (int, float))]
            num_match = re.search(r"\btarget\s*(?:=|to|is)?\s*(-?\d+)\b", instruction, re.I)
            new_target = int(num_match.group(1)) if num_match else (int_vals[-1] if int_vals else 13)
            if "binary search" in (existing_viz.properties.get("title", "") + " " + app_spec.title).lower() and int_vals:
                new_steps = build_binary_search_steps(sorted(int_vals), new_target)
                return {
                    "base_version": app_version,
                    "summary": (
                        f"Updated Binary Search to run step-by-step ({len(new_steps)} real steps) "
                        f"searching for target {new_target}."
                    ),
                    "operations": [
                        {
                            "op": "update_properties",
                            "component_id": existing_viz.id,
                            "properties": {
                                "values": sorted(int_vals),
                                "target": new_target,
                                "steps": new_steps,
                            },
                        }
                    ],
                }

        context_text = instruction + " " + app_spec.title + " " + " ".join(
            str(c.properties.get("code", "")) for c in app_spec.component_definitions if c.type == ComponentType.CODE_BLOCK
        )
        dsa = resolve_dsa_preset(context_text)
        if dsa:
            root_id = next(
                (n.component_id for n in app_spec.layout if n.parent_id == ""),
                app_spec.component_definitions[0].id,
            )
            existing_ids = {c.id for c in app_spec.component_definitions}
            viz_id = dsa["id"]
            if viz_id not in existing_ids:
                return {
                    "base_version": app_version,
                    "summary": f"Added interactive {dsa['title']} with Play/Pause/Step controls and live pointer highlighting.",
                    "operations": [
                        {
                            "op": "add_component",
                            "component_id": viz_id,
                            "parent_id": root_id,
                            "component": {
                                "id": viz_id,
                                "name": dsa["title"],
                                "type": "algorithm_viz",
                                "properties": {
                                    "title": dsa["title"],
                                    "kind": dsa["kind"],
                                    "values": dsa["values"],
                                    "target": dsa.get("target", ""),
                                    "steps": dsa["steps"],
                                },
                            },
                        }
                    ],
                }

    compact_comps = [
        {"id": c.id, "name": c.name, "type": c.type.value, "props": c.properties}
        for c in app_spec.component_definitions
    ]
    compact_state = [f.path for f in app_spec.state.fields]
    has_model_3d = any(c.type == ComponentType.THREE_MODEL for c in app_spec.component_definitions)
    base_prompt = (
        f"CURRENT AppSpec v{app_version}:\n"
        f"Components: {compact_comps}\n"
        f"State paths: {compact_state}\n\n"
        f"USER EDIT INSTRUCTION: {instruction}\n\n"
        "Output a minimal TypedMutationBlueprint:\n"
        "- NEVER regenerate the whole app.\n"
        "- Use exact existing `component_id`s in `prop_updates` and `remove_component_ids`.\n"
        "- If the user asks for blood, blood flow, circulation, fluid flow, particles, or currents in a 3D scene: "
        "USE `add_particles` with `mode='blood_flow'` (for heart/blood) or `mode='stream'` (with visible size=0.11, count=160, "
        "color='#ef4444', secondary_color='#3b82f6'), AND add a `flow_speed` slider in `add_sliders`. "
        "NEVER place tiny static spheres at [0,0,0] inside a three_model!\n"
        "- If the user asks to add 3D labels, USE `add_labels_3d` (concise positions around the scene).\n"
        "- For any other new 3D object, keep positions outside [0,0,0] if a three_model already occupies the center.\n"
        "- For any new tunable parameter, add it to `add_sliders` so the user gets a working UI slider."
    )

    existing_ids = {c.id for c in app_spec.component_definitions}
    root_id = next(
        (n.component_id for n in app_spec.layout if n.parent_id == ""),
        app_spec.component_definitions[0].id,
    )
    scene_id = next(
        (c.id for c in app_spec.component_definitions if c.type == ComponentType.THREE_SCENE),
        None,
    )
    target_3d_parent = next(
        (c.id for c in app_spec.component_definitions if c.type == ComponentType.THREE_GROUP),
        scene_id or root_id,
    )
    last_error: Exception | None = None
    verifier_feedback: str = ""

    def _preview_apply_and_validate(base: AppSpec, operations: list[dict[str, Any]]) -> AppSpec:
        data = base.model_dump(mode="json")
        defs = data["component_definitions"]
        lay = data["layout"]
        fields = data["state"]["fields"]
        for op in operations:
            kind = op["op"]
            if kind == "add_component":
                defs.append(op["component"])
                lay.append({"component_id": op["component"]["id"], "parent_id": op.get("parent_id", ""), "direction": "column"})
            elif kind == "update_properties":
                for d in defs:
                    if d["id"] == op["component_id"]:
                        d["properties"].update(op["properties"])
            elif kind == "remove_component":
                cid_rm = op["component_id"]
                data["component_definitions"] = [d for d in defs if d["id"] != cid_rm]
                data["layout"] = [n for n in lay if n["component_id"] != cid_rm and n["parent_id"] != cid_rm]
                defs = data["component_definitions"]
                lay = data["layout"]
            elif kind == "update_state_field":
                sf = op["state_field"]
                if not any(f["path"] == sf["path"] for f in fields):
                    fields.append(sf)
        data["components"] = [d["name"] for d in defs]
        preview_spec = AppSpec.model_validate(data)
        validate_app_spec(preview_spec)
        return preview_spec

    async def _check_mutation_with_nemotron(
        user_instr: str, operations: list[dict[str, Any]], after_spec: AppSpec
    ) -> tuple[bool, list[str], str]:
        # Deterministic fast checks first
        low = user_instr.lower()
        post_types = {c.type.value for c in after_spec.component_definitions}
        if any(w in low for w in ("blood", "blood flow", "circulation", "flow stream")) and "three_scene" in post_types:
            has_flow_particles = any(
                c.type == ComponentType.THREE_PARTICLES
                and str(c.properties.get("mode", "")).lower() in {"blood_flow", "stream", "flow"}
                for c in after_spec.component_definitions
            )
            if not has_flow_particles:
                return (
                    False,
                    ["Missing animated `three_particles` with mode='blood_flow' or 'stream' for visible 3D flow."],
                    "Add `add_particles` with mode='blood_flow', color='#ef4444', secondary_color='#3b82f6', size=0.11, count=160, and a `flow_speed` slider; remove hidden static spheres at [0,0,0].",
                )

        # AI Checking Agent using NVIDIA Nemotron Nano 3 30B (fallback Nova Lite)
        checker_prompt = (
            f"USER EDIT INSTRUCTION: {user_instr}\n"
            f"HAS CENTER GLB MODEL: {has_model_3d}\n"
            f"PROPOSED OPS: {operations}\n"
            f"RESULTING COMPONENTS: {[{'id': c.id, 'type': c.type.value, 'props': c.properties} for c in after_spec.component_definitions]}\n\n"
            "Verify whether the proposed mutations genuinely, visibly, and interactively fulfill the user's request.\n"
            "Reject if: static small spheres are placed inside an existing three_model when animation/flow was asked; "
            "or a requested UI control/slider/label/curve is missing; or nothing relevant changed."
        )
        for checker_model in ("nvidia.nemotron-nano-3-30b", "apac.amazon.nova-lite-v1:0"):
            try:
                chk = Agent(
                    model=create_bedrock_model(model_id=checker_model),
                    name="buddy_mutation_checker",
                    system_prompt='You are a strict Canvas Mutation Checking Agent. Return ONLY valid JSON: {"passed": boolean, "defects": string[], "fix_guidance": string}',
                    callback_handler=None,
                )
                chk_res = await asyncio.wait_for(chk.invoke_async(checker_prompt, limits={"turns": 2}), timeout=12.0)
                m = re.search(r"\{[\s\S]*\}", str(chk_res))
                if m:
                    parsed = json.loads(m.group(0))
                    passed = bool(parsed.get("passed", True))
                    defects = [str(d) for d in parsed.get("defects", [])]
                    fix = str(parsed.get("fix_guidance", ""))
                    logger.info("mutation_checker_verdict", extra={"model": checker_model, "passed": passed, "defects": defects})
                    return passed, defects, fix
            except Exception as exc:
                logger.warning("mutation_checker_failover", extra={"model": checker_model, "error": str(exc)})
        return True, [], ""

    for iteration in range(3):
        iter_prompt = base_prompt if not verifier_feedback else f"{base_prompt}\n\nCHECKING AGENT FEEDBACK TO FIX (Iteration {iteration + 1}):\n{verifier_feedback}"
        for model_id in COMPILER_MODEL_CHAIN:
            try:
                agent = Agent(
                    model=create_bedrock_model(model_id=model_id),
                    name="buddy_typed_mutator",
                    system_prompt="You are a precise AppSpec Live Mutation Architect. Emit minimal, high-craft, multi-part atomic mutations.",
                    callback_handler=None,
                )
                result = await asyncio.wait_for(
                    agent.invoke_async(
                        iter_prompt,
                        structured_output_model=TypedMutationBlueprint,
                        limits={"structured_output_attempts": 2, "turns": 3},
                    ),
                    timeout=25.0,
                )
                bp = result.structured_output
                if not isinstance(bp, TypedMutationBlueprint):
                    raise RuntimeError(f"Model {model_id} returned no TypedMutationBlueprint")

                ops: list[dict[str, Any]] = []
                known_ids = set(existing_ids)
                cur_scene_id = scene_id
                cur_3d_parent = target_3d_parent

                type_by_existing_id = {c.id: c.type for c in app_spec.component_definitions}
                existing_state_paths = {f.path for f in app_spec.state.fields}
                THREE_TYPES = {
                    ComponentType.THREE_SCENE,
                    ComponentType.THREE_GROUP,
                    ComponentType.THREE_OBJECT,
                    ComponentType.THREE_MODEL,
                    ComponentType.THREE_TEXT,
                    ComponentType.THREE_BACKGROUND,
                    ComponentType.THREE_PARTICLES,
                    ComponentType.THREE_ENVIRONMENT,
                    ComponentType.THREE_LIGHTING,
                    ComponentType.THREE_CAMERA,
                }

                for upd in bp.prop_updates:
                    if upd.component_id not in known_ids:
                        continue
                    target_ctype = type_by_existing_id.get(upd.component_id)
                    allowed_props = PROPERTY_TYPES.get(target_ctype, {}) if target_ctype else {}
                    is_3d = target_ctype in THREE_TYPES if target_ctype else False
                    patch_props: dict[str, Any] = {}
                    if upd.text is not None:
                        patch_props["text"] = upd.text
                    if upd.label is not None:
                        patch_props["label"] = upd.label
                    if upd.color is not None:
                        if is_3d:
                            if "color" in allowed_props:
                                patch_props["color"] = upd.color
                            if "material" in allowed_props:
                                patch_props["material"] = {"color": upd.color, "metalness": 0.25, "roughness": 0.35}
                        elif "style" in allowed_props:
                            existing_comp = next((c for c in app_spec.component_definitions if c.id == upd.component_id), None)
                            cur_style = dict(existing_comp.properties.get("style", {})) if existing_comp and isinstance(existing_comp.properties.get("style"), dict) else {}
                            if target_ctype in {ComponentType.CONTAINER, ComponentType.CARD, ComponentType.SECTION}:
                                cur_style["backgroundColor"] = upd.color
                            else:
                                cur_style["color"] = upd.color
                            patch_props["style"] = cur_style
                    if upd.geometry is not None:
                        patch_props["geometry"] = upd.geometry
                    if upd.position is not None and len(upd.position) == 3:
                        patch_props["position"] = upd.position
                    if upd.rotation is not None and len(upd.rotation) == 3:
                        patch_props["rotation"] = upd.rotation
                    if upd.scale is not None and len(upd.scale) == 3:
                        patch_props["scale"] = upd.scale
                    if upd.animation_property is not None or upd.animation_speed is not None:
                        patch_props["animation"] = {
                            "property": upd.animation_property or "rotation",
                            "trigger": "on_load",
                            "autoplay": True,
                            "speed": upd.animation_speed if upd.animation_speed is not None else 1.0,
                        }
                    if upd.min_val is not None:
                        patch_props["min"] = upd.min_val
                    if upd.max_val is not None:
                        patch_props["max"] = upd.max_val
                    if upd.step is not None:
                        patch_props["step"] = upd.step
                    if upd.expr is not None:
                        patch_props["expr"] = upd.expr
                    if upd.a is not None:
                        patch_props["a"] = upd.a
                    if upd.b is not None:
                        patch_props["b"] = upd.b
                    if upd.code is not None:
                        patch_props["code"] = upd.code
                    if upd.language is not None:
                        patch_props["language"] = upd.language
                    if allowed_props:
                        patch_props = {k: v for k, v in patch_props.items() if k in allowed_props}
                    if patch_props:
                        ops.append({"op": "update_properties", "component_id": upd.component_id, "properties": patch_props})

                for sl in bp.add_sliders:
                    sp = _slug_id(sl.state_path, "param")
                    sid = f"slider_{sp}"
                    if sid in known_ids:
                        continue
                    known_ids.add(sid)
                    ops.append(
                        {
                            "op": "update_state_field",
                            "component_id": sp,
                            "state_field": {
                                "path": sp,
                                "value_type": "number",
                                "initial_value": sl.default_val,
                                "required": False,
                            },
                        }
                    )
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": sid,
                            "parent_id": root_id,
                            "component": {
                                "id": sid,
                                "name": sl.label,
                                "type": "slider",
                                "properties": {
                                    "label": sl.label,
                                    "min": sl.min_val,
                                    "max": sl.max_val if sl.max_val > sl.min_val else sl.min_val + 1,
                                    "step": sl.step if sl.step > 0 else 0.1,
                                    "value": sl.default_val,
                                    "unit": sl.unit,
                                    "state_path": sp,
                                },
                            },
                        }
                    )

                needs_scene = bool(bp.add_objects_3d or bp.add_particles or bp.add_labels_3d)
                if needs_scene and not cur_scene_id:
                    new_scene_id = _slug_id("sim_scene", "scene")
                    while new_scene_id in known_ids:
                        new_scene_id = f"{new_scene_id}_2"
                    known_ids.add(new_scene_id)
                    cur_scene_id = new_scene_id
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": new_scene_id,
                            "parent_id": root_id,
                            "component": {
                                "id": new_scene_id,
                                "name": "3D Animation Scene",
                                "type": "three_scene",
                                "properties": {"height": 320, "background": "#f4f7f3", "camera_position": [0, 0.8, 5.5]},
                            },
                        }
                    )
                    light_id = _slug_id("sim_light", "light")
                    while light_id in known_ids:
                        light_id = f"{light_id}_2"
                    known_ids.add(light_id)
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": light_id,
                            "parent_id": new_scene_id,
                            "component": {
                                "id": light_id,
                                "name": "Key Light",
                                "type": "three_lighting",
                                "properties": {"intensity": 1.5, "color": "#ffffff", "position": [4, 6, 4]},
                            },
                        }
                    )
                    env_id = _slug_id("sim_env", "env")
                    while env_id in known_ids:
                        env_id = f"{env_id}_2"
                    known_ids.add(env_id)
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": env_id,
                            "parent_id": new_scene_id,
                            "component": {
                                "id": env_id,
                                "name": "Studio Environment",
                                "type": "three_environment",
                                "properties": {"preset": "studio"},
                            },
                        }
                    )
                    group_id = _slug_id("sim_group", "group")
                    while group_id in known_ids:
                        group_id = f"{group_id}_2"
                    known_ids.add(group_id)
                    cur_3d_parent = group_id
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": group_id,
                            "parent_id": new_scene_id,
                            "component": {
                                "id": group_id,
                                "name": "3D Model Group",
                                "type": "three_group",
                                "properties": {"position": [0.0, 0.0, 0.0]},
                            },
                        }
                    )

                for pt in bp.add_particles:
                    pid = _slug_id(pt.id, "particles")
                    idx = 2
                    while pid in known_ids:
                        pid = f"{_slug_id(pt.id, 'particles')}_{idx}"
                        idx += 1
                    known_ids.add(pid)
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": pid,
                            "parent_id": cur_scene_id or cur_3d_parent,
                            "component": {
                                "id": pid,
                                "name": pt.name,
                                "type": "three_particles",
                                "properties": {
                                    "count": pt.count,
                                    "color": pt.color,
                                    "secondary_color": pt.secondary_color,
                                    "size": pt.size,
                                    "mode": pt.mode,
                                    "state_bindings": {"speed": "speed", "flow_speed": "flow_speed", "paused": "paused"},
                                },
                            },
                        }
                    )

                for lbl in bp.add_labels_3d[:4]:
                    lid = _slug_id(lbl.id, "label")
                    idx = 2
                    while lid in known_ids:
                        lid = f"{_slug_id(lbl.id, 'label')}_{idx}"
                        idx += 1
                    known_ids.add(lid)
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": lid,
                            "parent_id": cur_scene_id or cur_3d_parent,
                            "component": {
                                "id": lid,
                                "name": f"Label {lbl.text}",
                                "type": "three_text",
                                "properties": {
                                    "text": lbl.text,
                                    "position": lbl.position if len(lbl.position) == 3 else [0.0, 1.2, 0.3],
                                    "color": lbl.color or "#2c6305",
                                },
                            },
                        }
                    )

                for obj in bp.add_objects_3d:
                    oid = _slug_id(obj.id, "obj")
                    idx = 2
                    while oid in known_ids:
                        oid = f"{_slug_id(obj.id, 'obj')}_{idx}"
                        idx += 1
                    known_ids.add(oid)
                    obj_props: dict[str, Any] = {
                        "geometry": obj.geometry,
                        "color": obj.color,
                        "position": obj.position if len(obj.position) == 3 else [1.6, 0.0, 0.6],
                        "rotation": obj.rotation if len(obj.rotation) == 3 else [0.0, 0.0, 0.0],
                        "scale": [1.0, 1.0, 1.0],
                        "material": {"color": obj.color, "metalness": 0.25, "roughness": 0.35},
                    }
                    if obj.args:
                        obj_props["args"] = obj.args[:4]
                    if obj.animation_property != "none":
                        obj_props["animation"] = {
                            "property": obj.animation_property,
                            "trigger": "on_load",
                            "autoplay": True,
                            "speed": 1.0,
                        }
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": oid,
                            "parent_id": cur_3d_parent,
                            "component": {
                                "id": oid,
                                "name": obj.name,
                                "type": "three_object",
                                "properties": obj_props,
                            },
                        }
                    )

                for c in bp.add_components_2d:
                    cid = _slug_id(c.id, c.type)
                    if cid in known_ids:
                        continue
                    known_ids.add(cid)
                    props: dict[str, Any] = {}
                    if c.type in {"heading", "text"}:
                        props["text"] = c.text or c.label or c.name
                    elif c.type == "button":
                        props["label"] = c.label or c.name
                    elif c.type == "statistics_card":
                        props["label"] = c.label or c.name
                        props["value"] = c.text or "0"
                        if c.state_path and _slug_id(c.state_path, "field") in existing_state_paths:
                            props["state_path"] = _slug_id(c.state_path, "field")
                    elif c.type == "checkbox":
                        props["label"] = c.label or c.name
                        props["checked"] = False
                        if c.state_path and _slug_id(c.state_path, "field") in existing_state_paths:
                            props["state_path"] = _slug_id(c.state_path, "field")
                    elif c.type == "input":
                        props["label"] = c.label or c.name
                        props["placeholder"] = c.text or c.label or c.name
                        if c.state_path and _slug_id(c.state_path, "field") in existing_state_paths:
                            props["state_path"] = _slug_id(c.state_path, "field")
                    elif c.type == "code_block":
                        props = {"title": c.label or c.name, "language": c.language, "code": c.code}
                    try:
                        allowed_2d = PROPERTY_TYPES.get(ComponentType(c.type), {})
                        if allowed_2d:
                            props = {k: v for k, v in props.items() if k in allowed_2d}
                    except Exception:
                        pass
                    ops.append(
                        {
                            "op": "add_component",
                            "component_id": cid,
                            "parent_id": root_id,
                            "component": {"id": cid, "name": c.name, "type": c.type, "properties": props},
                        }
                    )

                for rid in bp.remove_component_ids:
                    if rid in known_ids and rid != root_id:
                        ops.append({"op": "remove_component", "component_id": rid})

                if not ops:
                    raise RuntimeError("TypedMutationBlueprint produced no valid operations.")

                # Step 1: Deterministic AppSpec schema + hierarchy validation
                preview_spec = _preview_apply_and_validate(app_spec, ops)

                # Step 2: Checking Agent verification loop (Nemotron Nano 3 30B)
                passed, defects, fix_guidance = await _check_mutation_with_nemotron(instruction, ops, preview_spec)
                if not passed and iteration < 2:
                    verifier_feedback = f"Defects: {defects}. Fix guidance: {fix_guidance}"
                    logger.warning("mutation_rejected_by_checker_retrying", extra={"iteration": iteration + 1, "defects": defects})
                    break  # break inner model loop to iterate with verifier feedback

                hitl = _build_mutation_hitl_details(ops, preview_spec, bp.summary)
                return {
                    "base_version": app_version,
                    "summary": bp.summary,
                    "explanation": hitl["explanation"],
                    "changes": hitl["changes"],
                    "suggestions": hitl["suggestions"],
                    "operations": ops,
                }
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "live_mutation_model_failover",
                    extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
                )
                continue

    raise RuntimeError(f"Live mutation proposal failed: {type(last_error).__name__}: {last_error}")


class IntentRouteDecision(StrictModel):
    target: Literal["canvas_create", "chat"]
    reason: str = Field(max_length=140)
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)


INTENT_ROUTER_PROMPT = """You are the Buddy Smart Intent Router.
Decide whether a user prompt should open the **Canvas** (`canvas_create`) to build an interactive app, 3D model/scene, simulation, diagram, math solver, chart, or code workspace — OR stay in **Notebook Chat** (`chat`) as a text explanation/Q&A.

Choose `canvas_create` when the user asks to:
- Create, build, make, design, render, draw, plot, visualize, simulate, or animate ANYTHING (e.g., "create a volcano", "make a beating heart", "simulate pendulum", "build a calculator", "create a solar system", "show me an interactive atom", "draw a sine wave", "diagram of photosynthesis").
- Solve an equation step-by-step, calculus (limit, derivative, integral), or write/run code.
- Explicitly mentions "canvas", "3D", "simulation", "simulator", "diagram", "interactive", or "visualizer".

Choose `chat` when the user asks for:
- A text answer, explanation, definition, comparison, summary, outline, study notes, or Q&A about their notebook sources (e.g. "what is machine learning?", "explain Newton's second law", "summarize my uploaded PDF", "why is the sky blue?").
"""


async def route_user_intent(prompt: str) -> IntentRouteDecision:
    """Fast Strands Smart Router distinguishing Canvas creation from normal Notebook Chat."""
    trimmed = prompt.strip()
    if not trimmed:
        return IntentRouteDecision(target="chat", reason="Empty prompt", confidence=1.0)

    low = trimmed.lower()
    if re.search(r"\b(?:in|on|with|using)\s+canvas\b", low) or re.search(r"\b3d\b", low):
        return IntentRouteDecision(target="canvas_create", reason="Explicit Canvas/3D request", confidence=0.99)

    if re.match(r"^(?:hi|hello|hey|thanks|thank\s+you)\b", low) and len(low.split()) <= 5:
        return IntentRouteDecision(target="chat", reason="Conversational greeting", confidence=0.99)

    if re.match(r"^(?:summarize|make\s+a\s+summary|write\s+notes|give\s+me\s+notes|list\s+key\s+points)\b", low) and not re.search(
        r"\b(simulat\w*|3d|canvas|diagram|interactive|app|visualiz\w*)\b", low
    ):
        return IntentRouteDecision(target="chat", reason="Text summary/notes request", confidence=0.96)

    for model_id in ("apac.amazon.nova-lite-v1:0", "apac.amazon.nova-pro-v1:0"):
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id, max_tokens=180),
                name="buddy_intent_router",
                system_prompt=INTENT_ROUTER_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    f"User prompt: {trimmed}",
                    structured_output_model=IntentRouteDecision,
                    limits={"structured_output_attempts": 1, "turns": 2},
                ),
                timeout=4.5,
            )
            if isinstance(res.structured_output, IntentRouteDecision):
                logger.info(
                    "smart_intent_routed",
                    extra={
                        "model_id": model_id,
                        "target": res.structured_output.target,
                        "reason": res.structured_output.reason,
                    },
                )
                return res.structured_output
        except Exception as exc:
            logger.warning("smart_intent_router_fallback", extra={"model_id": model_id, "error": str(exc)})

    # Heuristic fallback
    is_canvas = bool(
        re.search(
            r"\b(simulat\w*|simulator|visualiz\w*|animat\w*|diagram|3d|canvas|interactive|build|create|make|design|draw|plot|render|solve)\b",
            low,
        )
        and not re.match(r"^(what|who|why|when|where|how|explain|define|summarize)\b", low)
    )
    return IntentRouteDecision(
        target="canvas_create" if is_canvas else "chat",
        reason="Heuristic router fallback",
        confidence=0.7,
    )
