"""Local export regression: actual FFmpeg and authenticated queued HTTP workflow."""
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from server.main import app
from server.core.queue import create_job, get_job, update_job


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                    reason="FFmpeg and ffprobe are required")
def test_clipper_exports_and_serves_captioned_vertical_video(tmp_path, monkeypatch):
    # Synthetic input and saved word timings; no live AI provider is involved.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("pipeline_shorts.load_config", lambda: {})
    with TestClient(app, headers={"X-API-Key": "test-suite-token"}) as client:
        job_id = create_job("Local Clipper export test")
        update_job(job_id, status="completed", progress=1)
        work = Path("workspace") / f"clipper_{job_id}"
        work.mkdir(parents=True)
        source = work / "input.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=12:duration=5",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
            "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-shortest", str(source)
        ], check=True, timeout=45)
        words = [
            {"word": word, "start": 0.6 + i * 0.4, "end": 0.9 + i * 0.4}
            for i, word in enumerate("A test caption from saved word timings".split())
        ]
        (work / "words.json").write_text(json.dumps(words), encoding="utf-8")
        response = client.post("/api/clipper/render", json={
            "job_id": job_id,
            "video_path": str(source.resolve()),
            "selected_clips": [{"start": 0.5, "end": 4.5, "title": "Local test", "hook_text": "Clipper"}],
        })
        assert response.status_code == 200, response.text
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            job = get_job(job_id)
            if job["status"] in {"failed", "cancelled"} or (job["status"] == "completed" and job.get("result")):
                break
            time.sleep(0.25)
        assert job["status"] == "completed", job.get("error") or job["status"]
        result = json.loads(job["result"])
        assert len(result["clips"]) == 1 and not result["failed"]
        output = Path(result["clips"][0]["path"])
        assert output.is_file() and output.stat().st_size > 1000
        media = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(output)
        ], timeout=30))
        video = next(stream for stream in media["streams"] if stream["codec_type"] == "video")
        assert (video["width"], video["height"]) == (1080, 1920)
        assert 3.8 <= float(media["format"]["duration"]) <= 4.3
        assert any(stream["codec_type"] == "audio" for stream in media["streams"])
        ass_files = list(work.glob("*.ass"))
        assert len(ass_files) == 1
        caption_text = ass_files[0].read_text(encoding="utf-8").upper()
        assert "CAPTION" in caption_text and "CLIPPER" in caption_text
        download = client.get("/api/generate/media", params={"path": str(output)})
        assert download.status_code == 200
        assert download.content == output.read_bytes()
