"""Strands-powered Video Overview Agent + Amazon Polly + Buddy-themed Animated Diagram MP4 generator."""

from __future__ import annotations

import asyncio
import logging
import math
import re
import subprocess
import tempfile
import textwrap
import uuid
from pathlib import Path
from typing import Literal

import boto3
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field
from strands import Agent

from backend.agents.model_factory import create_bedrock_model
from backend.core.settings import get_aws_region

logger = logging.getLogger(__name__)

VIDEO_MODEL_CHAIN = [
    "apac.amazon.nova-pro-v1:0",
    "apac.amazon.nova-lite-v1:0",
]

VIDEO_CACHE_DIR = Path(tempfile.gettempdir()) / "buddy_studio_videos"
VIDEO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

FPS = 10
WIDTH = 1280
HEIGHT = 720

# Buddy Brand Palette (from Buddy Case Study · 01 Overview.pdf)
PAPER = "#FAFCF9"
INK = "#20271E"
MUTED_INK = "#5C6659"
FOREST = "#2C6305"
ACTION_GREEN = "#58CC02"
LIME_TINT = "#D7FFB8"
BORDER_SUBTLE = "#DCE3D9"

PASTEL_PAIRS = [
    ("#D7FFB8", "#2C6305"),  # Lime / Forest
    ("#DDF4FF", "#175D91"),  # Sky
    ("#EDD1FF", "#72366E"),  # Lavender
    ("#FFECA6", "#7A4A00"),  # Honey
    ("#FFD8DB", "#A22F39"),  # Coral
]

FONT_DIR = Path(__file__).resolve().parents[2] / "frontend" / "src" / "assets" / "font" / "static"


class VideoSceneItem(BaseModel):
    label: str = Field(max_length=60, description="Short card, diagram node, step, or metric title")
    detail: str = Field(max_length=140, description="Concise supporting explanation")
    metric: str = Field(default="", max_length=24, description="Optional short metric, badge, or node tag")


class VideoSceneSpec(BaseModel):
    id: str = Field(max_length=32)
    chapter_title: str = Field(max_length=40, description="Short chapter label for timeline")
    layout: Literal[
        "title_hero",
        "concept_diagram",
        "three_pillars",
        "process_flow",
        "metrics_bars",
        "takeaways",
    ]
    heading: str = Field(max_length=90, description="Slide headline shown in the video")
    subheading: str = Field(default="", max_length=140)
    narration: str = Field(
        max_length=420,
        description="Natural spoken-word narration for this scene with zero Markdown symbols",
    )
    items: list[VideoSceneItem] = Field(default_factory=list, max_length=4)


class VideoOverviewSpec(BaseModel):
    title: str = Field(max_length=90)
    subtitle: str = Field(max_length=160)
    scenes: list[VideoSceneSpec] = Field(min_length=4, max_length=6)


VIDEO_SYSTEM_PROMPT = """You are the Buddy Video Overview Director inside a Strands AWS pipeline.
Transform the notebook's conversation history and sources into a narrated, multi-chapter explainer video (`VideoOverviewSpec`).

Rules:
1. Scene 1 should use `layout="title_hero"` to introduce the topic.
2. Include at least one `layout="concept_diagram"` (hub-and-spoke relationship diagram) and one `layout="process_flow"` (step-by-step architecture/flow diagram) in the middle scenes, alongside `three_pillars` or `metrics_bars`.
3. Final scene should use `layout="takeaways"` summarizing key takeaways.
4. Every scene's `narration` MUST be natural spoken-word prose with ZERO Markdown symbols (*, #, `, []) — 2 to 4 clear sentences.
5. Ground every fact, diagram node, metric, and concept strictly in the provided notebook context.
"""


def _load_font(size: int, weight: str = "bold") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    weight_map = {
        "black": ["Nunito-Black.ttf", "Nunito-ExtraBold.ttf"],
        "extrabold": ["Nunito-ExtraBold.ttf", "Nunito-Bold.ttf"],
        "bold": ["Nunito-Bold.ttf", "Nunito-SemiBold.ttf"],
        "regular": ["Nunito-Regular.ttf"],
    }
    candidates = [str(FONT_DIR / name) for name in weight_map.get(weight, ["Nunito-Bold.ttf"])]
    candidates.extend(["C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"])
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


FONT_BADGE = _load_font(15, "extrabold")
FONT_TITLE = _load_font(42, "black")
FONT_SUB = _load_font(21, "regular")
FONT_CARD_TITLE = _load_font(22, "extrabold")
FONT_CARD_BODY = _load_font(17, "regular")
FONT_METRIC = _load_font(24, "black")
FONT_CAPTION = _load_font(21, "extrabold")
FONT_META = _load_font(13, "bold")


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def _make_base_canvas() -> Image.Image:
    """Pre-render Buddy's light Paper editorial canvas from the Case Study."""
    img = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(img)
    # Subtle notebook dot/grid pattern
    for gx in range(64, WIDTH, 48):
        for gy in range(88, HEIGHT - 48, 48):
            draw.ellipse([(gx - 1, gy - 1), (gx + 1, gy + 1)], fill="#DCE3D9")
    # Editorial top bar matching Buddy Case Study header
    draw.rectangle([(0, 0), (WIDTH, 5)], fill=ACTION_GREEN)
    draw.line([(64, 52), (WIDTH - 64, 52)], fill=BORDER_SUBTLE, width=1)
    draw.text((64, 24), "BUDDY NOTEBOOKS  /  VIDEO OVERVIEW", font=FONT_META, fill=MUTED_INK)
    return img


BASE_CANVAS = _make_base_canvas()


def _draw_wrapped_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    pos: tuple[int, int],
    font: ImageFont.ImageFont,
    fill: str,
    max_chars: int,
    line_height: int,
    max_lines: int = 4,
) -> None:
    lines = textwrap.wrap(text or "", width=max_chars)[:max_lines]
    x, y = pos
    for idx, line in enumerate(lines):
        draw.text((x, y + idx * line_height), line, font=font, fill=fill)


def _split_caption_chunks(narration: str) -> list[str]:
    words = re.sub(r"\s+", " ", narration or "").strip().split(" ")
    chunks: list[str] = []
    cur: list[str] = []
    for w in words:
        if not w:
            continue
        cur.append(w)
        if len(cur) >= 7 or (len(cur) >= 4 and w.endswith((".", ",", "!", "?", ";"))):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        chunks.append(" ".join(cur))
    return chunks or ["Explainer overview"]


def _draw_kinetic_caption(
    draw: ImageDraw.ImageDraw,
    chunks: list[str],
    t_norm: float,
) -> None:
    """Draw Buddy-themed kinetic pop-up caption pill."""
    idx = min(len(chunks) - 1, int(t_norm * len(chunks)))
    text = chunks[idx]
    chunk_span = 1.0 / max(1, len(chunks))
    local_t = (t_norm - idx * chunk_span) / max(0.01, chunk_span)
    pop = _ease_out_back(min(1.0, local_t * 5.0))
    y_offset = int((1.0 - pop) * 16)

    est_w = min(WIDTH - 160, max(340, len(text) * 12 + 56))
    x0 = (WIDTH - est_w) // 2
    y0 = 604 + y_offset
    x1 = x0 + est_w
    y1 = y0 + 50

    draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=25, fill=INK, outline=ACTION_GREEN, width=2)
    parts = text.split(" ")
    lead = " ".join(parts[:2])
    rest = (" " + " ".join(parts[2:])) if len(parts) > 2 else ""

    text_x = x0 + 26
    text_y = y0 + 11
    draw.text((text_x, text_y), lead, font=FONT_CAPTION, fill=LIME_TINT)
    if rest:
        lead_bbox = draw.textbbox((text_x, text_y), lead, font=FONT_CAPTION)
        draw.text((lead_bbox[2], text_y), rest, font=FONT_CAPTION, fill="#FFFFFF")


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    progress: float,
    color: str,
    width: int = 3,
) -> None:
    if progress <= 0.05:
        return
    sx, sy = start
    ex, ey = end
    cx = int(sx + (ex - sx) * progress)
    cy = int(sy + (ey - sy) * progress)
    draw.line([(sx, sy), (cx, cy)], fill=color, width=width)
    if progress > 0.75:
        angle = math.atan2(ey - sy, ex - sx)
        head_len = 11
        p1 = (int(cx - head_len * math.cos(angle - 0.45)), int(cy - head_len * math.sin(angle - 0.45)))
        p2 = (int(cx - head_len * math.cos(angle + 0.45)), int(cy - head_len * math.sin(angle + 0.45)))
        draw.polygon([(cx, cy), p1, p2], fill=color)


def _render_animated_frame(
    scene: VideoSceneSpec,
    scene_idx: int,
    total_scenes: int,
    caption_chunks: list[str],
    t_sec: float,
    dur_sec: float,
) -> bytes:
    """Render one Buddy-themed animated 1280x720 RGB frame."""
    img = BASE_CANVAS.copy()
    draw = ImageDraw.Draw(img)

    t_norm = max(0.0, min(1.0, t_sec / max(0.1, dur_sec)))
    intro_p = _ease_out_cubic(t_sec / 0.5)
    slide_x = int((1.0 - intro_p) * -32)
    title_y_off = int((1.0 - intro_p) * 18)

    # Top-right chapter indicator
    draw.text(
        (WIDTH - 220, 24),
        f"CHAPTER {scene_idx + 1:02d} / {total_scenes:02d}",
        font=FONT_META,
        fill=MUTED_INK,
    )

    # Forest green pill badge (exact Buddy Case Study Page 1 motif)
    pill_text = scene.chapter_title.upper()
    pill_w = max(160, min(320, len(pill_text) * 10 + 44))
    draw.rounded_rectangle(
        [(64 + slide_x, 66), (64 + slide_x + pill_w, 96)],
        radius=15,
        fill=FOREST,
    )
    draw.text((82 + slide_x, 72), pill_text[:28], font=FONT_BADGE, fill="#FFFFFF")

    # Heading + Subheading in Ink (#20271E)
    _draw_wrapped_text(
        draw,
        scene.heading,
        (64, 108 + title_y_off),
        FONT_TITLE,
        INK,
        max_chars=52,
        line_height=48,
        max_lines=2,
    )
    if scene.subheading:
        _draw_wrapped_text(
            draw,
            scene.subheading,
            (64, 206 + title_y_off),
            FONT_SUB,
            MUTED_INK,
            max_chars=84,
            line_height=26,
            max_lines=2,
        )

    items = scene.items[:4]
    content_top = 264
    active_item = int(t_norm * max(1, len(items))) % max(1, len(items))
    pulse = 0.5 + 0.5 * math.sin(t_sec * 4.5)

    if scene.layout == "title_hero":
        # Buddy Case Study Page 1 stacked pastel notebook cards + highlight chips
        draw.rounded_rectangle(
            [(64, content_top), (WIDTH - 64, 582)],
            radius=24,
            fill=LIME_TINT,
            outline="#B8E994",
            width=2,
        )
        if items:
            cols = min(len(items), 3)
            card_w = (WIDTH - 192 - (cols - 1) * 24) // max(cols, 1)
            for i, it in enumerate(items[:3]):
                stagger = _ease_out_back((t_sec - (0.14 + i * 0.16)) / 0.45)
                if stagger <= 0.02:
                    continue
                cy_off = int((1.0 - min(1.0, stagger)) * 30)
                cx = 96 + i * (card_w + 24)
                cy = content_top + 28 + cy_off
                is_spot = i == active_item
                draw.rounded_rectangle(
                    [(cx, cy), (cx + card_w, 550)],
                    radius=18,
                    fill="#FFFFFF",
                    outline=ACTION_GREEN if is_spot else BORDER_SUBTLE,
                    width=3 if is_spot else 2,
                )
                if it.metric:
                    draw.text((cx + 22, cy + 18), it.metric, font=FONT_METRIC, fill=FOREST)
                _draw_wrapped_text(draw, it.label, (cx + 22, cy + 56), FONT_CARD_TITLE, INK, max_chars=22, line_height=28, max_lines=2)
                _draw_wrapped_text(draw, it.detail, (cx + 22, cy + 120), FONT_CARD_BODY, MUTED_INK, max_chars=28, line_height=23, max_lines=4)

    elif scene.layout == "concept_diagram":
        # Hub-and-spoke animated architecture/concept diagram in Buddy theme
        draw.rounded_rectangle(
            [(64, content_top), (WIDTH - 64, 585)],
            radius=24,
            fill="#FFFFFF",
            outline=BORDER_SUBTLE,
            width=2,
        )
        hub_cx, hub_cy = WIDTH // 2, content_top + 160
        hub_w, hub_h = 250, 96
        node_positions = [
            (110, content_top + 26),
            (WIDTH - 390, content_top + 26),
            (110, content_top + 196),
            (WIDTH - 390, content_top + 196),
        ]
        node_w, node_h = 280, 108

        # Draw animated connector arrows from Hub -> Satellite Nodes
        for i, it in enumerate(items[:4]):
            nx, ny = node_positions[i]
            ncx, ncy = nx + node_w // 2, ny + node_h // 2
            conn_p = _ease_out_cubic((t_sec - (0.18 + i * 0.16)) / 0.4)
            is_spot = i == active_item
            _, accent = PASTEL_PAIRS[i % len(PASTEL_PAIRS)]
            _draw_arrow(
                draw,
                (hub_cx, hub_cy),
                (ncx, ncy),
                conn_p,
                ACTION_GREEN if is_spot else accent,
                width=4 if is_spot else 2,
            )

        # Draw Central Forest Hub
        hub_p = _ease_out_back(t_sec / 0.4)
        if hub_p > 0.05:
            draw.rounded_rectangle(
                [(hub_cx - hub_w // 2, hub_cy - hub_h // 2), (hub_cx + hub_w // 2, hub_cy + hub_h // 2)],
                radius=22,
                fill=FOREST,
                outline=ACTION_GREEN,
                width=3,
            )
            _draw_wrapped_text(
                draw,
                scene.chapter_title,
                (hub_cx - hub_w // 2 + 22, hub_cy - 22),
                FONT_CARD_TITLE,
                "#FFFFFF",
                max_chars=18,
                line_height=26,
                max_lines=2,
            )

        # Draw Pastel Satellite Diagram Nodes
        for i, it in enumerate(items[:4]):
            stagger = _ease_out_back((t_sec - (0.25 + i * 0.16)) / 0.4)
            if stagger <= 0.02:
                continue
            nx, ny = node_positions[i]
            ny += int((1.0 - min(1.0, stagger)) * 18)
            fill_col, acc_col = PASTEL_PAIRS[i % len(PASTEL_PAIRS)]
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(nx, ny), (nx + node_w, ny + node_h)],
                radius=18,
                fill=fill_col,
                outline=ACTION_GREEN if is_spot else acc_col,
                width=3 if is_spot else 2,
            )
            _draw_wrapped_text(draw, it.label, (nx + 18, ny + 14), FONT_CARD_TITLE, INK, max_chars=21, line_height=25, max_lines=1)
            _draw_wrapped_text(draw, it.detail, (nx + 18, ny + 46), FONT_CARD_BODY, INK, max_chars=29, line_height=21, max_lines=2)

    elif scene.layout == "three_pillars":
        cols = max(1, min(len(items), 3))
        card_w = (WIDTH - 128 - (cols - 1) * 24) // cols
        for i, it in enumerate(items[:3]):
            stagger = _ease_out_back((t_sec - (0.12 + i * 0.18)) / 0.45)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 32)
            cx = 64 + i * (card_w + 24)
            cy = content_top + cy_off
            fill_col, acc_col = PASTEL_PAIRS[i % len(PASTEL_PAIRS)]
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(cx, cy), (cx + card_w, 582)],
                radius=22,
                fill=fill_col,
                outline=ACTION_GREEN if is_spot else acc_col,
                width=3 if is_spot else 2,
            )
            badge = it.metric or f"0{i + 1}"
            draw.rounded_rectangle([(cx + 22, cy + 20), (cx + 100, cy + 52)], radius=12, fill="#FFFFFF")
            draw.text((cx + 36, cy + 26), badge[:8], font=FONT_BADGE, fill=acc_col)
            _draw_wrapped_text(draw, it.label, (cx + 22, cy + 72), FONT_CARD_TITLE, INK, max_chars=22, line_height=28, max_lines=2)
            _draw_wrapped_text(draw, it.detail, (cx + 22, cy + 140), FONT_CARD_BODY, INK, max_chars=28, line_height=24, max_lines=5)

    elif scene.layout == "process_flow":
        steps = max(1, min(len(items), 4))
        gap = 38
        box_w = (WIDTH - 128 - (steps - 1) * gap) // steps
        for i, it in enumerate(items[:4]):
            stagger = _ease_out_back((t_sec - (0.1 + i * 0.2)) / 0.45)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 28)
            bx = 64 + i * (box_w + gap)
            by = content_top + 10 + cy_off
            fill_col, acc_col = PASTEL_PAIRS[i % len(PASTEL_PAIRS)]
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(bx, by), (bx + box_w, 578)],
                radius=20,
                fill=fill_col,
                outline=ACTION_GREEN if is_spot else acc_col,
                width=3 if is_spot else 2,
            )
            draw.ellipse([(bx + 20, by + 20), (bx + 60, by + 60)], fill=FOREST if is_spot else acc_col)
            draw.text((bx + 34, by + 29), str(i + 1), font=FONT_BADGE, fill="#FFFFFF")
            _draw_wrapped_text(draw, it.label, (bx + 20, by + 78), FONT_CARD_TITLE, INK, max_chars=16, line_height=26, max_lines=2)
            _draw_wrapped_text(draw, it.detail, (bx + 20, by + 142), FONT_CARD_BODY, INK, max_chars=20, line_height=23, max_lines=5)
            if i < steps - 1:
                arrow_p = _ease_out_cubic((t_sec - (0.28 + i * 0.2)) / 0.3)
                _draw_arrow(
                    draw,
                    (bx + box_w + 4, content_top + 160),
                    (bx + box_w + gap - 4, content_top + 160),
                    arrow_p,
                    FOREST,
                    width=4,
                )

    elif scene.layout == "metrics_bars":
        draw.rounded_rectangle([(64, content_top), (WIDTH - 64, 582)], radius=22, fill="#FFFFFF", outline=BORDER_SUBTLE, width=2)
        for i, it in enumerate(items[:4]):
            ry = content_top + 28 + i * 74
            _draw_wrapped_text(draw, it.label, (96, ry), FONT_CARD_TITLE, INK, max_chars=26, line_height=28, max_lines=1)
            pct = 78 - i * 12
            m_num = re.search(r"(\d+)", it.metric or "")
            if m_num:
                pct = max(15, min(100, int(m_num.group(1))))
            grow = _ease_out_cubic((t_sec - (0.14 + i * 0.16)) / 0.7)
            bar_x = 460
            bar_max_w = 560
            draw.rounded_rectangle([(bar_x, ry + 4), (bar_x + bar_max_w, ry + 34)], radius=12, fill="#EEF2EC")
            _, acc_col = PASTEL_PAIRS[i % len(PASTEL_PAIRS)]
            fill_w = max(24, int(bar_max_w * (pct / 100.0) * grow))
            draw.rounded_rectangle([(bar_x, ry + 4), (bar_x + fill_w, ry + 34)], radius=12, fill=ACTION_GREEN if i == 0 else acc_col)
            val_txt = it.metric or f"{int(pct * grow)}%"
            draw.text((bar_x + bar_max_w + 24, ry + 2), val_txt[:10], font=FONT_CARD_TITLE, fill=INK)

    else:  # takeaways (Page 2 / Page 8 Buddy Case Study layout: pastel cards + Forest contrast card)
        cols = 2
        card_w = (WIDTH - 152) // cols
        card_h = 148
        for i, it in enumerate(items[:4]):
            stagger = _ease_out_back((t_sec - (0.12 + i * 0.15)) / 0.4)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 22)
            col = i % 2
            row = i // 2
            cx = 64 + col * (card_w + 24)
            cy = content_top + row * (card_h + 18) + cy_off
            is_forest = i == 0
            fill_col = FOREST if is_forest else PASTEL_PAIRS[i % len(PASTEL_PAIRS)][0]
            txt_col = "#FFFFFF" if is_forest else INK
            sub_col = "#E7FAD5" if is_forest else MUTED_INK
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(cx, cy), (cx + card_w, cy + card_h)],
                radius=18,
                fill=fill_col,
                outline=ACTION_GREEN if is_spot else BORDER_SUBTLE,
                width=3 if is_spot else 2,
            )
            _draw_wrapped_text(draw, f"✓ {it.label}", (cx + 22, cy + 18), FONT_CARD_TITLE, txt_col, max_chars=36, line_height=28, max_lines=1)
            _draw_wrapped_text(draw, it.detail, (cx + 22, cy + 56), FONT_CARD_BODY, sub_col, max_chars=48, line_height=23, max_lines=3)

    # Kinetic Caption Pop-up in Buddy Ink + Lime
    _draw_kinetic_caption(draw, caption_chunks, t_norm)

    # Subtle live Forest/Action Green waveform indicator in top-right
    for b in range(5):
        bh = int(5 + 9 * abs(math.sin(t_sec * 6.0 + b * 0.9)))
        bx = WIDTH - 285 + b * 9
        draw.rounded_rectangle([(bx, 29 - bh), (bx + 5, 29 + bh)], radius=2, fill=ACTION_GREEN if pulse > 0.3 else FOREST)

    # Smooth scene-level progress bar at very bottom
    overall_p = (scene_idx + t_norm) / max(1, total_scenes)
    draw.rectangle([(64, 682), (WIDTH - 64, 690)], fill=BORDER_SUBTLE)
    draw.rectangle([(64, 682), (64 + int((WIDTH - 128) * overall_p), 690)], fill=ACTION_GREEN)

    return img.tobytes()


GENERATIVE_VOICES = {"Ruth", "Matthew", "Danielle", "Stephen", "Joanna", "Salli"}


def _synthesize_polly_mp3(polly_client, text: str, voice_id: str, out_path: Path) -> None:
    clean = re.sub(r"[*_`#\[\]]+", "", text).strip() or "Overview."
    # Prefer Amazon Polly Generative engine (us-east-1) for natural human-like prosody
    if voice_id in GENERATIVE_VOICES:
        try:
            gen_client = boto3.client("polly", region_name="us-east-1")
            resp = gen_client.synthesize_speech(
                Text=clean[:2800],
                OutputFormat="mp3",
                VoiceId=voice_id,
                Engine="generative",
            )
            out_path.write_bytes(resp["AudioStream"].read())
            return
        except Exception:
            pass
    try:
        resp = polly_client.synthesize_speech(
            Text=clean[:2800],
            OutputFormat="mp3",
            VoiceId=voice_id,
            Engine="neural",
        )
    except Exception:
        resp = polly_client.synthesize_speech(
            Text=clean[:2800],
            OutputFormat="mp3",
            VoiceId=voice_id,
            Engine="standard",
        )
    out_path.write_bytes(resp["AudioStream"].read())


def _probe_audio_duration(mp3_path: Path) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        val = float(res.stdout.strip())
        if val > 0.2:
            return val
    except Exception:
        pass
    return 6.0


def _build_mp4_sync(
    spec: VideoOverviewSpec,
    voice_id: str,
    region: str,
) -> tuple[str, list[dict[str, object]], float]:
    """Synthesize Polly audio per scene, render Buddy-themed animated frames, and mux into MP4."""
    polly = boto3.client("polly", region_name=region)
    video_id = uuid.uuid4().hex
    out_mp4 = VIDEO_CACHE_DIR / f"{video_id}.mp4"

    with tempfile.TemporaryDirectory(prefix="buddy_vid_") as tmp:
        tmp_dir = Path(tmp)
        audio_list_lines: list[str] = []
        scene_payloads: list[dict[str, object]] = []
        scene_durations: list[float] = []

        cursor = 0.0
        for idx, scene in enumerate(spec.scenes):
            mp3_path = tmp_dir / f"scene_{idx:02d}.mp3"
            _synthesize_polly_mp3(polly, scene.narration, voice_id, mp3_path)
            dur = _probe_audio_duration(mp3_path)
            audio_list_lines.append(f"file '{mp3_path.as_posix()}'")
            scene_durations.append(dur)
            scene_payloads.append(
                {
                    **scene.model_dump(),
                    "start_sec": round(cursor, 2),
                    "duration_sec": round(dur, 2),
                    "end_sec": round(cursor + dur, 2),
                }
            )
            cursor += dur

        audio_txt = tmp_dir / "audio_list.txt"
        audio_txt.write_text("\n".join(audio_list_lines), encoding="utf-8")
        merged_mp3 = tmp_dir / "merged.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(audio_txt), "-c", "copy", str(merged_mp3)],
            capture_output=True,
            check=True,
        )

        ffmpeg_log = tmp_dir / "ffmpeg.log"
        with ffmpeg_log.open("wb") as err_fh:
            proc = subprocess.Popen(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-vcodec",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    f"{WIDTH}x{HEIGHT}",
                    "-r",
                    str(FPS),
                    "-i",
                    "-",
                    "-i",
                    str(merged_mp3),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(out_mp4),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=err_fh,
            )

            assert proc.stdin is not None
            total = len(spec.scenes)
            for idx, (scene, dur) in enumerate(zip(spec.scenes, scene_durations)):
                chunks = _split_caption_chunks(scene.narration)
                n_frames = max(FPS, int(round(dur * FPS)))
                for f in range(n_frames):
                    t_sec = f / float(FPS)
                    frame_bytes = _render_animated_frame(scene, idx, total, chunks, t_sec, dur)
                    proc.stdin.write(frame_bytes)
            proc.stdin.close()
            ret = proc.wait(timeout=120)
        if ret != 0:
            err_tail = ffmpeg_log.read_text(errors="ignore")[-400:]
            raise RuntimeError(f"FFmpeg mux failed: {err_tail}")

    return video_id, scene_payloads, round(cursor, 2)


async def generate_video_overview_with_agent(
    notebook_title: str,
    context_text: str,
    format_style: str = "Explainer",
    voice_id: str = "Ruth",
) -> dict[str, object]:
    """Run Strands Video Overview Agent + Amazon Polly + Buddy-themed Animated Diagram MP4 muxing."""
    scene_target = "4 concise scenes" if format_style.lower() == "brief" else "5 rich scenes"
    prompt = (
        f"{context_text}\n\n"
        f"Create a {format_style} Video Overview ({scene_target}) for '{notebook_title}'. "
        "Include a clear title, subtitle, and scenes using title_hero, concept_diagram (hub-and-spoke diagram), "
        "process_flow (step diagram), three_pillars, metrics_bars, and takeaways with natural spoken narration."
    )

    spec: VideoOverviewSpec | None = None
    last_err: Exception | None = None
    for model_id in VIDEO_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_video_overview_agent",
                description="Plans narrated multi-chapter explainer videos with diagrams from notebook knowledge",
                system_prompt=VIDEO_SYSTEM_PROMPT,
                callback_handler=None,
            )
            res = await asyncio.wait_for(
                agent.invoke_async(
                    prompt,
                    structured_output_model=VideoOverviewSpec,
                    limits={"structured_output_attempts": 2, "turns": 3},
                ),
                timeout=40.0,
            )
            if isinstance(res.structured_output, VideoOverviewSpec):
                spec = res.structured_output
                logger.info(
                    "video_overview_agent_succeeded",
                    extra={"model_id": model_id, "scenes": len(spec.scenes)},
                )
                break
        except Exception as exc:
            last_err = exc
            logger.warning(
                "video_overview_agent_failover",
                extra={"model_id": model_id, "error": f"{type(exc).__name__}: {exc}"},
            )

    if spec is None:
        raise RuntimeError(f"Video Overview Agent failed: {type(last_err).__name__}: {last_err}")

    region = get_aws_region() or "ap-south-1"
    video_id, scenes, total_duration = await asyncio.to_thread(
        _build_mp4_sync,
        spec,
        voice_id,
        region,
    )

    return {
        "video_id": video_id,
        "video_url": f"/api/v1/notebooks/studio/video-overview/file/{video_id}.mp4",
        "title": spec.title,
        "subtitle": spec.subtitle,
        "format": format_style,
        "resolution": "720p",
        "total_duration_sec": total_duration,
        "scenes": scenes,
    }
