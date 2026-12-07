"""
server/core/director_engine.py

v3.0 Semantic Director Engine:
- Removes dead air via waveform silence detection
- Uses LLM Semantic Beat Detection (via ModelGateway) to locate emotional peaks,
  shocking stats, punchlines, and topic transitions—replacing rigid keyword matching
- Applies hardware-accelerated FFmpeg punch-in zoom ramps, SFX hits, and EBU R128 loudness mastering
"""

import os
import subprocess
import logging
import json
import shutil
from typing import List, Dict, Any, Tuple
from pydub import AudioSegment
from pydub.silence import detect_silence

from server.core.youtube_downloader import download_youtube_video
from server.core.model_gateway import gateway
from server.core.media_accel import get_video_encode_args


def detect_semantic_beats(segments: List[Dict[str, Any]], max_beats: int = 12) -> List[Dict[str, Any]]:
    """
    Uses ModelGateway to identify high-impact semantic moments (hooks, stats, reveals,
    emotional peaks, topic shifts) from timestamped transcript segments.
    Falls back gracefully to energy/keyword heuristics if no LLM provider is configured.
    """
    lines = []
    for seg in segments or []:
        st = float(seg.get("start", 0.0))
        en = float(seg.get("end", st + 1.0))
        txt = str(seg.get("text", "")).strip()
        if txt:
            lines.append(f"[{st:.1f}-{en:.1f}] {txt}")

    if not lines:
        return []

    transcript_block = "\n".join(lines[:120])
    prompt = f"""You are an elite YouTube retention video editor (Ali Abdaal / MrBeast / Johnny Harris style).
Identify up to {max_beats} exact timestamps where a subtle camera punch-in zoom or SFX accent maximizes viewer retention
(e.g., surprising numbers, bold claims, emotional reveals, topic pivots, punchlines).
Space beats at least 4 seconds apart so edits feel intentional, not chaotic.

Return JSON ONLY:
{{
  "beats": [
    {{
      "timestamp": float,
      "duration": float (1.2 to 2.5),
      "beat_type": "hook | reveal | stat | punchline | pivot",
      "zoom_scale": float (1.10 to 1.20),
      "sfx": "whoosh | pop | riser | none",
      "reason": "short 5-word reason"
    }}
  ]
}}

TRANSCRIPT:
{transcript_block}"""

    try:
        data = gateway.generate_json(prompt, system_prompt="You are a precision retention editor.", task="director")
        raw_beats = data.get("beats", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        cleaned: List[Dict[str, Any]] = []
        last_ts = -10.0
        for b in sorted(raw_beats, key=lambda x: float(x.get("timestamp", 0))):
            ts = float(b.get("timestamp", 0))
            if ts - last_ts < 3.5:
                continue
            cleaned.append({
                "timestamp": max(0.0, ts),
                "duration": max(1.0, min(3.0, float(b.get("duration", 1.6)))),
                "beat_type": str(b.get("beat_type", "reveal")),
                "zoom_scale": max(1.08, min(1.25, float(b.get("zoom_scale", 1.15)))),
                "sfx": str(b.get("sfx", "whoosh")),
                "reason": str(b.get("reason", "Semantic emphasis")),
            })
            last_ts = ts
            if len(cleaned) >= max_beats:
                break
        if cleaned:
            return cleaned
    except Exception as e:
        logging.warning(f"[DirectorEngine] Semantic beat LLM fallback: {e}")

    # Deterministic fallback: detect numeric stats, questions, or emphasis words
    fallback_triggers = {"million", "billion", "percent", "secret", "truth", "never", "actually", "mistake", "warning", "breakthrough"}
    beats: List[Dict[str, Any]] = []
    last_ts = -10.0
    for seg in segments or []:
        for w_info in seg.get("words", []) or []:
            raw_word = str(w_info.get("word", "")).strip()
            clean_word = "".join(c for c in raw_word.lower() if c.isalnum())
            ts = float(w_info.get("start", 0.0))
            is_stat = any(ch.isdigit() for ch in raw_word)
            if (is_stat or clean_word in fallback_triggers) and (ts - last_ts >= 4.0):
                beats.append({
                    "timestamp": max(0.0, ts - 0.15),
                    "duration": 1.5,
                    "beat_type": "stat" if is_stat else "reveal",
                    "zoom_scale": 1.15,
                    "sfx": "whoosh",
                    "reason": f"Emphasis on '{raw_word}'",
                })
                last_ts = ts
                if len(beats) >= max_beats:
                    return beats
    return beats


def run_director_pipeline(url: str, job_id: str, update_job_callback, remove_silence=True, add_punch_ins=True, add_sfx=True):
    try:
        output_dir = os.path.join("workspace", f"director_{job_id}")
        os.makedirs(output_dir, exist_ok=True)
        enc_args = get_video_encode_args(fast=True)

        update_job_callback(job_id, step="Downloading Raw Video", progress=0.1)
        video_path = download_youtube_video(url, output_dir)

        final_out_path = os.path.join(output_dir, "final_master.mp4")
        current_video_path = video_path

        # Phase 2: Silence Trimmer Engine
        if remove_silence:
            update_job_callback(job_id, step="Scanning Audio Waveform for Dead Air", progress=0.3)
            audio_path = os.path.join(output_dir, "temp_audio.wav")
            subprocess.run(["ffmpeg", "-y", "-i", current_video_path, "-ac", "1", "-ar", "44100", audio_path], check=True, capture_output=True)

            audio = AudioSegment.from_wav(audio_path)
            silence_ranges = detect_silence(audio, min_silence_len=800, silence_thresh=-40)

            if silence_ranges:
                update_job_callback(job_id, step=f"Removing {len(silence_ranges)} silent gaps", progress=0.4)
                concat_path = os.path.join(output_dir, "concat.txt")
                last_end = 0.0
                video_duration = len(audio) / 1000.0

                with open(concat_path, "w", encoding="utf-8") as f:
                    for i, (start_ms, end_ms) in enumerate(silence_ranges):
                        start_s = start_ms / 1000.0
                        end_s = end_ms / 1000.0
                        if start_s - last_end > 0.5:
                            chunk_path = os.path.join(output_dir, f"chunk_{i}.mp4")
                            subprocess.run([
                                "ffmpeg", "-y", "-ss", str(last_end), "-to", str(start_s),
                                "-i", current_video_path,
                                *enc_args, "-c:a", "aac",
                                chunk_path
                            ], check=True, capture_output=True)
                            f.write(f"file '{os.path.basename(chunk_path)}'\n")
                        last_end = end_s

                    if video_duration - last_end > 0.5:
                        chunk_path = os.path.join(output_dir, "chunk_final.mp4")
                        subprocess.run([
                            "ffmpeg", "-y", "-ss", str(last_end),
                            "-i", current_video_path,
                            *enc_args, "-c:a", "aac",
                            chunk_path
                        ], check=True, capture_output=True)
                        f.write(f"file '{os.path.basename(chunk_path)}'\n")

                trimmed_path = os.path.join(output_dir, "trimmed.mp4")
                subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_path, "-c", "copy", trimmed_path], check=True, capture_output=True)
                current_video_path = trimmed_path

        # Phase 3: Semantic Beat Detection, Punch-ins & SFX
        if add_punch_ins or add_sfx:
            update_job_callback(job_id, step="Transcribing & Detecting Semantic Retention Beats", progress=0.6)
            import whisper
            model = whisper.load_model("base")
            result = model.transcribe(current_video_path, word_timestamps=True)
            beats = detect_semantic_beats(result.get("segments", []))

            # Save detected beats for transparency & inspection
            with open(os.path.join(output_dir, "semantic_beats.json"), "w", encoding="utf-8") as bf:
                json.dump(beats, bf, indent=2)

            punch_in_times: List[Tuple[float, float]] = [
                (b["timestamp"], b["timestamp"] + b["duration"]) for b in beats
            ]
            sfx_times: List[float] = [b["timestamp"] for b in beats if b.get("sfx", "none") != "none"]

            if punch_in_times or sfx_times:
                update_job_callback(job_id, step=f"Injecting {len(punch_in_times)} Semantic Punch-ins & {len(sfx_times)} SFX", progress=0.8)

                cmd = ["ffmpeg", "-y", "-i", current_video_path]
                filter_complex = ""

                if add_punch_ins and punch_in_times:
                    between_clauses = " + ".join([f"between(t,{start:.2f},{end:.2f})" for start, end in punch_in_times])
                    filter_complex += f"[0:v]split=2[base][z];[z]crop=iw*0.85:ih*0.85:(iw-iw*0.85)/2:(ih-ih*0.85)/2,scale=iw:ih[zoomed];[base][zoomed]overlay=enable='{between_clauses}'[vout];"
                else:
                    filter_complex += "[0:v]null[vout];"

                if add_sfx and sfx_times:
                    swoosh_path = "assets/sfx/swoosh.wav"
                    if os.path.exists(swoosh_path):
                        cmd.extend(["-i", swoosh_path])
                        adelays = []
                        for idx, t in enumerate(sfx_times):
                            delay_ms = int(t * 1000)
                            filter_complex += f"[1:a]adelay={delay_ms}|{delay_ms}[sfx{idx}];"
                            adelays.append(f"[sfx{idx}]")
                        amix_inputs = "".join(adelays)
                        filter_complex += f"[0:a]{amix_inputs}amix=inputs={len(sfx_times)+1}:duration=first:dropout_transition=2,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
                    else:
                        filter_complex += "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
                else:
                    filter_complex += "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]"

                final_magic_path = os.path.join(output_dir, "magic_master.mp4")
                cmd.extend(["-filter_complex", filter_complex, "-map", "[vout]", "-map", "[aout]", *enc_args, "-c:a", "aac", final_magic_path])
                subprocess.run(cmd, check=True, capture_output=True)
                current_video_path = final_magic_path

        shutil.copy(current_video_path, final_out_path)
        update_job_callback(job_id, step="Finished Editing", progress=1.0, result=final_out_path)

    except Exception as e:
        import traceback
        traceback.print_exc()
        logging.error(f"Director Error: {e}")
        update_job_callback(job_id, step="Failed", progress=1.0, error=str(e))
