"""
pipeline.py

This module defines the main content creation pipeline, fully implementing
all features from the original script in a structured and robust class.

The Pipeline class orchestrates the entire workflow, from research and scriptwriting
to audio/video generation, captioning, and final processing. It utilizes the
API client classes and the configuration module to customize its behavior.
"""

import math
import os
import re
import time
import json
import logging
import subprocess
import wave
import unicodedata

# Third-party libraries
from pydub import AudioSegment
import whisper
import pysubs2
from PIL import Image

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = getattr(Image, "Resampling", Image).LANCZOS

_WHISPER_MODELS = {}

def get_whisper_model(model_name: str = "base"):
    if model_name not in _WHISPER_MODELS:
        _WHISPER_MODELS[model_name] = whisper.load_model(model_name)
    return _WHISPER_MODELS[model_name]

# Import the API client classes
from api_clients import GoogleClient, WaveSpeedClient, NewsApiClient, PixabayClient

# --- Constants for Pipeline Flow ---
PIPELINE_STEPS = [
    "Deep Research",
    "Fact Check Research",
    "Revise Research",
    "Podcast Script",
    "Generate Thumbnail",
    "Analyze Tone",
    "Audio (TTS)",
    "Generate Timed Images",
    "Video Generation",
    "Add Background Music", 
    "Create Final Video",
    "Generate SEO Metadata", # <-- CORRECTED ORDER
    "Generate Timestamps",   # <-- CORRECTED ORDER
    "Generate Snippets"
]

# --- Helper Functions (ported from original script) ---

def format_timestamp(seconds: float) -> str:
    """Converts seconds (float) into MM:SS format."""
    total_seconds = int(seconds)
    minutes = total_seconds // 60
    seconds = total_seconds % 60
    return f"{minutes:02}:{seconds:02}"

# Phonetic normalization map for Roman Urdu -> clear TTS pronunciation
URDU_ROMAN_PHONETIC_MAP = {
    r"\baap\b": "aap",
    r"\bkese\b": "kaisay",
    r"\bkaise\b": "kaisay",
    r"\bkesay\b": "kaisay",
    r"\bkyun\b": "kyoon",
    r"\bkyon\b": "kyoon",
    r"\bkyu\b": "kyoon",
    r"\bbohot\b": "bohat",
    r"\bboht\b": "bohat",
    r"\bacha\b": "ach-cha",
    r"\bachha\b": "ach-cha",
    r"\bshukriya\b": "shookriya",
    r"\bmujhe\b": "mujhey",
    r"\btumhe\b": "tumhey",
    r"\buse\b": "ussey",
    r"\bpehle\b": "pehlay",
    r"\bkhatam\b": "khatum",
    r"\bzaroorat\b": "zaroorat",
    r"\bdunya\b": "duniya",
    r"\bwajah\b": "wujah",
    r"\blekin\b": "laikin",
    r"\byahan\b": "yahaan",
    r"\bwahan\b": "wahaan",
    r"\bkahan\b": "kahaan",
    r"\bchahiye\b": "chahiye",
    r"\bsamajh\b": "sumujh",
}

# Arabic Unicode characters normalization for Urdu script
URDU_CHAR_MAP = {
    '\u064A': '\u06CC',  # Arabic Yeh -> Urdu Yeh (ی)
    '\u0643': '\u06A9',  # Arabic Kaf -> Urdu Keheh (ک)
    '\u0629': '\u06C1',  # Teh Marbuta -> Heh (ہ)
    '\u0649': '\u06CC',  # Alef Maksura -> Yeh (ی)
    '\u064B': '',        # Diacritics removal for cleaner TTS
    '\u064C': '',
    '\u064D': '',
    '\u064E': '',
    '\u064F': '',
    '\u0650': '',
    '\u0651': '',
    '\u0652': '',
    '\u200c': ' ',       # Zero-width non-joiner -> space
    '\u200d': '',        # Zero-width joiner -> remove
}

def normalize_urdu_and_roman_urdu(text: str) -> str:
    """Normalizes Arabic/Urdu unicode chars and Roman Urdu phonetic words for seamless TTS pronunciation."""
    if not text:
        return text
    # 1. Unicode character mapping
    for old_ch, new_ch in URDU_CHAR_MAP.items():
        text = text.replace(old_ch, new_ch)
    # 2. Roman Urdu regex replacements
    for pattern, replacement in URDU_ROMAN_PHONETIC_MAP.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text

def sanitize_for_tts(text: str) -> str:
    """Removes stage directions, speaker labels, emojis, applies Urdu/Roman Urdu phonetics, and normalizes text for TTS."""
    # Remove bracketed/parenthetical stage directions like [EXCITED], (leaning in, conspiratorial), **Host:**
    text = re.sub(r'\[[^\]]*\]', ' ', text)
    text = re.sub(r'\([^)]*\)', ' ', text)
    text = re.sub(r'(?m)^\s*(?:[A-Za-z0-9 _-]{1,24})\s*:\s*', '', text)
    text = re.sub(r'(?m)^\s*#{1,6}\s+.*$', '', text)
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F700-\U0001F77F"  # alchemical symbols
        "\U0001F780-\U0001F7FF"  # Geometric Shapes Extended
        "\U0001F800-\U0001F8FF"  # Supplemental Arrows-C
        "\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
        "\U0001FA00-\U0001FA6F"  # Chess Symbols
        "\U0001FA70-\U0001FAFF"  # Symbols and Pictographs Extended-A
        "\U00002600-\U000026FF"  # Miscellaneous Symbols
        "\U00002700-\U000027BF"  # Dingbats
        "]+", re.UNICODE)
    text = emoji_pattern.sub(r'', text)
    text = unicodedata.normalize("NFKC", text)
    text = normalize_urdu_and_roman_urdu(text)
    text = text.replace('*', '').replace('_', ' ')
    text = re.sub(r'[ \t\r\f\v]+', ' ', text).replace('\xa0', ' ')
    text = re.sub(r'\n{2,}', '\n', text).strip()
    return text.replace('“', '"').replace('”', '"').replace('’', "'").replace('—', ', ').replace('–', ', ')

def normalize_audio_loudness(input_audio_path: str, output_audio_path: str, target_i: float = -14.0, target_tp: float = -1.5, target_lra: float = 11.0) -> str:
    """Normalizes audio loudness to EBU R128 / YouTube standard (-14 LUFS, TP -1.5dB) using FFmpeg loudnorm filter."""
    try:
        cmd = [
            "ffmpeg", "-y", "-i", input_audio_path,
            "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}",
            "-c:a", "libmp3lame" if output_audio_path.endswith(".mp3") else "pcm_s16le",
            output_audio_path
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return output_audio_path
    except Exception as e:
        logging.warning(f"Audio loudnorm failed ({e}), keeping original audio file")
        return input_audio_path

def mix_audio_with_music(podcast_path, music_path, output_path, music_volume_db=-15):
    """Mixes podcast audio with background music, applying loudness normalization."""
    logging.info("🎵 Mixing background music with loudness mastering...")
    try:
        podcast_audio = AudioSegment.from_file(podcast_path)
        music_audio = AudioSegment.from_file(music_path)
        music_audio = music_audio + music_volume_db
        if len(music_audio) < len(podcast_audio):
            music_audio = music_audio * (len(podcast_audio) // len(music_audio) + 1)
        music_audio = music_audio[:len(podcast_audio)]
        mixed_audio = podcast_audio.overlay(music_audio, position=0)
        
        temp_mix = output_path.replace(".mp3", "_raw.mp3")
        mixed_audio.export(temp_mix, format="mp3")
        
        # Apply broadcast loudnorm filter
        normalize_audio_loudness(temp_mix, output_path)
        if os.path.exists(temp_mix) and temp_mix != output_path:
            try:
                os.remove(temp_mix)
            except Exception:
                pass
                
        logging.info(f"✅ Audio mixed & normalized to {output_path}")
        return output_path
    except Exception as e:
        logging.error(f"❌ Error mixing audio: {e}")
        return podcast_path

def generate_captions(audio_file, captions_file, language: str, style_opts: dict = None):
    """Transcribes audio and generates a styled ASS caption file, returning word timestamps."""
    logging.info("Transcribing audio for captions (this may take a moment)...")
    try:
        model = get_whisper_model("base")
        result = model.transcribe(audio_file, word_timestamps=True, language=language)
        
        all_word_timestamps = []
        for segment in result.get("segments", []):
            all_word_timestamps.extend(segment.get("words", []))

        logging.info(f"Whisper transcribed {len(all_word_timestamps)} words.")

        if captions_file:
            style_opts = style_opts or {}
            is_vertical = bool(style_opts.get("is_vertical", True))
            play_w = 1080 if is_vertical else 1920
            play_h = 1920 if is_vertical else 1080

            subs = pysubs2.SSAFile()
            subs.info["PlayResX"] = play_w
            subs.info["PlayResY"] = play_h
            subs.info["WrapStyle"] = 2

            style = pysubs2.SSAStyle(
                fontname=style_opts.get("fontname", "Montserrat ExtraBold" if os.name != "nt" else "Segoe UI Black"),
                fontsize=style_opts.get("fontsize", 74 if is_vertical else 62),
                primarycolor=pysubs2.Color(255, 255, 255, 0),
                outlinecolor=pysubs2.Color(8, 10, 14, 0),
                backcolor=pysubs2.Color(0, 0, 0, 160),
                bold=True,
                outline=style_opts.get("outline", 6),
                shadow=style_opts.get("shadow", 3),
                alignment=style_opts.get("alignment", 2),
                marginv=style_opts.get("marginv", 360 if is_vertical else 110),
                marginl=style_opts.get("marginl", 90),
                marginr=style_opts.get("marginr", 90),
            )
            subs.styles["Default"] = style

            # Crisp viral Shorts highlight color (ASS uses BGR hex)
            accent_map = {
                "Cyan": "F1FC66",
                "Gold": "24BFFB",
                "Emerald": "99D334",
                "White": "FFFFFF",
            }
            accent_bgr = accent_map.get(str(style_opts.get("accent", "Cyan")), "F1FC66")
            active_color = f"{{\\c&H{accent_bgr}&\\fscx108\\fscy108}}"
            inactive_color = "{\\c&HFFFFFF&\\fscx100\\fscy100}"

            # Group into punchy 2-3 word chunks (max ~18 chars) so lines never overflow or cover the frame
            chunks = []
            current_chunk = []
            current_chars = 0
            for idx_w, word in enumerate(all_word_timestamps):
                raw = word['word'].strip()
                if not raw:
                    continue
                gap = (word['start'] - current_chunk[-1]['end']) if current_chunk else 0.0
                if current_chunk and (len(current_chunk) >= 3 or current_chars + len(raw) > 18 or gap > 0.45):
                    chunks.append(current_chunk)
                    current_chunk = []
                    current_chars = 0
                current_chunk.append(word)
                current_chars += len(raw) + 1
            if current_chunk:
                chunks.append(current_chunk)

            for c_idx, chunk in enumerate(chunks):
                next_chunk_start = chunks[c_idx + 1][0]['start'] if c_idx + 1 < len(chunks) else None
                for i, active_word in enumerate(chunk):
                    w_start_ms = int(active_word['start'] * 1000)
                    if i + 1 < len(chunk):
                        w_end_ms = max(w_start_ms + 80, int(chunk[i + 1]['start'] * 1000))
                    else:
                        end_sec = active_word['end'] + 0.18
                        if next_chunk_start is not None:
                            end_sec = min(end_sec, next_chunk_start)
                        w_end_ms = max(w_start_ms + 120, int(end_sec * 1000))

                    line_parts = []
                    for j, w in enumerate(chunk):
                        raw_text = w['word'].strip().upper()
                        if j == i:
                            line_parts.append(f"{active_color}{raw_text}{{\\r}}")
                        else:
                            line_parts.append(f"{inactive_color}{raw_text}{{\\r}}")

                    subs.append(pysubs2.SSAEvent(
                        start=pysubs2.make_time(ms=w_start_ms),
                        end=pysubs2.make_time(ms=w_end_ms),
                        text=" ".join(line_parts),
                        style="Default"
                    ))

            subs.save(captions_file)
            logging.info(f"Captions file saved: {captions_file} ({len(subs)} events, {play_w}x{play_h})")
            
        return all_word_timestamps
    except Exception as e:
        logging.error(f"Whisper transcription failed: {e}", exc_info=True)
        return []

def sanitize_ffmpeg_path(path: str) -> str:
    """
    Sanitizes a file path for use in an ffmpeg filtergraph, especially for the 'ass' filter on Windows.
    """
    path = os.path.normpath(path)
    path = path.replace('\\', '/')
    if ':' in path:
        path = path.replace(':', '\\:', 1)
    return path


class Pipeline:
    """Orchestrates the entire content creation process."""

    def __init__(self, config, stop_event, status_callback, seo_callback=None, on_finish_callback=None, timestamps_callback=None, on_script_generated=None):
        self.config = config
        self.stop_event = stop_event
        self.update_status = status_callback
        self.update_seo = seo_callback
        self.on_finish = on_finish_callback
        self.update_timestamps = timestamps_callback # New callback
        self.on_script_generated = on_script_generated
        self.google_client = GoogleClient(config)
        self.wavespeed_client = WaveSpeedClient(config.get("WAVESPEED_API_KEY") or config.get("WAVESPEED_AI_KEY"))
        self.news_client = NewsApiClient(config.get("NEWS_API_KEY"))
        self.pixabay_client = PixabayClient(config.get("PIXABAY_API_KEY"))

    def _check_stop(self):
        if self.stop_event.is_set():
            raise InterruptedError("Pipeline execution stopped by user.")

    def _wait(self):
        delay = self.config.get("API_DELAY", 2)
        if delay > 0:
            logging.info(f"Waiting for {delay} seconds...")
            time.sleep(delay)

    def _get_audio_length(self, path):
        try:
            with wave.open(path, "rb") as wf:
                return wf.getnframes() / float(wf.getframerate())
        except Exception:
            try:
                audio = AudioSegment.from_file(path)
                return len(audio) / 1000.0
            except Exception:
                return 0
    
    def _get_step_list(self, start_point: str):
        """Returns a list of steps to execute based on the start point."""
        try:
            start_index = PIPELINE_STEPS.index(start_point)
            return PIPELINE_STEPS[start_index:]
        except ValueError:
            logging.error(f"Invalid start point '{start_point}'. Defaulting to start.")
            return PIPELINE_STEPS

    def run(self, topic: str, start_point: str):
        success = False
        self.word_timestamps_for_images = []
        try:
            logging.info(f"Starting pipeline for topic: '{topic}' from step: '{start_point}'")
            safe_topic = re.sub(r'[\\/:*?"<>|]', '', topic).strip().replace(" ", "_") or "project"
            preset_raw = (self.config.get("QUICK_PRESET") or self.config.get("CONTENT_STYLE") or "studio").strip()
            if preset_raw.lower() == "custom":
                preset_raw = self.config.get("CONTENT_STYLE") or "studio"
            file_prefix = re.sub(r'[^a-z0-9]+', '_', preset_raw.lower()).strip('_') or "studio"

            output_dir = os.path.join("workspace", safe_topic)
            os.makedirs(output_dir, exist_ok=True)
            
            # --- Preset-Aligned File Paths ---
            summary_file = os.path.join(output_dir, f"{file_prefix}_research.txt")
            script_file = os.path.join(output_dir, f"{file_prefix}_script.txt")
            audio_file = os.path.join(output_dir, f"{file_prefix}_audio.wav")
            mixed_audio_file = os.path.join(output_dir, f"{file_prefix}_with_music.mp3")
            bg_video_file = os.path.join(output_dir, f"{file_prefix}_visuals.mp4")
            segment_images_dir = os.path.join(output_dir, "segment_images")
            os.makedirs(segment_images_dir, exist_ok=True)
            final_video_file = os.path.join(output_dir, f"{file_prefix}_final.mp4")
            image_file = os.path.join(output_dir, f"{file_prefix}_thumbnail.png")
            captions_file = os.path.join(output_dir, "captions.ass")
            
            # --- Prerequisite File Checks ---
            if start_point != "Deep Research" and not os.path.exists(summary_file):
                raise FileNotFoundError(f"Cannot start from '{start_point}' because a required file is missing: {summary_file}")
            if start_point in PIPELINE_STEPS[3:] and not os.path.exists(script_file): # From Podcast Script onward
                 raise FileNotFoundError(f"Cannot start from '{start_point}' because a required file is missing: {script_file}")
            if start_point in PIPELINE_STEPS[6:] and not os.path.exists(audio_file): # From Audio (TTS) onward
                 raise FileNotFoundError(f"Cannot start from '{start_point}' because a required file is missing: {audio_file}")

            steps_to_run = self._get_step_list(start_point)
            
            research, script, seo_title, audio_len = "", "", "", 0
            generated_images_with_times = []

            # --- Research and Scripting ---
            skipped_research = False
            if "Deep Research" in steps_to_run and os.path.exists(summary_file):
                logging.info(f"Skipping Deep Research, {summary_file} already exists.")
                research = open(summary_file, "r", encoding="utf-8").read()
                self.update_status(0, "☑️", 1.0)
                skipped_research = True
            elif "Deep Research" in steps_to_run: 
                self.update_status(0, "⏳", 0.2); research = self.google_client.deep_research(topic, self.config.get("PODCAST_LANGUAGE"), self.news_client); open(summary_file, "w", encoding="utf-8").write(research); self.update_status(0, "✅", 1.0)
            elif os.path.exists(summary_file): 
                research = open(summary_file, "r", encoding="utf-8").read(); self.update_status(0, "☑️", 1.0)
                skipped_research = True
            self._check_stop()

            if "Fact Check Research" in steps_to_run:
                if self.config.get("FACT_CHECK_ENABLED", False) and not skipped_research:
                    self.update_status(1, "⏳", 0.2); logging.info("Fact-checking the core research...")
                    fact_check = self.google_client.fact_check_script(research, self.config.get("PODCAST_LANGUAGE")); self.update_status(1, "✅", 1.0)
                    self._check_stop()
                    if "Revise Research" in steps_to_run:
                        self.update_status(2, "⏳", 0.2); logging.info("Revising research based on fact-check...")
                        research = self.google_client.revise_script(research, fact_check); open(summary_file, "w", encoding="utf-8").write(research); self.update_status(2, "✅", 1.0)
                else:
                    logging.info("Fact-checking is disabled. Skipping."); self.update_status(1, "⏭️", 1.0); self.update_status(2, "⏭️", 1.0)
            self._check_stop()

            if "Podcast Script" in steps_to_run and os.path.exists(script_file):
                logging.info(f"Skipping Podcast Script, {script_file} already exists.")
                script = open(script_file, "r", encoding="utf-8").read()
                self.update_status(3, "☑️", 1.0)
            elif "Podcast Script" in steps_to_run: 
                self.update_status(3, "⏳", 0.2); script = self.google_client.generate_podcast_script(topic, research, self.config); open(script_file, "w", encoding="utf-8").write(script); self.update_status(3, "✅", 1.0)
            elif os.path.exists(script_file): 
                script = open(script_file, "r", encoding="utf-8").read(); self.update_status(3, "☑️", 1.0)
            self._check_stop()

            # --- Pause for Script Review ---
            if "Podcast Script" in steps_to_run and self.on_script_generated:
                import threading
                script_approved_event = threading.Event()
                logging.info("Pausing pipeline for script review...")
                self.on_script_generated(script, script_file, script_approved_event)
                script_approved_event.wait()
                self._check_stop()
                # Reload script in case it was modified by the user
                script = open(script_file, "r", encoding="utf-8").read()

            # --- Visuals and Audio ---
            if "Generate Thumbnail" in steps_to_run and self.config.get("GENERATE_THUMBNAIL", False) and os.path.exists(image_file):
                logging.info(f"Skipping Generate Thumbnail, {image_file} already exists.")
                self.update_status(4, "☑️", 1.0)
            elif "Generate Thumbnail" in steps_to_run:
                if self.config.get("GENERATE_THUMBNAIL", False):
                    self.update_status(4, "⏳", 0.2); title_text = seo_title or topic
                    left_path, right_path = os.path.join(output_dir, "thumb_left.png"), os.path.join(output_dir, "thumb_right.png")
                    try:
                        prompts = self.google_client.generate_thumbnail_prompts(topic, title_text)
                        logging.info(f"Character Prompt: {prompts['character_prompt']}")
                        logging.info(f"Text Prompt: {prompts['text_prompt']}")
                        image_engine = self.config.get("IMAGE_ENGINE", "Gemini API")
                        if image_engine == "WaveSpeed AI":
                            self.wavespeed_client.text_to_image(self.config.get("WAVESPEED_IMAGE_MODEL"), prompts['character_prompt'], left_path)
                            self._check_stop()
                            self.wavespeed_client.text_to_image(self.config.get("WAVESPEED_IMAGE_MODEL"), prompts['text_prompt'], right_path)
                        else:
                            self.google_client.gemini_nanobanana_image(prompts['character_prompt'], left_path)
                            self._check_stop()
                            self.google_client.gemini_nanobanana_image(prompts['text_prompt'], right_path)
                        self._check_stop()
                        ffmpeg_cmd = ["ffmpeg", "-y", "-i", left_path, "-i", right_path, "-filter_complex", "[0:v]scale=960:1080,setsar=1[left];[1:v]scale=960:1080,setsar=1[right];[left][right]hstack=inputs=2", image_file]
                        subprocess.run(ffmpeg_cmd, check=True, capture_output=True, text=True, encoding='utf-8')
                        self.update_status(4, "✅", 1.0)
                    except Exception as e: 
                        logging.error(f"Thumbnail generation failed: {e}", exc_info=True); self.update_status(4, "❌", 1.0)
                else: 
                    logging.info("Thumbnail generation is disabled. Skipping."); self.update_status(4, "⏭️", 1.0)
            self._check_stop()

            if "Analyze Tone" in steps_to_run: self.update_status(5, "✅", 1.0)
            
            if "Audio (TTS)" in steps_to_run and os.path.exists(audio_file):
                logging.info(f"Skipping Audio (TTS), {audio_file} already exists.")
                audio_len = self._get_audio_length(audio_file)
                self.update_status(6, f"☑️ {audio_len:.1f}s", 1.0)
            elif "Audio (TTS)" in steps_to_run:
                self.update_status(6, "⏳", 0.2)
                clean_script = sanitize_for_tts(script)
                audio_eng = self.config.get("AUDIO_ENGINE", "Gemini API")

                def _fallback_human_local_tts():
                    from server.core.local_audio import synthesize_free_tts
                    lang_name = (self.config.get("PODCAST_LANGUAGE") or "English").lower()
                    req_voice = self.config.get("VOICE_NAME") or self.config.get("SPEAKER1") or "Charon"
                    voice_map = {
                        "urdu": "ur-PK-AsadNeural",
                        "arabic": "ar-SA-HamedNeural",
                        "spanish": "es-ES-AlvaroNeural",
                        "hindi": "hi-IN-MadhurNeural",
                        "french": "fr-FR-HenriNeural",
                        "german": "de-DE-ConradNeural",
                    }
                    chosen_voice = voice_map.get(lang_name, req_voice)
                    active_style = self.config.get("QUICK_PRESET") or self.config.get("CONTENT_STYLE") or ""
                    ok = synthesize_free_tts(clean_script, audio_file, voice=chosen_voice, style=active_style)
                    if not ok or not os.path.exists(audio_file):
                        raise RuntimeError("Local human TTS failed to synthesize audio.")
                    logging.info(f"✅ Synthesized $0 style-acted human audio ({chosen_voice} | {active_style})")

                if any(tok in audio_eng.lower() for tok in ("neural", "kokoro", "edge-tts", "free")):
                    _fallback_human_local_tts()
                elif audio_eng == "WaveSpeed AI":
                    try:
                        self.wavespeed_client.text_to_speech(self.config.get("WAVESPEED_AUDIO_MODEL"), clean_script, audio_file, voice=self.config.get("VOICE_NAME", "Brian"))
                    except Exception as tts_err:
                        logging.warning(f"WaveSpeed TTS failed ({tts_err}) — falling back to $0 Studio Neural HD human voice...")
                        _fallback_human_local_tts()
                else:
                    try:
                        self.google_client.generate_tts(clean_script, audio_file, self.config)
                    except Exception as tts_err:
                        logging.warning(f"Gemini TTS failed ({tts_err}) — falling back to $0 Studio Neural HD human voice...")
                        _fallback_human_local_tts()
                audio_len = self._get_audio_length(audio_file); self.update_status(6, f"✅ {audio_len:.1f}s", 1.0)
            elif os.path.exists(audio_file):
                audio_len = self._get_audio_length(audio_file); self.update_status(6, f"☑️ {audio_len:.1f}s", 1.0)
            
            # --- Post-Audio Steps ---
            need_timed_images = "Generate Timed Images" in steps_to_run and self.config.get("GENERATE_TIMED_IMAGES", False)
            need_captions = "Create Final Video" in steps_to_run and self.config.get("CAPTION_ENABLED", False)
            need_timestamps = "Generate Timestamps" in steps_to_run and self.config.get("GENERATE_TIMESTAMPS", True)
            need_video_timestamps = "Video Generation" in steps_to_run and self.config.get("BG_MODE", "AI Video") == "AI Video"
            
            logging.info(f"Caption state: CAPTION_ENABLED={self.config.get('CAPTION_ENABLED')} | need_captions={need_captions} | captions_file_exists={os.path.exists(captions_file)}")
            
            if (need_timed_images or need_captions or need_timestamps or need_video_timestamps):
                if os.path.exists(audio_file):
                    # Always regenerate the .ass file if captions are needed but the file is missing
                    captions_missing = need_captions and not os.path.exists(captions_file)
                    timestamps_file = os.path.join(output_dir, "timestamps.json")
                    
                    if not self.word_timestamps_for_images and os.path.exists(timestamps_file):
                        try:
                            with open(timestamps_file, "r") as f:
                                self.word_timestamps_for_images = json.load(f)
                            logging.info(f"Loaded timestamps from {timestamps_file}")
                        except Exception as e:
                            logging.error(f"Failed to load timestamps.json: {e}")
                    
                    if not self.word_timestamps_for_images or captions_missing:
                        # Whisper uses None for auto-detect or ISO codes like 'en', not full words like 'English'
                        lang = self.config.get("PODCAST_LANGUAGE", "English")
                        whisper_lang = None if lang.lower() in ("english", "auto", "") else lang
                        logging.info(f"Running Whisper transcription. need_captions={need_captions}, captions_missing={captions_missing}, lang={whisper_lang}")
                        self.word_timestamps_for_images = generate_captions(
                            audio_file,
                            captions_file if need_captions else None,
                            whisper_lang,
                            style_opts={
                                "is_vertical": str(self.config.get("VIDEO_ASPECT_RATIO", "16:9")).startswith("9:16"),
                                "accent": self.config.get("CAPTION_ACCENT", "Cyan"),
                            },
                        )
                        try:
                            with open(timestamps_file, "w") as f:
                                json.dump(self.word_timestamps_for_images, f)
                        except Exception as e:
                            logging.error(f"Failed to save timestamps.json: {e}")
                    else:
                        logging.info(f"Skipping Whisper - word_timestamps already loaded ({len(self.word_timestamps_for_images)} words). captions_missing={captions_missing}")

            if "Generate Timed Images" in steps_to_run:
                if need_timed_images:
                    self.update_status(7, "⏳", 0.2)
                    image_count_target = self.config.get("IMAGE_COUNT", 8)
                    user_interval = self.config.get("IMAGE_GENERATION_INTERVAL", 0)
                    
                    if user_interval > 0:
                        image_interval = user_interval
                        image_count_target = int(audio_len / user_interval) + 1
                    else:
                        image_interval = max(1, int(audio_len / image_count_target)) if audio_len > 0 else 10
                        
                    image_count = 0
                    for i in range(0, int(audio_len), image_interval):
                        if image_count >= image_count_target:
                            break
                        segment_text = " ".join([w['word'] for w in self.word_timestamps_for_images if i <= w['start'] < i + image_interval])
                        if not segment_text.strip(): continue
                        image_count += 1; image_output_path = os.path.join(segment_images_dir, f"segment_{image_count:03d}.png")
                        if os.path.exists(image_output_path):
                            logging.info(f"Skipping image {image_count}, already exists.")
                            generated_images_with_times.append((i, image_output_path))
                            continue
                        
                        image_prompt = self.google_client.generate_image_prompt_for_segment(self.config.get("CONTENT_STYLE"), topic, segment_text, self.config.get("IMAGE_PROMPT_STYLE", ""))
                        try:
                            if self.config.get("IMAGE_ENGINE") == "WaveSpeed AI":
                                self.wavespeed_client.text_to_image(self.config.get("WAVESPEED_IMAGE_MODEL"), image_prompt, image_output_path, self.config.get("VIDEO_ASPECT_RATIO", "16:9"))
                            else:
                                self.google_client.gemini_nanobanana_image(image_prompt, image_output_path)
                            generated_images_with_times.append((i, image_output_path))
                        except Exception as e: logging.error(f"Failed to generate image {image_count}: {e}")
                        self._wait()
                    self.update_status(7, f"✅ {image_count} images", 1.0)
                else:
                    logging.info("Timed image generation is disabled. Skipping."); self.update_status(7, "⏭️", 1.0)
            self._check_stop()
            
            bg_mode = self.config.get("BG_MODE", "AI Video")
            if "Video Generation" in steps_to_run and bg_mode == "AI Video" and os.path.exists(bg_video_file):
                logging.info(f"Skipping Video Generation, {bg_video_file} already exists.")
                self.update_status(8, "☑️", 1.0)
            elif "Video Generation" in steps_to_run:
                if bg_mode == "AI Video":
                    self.update_status(8, "⏳", 0.2)
                    aspect = self.config.get("VIDEO_ASPECT_RATIO")
                    content_style = self.config.get("CONTENT_STYLE", "Podcast")
                    clip_count = max(1, self.config.get("VIDEO_CLIP_COUNT", 1))
                    clip_paths = []
                    video_interval = max(1, int(audio_len / clip_count)) if audio_len > 0 else 10
                    for clip_idx in range(clip_count):
                        start_t = clip_idx * video_interval
                        end_t = start_t + video_interval
                        if self.word_timestamps_for_images:
                            segment_text = " ".join([w['word'] for w in self.word_timestamps_for_images if start_t <= w['start'] < end_t])
                            if not segment_text.strip(): segment_text = script[:500] # Fallback
                        else:
                            segment_text = script[:500] # Fallback

                        clip_path = bg_video_file.replace(".mp4", f"_clip{clip_idx+1}.mp4") if clip_count > 1 else bg_video_file
                        if os.path.exists(clip_path):
                            logging.info(f"Skipping video clip {clip_idx+1}, already exists.")
                            clip_paths.append(clip_path)
                            continue
                            
                        prompt = self.google_client.generate_video_prompt(topic, segment_text, self.config.get("VIDEO_PROMPT_BASE_STYLE"), content_style)
                        try:
                            if self.config.get("VIDEO_ENGINE") == "Vertex AI (Veo)":
                                self.google_client.vertex_ai_text_to_video(prompt, clip_path, "16:9" if aspect == "16:9 (Horizontal)" else "9:16")
                            else:
                                self.wavespeed_client.text_to_video(self.config.get("WAVESPEED_VIDEO_MODEL"), prompt, clip_path, aspect)
                            clip_paths.append(clip_path)
                            logging.info(f"Video clip {clip_idx+1}/{clip_count} generated.")
                        except Exception as e:
                            logging.error(f"Video clip {clip_idx+1} failed: {e}")
                        self._check_stop()
                    # Concatenate clips if multiple
                    if len(clip_paths) > 1:
                        concat_txt = bg_video_file.replace(".mp4", "_concat.txt")
                        with open(concat_txt, "w") as cf:
                            for cp in clip_paths: cf.write(f"file '{os.path.abspath(cp)}'\n")
                        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", bg_video_file], check=True, capture_output=True)
                        logging.info(f"Concatenated {len(clip_paths)} clips into {bg_video_file}")
                    elif len(clip_paths) == 1 and clip_paths[0] != bg_video_file:
                        import shutil; shutil.move(clip_paths[0], bg_video_file)
                    if not clip_paths:
                        self.update_status(8, "❌", 1.0)
                        raise RuntimeError(
                            "AI Video generation failed (check your WaveSpeed AI key/credits or Vertex AI setup). "
                            "Switch Background Mode to 'AI Images (Cinematic Storyboard)' or 'Stock Media (Videos + Photos)'."
                        )
                    self.update_status(8, f"✅ {len(clip_paths)} AI clip(s)", 1.0)
                elif "ai images" in bg_mode.lower():
                    self.update_status(8, "⏳", 0.2)
                    is_vertical = str(self.config.get("VIDEO_ASPECT_RATIO", "16:9")).startswith("9:16")
                    target_w, target_h = (1080, 1920) if is_vertical else (1920, 1080)
                    pace_cfg = str(self.config.get("CUT_PACE", "")).lower()
                    max_beat_sec = 10.0 if ("cinematic" in pace_cfg or "15" in pace_cfg) else (6.0 if ("balanced" in pace_cfg or "9" in pace_cfg) else 4.2)

                    # Sentence-locked visual beats from Whisper timestamps
                    beats = []
                    if self.word_timestamps_for_images:
                        cur_words = []
                        cur_start = 0.0
                        for w in self.word_timestamps_for_images:
                            txt = (w.get("word") or "").strip()
                            if not txt:
                                continue
                            if not cur_words:
                                cur_start = float(w.get("start", 0.0))
                            cur_words.append(txt)
                            w_end = float(w.get("end", cur_start + 1.0))
                            elapsed = w_end - cur_start
                            if (txt.endswith((".", "!", "?")) and elapsed >= 2.2) or elapsed >= max_beat_sec:
                                beats.append({"start": cur_start, "end": w_end, "text": " ".join(cur_words)})
                                cur_words = []
                        if cur_words:
                            beats.append({"start": cur_start, "end": max(audio_len, cur_start + 1.5), "text": " ".join(cur_words)})
                    if not beats:
                        if audio_len <= 0:
                            raise ValueError("Cannot generate a storyboard without a positive audio duration.")
                        # Each beat requests an image, even if the final render cuts it off.
                        n_b = math.ceil(audio_len / max_beat_sec)
                        for bi in range(n_b):
                            beats.append({"start": bi * max_beat_sec, "end": min(audio_len, (bi + 1) * max_beat_sec), "text": script[:300]})

                    beats[0]["start"] = 0.0
                    for bi in range(len(beats) - 1):
                        beats[bi]["end"] = beats[bi + 1]["start"]
                    beats[-1]["end"] = max(audio_len, beats[-1]["start"] + 0.8)

                    image_engine = self.config.get("IMAGE_ENGINE", "Gemini Image")
                    visual_style = self.config.get("VISUAL_STYLE", "Cinematic Documentary")
                    aspect_str = "9:16" if is_vertical else "16:9"
                    grade = "eq=contrast=1.06:saturation=1.08,vignette=PI/5"
                    logging.info(f"🎨 Generating {len(beats)} custom AI Storyboard Images via {image_engine} ({visual_style})...")

                    clip_paths = []
                    for beat_idx, beat in enumerate(beats):
                        beat_dur = max(0.8, round(beat["end"] - beat["start"], 3))
                        clip_path = os.path.join(output_dir, f"ai_beat_{beat_idx+1:03d}.mp4")
                        img_path = os.path.join(segment_images_dir, f"ai_scene_{beat_idx+1:03d}.png")
                        if os.path.exists(clip_path):
                            clip_paths.append(clip_path)
                            continue

                        prompt = self.google_client.generate_image_prompt_for_segment(
                            self.config.get("CONTENT_STYLE", "Viral Video"),
                            topic,
                            beat["text"],
                            f"{visual_style}, vertical {aspect_str} cinematic frame, ultra-detailed, zero text or watermarks",
                        )
                        try:
                            if not os.path.exists(img_path):
                                if "local" in image_engine.lower() or "dreamshaper" in image_engine.lower():
                                    from server.core.local_image import generate_local_storyboard_image
                                    scene_style = self.config.get("QUICK_PRESET") or self.config.get("CONTENT_STYLE") or visual_style
                                    generate_local_storyboard_image(
                                        prompt=prompt,
                                        output_path=img_path,
                                        aspect_ratio=aspect_str,
                                        visual_style=scene_style,
                                        seed=1000 + beat_idx * 37,
                                    )
                                elif "fal" in image_engine.lower():
                                    import requests as _req
                                    fal_key = self.config.get("FAL_API_KEY", "")
                                    if not fal_key:
                                        raise RuntimeError("FAL_API_KEY is not configured in Settings.")
                                    fal_model = self.config.get("FAL_IMAGE_MODEL", "fal-ai/flux/schnell")
                                    fr = _req.post(
                                        f"https://fal.run/{fal_model}",
                                        headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                                        json={"prompt": prompt, "image_size": "portrait_16_9" if is_vertical else "landscape_16_9"},
                                        timeout=60,
                                    )
                                    fr.raise_for_status()
                                    furl = (fr.json().get("images") or [{}])[0].get("url")
                                    if not furl:
                                        raise RuntimeError("fal.ai returned no image URL.")
                                    with open(img_path, "wb") as fh:
                                        fh.write(_req.get(furl, timeout=30).content)
                                elif "wavespeed" in image_engine.lower():
                                    self.wavespeed_client.text_to_image(
                                        self.config.get("WAVESPEED_IMAGE_MODEL", "bytedance/seedream-v5.5"),
                                        prompt, img_path, aspect_str
                                    )
                                else:
                                    self.google_client.gemini_nanobanana_image(prompt, img_path)

                            frames = max(24, int(round(beat_dur * 24)))
                            z_expr = "min(zoom+0.0016,1.12)" if beat_idx % 2 == 0 else "if(lte(on,1),1.10,max(1.00,zoom-0.0014))"
                            scale_w, scale_h = int(target_w * 1.16), int(target_h * 1.16)
                            vf = (
                                f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase,"
                                f"crop={scale_w}:{scale_h},"
                                f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24,"
                                f"{grade}"
                            )
                            subprocess.run([
                                "ffmpeg", "-y", "-i", img_path,
                                "-vf", vf, "-t", f"{beat_dur:.3f}", "-r", "30", "-an",
                                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", "-pix_fmt", "yuv420p",
                                clip_path
                            ], check=True, capture_output=True)
                            clip_paths.append(clip_path)
                            logging.info(f"🎨 AI Scene {beat_idx+1}/{len(beats)} rendered ({beat_dur:.2f}s)")
                        except Exception as img_err:
                            logging.error(f"AI Scene {beat_idx+1} failed ({image_engine}): {img_err}")
                            if beat_idx == 0 and not clip_paths:
                                raise RuntimeError(
                                    f"AI Image generation failed on {image_engine}: {img_err}. "
                                    "Check your API key/quota in Settings or switch Background Mode to 'Stock Media (Videos + Photos)'."
                                )
                        self._check_stop()

                    if len(clip_paths) > 1:
                        concat_txt = bg_video_file.replace(".mp4", "_concat.txt")
                        with open(concat_txt, "w", encoding="utf-8") as cf:
                            for cp in clip_paths:
                                cf.write(f"file '{os.path.abspath(cp).replace(chr(92), '/')}'\n")
                        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", bg_video_file], check=True, capture_output=True)
                    elif len(clip_paths) == 1:
                        import shutil; shutil.move(clip_paths[0], bg_video_file)
                    if not clip_paths:
                        self.update_status(8, "❌", 1.0)
                        raise RuntimeError(f"AI Images ({image_engine}) produced 0 scenes.")
                    self.update_status(8, f"✅ {len(clip_paths)} AI scenes", 1.0)
                elif "stock" in bg_mode.lower():
                    self.update_status(8, "⏳", 0.2)
                    # Sentence-locked Hybrid Visual Beat Engine (HD Stock Photos with Ken Burns + Short HD Stock Videos)
                    is_vertical = str(self.config.get("VIDEO_ASPECT_RATIO", "16:9")).startswith("9:16")
                    target_w, target_h = (1080, 1920) if is_vertical else (1920, 1080)
                    pace_cfg = str(self.config.get("CUT_PACE", "")).lower()
                    max_beat_sec = 10.0 if ("cinematic" in pace_cfg or "15" in pace_cfg) else (6.0 if ("balanced" in pace_cfg or "9" in pace_cfg) else 3.6)

                    # Build exact sentence/clause-aligned beats from Whisper word timestamps (ZERO drift!)
                    beats = []
                    if self.word_timestamps_for_images:
                        cur_words = []
                        cur_start = 0.0
                        for w in self.word_timestamps_for_images:
                            txt = (w.get("word") or "").strip()
                            if not txt:
                                continue
                            if not cur_words:
                                cur_start = float(w.get("start", 0.0))
                            cur_words.append(txt)
                            w_end = float(w.get("end", cur_start + 1.0))
                            elapsed = w_end - cur_start
                            ends_sentence = txt.endswith((".", "!", "?"))
                            ends_clause = txt.endswith((",", ";", ":")) and elapsed >= max(2.2, max_beat_sec * 0.65)
                            if (ends_sentence and elapsed >= 1.8) or ends_clause or elapsed >= max_beat_sec:
                                beats.append({"start": cur_start, "end": w_end, "text": " ".join(cur_words)})
                                cur_words = []
                        if cur_words:
                            beats.append({"start": cur_start, "end": max(audio_len, cur_start + 1.5), "text": " ".join(cur_words)})

                    if not beats:
                        step_s = max_beat_sec
                        n_b = max(2, int(audio_len / step_s) + 1)
                        for bi in range(n_b):
                            beats.append({"start": bi * step_s, "end": min(audio_len, (bi + 1) * step_s), "text": script[:300]})

                    # Lock exact contiguous durations so beat N starts on the exact millisecond beat N-1 ends!
                    beats[0]["start"] = 0.0
                    for bi in range(len(beats) - 1):
                        beats[bi]["end"] = beats[bi + 1]["start"]
                    beats[-1]["end"] = max(audio_len, beats[-1]["start"] + 0.8)

                    logging.info(f"🎬 Planned {len(beats)} sentence-locked visual beats across {audio_len:.1f}s (zero-drift sync)")

                    clip_paths = []
                    used_urls = set()
                    grade = (
                        "eq=contrast=1.08:brightness=-0.04:saturation=1.12,vignette=PI/4"
                        if is_vertical else
                        "eq=contrast=1.08:brightness=-0.03:saturation=1.12,vignette=PI/5"
                    )

                    for beat_idx, beat in enumerate(beats):
                        beat_dur = max(0.8, round(beat["end"] - beat["start"], 3))
                        clip_path = os.path.join(output_dir, f"beat_{beat_idx+1:03d}.mp4")
                        if os.path.exists(clip_path):
                            clip_paths.append(clip_path)
                            continue

                        query = self.google_client.generate_search_query(topic, beat["text"])
                        # Alternate: Photos (2/3 of beats, super-specific + smooth Ken Burns zoom) & Short Videos (every 3rd beat)
                        prefer_video = (beat_idx % 3 == 0)
                        rendered = False

                        def _render_photo_beat(q_str: str) -> bool:
                            raw_img = os.path.join(output_dir, f"beat_{beat_idx+1:03d}_raw.jpg")
                            ok, used = self.pixabay_client.download_image(q_str, raw_img, is_vertical=is_vertical, exclude_urls=used_urls)
                            if not ok:
                                return False
                            if used:
                                used_urls.add(used)
                            frames = max(24, int(round(beat_dur * 24)))
                            # Alternate subtle zoom-in vs zoom-out Ken Burns motion (1.16x canvas = 10x faster than 2x 4K on CPU!)
                            if beat_idx % 2 == 0:
                                z_expr = "min(zoom+0.0016,1.12)"
                            else:
                                z_expr = "if(lte(on,1),1.10,max(1.00,zoom-0.0014))"
                            scale_w = int(target_w * 1.16)
                            scale_h = int(target_h * 1.16)
                            vf = (
                                f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase,"
                                f"crop={scale_w}:{scale_h},"
                                f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24,"
                                f"{grade}"
                            )
                            subprocess.run([
                                "ffmpeg", "-y", "-i", raw_img,
                                "-vf", vf, "-t", f"{beat_dur:.3f}", "-r", "30", "-an",
                                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
                                clip_path
                            ], check=True, capture_output=True)
                            return True

                        def _render_video_beat(q_str: str) -> bool:
                            raw_vid = os.path.join(output_dir, f"beat_{beat_idx+1:03d}_raw.mp4")
                            ok, used = self.pixabay_client.download_video(q_str, raw_vid, is_vertical=is_vertical, exclude_urls=used_urls)
                            if not ok:
                                return False
                            if used:
                                used_urls.add(used)
                            vf = (
                                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                                f"crop={target_w}:{target_h},{grade}"
                            )
                            subprocess.run([
                                "ffmpeg", "-y", "-stream_loop", "-1", "-i", raw_vid,
                                "-t", f"{beat_dur:.3f}", "-vf", vf, "-r", "30", "-an",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                                clip_path
                            ], check=True, capture_output=True)
                            return True

                        try:
                            if prefer_video:
                                rendered = _render_video_beat(query) or _render_photo_beat(query)
                            else:
                                rendered = _render_photo_beat(query) or _render_video_beat(query)
                            if not rendered:
                                # Broader topic fallback so no beat is ever dropped or causes sync drift
                                fallback_q = " ".join(topic.split()[:2])
                                rendered = _render_photo_beat(fallback_q) or _render_video_beat(fallback_q)
                            if rendered:
                                clip_paths.append(clip_path)
                                logging.info(f"Beat {beat_idx+1}/{len(beats)} synced ({beat_dur:.2f}s) -> '{query}'")
                        except Exception as e:
                            logging.error(f"Beat {beat_idx+1} failed: {e}")
                        self._check_stop()

                    if len(clip_paths) > 1:
                        concat_txt = bg_video_file.replace(".mp4", "_concat.txt")
                        with open(concat_txt, "w", encoding="utf-8") as cf:
                            for cp in clip_paths:
                                cf.write(f"file '{os.path.abspath(cp).replace(chr(92), '/')}'\n")
                        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", bg_video_file], check=True, capture_output=True)
                        logging.info(f"✅ Stitched {len(clip_paths)} sentence-locked visual beats into {os.path.basename(bg_video_file)}")
                    elif len(clip_paths) == 1:
                        import shutil; shutil.move(clip_paths[0], bg_video_file)
                    self.update_status(8, f"✅ {len(clip_paths)} synced beats", 1.0) if clip_paths else self.update_status(8, "❌", 1.0)
                else:
                    logging.info(f"BG Mode is '{bg_mode}'. Skipping video generation."); self.update_status(8, "⏭️", 1.0)
            self._check_stop()

            final_audio = audio_file
            if "Add Background Music" in steps_to_run and self.config.get("ADD_MUSIC", False) and os.path.exists(mixed_audio_file):
                logging.info(f"Skipping Add Background Music, {mixed_audio_file} already exists.")
                final_audio = mixed_audio_file
                self.update_status(9, "☑️", 1.0)
            elif "Add Background Music" in steps_to_run:
                if self.config.get("ADD_MUSIC", False):
                    self.update_status(9, "⏳", 0.2); final_audio = mix_audio_with_music(audio_file, "assets/background_music.mp3", mixed_audio_file); self.update_status(9, "✅", 1.0)
                else: 
                    self.update_status(9, "⏭️", 1.0)
            elif self.config.get("ADD_MUSIC", False) and os.path.exists(mixed_audio_file):
                final_audio = mixed_audio_file
                self.update_status(9, "☑️", 1.0)
            self._check_stop()

            if "Create Final Video" in steps_to_run and os.path.exists(final_video_file):
                # If captions are enabled, force re-assembly so they get baked into the video
                if need_captions and os.path.exists(captions_file):
                    logging.info("Captions are enabled — re-assembling final video to bake in subtitles.")
                    os.remove(final_video_file)
                else:
                    logging.info(f"Skipping Create Final Video, {final_video_file} already exists.")
                    self.update_status(10, "☑️", 1.0)
            if "Create Final Video" in steps_to_run and not os.path.exists(final_video_file):
                self.update_status(10, "⏳", 0.2)
                aspect = self.config.get("VIDEO_ASPECT_RATIO", "16:9")
                if aspect == "9:16": output_size = "1080x1920"
                elif aspect == "1:1": output_size = "1080x1080"
                else: output_size = "1920x1080"
                
                inputs = []            
                filter_segments = []   
                video_input_count = 0  
                final_video_map_tag = "[v_out]" 
                
                # Determine intermediate or final output path
                raw_video_file = final_video_file.replace(".mp4", "_raw.mp4") if need_captions else final_video_file
                skip_ffmpeg_first_pass = False

                if self.config.get("TIMED_IMAGES_AS_SLIDESHOW", False) and generated_images_with_times:
                    try:
                        import moviepy.editor as mpy
                        logging.info(f"Creating SLIDESHOW video with MoviePy (size {output_size})")
                        target_w, target_h = map(int, output_size.split('x'))
                        clips = []
                        for i, (timestamp, img_path) in enumerate(generated_images_with_times):
                            duration = (generated_images_with_times[i+1][0] - timestamp) if i + 1 < len(generated_images_with_times) else (audio_len - timestamp)
                            
                            clip = mpy.ImageClip(img_path).set_duration(duration)
                            
                            # Center pad to target aspect ratio
                            img_ratio = clip.w / clip.h
                            target_ratio = target_w / target_h
                            if img_ratio > target_ratio:
                                clip = clip.resize(width=target_w)
                            else:
                                clip = clip.resize(height=target_h)
                            clip = clip.on_color(size=(target_w, target_h), color=(0, 0, 0), pos='center')
                            
                            # Zoom effect (10% over clip duration)
                            # We use a closure factory to capture 'duration' properly for each clip
                            def make_zoom(dur):
                                return lambda t: 1.0 + 0.1 * (t / dur)
                            
                            clip = clip.resize(make_zoom(duration))
                            # Crop back to target size to remove bounds that expanded
                            clip = clip.crop(x_center=target_w/2, y_center=target_h/2, width=target_w, height=target_h)
                            
                            # Crossfade transition (0.5s)
                            if i > 0:
                                clip = clip.crossfadein(0.5)
                            clips.append(clip)
                            
                        # Compose clips with padding for the crossfade
                        final_clip = mpy.concatenate_videoclips(clips, padding=-0.5, method="compose")
                        
                        # Set audio
                        audio_clip = mpy.AudioFileClip(final_audio)
                        final_clip = final_clip.set_audio(audio_clip)
                        
                        logging.info("Rendering cinematic video with MoviePy (this may take a few minutes)...")
                        final_clip.write_videofile(raw_video_file, fps=24, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
                        skip_ffmpeg_first_pass = True
                    except Exception as e:
                        logging.warning(f"MoviePy rendering failed or missing ({e}). Falling back to FFmpeg concat.")
                        logging.info(f"Creating SLIDESHOW video with size {output_size}")
                        concat_file_path = os.path.join(output_dir, "slideshow.txt")
                        with open(concat_file_path, "w") as f:
                            for i, (timestamp, img_path) in enumerate(generated_images_with_times):
                                duration = (generated_images_with_times[i+1][0] - timestamp) if i + 1 < len(generated_images_with_times) else (audio_len - timestamp)
                                f.write(f"file '{os.path.abspath(img_path)}'\n"); f.write(f"duration {duration}\n")
                        
                        inputs.extend(["-f", "concat", "-safe", "0", "-i", concat_file_path])
                        filter_segments.append(f"[{video_input_count}:v]scale={output_size}:force_original_aspect_ratio=decrease,pad={output_size.replace('x', ':')}:(ow-iw)/2:(oh-ih)/2,setsar=1[v_out]")
                        video_input_count += 1
                
                else:
                    logging.info(f"Creating OVERLAY video with size {output_size}")
                    if os.path.exists(bg_video_file): 
                        inputs.extend(["-stream_loop", "-1", "-i", bg_video_file])
                    else: 
                        inputs.extend(["-f", "lavfi", "-i", f"color=c=black:s={output_size}:d={audio_len}"])
                    
                    base_filter_chain = f"[{video_input_count}:v]scale={output_size},setsar=1[base_scaled]"
                    video_input_count += 1
                    last_video_output = "[base_scaled]"
                    
                    overlay_chain_segment = ""
                    if generated_images_with_times:
                        for i, (_, img_path) in enumerate(generated_images_with_times):
                            inputs.extend(["-i", img_path])
                            img_stream = f"[{video_input_count}:v]"
                            video_input_count += 1
                            
                            next_output_tag = f"[v{i+1}]"
                            timestamp, end_time = generated_images_with_times[i][0], (generated_images_with_times[i+1][0] if i + 1 < len(generated_images_with_times) else audio_len)
                            
                            overlay_chain_segment += f";{last_video_output}{img_stream}overlay=(W-w)/2:(H-h)/2:enable='between(t,{timestamp},{end_time})'{next_output_tag}"
                            last_video_output = next_output_tag
                        
                        base_filter_chain += overlay_chain_segment
                    
                    filter_segments.append(base_filter_chain)
                    final_video_map_tag = last_video_output

                if need_captions:
                    if os.path.exists(captions_file):
                        logging.info(f"Applying captions from: {captions_file}")
                    else:
                        logging.warning(f"⚠️ Captions are enabled but .ass file not found at '{captions_file}'. Subtitles will be skipped.")
                        need_captions = False  # Disable so we skip the second pass

                if not skip_ffmpeg_first_pass:
                    inputs.extend(["-i", final_audio])
                    
                    audio_map_index = video_input_count 
                    
                    ffmpeg_cmd = ["ffmpeg", "-y", *inputs]
                    
                    if filter_segments: 
                        final_filter_chain = ";".join(filter_segments)
                        logging.debug(f"Final Filter Chain: {final_filter_chain}")
                        ffmpeg_cmd.extend(["-filter_complex", final_filter_chain])
                    
                    ffmpeg_cmd.extend([
                        "-map", final_video_map_tag,
                        "-map", f"{audio_map_index}:a:0", 
                        "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-t", str(audio_len), raw_video_file
                    ])
                    
                    logging.debug(f"Executing FFMPEG command: {' '.join(ffmpeg_cmd)}")
                    subprocess.run(ffmpeg_cmd, check=True, capture_output=True, text=True, encoding='utf-8')

                # Second pass: burn in subtitles using -vf subtitles= (more reliable than ass in filter_complex)
                if need_captions and os.path.exists(raw_video_file):
                    logging.info("🔤 Burning subtitles into video (second pass)...")
                    # subtitles= filter needs Windows-style escaped path
                    subs_path = os.path.abspath(captions_file).replace('\\', '/').replace(':', '\\:')
                    caption_cmd = [
                        "ffmpeg", "-y",
                        "-i", raw_video_file,
                        "-vf", f"subtitles='{subs_path}'",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "copy",
                        final_video_file
                    ]
                    logging.debug(f"Caption burn command: {' '.join(caption_cmd)}")
                    subprocess.run(caption_cmd, check=True, capture_output=True, text=True, encoding='utf-8')
                    os.remove(raw_video_file)  # Clean up intermediate file
                    logging.info("✅ Subtitles burned in successfully.")

                # --- Brand Assets ---
                logo_path = self.config.get("BRAND_LOGO_PATH") or self.config.get("SOFTWARE_LOGO_PATH")
                intro_path = self.config.get("BRAND_INTRO_PATH") or self.config.get("INTRO_VIDEO_PATH")
                outro_path = self.config.get("BRAND_OUTRO_PATH") or self.config.get("OUTRO_VIDEO_PATH")
                watermark_pos = (self.config.get("BRAND_LOGO_POSITION") or self.config.get("WATERMARK_POSITION") or "Bottom-Right").replace(" ", "-")
                
                if (logo_path and os.path.exists(logo_path)) or (intro_path and os.path.exists(intro_path)) or (outro_path and os.path.exists(outro_path)):
                    logging.info("Applying Brand Assets...")
                    current_vid = final_video_file
                    branded_vid = os.path.join(output_dir, "branded_temp.mp4")
                    
                    if logo_path and os.path.exists(logo_path):
                        logging.info("Overlaying Watermark...")
                        pos_str = "main_w-overlay_w-20:main_h-overlay_h-20" # Bottom-Right
                        if watermark_pos == "Top-Left": pos_str = "20:20"
                        elif watermark_pos == "Top-Right": pos_str = "main_w-overlay_w-20:20"
                        elif watermark_pos == "Bottom-Left": pos_str = "20:main_h-overlay_h-20"
                        
                        subprocess.run([
                            "ffmpeg", "-y", "-i", current_vid, "-i", logo_path,
                            "-filter_complex", f"[1:v]scale=iw*0.15:-1[wm];[0:v][wm]overlay={pos_str}",
                            "-c:a", "copy", branded_vid
                        ], check=True, capture_output=True)
                        import shutil; shutil.move(branded_vid, current_vid)
                        
                    if (intro_path and os.path.exists(intro_path)) or (outro_path and os.path.exists(outro_path)):
                        logging.info("Stitching Intro/Outro...")
                        concat_txt = os.path.join(output_dir, "brand_concat.txt")
                        with open(concat_txt, "w") as f:
                            if intro_path and os.path.exists(intro_path):
                                f.write(f"file '{os.path.abspath(intro_path)}'\n")
                            f.write(f"file '{os.path.abspath(current_vid)}'\n")
                            if outro_path and os.path.exists(outro_path):
                                f.write(f"file '{os.path.abspath(outro_path)}'\n")
                        
                        subprocess.run([
                            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt,
                            "-c", "copy", branded_vid
                        ], check=True, capture_output=True)
                        import shutil; shutil.move(branded_vid, current_vid)

                self.update_status(10, "✅", 1.0)
            else:
                self.update_status(10, "⏭️", 1.0)
            self._check_stop()

            # --- Final Metadata (RUNS BEFORE TIMESTAMPS) ---
            if "Generate SEO Metadata" in steps_to_run:
                if self.config.get("GENERATE_SEO", False) or self.config.get("GENERATE_METADATA", False):
                    self.update_status(11, "⏳", 0.2)
                    metadata = self.google_client.generate_seo_metadata(topic, script) # Use script
                    if self.update_seo:
                        self.update_seo(metadata)
                    else:
                        with open(os.path.join(output_dir, "seo_metadata.json"), "w", encoding="utf-8") as f:
                            json.dump(metadata, f, indent=4)
                    self.update_status(11, "✅", 1.0)
                else: 
                    self.update_status(11, "⏭️", 1.0)

            # --- Timestamp Generation (RUNS AFTER SEO, TO APPEND) ---
            if "Generate Timestamps" in steps_to_run:
                if need_timestamps:
                    self.update_status(12, "⏳", 0.2)
                    logging.info("Generating accurate timestamps locally...")
                    
                    # 1. Get chapter titles from AI (fast, small payload)
                    chapter_titles = self.google_client.generate_chapter_titles(script)
                    
                    if not self.word_timestamps_for_images:
                        raise ValueError("Word timestamps are missing, cannot generate chapters.")
                        
                    # 2. Build a quick-lookup dictionary of the *first* time each word appears
                    word_map = {}
                    for word_data in self.word_timestamps_for_images:
                        word = word_data['word'].strip().lower()
                        if word not in word_map:
                            word_map[word] = word_data['start']

                    timestamp_output = "\n\n--- Timestamps ---\n"
                    found_chapters = 0
                    
                    # 3. Match titles locally
                    for title in chapter_titles:
                        # Find the first word of the title (e.g., "The Early Days" -> "the")
                        first_word_of_title = re.sub(r'[^\w]', '', title.split(' ')[0]).strip().lower()
                        
                        if first_word_of_title in word_map:
                            start_seconds = word_map[first_word_of_title]
                            timestamp_output += f"{format_timestamp(start_seconds)} - {title}\n"
                            found_chapters += 1
                        else:
                            logging.warning(f"Could not find timestamp match for chapter: '{title}' (word: '{first_word_of_title}')")

                    if found_chapters > 0:
                        if self.update_timestamps:
                            self.update_timestamps(timestamp_output)
                        else:
                            with open(os.path.join(output_dir, "timestamps.txt"), "w", encoding="utf-8") as f:
                                f.write(timestamp_output)
                    else:
                        logging.error("Failed to match any chapter titles to timestamp data.")

                    self.update_status(12, "✅", 1.0)
                else: 
                    self.update_status(12, "⏭️", 1.0)

            # --- Snippets ---
            if "Generate Snippets" in steps_to_run:
                if self.config.get("GENERATE_SNIPPETS", False):
                    self.update_status(13, "⏳", 0.2); snippets_dir = os.path.join(output_dir, "snippets"); os.makedirs(snippets_dir, exist_ok=True)
                    is_vertical = self.config.get("VIDEO_ASPECT_RATIO", "16:9") == "9:16"
                    for i in range(int(audio_len // 60)):
                        output_snippet_path = os.path.join(snippets_dir, f"snippet_{i+1}.mp4"); start_time = str(i * 60)
                        if is_vertical: 
                            ffmpeg_cmd = ["ffmpeg", "-y", "-i", final_video_file, "-ss", start_time, "-t", "60", "-c", "copy", output_snippet_path]
                        else: 
                            # FIX for "width not divisible by 2"
                            pan_scan_filter = f"scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280"
                            ffmpeg_cmd = ["ffmpeg", "-y", "-i", final_video_file, "-ss", start_time, "-t", "60", "-vf", pan_scan_filter, "-c:a", "copy", output_snippet_path]
                        subprocess.run(ffmpeg_cmd, check=True, capture_output=True)
                    self.update_status(13, "✅", 1.0)
                else: 
                    logging.info("Snippet generation is disabled. Skipping."); self.update_status(13, "⏭️", 1.0)
            
            logging.info("✅✅ Pipeline completed successfully! ✅✅")
            success = True
            return final_video_file

        except (InterruptedError, FileNotFoundError) as e:
            logging.warning(str(e))
            raise e
        except subprocess.CalledProcessError as e: 
            logging.error(f"ffmpeg command failed with exit code {e.returncode}\nffmpeg stderr:\n{e.stderr if e.stderr else 'No stderr'}")
            self.update_status_on_error()
            raise e
        except Exception as e: 
            logging.error(f"Pipeline failed: {e}", exc_info=True)
            self.update_status_on_error()
            raise e
        finally:
            if self.on_finish: self.on_finish(success)

    def update_status_on_error(self):
        """No-op for headless mode. Errors are propagated and caught by the job manager."""
        pass

    def _extract_voice_name(self, val): 
        return val.split(" — ")[0] if " — " in val else val
