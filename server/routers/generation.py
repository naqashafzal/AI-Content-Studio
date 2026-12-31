from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import threading
import traceback
import os
import json
import glob

from server.core.queue import (
    create_job, update_job, get_job, stop_job, add_log,
    current_job_id, _JOBS, manager, submit_to_queue, list_jobs
)
from server.core.model_gateway import gateway
from config import load_config, save_config
import pipeline
from agents import TrendAgent, WriterAgent, DirectorAgent, AgentOrchestrator

router = APIRouter()

class JobUI:
    def __init__(self, job_id: str):
        self.job_id = job_id
        
    def log_to_agent_console(self, msg):
        print(f"[{self.job_id}] {msg}")
        add_log(self.job_id, msg)
        
    def update_agent_node(self, name, status, state):
        pass

class GenerationRequest(BaseModel):
    topic: str
    style: str = "Cinematic Documentary"
    voice: Optional[str] = "Kore"
    aspect_ratio: Optional[str] = "16:9"
    bg_mode: Optional[str] = "AI Video"
    bg_music: Optional[bool] = True
    fact_check: Optional[bool] = False
    auto_captions: Optional[bool] = True
    omnichannel: Optional[bool] = False
    start_point: Optional[str] = "Deep Research"
    content_style: Optional[str] = "Podcast"
    image_count: Optional[int] = 8
    video_count: Optional[int] = 1
    generate_thumbnail: Optional[bool] = False
    generate_seo: Optional[bool] = False
    generate_timestamps: Optional[bool] = False
    generate_snippets: Optional[bool] = False
    script_length: Optional[str] = "Medium (~5 minutes)"
    audio_engine: Optional[str] = "Gemini API"
    video_engine: Optional[str] = "WaveSpeed AI"
    description: Optional[str] = ""      # facts, audience, call to action (source of truth for the AI)
    custom_script: Optional[str] = ""    # when set, research and script writing are skipped
    music_track: Optional[str] = ""      # file name inside assets/music
    music_volume: Optional[float] = -18  # dB applied to the music under the voice
    website_urls: Optional[str] = ""     # Website Recording: one address per line
    media_files: Optional[List[str]] = []  # My Images & Clips: file names inside assets/media, in order
    illustration_style: Optional[str] = ""   # AI Illustrations: art direction shared by every picture
    seconds_per_picture: Optional[float] = 6 # AI Illustrations: how often the picture changes
    info_cards: Optional[bool] = True        # AI Illustrations: infographic cards (emoji, headline, number)
    palette: Optional[str] = ""              # AI Illustrations: "bg top, bg bottom, accent" hex colours
    kids_safe: Optional[bool] = False        # AI Illustrations: strict picture check for children's videos
    speech_rate: Optional[str] = ""          # Edge TTS speed, e.g. "-15%" (slower) or "+10%"
    storyboard: Optional[dict] = None        # Script Director result: scenes, spoken lines, characters
    compact_captions: Optional[bool] = False # smaller subtitles for full-screen story pictures
    end_sign: Optional[str] = ""             # 3D / 2D cartoon: closing words shown at the end of a film ("The End")

# What the video maker is doing, in words a person can read, and how much of the whole job each step is
# (making the pictures and the final video take most of the time).
STEP_WORDS = {
    "Deep Research": ("Researching the topic", 4),
    "Fact Check Research": ("Checking the facts", 2),
    "Revise Research": ("Improving the research", 2),
    "Podcast Script": ("Writing the script", 5),
    "Generate Thumbnail": ("Making the thumbnail", 1),
    "Analyze Tone": ("Reading the script", 1),
    "Audio (TTS)": ("Recording the voice", 5),
    "Generate Timed Images": ("Timing the words for the captions", 5),
    "Video Generation": ("Making the pictures and the animation", 50),
    "Add Background Music": ("Adding the music", 3),
    "Create Final Video": ("Joining everything and adding the captions", 17),
    "Generate SEO Metadata": ("Writing the title and description", 2),
    "Generate Timestamps": ("Writing the chapter times", 2),
    "Generate Snippets": ("Finishing", 1),
}


def describe_progress(step_index, status_label, val):
    """(readable step, share of the whole job done) for a pipeline status update.
    The pipeline itself reports a step number, a status icon and how far that one step is."""
    steps = pipeline.PIPELINE_STEPS
    if not isinstance(step_index, int) or not 0 <= step_index < len(steps):
        return str(status_label or ""), None
    words, _ = STEP_WORDS.get(steps[step_index], (steps[step_index], 1))
    weights = [STEP_WORDS.get(name, (name, 1))[1] for name in steps]
    try:
        part = max(0.0, min(1.0, float(val)))
    except (TypeError, ValueError):
        part = 0.0
    done = (sum(weights[:step_index]) + weights[step_index] * part) / sum(weights)
    return words, round(min(0.98, done), 3)   # 100% is only said when the video file exists


def run_pipeline_task(job_id: str, req: GenerationRequest):
    current_job_id.set(job_id)
    update_job(job_id, status="running")
    
    config = load_config()
    config["CONTENT_STYLE"] = req.content_style
    config["VISUAL_STYLE"] = req.style
    if req.voice: 
        config["VOICE_NAME"] = req.voice
        config["SPEAKER1"] = req.voice
    if req.audio_engine:
        config["AUDIO_ENGINE"] = req.audio_engine
    if req.video_engine:
        config["VIDEO_ENGINE"] = req.video_engine
    if req.aspect_ratio: config["VIDEO_ASPECT_RATIO"] = req.aspect_ratio
    if req.bg_mode: config["BG_MODE"] = req.bg_mode
    config["ADD_MUSIC"] = req.bg_music
    config["FACT_CHECK_ENABLED"] = req.fact_check
    config["CAPTION_ENABLED"] = req.auto_captions
    config["OMNICHANNEL"] = req.omnichannel
    config["IMAGE_COUNT"] = req.image_count
    config["VIDEO_CLIP_COUNT"] = req.video_count
    config["GENERATE_THUMBNAIL"] = req.generate_thumbnail
    config["GENERATE_SEO"] = req.generate_seo
    config["GENERATE_TIMESTAMPS"] = req.generate_timestamps
    config["GENERATE_SNIPPETS"] = req.generate_snippets
    if req.script_length: config["SCRIPT_LENGTH"] = req.script_length
    config["JOB_ID"] = job_id
    config["VIDEO_DESCRIPTION"] = (req.description or "").strip()[:8000]
    config["CUSTOM_SCRIPT"] = (req.custom_script or "").strip()[:60000]
    config["MUSIC_TRACK"] = req.music_track or ""
    config["MUSIC_VOLUME_DB"] = max(-40.0, min(0.0, float(req.music_volume if req.music_volume is not None else -18)))
    config["ADD_MUSIC"] = bool(req.bg_music and req.music_track)
    config["WEBSITE_URLS"] = (req.website_urls or "")[:2000]
    config["MEDIA_FILES"] = [os.path.basename(n) for n in (req.media_files or [])][:60]
    if req.illustration_style:
        config["ILLUSTRATION_STYLE"] = req.illustration_style.strip()[:600]
    config["SECONDS_PER_PICTURE"] = max(3.0, min(20.0, float(req.seconds_per_picture or 6)))
    config["INFO_CARDS"] = bool(req.info_cards)
    config["KIDS_SAFE"] = bool(req.kids_safe)
    if req.speech_rate:
        config["EDGE_RATE"] = req.speech_rate
    if req.palette:
        config["ILLUSTRATION_PALETTE"] = [c.strip() for c in req.palette.split(",") if c.strip()][:3]
    if isinstance(req.storyboard, dict) and req.storyboard.get("scenes"):
        config["STORYBOARD"] = req.storyboard
    config["COMPACT_CAPTIONS"] = bool(req.compact_captions)
    config["CARTOON_END_SIGN"] = (req.end_sign or "").strip()[:40]
    
    job = _JOBS[job_id]
    stop_event = job["stop_event"]
    
    def update_progress(step_index, status_label, val):
        step, overall = describe_progress(step_index, status_label, val)
        update_job(job_id, step=step, progress=overall)
        
    try:
        p = pipeline.Pipeline(config, stop_event, update_progress)
        final_vid = p.run(req.topic, start_point=req.start_point)
        
        if stop_event.is_set():
            update_job(job_id, status="cancelled")
        elif final_vid and os.path.exists(final_vid):
            update_job(job_id, status="completed", result=final_vid.replace("\\", "/"), progress=1.0)
        else:
            update_job(job_id, status="failed", error="Video file output was not produced. Please check your API keys or FFmpeg setup.", progress=1.0)
            
    except Exception as e:
        traceback.print_exc()
        update_job(job_id, status="failed", error=str(e))

@router.post("/quick")
def start_quick_generation(req: GenerationRequest):
    job_id = create_job(req.topic)
    submit_to_queue(run_pipeline_task, job_id, req)
    return {"job_id": job_id, "message": "Generation queued successfully."}

@router.websocket("/ws/{job_id}")
async def websocket_endpoint(websocket: WebSocket, job_id: str):
    await manager.connect(websocket, job_id)
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, job_id)

@router.get("/viral-topics")
def get_viral_topics():
    config = load_config()
    topic_logger_ui = JobUI("topic_discovery")
    trend_agent = TrendAgent(config, topic_logger_ui, "TrendAgent")
    topics = trend_agent.find_viral_topics()
    return {"topics": topics}

@router.get("/status/{job_id}")
def get_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@router.post("/cancel/{job_id}")
def cancel_job(job_id: str):
    stop_job(job_id)
    return {"message": f"Cancellation requested for {job_id}"}

@router.get("/settings")
def get_app_settings():
    return load_config(masked=True)

@router.post("/settings")
def update_app_settings(new_config: Dict[str, Any]):
    current = load_config()
    current.update(new_config)
    save_config(current)
    gateway.refresh_config()
    return {"message": "Settings saved successfully."}

@router.get("/history")
def get_generation_history():
    workspace_dir = "workspace"
    projects = []

    if os.path.exists(workspace_dir):
        for folder in os.listdir(workspace_dir):
            folder_path = os.path.join(workspace_dir, folder)
            if not os.path.isdir(folder_path) or folder == "tools_output":
                continue

            if folder.startswith("clipper_"):
                project_type = "clipper"
            elif folder.startswith("director_") or folder.startswith("plan_"):
                project_type = "director"
            else:
                project_type = "podcast"

            videos = []
            scripts = []
            created_at = os.path.getctime(folder_path)

            if project_type == "podcast":
                for candidate in ("final_podcast.mp4", "final_podcast_video.mp4", "master_render.mp4"):
                    vid = os.path.join(folder_path, candidate)
                    if os.path.exists(vid):
                        videos.append({"title": "Full Podcast", "path": vid.replace("\\", "/")})
                        break
                script = os.path.join(folder_path, "podcast_script.txt")
                if os.path.exists(script):
                    scripts.append(script.replace("\\", "/"))
            elif project_type == "director":
                for candidate in ("master_render.mp4", "final_director.mp4", "edited_output.mp4"):
                    vid = os.path.join(folder_path, candidate)
                    if os.path.exists(vid):
                        videos.append({"title": "Director Cut", "path": vid.replace("\\", "/")})
                script = os.path.join(folder_path, "storyboard.json")
                if os.path.exists(script):
                    scripts.append(script.replace("\\", "/"))
            else:
                clip_files = glob.glob(os.path.join(folder_path, "Final_*.mp4"))
                for cf in clip_files:
                    basename = os.path.basename(cf)
                    title = basename.replace("Final_", "").replace(".mp4", "").replace("_", " ")
                    videos.append({"title": title, "path": cf.replace("\\", "/")})

            if videos or scripts:
                projects.append({
                    "id": folder,
                    "type": project_type,
                    "created_at": created_at,
                    "videos": videos,
                    "scripts": scripts
                })

    outputs_dir = "outputs"
    if os.path.exists(outputs_dir):
        for folder in os.listdir(outputs_dir):
            folder_path = os.path.join(outputs_dir, folder)
            if not os.path.isdir(folder_path):
                continue

            created_at = os.path.getctime(folder_path)
            videos = []
            scripts = []

            if folder.startswith("explainer_"):
                project_type = "movie explainer"
                final_vid = os.path.join(folder_path, "final_explainer.mp4")
                if os.path.exists(final_vid):
                    videos.append({"title": "Full Explainer Video", "path": final_vid.replace("\\", "/")})
                script_file = os.path.join(folder_path, "script.json")
                if os.path.exists(script_file):
                    scripts.append(script_file.replace("\\", "/"))
            elif folder.startswith("director_"):
                project_type = "director"
                for mp4 in glob.glob(os.path.join(folder_path, "*.mp4")):
                    videos.append({"title": os.path.basename(mp4), "path": mp4.replace("\\", "/")})
            else:
                continue

            if videos or scripts:
                projects.append({
                    "id": folder,
                    "type": project_type,
                    "created_at": created_at,
                    "videos": videos,
                    "scripts": scripts
                })

    projects.sort(key=lambda x: x["created_at"], reverse=True)
    return projects

@router.get("/stats")
def get_dashboard_stats():
    """Returns real telemetry for the Command Center dashboard."""
    projects = get_generation_history()
    jobs = list_jobs(limit=100)
    cfg = load_config()

    total_videos = sum(len(p.get("videos", [])) for p in projects)
    completed_jobs = [j for j in jobs if j.get("status") == "completed"]
    active_jobs = [j for j in jobs if j.get("status") in ("running", "processing", "queued")]

    # Calculate approximate render hours based on completed jobs & videos
    render_hours = round((total_videos * 3.5 + len(completed_jobs) * 2.0) / 60.0, 1)

    configured_keys = sum(
        1 for k in ("GEMINI_API_KEY", "WAVESPEED_API_KEY", "PIXABAY_API_KEY", "NEWS_API_KEY")
        if cfg.get(k)
    )

    recent_items = []
    for p in projects[:6]:
        vids = p.get("videos", [])
        first_vid = vids[0]["path"] if vids else None
        recent_items.append({
            "id": p["id"],
            "title": p["id"].replace("clipper_", "").replace("explainer_", "").replace("director_", "").replace("_", " ").title(),
            "type": p["type"],
            "created_at": p["created_at"],
            "video_count": len(vids),
            "video_path": first_vid
        })

    return {
        "total_generated": total_videos or len(completed_jobs),
        "total_projects": len(projects),
        "render_hours": render_hours,
        "active_jobs": len(active_jobs),
        "completed_jobs": len(completed_jobs),
        "configured_providers": configured_keys,
        "recent_projects": recent_items,
        "recent_jobs": jobs[:6]
    }

@router.delete("/history/{project_id}")
def delete_project(project_id: str):
    import shutil
    clean_id = os.path.basename(project_id.strip())
    if clean_id != project_id or ".." in project_id or "/" in project_id or "\\" in project_id:
        raise HTTPException(status_code=400, detail="Invalid project ID format.")

    if clean_id.startswith("explainer_"):
        base_dir = os.path.abspath("outputs")
    else:
        base_dir = os.path.abspath("workspace")

    folder_path = os.path.abspath(os.path.join(base_dir, clean_id))
    if not folder_path.startswith(base_dir):
        raise HTTPException(status_code=403, detail="Access denied.")
        
    if os.path.exists(folder_path) and os.path.isdir(folder_path):
        shutil.rmtree(folder_path)
        return {"message": "Project deleted."}
    raise HTTPException(status_code=404, detail="Project not found")

@router.get("/media")
def serve_media_file(path: str = Query(...)):
    from server.core.security import media_path
    return FileResponse(media_path(path), headers={"X-Content-Type-Options": "nosniff"})


# ---------------------------------------------------------------------------
# Background music library (assets/music)
# ---------------------------------------------------------------------------
@router.get("/music")
def list_music():
    os.makedirs(pipeline.MUSIC_DIR, exist_ok=True)
    tracks = []
    for name in sorted(os.listdir(pipeline.MUSIC_DIR), key=str.lower):
        path = os.path.join(pipeline.MUSIC_DIR, name)
        if os.path.isfile(path) and os.path.splitext(name)[1].lower() in pipeline.MUSIC_EXTENSIONS:
            tracks.append({"name": name, "path": path.replace("\\", "/"), "size": os.path.getsize(path),
                           "builtin": "(built-in)" in name})
    return {"tracks": tracks}


@router.post("/music/upload")
def upload_music(file: UploadFile = File(...)):
    import re as _re
    from server.core.security import copy_upload
    original = os.path.basename(file.filename or "")
    stem, ext = os.path.splitext(original)
    if ext.lower() not in pipeline.MUSIC_EXTENSIONS:
        raise HTTPException(400, "Please upload an MP3, WAV, M4A, AAC or OGG file.")
    stem = _re.sub(r"[^A-Za-z0-9 _.-]", "", stem).strip()[:80] or "track"
    os.makedirs(pipeline.MUSIC_DIR, exist_ok=True)
    name, n = f"{stem}{ext.lower()}", 2
    while os.path.exists(os.path.join(pipeline.MUSIC_DIR, name)):
        name, n = f"{stem} ({n}){ext.lower()}", n + 1
    copy_upload(file.file, os.path.join(pipeline.MUSIC_DIR, name))
    return {"name": name, "message": "Music uploaded"}


@router.delete("/music/{name}")
def delete_music(name: str):
    path = pipeline.resolve_music_track(name)
    if not path:
        raise HTTPException(404, "Track not found")
    if "(built-in)" in os.path.basename(path):
        raise HTTPException(400, "Built-in tracks cannot be deleted")
    os.remove(path)
    return {"message": "Deleted"}


# ---------------------------------------------------------------------------
# "My Images & Clips" media library (assets/media)
# ---------------------------------------------------------------------------
def _library_folder(library: str):
    """'media' = My Images & Clips (pictures + clips); 'stock' = the stock clip library (clips only)."""
    from server.core.visuals import MEDIA_DIR, STOCK_CLIPS_DIR, IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
    if library == "stock":
        return STOCK_CLIPS_DIR, VIDEO_EXTENSIONS
    if library in ("", "media"):
        return MEDIA_DIR, IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
    raise HTTPException(400, "Unknown library")


@router.get("/media-library")
def list_media_library(library: str = "media"):
    from server.core.visuals import VIDEO_EXTENSIONS
    folder, allowed = _library_folder(library)
    os.makedirs(folder, exist_ok=True)
    items = []
    for name in sorted(os.listdir(folder), key=lambda n: os.path.getmtime(os.path.join(folder, n)), reverse=True):
        path = os.path.join(folder, name)
        ext = os.path.splitext(name)[1].lower()
        if os.path.isfile(path) and ext in allowed:
            items.append({"name": name, "path": path.replace("\\", "/"), "size": os.path.getsize(path),
                          "kind": "video" if ext in VIDEO_EXTENSIONS else "image"})
    return {"items": items}


@router.post("/media-library/upload")
def upload_media_library(file: UploadFile = File(...), library: str = "media"):
    import re as _re
    from server.core.security import copy_upload
    folder, allowed = _library_folder(library)
    stem, ext = os.path.splitext(os.path.basename(file.filename or ""))
    ext = ext.lower()
    if ext not in allowed:
        if library == "stock":
            raise HTTPException(400, "Please upload a video clip (MP4, MOV, WEBM).")
        raise HTTPException(400, "Please upload a picture (PNG, JPG, WEBP) or a video (MP4, MOV, WEBM).")
    stem = _re.sub(r"[^A-Za-z0-9 _.-]", "", stem).strip()[:80] or "media"
    os.makedirs(folder, exist_ok=True)
    name, n = f"{stem}{ext}", 2
    while os.path.exists(os.path.join(folder, name)):
        name, n = f"{stem} ({n}){ext}", n + 1
    copy_upload(file.file, os.path.join(folder, name))
    return {"name": name, "message": "Uploaded"}


@router.delete("/media-library/{name}")
def delete_media_library(name: str, library: str = "media"):
    from server.core.visuals import resolve_media
    found = resolve_media(name, _library_folder(library)[0])
    if not found:
        raise HTTPException(404, "File not found")
    os.remove(found[1])
    return {"message": "Deleted"}
