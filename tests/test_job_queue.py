import logging
from unittest.mock import patch

import pytest
import time
from server.core.queue import (
    create_job, update_job, get_job, stop_job, add_log, 
    save_stage_checkpoint, get_stage_checkpoint, recover_interrupted_jobs, list_jobs,
    retry_interrupted_task,
)
from server.core.database import SessionLocal, Job as DBJob, JobLog, QueueTask


def test_quick_generation_persists_and_broadcasts_each_log_record_once(tmp_path):
    from server.core import queue
    from server.routers import generation

    video = tmp_path / "output.mp4"
    video.touch()

    def run(*args, **kwargs):
        # Two real warnings with the same text must both survive.
        logging.warning("Retrying narration")
        logging.warning("Retrying narration")
        return str(video)

    with patch.object(queue.worker_pool, "submit") as submit, \
         patch.object(queue.manager, "broadcast") as broadcast, \
         patch.object(generation, "load_config", return_value={}), \
         patch.object(generation.pipeline, "Pipeline") as pipeline:
        pipeline.return_value.run.side_effect = run
        job_id = generation.start_quick_generation(generation.GenerationRequest(topic="Offline"))["job_id"]
        worker, task_id = submit.call_args.args
        worker(task_id)

    assert get_job(job_id)["status"] == "completed"
    with SessionLocal() as db:
        rows = db.query(JobLog).filter_by(job_id=job_id, message="Retrying narration").all()
        assert [row.level for row in rows] == ["WARNING", "WARNING"]
    events = [event for (job, event), _ in broadcast.call_args_list
              if job == job_id and event["type"] == "log" and event["message"] == "Retrying narration"]
    assert len(events) == 2

def test_job_lifecycle_persistence():
    # 1. Create job
    job_id = create_job("Test AI Autonomous Storytelling", job_type="pipeline")
    assert job_id is not None
    
    # 2. Check initial state
    job = get_job(job_id)
    assert job["id"] == job_id
    assert job["topic"] == "Test AI Autonomous Storytelling"
    assert job["status"] == "queued"
    assert job["progress"] == 0.0

    # 3. Update status and progress
    update_job(job_id, status="running", progress=0.25, step="Generating Script")
    job = get_job(job_id)
    assert job["status"] == "running"
    assert job["progress"] == 0.25
    assert job["step"] == "Generating Script"

    # 4. Add logs
    add_log(job_id, "Script research completed successfully.")
    job = get_job(job_id)
    assert any("Script research completed" in log for log in job["logs"])

    # 5. Checkpoints
    save_stage_checkpoint(job_id, "script_generation", {"characters": 240, "scenes": 4})

    # 6. Mark completed
    update_job(job_id, status="completed", progress=1.0, result="workspace/test/final.mp4")
    job = get_job(job_id)
    assert job["status"] == "completed"
    assert job["progress"] == 1.0
    assert job["result"] == "workspace/test/final.mp4"

def test_job_cancellation():
    job_id = create_job("Test Job Cancellation")
    stop_job(job_id)
    job = get_job(job_id)
    assert job["status"] == "cancelled"


@pytest.mark.parametrize("status, progress", [("failed", 1.0), ("interrupted", 0.65)])
def test_retry_resets_attempt_state_and_keeps_checkpoints(status, progress):
    job_id = create_job("Retry a render")
    queued_step = get_job(job_id)["step"]
    save_stage_checkpoint(job_id, "storyboard", {"scenes": 4})
    update_job(job_id, status=status, progress=progress, step="Rendering", error="Old error")
    with SessionLocal() as db:
        db.add(QueueTask(
            id=job_id, job_id=job_id, status=status,
            function="server.routers.director:run_render_plan_task", arguments="{}",
        ))
        db.commit()

    with patch("server.core.queue.worker_pool.submit"):
        retry_interrupted_task(job_id)

    # Leave no pending work for another test's startup recovery.
    with SessionLocal() as db:
        db.delete(db.get(QueueTask, job_id))
        db.commit()

    history = next(j for j in list_jobs() if j["id"] == job_id)
    for job in (get_job(job_id), history):
        assert job["status"] == "queued"
        assert job["error"] is None
        assert job["progress"] == 0.0
        assert job["step"] == queued_step
    assert get_stage_checkpoint(job_id, "storyboard") == {"scenes": 4}

    update_job(job_id, status="completed", progress=1.0, result="video.mp4")
    assert get_job(job_id)["error"] is None


def test_recovery_of_interrupted_jobs():
    # Simulate a crashed job in the database
    db = SessionLocal()
    crashed_id = "crashed-test-job-999"
    try:
        crashed_job = DBJob(
            id=crashed_id,
            topic="Crashed Pipeline Job",
            status="running",
            progress=50,
            step="Rendering video"
        )
        db.merge(crashed_job)
        db.commit()
    finally:
        db.close()

    # Run recovery
    recover_interrupted_jobs()

    # Verify transition to interrupted
    recovered = get_job(crashed_id)
    assert recovered["status"] == "interrupted"
    assert "interrupted" in recovered["error"].lower()
