import os
import traceback
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

from server.core.queue import create_job, submit_to_queue, update_job, get_job, manager, current_job_id
from server.core.director_engine import run_director_pipeline
from server.core.orchestrator import AutonomousStudioOrchestrator
from server.core.agent_system import TrendDiscoveryAgent

router = APIRouter()

class DirectorRequest(BaseModel):
    url: str
    remove_silence: bool = True
    add_punch_ins: bool = True
    add_sfx: bool = True

class AutonomousPlanRequest(BaseModel):
    topic: str
    duration_sec: int = 45
    style: str = "Cinematic Documentary"
    region: str = "Global"
    auto_approve: bool = False

class RenderPlanRequest(BaseModel):
    job_id: str
    scenes: Optional[List[Dict[str, Any]]] = None

def run_director_task(job_id: str, req: DirectorRequest):
    current_job_id.set(job_id)
    def update_callback(j_id, step, progress, result=None, error=None):
        status = "processing"
        if error: status = "failed"
        elif progress >= 1.0: status = "completed"
        update_job(j_id, status=status, progress=progress, step=step, result=result, error=error)
        manager.broadcast(j_id, {"type": "log", "data": step, "message": step, "progress": progress})

    try:
        run_director_pipeline(
            req.url, 
            job_id, 
            update_callback,
            remove_silence=req.remove_silence,
            add_punch_ins=req.add_punch_ins,
            add_sfx=req.add_sfx
        )
    except Exception as e:
        traceback.print_exc()
        update_job(job_id, status="failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}", "message": f"Error: {str(e)}", "progress": 1.0})

def run_autonomous_orchestrator_task(job_id: str, req: AutonomousPlanRequest):
    current_job_id.set(job_id)
    try:
        orchestrator = AutonomousStudioOrchestrator(job_id=job_id)
        result = orchestrator.produce_content_pipeline(
            topic=req.topic,
            duration_sec=req.duration_sec,
            style=req.style,
            region=req.region,
            auto_approve=req.auto_approve
        )
        manager.broadcast(job_id, {"type": "plan_ready", "data": result})
        if req.auto_approve:
            orchestrator.render_approved_storyboard()
    except Exception as e:
        traceback.print_exc()
        update_job(job_id, status="failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}", "message": f"Error: {str(e)}", "progress": 1.0})

def run_render_plan_task(job_id: str, scenes: Optional[List[Dict[str, Any]]] = None):
    """The approved storyboard becomes a finished video (10-25 minutes with the free picture services)."""
    current_job_id.set(job_id)
    try:
        update_job(job_id, status="running", step="Starting the video", progress=0.01)
        orchestrator = AutonomousStudioOrchestrator(job_id=job_id)
        orchestrator.render_approved_storyboard(scenes_override=scenes)
    except Exception as e:
        traceback.print_exc()
        cancelled = (get_job(job_id) or {}).get("status") == "cancelled"
        update_job(job_id, status="cancelled" if cancelled else "failed", error=str(e))
        manager.broadcast(job_id, {"type": "log", "data": f"Error: {str(e)}", "message": f"Error: {str(e)}", "progress": 1.0})

class RegenerateSceneRequest(BaseModel):
    job_id: str
    scene_number: int
    instruction: str = "Make it more visually cinematic and punchy"

class UpdateScenesRequest(BaseModel):
    job_id: str
    scenes: List[Dict[str, Any]]

@router.post("/process")
def start_director(req: DirectorRequest):
    job_id = create_job(f"director_{req.url[:20]}")
    submit_to_queue(run_director_task, job_id, req)
    return {"job_id": job_id, "message": "Director job queued successfully."}

@router.post("/autonomous-plan")
def start_autonomous_planning(req: AutonomousPlanRequest):
    job_id = create_job(f"plan_{req.topic[:60]}", job_type="plan")
    # Writing the storyboard is quick text work: it starts at once, beside videos that are being made.
    # With auto_approve the same task also makes the video, so it takes a normal place in the queue.
    submit_to_queue(run_autonomous_orchestrator_task, job_id, req, _light=not req.auto_approve)
    return {"job_id": job_id, "message": "Autonomous creative planning queued successfully."}

@router.post("/render-plan")
def render_approved_plan(req: RenderPlanRequest):
    """Makes the approved storyboard into a finished video."""
    job = get_job(req.job_id)
    if not job or job.get("job_type") != "plan":
        raise HTTPException(status_code=404, detail="Storyboard not found. It may have been deleted.")
    update_job(req.job_id, step="Waiting to start", progress=0.0)   # not the "ready, 100%" of the video before
    submit_to_queue(run_render_plan_task, req.job_id, req.scenes)
    return {"job_id": req.job_id, "message": "The video is being made."}

@router.get("/plan/{job_id}")
def get_storyboard_plan(job_id: str):
    """Everything the Director page needs to show a storyboard again after the page was closed:
    the plan (None while it is still being written), where the job stands, and the finished video."""
    job = get_job(job_id)
    if not job or job.get("job_type") != "plan":
        raise HTTPException(status_code=404, detail="Storyboard not found for job")
    plan = AutonomousStudioOrchestrator.load_storyboard(job_id)
    result = job.get("result") or ""
    video = result if result.endswith(".mp4") else ((plan or {}).get("video_path") or "")
    if video and not os.path.exists(video):
        video = ""
    topic = job.get("topic") or ""
    from server.core.library import pictures_note
    return {"job_id": job_id, "plan": plan or None, "status": job.get("status"), "step": job.get("step"),
            "progress": job.get("progress") or 0, "error": job.get("error") or "", "video_path": video,
            "note": pictures_note(os.path.dirname(video), "director") if video else "",
            "topic": (plan or {}).get("topic") or (topic[5:] if topic.startswith("plan_") else topic),
            "logs": (job.get("logs") or [])[-40:]}

@router.post("/regenerate-scene")
def regenerate_scene_endpoint(req: RegenerateSceneRequest):
    """Regenerates a single scene in the storyboard according to user instruction."""
    try:
        updated_plan = AutonomousStudioOrchestrator.regenerate_single_scene(
            job_id=req.job_id,
            scene_number=req.scene_number,
            instruction=req.instruction
        )
        return {"status": "success", "plan": updated_plan}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/update-scenes")
def update_scenes_endpoint(req: UpdateScenesRequest):
    """Saves updated scenes (locks, narration, descriptions) to the storyboard."""
    try:
        updated_plan = AutonomousStudioOrchestrator.update_storyboard_scenes(
            job_id=req.job_id,
            updated_scenes=req.scenes
        )
        return {"status": "success", "plan": updated_plan}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/trends")
def get_trend_opportunities(niche: str = Query("technology"), region: str = Query("Global"), count: int = Query(4)):
    """Discovers high-velocity topic opportunities using the Trend Discovery Agent."""
    agent = TrendDiscoveryAgent()
    opportunities = agent.discover_opportunities(niche=niche, region=region, count=count)
    return {"opportunities": [o.model_dump() for o in opportunities]}
