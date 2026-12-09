"""
server/core/series_vault.py

Milestone 4: Character & Series Continuity Vault ("Channel Cast + World Bible")
& Director Pacing Guardrails.
Ensures Episode 1 and Episode 50 share identical character visual traits, locked voice IDs,
color palettes, and human storytelling guardrails.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from server.core.database import SessionLocal, SeriesBibleRecord


class CharacterProfile(BaseModel):
    name: str
    role: str = "Host"
    visual_description: str
    wardrobe: str = ""
    voice_id: str = "en-US-AndrewMultilingualNeural"


class DirectorGuardrails(BaseModel):
    min_shot_duration_sec: float = 3.5
    max_cuts_per_min: int = 18
    let_punchlines_breathe_sec: float = 1.2
    preserve_screen_recordings: bool = True
    strict_literal_broll: bool = True
    custom_rules: List[str] = []


class SeriesBible(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:10])
    name: str
    niche: str = "Technology"
    visual_mood: str = "Cinema Obsidian Documentary"
    color_palette: List[str] = ["#66fcf1", "#38bdf8", "#07080c"]
    characters: List[CharacterProfile] = []
    guardrails: DirectorGuardrails = Field(default_factory=DirectorGuardrails)


def list_series_bibles() -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        rows = db.query(SeriesBibleRecord).order_by(SeriesBibleRecord.updated_at.desc()).all()
        out = []
        for r in rows:
            out.append({
                "id": r.id,
                "name": r.name,
                "niche": r.niche,
                "visual_mood": r.visual_mood,
                "color_palette": json.loads(r.color_palette_json or "[]"),
                "characters": json.loads(r.characters_json or "[]"),
                "guardrails": json.loads(r.guardrails_json or "{}"),
            })
        return out
    finally:
        db.close()


def save_series_bible(bible: SeriesBible) -> Dict[str, Any]:
    db = SessionLocal()
    try:
        rec = db.query(SeriesBibleRecord).filter(
            (SeriesBibleRecord.id == bible.id) | (SeriesBibleRecord.name == bible.name)
        ).first()
        if not rec:
            rec = SeriesBibleRecord(id=bible.id, name=bible.name)
            db.add(rec)
        rec.name = bible.name
        rec.niche = bible.niche
        rec.visual_mood = bible.visual_mood
        rec.color_palette_json = json.dumps(bible.color_palette)
        rec.characters_json = json.dumps([c.model_dump() for c in bible.characters])
        rec.guardrails_json = json.dumps(bible.guardrails.model_dump())
        rec.updated_at = datetime.utcnow()
        db.commit()
        return {
            "id": rec.id,
            "name": rec.name,
            "niche": rec.niche,
            "visual_mood": rec.visual_mood,
            "color_palette": bible.color_palette,
            "characters": [c.model_dump() for c in bible.characters],
            "guardrails": bible.guardrails.model_dump(),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_series_bible(series_id: str) -> bool:
    db = SessionLocal()
    try:
        deleted = db.query(SeriesBibleRecord).filter(SeriesBibleRecord.id == series_id).delete()
        db.commit()
        return deleted > 0
    finally:
        db.close()


def build_continuity_prompt(series_id: str) -> str:
    """Formats a Series Bible into a strict continuity & guardrail prompt block for CreativeDirectorAgent."""
    db = SessionLocal()
    try:
        rec = db.query(SeriesBibleRecord).filter(SeriesBibleRecord.id == series_id).first()
        if not rec:
            return ""
        chars = json.loads(rec.characters_json or "[]")
        guard = json.loads(rec.guardrails_json or "{}")
        palette = json.loads(rec.color_palette_json or "[]")
    finally:
        db.close()

    lines = [
        f"SERIES CONTINUITY BIBLE: {rec.name} ({rec.niche})",
        f"- Locked Visual Mood: {rec.visual_mood} | Palette: {', '.join(palette)}",
    ]
    for c in chars:
        lines.append(f"- Character '{c.get('name')}' ({c.get('role')}): {c.get('visual_description')} | Wardrobe: {c.get('wardrobe')} | Voice: {c.get('voice_id')}")
    if guard:
        lines.append(
            f"- DIRECTOR GUARDRAILS: min shot {guard.get('min_shot_duration_sec', 3.5)}s, "
            f"max {guard.get('max_cuts_per_min', 18)} cuts/min, "
            f"let punchlines breathe {guard.get('let_punchlines_breathe_sec', 1.2)}s."
        )
        for rule in guard.get("custom_rules", []):
            lines.append(f"  * Rule: {rule}")
    return "\n".join(lines)
