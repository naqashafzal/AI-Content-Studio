"""All Videos: one list for every tool, safe delete, and storyboards that are never lost."""
import json
import os
import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from server.main import app
from server.core import library
from server.core import autopilot as ap
from server.core.queue import create_job, update_job, save_stage_checkpoint, get_job

client = TestClient(app, headers={"X-API-Key": "test-suite-token"})


@pytest.fixture
def studio(tmp_path, monkeypatch):
    """Empty video folders and an empty Autopilot list, so the test only sees what it makes."""
    for name in ("WORKSPACE", "OUTPUTS", "VIDEOFX"):
        folder = tmp_path / name.lower()
        folder.mkdir()
        monkeypatch.setattr(library, name, str(folder))
    monkeypatch.setattr(library, "THUMBS_DIR", tmp_path / "thumbs")
    monkeypatch.setattr(library, "PROBE_FILE", tmp_path / "probe.json")
    monkeypatch.setattr(library, "_probe_cache", {})
    monkeypatch.setattr(ap, "STORE_FILE", tmp_path / "autopilot.json")
    monkeypatch.setattr(ap, "SOURCES_DIR", tmp_path / "autopilot_sources")
    return tmp_path


def _video(path, seconds=1, size="320x180"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=teal:s={size}:d={seconds}",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return str(path)


def _mine(items):
    """Jobs made by other tests share the test database; look only at this test's titles."""
    return {i["title"]: i for i in items}


def test_one_list_for_every_tool(studio):
    ws = library.WORKSPACE
    # Quick Creator: finished job with its folder
    quick = create_job("My product video")
    video = _video(os.path.join(ws, "My_product_video", "final_podcast_video.mp4"), 2)
    update_job(quick, status="completed", result=video, progress=1.0)
    # Director Mode: storyboard that waits for approval (no video yet)
    plan = create_job("plan_ai takeover", job_type="plan")
    update_job(plan, status="awaiting_approval", progress=0.75,
               result=json.dumps({"title": "The Singularity Myth", "scenes": [{"narration": "a"}, {"narration": "b"}]}))
    # Magic Clipper: failed download
    clip = create_job("clipper_https://www.youtube.")
    update_job(clip, status="failed", error="ERROR: [youtube] abc: Sign in to confirm you're not a bot")
    # A job that finished long ago and whose files are gone is not listed
    gone = create_job("Old removed video")
    update_job(gone, status="completed", result=os.path.join(ws, "Old_removed_video", "final_podcast_video.mp4"))
    # A folder nobody remembers (made before the job list existed), vertical = a Short
    _video(os.path.join(ws, "Holiday_clip", "final_podcast_video.mp4"), 1, "180x320")
    with open(os.path.join(ws, "Holiday_clip", "seo_metadata.json"), "w") as f:
        json.dump({"title": "## Holiday greetings"}, f)
    # Working files alone are not a video
    _video(os.path.join(ws, "Half_done", "background.mp4"))
    # Media Utilities result
    _video(os.path.join(ws, library.TOOLS_FOLDER, "abc_captioned.mp4"))

    data = library.build_library()
    items = _mine(data["items"])

    ready = items["My product video"]
    assert ready["status"] == "ready" and ready["source"] == "quick" and ready["id"] == f"job:{quick}"
    assert ready["videos"][0]["duration"] == 2.0 and not ready["videos"][0]["vertical"]

    waiting = items["The Singularity Myth"]
    assert waiting["status"] == "needs_you" and waiting["source"] == "director" and waiting["videos"] == []
    assert waiting["open_href"] == f"/director?job={plan}" and "2 scenes" in waiting["note"]

    failed = items["Clips from https://www.youtube.…"]
    assert failed["status"] == "failed" and failed["can_retry"] and "sign-in" in failed["error"]

    assert "Old removed video" not in items and "Half done" not in items
    short = items["Holiday greetings"]          # heading marks are cleaned from the title
    assert short["videos"][0]["vertical"] and short["videos"][0]["label"] == "Short" and short["id"].startswith("dir:")
    assert items["Captioned video"]["source"] == "tool"

    assert [i["title"] for i in library.build_library("director")["items"] if i["job_id"] == plan] == ["The Singularity Myth"]
    assert client.get("/api/library").status_code == 200
    assert client.get("/api/library?source=nonsense").status_code == 400


def test_delete_removes_files_and_job_but_nothing_else(studio):
    ws = library.WORKSPACE
    job = create_job("Delete me")
    video = _video(os.path.join(ws, "Delete_me", "final_podcast_video.mp4"))
    update_job(job, status="completed", result=video, progress=1.0)
    keep = _video(os.path.join(ws, "Keep_me", "final_podcast_video.mp4"))
    running = create_job("Still running")
    update_job(running, status="running")

    out = client.post("/api/library/delete", json={
        "ids": [f"job:{job}", f"job:{running}", "dir:../../etc", "dir:" + str(studio), "job:unknown"]}).json()

    assert out["deleted"] == [f"job:{job}"]
    assert not os.path.exists(os.path.join(ws, "Delete_me")) and get_job(job) is None
    assert os.path.exists(keep) and get_job(running)["status"] == "running"
    reasons = " ".join(s["reason"] for s in out["skipped"])
    assert len(out["skipped"]) == 4 and "being made" in reasons and "no longer in the list" in reasons
    assert client.post("/api/library/delete", json={"ids": []}).status_code == 400


def test_deleted_autopilot_video_disappears_but_still_counts_for_today(studio):
    ch = ap.create_channel("Facts about space", "Infographic Explainer", "Medium (~3 min)", "English", 1, "off", name="Space Lab")
    job = create_job("Autopilot: Space Lab")
    ep = ap._new_episode(ch["id"], job, "manual")
    video = _video(os.path.join(library.WORKSPACE, "Mars_facts", "final_podcast_video.mp4"))
    ap.update_episode(ep["id"], status="done", title="Mars facts", video_path=video, youtube_id="abc",
                      youtube_url="https://www.youtube.com/watch?v=abc")
    update_job(job, status="completed", result=video, progress=1.0)

    item = _mine(library.build_library()["items"])["Mars facts"]
    assert item["source"] == "autopilot" and item["channel"] == "Space Lab" and item["episode_id"] == ep["id"]
    assert item["youtube"] == [{"label": "On YouTube", "url": "https://www.youtube.com/watch?v=abc"}]
    assert not item["can_upload"]            # already on YouTube
    assert item["can_short"]                 # a wide video can get a Short

    assert library.delete_items([item["id"]])["deleted"] == [item["id"]]
    assert "Mars facts" not in _mine(library.build_library()["items"])
    assert ap.list_episodes(ch["id"]) == []                         # gone from the Autopilot page
    assert len(ap._episodes_today(ch["id"])) == 1                    # but today's slot stays used


def test_preview_picture_is_made_once(studio):
    video = _video(os.path.join(library.WORKSPACE, "Thumb", "final_podcast_video.mp4"), 2)
    picture = library.thumbnail(video)
    assert picture and open(picture, "rb").read(3) == b"\xff\xd8\xff"   # a JPEG
    assert library.thumbnail(video) == picture
    assert library.thumbnail(os.path.join(library.WORKSPACE, "missing.mp4")) is None
    assert client.get("/api/library/thumb", params={"path": "/etc/passwd"}).status_code == 403


def test_storyboard_can_be_reopened_after_the_page_was_closed():
    job = create_job("plan_why cats purr", job_type="plan")
    not_ready = client.get(f"/api/director/plan/{job}").json()
    assert not_ready["plan"] is None and not_ready["status"] == "queued" and not_ready["topic"] == "why cats purr"

    plan = {"topic": "why cats purr", "title": "Why Cats Purr", "scenes": [{"scene_number": 1, "narration": "Cats purr."}]}
    save_stage_checkpoint(job, "storyboard", plan)
    update_job(job, status="awaiting_approval", progress=0.75, result=json.dumps(plan))
    ready = client.get(f"/api/director/plan/{job}").json()
    assert ready["status"] == "awaiting_approval" and ready["plan"]["title"] == "Why Cats Purr" and ready["video_path"] == ""

    # Saving scene edits must not lose what only the planner's answer holds (the chosen style, the score).
    full = {**plan, "style": "Dark Storytelling", "qa_score": 91, "duration": 30}
    update_job(job, result=json.dumps(full))
    edited = [{"scene_number": 1, "narration": "Cats purr when they are happy."}]
    assert client.post("/api/director/update-scenes", json={"job_id": job, "scenes": edited}).status_code == 200
    again = client.get(f"/api/director/plan/{job}").json()["plan"]
    assert again["scenes"] == edited and again["style"] == "Dark Storytelling" and again["qa_score"] == 91

    assert client.get("/api/director/plan/does-not-exist").status_code == 404
    assert client.get(f"/api/director/plan/{create_job('a quick creator job')}").status_code == 404
    assert client.post("/api/director/render-plan", json={"job_id": "does-not-exist"}).status_code == 404


def test_storyboards_do_not_wait_behind_video_renders():
    """Writing a storyboard is quick text work with its own places; making the video uses the normal queue."""
    with patch("server.core.queue.light_pool.submit") as light, patch("server.core.queue.worker_pool.submit") as heavy:
        res = client.post("/api/director/autonomous-plan", json={"topic": "why the sky is blue", "duration_sec": 30})
        assert res.status_code == 200 and light.call_count == 1 and heavy.call_count == 0
        job = res.json()["job_id"]
    from server.core.database import SessionLocal, QueueTask
    with SessionLocal() as db:   # the planning task is over: now the approved storyboard is rendered
        db.query(QueueTask).filter(QueueTask.job_id == job).update({"status": "completed"})
        db.commit()
    with patch("server.core.queue.light_pool.submit") as light, patch("server.core.queue.worker_pool.submit") as heavy:
        assert client.post("/api/director/render-plan", json={"job_id": job}).status_code == 200
        assert light.call_count == 0 and heavy.call_count == 1


def test_progress_is_readable_and_never_claims_done_early():
    """The video maker reports a step number and an icon; people see words and a bar that only moves forward."""
    import pipeline
    from server.routers.generation import describe_progress
    seen = []
    for index in range(len(pipeline.PIPELINE_STEPS)):
        for icon, part in (("⏳", 0.2), ("✅", 1.0)):
            words, share = describe_progress(index, icon, part)
            assert any(c.isalpha() for c in words) and "⏳" not in words
            seen.append(share)
    assert seen == sorted(seen) and seen[0] > 0 and seen[-1] <= 0.98
    assert describe_progress(8, "⏳", 0.2)[0] == "Making the pictures and the animation"
    assert describe_progress(99, "custom", 1.0) == ("custom", None)


def test_a_video_made_without_pictures_says_so(studio):
    """When the picture step fails the video maker falls back to a coloured background and leaves a marker:
    the list must not show such a video as a normal finished one."""
    ws = library.WORKSPACE
    fine = create_job("Video with pictures")
    update_job(fine, status="completed", progress=1.0,
               result=_video(os.path.join(ws, "Video_with_pictures", "final_podcast_video.mp4")))
    plan = create_job("plan_blank video", job_type="plan")
    blank = _video(os.path.join(ws, "Blank_video", "final_podcast_video.mp4"))
    with open(os.path.join(ws, "Blank_video", "no_pictures.txt"), "w", encoding="utf-8") as f:
        f.write("Openverse is busy")
    update_job(plan, status="completed", progress=1.0, result=blank)
    save_stage_checkpoint(plan, "storyboard", {"title": "Blank video", "scenes": [{"narration": "a"}], "status": "completed",
                                               "video_path": blank})
    items = _mine(library.build_library()["items"])
    assert items["Video with pictures"]["note"] == ""
    assert items["Blank video"]["status"] == "ready" and "no pictures" in items["Blank video"]["note"]
    assert "Make Video Again" in items["Blank video"]["note"]
    state = client.get(f"/api/director/plan/{plan}").json()
    assert "no pictures" in state["note"]
    # making it again starts from zero, not from the "ready, 100%" of the blank video
    with patch("server.routers.director.submit_to_queue") as queued:
        assert client.post("/api/director/render-plan", json={"job_id": plan}).status_code == 200
    assert queued.called and get_job(plan)["progress"] == 0 and get_job(plan)["step"] == "Waiting to start"
