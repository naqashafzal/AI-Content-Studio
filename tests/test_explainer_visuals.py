"""Animated explainer: pictures that match the narration, real photos, motion graphics, and the quality gate.

The picture AI, the picture checker and the photo libraries are replaced by fakes: nothing here goes online.
"""
import json
import os
import subprocess
from unittest import mock

import pytest
from PIL import Image

from server.core import free_ai, motion, photo_sources, visuals


def _picture(path, colour=(200, 60, 40), size=(1280, 720)):
    Image.new("RGB", size, colour).save(path)
    return path


def _video_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


# --------------------------------------------------------------------------- numbers on screen
def test_numbers_are_read_for_the_count_up():
    stat = motion.parse_stat("10 billion")
    assert stat["value"] == 10 and stat["suffix"] == " billion"
    assert motion.stat_at("10 billion", stat, 1.0) == "10 billion"
    assert motion.stat_at("10 billion", stat, 0.2) not in ("10 billion", "0 billion")   # it counts up to the value
    assert motion.parse_stat("1,000+ years")["value"] == 1000
    assert motion.format_stat(motion.parse_stat("1,000+ years"), 258) == "258+ years"
    assert motion.parse_stat("2150", years=False)["value"] == 2150        # a ratio counts up ...
    assert motion.parse_stat("1969") is None                               # ... a year is shown as it is
    assert motion.parse_stat("") is None and motion.parse_stat("no number here") is None
    assert motion.parse_stat("3-5 days") is None and motion.parse_stat("12:30") is None


# --------------------------------------------------------------------------- shots follow the sentences
def _timed_words(text, per_word=0.4):
    words, t = [], 0.0
    for w in text.split():
        words.append({"word": w, "start": round(t, 2), "end": round(t + per_word, 2)})
        t += per_word
    return words, t


def test_pictures_change_with_the_sentences():
    text = ("What if the Sun became a monster star tonight? Mercury and Venus would be gone in a moment. "
            "Even Saturn would sit deep inside the star. Subscribe for more experiments like this one.")
    words, total = _timed_words(text)
    shots = visuals.plan_plain_shots(text, words, total, seconds_per_picture=5)
    assert len(shots) == 4
    assert [s["text"].split()[0] for s in shots] == ["What", "Mercury", "Even", "Subscribe"]
    assert shots[0]["start"] == 0 and abs(shots[-1]["end"] - total) < 0.01
    for a, b in zip(shots, shots[1:]):
        assert abs(a["end"] - b["start"]) < 0.01                           # no gaps, no overlaps


def test_a_long_sentence_is_cut_at_a_comma_and_tiny_ones_share_a_picture():
    text = ("The star is so large that light needs nine hours to go around it once, while around our own Sun "
            "the same trip takes only a little more than fourteen seconds. Wow. That is big.")
    words, total = _timed_words(text)
    shots = visuals.plan_plain_shots(text, words, total, seconds_per_picture=5)
    assert shots[0]["text"].endswith("once,")                              # cut at the comma, not mid-phrase
    assert all(s["end"] - s["start"] >= 1.6 for s in shots)                # "Wow." does not get its own picture
    assert " ".join(s["text"] for s in shots) == text


def test_shots_without_word_timings_still_follow_the_sentences():
    shots = visuals.plan_plain_shots("One short line. A second line that is a good deal longer than the first.", [], 20)
    assert len(shots) == 2 and shots[0]["end"] < 10 < shots[1]["end"] == 20


# --------------------------------------------------------------------------- what goes into a picture request
def test_the_style_never_tells_the_picture_ai_to_draw_a_person():
    style = ("flat 2D vector cartoon, simple characters with round heads and expressive faces, bold clean outlines, "
             "bright colours. Recurring character: a curious young man with curly brown hair and a blue hoodie")
    look = visuals.look_only(style)
    assert "bold clean outlines" in look and "bright colours" in look
    for word in ("character", "faces", "heads", "hoodie", "man"):
        assert word not in look.lower()
    assert visuals.look_only("") == visuals.DEFAULT_ILLUSTRATION_STYLE


def test_a_picture_must_show_the_subject_to_be_used():
    good = {"safe": True, "matches": True, "abstract": False, "ugly": False}
    assert free_ai.picture_ok(good)
    assert not free_ai.picture_ok(dict(good, matches=False))               # e.g. only faces for a scene about a star
    assert not free_ai.picture_ok(dict(good, abstract=True))
    assert not free_ai.picture_ok(dict(good, ugly=True))
    assert not free_ai.picture_ok(dict(good, safe=False))


# --------------------------------------------------------------------------- sharp AI -> real photo -> graphic
SCENES = [
    {"kind": "picture", "picture": "a red giant star glowing in deep space", "search": "red giant star",
     "emoji": "⭐", "headline": "A Monster Star", "stat": "", "points": []},
    {"kind": "picture", "picture": "the planet saturn with its rings", "search": "saturn rings",
     "emoji": "🪐", "headline": "Even Saturn Is Gone", "stat": "", "points": []},
    {"kind": "picture", "picture": "quantum foam at the smallest scale", "search": "quantum foam",
     "emoji": "🫧", "headline": "Stranger Still", "stat": "", "points": []},
    {"kind": "number", "picture": "", "search": "", "emoji": "✈️", "headline": "A Long Flight", "stat": "1,000 years",
     "label": "to fly around it", "points": []},
]


def _fake_world(monkeypatch, prompts):
    """A sharp picture AI that draws anything, a checker that accepts only the red giant, a library with only Saturn."""
    monkeypatch.setattr(visuals, "_explainer_scenes", lambda *a, **k: [dict(s) for s in SCENES])
    monkeypatch.setattr(free_ai, "freellmapi_configured", lambda config: True)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "flux_space"})

    def draw(config, prompt, out, aspect, seed=0, **kw):
        prompts.append(prompt)
        _picture(out)
        return "flux_space"

    def check(config, path, topic, want, kids=False):
        ok = "red giant" in want
        return {"safe": True, "matches": ok, "abstract": False, "ugly": False, "reason": "ok" if ok else "shows faces only"}

    def find_photo(config, queries, want, topic, out_path, used=None, kids=False, **kw):
        if "saturn" not in want:
            return None
        _picture(out_path, (20, 30, 90))
        return {"source": "nasa", "title": "Saturn", "page": "https://images.nasa.gov/details/saturn", "reason": "shows Saturn"}

    monkeypatch.setattr(free_ai, "draw_picture", draw)
    monkeypatch.setattr(free_ai, "vision_check", check)
    monkeypatch.setattr(photo_sources, "find_photo", find_photo)


def test_wrong_pictures_are_replaced_by_a_real_photo_or_a_graphic(tmp_path, monkeypatch):
    prompts, logs = [], []
    _fake_world(monkeypatch, prompts)
    text = "A monster star appears. Even Saturn is gone. Stranger things hide inside. Flying around it takes ages."
    words, total = _timed_words(text, per_word=0.5)
    out_dir = tmp_path / "job"
    workdir = out_dir / "visuals"
    out_dir.mkdir()
    config = {"ILLUSTRATION_STYLE": "flat cartoon, simple characters with round heads. Recurring character: a man in a hoodie",
              "VIDEO_ASPECT_RATIO": "9:16"}
    summary = visuals.build_illustrations(None, config, "What if the Sun was the largest star?", [], total, 1080, 1920,
                                          "9:16", str(workdir), str(out_dir / "background.mp4"), logs.append,
                                          output_dir=str(out_dir), script=text, words=words)
    assert "1 real photo(s)" in summary and "1 drawn picture(s)" in summary and "2 animated graphic(s)" in summary
    plan = json.loads((workdir / "scenes.json").read_text(encoding="utf-8"))
    assert [s["kind"] for s in plan] == ["picture", "picture", "icon", "number"]
    assert [s["engine"] for s in plan] == ["flux_space", "nasa", "", ""]
    assert plan[0]["on_topic"] and plan[1]["on_topic"] and plan[2].get("fallback") and not plan[2]["file"]
    assert plan[0]["says"].startswith("A monster star") and plan[1]["start"] > plan[0]["start"]
    # the wrong picture was thrown away, not kept under another name
    assert sorted(p for p in os.listdir(workdir) if p.startswith("illustration_")) == ["illustration_1.png", "illustration_2.png"]
    assert "Saturn" in (out_dir / "photo_credits.txt").read_text(encoding="utf-8")
    # the subject comes first and nobody asked for a person
    assert prompts and all("hoodie" not in p and "characters" not in p and "Recurring" not in p for p in prompts)
    assert any(p.startswith("a red giant star") for p in prompts)
    # the animation covers the whole voice track and left one still per scene
    assert abs(_video_seconds(str(out_dir / "background.mp4")) - total) < 0.2
    assert not [p for p in os.listdir(out_dir) if p.endswith(motion.PART) or p.endswith(".ffmpeg.log")]
    assert all((workdir / f"scene_{i}.png").exists() for i in range(1, 5))
    assert any("real photo" in str(m) for m in logs) and any("animated graphics instead" in str(m) for m in logs)

    report = _report(str(out_dir))
    assert report["facts"]["scenes"] == "2 picture(s), 2 animated graphic(s)"
    assert report["facts"]["pictures_on_topic"] == "2/2"
    assert not _picture_problems(report)
    assert any("no fitting picture" in w for w in report["warnings"])


def test_the_basic_engine_gets_only_a_few_tries(tmp_path, monkeypatch):
    prompts = []
    _fake_world(monkeypatch, prompts)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})
    monkeypatch.setattr(photo_sources, "find_photo", lambda *a, **k: None)
    monkeypatch.setattr(free_ai, "vision_check", lambda *a, **k: {"safe": True, "matches": False, "abstract": False,
                                                                 "ugly": False, "reason": "wrong"})
    many = [dict(SCENES[2], picture=f"mystery thing number {i}", search=f"mystery {i}") for i in range(6)]
    monkeypatch.setattr(visuals, "_explainer_scenes", lambda *a, **k: [dict(s) for s in many])
    monkeypatch.setattr(motion, "render", lambda scenes, out, *a, **k: open(out, "wb").close())
    text = " ".join(f"Sentence number {i} is here now." for i in range(6))
    words, total = _timed_words(text, per_word=0.5)
    visuals.build_illustrations(None, {"BASIC_PICTURE_TRIES": 2}, "topic", [], total, 1080, 1920, "9:16",
                                str(tmp_path / "visuals"), str(tmp_path / "background.mp4"), lambda m: None,
                                output_dir=str(tmp_path), script=text, words=words)
    assert len(prompts) == 2                                               # not one slow wrong picture per scene
    plan = json.loads((tmp_path / "visuals" / "scenes.json").read_text(encoding="utf-8"))
    assert all(s["kind"] == "icon" and s["fallback"] for s in plan)


# --------------------------------------------------------------------------- the animation itself
def _all_kinds(picture):
    return [
        {"kind": "picture", "picture": picture, "emoji": "🌍", "headline": "Our Home", "points": ["Small", "Blue"]},
        {"kind": "number", "stat": "10 billion", "label": "times the Sun", "emoji": "🔥", "headline": "Much Brighter"},
        {"kind": "compare", "small": "Sun", "big": "The Giant", "times": "2150", "emoji": "⚖️", "headline": "How Big?"},
        {"kind": "question", "emoji": "🤔", "headline": "Would Earth Survive?"},
        {"kind": "icon", "emoji": "🚀", "headline": "Far Away"},
        {"kind": "cta", "emoji": "🔔", "headline": "Subscribe For More"},
    ]


@pytest.mark.parametrize("size", [(1080, 1920), (1920, 1080), (1080, 1080)])
def test_every_kind_of_scene_is_animated_in_every_shape(tmp_path, size):
    out = str(tmp_path / "bg.mp4")
    result = motion.render(_all_kinds(_picture(str(tmp_path / "p.png"))), out, size[0], size[1], 4.8,
                           stills_dir=str(tmp_path / "stills"))
    assert result["scenes"] == 6 and result["frames"] == 120
    assert abs(_video_seconds(out) - 4.8) < 0.1
    stills = sorted(os.listdir(tmp_path / "stills"))
    assert len(stills) == 6
    first, later = Image.open(tmp_path / "stills" / "scene_1.png"), Image.open(tmp_path / "stills" / "scene_2.png")
    assert first.size == size
    assert first.tobytes() != later.tobytes()                              # the scenes really differ
    assert len(set(first.resize((32, 32)).convert("L").tobytes())) > 12    # not an empty or single-colour frame


def test_a_missing_picture_becomes_an_icon_and_a_stop_leaves_no_broken_video(tmp_path):
    out = str(tmp_path / "bg.mp4")
    motion.render([{"kind": "picture", "picture": str(tmp_path / "gone.png"), "emoji": "⭐", "headline": "Still Fine"}],
                  out, 1080, 1920, 1.2)
    assert os.path.getsize(out) > 1000
    os.remove(out)
    with pytest.raises(InterruptedError):
        motion.render(_all_kinds(_picture(str(tmp_path / "p.png"))), out, 1080, 1920, 3.0, stop=lambda: True)
    assert os.listdir(tmp_path) == ["p.png"]


def test_story_pictures_are_shown_full_screen(tmp_path):
    out = str(tmp_path / "bg.mp4")
    scenes = [{"kind": "picture", "picture": _picture(str(tmp_path / "a.png"), (220, 40, 40))},
              {"kind": "picture", "picture": None},                       # keeps the picture before it
              {"kind": "picture", "picture": _picture(str(tmp_path / "b.png"), (40, 40, 220))}]
    motion.render(scenes, out, 1280, 720, 3.0, cards=False, stills_dir=str(tmp_path / "stills"))
    assert abs(_video_seconds(out) - 3.0) < 0.1
    red = Image.open(tmp_path / "stills" / "scene_1.png").getpixel((640, 360))
    blue = Image.open(tmp_path / "stills" / "scene_3.png").getpixel((640, 360))
    assert red[0] > 150 > red[2] and blue[2] > 150 > blue[0]


# --------------------------------------------------------------------------- the quality gate
def _report(folder, plan=None, checks=None):
    from server.core.video_qa import inspect_video
    os.makedirs(os.path.join(folder, "visuals"), exist_ok=True)
    if plan is not None:
        with open(os.path.join(folder, "visuals", "scenes.json"), "w", encoding="utf-8") as f:
            json.dump(plan, f)
    if checks is not None:
        with open(os.path.join(folder, "visuals", "picture_checks.json"), "w", encoding="utf-8") as f:
            json.dump({"checks": checks, "rejected_unsafe": 0}, f)
    video = os.path.join(folder, "v.mp4")
    open(video, "wb").close()
    with mock.patch("server.core.video_qa._probe", return_value={"format": {"duration": "40"}, "streams": []}):
        return inspect_video(video, "", "9:16", expect_captions=False)


def _picture_problems(report):
    """The serious problems about the pictures (the fake video file itself has no tracks: those lines are not ours)."""
    return [c for c in report["critical"] if "track in the video" not in c]


def test_off_topic_pictures_block_the_upload(tmp_path):
    """The video that started this: eleven pictures of faces for a script about a star. It must not pass."""
    wrong = {str(i): {"safe": True, "matches": False, "abstract": False, "reason": "faces"} for i in range(1, 12)}
    report = _report(str(tmp_path / "old"), checks=wrong)
    assert not report["ok"] and any("Only 0 of 11 pictures" in c for c in report["critical"])
    good = {str(i): {"safe": True, "matches": True, "abstract": False, "ugly": False} for i in range(1, 9)}
    good["9"] = {"safe": True, "matches": False, "abstract": False, "ugly": False}
    report = _report(str(tmp_path / "new"), checks=good)
    assert not _picture_problems(report) and report["facts"]["pictures_on_topic"] == "8/9"


def test_graphics_count_as_scenes_but_missing_pictures_do_not_pass(tmp_path):
    def scene(kind, file="", fallback=False):
        return {"kind": kind, "file": file, "on_topic": True if file else None, **({"fallback": True} if fallback else {})}
    fine = [scene("picture", "illustration_1.png"), scene("number"), scene("picture", "illustration_3.png"),
            scene("question"), scene("cta")]
    report = _report(str(tmp_path / "fine"), plan=fine)
    assert report["facts"]["scenes"] == "2 picture(s), 3 animated graphic(s)"
    assert not _picture_problems(report)                                   # planned graphics are not "missing pictures"
    icons = [scene("picture", "illustration_1.png")] + [scene("icon", fallback=True) for _ in range(4)] + [scene("cta")]
    report = _report(str(tmp_path / "icons"), plan=icons)
    assert any("only 1 of 5 picture scenes" in c for c in _picture_problems(report))


def test_the_thumbnail_uses_an_on_topic_picture(tmp_path):
    from server.core.autopilot import ThumbnailArtist
    folder = tmp_path / "visuals"
    folder.mkdir()
    for n in (1, 2, 10):
        _picture(str(folder / f"illustration_{n}.png"))
    assert ThumbnailArtist.pictures(str(tmp_path)) == ["illustration_1.png", "illustration_2.png", "illustration_10.png"]
    (folder / "scenes.json").write_text(json.dumps([
        {"kind": "number", "file": ""},
        {"kind": "picture", "file": "illustration_2.png", "on_topic": False},
        {"kind": "picture", "file": "illustration_10.png", "on_topic": True},
        {"kind": "picture", "file": "illustration_7.png", "on_topic": True}]))     # this file does not exist
    assert ThumbnailArtist.pictures(str(tmp_path)) == ["illustration_10.png", "illustration_2.png"]


# --------------------------------------------------------------------------- the planner's search phrases
class _Planner:
    """A text AI that first gives every shot the same search phrase, and is then asked again."""
    def __init__(self, second):
        self.second, self.asked = second, []

    def _generate_text(self, prompt, as_json=False):
        self.asked.append(prompt)
        if len(self.asked) == 1:
            return json.dumps([{"kind": "picture", "picture": f"a red giant star, view {i}", "search": "red supergiant star",
                                "headline": "A Star"} for i in range(5)])
        return json.dumps(self.second)


def test_one_search_phrase_for_every_shot_is_asked_again():
    shots = [{"text": t, "start": i * 4.0, "end": i * 4.0 + 4} for i, t in enumerate(
        ["A star swallows everything.", "It reaches Saturn.", "Jupiter is buried inside.", "It is huge.", "Mars is gone too."])]
    planner = _Planner([{"search": "Saturn"}, {"search": "Jupiter"}, {"search": ""}, {"search": "Mars"}])
    scenes = visuals._explainer_scenes(planner, "the largest star", shots, "", True)
    assert len(planner.asked) == 2 and "It reaches Saturn." in planner.asked[1]
    assert "A star swallows everything." not in planner.asked[1]           # the opening shot keeps the main subject
    assert [s["search"] for s in scenes] == ["red supergiant star", "Saturn", "Jupiter", "red supergiant star", "Mars"]
    assert scenes[1]["search2"] == "red supergiant star" and scenes[3]["search2"] == ""


def test_two_scenes_never_get_the_same_photo(tmp_path, monkeypatch):
    """Both scenes like photo 1 best; the second one must take another photo, not give up."""
    cands = [{"id": f"nasa:{n}", "source": "nasa", "title": f"Star {n}", "thumb": f"t{n}", "url": f"u{n}",
              "page": f"https://example.org/{n}"} for n in range(1, 4)]
    monkeypatch.setattr(photo_sources, "search", lambda q, space=False, limit=8: [dict(c) for c in cands])
    monkeypatch.setattr(photo_sources, "_fetch_image", lambda source, url, *a, **k: Image.new("RGB", (800, 600), (90, 20, 20)))
    monkeypatch.setattr(photo_sources, "_nasa_full_url", lambda c: c["url"])
    monkeypatch.setattr(free_ai, "vision_pick", lambda *a, **k: {"best": 1, "reason": "a star"})
    used = set()
    first = photo_sources.find_photo({}, ["star"], "star", "stars", str(tmp_path / "a.png"), used)
    second = photo_sources.find_photo({}, ["star"], "star", "stars", str(tmp_path / "b.png"), used)
    assert first["title"] == "Star 1" and second["title"] == "Star 2" and used == {"nasa:1", "nasa:2"}


def test_a_cut_off_checker_answer_is_still_read():
    assert free_ai._loose_json('```json\n{"best": 6, "reason": "stunning view') == {"best": 6, "reason": "stunning view"}
    assert free_ai._loose_json('{"safe": true, "matches": false, "abstr') == {"safe": True, "matches": False}
    assert free_ai._loose_json("sorry, I cannot see the picture") == {}


def test_the_frame_leaves_room_for_two_caption_lines():
    """Measured on a real Short: a second caption line starts at y=1285 of 1920. The frame must end above it."""
    for card_height in (120, 190, 240):
        box = motion.Layout(1080, 1920, [card_height], True).box
        assert box[3] <= 1262 and box[1] - 34 - card_height >= 60          # and the card stays on the screen
    assert motion.Layout(1080, 1080, [170], True).box[3] <= 760


class _OnePlan:
    def __init__(self, plan):
        self.plan = plan

    def _generate_text(self, prompt, as_json=False):
        return json.dumps(self.plan)


def test_a_comparison_is_not_shown_twice_or_with_an_unreadable_number():
    def shot(i, text):
        return {"text": text, "start": i * 4.0, "end": i * 4.0 + 4}
    shots = [shot(0, "A huge star."), shot(1, "Its radius is 2,150 times the Sun's."),
             shot(2, "Its width is 2,150 times the Sun's."), shot(3, "Its volume is ten billion times greater."),
             shot(4, "Saturn is far."), shot(5, "Jupiter too."), shot(6, "Mars also."), shot(7, "And Earth."),
             shot(8, "Venus as well."), shot(9, "Then Mercury."), shot(10, "The end.")]
    plan = [{"kind": "picture", "picture": f"thing {i}", "search": f"thing {i}", "headline": "Title"} for i in range(11)]
    plan[1].update(kind="compare", small="Sun", big="The Giant", times="2150", stat="2,150x")
    plan[2].update(kind="compare", small="Sun", big="The Giant", times="2150", stat="2,150x")
    plan[3].update(kind="compare", small="Sun", big="The Giant", times="10000000000", stat="10 billion")
    scenes = visuals._explainer_scenes(_OnePlan(plan), "the largest star", shots, "", True)
    assert [s["kind"] for s in scenes[:4]] == ["picture", "compare", "number", "number"]
    assert scenes[3]["stat"] == "10 billion" and scenes[3]["label"] == "× Sun"


# --------------------------------------------------------------------------- photo libraries: pace and memory
class _Answer:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code, self._data, self.headers, self.ok = status, data, headers or {}, status == 200

    def json(self):
        if self._data is None:
            raise ValueError("not json")
        return self._data

    def close(self):
        pass


def _wiki_page(title, licence="Public domain", width=2000, mime="image/jpeg"):
    name = title.replace(" ", "_")
    return {"title": f"File:{title}", "pageid": abs(hash(title)) % 10 ** 6, "imageinfo": [{
        "width": width, "height": 1200, "mime": mime, "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{name}",
        "url": f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{name}",
        "thumburl": f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{name}/500px-{name}",
        "extmetadata": {"LicenseShortName": {"value": licence}}}]}


@pytest.fixture
def quiet_libraries(monkeypatch):
    """A fresh memory and no real waiting."""
    monkeypatch.setattr(photo_sources, "_memory", photo_sources.collections.OrderedDict())
    monkeypatch.setattr(photo_sources, "_api_times", photo_sources.collections.deque())
    monkeypatch.setattr(photo_sources, "_pause_until", {})
    monkeypatch.setattr(photo_sources, "_contact", "")
    naps = []
    monkeypatch.setattr(photo_sources.time, "sleep", naps.append)
    return naps


def test_wikipedia_article_pictures_are_free_ones_in_allowed_sizes(monkeypatch, quiet_libraries):
    calls = []
    pages = {"1": _wiki_page("Tsunami wave 2004.jpg"), "2": _wiki_page("Tsunami map.png"),
             "3": _wiki_page("Wave at sea.jpg", licence="CC BY-SA 4.0"), "4": _wiki_page("Small tsunami.jpg", width=640),
             "5": _wiki_page("Harbour after the tsunami.jpg", width=1100)}

    def get(url, timeout=0, headers=None, **kw):
        calls.append((url, headers["User-Agent"], kw.get("params", {}).get("titles")))
        return _Answer(data={"batchcomplete": "", "query": {"pages": pages}})
    monkeypatch.setattr(photo_sources.requests, "get", get)
    found = photo_sources.wikipedia_candidates("tsunami")
    assert [c["title"] for c in found] == ["Harbour after the tsunami", "Tsunami wave 2004"]   # no map, no CC BY-SA, no small file
    assert found[0]["url"].endswith("/960px-Harbour_after_the_tsunami.jpg")     # never the original file
    assert found[1]["url"].endswith("/1280px-Tsunami_wave_2004.jpg") and found[1]["source"] == "wikipedia"
    assert calls[0][2] == "tsunami" and "@" not in calls[0][1] and "http" not in calls[0][1]   # no contact is sent
    photo_sources.wikipedia_candidates("Tsunami")
    assert len(calls) == 1                                                  # the answer is remembered


def test_wikimedia_requests_stay_under_ten_a_minute(monkeypatch, quiet_libraries):
    clock = [1000.0]
    monkeypatch.setattr(photo_sources.time, "time", lambda: clock[0])
    monkeypatch.setattr(photo_sources.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    sent = []

    def get(url, timeout=0, headers=None, **kw):
        sent.append(clock[0])
        clock[0] += 0.3
        return _Answer(data={"batchcomplete": ""})
    monkeypatch.setattr(photo_sources.requests, "get", get)
    for n in range(20):
        photo_sources.wikipedia_candidates(f"subject {n}")
    assert len(sent) == 20
    for i in range(len(sent)):
        assert sum(1 for t in sent if sent[i] <= t < sent[i] + 60) <= 9     # Wikimedia allows 10 without a contact
    photo_sources.set_contact("not a contact")
    assert photo_sources._user_agent() == photo_sources.USER_AGENT
    photo_sources.set_contact("https://example.org/videos")                 # only when the owner chooses to give one
    assert "https://example.org/videos" in photo_sources._user_agent()


def test_a_short_break_is_waited_out_and_a_busy_search_is_asked_again(monkeypatch, quiet_libraries):
    answers = [_Answer(429, headers={"retry-after": "28"}),
               _Answer(data={"error": {"code": "cirrussearch-too-busy-error"}}),
               _Answer(data={"batchcomplete": "", "query": {"pages": {"1": dict(_wiki_page("Deep sea vent.jpg"), index=1)}}})]
    monkeypatch.setattr(photo_sources.requests, "get", lambda *a, **k: answers.pop(0))
    found = photo_sources.commons_candidates("deep sea vent")
    assert [c["title"] for c in found] == ["Deep sea vent"] and not answers
    assert 29 in quiet_libraries and not photo_sources._paused("commons")


def test_wikimedia_is_asked_only_when_the_other_libraries_found_too_little(monkeypatch, quiet_libraries):
    asked = []

    def library(name, count):
        def find(query, limit=5):
            asked.append(name)
            return [{"id": f"{name}:{query}:{n}", "source": name, "title": f"{name} {n}", "thumb": "t", "url": "u",
                     "page": "p"} for n in range(count)]
        return find
    for name, count in (("nasa", 5), ("inaturalist", 0), ("wikipedia", 2), ("commons", 3), ("openverse", 1)):
        monkeypatch.setattr(photo_sources, f"{name}_candidates", library(name, count))
    assert len(photo_sources.search("Saturn")) == 5 and sorted(asked) == ["inaturalist", "nasa"]   # a space subject
    asked.clear()
    found = photo_sources.search("energy drink")
    assert sorted(asked) == ["commons", "inaturalist", "nasa", "wikipedia"]     # NASA gave only its 3 backups
    assert {c["source"] for c in found} == {"nasa", "wikipedia", "commons"}


# --------------------------------------------------------------------------- no unchecked or basic pictures
def _run_plain(tmp_path, monkeypatch, config, scenes=None):
    monkeypatch.setattr(motion, "render", lambda sc, out, *a, **k: open(out, "wb").close())
    if scenes is not None:
        monkeypatch.setattr(visuals, "_explainer_scenes", lambda *a, **k: [dict(s) for s in scenes])
    text = "A monster star appears. Even Saturn is gone. Stranger things hide inside. Flying around it takes ages."
    words, total = _timed_words(text, per_word=0.5)
    logs = []
    visuals.build_illustrations(None, config, "topic", [], total, 1080, 1920, "9:16", str(tmp_path / "visuals"),
                                str(tmp_path / "background.mp4"), logs.append, output_dir=str(tmp_path), script=text,
                                words=words)
    return json.loads((tmp_path / "visuals" / "scenes.json").read_text(encoding="utf-8")), logs


def test_an_explainer_does_not_use_the_basic_picture_engine_unless_asked(tmp_path, monkeypatch):
    prompts = []
    _fake_world(monkeypatch, prompts)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})
    monkeypatch.setattr(free_ai, "vision_check", lambda *a, **k: {"safe": True, "matches": True, "abstract": False,
                                                                 "ugly": False, "reason": "fine"})
    plan, _ = _run_plain(tmp_path, monkeypatch, {})
    assert prompts == []                                                    # nothing was drawn by the basic engine
    assert [s["engine"] for s in plan] == ["", "nasa", "", ""]              # the real photo is still used
    assert plan[0]["kind"] == "icon" and plan[0]["fallback"]


def test_a_basic_drawing_that_could_not_be_checked_is_never_used(tmp_path, monkeypatch):
    prompts = []
    _fake_world(monkeypatch, prompts)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})
    monkeypatch.setattr(photo_sources, "find_photo", lambda *a, **k: None)

    def draw(config, prompt, out, aspect, seed=0, **kw):
        prompts.append(prompt)
        _picture(out)
        return "pollinations"

    def busy(*a, **k):
        raise RuntimeError("vision check failed (HTTP 429: all vision-capable models are busy)")
    monkeypatch.setattr(free_ai, "draw_picture", draw)
    monkeypatch.setattr(free_ai, "vision_check", busy)
    plan, logs = _run_plain(tmp_path, monkeypatch, {"BASIC_PICTURE_TRIES": 3})
    assert len(prompts) == 3 and not any(s["file"] for s in plan)           # drawn, but thrown away unchecked
    assert not [p for p in os.listdir(tmp_path / "visuals") if p.startswith("illustration_")]
    assert any("Picture Checker did not answer" in str(m) for m in logs)


def test_photos_are_not_used_when_the_checker_is_busy(tmp_path, monkeypatch):
    prompts = []
    _fake_world(monkeypatch, prompts)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})

    def busy(*a, **k):
        raise photo_sources.CheckerBusy("no answer")
    monkeypatch.setattr(photo_sources, "find_photo", busy)
    plan, logs = _run_plain(tmp_path, monkeypatch, {})
    assert not any(s["file"] for s in plan) and all(s["kind"] in ("icon", "number") for s in plan)
    assert any("did not answer for 3 picture(s)" in str(m) for m in logs)


@pytest.fixture
def fresh_checker(monkeypatch):
    monkeypatch.setattr(free_ai, "_vision_rest", {})
    monkeypatch.setattr(free_ai, "_vision_fails", [0])
    monkeypatch.setattr(free_ai, "_vision_down", [0.0])
    monkeypatch.setattr(free_ai, "record_usage", lambda *a, **k: None)
    naps = []
    monkeypatch.setattr(free_ai.time, "sleep", naps.append)
    return naps


class _Reply:
    def __init__(self, status, content=""):
        self.status_code, self.text, self._content = status, "busy", content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}], "usage": {"total_tokens": 900}}


def test_the_checker_asks_the_second_free_gateway_when_the_first_is_busy(monkeypatch, fresh_checker):
    asked = []

    def post(url, timeout=0, json=None, headers=None):
        asked.append((url.split("/")[2], json["model"], json["stream"]))
        return _Reply(429) if "3011" in url else _Reply(200, '{"best": 2, "reason": "shows Saturn"}')
    monkeypatch.setattr(free_ai.requests, "post", post)
    config = {"FREELLMAPI_API_KEY": "x", "FREELLMAPI_BASE_URL": "http://127.0.0.1:3011/v1", "OMNIROUTE_API_KEY": "y",
              "OMNIROUTE_BASE_URL": "http://127.0.0.1:20128/api/v1",
              "OMNIROUTE_MODEL": "gemini/gemini-3.5-flash, mistral/mistral-medium-latest"}
    assert [r[3] for r in free_ai.vision_routes(config)] == ["auto", "gemini/gemini-3.5-flash"]   # only models that see
    assert free_ai.vision_pick(config, b"jpeg", 3, "planets", "Saturn") == {"best": 2, "reason": "shows Saturn"}
    assert asked == [("127.0.0.1:3011", "auto", False), ("127.0.0.1:20128", "gemini/gemini-3.5-flash", False)]
    asked.clear()
    free_ai.vision_pick(config, b"jpeg", 3, "planets", "Saturn")
    assert asked == [("127.0.0.1:20128", "gemini/gemini-3.5-flash", False)]    # the busy gateway rests for a while


def test_a_checker_that_is_down_does_not_hold_up_the_video(monkeypatch, fresh_checker):
    calls = []

    def post(*a, **k):
        calls.append(1)
        return _Reply(503)
    monkeypatch.setattr(free_ai.requests, "post", post)
    config = {"FREELLMAPI_API_KEY": "x", "FREELLMAPI_BASE_URL": "http://127.0.0.1:3011/v1"}
    for _ in range(2):
        with pytest.raises(RuntimeError):
            free_ai.vision_pick(config, b"jpeg", 3, "planets", "Saturn")
    assert len(calls) == 6                                                  # three rounds each, with short waits
    with pytest.raises(RuntimeError, match="pausing the checker"):
        free_ai.vision_pick(config, b"jpeg", 3, "planets", "Saturn")
    assert len(calls) == 6                                                  # now it gives up at once for ten minutes


def test_a_scene_about_people_in_general_never_gets_a_photo_of_a_real_person(tmp_path, monkeypatch):
    """"tall person" once brought the photo of a man speaking at a conference. Such phrases are not searched."""
    for phrase in ("person", "tall person", "a very tall man", "human", "Human Body", "people", "giant you", "children"):
        assert visuals._PERSON_ONLY.match(phrase), phrase
    for phrase in ("human skeleton", "human heart", "astronaut helmet", "manta ray", "body armor", "Saturn", "baby elephant"):
        assert not visuals._PERSON_ONLY.match(phrase), phrase
    assert visuals.photo_phrases({"search": "tall person", "search2": "doorway"}) == ["doorway"]
    asked, prompts = [], []
    _fake_world(monkeypatch, prompts)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})

    def find_photo(config, queries, want, *a, **k):
        asked.append(want)
        return None
    monkeypatch.setattr(photo_sources, "find_photo", find_photo)
    scenes = [dict(SCENES[0], search="tall person", search2="human"), dict(SCENES[1], search="person", search2="human skeleton"),
              dict(SCENES[2]), dict(SCENES[3])]
    plan, _ = _run_plain(tmp_path, monkeypatch, {}, scenes)
    assert sorted(asked) == ["human skeleton", "quantum foam"]             # no search for "tall person" / "human"
    assert plan[0]["kind"] == "icon" and not plan[0]["file"]


# --------------------------------------------------------------------------- narrated storyboards (Director Mode)
def _narrated_board(layout=""):
    from server.core import storyboard
    board = storyboard.normalise({"title": "Will AI take over?", "style": "cinematic documentary illustration", "scenes": [
        {"title": "Scene 1", "visual": "Macro shot of a glowing server rack pulsing with blue light",
         "search": "glowing server room fiber optic neon", "narration": "The real takeover is already happening in silence."},
        {"title": "Scene 2", "visual": "A dim trading floor under streams of digital code",
         "search": "stock trading floor code", "narration": "Algorithms are quietly reshaping the global markets."}]})
    if layout:
        board["layout"] = layout
    return board


class _ShotPlanner:
    """The text AI: one picture idea, headline, emoji and photo search words per shot."""
    def __init__(self, answer=True):
        self.answer, self.prompts = answer, []

    def _generate_text(self, prompt, as_json=False):
        self.prompts.append(prompt)
        if not self.answer:
            raise RuntimeError("busy")
        count = int(__import__("re").search(r"exactly (\d+) objects", prompt).group(1))
        ideas = [("a server rack in a data hall", "server room", "data center", "🖥️", "Quiet Machines"),
                 ("a stock exchange hall with screens", "stock exchange", "trading floor", "📈", "Markets Rewired")]
        return json.dumps([{"picture": ideas[i % 2][0], "search": ideas[i % 2][1], "search2": ideas[i % 2][2],
                            "emoji": ideas[i % 2][3], "headline": ideas[i % 2][4], "stat": "", "characters": []}
                           for i in range(count)])


def _run_board(tmp_path, monkeypatch, board, planner, photo_for=("server",), config=None):
    """The sharp picture AI is out of quota (as on most days); the photo library has only what photo_for names."""
    searched = []
    monkeypatch.setattr(motion, "render", lambda sc, out, *a, **k: open(out, "wb").close())
    monkeypatch.setattr(free_ai, "freellmapi_configured", lambda config: True)
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})
    monkeypatch.setattr(free_ai, "draw_picture", mock.Mock(side_effect=AssertionError("the basic engine is not used")))

    def find_photo(config, queries, want, topic, out_path, used=None, kids=False, **kw):
        searched.append(queries[0])
        if not any(word in queries[0] for word in photo_for):
            return None
        _picture(out_path, (20, 30, 90))
        return {"source": "commons", "title": queries[0], "page": "https://commons.wikimedia.org/x", "reason": "fits"}

    monkeypatch.setattr(photo_sources, "find_photo", find_photo)
    logs = []
    summary = visuals.build_illustrations(planner, dict(config or {}, STORYBOARD=board), board["title"], [], 12.0, 1920, 1080,
                                          "16:9", str(tmp_path / "visuals"), str(tmp_path / "background.mp4"), logs.append,
                                          output_dir=str(tmp_path))
    return json.loads((tmp_path / "visuals" / "scenes.json").read_text(encoding="utf-8")), searched, logs, summary


def test_a_storyboard_scene_without_a_picture_gets_a_real_photo_or_a_graphic(tmp_path, monkeypatch):
    planner = _ShotPlanner()
    plan, searched, logs, summary = _run_board(tmp_path, monkeypatch, _narrated_board("cards"), planner)
    assert "search" in planner.prompts[0] and "headline" in planner.prompts[0]
    assert "server room" in searched and not any(q.lower().startswith("scene") for q in searched)
    by_scene = {s["search"]: s for s in plan}
    assert by_scene["server room"]["engine"] == "commons" and by_scene["server room"]["kind"] == "picture"
    assert by_scene["stock exchange"]["kind"] == "icon" and by_scene["stock exchange"]["fallback"]
    assert by_scene["stock exchange"]["headline"] == "Markets Rewired" and by_scene["stock exchange"]["emoji"]
    assert "real photo(s)" in summary and "animated graphic(s)" in summary


def test_a_storyboard_video_is_never_left_with_a_plain_background(tmp_path, monkeypatch):
    # nothing can be drawn and no photo fits: every scene is an animated graphic with its headline (no VisualsError,
    # which would end as the plain colour background), also when the storyboard asked for full-screen pictures
    plan, _, logs, summary = _run_board(tmp_path, monkeypatch, _narrated_board(), _ShotPlanner(), photo_for=())
    assert plan and all(s["kind"] == "icon" and s["headline"] for s in plan)
    assert any("animated graphics" in str(m) for m in logs) and "animated graphic(s)" in summary


def test_the_directors_own_search_words_are_used_when_the_text_ai_is_busy(tmp_path, monkeypatch):
    plan, searched, _, _ = _run_board(tmp_path, monkeypatch, _narrated_board("cards"), _ShotPlanner(answer=False),
                                      photo_for=("server", "stock"))
    assert searched and all(q.split()[0] in ("server", "stock") for q in searched)   # not "Scene 1"
    assert all(s["engine"] == "commons" for s in plan if s["kind"] == "picture") and any(s["file"] for s in plan)


def test_a_story_with_drawn_characters_still_needs_the_picture_ai(tmp_path, monkeypatch):
    from server.core import storyboard
    board = storyboard.normalise({"title": "Toto", "characters": [{"name": "Toto", "look": "a small blue robot"}],
                                  "scenes": [{"title": "Scene 1", "visual": "Toto waves", "lines": [
                                      {"speaker": "Toto", "text": "Hello, I am Toto and I like the rain."}]}]})
    monkeypatch.setattr(motion, "render", lambda sc, out, *a, **k: open(out, "wb").close())
    monkeypatch.setattr(free_ai, "picture_engine_status", lambda config: {"active": "pollinations"})
    monkeypatch.setattr(free_ai, "draw_picture", mock.Mock(side_effect=RuntimeError("No picture engine answered.")))
    monkeypatch.setattr(visuals.time, "sleep", lambda s: None)
    with pytest.raises(visuals.VisualsError):
        visuals.build_illustrations(_ShotPlanner(), {"STORYBOARD": board}, "Toto", [], 6.0, 1920, 1080, "16:9",
                                    str(tmp_path / "visuals"), str(tmp_path / "background.mp4"), lambda m: None,
                                    output_dir=str(tmp_path))


def test_a_changed_scene_gets_a_new_picture_and_the_others_keep_theirs(tmp_path, monkeypatch):
    board = _narrated_board("cards")
    _, first, _, _ = _run_board(tmp_path, monkeypatch, board, _ShotPlanner(), photo_for=("server", "stock"))
    assert len(first) >= 2
    # nothing changed: "Make Video Again" finds no picture twice
    _, again, _, _ = _run_board(tmp_path, monkeypatch, board, _ShotPlanner(), photo_for=("server", "stock"))
    assert again == []
    # the second scene was rewritten on the storyboard: only its pictures are looked for again
    board["scenes"][1]["visual"] = "A crowded stock exchange hall seen from above"
    plan, changed, _, _ = _run_board(tmp_path, monkeypatch, board, _ShotPlanner(), photo_for=("server", "stock"))
    assert changed and all("stock" in q for q in changed)
    assert all(s["file"] and s["engine"] == "commons" for s in plan)
