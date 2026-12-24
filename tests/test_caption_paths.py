"""Titles with an apostrophe ("Can't") must not break burning in the captions."""
import shutil
import subprocess

import pytest

import pipeline

ASS = """[Script Info]
ScriptType: v4.00+
[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,Arial,20
[Events]
Format: Layer, Start, End, Style, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Default,Hello
"""


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
@pytest.mark.parametrize("name", ["plain", "Penguins_Can't_Fly", "It's_'quoted'", "a, b [c]; d", "10:30"])
def test_captions_burn_in_from_any_folder_name(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    captions = folder / "captions.ass"
    captions.write_text(ASS)
    done = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=160x90:d=0.2",
         "-vf", f"subtitles='{pipeline.sanitize_ffmpeg_path(str(captions))}'", "-f", "null", "-"],
        capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_new_job_folder_has_no_apostrophe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    claimed = []

    def stop_here(self, safe_topic, start_point):
        claimed.append(safe_topic)
        raise RuntimeError("stop")

    monkeypatch.setattr(pipeline.Pipeline, "_claim_output_dir", stop_here)
    job = pipeline.Pipeline({}, None, lambda *a, **k: None)
    try:
        job.run("Penguins Can't Fly", pipeline.PIPELINE_STEPS[0])
    except RuntimeError:
        pass
    assert claimed == ["Penguins_Cant_Fly"]
