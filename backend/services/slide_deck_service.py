"""Strands-powered Slide Deck Agent & real PowerPoint (.pptx) exporter."""

from __future__ import annotations

import asyncio
import io
import logging
from typing import Literal

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt
from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model

logger = logging.getLogger(__name__)

SLIDE_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]


class SlideMetric(BaseModel):
    value: str = Field(max_length=28, description="Short bold stat, e.g. '+34% AOV', '9.81 m/s²', 'O(log n)'")
    label: str = Field(max_length=48, description="Metric title")
    sublabel: str = Field(default="", max_length=64, description="Short context caption")


class SlideChartBar(BaseModel):
    label: str = Field(max_length=40)
    value_label: str = Field(max_length=20, description="Display label, e.g. '72%' or '24 ms'")
    percent: float = Field(ge=5, le=100, description="Bar width percentage 5..100")


class SlideCard(BaseModel):
    title: str = Field(max_length=48)
    body: str = Field(max_length=140)


class SlideSpec(BaseModel):
    slide_number: int = Field(ge=1, le=12)
    title: str = Field(max_length=90)
    subtitle: str = Field(default="", max_length=140)
    layout: Literal[
        "hero_title",
        "metrics_and_chart",
        "two_column_cards",
        "timeline_steps",
        "key_takeaways",
    ] = "metrics_and_chart"
    metrics: list[SlideMetric] = Field(default_factory=list, max_length=3)
    chart_title: str = Field(default="", max_length=64)
    chart_bars: list[SlideChartBar] = Field(default_factory=list, max_length=4)
    cards: list[SlideCard] = Field(default_factory=list, max_length=3)
    bullets: list[str] = Field(default_factory=list, max_length=5)
    highlight: str = Field(default="", max_length=180)
    speaker_notes: list[str] = Field(default_factory=list, max_length=4)


class SlideDeckSpec(BaseModel):
    title: str = Field(max_length=100)
    subtitle: str = Field(max_length=180)
    slides: list[SlideSpec] = Field(min_length=3, max_length=10)


SLIDE_ARCHITECT_PROMPT = """You are the Buddy Slide Deck Agent inside a Strands AWS pipeline.
Transform the notebook's conversation history and sources into a visually rich, executive-grade presentation deck (`SlideDeckSpec`).

Rules for high-craft UI components on every slide:
1. Slide 1: use `layout="hero_title"` with a strong title, subtitle, 2-3 summary `metrics` or `bullets`, and speaker notes.
2. Content slides: alternate across `metrics_and_chart`, `two_column_cards`, `timeline_steps`, and `key_takeaways` so the deck feels dynamic and visual—never plain walls of text!
3. On `metrics_and_chart` slides, populate `metrics` (2-3 crisp KPI cards), `chart_title` + `chart_bars` (2-4 quantitative or comparative bars with `percent` 5..100), AND `bullets` (3-4 Key Takeaways).
4. On `two_column_cards` / `timeline_steps` slides, populate `cards` (3 structured cards) AND `bullets` or `highlight`.
5. Every slide MUST include 2-3 concise `speaker_notes` bullets grounded in the actual notebook chat/sources.
6. Never fabricate external citations; ground all facts in the provided notebook context.
"""


async def generate_slide_deck_with_agent(
    notebook_title: str,
    context_text: str,
    slide_count: int = 6,
) -> SlideDeckSpec:
    """Run the Strands Slide Deck Agent to produce a structured SlideDeckSpec."""
    prompt = (
        f"{context_text}\n\n"
        f"Design a {slide_count}-slide visual presentation for notebook '{notebook_title}' "
        "with KPI metric cards, comparison bar charts, structured cards, takeaways, and speaker notes."
    )
    last_err: Exception | None = None
    for model_id in SLIDE_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_slide_deck_agent",
                description="Generates rich multi-component presentation slide decks",
                system_prompt=SLIDE_ARCHITECT_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    prompt,
                    structured_output_model=SlideDeckSpec,
                    limits={"structured_output_attempts": 2, "turns": 3},
                ),
                timeout=35.0,
            )
            if isinstance(res.structured_output, SlideDeckSpec):
                for idx, slide in enumerate(res.structured_output.slides, start=1):
                    slide.slide_number = idx
                logger.info(
                    "slide_deck_agent_succeeded",
                    extra={"model_id": model_id, "slides": len(res.structured_output.slides)},
                )
                return res.structured_output
        except Exception as exc:
            last_err = exc
            logger.warning(
                "slide_deck_agent_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )
    raise RuntimeError(f"Slide Deck Agent failed: {type(last_err).__name__}: {last_err}")


def build_pptx_bytes(deck: dict) -> bytes:
    """Render a SlideDeckSpec dictionary into a real 16:9 PowerPoint (.pptx) file."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    DARK = RGBColor(0x20, 0x27, 0x1E)
    MUTED = RGBColor(0x5C, 0x66, 0x59)
    CORAL = RGBColor(0xE0, 0x53, 0x60)
    CORAL_BG = RGBColor(0xFF, 0xF1, 0xF2)
    CARD_BG = RGBColor(0xF8, 0xFA, 0xF7)
    BAR_BG = RGBColor(0xE5, 0xE7, 0xEB)

    for raw_slide in deck.get("slides", []):
        slide = prs.slides.add_slide(blank_layout)

        # Title & Subtitle
        title_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.45), Inches(11.9), Inches(0.7))
        tf = title_box.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = str(raw_slide.get("title") or "")
        p.font.size = Pt(28)
        p.font.bold = True
        p.font.color.rgb = DARK

        sub = str(raw_slide.get("subtitle") or "").strip()
        if sub:
            sub_box = slide.shapes.add_textbox(Inches(0.7), Inches(1.08), Inches(11.9), Inches(0.4))
            stf = sub_box.text_frame
            stf.word_wrap = True
            sp = stf.paragraphs[0]
            sp.text = sub
            sp.font.size = Pt(14)
            sp.font.color.rgb = MUTED

        top_y = 1.65

        # KPI Metric Cards Row
        metrics = raw_slide.get("metrics") or []
        if metrics:
            count = min(3, len(metrics))
            card_w = (11.9 - 0.3 * (count - 1)) / count
            for i, m in enumerate(metrics[:3]):
                x = 0.7 + i * (card_w + 0.3)
                shape = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(top_y), Inches(card_w), Inches(1.15)
                )
                shape.fill.solid()
                shape.fill.fore_color.rgb = CORAL_BG
                shape.line.color.rgb = RGBColor(0xF5, 0xC2, 0xC7)
                tf_m = shape.text_frame
                tf_m.word_wrap = True
                p1 = tf_m.paragraphs[0]
                p1.text = str(m.get("value") or "")
                p1.font.size = Pt(22)
                p1.font.bold = True
                p1.font.color.rgb = DARK
                p2 = tf_m.add_paragraph()
                p2.text = str(m.get("label") or "")
                p2.font.size = Pt(12)
                p2.font.bold = True
                p2.font.color.rgb = CORAL
                if m.get("sublabel"):
                    p3 = tf_m.add_paragraph()
                    p3.text = str(m.get("sublabel"))
                    p3.font.size = Pt(10)
                    p3.font.color.rgb = MUTED
            top_y += 1.38

        # Structured Cards Row (when present)
        cards = raw_slide.get("cards") or []
        if cards:
            count = min(3, len(cards))
            card_w = (11.9 - 0.3 * (count - 1)) / count
            for i, c in enumerate(cards[:3]):
                x = 0.7 + i * (card_w + 0.3)
                shape = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(top_y), Inches(card_w), Inches(1.55)
                )
                shape.fill.solid()
                shape.fill.fore_color.rgb = CARD_BG
                shape.line.color.rgb = RGBColor(0xDD, 0xE5, 0xDA)
                tf_c = shape.text_frame
                tf_c.word_wrap = True
                pc1 = tf_c.paragraphs[0]
                pc1.text = str(c.get("title") or "")
                pc1.font.size = Pt(14)
                pc1.font.bold = True
                pc1.font.color.rgb = DARK
                pc2 = tf_c.add_paragraph()
                pc2.text = str(c.get("body") or "")
                pc2.font.size = Pt(11.5)
                pc2.font.color.rgb = MUTED
            top_y += 1.75

        # Comparison Bar Chart (Left) + Key Takeaways (Right)
        bars = raw_slide.get("chart_bars") or []
        bullets = raw_slide.get("bullets") or []
        if bars:
            ctitle = slide.shapes.add_textbox(Inches(0.7), Inches(top_y), Inches(5.7), Inches(0.35))
            ctp = ctitle.text_frame.paragraphs[0]
            ctp.text = str(raw_slide.get("chart_title") or "Comparison")
            ctp.font.size = Pt(14)
            ctp.font.bold = True
            ctp.font.color.rgb = DARK
            by = top_y + 0.42
            for idx_b, bar in enumerate(bars[:4]):
                lbl_box = slide.shapes.add_textbox(Inches(0.7), Inches(by), Inches(2.1), Inches(0.35))
                lp = lbl_box.text_frame.paragraphs[0]
                lp.text = str(bar.get("label") or "")
                lp.font.size = Pt(11.5)
                lp.font.color.rgb = DARK

                pct = max(5.0, min(100.0, float(bar.get("percent") or 50)))
                bg_bar = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE, Inches(2.85), Inches(by + 0.05), Inches(2.6), Inches(0.24)
                )
                bg_bar.fill.solid()
                bg_bar.fill.fore_color.rgb = BAR_BG
                bg_bar.line.fill.background()

                fg_bar = slide.shapes.add_shape(
                    MSO_SHAPE.ROUNDED_RECTANGLE,
                    Inches(2.85),
                    Inches(by + 0.05),
                    Inches(2.6 * (pct / 100.0)),
                    Inches(0.24),
                )
                fg_bar.fill.solid()
                fg_bar.fill.fore_color.rgb = CORAL if idx_b > 0 else RGBColor(0x9C, 0xA3, 0xAF)
                fg_bar.line.fill.background()

                val_box = slide.shapes.add_textbox(Inches(5.55), Inches(by), Inches(0.9), Inches(0.35))
                vp = val_box.text_frame.paragraphs[0]
                vp.text = str(bar.get("value_label") or "")
                vp.font.size = Pt(11.5)
                vp.font.bold = True
                vp.font.color.rgb = DARK
                by += 0.48

        if bullets:
            bx = 6.8 if bars else 0.7
            bw = 5.8 if bars else 11.9
            b_box = slide.shapes.add_textbox(Inches(bx), Inches(top_y), Inches(bw), Inches(2.6))
            btf = b_box.text_frame
            btf.word_wrap = True
            hp = btf.paragraphs[0]
            hp.text = "Key Takeaways"
            hp.font.size = Pt(14)
            hp.font.bold = True
            hp.font.color.rgb = DARK
            for b in bullets[:5]:
                bp = btf.add_paragraph()
                bp.text = f"•  {b}"
                bp.font.size = Pt(12.5)
                bp.font.color.rgb = DARK

        # Highlight footer banner
        highlight = str(raw_slide.get("highlight") or "").strip()
        if highlight:
            hbox = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(6.55), Inches(11.9), Inches(0.55)
            )
            hbox.fill.solid()
            hbox.fill.fore_color.rgb = CORAL_BG
            hbox.line.color.rgb = RGBColor(0xF5, 0xC2, 0xC7)
            hp2 = hbox.text_frame.paragraphs[0]
            hp2.text = highlight
            hp2.font.size = Pt(12)
            hp2.font.bold = True
            hp2.font.color.rgb = CORAL

        # Presenter Speaker Notes
        notes = raw_slide.get("speaker_notes") or []
        if notes:
            notes_slide = slide.notes_slide
            notes_slide.notes_text_frame.text = "\n".join(f"• {n}" for n in notes)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
