"""
server/core/localization_engine.py

Milestone 3: 1-Click Global Multilingual Dubbing & Localization Studio.
Culturally adapts a script into multiple target languages (Urdu, Hindi, Arabic,
Spanish, Portuguese, French, German, English), translates titles, 2-3 word
thumbnail overlays, SEO tags, and optionally synthesizes $0 neural voiceovers via edge-tts.
"""

from __future__ import annotations

import os
import re
import uuid
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from server.core.model_gateway import gateway
from server.core.local_audio import synthesize_free_tts


SUPPORTED_LANGUAGES: Dict[str, Dict[str, str]] = {
    "ur": {"name": "Urdu (اردو)", "voice": "ur-PK-AsadNeural", "direction": "rtl"},
    "hi": {"name": "Hindi (हिन्दी)", "voice": "hi-IN-MadhurNeural", "direction": "ltr"},
    "ar": {"name": "Arabic (العربية)", "voice": "ar-SA-HamedNeural", "direction": "rtl"},
    "es": {"name": "Spanish (Español)", "voice": "es-ES-AlvaroNeural", "direction": "ltr"},
    "pt": {"name": "Portuguese (Português)", "voice": "pt-BR-AntonioNeural", "direction": "ltr"},
    "fr": {"name": "French (Français)", "voice": "fr-FR-HenriNeural", "direction": "ltr"},
    "de": {"name": "German (Deutsch)", "voice": "de-DE-ConradNeural", "direction": "ltr"},
    "en": {"name": "English (US)", "voice": "en-US-AndrewMultilingualNeural", "direction": "ltr"},
}


class LocalizedVariant(BaseModel):
    lang_code: str
    language_name: str
    direction: str = "ltr"
    localized_title: str
    thumbnail_overlay_text: str
    localized_script: str
    seo_description: str
    hashtags: List[str] = []
    voice_id: str
    audio_path: Optional[str] = None
    engine_used: str = "llm"


def localize_single_language(
    topic: str,
    script_text: str,
    lang_code: str,
    generate_audio: bool = False,
    output_dir: Optional[str] = None,
) -> LocalizedVariant:
    meta = SUPPORTED_LANGUAGES.get(lang_code.lower(), SUPPORTED_LANGUAGES["en"])
    lang_name = meta["name"]
    voice_id = meta["voice"]

    prompt = f"""You are a native {lang_name} YouTube & Short-Form Localization Director.
Adapt (do not robotically word-for-word translate) this video script for native {lang_name} viewers while keeping punchy retention pacing and natural local idioms.

Topic: {topic}
Source Script:
{script_text[:4500]}

Return JSON ONLY:
{{
  "localized_title": "High-CTR native {lang_name} title",
  "thumbnail_overlay_text": "2-3 punchy words in {lang_name}",
  "localized_script": "Natural spoken {lang_name} script ready for TTS narration",
  "seo_description": "1-2 sentence native {lang_name} description",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4"]
}}"""

    engine_used = "llm"
    try:
        data = gateway.generate_json(
            prompt,
            system_prompt=f"You are an elite native {lang_name} content localization director.",
            task="creative",
        )
        loc_title = str(data.get("localized_title") or topic)
        overlay = str(data.get("thumbnail_overlay_text") or topic[:18])
        loc_script = str(data.get("localized_script") or script_text)
        seo_desc = str(data.get("seo_description") or f"{topic} ({lang_name})")
        hashtags = [str(t) for t in (data.get("hashtags") or [])[:6]]
    except Exception as e:
        logging.warning(f"[Localization] LLM fallback for {lang_code}: {e}")
        engine_used = "fallback"
        loc_title = f"[{lang_code.upper()}] {topic}"
        overlay = topic.split()[0].upper() if topic.split() else "WATCH"
        loc_script = script_text
        seo_desc = f"{topic} — localized for {lang_name} audiences."
        hashtags = [f"#{lang_code}", "#shorts", "#ai"]

    audio_path: Optional[str] = None
    if generate_audio and loc_script.strip():
        out_folder = output_dir or os.path.join("workspace", "localized_audio", uuid.uuid4().hex[:8])
        os.makedirs(out_folder, exist_ok=True)
        wav_path = os.path.join(out_folder, f"dub_{lang_code}.wav")
        if synthesize_free_tts(loc_script, wav_path, voice=voice_id):
            audio_path = wav_path.replace("\\", "/")

    return LocalizedVariant(
        lang_code=lang_code.lower(),
        language_name=lang_name,
        direction=meta["direction"],
        localized_title=loc_title,
        thumbnail_overlay_text=overlay,
        localized_script=loc_script,
        seo_description=seo_desc,
        hashtags=hashtags,
        voice_id=voice_id,
        audio_path=audio_path,
        engine_used=engine_used,
    )


def localize_content_pack(
    topic: str,
    script_text: str,
    target_languages: List[str],
    generate_audio: bool = False,
) -> Dict[str, Any]:
    """Generates a multi-language localization pack with optional $0 neural voiceover WAVs."""
    run_dir = os.path.join("workspace", "localized_audio", uuid.uuid4().hex[:10]) if generate_audio else None
    variants = [
        localize_single_language(
            topic=topic,
            script_text=script_text,
            lang_code=code,
            generate_audio=generate_audio,
            output_dir=run_dir,
        ).model_dump()
        for code in target_languages[:6]
        if code.lower() in SUPPORTED_LANGUAGES
    ]
    return {
        "topic": topic,
        "count": len(variants),
        "variants": variants,
    }
