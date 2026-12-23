"""Free AI router ledger/budget and YouTube Autopilot scheduling rules."""
import time

import pytest


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    from server.core import free_ai, autopilot
    monkeypatch.setattr(free_ai, "USAGE_FILE", tmp_path / "ai_usage.json")
    monkeypatch.setattr(autopilot, "STORE_FILE", tmp_path / "autopilot.json")
    return free_ai, autopilot


def test_usage_ledger_and_budget(isolated):
    free_ai, _ = isolated
    free_ai.start_meter()
    free_ai.record_usage("FreeLLMAPI", 1200)
    free_ai.record_usage("OmniRoute", 800)
    free_ai.record_usage("OmniRoute", 0, ok=False)
    assert free_ai.read_meter() == 2000
    b = free_ai.budget_status({"AUTOPILOT_DAILY_TOKEN_BUDGET": 10_000}, tokens_per_video=2_000)
    assert b["used_today"] == 2000 and b["remaining"] == 8000 and b["videos_possible_today"] == 4
    assert b["by_provider"]["OmniRoute"]["failures"] == 1


def test_budget_keeper_plans(isolated):
    free_ai, autopilot = isolated
    cfg = {"AUTOPILOT_DAILY_TOKEN_BUDGET": autopilot.DEFAULT_EPISODE_TOKENS * 2}
    assert autopilot.BudgetKeeper.plan(cfg)[0] == "lean"
    cfg["AUTOPILOT_DAILY_TOKEN_BUDGET"] = autopilot.DEFAULT_EPISODE_TOKENS * 10
    assert autopilot.BudgetKeeper.plan(cfg)[0] == "full"
    free_ai.record_usage("FreeLLMAPI", autopilot.DEFAULT_EPISODE_TOKENS * 10)
    assert autopilot.BudgetKeeper.plan(cfg)[0] == "wait"


def test_clean_script_removes_labels():
    from server.core.autopilot import clean_script
    out = clean_script("Verse 1: Twinkle little star\nChorus - Clap your hands\nNarrator: Hello there")
    assert "Verse" not in out and "Chorus" not in out and "Narrator" not in out
    assert "Twinkle little star" in out and "Clap your hands" in out


def test_scheduler_respects_daily_limit_and_budget(isolated, monkeypatch):
    free_ai, autopilot = isolated
    queued = []
    monkeypatch.setattr(autopilot, "load_config", lambda: {"AUTOPILOT_DAILY_TOKEN_BUDGET": 10_000_000})
    monkeypatch.setattr(autopilot, "_fix_stale_episodes", lambda: None)
    monkeypatch.setattr(autopilot, "queue_episode",
                        lambda cid, trigger="schedule": queued.append(cid) or autopilot._new_episode(cid, "job", trigger))
    ch = autopilot.create_channel("Space facts for curious kids", "Kids Learning", "Medium (~3 min)", videos_per_day=1)
    autopilot.update_channel(ch["id"], active=True, next_run=0)
    autopilot.scheduler_tick()
    assert queued == [ch["id"]]
    # the episode is still running -> nothing new
    autopilot.scheduler_tick()
    assert len(queued) == 1
    # finished, but today's quota (1/day) is used -> pushed to tomorrow
    ep = autopilot.list_episodes(ch["id"])[0]
    autopilot.update_episode(ep["id"], status="done")
    autopilot.update_channel(ch["id"], next_run=0)
    autopilot.scheduler_tick()
    assert len(queued) == 1
    assert autopilot.get_channel(ch["id"])["next_run"] > time.time()


def test_scheduler_waits_when_budget_is_used(isolated, monkeypatch):
    free_ai, autopilot = isolated
    monkeypatch.setattr(autopilot, "load_config", lambda: {"AUTOPILOT_DAILY_TOKEN_BUDGET": 20_000})
    monkeypatch.setattr(autopilot, "_fix_stale_episodes", lambda: None)
    monkeypatch.setattr(autopilot, "queue_episode", lambda *a, **k: pytest.fail("must not queue"))
    free_ai.record_usage("FreeLLMAPI", 19_000)
    ch = autopilot.create_channel("Product explainers for my app", "Product Explainer", "Short (YouTube Short, ~45 s)")
    autopilot.update_channel(ch["id"], active=True, next_run=0)
    autopilot.scheduler_tick()
    assert "used up" in autopilot.get_channel(ch["id"]).get("waiting_reason", "")
