"""Strands-powered Flashcards Agent for Buddy Studio."""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model

logger = logging.getLogger(__name__)

FLASHCARDS_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]


class FlashcardItem(BaseModel):
    id: str = Field(max_length=40)
    front: str = Field(max_length=180, description="Clear question, term, or prompt on the front of the card")
    back: str = Field(max_length=320, description="Concise, accurate answer or explanation on the back")
    hint: str = Field(default="", max_length=120, description="Short recall clue without giving away the full answer")
    tag: str = Field(default="Core Concept", max_length=40)
    source: str = Field(default="Notebook", max_length=60)


class FlashcardsSpec(BaseModel):
    title: str = Field(max_length=90)
    subtitle: str = Field(max_length=160)
    cards: list[FlashcardItem] = Field(min_length=4, max_length=15)


FLASHCARDS_SYSTEM_PROMPT = """You are the Buddy Flashcards Agent inside a Strands AWS pipeline.
Transform the notebook's conversation history and sources into high-retention active-recall study flashcards (`FlashcardsSpec`).

Rules:
1. Generate 8-10 varied flashcards covering key definitions, formulas, cause-and-effect, and practical insights from the notebook.
2. Keep `front` crisp and unambiguous (one clear question or concept per card).
3. Keep `back` accurate, scannable, and self-contained (1-3 sentences).
4. Provide a helpful `hint`, a short `tag`, and `source` grounded strictly in the provided notebook context.
"""


async def generate_flashcards_with_agent(
    notebook_title: str,
    context_text: str,
    card_count: int = 8,
) -> FlashcardsSpec:
    """Run the Strands Flashcards Agent to generate active-recall study cards."""
    prompt = (
        f"{context_text}\n\n"
        f"Create {card_count} active-recall flashcards summarizing '{notebook_title}' "
        "with clear fronts, concise backs, helpful hints, tags, and source labels."
    )
    last_err: Exception | None = None
    for model_id in FLASHCARDS_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_flashcards_agent",
                description="Generates active-recall flashcards from notebook knowledge",
                system_prompt=FLASHCARDS_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    prompt,
                    structured_output_model=FlashcardsSpec,
                    limits={"structured_output_attempts": 2, "turns": 3},
                ),
                timeout=35.0,
            )
            if isinstance(res.structured_output, FlashcardsSpec):
                logger.info(
                    "flashcards_agent_succeeded",
                    extra={"model_id": model_id, "cards": len(res.structured_output.cards)},
                )
                return res.structured_output
        except Exception as exc:
            last_err = exc
            logger.warning(
                "flashcards_agent_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )
    raise RuntimeError(f"Flashcards Agent failed: {type(last_err).__name__}: {last_err}")
