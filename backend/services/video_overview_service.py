"""Strands-powered Video Overview Agent + Amazon Polly + Animated Pillow/FFmpeg MP4 generator."""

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


class VideoSceneItem(BaseModel):
    label: str = Field(max_length=60, description="Short card, step, or metric title")
    detail: str = Field(max_length=140, description="Concise supporting explanation")
    metric: str = Field(default="", max_length=24, description="Optional short metric or step badge like '72%' or '01'")


class VideoSceneSpec(BaseModel):
    id: str = Field(max_length=32)
    chapter_title: str = Field(max_length=40, description="Short chapter label for timeline")
    layout: Literal["title_hero", "three_pillars", "process_flow", "metrics_bars", "takeaways"]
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
2. Middle scenes should alternate visual layouts (`three_pillars`, `process_flow`, `metrics_bars`) with 3-4 crisp `items` each.
3. Final scene should use `layout="takeaways"` summarizing key takeaways.
4. Every scene's `narration` MUST be natural spoken-word prose with ZERO Markdown symbols (*, #, `, []) — 2 to 4 clear sentences.
5. Ground every fact, metric, and concept strictly in the provided notebook context.
"""


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


FONT_BADGE = _load_font(17, bold=True)
FONT_TITLE = _load_font(40, bold=True)
FONT_SUB = _load_font(21, bold=False)
FONT_CARD_TITLE = _load_font(23, bold=True)
FONT_CARD_BODY = _load_font(18, bold=False)
FONT_METRIC = _load_font(26, bold=True)
FONT_CAPTION = _load_font(22, bold=True)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def _make_base_canvas() -> Image.Image:
    """Pre-render the dark-slate studio background grid once for fast per-frame copying."""
    img = Image.new("RGB", (WIDTH, HEIGHT), "#131e2a")
    draw = ImageDraw.Draw(img)
    for gx in range(0, WIDTH, 64):
        draw.line([(gx, 0), (gx, HEIGHT)], fill="#1a2938", width=1)
    for gy in range(0, HEIGHT, 64):
        draw.line([(0, gy), (WIDTH, gy)], fill="#1a2938", width=1)
    # Top accent bar
    draw.rectangle([(0, 0), (WIDTH, 5)], fill="#58cc02")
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
    """Split narration into punchy 5-8 word kinetic caption chunks."""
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
    t_sec: float,
) -> None:
    """Draw a pro-edited pop-up caption pill at the bottom of the frame."""
    idx = min(len(chunks) - 1, int(t_norm * len(chunks)))
    text = chunks[idx]
    chunk_span = 1.0 / max(1, len(chunks))
    local_t = (t_norm - idx * chunk_span) / max(0.01, chunk_span)
    pop = _ease_out_back(min(1.0, local_t * 5.0))
    y_offset = int((1.0 - pop) * 18)

    est_w = min(WIDTH - 160, max(320, len(text) * 13 + 56))
    x0 = (WIDTH - est_w) // 2
    y0 = 602 + y_offset
    x1 = x0 + est_w
    y1 = y0 + 52

    draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=26, fill="#0b131c", outline="#58cc02", width=2)
    # Highlight first 2 words in bright green for kinetic emphasis
    parts = text.split(" ")
    lead = " ".join(parts[:2])
    rest = (" " + " ".join(parts[2:])) if len(parts) > 2 else ""

    text_x = x0 + 28
    text_y = y0 + 12
    draw.text((text_x, text_y), lead, font=FONT_CAPTION, fill="#86efac")
    if rest:
        lead_bbox = draw.textbbox((text_x, text_y), lead, font=FONT_CAPTION)
        draw.text((lead_bbox[2], text_y), rest, font=FONT_CAPTION, fill="#f8fafc")


def _render_animated_frame(
    scene: VideoSceneSpec,
    scene_idx: int,
    total_scenes: int,
    caption_chunks: list[str],
    t_sec: float,
    dur_sec: float,
) -> bytes:
    """Render one animated 1280x720 RGB frame at time `t_sec` within the scene."""
    img = BASE_CANVAS.copy()
    draw = ImageDraw.Draw(img)

    t_norm = max(0.0, min(1.0, t_sec / max(0.1, dur_sec)))
    intro_p = _ease_out_cubic(t_sec / 0.55)
    slide_x = int((1.0 - intro_p) * -40)
    title_y_off = int((1.0 - intro_p) * 20)

    # Top pill badge
    pill_text = f"CHAPTER {scene_idx + 1} / {total_scenes}  ·  {scene.chapter_title.upper()}"
    draw.rounded_rectangle(
        [(64 + slide_x, 34), (490 + slide_x, 72)],
        radius=18,
        fill="#1f354a",
        outline="#38bdf8",
        width=2,
    )
    draw.text((84 + slide_x, 43), pill_text[:38], font=FONT_BADGE, fill="#7dd3fc")

    # Heading + Subheading
    _draw_wrapped_text(
        draw,
        scene.heading,
        (64, 88 + title_y_off),
        FONT_TITLE,
        "#f8fafc",
        max_chars=50,
        line_height=48,
        max_lines=2,
    )
    if scene.subheading:
        _draw_wrapped_text(
            draw,
            scene.subheading,
            (64, 188 + title_y_off),
            FONT_SUB,
            "#94a3b8",
            max_chars=82,
            line_height=28,
            max_lines=2,
        )

    items = scene.items[:4]
    content_top = 256
    active_item = int(t_norm * max(1, len(items))) % max(1, len(items))
    pulse = 0.5 + 0.5 * math.sin(t_sec * 4.5)

    if scene.layout == "title_hero":
        draw.rounded_rectangle([(64, content_top), (WIDTH - 64, 575)], radius=24, fill="#1a2a3b", outline="#33516e", width=2)
        if items:
            cols = min(len(items), 3)
            card_w = (WIDTH - 192 - (cols - 1) * 24) // max(cols, 1)
            for i, it in enumerate(items[:3]):
                stagger = _ease_out_back((t_sec - (0.15 + i * 0.18)) / 0.45)
                if stagger <= 0.02:
                    continue
                cy_off = int((1.0 - min(1.0, stagger)) * 35)
                cx = 96 + i * (card_w + 24)
                cy = content_top + 32 + cy_off
                is_spot = i == active_item
                outline_col = "#58cc02" if is_spot else "#3e6587"
                draw.rounded_rectangle([(cx, cy), (cx + card_w, 545)], radius=18, fill="#22364a", outline=outline_col, width=3 if is_spot else 2)
                if it.metric:
                    draw.text((cx + 22, cy + 18), it.metric, font=FONT_METRIC, fill="#58cc02")
                _draw_wrapped_text(draw, it.label, (cx + 22, cy + 58), FONT_CARD_TITLE, "#ffffff", max_chars=22, line_height=28, max_lines=2)
                _draw_wrapped_text(draw, it.detail, (cx + 22, cy + 122), FONT_CARD_BODY, "#cbd5e1", max_chars=28, line_height=24, max_lines=4)

    elif scene.layout == "three_pillars":
        cols = max(1, min(len(items), 3))
        card_w = (WIDTH - 128 - (cols - 1) * 24) // cols
        accents = ["#58cc02", "#38bdf8", "#a78bfa"]
        for i, it in enumerate(items[:3]):
            stagger = _ease_out_back((t_sec - (0.12 + i * 0.2)) / 0.45)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 40)
            cx = 64 + i * (card_w + 24)
            cy = content_top + cy_off
            acc = accents[i % len(accents)]
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(cx, cy), (cx + card_w, 580)],
                radius=22,
                fill="#1f3245" if is_spot else "#1b2b3c",
                outline=acc if is_spot else "#345370",
                width=3 if is_spot else 2,
            )
            draw.rounded_rectangle([(cx + 24, cy + 22), (cx + 102, cy + 58)], radius=12, fill="#13202d", outline=acc, width=2)
            badge = it.metric or f"0{i + 1}"
            draw.text((cx + 38, cy + 29), badge[:8], font=FONT_BADGE, fill=acc)
            _draw_wrapped_text(draw, it.label, (cx + 24, cy + 78), FONT_CARD_TITLE, "#f8fafc", max_chars=22, line_height=30, max_lines=2)
            _draw_wrapped_text(draw, it.detail, (cx + 24, cy + 148), FONT_CARD_BODY, "#cbd5e1", max_chars=28, line_height=25, max_lines=5)

    elif scene.layout == "process_flow":
        steps = max(1, min(len(items), 4))
        gap = 36
        box_w = (WIDTH - 128 - (steps - 1) * gap) // steps
        for i, it in enumerate(items[:4]):
            stagger = _ease_out_back((t_sec - (0.1 + i * 0.22)) / 0.45)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 30)
            bx = 64 + i * (box_w + gap)
            by = content_top + 12 + cy_off
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(bx, by), (bx + box_w, 575)],
                radius=20,
                fill="#203448" if is_spot else "#1b2b3c",
                outline="#58cc02" if is_spot else "#38bdf8",
                width=3 if is_spot else 2,
            )
            draw.ellipse([(bx + 20, by + 22), (bx + 62, by + 64)], fill="#58cc02" if is_spot else "#38bdf8")
            draw.text((bx + 35, by + 32), str(i + 1), font=FONT_BADGE, fill="#0f172a")
            _draw_wrapped_text(draw, it.label, (bx + 20, by + 84), FONT_CARD_TITLE, "#ffffff", max_chars=16, line_height=28, max_lines=2)
            _draw_wrapped_text(draw, it.detail, (bx + 20, by + 152), FONT_CARD_BODY, "#cbd5e1", max_chars=20, line_height=24, max_lines=5)
            if i < steps - 1:
                arrow_p = _ease_out_cubic((t_sec - (0.3 + i * 0.22)) / 0.3)
                if arrow_p > 0.05:
                    ax = bx + box_w + 6
                    ay = content_top + 155
                    draw.line([(ax, ay), (ax + int((gap - 12) * arrow_p), ay)], fill="#58cc02", width=4)

    elif scene.layout == "metrics_bars":
        draw.rounded_rectangle([(64, content_top), (WIDTH - 64, 580)], radius=22, fill="#1b2b3c", outline="#345370", width=2)
        bar_colors = ["#58cc02", "#38bdf8", "#a78bfa", "#fbbf24"]
        for i, it in enumerate(items[:4]):
            ry = content_top + 26 + i * 74
            _draw_wrapped_text(draw, it.label, (96, ry), FONT_CARD_TITLE, "#f8fafc", max_chars=26, line_height=28, max_lines=1)
            pct = 75 - i * 12
            m_num = re.search(r"(\d+)", it.metric or "")
            if m_num:
                pct = max(15, min(100, int(m_num.group(1))))
            grow = _ease_out_cubic((t_sec - (0.15 + i * 0.16)) / 0.7)
            bar_x = 460
            bar_max_w = 560
            draw.rounded_rectangle([(bar_x, ry + 4), (bar_x + bar_max_w, ry + 34)], radius=12, fill="#111c27")
            fill_w = max(24, int(bar_max_w * (pct / 100.0) * grow))
            draw.rounded_rectangle([(bar_x, ry + 4), (bar_x + fill_w, ry + 34)], radius=12, fill=bar_colors[i % len(bar_colors)])
            val_txt = it.metric or f"{int(pct * grow)}%"
            draw.text((bar_x + bar_max_w + 24, ry + 2), val_txt[:10], font=FONT_CARD_TITLE, fill="#e2e8f0")

    else:  # takeaways
        cols = 2
        card_w = (WIDTH - 152) // cols
        card_h = 148
        for i, it in enumerate(items[:4]):
            stagger = _ease_out_back((t_sec - (0.12 + i * 0.15)) / 0.4)
            if stagger <= 0.02:
                continue
            cy_off = int((1.0 - min(1.0, stagger)) * 25)
            col = i % 2
            row = i // 2
            cx = 64 + col * (card_w + 24)
            cy = content_top + row * (card_h + 18) + cy_off
            is_spot = i == active_item
            draw.rounded_rectangle(
                [(cx, cy), (cx + card_w, cy + card_h)],
                radius=18,
                fill="#1f3245" if is_spot else "#1b2b3c",
                outline="#58cc02" if is_spot else "#2f4d36",
                width=3 if is_spot else 2,
            )
            _draw_wrapped_text(draw, f"✓ {it.label}", (cx + 22, cy + 18), FONT_CARD_TITLE, "#86efac", max_chars=36, line_height=28, max_lines=1)
            _draw_wrapped_text(draw, it.detail, (cx + 22, cy + 58), FONT_CARD_BODY, "#e2e8f0", max_chars=48, line_height=24, max_lines=3)

    # Kinetic Caption Pop-up inside the video
    _draw_kinetic_caption(draw, caption_chunks, t_norm, t_sec)

    # Subtle live waveform indicator in top-right
    for b in range(5):
        bh = int(6 + 10 * abs(math.sin(t_sec * 6.0 + b * 0.9)))
        bx = WIDTH - 110 + b * 9
        draw.rounded_rectangle([(bx, 54 - bh), (bx + 5, 54 + bh)], radius=2, fill="#58cc02" if pulse > 0.3 else "#7dd3fc")

    # Smooth scene-level progress bar at very bottom
    overall_p = (scene_idx + t_norm) / max(1, total_scenes)
    draw.rectangle([(64, 682), (WIDTH - 64, 690)], fill="#223548")
    draw.rectangle([(64, 682), (64 + int((WIDTH - 128) * overall_p), 690)], fill="#58cc02")

    return img.tobytes()


def _synthesize_polly_mp3(polly_client, text: str, voice_id: str, out_path: Path) -> None:
    clean = re.sub(r"[*_`#\[\]]+", "", text).strip() or "Overview."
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
    """Synthesize Polly audio per scene, render animated 12fps frames, and pipe to ffmpeg."""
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

        # Stream raw RGB24 frames directly into ffmpeg stdin; log stderr to file to avoid pipe deadlock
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
    voice_id: str = "Kajal",
) -> dict[str, object]:
    """Run Strands Video Overview Agent + Amazon Polly + Animated FFmpeg MP4 muxing."""
    scene_target = "4 concise scenes" if format_style.lower() == "brief" else "5 rich scenes"
    prompt = (
        f"{context_text}\n\n"
        f"Create a {format_style} Video Overview ({scene_target}) for '{notebook_title}'. "
        "Include a clear title, subtitle, and scenes with varied layouts (title_hero, three_pillars, process_flow, metrics_bars, takeaways) "
        "and natural spoken narration."
    )

    spec: VideoOverviewSpec | None = None
    last_err: Exception | None = None
    for model_id in VIDEO_MODEL_CHAIN:
        try:
            agent = Agent(
                model=create_bedrock_model(model_id=model_id),
                name="buddy_video_overview_agent",
                description="Plans narrated multi-chapter explainer videos from notebook knowledge",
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
