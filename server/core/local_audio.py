"""
server/core/local_audio.py

v3.0 Zero-Cost Local & Free Neural Audio Engine:
- Free Neural TTS (Kokoro-82M local -> Edge-TTS neural voices -> OS offline TTS)
  supporting English, Urdu, Hindi, Arabic, and 40+ languages at $0 API cost.
- Fast Local Transcription (faster-whisper CTranslate2 -> openai-whisper fallback)
"""

from __future__ import annotations

import os
import re
import sys
import asyncio
import logging
import subprocess
from typing import Any, Dict, List, Optional


VOICE_PRESETS: Dict[str, str] = {
    "default": "en-US-AndrewMultilingualNeural",
    "andrew": "en-US-AndrewMultilingualNeural",
    "brian": "en-US-BrianMultilingualNeural",
    "ava": "en-US-AvaMultilingualNeural",
    "emma": "en-US-EmmaMultilingualNeural",
    "ryan": "en-GB-RyanNeural",
    "am_michael": "en-US-AndrewMultilingualNeural",
    "am_fenrir": "en-US-BrianMultilingualNeural",
    "af_heart": "en-US-AvaMultilingualNeural",
    "af_bella": "en-US-EmmaMultilingualNeural",
    "bm_george": "en-GB-RyanNeural",
    "kore": "en-US-AvaMultilingualNeural",
    "fenrir": "en-US-BrianMultilingualNeural",
    "charon": "en-US-AndrewMultilingualNeural",
    "aoede": "en-US-EmmaMultilingualNeural",
    "puck": "en-GB-RyanNeural",
    "urdu_male": "ur-PK-AsadNeural",
    "urdu_female": "ur-PK-UzmaNeural",
    "hindi_male": "hi-IN-MadhurNeural",
    "arabic_male": "ar-SA-HamedNeural",
}


def normalize_for_speech(text: str) -> str:
    """
    Normalizes tech acronyms, units, version numbers, and hyphenated words so TTS
    pronounces them like a natural human narrator instead of stumbling or spelling weirdly.
    """
    if not text:
        return ""
    out = text.strip()
    # Expand common tech abbreviations & units naturally
    replacements = [
        (r"\bSaaS\b", "sass"),
        (r"\bSQL\b", "sequel"),
        (r"\bCLI\b", "command line"),
        (r"\b(\d+(?:\.\d+)?)\s*GB\b", r"\1 gigabytes"),
        (r"\b(\d+(?:\.\d+)?)\s*TB\b", r"\1 terabytes"),
        (r"\b(\d+(?:\.\d+)?)\s*MB\b", r"\1 megabytes"),
        (r"\b(\d+(?:\.\d+)?)\s*B\b(?=\s+(?:parameter|model|params))", r"\1 billion"),
        (r"\bv(\d+)\.0\b", r"version \1"),
        (r"\bv(\d+\.\d+)\b", r"version \1"),
        (r"\b24/7\b", "twenty-four seven"),
        (r"\bUI/UX\b", "UI and UX"),
    ]
    for pattern, repl in replacements:
        out = re.sub(pattern, repl, out)
    # Soften mid-word hyphens (e.g. "mass-migrating" -> "mass migrating") while keeping number hyphens intact
    out = re.sub(r"(?<=[a-zA-Z])-(?=[a-zA-Z])", " ", out)
    # Collapse duplicate whitespace
    out = re.sub(r"\s+", " ", out).strip()
    return out


def _detect_edge_voice(text: str, requested_voice: Optional[str] = None) -> str:
    """Selects a natural neural voice, auto-detecting Urdu/Arabic script when present."""
    if requested_voice:
        if "Neural" in requested_voice:
            return requested_voice
        key = requested_voice.strip().lower()
        if key in VOICE_PRESETS:
            return VOICE_PRESETS[key]
    # Auto-detect Urdu/Arabic Unicode characters
    if re.search(r"[\u0600-\u06FF]", text or ""):
        return VOICE_PRESETS["urdu_male"]
    return VOICE_PRESETS["default"]


_KOKORO_INSTANCE = None

KOKORO_VOICE_MAP: Dict[str, str] = {
    "default": "am_michael",
    "charon": "am_michael",
    "fenrir": "am_fenrir",
    "kore": "af_heart",
    "aoede": "af_bella",
    "puck": "bm_george",
    "am_michael": "am_michael",
    "am_fenrir": "am_fenrir",
    "af_heart": "af_heart",
    "af_bella": "af_bella",
    "bm_george": "bm_george",
}


def _get_kokoro_engine():
    global _KOKORO_INSTANCE
    if _KOKORO_INSTANCE is not None:
        return _KOKORO_INSTANCE
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "kokoro"))
    model_path = os.path.join(base_dir, "kokoro-v1.0.int8.onnx")
    voices_path = os.path.join(base_dir, "voices-v1.0.bin")
    if not (os.path.isfile(model_path) and os.path.isfile(voices_path)):
        return None
    from kokoro_onnx import Kokoro  # type: ignore
    _KOKORO_INSTANCE = Kokoro(model_path, voices_path)
    return _KOKORO_INSTANCE


def synthesize_kokoro_tts(text: str, output_path: str, voice: Optional[str] = None, speed: float = 1.03) -> bool:
    """
    Synthesizes ultra-natural, human-grade local English narration using Kokoro-82M (StyleTTS2 ONNX)
    with broadcast vocal EQ, gentle compression, and dead-pause trimming ($0, unlimited, 100% local).
    """
    clean_text = (text or "").strip()
    if not clean_text or re.search(r"[\u0600-\u06FF\u0900-\u097F]", clean_text):
        return False
    try:
        kokoro = _get_kokoro_engine()
        if kokoro is None:
            return False
        import numpy as np  # type: ignore
        import soundfile as sf  # type: ignore

        key = (voice or "default").strip().lower()
        k_voice = KOKORO_VOICE_MAP.get(key, "am_michael")

        # Chunk by sentences (~280 chars max per chunk) for natural prosody & zero length truncation
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', clean_text) if s.strip()]
        chunks: List[str] = []
        buf = ""
        for sent in sentences:
            if buf and len(buf) + len(sent) > 280:
                chunks.append(buf)
                buf = sent
            else:
                buf = f"{buf} {sent}".strip() if buf else sent
        if buf:
            chunks.append(buf)

        audio_parts = []
        sr = 24000
        pause_samples = np.zeros(int(sr * 0.16), dtype=np.float32)
        for idx, ch in enumerate(chunks):
            samples, sr = kokoro.create(ch, voice=k_voice, speed=speed, lang="en-us")
            audio_parts.append(np.asarray(samples, dtype=np.float32))
            if idx < len(chunks) - 1:
                audio_parts.append(pause_samples)

        full_audio = np.concatenate(audio_parts)
        raw_wav = output_path + ".kokoro_raw.wav"
        sf.write(raw_wav, full_audio, sr)

        # Gentle broadcast loudness mastering (preserve natural human breathing; no choppy mid-sentence silence cutting)
        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if output_path.lower().endswith(".mp3") else ["-c:a", "pcm_s16le"]
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_wav,
                "-af", "highpass=f=65,loudnorm=I=-14:TP=-1.5:LRA=9",
                "-ar", "44100", "-ac", "2", *codec_args, output_path,
            ],
            check=True,
            capture_output=True,
        )
        try:
            os.remove(raw_wav)
        except OSError:
            pass
        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            logging.info(f"[LocalAudio] Human-grade local TTS generated via Kokoro-82M ({k_voice})")
            return True
    except Exception as e:
        logging.warning(f"[LocalAudio] Kokoro-82M skipped: {e}")
    return False


STYLE_VOICE_PROFILES: Dict[str, Dict[str, str]] = {
    "scary story": {
        "rate": "-12%",
        "pitch": "-10Hz",
        "af": "highpass=f=55,equalizer=f=110:width_type=o:width=1.4:g=3.0,aecho=0.8:0.85:42:0.16,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "horror story": {
        "rate": "-12%",
        "pitch": "-10Hz",
        "af": "highpass=f=55,equalizer=f=110:width_type=o:width=1.4:g=3.0,aecho=0.8:0.85:42:0.16,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "motivation / hustle": {
        "rate": "+4%",
        "pitch": "-4Hz",
        "af": "highpass=f=65,equalizer=f=140:width_type=o:width=1.2:g=2.0,acompressor=threshold=-16dB:ratio=2.2:attack=6:release=90,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "tech news short": {
        "rate": "+6%",
        "pitch": "+0Hz",
        "af": "highpass=f=65,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "viral video": {
        "rate": "+6%",
        "pitch": "+0Hz",
        "af": "highpass=f=65,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "historical deep dive": {
        "rate": "-4%",
        "pitch": "-5Hz",
        "af": "highpass=f=60,equalizer=f=130:width_type=o:width=1.3:g=1.8,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "documentary": {
        "rate": "-4%",
        "pitch": "-5Hz",
        "af": "highpass=f=60,equalizer=f=130:width_type=o:width=1.3:g=1.8,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "product promo": {
        "rate": "+5%",
        "pitch": "+2Hz",
        "af": "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
    "product ad": {
        "rate": "+5%",
        "pitch": "+2Hz",
        "af": "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=9",
    },
}


def synthesize_neural_hd_tts(
    text: str,
    output_path: str,
    voice: Optional[str] = None,
    rate: str = "+3%",
    style: Optional[str] = None,
) -> bool:
    """
    Synthesizes broadcast-human, style-acted narration at $0 API cost using
    Microsoft Multilingual HD Neural voices (Andrew/Brian/Ava/Emma/Ryan + 40+ languages)
    with style-matched rate/pitch/EQ (e.g. deep eerie slow cadence for Scary Story,
    intense conviction for Motivation, crisp urgency for Tech News).
    """
    spoken_text = normalize_for_speech(text)
    if not spoken_text:
        return False
    try:
        import edge_tts  # type: ignore

        style_key = (style or "").strip().lower()
        profile = STYLE_VOICE_PROFILES.get(style_key, {})
        eff_rate = profile.get("rate", rate)
        eff_pitch = profile.get("pitch", "+0Hz")
        eff_af = profile.get("af", "highpass=f=65,loudnorm=I=-14:TP=-1.5:LRA=9")

        selected_voice = _detect_edge_voice(spoken_text, voice)
        tmp_mp3 = output_path + ".neural_hd.mp3"

        async def _run():
            comm = edge_tts.Communicate(spoken_text, selected_voice, rate=eff_rate, pitch=eff_pitch)
            await comm.save(tmp_mp3)

        try:
            asyncio.get_running_loop()
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                ex.submit(lambda: asyncio.run(_run())).result(timeout=45)
        except RuntimeError:
            asyncio.run(_run())

        if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 500:
            codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if output_path.lower().endswith(".mp3") else ["-c:a", "pcm_s16le"]
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", tmp_mp3,
                    "-af", eff_af,
                    "-ar", "44100", "-ac", "2", *codec_args, output_path,
                ],
                check=True,
                capture_output=True,
            )
            try:
                os.remove(tmp_mp3)
            except OSError:
                pass
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                logging.info(
                    f"[LocalAudio] Studio Neural HD ({selected_voice} | style='{style or 'default'}' rate={eff_rate} pitch={eff_pitch})"
                )
                return True
    except Exception as e:
        logging.warning(f"[LocalAudio] Studio Neural HD skipped: {e}")
    return False


def synthesize_free_tts(text: str, output_wav_path: str, voice: Optional[str] = None, style: Optional[str] = None) -> bool:
    """
    Synthesizes natural style-acted spoken narration at $0 API cost:
    0. Studio Neural HD Multilingual voices (smoothest, style-acted rate/pitch/EQ, 40+ languages)
    1. Kokoro-82M local StyleTTS2 ONNX (100% offline fallback when internet is unavailable)
    2. Windows SAPI offline speech fallback (zero internet required)
    Returns True if a valid non-empty audio file was written.
    """
    clean_text = (text or "").strip()
    if not clean_text:
        return False

    os.makedirs(os.path.dirname(os.path.abspath(output_wav_path)), exist_ok=True)

    # Tier 0: Studio Neural HD Multilingual Voices (style-acted, zero robotic artifacts)
    if synthesize_neural_hd_tts(clean_text, output_wav_path, voice=voice, style=style):
        return True

    # Tier 1: 100% Offline Kokoro-82M local fallback
    if synthesize_kokoro_tts(normalize_for_speech(clean_text), output_wav_path, voice=voice):
        return True

    # Tier 2: 100% Offline Windows SAPI fallback (works with zero internet)
    if sys.platform.startswith("win"):
        try:
            safe_txt = clean_text.replace("'", "''").replace("\n", " ")[:1500]
            safe_out = os.path.abspath(output_wav_path).replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.SetOutputToWaveFile('{safe_out}'); "
                f"$s.Speak('{safe_txt}'); "
                "$s.Dispose();"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True, capture_output=True, timeout=25)
            if os.path.exists(output_wav_path) and os.path.getsize(output_wav_path) > 1000:
                logging.info("[LocalAudio] Offline Windows SAPI TTS generated successfully.")
                return True
        except Exception as e:
            logging.debug(f"[LocalAudio] Windows SAPI fallback skipped: {e}")

    return False


def transcribe_audio_fast(media_path: str, model_size: str = "base", language: Optional[str] = None) -> Dict[str, Any]:
    """
    Transcribes audio with word-level timestamps using:
    1. faster-whisper (CTranslate2, 4-8x faster on CPU/GPU) when installed
    2. openai-whisper fallback
    Returns standard dict: {"text": str, "segments": [{"start", "end", "text", "words": [...]}]}
    """
    # Tier 1: faster-whisper (Distil-Whisper / CTranslate2)
    try:
        from faster_whisper import WhisperModel  # type: ignore

        device = "cuda" if os.getenv("STUDIO_USE_CUDA", "").lower() in ("1", "true") else "cpu"
        compute_type = "float16" if device == "cuda" else "int8"
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        lang_arg = None if (not language or language == "auto") else language
        raw_segments, _info = model.transcribe(media_path, word_timestamps=True, language=lang_arg)

        segments: List[Dict[str, Any]] = []
        full_text_parts: List[str] = []
        for seg in raw_segments:
            words = [
                {"word": w.word, "start": float(w.start), "end": float(w.end)}
                for w in (seg.words or [])
            ]
            segments.append({
                "start": float(seg.start),
                "end": float(seg.end),
                "text": seg.text.strip(),
                "words": words,
            })
            full_text_parts.append(seg.text.strip())
        logging.info(f"[LocalAudio] Transcribed via faster-whisper ({model_size}, {device}/{compute_type})")
        return {"text": " ".join(full_text_parts), "segments": segments, "engine": "faster-whisper"}
    except ImportError:
        pass
    except Exception as e:
        logging.warning(f"[LocalAudio] faster-whisper fallback to openai-whisper: {e}")

    # Tier 2: openai-whisper
    import whisper
    model = whisper.load_model(model_size)
    kwargs: Dict[str, Any] = {"word_timestamps": True}
    if language and language != "auto":
        kwargs["language"] = language
    result = model.transcribe(media_path, **kwargs)
    result["engine"] = "openai-whisper"
    return result
