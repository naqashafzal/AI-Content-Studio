"""
server/routers/localization.py

Milestone 3 API Router: 1-Click Global Multilingual Dubbing & Localization Studio.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List

from server.core.localization_engine import SUPPORTED_LANGUAGES, localize_content_pack

router = APIRouter()


class LocalizePackRequest(BaseModel):
    topic: str
    script_text: str
    target_languages: List[str] = Field(default_factory=lambda: ["ur", "es", "ar"])
    generate_audio: bool = True


@router.get("/languages")
def list_supported_languages():
    return {
        "languages": [
            {"code": code, **meta}
            for code, meta in SUPPORTED_LANGUAGES.items()
        ]
    }


@router.post("/pack")
def create_localization_pack(req: LocalizePackRequest):
    if not req.script_text.strip():
        raise HTTPException(400, "script_text is required")
    if not req.target_languages:
        raise HTTPException(400, "Select at least one target language")
    return localize_content_pack(
        topic=req.topic.strip() or "Untitled Video",
        script_text=req.script_text,
        target_languages=req.target_languages,
        generate_audio=req.generate_audio,
    )
