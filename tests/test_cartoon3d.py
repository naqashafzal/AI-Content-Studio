"""3D Cartoon (Free): the director's rules, the show it builds, the lip-sync and one real render."""
import json
import math
import os
import shutil
import struct
import subprocess
import wave

import pytest

from server.core import autopilot as ap
from server.core import visuals
from server.core.cartoon3d import MODE_NAME, director, lipsync, render

BOARD = {
    "title": "The Little Dinosaur and the Magical Rainbow", "kids": True, "audience": "children 3-6",
    "characters": [
        {"name": "Toto", "look": "An adorable yellow baby dinosaur with big sparkly green eyes", "gender": "male", "child": True},
        {"name": "Mimi", "look": "A fluffy pink bunny with blue eyes", "gender": "female", "child": True},
        {"name": "Pip", "look": "A cheerful little blue bird, friend of the dinosaur", "gender": "male", "child": True},
    ],
    "scenes": [
        {"title": "Morning in the forest", "visual": "A sunny forest in the morning. Toto wakes up under a big tree.", "onscreen": "",
         "lines": [{"speaker": "Narrator", "text": "Once upon a time, a little dinosaur named Toto lived in a green forest."},
                   {"speaker": "Toto", "text": "Wow! Adventure time!"}]},
        {"title": "Up the hill", "visual": "They climb a grassy hill under the blue sky.", "onscreen": "",
         "lines": [{"speaker": "Mimi", "text": "Red! Like a yummy apple!"},
                   {"speaker": "Pip", "text": "Red, orange, yellow, green, blue, indigo and violet!"}]},
        {"title": "The rainbow is back", "visual": "The rainbow appears in the sky. All three dancing happily.", "onscreen": "",
         "lines": [{"speaker": "Everyone", "text": "Hooray! The rainbow is back!"}]},
    ],
}


def _timeline(board, seconds=3.0):
    lines, t = [], 0.4
    for k, sc in enumerate(board["scenes"]):
        for line in sc["lines"]:
            lines.append({"i": len(lines), "scene": k, "speaker": line["speaker"], "text": line["text"], "start": t, "end": t + seconds - 0.4})
            t += seconds
    return lines, t + 0.5


def _show(aspect="16:9"):
    timeline, duration = _timeline(BOARD)
    lines, scenes, characters = director.gather(BOARD, timeline, "", [], duration)
    plan = director.make_plan(None, BOARD["title"], BOARD["audience"], lines, scenes, characters, True, use_ai=False)
    return director.build_show(lines, scenes, plan, duration, aspect, title=BOARD["title"], kids=True), plan, lines


def test_catalogue_is_read_from_the_engine_files():
    for kind in ("dinosaur", "bunny", "bird", "robot", "kid"):
        assert kind in director.CAT["kinds"]
    for place in ("forest", "meadow", "space", "classroom"):
        assert place in director.CAT["sets"]
    assert {"jump", "wave", "dance"} <= set(director.CAT["actions"])
    assert "happy" in director.CAT["emotions"] and "orb" in director.CAT["items"] and "sparkles" in director.CAT["effects"]


def test_a_baby_dinosaur_is_a_dinosaur_not_a_baby():
    assert director.first_kind("An adorable yellow baby dinosaur with big sparkly eyes") == "dinosaur"
    assert director.first_kind("A cheerful blue bird, friend of the dinosaur") == "bird"
    assert director.first_kind("a little boy with a red cap") in director.CAT["human"]
    assert director.first_kind("a smiling star") == "star"
    toto = director.guess_character(BOARD["characters"][0])
    assert toto["kind"] == "dinosaur" and toto["color"] == "yellow" and toto["eye"] == "green"


def test_weak_place_words_keep_the_place_of_the_scene_before():
    before = {"set": "forest", "time": "morning", "weather": "clear"}
    assert director.guess_scene({"title": "Up the hill", "visual": "They climb a grassy hill under the blue sky"}, before)["set"] == "forest"
    assert director.guess_scene({"title": "", "visual": "Deep under the sea, near a coral reef"}, before)["set"] == "underwater"


def test_line_rules():
    red = director.guess_line("Red! Like a yummy apple!", False, True)
    assert red["show"] == {"emoji": "🍎", "label": "Red", "color": "red"}
    seven = director.guess_line("Red, orange, yellow, green, blue, indigo and violet!", False, True)
    assert seven["show"]["item"] == "orb" and len(seven["show"]["colors"]) == 7
    assert director.guess_line("Once upon a time there was a forest.", True, True)["show"] is None   # "time" is not a clock
    assert director.guess_line("Wow! Adventure time!", False, True)["emotion"] == "excited"
    assert director.guess_line("Oh no! Where did the rainbow go?", False, True)["emotion"] in ("worried", "sad")


def test_unsuitable_pictures_from_the_text_ai_are_dropped():
    assert director._clean_show({"emoji": "🗡️", "label": "Light"}) is None
    assert director._clean_show({"emoji": "🍺"}) is None
    assert director._clean_show({"emoji": "🍎", "label": "Red", "color": "red"}) == {"emoji": "🍎", "label": "Red", "color": "red"}
    assert "colors" not in director._clean_show({"emoji": "🌈", "colors": ["red", "blue"]})
    assert director._clean_show({"item": "orb", "colors": ["red", "blue"]})["colors"] == ["red", "blue"]
    assert director._clean_show({"item": "nonsense"}) is None


def test_show_is_complete_and_consistent():
    show, plan, lines = _show()
    assert (show["width"], show["height"], show["fps"]) == (1920, 1080, 25)
    assert [c["kind"] for c in show["cast"]] == ["dinosaur", "bunny", "bird"]
    # one place looks the same in every scene: same set, same seed, same things in it
    assert len({(s["set"], s["seed"], tuple(s["props"])) for s in show["scenes"]}) == 1
    # the rainbow is not there at the start and comes when the story says so
    assert show["scenes"][0]["rainbow0"] is False
    assert show["scenes"][-1]["rainbow0"] or show["scenes"][-1]["rainbow"]
    # shots cover the whole video without holes, and none is too long
    shots = show["shots"]
    assert shots[0]["t0"] == 0 and shots[-1]["t1"] >= show["duration"]
    for a, b in zip(shots, shots[1:]):
        assert abs(a["t1"] - b["t0"]) < 0.02
    assert max(s["t1"] - s["t0"] for s in shots) <= 7.6
    # every speaker moves the mouth during their own line
    ids = {c["name"]: c["id"] for c in show["cast"]}
    for line in lines:
        if line["speaker"] in ids:
            assert any(t["t0"] <= line["start"] + 0.01 and t["t1"] >= line["end"] - 0.01 for t in show["chars"][ids[line["speaker"]]]["talk"])
    # the seven colours are seven balls, each with its own colour
    balls = [i for i in show["items"] if len(i["colors"]) == 7]
    assert balls and balls[0]["item"] == "orb"
    # "all three dancing" in the notes makes everybody dance in that scene
    assert all(any(a["name"] == "dance" for a in show["chars"][cid]["acts"]) for cid in ids.values())
    json.dumps(show)        # everything can be sent to the browser


def test_vertical_show_and_presenter_mode():
    tall, _, _ = _show("9:16")
    assert (tall["width"], tall["height"]) == (1080, 1920)
    script = "Why is the sky blue? Sunlight is made of all the colours. Blue light bounces around the most. Now you know!"
    words, t = [], 0.3
    for w in script.split():
        words.append({"word": w, "start": t, "end": t + 0.3})
        t += 0.4
    lines, scenes, characters = director.gather(None, [], script, words, t + 0.5)
    assert characters == [] and len(lines) >= 3
    plan = director.make_plan(None, "Why is the sky blue?", "", lines, scenes, characters, True, use_ai=False)
    show = director.build_show(lines, scenes, plan, t + 0.5, "16:9", title="Why is the sky blue?", kids=True)
    assert show["host_mode"] and len(show["cast"]) == 1
    assert show["chars"][show["cast"][0]["id"]]["talk"]         # the presenter speaks the narration


def test_bad_answers_from_the_text_ai_cannot_break_the_plan():
    class Liar:
        def _generate_text(self, prompt, as_json=False):
            return json.dumps({"cast": [{"name": "Toto", "kind": "dragonfly-tank", "color": 7}, "x"],
                               "scenes": [{"n": 1, "set": "zzz nowhere", "time": "noon", "props": ["gun", "big tree"]}, None],
                               "lines": [{"n": 1, "emotion": "furious", "action": "explode", "show": {"emoji": "🔪"}, "effect": "blood"},
                                         {"n": "two"}, {"n": 99, "emotion": "happy"}]})
    timeline, duration = _timeline(BOARD)
    lines, scenes, characters = director.gather(BOARD, timeline, "", [], duration)
    plan = director.make_plan(Liar(), BOARD["title"], "", lines, scenes, characters, True, use_ai=True)
    assert plan["cast"]["Toto"]["kind"] == "dinosaur"
    assert plan["scenes"][0]["set"] == "forest" and "gun" not in plan["scenes"][0]["props"]
    first = plan["lines"][0]
    assert first["emotion"] in director.CAT["emotions"] and first["action"] in ("", *director.CAT["actions"])
    assert first["show"] is None and first["effect"] in ("", *director.CAT["effects"])
    director.build_show(lines, scenes, plan, duration, "16:9", title="x", kids=True)

    class Silent:
        def _generate_text(self, prompt, as_json=False):
            raise RuntimeError("no free AI today")
    plan = director.make_plan(Silent(), BOARD["title"], "", lines, scenes, characters, True, use_ai=True)
    assert plan["ai_used"] is False and plan["cast"]["Mimi"]["kind"] == "bunny"


def test_lipsync_follows_the_voice(tmp_path):
    path, rate = str(tmp_path / "voice.wav"), 16000
    with wave.open(path, "wb") as w:        # 1 s of sound, 1 s of silence, 1 s of sound
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        for n in range(rate * 3):
            loud = n < rate or n >= 2 * rate
            w.writeframes(struct.pack("<h", int(12000 * math.sin(n * 0.2) * (0.5 + 0.5 * math.sin(n * 0.004))) if loud else 0))
    lines = [{"i": 0, "start": 0.0, "end": 1.0}, {"i": 1, "start": 2.0, "end": 3.0}]
    words = [{"word": "moon", "start": 0.1, "end": 0.9}, {"word": "cheese", "start": 2.1, "end": 2.9}]
    m = lipsync.mouth_tracks(path, 25, 3.0, words, lines)
    assert len(m["open"]) == len(m["wide"]) == len(m["energy"]) >= 75
    assert max(m["open"][2:23]) > 0.5 and max(m["open"][55:73]) > 0.5      # open while speaking
    assert max(m["open"][30:45]) < 0.08                                     # shut in the silence
    assert all(0 <= v <= 1 for v in m["open"])
    silent = lipsync.mouth_tracks(str(tmp_path / "missing.wav"), 25, 2.0, [], [])
    assert len(silent["open"]) >= 50 and max(silent["open"]) == 0


def test_mode_is_wired_into_the_studio_and_autopilot():
    assert MODE_NAME == visuals.CARTOON_MODE and visuals.CARTOON_MODE in visuals.VISUAL_MODES
    assert ap.pick_visuals("", {"characters": [{"name": "Toto"}]}) == visuals.CARTOON_MODE    # automatic: characters -> 3D
    assert ap.pick_visuals("", {"characters": []}) == visuals.ILLUSTRATION_MODE
    assert ap.pick_visuals("", None) == visuals.ILLUSTRATION_MODE
    assert ap.pick_visuals("pictures", {"characters": [{"name": "Toto"}]}) == visuals.ILLUSTRATION_MODE
    assert ap.pick_visuals("3d", None) == visuals.CARTOON_MODE
    assert set(render.QUALITY) == {"fast", "normal", "best"} and render.default_workers() >= 1


def test_3d_failure_falls_back_to_illustrations(tmp_path, monkeypatch):
    from server.core import cartoon3d
    calls = []

    def broken(*a, **k):
        raise render.RenderError("no browser on this machine")
    monkeypatch.setattr(cartoon3d, "build_cartoon", broken)
    monkeypatch.setattr(visuals, "build_illustrations", lambda *a, **k: (calls.append("pictures") or "3 drawn picture(s) by test engine"))
    out = visuals.build_background(visuals.CARTOON_MODE, {}, None, "topic", "Hello there. This is a test.", [], 12.0,
                                   str(tmp_path), str(tmp_path / "background.mp4"), log=lambda m: calls.append(m))
    assert "pictures" in calls and "3D animation unavailable" in out
    assert any("3D animation could not be drawn" in str(c) for c in calls)

    def stopped(*a, **k):
        raise render.RenderStopped("stopped")
    monkeypatch.setattr(cartoon3d, "build_cartoon", stopped)
    with pytest.raises(render.RenderStopped):       # Stop is a stop, not a reason to draw pictures instead
        visuals.build_background(visuals.CARTOON_MODE, {}, None, "topic", "Hello.", [], 12.0, str(tmp_path),
                                 str(tmp_path / "background.mp4"))


def _can_render():
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return bool(shutil.which("Xvfb") and shutil.which("ffmpeg"))


@pytest.mark.skipif(not _can_render(), reason="needs Playwright's Chromium, Xvfb and ffmpeg")
def test_real_render_makes_a_video(tmp_path):
    show, _, _ = _show("9:16")
    show["duration"] = 1.0
    show["mouth"] = {"open": [0.5] * 30, "wide": [0.5] * 30, "energy": [0.5] * 30}
    show["quality"] = "fast"
    out, still = str(tmp_path / "background.mp4"), str(tmp_path / "poster.jpg")
    stats = render.render_show(show, out, str(tmp_path), log=lambda m: None, workers=1, stills=[(0.5, still)])
    assert stats["frames"] == 25 and os.path.getsize(still) > 10000
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                            "stream=width,height,nb_read_frames,pix_fmt", "-of", "csv=p=0", out], capture_output=True, text=True)
    assert probe.stdout.strip() == "1080,1920,yuv420p,25"
    assert not [f for f in os.listdir(tmp_path) if f.startswith("seg_")]      # the parts are tidied away
    # the picture is not empty: sky at the top and ground at the bottom have different colours
    from PIL import Image
    img = Image.open(still).convert("RGB")
    top, bottom = img.getpixel((img.width // 2, 20)), img.getpixel((img.width // 2, img.height - 20))
    assert sum(abs(a - b) for a, b in zip(top, bottom)) > 60


def test_quality_inspector_does_not_count_pictures_for_a_3d_video(tmp_path):
    from server.core.video_qa import inspect_video
    folder = tmp_path / "job"
    (folder / "visuals").mkdir(parents=True)
    (folder / "visuals" / "illustration_0_poster.jpg").write_bytes(b"x")
    video = str(folder / "final_podcast_video.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=300:duration=4", "-shortest", "-pix_fmt", "yuv420p", video], check=True)
    before = inspect_video(video, "", "16:9", expect_captions=False)
    assert any("Too few pictures" in c for c in before["critical"])       # one picture only: a real problem for a picture video
    (folder / "visuals" / "cartoon_done.json").write_text(json.dumps({"characters": 3, "scenes": 5, "shots": 24, "duration": 4.0}))
    after = inspect_video(video, "", "16:9", expect_captions=False)
    assert not any("pictures" in c for c in after["critical"]) and "3D cartoon, 3 character(s)" in after["facts"]["animation"]
    (folder / "visuals" / "cartoon_done.json").write_text(json.dumps({"characters": 0, "scenes": 1, "shots": 0, "duration": 4.0}))
    assert inspect_video(video, "", "16:9", expect_captions=False)["critical"]
