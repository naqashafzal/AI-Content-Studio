"""
server/core/motion_graphics.py

Milestone 6: Programmable Motion Graphics Engine (Vox / Johnny Harris / Iman Gadzhi style).
Automatically extracts statistics, shocking numbers, quotes, and headline callouts from any
script and renders crisp 1920x1080 transparent-ready PNG overlay cards ready for FFmpeg compositing.
"""

from __future__ import annotations

import os
import re
import uuid
import logging
from typing import Any, Dict, List
from PIL import Image, ImageDraw, ImageFont

from server.core.media_accel import find_system_ttf


def extract_motion_callouts(script_text: str, max_cards: int = 4) -> List[Dict[str, str]]:
    """Extracts high-impact numeric stats and punchy callout lines from a script."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script_text or "") if s.strip()]
    callouts: List[Dict[str, str]] = []

    stat_regex = re.compile(r"(\$?\d+(?:[.,]\d+)?(?:\s*(?:%|billion|million|trillion|x|k|B|M|T|s|ms))?)", re.IGNORECASE)
    for idx, sent in enumerate(sentences):
        match = stat_regex.search(sent)
        if match:
            stat = match.group(1).strip()
            callouts.append({
                "type": "stat_card",
                "stat_value": stat.upper()[:16],
                "headline": sent[:85],
                "eyebrow": f"KEY METRIC • BEAT {idx + 1}",
            })
        if len(callouts) >= max_cards:
            break

    # Fill remaining slots with punchy short quote callouts if needed
    if not callouts and sentences:
        callouts.append({
            "type": "quote_card",
            "stat_value": "KEY INSIGHT",
            "headline": sentences[0][:85],
            "eyebrow": "FEATURED CALLOUT",
        })

    return callouts[:max_cards]


def render_motion_graphic_card(
    stat_value: str,
    headline: str,
    eyebrow: str,
    output_path: str,
    width: int = 1280,
    height: int = 720,
) -> str:
    """Renders a crisp Cinema Obsidian transparent RGBA overlay card (lower-third / stat badge)."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    bold_ttf = find_system_ttf(bold=True)
    reg_ttf = find_system_ttf(bold=False)
    font_eyebrow = ImageFont.truetype(bold_ttf, 20) if bold_ttf else ImageFont.load_default()
    font_stat = ImageFont.truetype(bold_ttf, 64) if bold_ttf else ImageFont.load_default()
    font_head = ImageFont.truetype(reg_ttf, 30) if reg_ttf else ImageFont.load_default()

    # Floating Cinema Obsidian glass card in lower-left / center-lower third
    card_x1, card_y1, card_x2, card_y2 = 80, 440, width - 80, 650
    draw.rounded_rectangle(
        [(card_x1, card_y1), (card_x2, card_y2)],
        radius=24,
        fill=(9, 12, 20, 232),
        outline=(102, 252, 241, 140),
        width=2,
    )
    # Left glowing cyan accent bar
    draw.rounded_rectangle([(card_x1 + 18, card_y1 + 24), (card_x1 + 26, card_y2 - 24)], radius=4, fill=(102, 252, 241, 255))

    draw.text((card_x1 + 52, card_y1 + 24), eyebrow.upper()[:42], fill=(102, 252, 241, 255), font=font_eyebrow)
    draw.text((card_x1 + 52, card_y1 + 56), stat_value[:20], fill=(248, 250, 252, 255), font=font_stat)

    # Wrap headline cleanly up to 2 lines
    words = headline.split()
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if len(" ".join(cur)) > 58:
            lines.append(" ".join(cur))
            cur = []
    if cur:
        lines.append(" ".join(cur))
    y = card_y1 + 136
    for line in lines[:2]:
        draw.text((card_x1 + 52, y), line, fill=(203, 213, 225, 255), font=font_head)
        y += 36

    img.save(output_path, format="PNG")
    return output_path.replace("\\", "/")


def generate_script_motion_pack(topic: str, script_text: str, max_cards: int = 4) -> Dict[str, Any]:
    """Extracts script callouts and renders transparent RGBA PNG motion graphic overlays."""
    callouts = extract_motion_callouts(script_text, max_cards=max_cards)
    out_dir = os.path.join("workspace", "motion_graphics", uuid.uuid4().hex[:10])
    rendered: List[Dict[str, Any]] = []
    for idx, c in enumerate(callouts):
        out_path = os.path.join(out_dir, f"card_{idx + 1}.png")
        saved = render_motion_graphic_card(
            stat_value=c["stat_value"],
            headline=c["headline"],
            eyebrow=c["eyebrow"],
            output_path=out_path,
        )
        rendered.append({**c, "image_path": saved})
    return {
        "topic": topic,
        "count": len(rendered),
        "cards": rendered,
    }
