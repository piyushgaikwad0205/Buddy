"""Strands-powered Mind Map Agent for Buddy Studio."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model

logger = logging.getLogger(__name__)

MINDMAP_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]


class MindMapLeaf(BaseModel):
    id: str = Field(max_length=40)
    label: str = Field(max_length=42, description="Short 1-4 word node label")
    summary: str = Field(max_length=220, description="1-2 sentence explanation grounded in the notebook")
    sources: list[str] = Field(default_factory=list, max_length=4)


class MindMapBranch(BaseModel):
    id: str = Field(max_length=40)
    label: str = Field(max_length=42, description="Primary branch heading (1-4 words)")
    side: Literal["left", "right"] = "right"
    color_theme: Literal["sky", "honey", "lavender", "lime"] = "sky"
    summary: str = Field(max_length=220)
    sources: list[str] = Field(default_factory=list, max_length=4)
    children: list[MindMapLeaf] = Field(min_length=2, max_length=5)


class MindMapSpec(BaseModel):
    title: str = Field(max_length=90)
    root_label: str = Field(max_length=48)
    root_summary: str = Field(max_length=240)
    branches: list[MindMapBranch] = Field(min_length=3, max_length=4)


MINDMAP_SYSTEM_PROMPT = """You are the Buddy Mind Map Agent inside a Strands AWS pipeline.
Distill the notebook's conversation history and sources into a balanced, hierarchical radial Mind Map (`MindMapSpec`).

Rules:
1. Create 4 primary `branches` (2 with `side="left"` using `color_theme` `"sky"` and `"honey"`, and 2 with `side="right"` using `color_theme` `"lavender"` and `"lime"`).
2. Each branch must have 3-4 concise `children` leaf nodes (`label` 1-4 words each).
3. Every branch and leaf node must include a clear `summary` (1-2 sentences) grounded in the notebook's actual chat/sources, and `sources` listing any relevant source names or `"Chat"`.
4. Keep labels crisp, scannable, and non-overlapping.
"""


async def generate_mind_map_with_agent(
    notebook_title: str,
    context_text: str,
) -> MindMapSpec:
    """Run the Strands Mind Map Agent to generate a structured radial MindMapSpec."""
    prompt = (
        f"{context_text}\n\n"
        f"Build a 4-branch radial Mind Map summarizing '{notebook_title}' with 3-4 leaf nodes per branch "
        "and concise summaries + source attributions for every node."
    )
    last_err: Exception | None = None
    for model_id in MINDMAP_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_mind_map_agent",
                description="Generates hierarchical radial mind maps from notebook knowledge",
                system_prompt=MINDMAP_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    prompt,
                    structured_output_model=MindMapSpec,
                    limits={"structured_output_attempts": 2, "turns": 3},
                ),
                timeout=35.0,
            )
            if isinstance(res.structured_output, MindMapSpec):
                # Ensure balanced 2 left + 2 right layout & distinct themes
                themes: list[Literal["sky", "honey", "lavender", "lime"]] = ["sky", "honey", "lavender", "lime"]
                sides: list[Literal["left", "right"]] = ["left", "left", "right", "right"]
                for idx, br in enumerate(res.structured_output.branches[:4]):
                    br.side = sides[idx]
                    br.color_theme = themes[idx]
                logger.info(
                    "mind_map_agent_succeeded",
                    extra={"model_id": model_id, "branches": len(res.structured_output.branches)},
                )
                return res.structured_output
        except Exception as exc:
            last_err = exc
            logger.warning(
                "mind_map_agent_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )
    raise RuntimeError(f"Mind Map Agent failed: {type(last_err).__name__}: {last_err}")
