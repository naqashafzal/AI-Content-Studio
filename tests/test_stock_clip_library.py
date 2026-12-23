"""Stock Video picks clips from the user's own library by file name, before going online."""
import json
import subprocess

import pytest

from server.core import visuals


def _make_clip(path, colour):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={colour}:s=640x360:d=4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


def test_keywords_and_matching():
    assert visuals._keywords("Typing-Laptop_Office 4K mixkit.mp4") == {"typing", "laptop", "office"}
    clips = [("a.mp4", {"typing", "laptop"}), ("b.mp4", {"city", "traffic", "night"})]
    uses = {}
    assert visuals.pick_library_clip("city traffic", "busy streets", clips, uses) == "b.mp4"
    assert visuals.pick_library_clip("laptop", "working on laptops", clips, uses) == "a.mp4"
    assert visuals.pick_library_clip("ocean waves", "the sea", clips, uses) is None



def test_stock_video_uses_library_without_internet(tmp_path, monkeypatch):
    lib = tmp_path / "stock_clips"
    lib.mkdir()
    _make_clip(lib / "typing-laptop.mp4", "red")
    _make_clip(lib / "city-traffic.mp4", "blue")
    monkeypatch.setattr(visuals, "STOCK_CLIPS_DIR", str(lib))
    # Matched parts never go online; an unmatched part may try online video (none found here) and
    # must then reuse a library clip rather than a photo.
    online = []
    monkeypatch.setattr(visuals, "commons_video_download", lambda q, *a, **k: online.append(q))
    monkeypatch.setattr(visuals, "openverse_download", lambda *a, **k: pytest.fail("used a photo"))

    class FakeAI:
        def _generate_text(self, prompt, as_json=False):
            return json.dumps(["typing laptop", "city traffic", "ocean waves"])

    out = tmp_path / "background.mp4"
    credits, videos, photos = visuals.build_stock_video(
        FakeAI(), {}, "topic", ["work on a laptop", "traffic in the city", "the sea"], 9.0,
        640, 360, "16:9", str(tmp_path / "work"), str(out), log=lambda m: None)
    assert (videos, photos) == (3, 0)
    assert online and all("laptop" not in q and "traffic" not in q for q in online)
    assert credits[:2] == ["(your own clip) typing-laptop.mp4", "(your own clip) city-traffic.mp4"]
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   str(out)], capture_output=True, text=True).stdout)
    assert abs(length - 9.0) < 0.5
