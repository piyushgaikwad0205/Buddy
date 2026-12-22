"""Strands-powered Universal Interactive Simulation Artifact Generator & Mutator."""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model
from backend.schemas.agents import (
    AppSpec,
    ComponentDefinition,
    ComponentType,
    LayoutNode,
    StateDefinition,
)
from backend.services.validation_service import validate_app_spec

logger = logging.getLogger(__name__)

SIM_ARTIFACT_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]


class SimulationArtifactSpec(BaseModel):
    title: str = Field(max_length=90)
    subtitle: str = Field(max_length=180)
    html: str = Field(
        min_length=200,
        max_length=28000,
        description="Self-contained <!DOCTYPE html> interactive Canvas/SVG simulation with CSS and Vanilla JS.",
    )


SIMULATION_ARTIFACT_SYSTEM_PROMPT = """You are the Buddy Interactive Simulation Architect (like Claude Artifacts / ChatGPT Interactive Canvas).
Given any scientific, engineering, mathematical, biological, chemical, or algorithmic simulation request, generate a COMPLETE, self-contained single-file HTML5 simulation (`<!DOCTYPE html>...</html>`) with real-time animation and interactive controls.

Output ONLY the complete HTML document (including a descriptive <title>...</title> and <meta name="subtitle" content="..." />). Do NOT wrap in JSON.

STRICT REQUIREMENTS:
1. ZERO external URLs, CDN imports, fetch(), or third-party scripts (100% inline <style> and <script>).
2. Visual Style (Buddy Design System):
   - Page background: #fafcf9, cards: #ffffff with 1px solid #e3e8e1 border and 12px border-radius.
   - Text: #20271e (secondary #5c6659). Font: system-ui, sans-serif.
   - Primary buttons & slider accent: #58cc02 (accent-color: #58cc02), dark green highlights: #2c6305, sky blue vectors/highlights: #175d91.
3. Animation & Realism:
   - Render rich, detailed custom graphics on a high-DPI HTML5 <canvas> (scaled by window.devicePixelRatio) or responsive <svg>.
   - NEVER draw a single lazy square/cylinder placeholder. Draw authentic domain visuals: pivot/rod/bob/trail/angle arc/velocity vectors for pendulums; interference fringes/ripples for waves; cell membrane/chromosomes/spindle fibers for mitosis; orbits/gravity vectors; graphs, grid lines, axis ticks, and labels.
   - Use requestAnimationFrame with delta-time clamping (`Math.min(0.05, dt)`) so physics stay accurate when paused/resumed or changing playback speed.
4. Interactivity:
   - Include Play/Pause, Reset, and 2–4 domain parameter sliders (<input type="range">) with live formatted value readouts + live KPI metric cards that recalculate immediately as sliders move.
   - Compact layout fitting cleanly inside ~540px total height without vertical page overflow.
"""

SIMULATION_MUTATOR_SYSTEM_PROMPT = """You are the Buddy Simulation Artifact Mutation Architect.
Modify the provided self-contained HTML5 simulation to fulfill the user's requested edit while preserving existing working physics, layout, and Buddy theme (#fafcf9 background, #ffffff cards, #58cc02/#2c6305 green accents, zero external URLs/CDNs).
Output ONLY the complete updated HTML document (`<!DOCTYPE html>...</html>` with <title>...</title>). Do NOT wrap in JSON.
"""


def _extract_html_spec(raw_text: str, fallback_title: str) -> SimulationArtifactSpec | None:
    import re

    text = raw_text.strip()
    fence = re.search(r"```html\s*([\s\S]*?)```", text, re.I)
    if fence:
        html = fence.group(1).strip()
    else:
        doc = re.search(r"(<!DOCTYPE\s+html[\s\S]*?</html>|<html[\s\S]*?</html>)", text, re.I)
        if not doc:
            return None
        html = doc.group(1).strip()
    if "<canvas" not in html.lower() and "<svg" not in html.lower():
        return None
    m_title = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    m_sub = re.search(r'<meta[^>]*name=["\']subtitle["\'][^>]*content=["\']([^"\']+)["\']', html, re.I)
    title = (m_title.group(1).strip() if m_title else fallback_title)[:90]
    subtitle = (m_sub.group(1).strip() if m_sub else f"Interactive simulation: {title}")[:180]
    return SimulationArtifactSpec(title=title, subtitle=subtitle, html=html[:28000])


def build_simulation_artifact_app_spec(spec: SimulationArtifactSpec) -> AppSpec:
    comp_defs = [
        ComponentDefinition(
            id="root",
            name=spec.title[:90],
            type=ComponentType.CONTAINER,
            properties={"direction": "column", "gap": 10, "padding": 10},
        ),
        ComponentDefinition(
            id="app_heading",
            name="Title",
            type=ComponentType.HEADING,
            properties={"text": spec.title[:100], "level": 2},
        ),
        ComponentDefinition(
            id="app_desc",
            name="Description",
            type=ComponentType.TEXT,
            properties={"text": spec.subtitle[:300]},
        ),
        ComponentDefinition(
            id="sim_artifact",
            name=f"{spec.title[:70]} Interactive Simulation",
            type=ComponentType.SIMULATION_ARTIFACT,
            properties={
                "title": spec.title[:100],
                "subtitle": spec.subtitle[:200],
                "html": spec.html,
                "height": 540,
            },
        ),
    ]
    layout = [
        LayoutNode(component_id="root", parent_id=""),
        LayoutNode(component_id="app_heading", parent_id="root"),
        LayoutNode(component_id="app_desc", parent_id="root"),
        LayoutNode(component_id="sim_artifact", parent_id="root"),
    ]
    app_spec = AppSpec(
        title=spec.title[:100],
        description=spec.subtitle[:450] or spec.title,
        components=[c.name for c in comp_defs],
        component_definitions=comp_defs,
        layout=layout,
        state=StateDefinition(fields=[]),
        actions=[],
    )
    validate_app_spec(app_spec)
    return app_spec


async def generate_simulation_artifact_with_agent(prompt: str) -> SimulationArtifactSpec:
    """Run Strands Simulation Architect to build a bespoke self-contained interactive HTML5 simulation."""
    last_err: Exception | None = None
    for model_id in SIM_ARTIFACT_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id, max_tokens=5000),
                name="buddy_simulation_architect",
                description="Generates self-contained interactive Canvas/SVG simulations for any topic",
                system_prompt=SIMULATION_ARTIFACT_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    f"Build a complete, high-craft interactive HTML5 Canvas simulation with real-time animation, sliders, Play/Pause, Reset, and live KPI readouts for:\n{prompt}",
                ),
                timeout=45.0,
            )
            parsed = _extract_html_spec(str(res), fallback_title=prompt[:80])
            if parsed is not None:
                logger.info(
                    "simulation_artifact_succeeded",
                    extra={"model_id": model_id, "bytes": len(parsed.html)},
                )
                return parsed
        except Exception as exc:
            last_err = exc
            logger.warning(
                "simulation_artifact_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )
    raise RuntimeError(f"Simulation Artifact Agent failed: {type(last_err).__name__}: {last_err}")


async def mutate_simulation_artifact_with_agent(
    current_title: str,
    current_html: str,
    instruction: str,
) -> SimulationArtifactSpec:
    """Mutate an existing SimulationArtifact HTML simulation based on user request."""
    prompt = (
        f"CURRENT TITLE: {current_title}\n"
        f"REQUESTED CHANGE: {instruction}\n\n"
        f"CURRENT HTML:\n```html\n{current_html[:22000]}\n```"
    )
    last_err: Exception | None = None
    for model_id in SIM_ARTIFACT_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id, max_tokens=5000),
                name="buddy_simulation_mutator",
                description="Applies targeted edits to self-contained interactive simulations",
                system_prompt=SIMULATION_MUTATOR_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(prompt),
                timeout=45.0,
            )
            parsed = _extract_html_spec(str(res), fallback_title=current_title)
            if parsed is not None:
                return parsed
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Simulation Artifact mutation failed: {type(last_err).__name__}: {last_err}")
