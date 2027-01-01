import threading
import wave
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from pipeline import Pipeline


@pytest.mark.parametrize(("seconds", "expected"), [
    (0, 0), (4, 1), (4.2, 1), (6, 2), (8.4, 2), (10, 3), (16.8, 4),
])
def test_no_storyboard_requests_beyond_audio(tmp_path, monkeypatch, seconds, expected):
    monkeypatch.chdir(tmp_path)
    folder = Path("workspace/Topic")
    folder.mkdir(parents=True)
    for stage in ("research", "script"):
        (folder / f"studio_{stage}.txt").write_text(stage, encoding="utf-8")
    with wave.open(str(folder / "studio_audio.wav"), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(b"\x00\x00" * round(8000 * seconds))

    def stop_after_storyboard(index, status, progress):
        if index == 8 and progress == 1:
            raise InterruptedError("storyboard finished")

    runner = Pipeline({
        "CAPTION_ENABLED": False, "GENERATE_TIMESTAMPS": False,
        "BG_MODE": "AI Images (Cinematic Storyboard)", "IMAGE_ENGINE": "WaveSpeed AI",
        "VIDEO_ASPECT_RATIO": "16:9", "CUT_PACE": "Fast Viral (5s)",
    }, threading.Event(), stop_after_storyboard)
    runner.google_client.generate_image_prompt_for_segment = prompt = Mock(return_value="A circle")
    runner.wavespeed_client.text_to_image = generate = Mock()

    def render(args, **kwargs):
        Path(args[-1]).touch()

    with patch("pipeline.subprocess.run", side_effect=render):
        if seconds == 0:
            with pytest.raises(ValueError, match="positive audio duration"):
                runner.run("Topic", "Video Generation")
        else:
            with pytest.raises(InterruptedError, match="storyboard finished"):
                runner.run("Topic", "Video Generation")
    assert prompt.call_count == expected
    assert generate.call_count == expected
