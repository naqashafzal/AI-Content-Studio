"""YouTube Autopilot + free AI router: budget planning, script cleanup, rate-limit handling."""
from unittest import mock

import pytest

from server.core import autopilot as ap
from server.core import free_ai


def test_budget_plan_full_lean_wait(monkeypatch):
    monkeypatch.setattr(ap.BudgetKeeper, "average_episode_tokens", classmethod(lambda cls: 10_000))
    with mock.patch.object(free_ai, "usage_today", return_value={"FreeLLMAPI": {"tokens": 0}}):
        assert ap.BudgetKeeper.plan({"AUTOPILOT_DAILY_TOKEN_BUDGET": 100_000})[0] == "full"
    with mock.patch.object(free_ai, "usage_today", return_value={"FreeLLMAPI": {"tokens": 85_000}}):
        assert ap.BudgetKeeper.plan({"AUTOPILOT_DAILY_TOKEN_BUDGET": 100_000})[0] == "lean"
    with mock.patch.object(free_ai, "usage_today", return_value={"FreeLLMAPI": {"tokens": 95_000}}):
        plan, status = ap.BudgetKeeper.plan({"AUTOPILOT_DAILY_TOKEN_BUDGET": 100_000})
        assert plan == "wait" and status["videos_possible_today"] == 0


def test_clean_script_removes_labels_and_headings():
    raw = "# Title\nNarrator: Hello there!\nVerse 1: Twinkle little star\nChorus - Clap clap clap\n(excited) Bye!"
    out = ap.clean_script(raw)
    assert "Narrator" not in out and "Verse" not in out and "Chorus" not in out and "#" not in out
    assert "Hello there!" in out and "Twinkle little star" in out


def test_image_rate_limit_is_recognised(tmp_path):
    response = mock.Mock(status_code=502, text='{"error":{"message":"pollinations 402: FREE_LIMIT ... '
                                                 '1 image every 45 seconds per IP. Retry after 45s"}}')
    with mock.patch.object(free_ai.requests, "post", return_value=response):
        with pytest.raises(free_ai.ImageRateLimited) as err:
            free_ai.freellmapi_image({"FREELLMAPI_API_KEY": "x"}, "a cat", str(tmp_path / "a.png"))
    assert err.value.wait_seconds == 47 and err.value.interval_seconds == 47


def test_create_channel_defaults_and_limits():
    ch = ap.create_channel("Kids learning colours", "Kids Learning", "Short (YouTube Short, ~45 s)",
                           videos_per_day=50, upload="everyone")
    assert ch["videos_per_day"] == 10 and ch["upload"] == "private" and ch["voice"] == "Aoede"
    assert ap.get_channel(ch["id"])["active"] is False
    ap.delete_channel(ch["id"])
    assert ap.get_channel(ch["id"]) is None


def test_image_rate_limit_keeps_retry_and_interval_apart(tmp_path):
    response = mock.Mock(status_code=502, text="FREE_LIMIT: 1 image every 45 seconds per IP. Retry after 12s")
    with mock.patch.object(free_ai.requests, "post", return_value=response):
        with pytest.raises(free_ai.ImageRateLimited) as err:
            free_ai.freellmapi_image({"FREELLMAPI_API_KEY": "x"}, "a cat", str(tmp_path / "a.png"))
    assert err.value.wait_seconds == 14 and err.value.interval_seconds == 47


def test_quality_report_ignores_removed_unsafe_pictures(tmp_path):
    import json
    from server.core.video_qa import inspect_video
    (tmp_path / "visuals").mkdir()
    (tmp_path / "visuals" / "picture_checks.json").write_text(json.dumps({"rejected_unsafe": 1, "checks": {
        "1": {"safe": False, "matches": False, "abstract": False, "removed": True},
        "2": {"safe": True, "matches": True, "abstract": False}}}))
    video = tmp_path / "v.mp4"
    video.write_bytes(b"")
    with mock.patch("server.core.video_qa._probe", return_value={"format": {"duration": "60"}, "streams": []}):
        report = inspect_video(str(video), "", "16:9", expect_captions=False)
    assert report["facts"]["pictures_on_topic"] == "1/1"
    assert not any("family-safe" in c for c in report["critical"])
