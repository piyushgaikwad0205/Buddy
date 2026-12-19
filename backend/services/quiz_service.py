"""Strands-powered Quiz Agent for Buddy Studio."""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model

logger = logging.getLogger(__name__)

QUIZ_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]


class QuizQuestion(BaseModel):
    id: str = Field(max_length=40)
    question: str = Field(max_length=240, description="Clear multiple-choice question testing understanding")
    options: list[str] = Field(
        min_length=4,
        max_length=4,
        description="Exactly 4 distinct, plausible answer choices",
    )
    correct_index: int = Field(ge=0, le=3, description="0-based index of the single correct option")
    explanation: str = Field(
        max_length=320,
        description="Concise explanation of why the correct answer is right and others are not",
    )
    hint: str = Field(default="", max_length=140, description="Helpful clue without revealing the answer")
    topic: str = Field(default="Core Concept", max_length=50)
    source: str = Field(default="Notebook", max_length=60)


class QuizSpec(BaseModel):
    title: str = Field(max_length=90)
    subtitle: str = Field(max_length=160)
    questions: list[QuizQuestion] = Field(min_length=4, max_length=15)


QUIZ_SYSTEM_PROMPT = """You are the Buddy Quiz Agent inside a Strands AWS pipeline.
Transform the notebook's conversation history and sources into a rigorous, engaging multiple-choice quiz (`QuizSpec`).

Rules:
1. Generate 6-8 varied multiple-choice questions testing conceptual understanding, key facts, and application from the notebook.
2. Every question MUST have exactly 4 distinct, plausible `options` and a valid `correct_index` (0, 1, 2, or 3).
3. Vary the position of `correct_index` across questions so the answer isn't always the same letter.
4. Provide a crisp `explanation` (1-2 sentences), a helpful `hint`, a short `topic`, and a `source` label grounded strictly in the provided notebook context.
"""


async def generate_quiz_with_agent(
    notebook_title: str,
    context_text: str,
    question_count: int = 6,
) -> QuizSpec:
    """Run the Strands Quiz Agent to generate a multiple-choice quiz."""
    prompt = (
        f"{context_text}\n\n"
        f"Create a {question_count}-question multiple-choice quiz for '{notebook_title}' "
        "with 4 options per question, varied correct_index values, explanations, hints, topics, and source labels."
    )
    last_err: Exception | None = None
    for model_id in QUIZ_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_quiz_agent",
                description="Generates multiple-choice quizzes from notebook knowledge",
                system_prompt=QUIZ_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    prompt,
                    structured_output_model=QuizSpec,
                    limits={"structured_output_attempts": 2, "turns": 3},
                ),
                timeout=35.0,
            )
            if isinstance(res.structured_output, QuizSpec):
                logger.info(
                    "quiz_agent_succeeded",
                    extra={"model_id": model_id, "questions": len(res.structured_output.questions)},
                )
                return res.structured_output
        except Exception as exc:
            last_err = exc
            logger.warning(
                "quiz_agent_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )
    raise RuntimeError(f"Quiz Agent failed: {type(last_err).__name__}: {last_err}")
