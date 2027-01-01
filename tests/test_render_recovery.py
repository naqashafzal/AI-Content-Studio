"""Exercise the durable render queue without using provider credentials."""

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from server.core import queue
from server.core.database import Base, QueueTask
from server.main import app


class PowerLoss(BaseException):
    """Stop the worker without invoking its normal exception handlers."""


@pytest.fixture
def dispatch(tmp_path, monkeypatch):
    # Startup recovery scans every task. Keep this queue private to the test.
    monkeypatch.chdir(tmp_path)
    engine = create_engine("sqlite:///jobs.db", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(queue, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(queue, "_JOBS", {})
    submit = Mock()
    monkeypatch.setattr(queue.worker_pool, "submit", submit)
    try:
        yield submit
    finally:
        engine.dispose()


@pytest.mark.parametrize("restart_after_export", [False, True])
def test_interrupted_render_requires_one_explicit_retry(dispatch, monkeypatch, restart_after_export):
    # Interrupt narration once, then use the built-in tone and title card.
    monkeypatch.setattr("server.core.orchestrator.load_config", lambda: {"LOCAL_FIRST_MODE": True})
    monkeypatch.setattr("server.core.local_audio.synthesize_free_tts", Mock(side_effect=[PowerLoss, False]))
    monkeypatch.setattr("server.core.media_accel.detect_best_h264_encoder", lambda: "libx264")
    monkeypatch.setattr("server.core.stock_media.StockMediaEngine.download_best_broll", Mock(return_value=False))
    monkeypatch.setattr("server.core.stock_media.StockMediaEngine.generate_fal_image", Mock(return_value=False))

    client = TestClient(app, headers={"X-API-Key": "test-suite-token"})
    job_id = queue.create_job("Offline render", job_type="plan")
    plan = {"title": "Demo", "scenes": [{"narration": "Hello", "duration_estimate_sec": 3}]}
    queue.save_stage_checkpoint(job_id, "storyboard", plan)
    queue.update_job(job_id, status="awaiting_approval")
    assert client.post("/api/director/render-plan", json={"job_id": job_id}).status_code == 200
    worker, task_id = dispatch.call_args.args
    with pytest.raises(PowerLoss):
        worker(task_id)

    dispatch.reset_mock()
    queue.recover_pending_tasks()
    dispatch.assert_not_called()
    assert queue.get_job(job_id)["status"] == "interrupted"
    assert queue.get_stage_checkpoint(job_id, "storyboard") == plan
    retry = f"/api/jobs/{job_id}/retry"
    assert client.post(retry).status_code == 200
    assert client.post(retry).status_code == 409
    dispatch.assert_called_once_with(worker, task_id)

    # The renderer commits the export before the worker acknowledges its task.
    def interrupt_after_export(job, event):
        if event["type"] == "render_complete":
            raise PowerLoss

    if restart_after_export:
        monkeypatch.setattr(queue.manager, "broadcast", interrupt_after_export)
        with pytest.raises(PowerLoss):
            worker(task_id)
        with queue.SessionLocal() as db:
            assert db.get(QueueTask, task_id).status == "running"
    else:
        worker(task_id)

    assert queue.get_job(job_id)["status"] == "completed"

    dispatch.reset_mock()
    queue.recover_pending_tasks()
    job = client.get(f"/api/generate/status/{job_id}").json()
    assert job["status"] == "completed"
    assert client.post(retry).status_code == 409
    dispatch.assert_not_called()
    with queue.SessionLocal() as db:
        assert db.query(QueueTask).one().status == "completed"
    assert queue.get_stage_checkpoint(job_id, "storyboard")["video_path"] == job["result"]
    video = Path(job["result"])
    response = client.get("/api/generate/media", params={"path": job["result"]})
    assert response.status_code == 200 and response.content == video.read_bytes()
    info = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration",
        "-of", "json", str(video),
    ], timeout=15)
    media = json.loads(info)
    assert {s["codec_type"] for s in media["streams"]} == {"audio", "video"}
    assert float(media["format"]["duration"]) > 0


def test_auto_approved_plan_is_not_a_finished_export(dispatch):
    # Auto-approval stores the plan as a completed result before rendering starts.
    job_id = queue.create_job("Auto-approved render", job_type="plan")
    queue.update_job(job_id, status="completed", result=json.dumps({"status": "ready_for_render"}))
    with queue.SessionLocal() as db:
        db.add(QueueTask(id="planning", job_id=job_id, status="running", arguments="{}",
                         function="server.routers.director:run_autonomous_orchestrator_task"))
        db.commit()
    queue.recover_pending_tasks()
    dispatch.assert_not_called()
    assert queue.get_job(job_id)["status"] == "interrupted"
