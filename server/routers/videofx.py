from server.core.security import DATA_DIR
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File
from pydantic import BaseModel
import base64
import glob
import json
import logging
import os
import shutil
import subprocess
import time
import traceback
import uuid
from typing import Any, Dict, List, Optional

from server.core.queue import create_job, submit_to_queue, update_job, get_job, manager, _JOBS, stop_job
from server.core.videofx_client import VideoFXClient, GOOGLE_FLOW_URL
from server.core.model_gateway import gateway
from server.core.local_audio import synthesize_free_tts
from config import load_config

router = APIRouter()

STYLE_CINEMA_MAP = {
    "Cinematic": "cinematic film still, ARRI Alexa 35mm anamorphic lens, dramatic lighting, photorealistic, 8k",
    "Cyberpunk": "cyberpunk neon metropolis, rain-slicked reflections, volumetric cyan and magenta fog, 35mm film still, 8k",
    "3D Render": "Pixar Unreal Engine 5 cinematic 3D render, volumetric studio lighting, ray-traced reflections, 8k",
    "Anime": "Makoto Shinkai anime film still, luminous atmospheric sky, intricate painterly detail, crisp cel shading",
    "Photorealistic": "ultra-photorealistic 8k editorial cinematography, natural lens bokeh, raw film texture",
    "Watercolor": "fine-art cinematic watercolor illustration, expressive brushwork, luminous atmospheric washes",
    "Claymation": "Laika studio stop-motion claymation film still, handcrafted miniature textures, warm theatrical lighting",
}

COLOR_GRADE_FILTERS = {
    "natural": "eq=contrast=1.06:saturation=1.08,vignette=PI/5",
    "teal_orange": "colorbalance=rs=-0.06:gs=0.02:bs=0.08:rh=0.08:gh=0.02:bh=-0.06,eq=contrast=1.10:saturation=1.14,vignette=PI/4",
    "noir": "hue=s=0,eq=contrast=1.22:brightness=-0.03,vignette=PI/3.5",
    "golden_hour": "colorbalance=rs=0.08:gs=0.03:bs=-0.05:rm=0.06:bm=-0.04,eq=contrast=1.06:saturation=1.12,vignette=PI/5",
    "cyberpunk": "colorbalance=bs=0.10:rs=0.05:gs=-0.03,eq=contrast=1.14:saturation=1.28,vignette=PI/4",
}

ALLOWED_TRANSITIONS = {"fade", "wipeleft", "smoothup", "circleopen", "fadewhite"}


class VideoFXRequest(BaseModel):
    prompt: str = ""
    style: Optional[str] = "Cinematic"
    aspect_ratio: Optional[str] = "16:9"
    engine: Optional[str] = "local_gpu"
    camera_motion: Optional[str] = "push_in"
    duration: Optional[int] = 5
    shot_count: Optional[int] = 1
    custom_shots: Optional[List[str]] = None
    transition: Optional[str] = "fade"
    color_grade: Optional[str] = "natural"
    film_grain: Optional[bool] = False
    letterbox: Optional[bool] = False
    title_overlay: Optional[str] = ""
    add_music: Optional[bool] = True
    # Voiceover narration (works across Text, Image, Video AI Edit & Google Flow!)
    voiceover_text: Optional[str] = ""
    voice: Optional[str] = "andrew"
    voice_style: Optional[str] = "Cinematic"
    auto_captions: Optional[bool] = False
    # Image -> Cinema
    reference_image: Optional[str] = None
    # Video -> AI Edit
    reference_video: Optional[str] = None
    edit_instruction: Optional[str] = ""
    speed: Optional[float] = 1.0
    mute_original: Optional[bool] = False


class EnhancePromptRequest(BaseModel):
    prompt: str
    style: Optional[str] = "Cinematic"


class PlanShotsRequest(BaseModel):
    prompt: str
    style: Optional[str] = "Cinematic"
    shot_count: Optional[int] = 3


class WriteVoiceoverRequest(BaseModel):
    prompt: str
    style: Optional[str] = "Cinematic"
    duration: Optional[int] = 6


def _probe_duration(media_path: str) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", media_path,
            ],
            text=True,
            timeout=15,
        ).strip()
        return max(0.5, float(out))
    except Exception:
        return 5.0


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "")
        .replace('"', "")
        .replace("%", "\\%")
        .strip()[:48]
    )


def _render_cinema_motion_clip(
    img_path: str,
    output_path: str,
    aspect_ratio: str,
    camera_motion: str,
    duration: float,
    color_grade: str = "natural",
    film_grain: bool = False,
    letterbox: bool = False,
    title_overlay: str = "",
) -> None:
    if "9:16" in aspect_ratio:
        target_w, target_h = 1080, 1920
    elif "1:1" in aspect_ratio:
        target_w, target_h = 1080, 1080
    else:
        target_w, target_h = 1920, 1080

    dur = max(2.5, min(30.0, float(duration or 5.0)))
    frames = max(60, int(round(dur * 24)))
    scale_w, scale_h = int(target_w * 1.18), int(target_h * 1.18)

    if camera_motion == "pull_out":
        zp = f"zoompan=z='if(lte(on,1),1.14,max(1.00,zoom-0.0012))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    elif camera_motion == "pan_left":
        zp = f"zoompan=z='1.12':x='max(0,(iw-iw/zoom)*(1-on/{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    elif camera_motion == "pan_right":
        zp = f"zoompan=z='1.12':x='min(iw-iw/zoom,(iw-iw/zoom)*(on/{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    else:
        zp = f"zoompan=z='min(zoom+0.0013,1.14)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"

    grade = COLOR_GRADE_FILTERS.get((color_grade or "natural").lower(), COLOR_GRADE_FILTERS["natural"])
    filters = [
        f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase",
        f"crop={scale_w}:{scale_h}",
        zp,
        grade,
    ]
    if film_grain:
        filters.append("noise=alls=7:allf=t+u")
    if letterbox and target_w > target_h:
        bar_h = int(target_h * 0.11)
        filters.append(f"drawbox=x=0:y=0:w=iw:h={bar_h}:color=black:t=fill")
        filters.append(f"drawbox=x=0:y=ih-{bar_h}:w=iw:h={bar_h}:color=black:t=fill")
    if title_overlay and title_overlay.strip():
        safe_title = _escape_drawtext(title_overlay.upper())
        font_size = 56 if target_w >= 1920 else 44
        filters.append(
            f"drawtext=text='{safe_title}':fontcolor=white@0.92:fontsize={font_size}:"
            f"x=(w-text_w)/2:y=h*0.80:shadowcolor=black@0.75:shadowx=2:shadowy=3:"
            f"enable='between(t,0.35,3.2)'"
        )

    vf = ",".join(filters)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", img_path,
            "-vf", vf, "-t", f"{dur:.2f}", "-r", "30", "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            output_path,
        ],
        check=True,
        capture_output=True,
    )


def _mux_voiceover_and_music(
    video_path: str,
    voiceover_wav: Optional[str],
    add_music: bool,
    keep_original_audio: bool = False,
) -> None:
    """Masters optional Studio Neural HD voiceover + optional ducked cinema score onto video_path."""
    music_path = os.path.join("assets", "background_music.mp3")
    has_music = bool(add_music and os.path.exists(music_path))
    has_vo = bool(voiceover_wav and os.path.exists(voiceover_wav))

    if not has_vo and not has_music:
        return

    vid_dur = _probe_duration(video_path)
    fade_out_start = max(0.5, vid_dur - 1.2)
    tmp_out = video_path.replace(".mp4", "_audio_mux.mp4")

    try:
        if has_vo and has_music:
            # Voiceover loud & clear + ducked ambient score underneath
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", video_path,
                    "-i", voiceover_wav,
                    "-i", music_path,
                    "-filter_complex",
                    (
                        f"[1:a]volume=1.05[vo];"
                        f"[2:a]afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=1.1,volume=0.16[bg];"
                        f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=1,loudnorm=I=-14:TP=-1.5[aout]"
                    ),
                    "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", tmp_out,
                ],
                check=True,
                capture_output=True,
            )
        elif has_vo:
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", video_path,
                    "-i", voiceover_wav,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", tmp_out,
                ],
                check=True,
                capture_output=True,
            )
        else:
            # Music only
            if keep_original_audio:
                # Blend original video audio + background score if original has audio stream
                probe = subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", video_path],
                    capture_output=True,
                    text=True,
                )
                if probe.stdout.strip():
                    subprocess.run(
                        [
                            "ffmpeg", "-y",
                            "-i", video_path,
                            "-i", music_path,
                            "-filter_complex",
                            (
                                f"[0:a]volume=0.9[orig];"
                                f"[1:a]afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=1.1,volume=0.22[bg];"
                                f"[orig][bg]amix=inputs=2:duration=first:dropout_transition=1,loudnorm=I=-15:TP=-1.5[aout]"
                            ),
                            "-map", "0:v:0", "-map", "[aout]",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                            "-shortest", tmp_out,
                        ],
                        check=True,
                        capture_output=True,
                    )
                else:
                    keep_original_audio = False

            if not keep_original_audio:
                subprocess.run(
                    [
                        "ffmpeg", "-y",
                        "-i", video_path,
                        "-i", music_path,
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=1.1,volume=0.35,loudnorm=I=-16:TP=-1.5",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", tmp_out,
                    ],
                    check=True,
                    capture_output=True,
                )

        if os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 1000:
            os.replace(tmp_out, video_path)
    except Exception as e:
        logging.warning(f"Audio mastering skipped: {e}")
        if os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except OSError:
                pass


def _parse_ai_video_edit_plan(instruction: str, src_dur: float, req: VideoFXRequest) -> Dict[str, Any]:
    """Translates natural-language AI video edit instructions into structured FFmpeg parameters."""
    plan: Dict[str, Any] = {
        "trim_start": 0.0,
        "trim_end": min(src_dur, 60.0),
        "speed": max(0.5, min(2.0, float(req.speed or 1.0))),
        "color_grade": req.color_grade or "natural",
        "film_grain": bool(req.film_grain),
        "letterbox": bool(req.letterbox),
        "title_overlay": req.title_overlay or "",
        "mute_original": bool(req.mute_original),
        "summary": "Applied cinema grade & mastering",
    }
    if not (instruction or "").strip():
        return plan
    try:
        raw = gateway.generate(
            prompt=(
                f"You are a pro DaVinci Resolve AI Video Editor. Parse this edit request for a {src_dur:.1f}s source video "
                f"into JSON parameters. Only override fields explicitly requested.\n"
                f"User Request: {instruction}\n"
                f"Allowed color_grade values: natural, teal_orange, noir, golden_hour, cyberpunk.\n"
                f"Allowed speed range: 0.5 to 2.0 (0.75 = slow motion, 1.35 = fast energy).\n"
                f'Return ONLY valid JSON: {{"trim_start": 0.0, "trim_end": {min(src_dur, 15.0):.1f}, '
                f'"speed": 1.0, "color_grade": "{plan["color_grade"]}", "film_grain": {str(plan["film_grain"]).lower()}, '
                f'"letterbox": {str(plan["letterbox"]).lower()}, "title_overlay": "{plan["title_overlay"]}", '
                f'"mute_original": {str(plan["mute_original"]).lower()}, "summary": "brief 1-line edit summary"}}'
            ),
            task="timeline",
            json_mode=True,
        )
        parsed = json.loads(raw)
        t0 = max(0.0, min(src_dur - 1.0, float(parsed.get("trim_start", 0.0))))
        t1 = max(t0 + 1.0, min(src_dur, float(parsed.get("trim_end", src_dur))))
        spd = max(0.5, min(2.0, float(parsed.get("speed", plan["speed"]))))
        cg = str(parsed.get("color_grade", plan["color_grade"])).lower()
        if cg not in COLOR_GRADE_FILTERS:
            cg = plan["color_grade"]
        plan.update(
            {
                "trim_start": t0,
                "trim_end": t1,
                "speed": spd,
                "color_grade": cg,
                "film_grain": bool(parsed.get("film_grain", plan["film_grain"])),
                "letterbox": bool(parsed.get("letterbox", plan["letterbox"])),
                "title_overlay": str(parsed.get("title_overlay") or plan["title_overlay"]).strip(),
                "mute_original": bool(parsed.get("mute_original", plan["mute_original"])),
                "summary": str(parsed.get("summary") or plan["summary"]),
            }
        )
    except Exception as e:
        logging.debug(f"AI video edit plan fallback: {e}")
    return plan


def _apply_video_ai_edit(
    src_video: str,
    output_path: str,
    aspect_ratio: str,
    plan: Dict[str, Any],
) -> None:
    if "9:16" in aspect_ratio:
        target_w, target_h = 1080, 1920
    elif "1:1" in aspect_ratio:
        target_w, target_h = 1080, 1080
    else:
        target_w, target_h = 1920, 1080

    t0 = float(plan.get("trim_start", 0.0))
    t1 = float(plan.get("trim_end", 10.0))
    spd = max(0.5, min(2.0, float(plan.get("speed", 1.0))))
    grade = COLOR_GRADE_FILTERS.get(plan.get("color_grade", "natural"), COLOR_GRADE_FILTERS["natural"])

    v_filters = [
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase",
        f"crop={target_w}:{target_h}",
        grade,
    ]
    if abs(spd - 1.0) > 0.02:
        v_filters.append(f"setpts={1.0/spd:.4f}*PTS")
    if plan.get("film_grain"):
        v_filters.append("noise=alls=7:allf=t+u")
    if plan.get("letterbox") and target_w > target_h:
        bar_h = int(target_h * 0.11)
        v_filters.append(f"drawbox=x=0:y=0:w=iw:h={bar_h}:color=black:t=fill")
        v_filters.append(f"drawbox=x=0:y=ih-{bar_h}:w=iw:h={bar_h}:color=black:t=fill")
    title = str(plan.get("title_overlay") or "").strip()
    if title:
        safe_title = _escape_drawtext(title.upper())
        font_size = 56 if target_w >= 1920 else 44
        v_filters.append(
            f"drawtext=text='{safe_title}':fontcolor=white@0.92:fontsize={font_size}:"
            f"x=(w-text_w)/2:y=h*0.80:shadowcolor=black@0.75:shadowx=2:shadowy=3:"
            f"enable='between(t,0.35,3.2)'"
        )

    cmd = ["ffmpeg", "-y", "-ss", f"{t0:.2f}", "-to", f"{t1:.2f}", "-i", src_video, "-vf", ",".join(v_filters)]
    if plan.get("mute_original"):
        cmd.append("-an")
    else:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", src_video],
            capture_output=True,
            text=True,
        )
        if probe.stdout.strip():
            if abs(spd - 1.0) > 0.02:
                cmd.extend(["-af", f"atempo={spd:.3f}"])
            cmd.extend(["-c:a", "aac", "-b:a", "192k"])
        else:
            cmd.append("-an")

    cmd.extend(["-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", output_path])
    subprocess.run(cmd, check=True, capture_output=True)


def _plan_sequence_shots(prompt: str, style: str, shot_count: int) -> List[str]:
    if shot_count <= 1:
        return [prompt]
    arc_hint = (
        "Shot 1: epic wide establishing, Shot 2: atmospheric world-building, Shot 3: dynamic tracking subject, "
        "Shot 4: dramatic tension/action, Shot 5: striking macro close-up detail, Shot 6: unforgettable final hero resolve"
        if shot_count >= 6
        else "Shot 1: establishing wide, Shot 2: dynamic medium action, Shot 3: dramatic close-up detail"
    )
    try:
        raw = gateway.generate(
            prompt=(
                f"Break this cinema concept into exactly {shot_count} visually cohesive, sequential film shots "
                f"({arc_hint}).\n"
                f"Concept: {prompt}\nStyle: {style}\n"
                f'Return ONLY valid JSON: {{"shots": ["shot 1 visual prompt", ...]}} with exactly {shot_count} items.'
            ),
            task="creative",
            json_mode=True,
        )
        data = json.loads(raw)
        shots = [str(s).strip() for s in (data.get("shots") or []) if str(s).strip()]
        if len(shots) >= shot_count:
            return shots[:shot_count]
    except Exception as e:
        logging.debug(f"Sequence shot planner fallback: {e}")
    defaults = [
        f"Epic wide establishing cinema shot: {prompt}",
        f"Atmospheric aerial sweeping shot: {prompt}",
        f"Dynamic medium tracking shot: {prompt}",
        f"High-tension dramatic angle: {prompt}",
        f"Striking macro close-up detail shot: {prompt}",
        f"Unforgettable wide hero finale shot: {prompt}",
    ]
    return defaults[:shot_count]


def _save_clip_meta(job_id: str, output_path: str, req: VideoFXRequest, thumb_path: Optional[str] = None, mode_tag: str = "Text") -> None:
    meta_path = os.path.join("videofx_outputs", f"{job_id}.json")
    actual_dur = round(_probe_duration(output_path), 1)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "id": job_id,
                "video_path": output_path.replace("\\", "/"),
                "thumbnail_path": thumb_path.replace("\\", "/") if thumb_path and os.path.exists(thumb_path) else None,
                "prompt": req.prompt or req.edit_instruction or f"{mode_tag} Cinema Clip",
                "style": req.style or "Cinematic",
                "aspect_ratio": req.aspect_ratio or "16:9",
                "engine": req.engine or "local_gpu",
                "camera_motion": req.camera_motion or "push_in",
                "color_grade": req.color_grade or "natural",
                "transition": req.transition or "fade",
                "film_grain": bool(req.film_grain),
                "letterbox": bool(req.letterbox),
                "duration": actual_dur,
                "shot_count": req.shot_count or 1,
                "add_music": bool(req.add_music),
                "has_voiceover": bool((req.voiceover_text or "").strip()),
                "mode_tag": mode_tag,
                "created_at": time.time(),
            },
            f,
            indent=2,
        )


def run_videofx_task(job_id: str, req: VideoFXRequest):
    def frame_callback(b64_str: str):
        manager.broadcast(job_id, {"type": "browser_frame", "data": b64_str})

    vo_wav: Optional[str] = None
    try:
        os.makedirs("videofx_outputs", exist_ok=True)
        output_path = os.path.join("videofx_outputs", f"{job_id}.mp4")
        thumb_path = os.path.join("videofx_outputs", f"{job_id}_keyframe.png")
        engine = (req.engine or "local_gpu").strip().lower()
        style = req.style or "Cinematic"
        aspect_ratio = req.aspect_ratio or "16:9"
        color_grade = req.color_grade or "natural"
        transition = req.transition if req.transition in ALLOWED_TRANSITIONS else "fade"
        total_dur = max(3.0, min(45.0, float(req.duration or 5)))
        mode_tag = "Text"

        job = _JOBS.get(job_id)
        stop_event = job["stop_event"] if job else None

        # Optional Voiceover Synthesis FIRST so visuals auto-fit the narration length!
        vo_text = (req.voiceover_text or "").strip()
        if vo_text:
            vo_wav = os.path.join("videofx_outputs", f"{job_id}_vo.wav")
            manager.broadcast(job_id, {"type": "log", "data": f"🎙️ Synthesizing Studio Neural HD voiceover ({req.voice or 'andrew'} · {req.voice_style or style})..."})
            ok_vo = synthesize_free_tts(vo_text, vo_wav, voice=req.voice or "andrew", style=req.voice_style or style)
            if ok_vo and os.path.exists(vo_wav):
                vo_dur = _probe_duration(vo_wav)
                total_dur = max(total_dur, round(vo_dur + 0.6, 2))
                manager.broadcast(job_id, {"type": "log", "data": f"✅ Voiceover ready ({vo_dur:.1f}s) — synced video duration to {total_dur:.1f}s."})
            else:
                vo_wav = None

        # MODE 1: Video -> AI Edit
        if req.reference_video:
            mode_tag = "AI Edit"
            src_path = os.path.abspath(req.reference_video)
            allowed_root = os.path.abspath("videofx_outputs")
            if not src_path.startswith(allowed_root) or not os.path.exists(src_path):
                raise FileNotFoundError("Uploaded video not found. Please upload again.")

            src_dur = _probe_duration(src_path)
            update_job(job_id, status="running", step="AI Director Planning Video Edit...", progress=0.25)
            manager.broadcast(job_id, {"type": "log", "data": f"🎬 AI Video Editor analyzing {src_dur:.1f}s source video..."})
            plan = _parse_ai_video_edit_plan(req.edit_instruction or "", src_dur, req)
            manager.broadcast(
                job_id,
                {"type": "log", "data": f"Edit Plan: {plan['summary']} (trim {plan['trim_start']:.1f}s–{plan['trim_end']:.1f}s · {plan['speed']}x · {plan['color_grade']} LUT)"},
            )

            # Extract preview frame
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", f"{plan['trim_start']:.2f}", "-i", src_path, "-frames:v", "1", thumb_path],
                    check=True,
                    capture_output=True,
                )
                with open(thumb_path, "rb") as kf:
                    frame_callback(base64.b64encode(kf.read()).decode("utf-8"))
            except Exception:
                pass

            update_job(job_id, status="running", step="Rendering AI Edited Video...", progress=0.6)
            _apply_video_ai_edit(src_path, output_path, aspect_ratio=aspect_ratio, plan=plan)
            _mux_voiceover_and_music(
                output_path,
                voiceover_wav=vo_wav,
                add_music=bool(req.add_music),
                keep_original_audio=not bool(plan.get("mute_original") or vo_wav),
            )

        # MODE 2: Image -> Cinema (Img2Vid + Optional Voiceover!)
        elif req.reference_image:
            mode_tag = "Img2Vid"
            ref_path = os.path.abspath(req.reference_image)
            allowed_root = os.path.abspath("videofx_outputs")
            if not ref_path.startswith(allowed_root) or not os.path.exists(ref_path):
                raise FileNotFoundError("Uploaded reference image not found. Please upload again.")
            update_job(job_id, status="running", step="Animating Uploaded Image...", progress=0.35)
            manager.broadcast(job_id, {"type": "log", "data": f"🖼️ Image-to-Cinema: Animating frame ({total_dur:.1f}s · {color_grade} LUT · {req.camera_motion})..."})
            shutil.copyfile(ref_path, thumb_path)
            try:
                with open(thumb_path, "rb") as kf:
                    frame_callback(base64.b64encode(kf.read()).decode("utf-8"))
            except Exception:
                pass

            _render_cinema_motion_clip(
                thumb_path,
                output_path,
                aspect_ratio=aspect_ratio,
                camera_motion=req.camera_motion or "push_in",
                duration=total_dur,
                color_grade=color_grade,
                film_grain=bool(req.film_grain),
                letterbox=bool(req.letterbox),
                title_overlay=req.title_overlay or "",
            )
            if vo_wav or req.add_music:
                manager.broadcast(job_id, {"type": "log", "data": "Mastering voiceover & cinema score (-14 LUFS)..."})
                _mux_voiceover_and_music(output_path, voiceover_wav=vo_wav, add_music=bool(req.add_music))

        # MODE 3A: Text -> Local GPU Cinema ($0)
        elif engine == "local_gpu":
            req_shots = int(req.shot_count or 1)
            shot_count = 6 if req_shots >= 6 else (3 if req_shots >= 3 else 1)
            mode_tag = f"{shot_count}-Shot" if shot_count > 1 else "Cinema"
            mode_label = f"{shot_count}-Shot Trailer" if shot_count >= 6 else (f"{shot_count}-Shot Sequence" if shot_count > 1 else "Single Cinema Shot")
            update_job(job_id, status="running", step=f"Planning {mode_label}...", progress=0.15)
            manager.broadcast(
                job_id,
                {"type": "log", "data": f"Starting Local GPU Cinema ($0) — {mode_label} · {style} · {color_grade} LUT · {aspect_ratio}"},
            )

            from server.core.local_image import generate_local_storyboard_image

            if shot_count > 1 and req.custom_shots and len([s for s in req.custom_shots if s.strip()]) >= shot_count:
                shot_prompts = [s.strip() for s in req.custom_shots if s.strip()][:shot_count]
                manager.broadcast(job_id, {"type": "log", "data": f"Using your custom edited {shot_count}-shot storyboard prompts."})
            else:
                shot_prompts = _plan_sequence_shots(req.prompt, style, shot_count)

            style_suffix = STYLE_CINEMA_MAP.get(style, STYLE_CINEMA_MAP["Cinematic"])
            motions = [req.camera_motion or "push_in", "pan_right", "pull_out", "pan_left", "push_in", "pull_out"]
            xfade_dur = 0.45
            if shot_count == 1:
                per_shot_dur = round(total_dur, 2)
            else:
                # Account for xfade overlap so final stitched reel hits exact target duration
                per_shot_dur = max(3.0, round((total_dur + xfade_dur * (shot_count - 1)) / shot_count, 2))
            shot_clips: List[str] = []
            base_seed = int(time.time()) % 100000

            for idx, sp in enumerate(shot_prompts):
                if stop_event and stop_event.is_set():
                    raise InterruptedError("Generation cancelled by user.")

                kf_path = thumb_path if idx == 0 else os.path.join("videofx_outputs", f"{job_id}_shot_{idx+1}.png")
                clip_path = output_path if shot_count == 1 else os.path.join("videofx_outputs", f"{job_id}_shot_{idx+1}.mp4")

                manager.broadcast(job_id, {"type": "log", "data": f"Shot {idx+1}/{shot_count}: Synthesizing 1080p keyframe on RTX GPU..."})
                generate_local_storyboard_image(
                    prompt=f"{sp.strip().rstrip('.')}, {style_suffix}",
                    output_path=kf_path,
                    aspect_ratio=aspect_ratio,
                    visual_style=style,
                    seed=base_seed + idx * 31,
                )

                try:
                    with open(kf_path, "rb") as kf:
                        frame_callback(base64.b64encode(kf.read()).decode("utf-8"))
                except Exception:
                    pass

                motion = motions[idx % len(motions)]
                manager.broadcast(
                    job_id,
                    {"type": "log", "data": f"Shot {idx+1}/{shot_count}: Animating {per_shot_dur:.1f}s ({motion} · {color_grade}) at 30fps..."},
                )
                _render_cinema_motion_clip(
                    kf_path,
                    clip_path,
                    aspect_ratio=aspect_ratio,
                    camera_motion=motion,
                    duration=per_shot_dur,
                    color_grade=color_grade,
                    film_grain=bool(req.film_grain),
                    letterbox=bool(req.letterbox),
                    title_overlay=(req.title_overlay or "") if idx == 0 else "",
                )
                shot_clips.append(clip_path)
                update_job(job_id, status="running", step=f"Rendered Shot {idx+1}/{shot_count}", progress=0.2 + 0.6 * ((idx + 1) / shot_count))

            if len(shot_clips) > 1:
                manager.broadcast(job_id, {"type": "log", "data": f"Stitching {len(shot_clips)} shots with '{transition}' cinema transitions..."})
                ff_inputs: List[str] = []
                for sc in shot_clips:
                    ff_inputs.extend(["-i", sc])
                # Dynamically chain xfade filters for any number of shots (3, 6, etc.)
                fc_parts: List[str] = []
                prev_label = "[0:v]"
                for i in range(1, len(shot_clips)):
                    offset = max(0.5, round(i * (per_shot_dur - xfade_dur), 2))
                    out_label = "[vout]" if i == len(shot_clips) - 1 else f"[v0{i}]"
                    fc_parts.append(f"{prev_label}[{i}:v]xfade=transition={transition}:duration={xfade_dur}:offset={offset:.2f}{out_label}")
                    prev_label = out_label
                subprocess.run(
                    [
                        "ffmpeg", "-y", *ff_inputs,
                        "-filter_complex", ";".join(fc_parts), "-map", "[vout]",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                        output_path,
                    ],
                    check=True,
                    capture_output=True,
                )
                for sc in shot_clips:
                    if os.path.exists(sc) and sc != output_path:
                        try:
                            os.remove(sc)
                        except OSError:
                            pass

            if vo_wav or req.add_music:
                manager.broadcast(job_id, {"type": "log", "data": "Mastering voiceover & cinema score..."})
                _mux_voiceover_and_music(output_path, voiceover_wav=vo_wav, add_music=bool(req.add_music))

        # MODE 3B: WaveSpeed AI Cloud
        elif engine == "wavespeed":
            mode_tag = "WaveSpeed"
            cfg = load_config()
            ws_key = cfg.get("WAVESPEED_API_KEY") or cfg.get("WAVESPEED_AI_KEY")
            if not ws_key:
                raise RuntimeError("WaveSpeed API key is not configured in Settings. Switch to Local GPU Cinema ($0) or add a key in /settings.")
            update_job(job_id, status="running", step="Submitting to WaveSpeed AI Cloud...", progress=0.3)
            manager.broadcast(job_id, {"type": "log", "data": f"Calling WaveSpeed AI video model ({style} · {aspect_ratio})..."})
            from api_clients import WaveSpeedClient
            ws_client = WaveSpeedClient(ws_key)
            full_prompt = f"{req.prompt.strip()}, {style} style, {aspect_ratio} aspect ratio"
            ws_client.text_to_video(cfg.get("WAVESPEED_VIDEO_MODEL", "wavespeed-ai/wan-2.1/t2v-480p"), full_prompt, output_path, aspect_ratio)
            if vo_wav or req.add_music:
                _mux_voiceover_and_music(output_path, voiceover_wav=vo_wav, add_music=bool(req.add_music))

        # MODE 3C: Google Flow (VideoFX) Browser Automation
        else:
            mode_tag = "Google Flow"
            update_job(job_id, status="running", step="Launching Google Flow (VideoFX)...", progress=0.2)
            manager.broadcast(job_id, {"type": "log", "data": f"Launching Google Flow ({GOOGLE_FLOW_URL}) browser automation..."})
            profile_path = str(DATA_DIR / "videofx_profile")
            client = VideoFXClient(profile_path)
            styled_prompt = f"{req.prompt.strip()} ({style} style, {aspect_ratio} framing)"
            manager.broadcast(job_id, {"type": "log", "data": f"Injecting prompt into Google Flow: {styled_prompt}"})
            client.generate_video(styled_prompt, output_path, on_frame_callback=frame_callback, stop_event=stop_event)
            if os.path.exists(output_path):
                try:
                    subprocess.run(["ffmpeg", "-y", "-ss", "0.5", "-i", output_path, "-frames:v", "1", thumb_path], check=True, capture_output=True)
                except Exception:
                    pass
                if vo_wav or req.add_music:
                    _mux_voiceover_and_music(output_path, voiceover_wav=vo_wav, add_music=bool(req.add_music), keep_original_audio=not bool(vo_wav))

        if os.path.exists(output_path):
            # Optional Global-Template Auto-Captions burn-in (uses Main Settings caption template!)
            if req.auto_captions:
                caption_audio_src = vo_wav if (vo_wav and os.path.exists(vo_wav)) else output_path
                try:
                    from server.core.caption_engine import generate_and_burn_captions
                    manager.broadcast(job_id, {"type": "log", "data": "📝 Burning subtitles using your Global Caption Template..."})
                    burned = generate_and_burn_captions(
                        output_path,
                        caption_audio_src,
                        aspect_ratio=aspect_ratio,
                    )
                    if burned:
                        manager.broadcast(job_id, {"type": "log", "data": "✅ Subtitles burned in using Main Settings template."})
                except Exception as cap_err:
                    logging.warning(f"VideoFX auto-captions skipped: {cap_err}")
                    manager.broadcast(job_id, {"type": "log", "data": f"⚠️ Subtitles skipped: {cap_err}"})

            _save_clip_meta(job_id, output_path, req, thumb_path=thumb_path, mode_tag=mode_tag)
            rel_path = output_path.replace("\\", "/")
            update_job(job_id, status="completed", result=rel_path, progress=1.0, step="Completed")
            manager.broadcast(job_id, {"type": "log", "data": "✅ Cinema clip ready! Loaded into Cinema Viewport."})
            manager.broadcast(job_id, {"type": "status", "data": {"status": "completed", "result": rel_path}})
        else:
            raise FileNotFoundError("Video generation finished but output file was not found.")

    except Exception as e:
        traceback.print_exc()
        logging.error(f"VideoFX task failed: {e}")
        update_job(job_id, status="failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}"})
        manager.broadcast(job_id, {"type": "status", "data": {"status": "failed", "error": str(e)}})
    finally:
        if vo_wav and os.path.exists(vo_wav):
            try:
                os.remove(vo_wav)
            except OSError:
                pass


@router.get("/google-status")
def get_google_flow_status():
    profile_path = str(DATA_DIR / "videofx_profile")
    client = VideoFXClient(profile_path)
    return {"connected": client.has_saved_session(), "url": GOOGLE_FLOW_URL}


@router.post("/upload-frame")
async def upload_reference_frame(file: UploadFile = File(...)):
    os.makedirs("videofx_outputs/uploads", exist_ok=True)
    ext = os.path.splitext(file.filename or "frame.png")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=400, detail="Unsupported image format. Upload PNG, JPG, or WEBP.")
    fname = f"ref_{uuid.uuid4().hex[:10]}{ext}"
    dest = os.path.join("videofx_outputs", "uploads", fname)
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image too large (max 15 MB).")
    with open(dest, "wb") as f:
        f.write(content)
    return {"reference_image": dest.replace("\\", "/")}


@router.post("/upload-video")
async def upload_reference_video(file: UploadFile = File(...)):
    os.makedirs("videofx_outputs/uploads", exist_ok=True)
    ext = os.path.splitext(file.filename or "clip.mp4")[1].lower()
    if ext not in (".mp4", ".mov", ".webm", ".mkv"):
        raise HTTPException(status_code=400, detail="Unsupported video format. Upload MP4, MOV, WEBM, or MKV.")
    uid = uuid.uuid4().hex[:10]
    dest = os.path.join("videofx_outputs", "uploads", f"vid_{uid}{ext}")
    content = await file.read()
    if len(content) > 150 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Video too large (max 150 MB).")
    with open(dest, "wb") as f:
        f.write(content)
    dur = round(_probe_duration(dest), 1)
    thumb = os.path.join("videofx_outputs", "uploads", f"vid_{uid}_thumb.png")
    try:
        subprocess.run(["ffmpeg", "-y", "-ss", "0.2", "-i", dest, "-frames:v", "1", thumb], check=True, capture_output=True)
    except Exception:
        thumb = ""
    return {
        "reference_video": dest.replace("\\", "/"),
        "duration": dur,
        "thumbnail_path": thumb.replace("\\", "/") if thumb and os.path.exists(thumb) else None,
    }


@router.post("/write-voiceover")
def write_videofx_voiceover(req: WriteVoiceoverRequest):
    raw_prompt = (req.prompt or "").strip()
    if not raw_prompt:
        raise HTTPException(status_code=400, detail="Provide a scene prompt or edit topic first.")
    words = max(12, min(35, int((req.duration or 6) * 2.5)))
    try:
        vo = gateway.generate(
            prompt=(
                f"Write a punchy, cinematic spoken voiceover narration (~{words} words, 1 to 2 sentences) "
                f"matching this visual scene in '{req.style}' tone. Output ONLY the exact spoken words — "
                f"no quotes, no stage directions, no speaker labels.\n\nScene: {raw_prompt}"
            ),
            task="creative",
        ).strip().strip('"').strip("'")
        return {"voiceover_text": vo}
    except Exception as e:
        logging.warning(f"Voiceover writer fallback: {e}")
        return {"voiceover_text": f"Every frame tells a story. Welcome to a new cinematic vision."}


@router.post("/enhance-prompt")
def enhance_videofx_prompt(req: EnhancePromptRequest):
    raw_prompt = (req.prompt or "").strip()
    if not raw_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    try:
        enhanced = gateway.generate(
            prompt=(
                f"Rewrite this short video idea into ONE vivid, concise Hollywood cinematography prompt (30-45 words) "
                f"specifying camera angle/movement, subject action, lighting, lens, and atmosphere for a '{req.style}' visual style. "
                f"Output ONLY the enhanced prompt text with no quotes or preamble.\n\nIdea: {raw_prompt}"
            ),
            task="creative",
        ).strip().strip('"').strip("'")
        return {"enhanced_prompt": enhanced or raw_prompt}
    except Exception as e:
        logging.warning(f"Prompt enhance fallback: {e}")
        return {
            "enhanced_prompt": f"{raw_prompt}, shot on 35mm anamorphic lens, dramatic volumetric rim lighting, slow cinematic camera push-in, rich {req.style} color grade, ultra-detailed"
        }


@router.post("/plan-shots")
def plan_videofx_shots(req: PlanShotsRequest):
    raw_prompt = (req.prompt or "").strip()
    if not raw_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    cnt = 6 if (req.shot_count or 3) >= 6 else 3
    shots = _plan_sequence_shots(raw_prompt, req.style or "Cinematic", cnt)
    return {"shots": shots}


@router.post("/generate")
def start_videofx(req: VideoFXRequest):
    job_id = create_job(f"videofx:{(req.prompt or req.edit_instruction or 'cinema')[:40]}")
    submit_to_queue(run_videofx_task, job_id, req)
    return {"job_id": job_id, "message": "VideoFX generation queued."}


@router.get("/status/{job_id}")
def get_videofx_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="VideoFX job not found")
    return job


@router.get("/clips")
def list_videofx_clips():
    os.makedirs("videofx_outputs", exist_ok=True)
    clips = []
    for mp4 in glob.glob(os.path.join("videofx_outputs", "*.mp4")):
        clip_id = os.path.splitext(os.path.basename(mp4))[0]
        if "_shot_" in clip_id:
            continue
        meta_file = os.path.join("videofx_outputs", f"{clip_id}.json")
        meta = {}
        if os.path.exists(meta_file):
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}
        default_thumb = os.path.join("videofx_outputs", f"{clip_id}_keyframe.png")
        thumb = meta.get("thumbnail_path") or (default_thumb.replace("\\", "/") if os.path.exists(default_thumb) else None)
        clips.append(
            {
                "id": clip_id,
                "video_path": mp4.replace("\\", "/"),
                "thumbnail_path": thumb,
                "prompt": meta.get("prompt") or f"VideoFX Clip {clip_id[:8]}",
                "style": meta.get("style", "Cinematic"),
                "aspect_ratio": meta.get("aspect_ratio", "16:9"),
                "engine": meta.get("engine", "local_gpu"),
                "camera_motion": meta.get("camera_motion", "push_in"),
                "color_grade": meta.get("color_grade", "natural"),
                "duration": meta.get("duration", 5),
                "shot_count": meta.get("shot_count", 1),
                "has_voiceover": bool(meta.get("has_voiceover", False)),
                "mode_tag": meta.get("mode_tag") or ("Img2Vid" if meta.get("is_img2vid") else "Cinema"),
                "created_at": meta.get("created_at") or os.path.getmtime(mp4),
            }
        )
    clips.sort(key=lambda c: c["created_at"], reverse=True)
    return {"clips": clips[:20]}


@router.delete("/clips/{clip_id}")
def delete_videofx_clip(clip_id: str):
    safe_id = os.path.basename(clip_id)
    removed = False
    for pattern in (
        f"{safe_id}.mp4",
        f"{safe_id}.json",
        f"{safe_id}_keyframe.png",
        f"{safe_id}_shot_*.png",
        f"{safe_id}_shot_*.mp4",
    ):
        for path in glob.glob(os.path.join("videofx_outputs", pattern)):
            try:
                os.remove(path)
                removed = True
            except OSError:
                pass
    if not removed:
        raise HTTPException(status_code=404, detail="Clip not found")
    return {"deleted": safe_id}


@router.delete("/job/{job_id}")
def stop_videofx_job(job_id: str):
    stop_job(job_id)
    return {"message": "Job cancellation requested."}


@router.post("/login")
def start_login():
    profile_path = str(DATA_DIR / "videofx_profile")
    client = VideoFXClient(profile_path)

    def safe_login():
        try:
            client.login_if_needed()
        except Exception as e:
            logging.error(f"Failed to open login browser: {e}")
            traceback.print_exc()

    import threading
    threading.Thread(target=safe_login).start()
    return {"message": "Google Flow login browser opened. Please sign in to your Google account."}


@router.websocket("/ws/{job_id}")
async def videofx_websocket_endpoint(websocket: WebSocket, job_id: str):
    await manager.connect(websocket, job_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, job_id)
