"""Exercise the durable render queue without using provider credentials."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from server.core import queue
from server.core.database import Base, QueueTask
from server.main import app
from server.routers.director import AutonomousStudioOrchestrator, run_render_plan_task


class PowerLoss(BaseException):
    """Stop the worker without invoking its normal exception handlers."""


@pytest.fixture
def dispatch(tmp_path, monkeypatch):
    # Startup recovery scans every task. Keep this queue private to the test.
    monkeypatch.chdir(tmp_path)
    engine = create_engine("sqlite:///jobs.db", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(queue, "SessionLocal", sessionmaker(bind=engine, autoflush=False))
    monkeypatch.setattr(queue, "_JOBS", {})
    submit = Mock()
    monkeypatch.setattr(queue.worker_pool, "submit", submit)
    try:
        yield submit
    finally:
        engine.dispose()


@pytest.mark.parametrize("restart_after_export", [False, True])
def test_interrupted_render_requires_one_explicit_retry(dispatch, monkeypatch, restart_after_export):
    def reject_cloud_client(*args, **kwargs):
        pytest.fail("Offline render attempted to create a cloud client")

    monkeypatch.setattr("api_clients.GoogleClient", reject_cloud_client)
    monkeypatch.setattr("api_clients.WaveSpeedClient", reject_cloud_client)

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
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
        "-of", "json", str(video),
    ], timeout=15)
    media = json.loads(info)
    assert {s["codec_type"] for s in media["streams"]} == {"audio", "video"}
    for stream in media["streams"]:
        assert float(stream["duration"]) == pytest.approx(3, abs=0.15)
    # A damaged MP4 can still report valid streams and durations in its header.
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-abort_on", "empty_output_stream",
        "-i", str(video), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-",
    ], check=True, timeout=30)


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
    with queue.SessionLocal() as db:
        assert db.get(QueueTask, "planning").status == "interrupted"


def test_previous_export_cannot_acknowledge_a_new_render(dispatch):
    job_id = queue.create_job("Render again", job_type="plan")
    queue.update_job(job_id, status="completed", result="workspace/old.mp4")
    scenes = [{"scene_number": 1, "narration": "Second take"}]

    def crash_after_commit(session):
        raise PowerLoss

    # Stop immediately after enqueue and again as the restarted worker claims it.
    event.listen(queue.SessionLocal, "after_commit", crash_after_commit, once=True)
    with pytest.raises(PowerLoss):
        queue.submit_to_queue(run_render_plan_task, job_id, scenes)
    dispatch.assert_not_called()
    queue.recover_pending_tasks()
    worker, task_id = dispatch.call_args.args
    event.listen(queue.SessionLocal, "after_commit", crash_after_commit, once=True)
    with pytest.raises(PowerLoss):
        worker(task_id)
    with queue.SessionLocal() as db:
        assert db.get(QueueTask, task_id).status == "running"
        assert db.get(queue.DBJob, job_id).status == "running"

    dispatch.reset_mock()
    queue.recover_pending_tasks()
    dispatch.assert_not_called()
    job = queue.get_job(job_id)
    assert job["status"] == "interrupted"
    assert job["result"] == "workspace/old.mp4"
    with queue.SessionLocal() as db:
        task = db.get(QueueTask, task_id)
        assert task.status == "interrupted"
        assert json.loads(task.arguments)["args"][1]["value"] == scenes
    queue.retry_interrupted_task(job_id)
    dispatch.assert_called_once_with(worker, task_id)


@pytest.fixture
def interrupted_render(dispatch, monkeypatch):
    job_id = queue.create_job("Interrupted render", job_type="plan")
    plan = {"scenes": [{"narration": "Saved scene"}]}
    queue.save_stage_checkpoint(job_id, "storyboard", plan)
    render = Mock(side_effect=PowerLoss)
    monkeypatch.setattr(AutonomousStudioOrchestrator, "render_approved_storyboard", render)
    queue.submit_to_queue(run_render_plan_task, job_id, plan["scenes"])
    worker, task_id = dispatch.call_args.args
    with pytest.raises(PowerLoss):
        worker(task_id)
    dispatch.reset_mock()
    render.reset_mock()
    queue.recover_pending_tasks()
    dispatch.assert_not_called()
    return job_id, task_id, plan, render


def test_concurrent_retry_dispatches_one_task(interrupted_render, dispatch, monkeypatch):
    job_id, task_id, _, _ = interrupted_render
    ready = Barrier(2, timeout=10)
    retry = queue.retry_interrupted_task

    def simultaneous_retry(job):
        # Both HTTP handlers must be in flight before either enters the real lock.
        ready.wait()
        return retry(job)

    monkeypatch.setattr(queue, "retry_interrupted_task", simultaneous_retry)

    def post_retry():
        client = TestClient(app, headers={"X-API-Key": "test-suite-token"})
        try:
            return client.post(f"/api/jobs/{job_id}/retry").status_code
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(post_retry) for _ in range(2)]
        assert sorted(request.result() for request in requests) == [200, 409]
    dispatch.assert_called_once_with(queue._run_persisted_task, task_id)
    with queue.SessionLocal() as db:
        task = db.query(QueueTask).one()
        assert (task.id, task.status) == (task_id, "queued")


def test_retry_recovery_before_and_after_claim(interrupted_render, dispatch):
    job_id, task_id, plan, render = interrupted_render
    dispatch.side_effect = PowerLoss
    with pytest.raises(PowerLoss):
        queue.retry_interrupted_task(job_id)
    dispatch.reset_mock(side_effect=True)
    queue.recover_pending_tasks()
    dispatch.assert_called_once_with(queue._run_persisted_task, task_id)
    assert queue.get_job(job_id)["status"] == "queued"

    # After claim a restart must require fresh consent, even for a retry.
    with pytest.raises(PowerLoss):
        queue._run_persisted_task(task_id)
    render.assert_called_once_with(scenes_override=plan["scenes"])
    dispatch.reset_mock()
    queue.recover_pending_tasks()
    dispatch.assert_not_called()
    assert queue.get_job(job_id)["status"] == "interrupted"
    assert queue.get_stage_checkpoint(job_id, "storyboard") == plan
    queue.retry_interrupted_task(job_id)
    dispatch.assert_called_once_with(queue._run_persisted_task, task_id)
