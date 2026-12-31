"""The daily plan (N videos + a short film, then extras while free tokens are left), the upload queue that
waits and retries by itself, an expired YouTube sign-in, and the writers of animated scripts."""
import json
import time
from unittest import mock

import pytest

from server.core import animation_writer as aw
from server.core import autopilot as ap
from server.core import free_ai
from server.core.cartoon3d import director


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(free_ai, "USAGE_FILE", tmp_path / "ai_usage.json")
    monkeypatch.setattr(ap, "STORE_FILE", tmp_path / "autopilot.json")
    monkeypatch.setattr(ap, "YT_STATE_FILE", tmp_path / "youtube_state.json")
    monkeypatch.setattr(ap, "SOURCES_DIR", tmp_path / "sources")
    monkeypatch.setattr(ap, "_fix_stale_episodes", lambda: None)
    monkeypatch.setattr(ap, "kick_uploads", lambda: None)
    ap._plan_note.update(text="", at=0)
    return tmp_path


def _channel(name, fmt="Infographic Explainer", length="Short (YouTube Short, ~45 s)", per_day=1, upload="private"):
    ch = ap.create_channel(f"idea of {name}", fmt, length, videos_per_day=per_day, upload=upload, name=name)
    return ap.update_channel(ch["id"], active=True, bible={"channel_name": name, "content_pillars": ["a"]})


def _queue_recorder(monkeypatch, status="done"):
    made = []

    def fake(channel_id, trigger="schedule", topic=""):
        ep = ap._new_episode(channel_id, f"job-{len(made)}", trigger)
        ap.update_episode(ep["id"], status=status, finished_at=time.time())
        made.append((channel_id, trigger))
        return ep
    monkeypatch.setattr(ap, "queue_episode", fake)
    return made


PLAN = {"AUTOPILOT_DAILY_TOKEN_BUDGET": 50_000_000, "AUTOPILOT_DAILY_VIDEOS": 10, "AUTOPILOT_DAILY_MOVIES": 1,
        "AUTOPILOT_USE_ALL_TOKENS": False}


# ----------------------------------------------------------------------------- the daily plan
def test_daily_plan_makes_ten_videos_and_one_film(store, monkeypatch):
    a = _channel("What If", per_day=3)
    b = _channel("Kids", fmt="Kids Learning", per_day=2)
    film = _channel("Films", fmt="Short Movie", length="Medium (~3 min)")
    assert film["length"] == ap.MOVIE_LENGTH                       # a film channel always makes films
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN))
    made = _queue_recorder(monkeypatch)
    for _ in range(40):
        ap.scheduler_tick()
    assert len(made) == 11
    by_channel = {cid: sum(1 for c, _ in made if c == cid) for cid in (a["id"], b["id"], film["id"])}
    assert by_channel[film["id"]] == 1
    assert by_channel[a["id"]] == 6 and by_channel[b["id"]] == 4   # shared 3 : 2, like their "videos per day"
    assert made[2][0] == film["id"]                                # the film comes after the first two videos
    progress = ap.plan_progress(dict(PLAN))
    assert progress["videos_made"] == 10 and progress["movies_made"] == 1 and progress["left"] == 0
    assert "complete" in progress["note"]


def test_videos_started_by_hand_come_on_top_of_the_plan(store, monkeypatch):
    a = _channel("What If")
    config = dict(PLAN, AUTOPILOT_DAILY_VIDEOS=3, AUTOPILOT_DAILY_MOVIES=0, AUTOPILOT_MAX_VIDEOS_PER_DAY=6)
    monkeypatch.setattr(ap, "load_config", lambda: dict(config))
    for i in range(4):                                             # the owner pressed "Make a video now" four times
        ep = ap._new_episode(a["id"], f"hand-{i}", "manual")
        ap.update_episode(ep["id"], status="done", finished_at=time.time())
    made = _queue_recorder(monkeypatch)
    for _ in range(20):
        ap.scheduler_tick()
    assert len(made) == 3                                          # the plan still makes its own three
    progress = ap.plan_progress(dict(config))
    assert progress["videos_made"] == 3 and progress["manual"] == 4 and progress["left"] == 0


def test_extra_videos_while_tokens_are_left_but_not_past_the_limit(store, monkeypatch):
    _channel("What If", upload="off")
    config = dict(PLAN, AUTOPILOT_DAILY_VIDEOS=2, AUTOPILOT_DAILY_MOVIES=0, AUTOPILOT_USE_ALL_TOKENS=True,
                  AUTOPILOT_MAX_VIDEOS_PER_DAY=5)
    monkeypatch.setattr(ap, "load_config", lambda: dict(config))
    made = _queue_recorder(monkeypatch)
    for _ in range(20):
        ap.scheduler_tick()
    assert [t for _, t in made] == ["schedule", "schedule", "extra", "extra", "extra"]


def test_no_extra_videos_while_youtube_is_behind(store, monkeypatch, tmp_path):
    ch = _channel("What If", upload="private")
    config = dict(PLAN, AUTOPILOT_DAILY_VIDEOS=1, AUTOPILOT_DAILY_MOVIES=0, AUTOPILOT_USE_ALL_TOKENS=True)
    monkeypatch.setattr(ap, "load_config", lambda: dict(config))
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    yesterday = time.time() - 86400 * 1.5
    for i in range(5):                                             # five finished videos still wait for YouTube
        ep = ap._new_episode(ch["id"], f"old-{i}", "schedule")
        ap.update_episode(ep["id"], status="done", video_path=str(video), upload_wanted="video", upload_by="auto")
        data = ap._load()
        data["episodes"][-1]["created_at"] = yesterday
        ap._save(data)
    made = _queue_recorder(monkeypatch)
    for _ in range(6):
        ap.scheduler_tick()
    assert [t for _, t in made] == ["schedule"]                    # today's video, but no extras
    assert "waiting for YouTube" in ap.plan_progress(dict(config))["note"]


def test_plan_stops_when_tokens_are_used_up(store, monkeypatch):
    _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN, AUTOPILOT_DAILY_TOKEN_BUDGET=20_000))
    monkeypatch.setattr(ap, "queue_episode", lambda *a, **k: pytest.fail("must not queue"))
    free_ai.record_usage("FreeLLMAPI", 19_000)
    ap.scheduler_tick()
    assert "tokens are used up" in ap.plan_progress(dict(PLAN))["note"]


def test_failures_in_a_row_make_the_plan_wait(store, monkeypatch):
    _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN))
    made = _queue_recorder(monkeypatch, status="failed")
    for _ in range(10):
        ap.scheduler_tick()
    assert len(made) == 2                                          # two failures, then it waits instead of failing all day
    assert "failed" in ap._plan_note["text"]


def test_switch_off_makes_nothing(store, monkeypatch):
    _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN, AUTOPILOT_ENABLED=False))
    monkeypatch.setattr(ap, "queue_episode", lambda *a, **k: pytest.fail("must not queue"))
    ap.scheduler_tick()


def test_without_a_daily_plan_channels_keep_their_own_count(store, monkeypatch):
    ch = _channel("What If", per_day=2)
    monkeypatch.setattr(ap, "load_config", lambda: {"AUTOPILOT_DAILY_TOKEN_BUDGET": 50_000_000})
    made = _queue_recorder(monkeypatch)
    for _ in range(6):
        ap.update_channel(ch["id"], next_run=0)
        ap.scheduler_tick()
    assert len(made) == 2


def test_looks_take_turns_unless_the_channel_chooses():
    assert [ap.look_for_channel({}, n) for n in range(4)] == ["3d", "2d", "3d", "2d"]
    assert ap.look_for_channel({"visuals": "pictures"}, 3) == "pictures"
    assert ap.look_for_channel({"visuals": "2d"}, 0) == "2d"
    assert ap.VISUALS["2d"] == "2D Cartoon (Free)" and ap.look_key("2D Cartoon (Free)") == "2d"
    from server.core import visuals
    assert visuals.CARTOON_2D_MODE in visuals.VISUAL_MODES


def test_rich_days_need_tokens_for_all_planned_videos(monkeypatch):
    monkeypatch.setattr(ap.BudgetKeeper, "average_episode_tokens", classmethod(lambda cls: 100_000))
    with mock.patch.object(free_ai, "usage_today", return_value={}):
        assert ap.BudgetKeeper.rich({"AUTOPILOT_DAILY_TOKEN_BUDGET": 3_000_000}, videos_left=5)
        assert not ap.BudgetKeeper.rich({"AUTOPILOT_DAILY_TOKEN_BUDGET": 3_000_000}, videos_left=30)
        assert not ap.BudgetKeeper.rich({"AUTOPILOT_DAILY_TOKEN_BUDGET": 3_000_000, "AUTOPILOT_USE_ALL_TOKENS": False}, 1)


# ----------------------------------------------------------------------------- YouTube sign-in and upload queue
def _http_error(status, reason, message):
    from googleapiclient.errors import HttpError
    body = json.dumps({"error": {"code": status, "message": message, "errors": [{"reason": reason, "message": message}]}})
    return HttpError(mock.Mock(status=status, reason="x"), body.encode())


def test_upload_problems_are_sorted():
    kind, text, wait = ap.upload_problem(_http_error(400, "uploadLimitExceeded",
                                                     "The user has exceeded the number of videos they may upload."))
    assert kind == "limit" and wait >= 3600 and "automatically" in text
    kind, _, wait = ap.upload_problem(_http_error(403, "quotaExceeded", "The request cannot be completed because you "
                                                                       "have exceeded your quota."))
    assert kind == "quota" and wait >= 900
    assert ap.upload_problem(ap.YouTubeAuthError("x"))[0] == "auth"
    assert ap.upload_problem(RuntimeError("('invalid_grant: Token has been expired or revoked.', {})"))[0] == "auth"
    assert ap.upload_problem(TimeoutError("timed out"))[0] == "network"
    assert ap.upload_problem(_http_error(400, "invalidTitle", "The title is not valid."))[0] == "other"


def _finished(tmp_path, ch):
    video = tmp_path / f"v{time.time_ns()}.mp4"
    video.write_bytes(b"x")
    ep = ap._new_episode(ch["id"], f"job-{time.time_ns()}", "schedule")
    return ap.update_episode(ep["id"], status="done", video_path=str(video))


def test_upload_queue_waits_for_youtubes_limit_and_then_sends(store, monkeypatch, tmp_path):
    ch = _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN))
    monkeypatch.setattr(ap, "_youtube_platform", lambda cid=None: "youtube")
    first, second = _finished(tmp_path, ch), _finished(tmp_path, ch)
    ap.want_upload(first["id"], "video")
    ap.want_upload(second["id"], "video")
    calls = []

    def refused(eid, what="video", log=None):
        calls.append(eid)
        raise _http_error(400, "uploadLimitExceeded", "The user has exceeded the number of videos they may upload.")
    monkeypatch.setattr(ap, "publish_episode", refused)
    ap._uploader_loop()
    assert calls == [first["id"]]                                  # after the refusal nothing else is tried
    waiting = ap.get_episode(first["id"])
    assert waiting["upload_wanted"] == "video" and waiting["upload_state"].startswith("waiting: YouTube's upload limit")
    assert ap.youtube_state()["paused_until"] > time.time() + 3000
    assert ap._next_upload() is None

    def accepted(eid, what="video", log=None):
        calls.append(eid)
        ap.update_episode(eid, youtube_id="abc", youtube_url="https://www.youtube.com/watch?v=abc")
        ap._note_upload()
    monkeypatch.setattr(ap, "publish_episode", accepted)
    ap._yt_update(paused_until=0)                                  # YouTube's limit has passed
    ap._uploader_loop()
    assert ap.get_episode(first["id"])["upload_wanted"] == "" and ap.get_episode(first["id"])["upload_state"] == ""
    assert ap.get_episode(second["id"])["upload_wanted"] == "video"    # automatic uploads keep a pause between them
    ap._yt_update(last_upload_at=time.time() - 3600)
    ap._uploader_loop()
    assert ap.get_episode(second["id"])["upload_wanted"] == ""
    assert ap.uploads_today() == 2


def test_expired_sign_in_keeps_videos_until_reconnect(store, monkeypatch, tmp_path):
    ch = _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN))
    monkeypatch.setattr(ap, "_youtube_platform", lambda cid=None: "youtube")
    ep = _finished(tmp_path, ch)
    ap.want_upload(ep["id"], "video", by="manual")

    def expired(eid, what="video", log=None):
        raise ap.YouTubeAuthError(ap.SIGN_IN_EXPIRED)
    monkeypatch.setattr(ap, "publish_episode", expired)
    ap._uploader_loop()
    assert ap.youtube_sign_in_problem("youtube") == ap.SIGN_IN_EXPIRED
    assert ap.get_episode(ep["id"])["upload_state"].startswith("waiting: The YouTube sign-in has expired")
    assert ap._next_upload() is None                               # nothing is tried until the user signs in again
    sent = []
    monkeypatch.setattr(ap, "publish_episode", lambda eid, what="video", log=None: sent.append(eid))
    ap.youtube_reconnected("youtube")                              # what the Google sign-in page calls at the end
    ap._uploader_loop()
    assert sent == [ep["id"]] and ap.youtube_sign_in_problem("youtube") == ""


def test_an_unknown_upload_error_is_given_up_after_three_tries(store, monkeypatch, tmp_path):
    ch = _channel("What If")
    monkeypatch.setattr(ap, "load_config", lambda: dict(PLAN))
    monkeypatch.setattr(ap, "_youtube_platform", lambda cid=None: "youtube")
    ep = _finished(tmp_path, ch)
    ap.want_upload(ep["id"], "video", by="manual")
    monkeypatch.setattr(ap, "publish_episode", mock.Mock(side_effect=_http_error(400, "invalidTitle", "Bad title")))
    for _ in range(3):
        ap.update_episode(ep["id"], upload_retry_at=0)
        ap._uploader_loop()
    final = ap.get_episode(ep["id"])
    assert final["upload_wanted"] == "" and final["upload_state"].startswith("failed: Bad title")


def test_refresh_error_is_a_clear_message_not_a_crash(store, monkeypatch):
    """The bug behind 'Internal Server Error': Google ends the sign-in, refresh() raises RefreshError."""
    from google.auth.exceptions import RefreshError
    from server.core.database import Base, engine, OAuthToken, SessionLocal
    import datetime
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.query(OAuthToken).filter(OAuthToken.platform == "youtube").delete()
        db.add(OAuthToken(platform="youtube", access_token="old", refresh_token="gone",
                          expires_at=datetime.datetime.utcnow() - datetime.timedelta(days=1)))
        db.commit()
    monkeypatch.setattr(ap, "load_config", lambda: {"YOUTUBE_CLIENT_ID": "id", "YOUTUBE_CLIENT_SECRET": "secret"})
    boom = RefreshError("invalid_grant: Token has been expired or revoked.",
                        {"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
    try:
        with mock.patch("google.oauth2.credentials.Credentials.refresh", side_effect=boom):
            with pytest.raises(ap.YouTubeAuthError):
                ap.youtube_credentials()
            ok, problem = ap.youtube_ready()
        assert not ok and "Reconnect YouTube" in problem
        assert ap.youtube_sign_in_problem("youtube")
    finally:
        with SessionLocal() as db:
            db.query(OAuthToken).filter(OAuthToken.platform == "youtube").delete()
            db.commit()


def test_seo_never_uses_the_instructions_as_title():
    assert ap._is_instruction_text("Max 90 Characters, Curiosity-Driven, No Clickbait Lies")
    assert ap._is_instruction_text("2-5 BIG WORDS for the thumbnail")
    assert not ap._is_instruction_text("What If the Sun Vanished for One Second?")
    answer = {"title": "max 90 characters, curiosity-driven, no clickbait lies", "description": "3 short paragraphs: hook",
              "tags": ["sun", "12-15 search tags"], "hashtags": ["space"], "thumbnail_text": "2-5 BIG WORDS for the thumbnail"}
    with mock.patch.object(ap, "_chat", return_value=answer):
        seo = ap.SEOWriter.run({}, {"language": "English", "length": "Medium (~3 min)"}, {"channel_name": "X"},
                               {"topic": "What if the Sun vanished for one second", "hook": "Eight minutes of light."}, "script")
    assert seo["title"] == "What if the Sun vanished for one second"
    assert seo["thumbnail_text"] == "What if the Sun"


# ----------------------------------------------------------------------------- animated scripts
CAST = [{"name": "Bolt", "kind": "robot", "look": "a friendly blue robot with glasses", "gender": "male", "child": False, "role": "expert"},
        {"name": "Mia", "kind": "girl", "look": "a curious girl with a yellow jacket", "gender": "female", "child": True, "role": "asks"}]
SCENES = {"title": "Sun Gone", "scenes": [
    {"title": "The delay", "place": "space", "time": "night", "weather": "clear", "visual": "They float near the Sun.",
     "onscreen": "8 MINUTES", "lines": [{"speaker": "Narrator", "text": "What if the Sun vanished for one second?"},
                                        {"speaker": "mia", "text": "We would freeze at once, right? (gasps)"},
                                        {"speaker": "Bolt", "text": "No. Light needs eight minutes to reach the Earth."}]},
    {"title": "Back home", "place": "a big city street", "time": "noon", "weather": "tornado", "visual": "Lights go out.",
     "lines": [{"speaker": "Bolt", "text": "The Earth moves thirty kilometres every second."},
               {"speaker": "Someone Else", "text": "Subscribe for the next question!"}]},
    {"title": "Empty", "place": "moon", "lines": []}]}


def test_episode_becomes_a_storyboard_with_places_and_cast():
    ch = {"language": "English", "format": "Infographic Explainer"}
    with mock.patch.object(aw, "_chat", return_value=SCENES):
        board = aw.write_episode({}, ch, {"channel_name": "What If"}, {"topic": "Sun"}, {}, 40, CAST, aspect="9:16")
    assert board["mode"] == "directed" and board["animated"] and len(board["scenes"]) == 2
    assert [c["name"] for c in board["characters"]] == ["Bolt", "Mia"] and board["characters"][0]["kind"] == "robot"
    first, second = board["scenes"]
    assert (first["place"], first["time"]) == ("space", "night") and first["onscreen"] == "8 MINUTES"
    assert second["place"] == "city" and "time" not in second and "weather" not in second   # unknown values are dropped
    speakers = [l["speaker"] for l in first["lines"]]
    assert speakers == ["Narrator", "Mia", "Bolt"]                 # names are matched, whatever their spelling
    assert "gasps" not in first["lines"][1]["text"]                # notes in brackets are never spoken
    assert second["lines"][1]["speaker"] == "Narrator"             # an unknown speaker becomes the narrator
    # the cartoon studio keeps the places the writer chose
    lines, scenes, characters = director.gather(board, None, "", [], 30.0)
    plan = director.make_plan(None, "Sun", "", lines, scenes, characters, False, use_ai=False)
    assert [s["set"] for s in plan["scenes"]] == ["space", "city"] and plan["scenes"][0]["time"] == "night"
    assert plan["cast"]["Bolt"]["kind"] == "robot" and plan["cast"]["Mia"]["kind"] == "girl"
    show = director.build_show(lines, scenes, plan, 30.0, "9:16", title="Sun", style="toon", end_sign="The End")
    assert show["style"] == "toon" and show["signs"][-1]["text"] == "The End" and show["signs"][-1]["t0"] > 26


def test_too_short_or_characterless_scripts_are_refused():
    ch = {"language": "English", "format": "Infographic Explainer"}
    with mock.patch.object(aw, "_chat", return_value=SCENES):
        with pytest.raises(RuntimeError):
            aw.write_episode({}, ch, {}, {"topic": "Sun"}, {}, 400, CAST)
    only_narrator = {"scenes": [{"place": "space", "lines": [{"speaker": "Narrator", "text": "word " * 60}]}]}
    with mock.patch.object(aw, "_chat", return_value=only_narrator):
        with pytest.raises(RuntimeError):
            aw.write_episode({}, ch, {}, {"topic": "Sun"}, {}, 60, CAST)


def test_casting_falls_back_to_a_standard_cast():
    with mock.patch.object(aw, "_chat", side_effect=RuntimeError("no AI")):
        cast = aw.cast_for_channel({}, {"format": "Kids Learning"}, {}, kids=True)
    assert len(cast) == 2 and all(c["kind"] in director.CAT["kinds"] for c in cast)
    answer = {"characters": [{"name": "Zed", "kind": "wizard dragon", "look": "green with a cape", "gender": "male"},
                             {"name": "Narrator", "kind": "cat"}, {"name": "Pia", "kind": "unknown thing", "look": "a pink owl"},
                             {"name": "Tom", "kind": "bear", "gender": "male"}]}
    with mock.patch.object(aw, "_chat", return_value=answer):
        cast = aw.cast_for_channel({}, {"format": "Fun Facts / Top 10"}, {}, kids=False)
    assert [(c["name"], c["kind"]) for c in cast] == [("Zed", "dragon"), ("Pia", "owl")]
    assert "dragon" in cast[0]["look"] and cast[0]["gender"] != cast[1]["gender"]


def test_film_writer_builds_story_then_screenplay():
    outline = {"title": "Sparky and the Cave", "logline": "A small robot crosses a cave.", "theme": "courage",
               "characters": [{"name": "Sparky", "kind": "robot", "look": "a small copper robot with a red scarf", "gender": "male", "child": True},
                              {"name": "Pip", "kind": "mouse", "look": "a tiny yellow mouse", "gender": "female", "child": True}],
               "beats": [{"title": "Village", "place": "village", "time": "sunset", "what_happens": "The lamp dies."},
                         {"title": "Cave", "place": "cave", "time": "night", "what_happens": "Sparky is afraid."},
                         {"title": "Home", "place": "village", "time": "night", "what_happens": "Light returns."}]}
    line = lambda who, n: {"speaker": who, "text": " ".join(["brave"] * n) + "."}
    screenplay = {"scenes": [{"title": "Village", "place": "village", "time": "sunset", "visual": "x",
                              "lines": [line("Narrator", 10), line("Sparky", 12), line("Pip", 12)]},
                             {"title": "Cave", "visual": "x", "lines": [line("Sparky", 12), line("Pip", 12)]},
                             {"title": "Home", "place": "village", "time": "night", "visual": "x",
                              "lines": [line("Pip", 12), line("Sparky", 12), line("Narrator", 10)]}]}
    with mock.patch.object(aw, "_chat", side_effect=[outline, screenplay]):
        board, facts = aw.write_story({}, {"language": "English"}, {"channel_name": "Films"}, {"topic": "a robot"}, 100,
                                      movie=True, log=lambda *a: None)
    assert facts["title"] == "Sparky and the Cave" and board["title"] == "Sparky and the Cave"
    assert [c["kind"] for c in board["characters"]] == ["robot", "mouse"]
    assert [s.get("place") for s in board["scenes"]] == ["village", "cave", "village"]   # missing place comes from the outline


def test_script_doctor_may_not_cut_the_film_short():
    board = aw._board(SCENES, CAST, "Sun", False, "16:9", "English")
    cut = {"issues": ["shorter"], "scenes": [{"n": 1, "lines": [{"speaker": "Bolt", "text": "Short."}]},
                                             {"n": 2, "lines": [{"speaker": "Mia", "text": "Bye."}]}]}
    wanted = board["spoken_words"]                                   # the script already has the wanted length
    with mock.patch.object(aw, "_chat", return_value=cut):
        same, issues = aw.polish({}, board, CAST, wanted)
    assert same is board and issues == []
    better = {"issues": ["stronger hook"], "scenes": [
        {"n": i + 1, "lines": [{"speaker": l["speaker"], "text": l["text"] + " Really!"} for l in sc["lines"]]}
        for i, sc in enumerate(board["scenes"])]}
    with mock.patch.object(aw, "_chat", return_value=better):
        new, issues = aw.polish({}, board, CAST, wanted)
    assert new is not board and issues == ["stronger hook"] and new["spoken_words"] > board["spoken_words"]
    assert new["scenes"][0]["place"] == "space"                    # the stage facts stay with the scene
    bloated = {"issues": ["more"], "scenes": [
        {"n": i + 1, "lines": [{"speaker": l["speaker"], "text": l["text"] + " " + l["text"]} for l in sc["lines"]]}
        for i, sc in enumerate(board["scenes"])]}
    with mock.patch.object(aw, "_chat", return_value=bloated):       # a doctor who doubles the length is not followed
        same, issues = aw.polish({}, board, CAST, wanted)
    assert same is board and issues == []


def test_script_doctor_tightens_a_script_that_is_much_too_long():
    board = aw._board(SCENES, CAST, "Sun", False, "16:9", "English")
    have = board["spoken_words"]
    wanted = int(have / 2)                                           # the writer came back twice as long as asked
    assert aw.too_long(board, wanted) and not aw.too_long(board, have)
    asked = []
    half = {"issues": ["cut filler"], "scenes": [
        {"n": i + 1, "lines": [{"speaker": l["speaker"], "text": " ".join(l["text"].split()[:max(2, len(l["text"].split()) // 2)])}
                               for l in sc["lines"]]} for i, sc in enumerate(board["scenes"])]}
    with mock.patch.object(aw, "_chat", side_effect=lambda config, prompt, system: (asked.append(prompt) or half)):
        new, issues = aw.polish({}, board, CAST, wanted)
    assert "TOO LONG" in asked[0] and new is not board and issues == ["cut filler"]
    assert wanted * 0.8 <= new["spoken_words"] < have
    longer = {"issues": ["more"], "scenes": [
        {"n": i + 1, "lines": [{"speaker": l["speaker"], "text": l["text"] + " And even more words here."} for l in sc["lines"]]}
        for i, sc in enumerate(board["scenes"])]}
    with mock.patch.object(aw, "_chat", return_value=longer):        # asked to tighten, it made it longer: not followed
        same, issues = aw.polish({}, board, CAST, wanted)
    assert same is board and issues == []
