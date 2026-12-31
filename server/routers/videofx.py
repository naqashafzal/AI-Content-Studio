from server.core.security import DATA_DIR
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel
import base64
import glob
import json
import logging
import os
import subprocess
import time
import traceback
from typing import Optional

from server.core.queue import create_job, submit_to_queue, update_job, get_job, manager, _JOBS, stop_job
from server.core.videofx_client import VideoFXClient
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


class VideoFXRequest(BaseModel):
    prompt: str
    style: Optional[str] = "Cinematic"
    aspect_ratio: Optional[str] = "16:9"
    engine: Optional[str] = "local_gpu"
    camera_motion: Optional[str] = "push_in"
    duration: Optional[int] = 5


def _render_cinema_motion_clip(
    img_path: str,
    output_path: str,
    aspect_ratio: str,
    camera_motion: str,
    duration: int,
) -> None:
    if "9:16" in aspect_ratio:
        target_w, target_h = 1080, 1920
    elif "1:1" in aspect_ratio:
        target_w, target_h = 1080, 1080
    else:
        target_w, target_h = 1920, 1080

    dur = max(3, min(10, int(duration or 5)))
    frames = dur * 24
    scale_w, scale_h = int(target_w * 1.18), int(target_h * 1.18)

    if camera_motion == "pull_out":
        zp = f"zoompan=z='if(lte(on,1),1.14,max(1.00,zoom-0.0012))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    elif camera_motion == "pan_left":
        zp = f"zoompan=z='1.12':x='max(0,(iw-iw/zoom)*(1-on/{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    elif camera_motion == "pan_right":
        zp = f"zoompan=z='1.12':x='min(iw-iw/zoom,(iw-iw/zoom)*(on/{frames}))':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"
    else:  # push_in
        zp = f"zoompan=z='min(zoom+0.0013,1.14)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={target_w}x{target_h}:fps=24"

    vf = (
        f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase,"
        f"crop={scale_w}:{scale_h},"
        f"{zp},"
        f"eq=contrast=1.06:saturation=1.08,vignette=PI/5"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", img_path,
            "-vf", vf, "-t", str(dur), "-r", "30", "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            output_path,
        ],
        check=True,
        capture_output=True,
    )


def _save_clip_meta(job_id: str, output_path: str, req: VideoFXRequest) -> None:
    meta_path = os.path.join("videofx_outputs", f"{job_id}.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "id": job_id,
                "video_path": output_path.replace("\\", "/"),
                "prompt": req.prompt,
                "style": req.style or "Cinematic",
                "aspect_ratio": req.aspect_ratio or "16:9",
                "engine": req.engine or "local_gpu",
                "camera_motion": req.camera_motion or "push_in",
                "duration": req.duration or 5,
                "created_at": time.time(),
            },
            f,
            indent=2,
        )


def run_videofx_task(job_id: str, req: VideoFXRequest):
    def frame_callback(b64_str: str):
        manager.broadcast(job_id, {"type": "browser_frame", "data": b64_str})

    try:
        os.makedirs("videofx_outputs", exist_ok=True)
        output_path = os.path.join("videofx_outputs", f"{job_id}.mp4")
        engine = (req.engine or "local_gpu").strip().lower()
        style = req.style or "Cinematic"
        aspect_ratio = req.aspect_ratio or "16:9"

        job = _JOBS.get(job_id)
        stop_event = job["stop_event"] if job else None

        if engine == "local_gpu":
            update_job(job_id, status="running", step="Generating 1080p Cinema Keyframe (Local GPU)...", progress=0.2)
            manager.broadcast(job_id, {"type": "log", "data": f"Starting Local GPU Cinema ($0) — {style} · {aspect_ratio} · {req.camera_motion}"})

            from server.core.local_image import generate_local_storyboard_image

            styled_prompt = f"{req.prompt.strip().rstrip('.')}, {STYLE_CINEMA_MAP.get(style, STYLE_CINEMA_MAP['Cinematic'])}"
            keyframe_path = os.path.join("videofx_outputs", f"{job_id}_keyframe.png")
            manager.broadcast(job_id, {"type": "log", "data": "Synthesizing photorealistic keyframe on local GPU (DreamShaper-8)..."})
            generate_local_storyboard_image(
                prompt=styled_prompt,
                output_path=keyframe_path,
                aspect_ratio=aspect_ratio,
                visual_style=style,
                seed=int(time.time()) % 100000,
            )

            if stop_event and stop_event.is_set():
                raise InterruptedError("Generation cancelled by user.")

            # Stream the freshly generated keyframe to the live Cinema Viewport
            try:
                with open(keyframe_path, "rb") as kf:
                    frame_callback(base64.b64encode(kf.read()).decode("utf-8"))
            except Exception:
                pass

            update_job(job_id, status="running", step="Rendering Smooth Cinema Camera Motion...", progress=0.65)
            manager.broadcast(job_id, {"type": "log", "data": f"Animating {req.duration or 5}s cinema motion ({req.camera_motion}) at 30fps..."})
            _render_cinema_motion_clip(
                keyframe_path,
                output_path,
                aspect_ratio=aspect_ratio,
                camera_motion=req.camera_motion or "push_in",
                duration=req.duration or 5,
            )

        elif engine == "wavespeed":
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

        else:  # google_videofx
            update_job(job_id, status="running", step="Initializing Google VideoFX Browser...", progress=0.2)
            manager.broadcast(job_id, {"type": "log", "data": "Launching Google VideoFX browser automation..."})
            profile_path = str(DATA_DIR / "videofx_profile")
            client = VideoFXClient(profile_path)
            styled_prompt = f"{req.prompt.strip()} ({style} style, {aspect_ratio} framing)"
            manager.broadcast(job_id, {"type": "log", "data": f"Injecting prompt: {styled_prompt}"})
            client.generate_video(styled_prompt, output_path, on_frame_callback=frame_callback, stop_event=stop_event)

        if os.path.exists(output_path):
            _save_clip_meta(job_id, output_path, req)
            rel_path = output_path.replace("\\", "/")
            update_job(job_id, status="completed", result=rel_path, progress=1.0, step="Completed")
            manager.broadcast(job_id, {"type": "log", "data": "Cinema clip rendered and saved successfully!"})
            manager.broadcast(job_id, {"type": "status", "data": {"status": "completed", "result": rel_path}})
        else:
            raise FileNotFoundError("Video generation finished but output file was not found.")

    except Exception as e:
        traceback.print_exc()
        logging.error(f"VideoFX task failed: {e}")
        update_job(job_id, status="failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}"})
        manager.broadcast(job_id, {"type": "status", "data": {"status": "failed", "error": str(e)}})


@router.post("/generate")
def start_videofx(req: VideoFXRequest):
    job_id = create_job(f"videofx:{req.prompt[:40]}")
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
        meta_file = os.path.join("videofx_outputs", f"{clip_id}.json")
        meta = {}
        if os.path.exists(meta_file):
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}
        clips.append(
            {
                "id": clip_id,
                "video_path": mp4.replace("\\", "/"),
                "prompt": meta.get("prompt") or f"VideoFX Clip {clip_id[:8]}",
                "style": meta.get("style", "Cinematic"),
                "aspect_ratio": meta.get("aspect_ratio", "16:9"),
                "engine": meta.get("engine", "local_gpu"),
                "camera_motion": meta.get("camera_motion", "push_in"),
                "duration": meta.get("duration", 5),
                "created_at": meta.get("created_at") or os.path.getmtime(mp4),
            }
        )
    clips.sort(key=lambda c: c["created_at"], reverse=True)
    return {"clips": clips[:20]}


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
    return {"message": "Login browser opened. Please check your screen."}


@router.websocket("/ws/{job_id}")
async def videofx_websocket_endpoint(websocket: WebSocket, job_id: str):
    await manager.connect(websocket, job_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, job_id)
