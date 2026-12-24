import os
import json
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from server.main import app
from config import load_config, save_config

client = TestClient(app, headers={"X-API-Key": "test-suite-token"})

def test_style_routes_both_singular_and_plural():
    """Verifies that both /api/style and /api/styles work without 404."""
    res_singular = client.get("/api/style")
    res_plural = client.get("/api/styles")
    assert res_singular.status_code == 200
    assert res_plural.status_code == 200
    assert isinstance(res_singular.json(), list)
    assert len(res_singular.json()) >= 1

def test_cancel_routes_both_alias_and_generate():
    """Verifies that both /api/cancel/{job_id} and /api/generate/cancel/{job_id} work."""
    from server.core.queue import create_job, get_job
    j1 = create_job("Cancel Alias Test")
    res1 = client.post(f"/api/cancel/{j1}")
    assert res1.status_code == 200
    assert get_job(j1)["status"] == "cancelled"

    j2 = create_job("Cancel Generate Test")
    res2 = client.post(f"/api/generate/cancel/{j2}")
    assert res2.status_code == 200
    assert get_job(j2)["status"] == "cancelled"

def test_dashboard_stats_endpoint():
    """Verifies /api/generate/stats returns live telemetry for the dashboard."""
    res = client.get("/api/generate/stats")
    assert res.status_code == 200
    data = res.json()
    assert "total_generated" in data
    assert "render_hours" in data
    assert "recent_projects" in data
    assert "configured_providers" in data

def test_wavespeed_key_synchronization(tmp_path):
    """Verifies WAVESPEED_API_KEY and WAVESPEED_AI_KEY are kept in sync."""
    cfg_file = str(tmp_path / "ws_config.json")
    save_config({"WAVESPEED_API_KEY": "ws_live_secret_987654"}, config_path=cfg_file)
    with open(cfg_file, "r", encoding="utf-8") as f:
        saved = json.load(f)
    assert saved["WAVESPEED_API_KEY"] == "ws_live_secret_987654"
    assert saved["WAVESPEED_AI_KEY"] == "ws_live_secret_987654"

def test_publish_and_social_path_traversal_blocked():
    """Verifies /api/publish/youtube and /api/social/export-bundle block paths outside workspace."""
    res1 = client.post("/api/publish/youtube", json={
        "video_path": "config.json",
        "title": "Test",
        "description": "Desc",
        "tags": "tag"
    })
    assert res1.status_code == 403

    res2 = client.post("/api/social/export-bundle", json={
        "video_path": "../secret.mp4",
        "title": "Test"
    })
    assert res2.status_code == 403

def test_explainer_local_file_path_traversal_blocked():
    """Verifies ExplainerEngine blocks copying local files outside workspace."""
    from server.core.explainer_engine import ExplainerEngine
    eng = ExplainerEngine(
        job_id="sec_test",
        url="config.json",
        target_duration="3 minutes",
        on_progress=lambda m, p: None
    )
    if os.path.exists(eng.video_path):
        os.remove(eng.video_path)
    with pytest.raises(PermissionError):
        eng.download_video()

def test_tools_media_workspace_resolution():
    """Verifies media files inside workspace/tools_output can be served via /api/generate/media."""
    os.makedirs("workspace/tools_output", exist_ok=True)
    dummy_file = "workspace/tools_output/test_sample.mp4"
    with open(dummy_file, "w", encoding="utf-8") as f:
        f.write("media ok")
    try:
        res1 = client.get(f"/api/generate/media?path={dummy_file}")
        assert res1.status_code == 200
        # Also verify relative tools_output/test_sample.mp4 resolves safely inside workspace
        res2 = client.get("/api/generate/media?path=tools_output/test_sample.mp4")
        assert res2.status_code == 200
    finally:
        if os.path.exists(dummy_file):
            os.remove(dummy_file)

def _approved_storyboard_job():
    from server.core.queue import create_job, save_stage_checkpoint
    job_id = create_job("plan_Test Storyboard Render", job_type="plan")
    save_stage_checkpoint(job_id, "storyboard", {
        "title": "Quantum Horizons",
        "hook": "Quantum computing is here.",
        "style": "Minimalist Tech",
        "scenes": [
            {"scene_number": 1, "duration_estimate_sec": 3.0, "speaker": "Host",
             "narration": "Welcome to the future of quantum computing.",
             "visual_description": "Futuristic quantum processor core", "camera_framing": "Wide", "locked": True},
            {"scene_number": 2, "duration_estimate_sec": 4.0, "speaker": "Host",
             "narration": "It solves problems that ordinary computers cannot.",
             "visual_description": "Glowing qubits floating in a dark lab", "camera_framing": "Close-up"},
        ]})
    return job_id


def test_storyboard_becomes_a_real_video(tmp_path):
    """Approving a storyboard runs the studio's normal video maker: the narration is spoken, the visual
    notes steer the pictures (and are never read aloud), and the job ends with the finished video."""
    from server.core.queue import get_job, update_job, get_stage_checkpoint
    from server.core.orchestrator import AutonomousStudioOrchestrator

    job_id = _approved_storyboard_job()
    video = tmp_path / "final_podcast_video.mp4"
    seen = {}

    def fake_video_maker(jid, req):
        seen["job"], seen["req"] = jid, req
        video.write_bytes(b"0" * 4096)
        update_job(jid, status="completed", result=str(video), progress=1.0)

    with patch("server.routers.generation.run_pipeline_task", fake_video_maker):
        out_mp4 = AutonomousStudioOrchestrator(job_id=job_id).render_approved_storyboard()

    req = seen["req"]
    assert seen["job"] == job_id and out_mp4 == str(video)
    assert "Welcome to the future of quantum computing." in req.custom_script
    assert "Futuristic" not in req.custom_script and "Scene 1" not in req.custom_script
    assert [sc["visual"] for sc in req.storyboard["scenes"]] == [
        "Futuristic quantum processor core (Wide shot)", "Glowing qubits floating in a dark lab (Close-up shot)"]
    assert req.bg_mode == "AI Illustrations (Free)" and req.auto_captions and req.aspect_ratio == "16:9"
    assert "minimal flat vector" in req.illustration_style
    job = get_job(job_id)
    assert job["status"] == "completed" and job["result"] == str(video)
    saved = get_stage_checkpoint(job_id, "storyboard")
    assert saved["status"] == "completed" and saved["video_path"] == str(video)
    assert json.load(open(tmp_path / "seo_metadata.json"))["title"] == "Quantum Horizons"


def test_storyboard_render_failure_keeps_the_storyboard():
    """When the video cannot be made the reason is reported and the storyboard is still there to try again."""
    from server.core.queue import update_job, get_stage_checkpoint
    from server.core.orchestrator import AutonomousStudioOrchestrator

    job_id = _approved_storyboard_job()

    def failing_video_maker(jid, req):
        update_job(jid, status="failed", error="The free voice service returned no sound.")

    with patch("server.routers.generation.run_pipeline_task", failing_video_maker):
        with pytest.raises(RuntimeError, match="no sound"):
            AutonomousStudioOrchestrator(job_id=job_id).render_approved_storyboard()
    assert len(get_stage_checkpoint(job_id, "storyboard")["scenes"]) == 2


def test_storyboard_without_narration_is_refused():
    from server.core.orchestrator import AutonomousStudioOrchestrator
    with pytest.raises(ValueError, match="no narration"):
        AutonomousStudioOrchestrator.storyboard_to_board({"title": "Empty", "scenes": [{"scene_number": 1, "narration": " "}]})
