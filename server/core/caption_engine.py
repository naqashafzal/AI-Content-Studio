"""
server/core/caption_engine.py

Unified Global Subtitle & Caption Template Engine.
Reads the user's global caption settings from config.json (font, size, template,
accent color, vertical position, words-per-group, uppercase) so every feature in
AI Content Studio (Quick Creator, VideoFX Flow, Director, Clipper, Dubbing) renders
consistent, studio-grade burned-in subtitles from a single source of truth.
"""

from __future__ import annotations

import logging
import os
import subprocess
from typing import Any, Dict, List, Optional

import pysubs2

from config import load_config

# ASS uses BGR hex (not RGB)
ACCENT_BGR_MAP: Dict[str, str] = {
    "Cyan": "F1FC66",
    "Gold": "24BFFB",
    "Emerald": "99D334",
    "Rose": "8571FB",
    "White": "FFFFFF",
}

CAPTION_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "Viral Pop": {
        "outline": 6,
        "shadow": 3,
        "borderstyle": 1,
        "bold": True,
        "scale_pop": 108,
        "back_alpha": 160,
    },
    "Hormozi Gold": {
        "outline": 7,
        "shadow": 4,
        "borderstyle": 1,
        "bold": True,
        "scale_pop": 112,
        "back_alpha": 180,
    },
    "Netflix Cinema": {
        "outline": 3,
        "shadow": 2,
        "borderstyle": 1,
        "bold": False,
        "scale_pop": 100,
        "back_alpha": 120,
    },
    "Minimal Clean": {
        "outline": 2,
        "shadow": 1,
        "borderstyle": 1,
        "bold": False,
        "scale_pop": 102,
        "back_alpha": 100,
    },
    "Neon Box": {
        "outline": 4,
        "shadow": 0,
        "borderstyle": 3,
        "bold": True,
        "scale_pop": 105,
        "back_alpha": 185,
    },
}


def resolve_caption_style(
    aspect_ratio: str = "16:9",
    config_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Merges global config.json caption settings with optional per-job overrides."""
    cfg = load_config()
    ov = config_override or {}

    def _pick(key: str, default: Any) -> Any:
        val = ov.get(key)
        if val is not None and val != "":
            return val
        cval = cfg.get(key)
        if cval is not None and cval != "":
            return cval
        return default

    is_vertical = str(aspect_ratio or "16:9").startswith("9:16")
    is_square = str(aspect_ratio or "16:9").startswith("1:1")
    play_w = 1080 if (is_vertical or is_square) else 1920
    play_h = 1920 if is_vertical else 1080

    theme = str(_pick("CAPTION_THEME", "Viral Pop"))
    if theme not in CAPTION_TEMPLATES:
        theme = "Viral Pop"
    tpl = CAPTION_TEMPLATES[theme]

    font_name = str(_pick("CAPTION_FONT", "Segoe UI Black" if os.name == "nt" else "Montserrat ExtraBold"))
    raw_size = int(float(_pick("CAPTION_FONT_SIZE", 72)))
    # Clamp reasonable range and adapt gently for landscape vs vertical
    base_size = max(32, min(120, raw_size))
    font_size = base_size if is_vertical else max(32, int(round(base_size * 0.86)))

    accent = str(_pick("CAPTION_ACCENT", "Cyan"))
    accent_bgr = ACCENT_BGR_MAP.get(accent, "F1FC66")

    position = str(_pick("CAPTION_POSITION", "Bottom")).strip().lower()
    if position == "top":
        alignment = 8
        marginv = 200 if is_vertical else 90
    elif position == "center":
        alignment = 5
        marginv = 0
    else:
        alignment = 2
        marginv = 340 if is_vertical else 105

    words_per_group = max(1, min(6, int(float(_pick("CAPTION_WORDS_PER_GROUP", 3)))))
    uppercase_raw = _pick("CAPTION_UPPERCASE", True)
    uppercase = bool(uppercase_raw) if isinstance(uppercase_raw, bool) else str(uppercase_raw).lower() != "false"

    return {
        "theme": theme,
        "fontname": font_name,
        "fontsize": font_size,
        "accent": accent,
        "accent_bgr": accent_bgr,
        "position": position,
        "alignment": alignment,
        "marginv": marginv,
        "words_per_group": words_per_group,
        "uppercase": uppercase,
        "play_w": play_w,
        "play_h": play_h,
        "outline": tpl["outline"],
        "shadow": tpl["shadow"],
        "borderstyle": tpl["borderstyle"],
        "bold": tpl["bold"],
        "scale_pop": tpl["scale_pop"],
        "back_alpha": tpl["back_alpha"],
    }


def build_ass_from_words(
    all_word_timestamps: List[Dict[str, Any]],
    captions_file: str,
    aspect_ratio: str = "16:9",
    config_override: Optional[Dict[str, Any]] = None,
) -> str:
    """Writes a styled .ass subtitle file from Whisper word timestamps using global caption settings."""
    st = resolve_caption_style(aspect_ratio=aspect_ratio, config_override=config_override)

    subs = pysubs2.SSAFile()
    subs.info["PlayResX"] = st["play_w"]
    subs.info["PlayResY"] = st["play_h"]
    subs.info["WrapStyle"] = 2

    style = pysubs2.SSAStyle(
        fontname=st["fontname"],
        fontsize=st["fontsize"],
        primarycolor=pysubs2.Color(255, 255, 255, 0),
        outlinecolor=pysubs2.Color(8, 10, 14, 0),
        backcolor=pysubs2.Color(0, 0, 0, st["back_alpha"]),
        bold=st["bold"],
        borderstyle=st["borderstyle"],
        outline=st["outline"],
        shadow=st["shadow"],
        alignment=st["alignment"],
        marginv=st["marginv"],
        marginl=90,
        marginr=90,
    )
    subs.styles["Default"] = style

    pop = st["scale_pop"]
    active_color = f"{{\\c&H{st['accent_bgr']}&\\fscx{pop}\\fscy{pop}}}"
    inactive_color = "{\\c&HFFFFFF&\\fscx100\\fscy100}"
    max_words = st["words_per_group"]
    max_chars = 18 if st["play_w"] <= 1080 else 30

    chunks: List[List[Dict[str, Any]]] = []
    current_chunk: List[Dict[str, Any]] = []
    current_chars = 0
    for word in all_word_timestamps:
        raw = str(word.get("word") or "").strip()
        if not raw:
            continue
        gap = (float(word.get("start", 0.0)) - float(current_chunk[-1].get("end", 0.0))) if current_chunk else 0.0
        if current_chunk and (len(current_chunk) >= max_words or current_chars + len(raw) > max_chars or gap > 0.45):
            chunks.append(current_chunk)
            current_chunk = []
            current_chars = 0
        current_chunk.append(word)
        current_chars += len(raw) + 1
    if current_chunk:
        chunks.append(current_chunk)

    for chunk in chunks:
        for i, active_word in enumerate(chunk):
            start_ms = int(float(active_word.get("start", 0.0)) * 1000)
            end_ms = int(float(active_word.get("end", 0.0)) * 1000)
            if end_ms <= start_ms:
                end_ms = start_ms + 120
            parts = []
            for j, w in enumerate(chunk):
                txt = str(w.get("word") or "").strip()
                if st["uppercase"]:
                    txt = txt.upper()
                parts.append(f"{active_color}{txt}{inactive_color}" if j == i else txt)
            subs.events.append(pysubs2.SSAEvent(start=start_ms, end=end_ms, text=" ".join(parts)))

    os.makedirs(os.path.dirname(os.path.abspath(captions_file)), exist_ok=True)
    subs.save(captions_file)
    logging.info(
        f"[CaptionEngine] Saved {captions_file} ({len(subs.events)} events | theme='{st['theme']}' "
        f"font='{st['fontname']}' {st['fontsize']}px accent='{st['accent']}' {st['play_w']}x{st['play_h']})"
    )
    return captions_file


def generate_and_burn_captions(
    video_path: str,
    audio_source_path: str,
    aspect_ratio: str = "16:9",
    language: Optional[str] = None,
    config_override: Optional[Dict[str, Any]] = None,
) -> bool:
    """Transcribes audio_source_path, builds styled .ass using global settings, and burns into video_path."""
    from server.core.local_audio import transcribe_audio_fast

    res = transcribe_audio_fast(audio_source_path, model_size="base", language=language)
    words: List[Dict[str, Any]] = []
    for seg in res.get("segments", []):
        if seg.get("words"):
            words.extend(seg["words"])
        elif seg.get("text"):
            # Fallback word split if segment has no per-word timestamps
            seg_words = seg["text"].strip().split()
            if seg_words:
                s0, s1 = float(seg.get("start", 0.0)), float(seg.get("end", 1.0))
                step = max(0.1, (s1 - s0) / len(seg_words))
                for idx, w in enumerate(seg_words):
                    words.append({"word": w, "start": s0 + idx * step, "end": s0 + (idx + 1) * step})

    if not words:
        logging.warning("[CaptionEngine] No spoken words detected for captions — skipping burn.")
        return False

    ass_path = video_path.replace(".mp4", "_captions.ass")
    build_ass_from_words(words, ass_path, aspect_ratio=aspect_ratio, config_override=config_override)

    # Escape path for FFmpeg libass filter on Windows
    esc_ass = os.path.abspath(ass_path).replace("\\", "/").replace(":", "\\:")
    tmp_out = video_path.replace(".mp4", "_subbed.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", video_path,
            "-vf", f"ass='{esc_ass}'",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            tmp_out,
        ],
        check=True,
        capture_output=True,
    )
    if os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 1000:
        os.replace(tmp_out, video_path)
    try:
        os.remove(ass_path)
    except OSError:
        pass
    return True
