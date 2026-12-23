from server.core.security import DATA_DIR
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
import os
import traceback
import logging

from server.core.queue import create_job, submit_to_queue, update_job, manager, _JOBS, stop_job
from server.core.videofx_client import VideoFXClient
from server.core import videofx_login

router = APIRouter()

class VideoFXRequest(BaseModel):
    prompt: str
    style: str = ""
    aspect_ratio: str = "16:9"

def run_videofx_task(job_id: str, req: VideoFXRequest):
    def frame_callback(b64_str: str):
        # Broadcast the screenshot to the frontend
        manager.broadcast(job_id, {"type": "browser_frame", "data": b64_str})
        
    try:
        update_job(job_id, status="running", step="Initializing Browser...")
        manager.broadcast(job_id, {"type": "log", "data": "Initializing browser automation..."})
        
        # Ensure outputs folder exists
        os.makedirs("videofx_outputs", exist_ok=True)
        output_path = os.path.join("videofx_outputs", f"{job_id}.mp4")
        
        profile_path = _profile_path()
        client = VideoFXClient(profile_path)
        
        prompt = req.prompt.strip()
        if req.style.strip():
            prompt = f"{prompt.rstrip('.')}. Visual style: {req.style.strip()}."
        
        job = _JOBS.get(job_id)
        stop_event = job["stop_event"] if job else None
        
        client.generate_video(prompt, output_path, on_frame_callback=frame_callback, stop_event=stop_event,
                              aspect_ratio=req.aspect_ratio,
                              on_log=lambda message: manager.broadcast(job_id, {"type": "log", "data": message}))
        
        if os.path.exists(output_path):
            update_job(job_id, status="completed", result=output_path, progress=1.0)
            manager.broadcast(job_id, {"type": "log", "data": "Video generated and downloaded successfully!"})
        else:
            raise FileNotFoundError("Video generation finished but file was not found.")
            
    except Exception as e:
        traceback.print_exc()
        logging.error(f"VideoFX task failed: {e}")
        update_job(job_id, status="failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}"})

@router.post("/generate")
def start_videofx(req: VideoFXRequest):
    job_id = create_job("videofx")
    submit_to_queue(run_videofx_task, job_id, req)
    return {"job_id": job_id, "message": "VideoFX generation queued."}

@router.delete("/job/{job_id}")
def stop_videofx_job(job_id: str):
    stop_job(job_id)
    return {"message": "Job cancellation requested."}

def _profile_path() -> str:
    return str(DATA_DIR / "videofx_profile")


def _session_view(session, after: int = -1) -> dict:
    if session is None:
        return {"state": "closed", "error": "", "signed_in": False, "url": "", "frame_no": 0, "frame": None}
    return {
        "state": session.state, "error": session.error, "signed_in": session.signed_in, "url": session.url,
        "frame_no": session.frame_no,
        "frame": session.frame if session.frame and session.frame_no != after else None,
        "width": videofx_login.VIEW_W, "height": videofx_login.VIEW_H,
    }


class LoginInput(BaseModel):
    events: list[dict]


@router.get("/login/status")
def login_status():
    """Is a Google account saved for VideoFX, and is the sign-in browser open right now."""
    session = videofx_login.current()
    saved = videofx_login.saved_status(_profile_path())
    if session and session.alive:
        saved["signed_in"] = saved["signed_in"] or session.signed_in
    return {**saved, "browser_open": bool(session and session.alive)}


@router.post("/login")
@router.post("/login/start")
def start_login():
    """Open the sign-in browser on the server; the page shows it and passes clicks and typing to it."""
    return _session_view(videofx_login.start(_profile_path()))


@router.get("/login/frame")
def login_frame(after: int = -1):
    return _session_view(videofx_login.current(), after)


@router.post("/login/input")
def login_input(req: LoginInput):
    session = videofx_login.current()
    if not session or not session.alive:
        raise HTTPException(409, "The sign-in browser is closed. Press Connect Google Account again.")
    session.send(req.events)
    return {"ok": True}


@router.post("/login/stop")
def stop_login():
    session = videofx_login.current()
    if session and session.alive:
        session.stop()
        session._thread.join(timeout=20)
    return login_status()


@router.post("/logout")
def logout_google():
    try:
        videofx_login.sign_out(_profile_path())
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return login_status()


@router.websocket("/ws/{job_id}")
async def videofx_websocket_endpoint(websocket: WebSocket, job_id: str):
    await manager.connect(websocket, job_id)
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, job_id)
