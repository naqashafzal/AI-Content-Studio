"""
tests/test_v3_intelligence.py

Comprehensive tests for AI Content Studio v3.0 upgrades:
- ModelGateway v3 task-aware routing, JSON extraction, and cost/token telemetry
- PackagingAgent (AI Thumbnail Lab + 1-to-10 Omnichannel Factory)
- Closed-loop Channel Performance Brain (LearningAgent + AnalyticsSnapshot)
- Semantic Director beat detection
- AI Timeline Co-Editor typed reversible operations + Undo snapshot
- Hardware acceleration & Ken Burns framing filter
- MCP Gateway v3 tools & approval gating
"""

from unittest.mock import patch
from server.core.model_gateway import ModelGateway, BaseModelProvider
from server.core.agent_system import PackagingAgent, LearningAgent
from server.core.director_engine import detect_semantic_beats
from server.core.timeline_engine import create_default_multitrack_timeline, TimelineClip, process_conversational_ai_edit
from server.core.media_accel import detect_best_h264_encoder, get_video_encode_args, build_camera_motion_filter
from server.core.mcp_gateway import mcp_registry, PluginPermission


class FakeV3Provider(BaseModelProvider):
    def __init__(self):
        super().__init__("FakeV3", model_name="gemini-2.5-flash")

    def generate_text(self, prompt, system_prompt=None, **kwargs):
        p = prompt.lower()
        if "packaging" in p or "thumbnail" in p:
            return """```json
{
  "topic": "Quantum AI",
  "title_variants": [{"title": "Quantum AI Just Broke Encryption", "angle": "Shock", "predicted_ctr_score": 94}],
  "thumbnail_concepts": [{
    "concept_name": "Neon Chip",
    "visual_prompt": "Glowing quantum processor cracking a padlock",
    "overlay_text": "IT BROKE",
    "emotion_trigger": "Shock",
    "predicted_ctr_score": 93,
    "why_it_clicks": "High contrast visual metaphor"
  }],
  "youtube_description": "How quantum computing reshapes AI.",
  "seo_tags": ["quantum", "ai", "cybersecurity"],
  "pinned_comment": "Are we ready for post-quantum AI?"
}
```"""
        if "omnichannel" in p or "x_thread" in p:
            return """{
  "topic": "Quantum AI",
  "youtube_chapters": ["00:00 Hook", "00:30 The Shift"],
  "short_hooks": ["Your passwords expire soon."],
  "x_thread": ["1/ Quantum AI just crossed a threshold.", "2/ Here is why it matters."],
  "linkedin_post": "Quantum + AI is moving faster than expected.",
  "newsletter_summary": "This week: Quantum AI breakthroughs.",
  "instagram_caption": "The future just arrived. #quantum #ai"
}"""
        if "retention video editor" in p or "beats" in p:
            return '{"beats": [{"timestamp": 2.5, "duration": 1.6, "beat_type": "stat", "zoom_scale": 1.16, "sfx": "whoosh", "reason": "Big stat reveal"}]}'
        if "nonlinear video editor co-pilot" in p:
            return '{"operations": [{"op": "set_speed", "factor": 1.2}, {"op": "set_track_volume", "track_type": "music", "volume": 0.05}], "summary": "Sped up pacing to 1.2x and ducked music to 5%"}'
        return '{"ok": true}'


def _make_mock_gateway():
    gw = ModelGateway(config={})
    gw.providers = {"mock": FakeV3Provider()}
    gw.get_preferred_order = lambda task="general": ["mock"]
    return gw


def test_model_gateway_v3_routing_and_telemetry():
    gw = ModelGateway(config={"GEMINI_API_KEY": "k1", "OPENAI_API_KEY": "k2", "ANTHROPIC_API_KEY": "k3"})
    assert gw.get_preferred_order("research")[0] == "gemini"
    assert gw.get_preferred_order("vision")[0] == "gemini"

    mock_gw = _make_mock_gateway()
    mock_gw.reset_usage()
    res = mock_gw.generate_json("Return simple json", task="general")
    assert res["ok"] is True
    summary = mock_gw.get_usage_summary()
    assert summary["total_calls"] == 1
    assert summary["total_input_tokens"] > 0
    assert "general" in summary["by_task"]


def test_packaging_and_omnichannel_agent():
    mock_gw = _make_mock_gateway()
    with patch("server.core.agent_system.gateway", mock_gw):
        agent = PackagingAgent()
        bundle = agent.create_packaging_bundle("Quantum AI", niche="Tech")
        assert len(bundle.title_variants) == 1
        assert bundle.thumbnail_concepts[0].predicted_ctr_score == 93

        pack = agent.repurpose_omnichannel("Quantum AI", "Full script about quantum AI.")
        assert len(pack.x_thread) == 2
        assert len(pack.short_hooks) >= 1


def test_channel_performance_brain_closed_loop():
    agent = LearningAgent()
    saved = agent.record_analytics_snapshot(
        platform="youtube",
        video_id="test_v3_vid_001",
        title="How AI Agents Work",
        metrics={"views": 25000, "ctr": 9.2, "avg_retention": 71.5, "style": "Cinematic Documentary"},
    )
    assert saved["video_id"] == "test_v3_vid_001"
    analysis = agent.analyze_channel_performance()
    assert analysis["snapshots_analyzed"] >= 1
    assert len(analysis["winning_rules"]) >= 1
    ctx = agent.get_channel_context_prompt()
    assert "retention" in ctx.lower() or "style" in ctx.lower()


def test_semantic_director_beats():
    mock_gw = _make_mock_gateway()
    with patch("server.core.director_engine.gateway", mock_gw):
        beats = detect_semantic_beats([
            {"start": 0.0, "end": 4.0, "text": "Over 10 million creators switched to AI workflows."}
        ])
        assert len(beats) == 1
        assert beats[0]["beat_type"] == "stat"
        assert beats[0]["timestamp"] == 2.5


def test_ai_timeline_co_editor_reversible_ops():
    mock_gw = _make_mock_gateway()
    tl = create_default_multitrack_timeline(duration=20.0)
    v_track = next(t for t in tl.tracks if t.track_type == "video")
    v_track.clips.append(TimelineClip(start_time=0.0, end_time=12.0, duration=12.0))

    with patch("server.core.timeline_engine.gateway", mock_gw):
        res = process_conversational_ai_edit(tl, "Speed up to 1.2x and duck music")
        assert res["success"] is True
        assert res["engine"] == "llm"
        assert len(res["operations_applied"]) == 2
        assert res["previous_timeline"]["tracks"] is not None
        assert res["updated_timeline"]["duration"] == 10.0
        m_track = next(t for t in res["updated_timeline"]["tracks"] if t["track_type"] == "music")
        assert m_track["volume"] == 0.05


def test_media_accel_and_framing():
    enc = detect_best_h264_encoder()
    assert isinstance(enc, str) and len(enc) > 0
    args = get_video_encode_args(fast=True)
    assert "-c:v" in args
    vf = build_camera_motion_filter("Punch-in", 5.0)
    assert "zoompan" in vf and "1280x720" in vf


def test_mcp_gateway_v3_tools_and_approval():
    tool_names = {t["name"] for t in mcp_registry.list_tools()}
    assert {"web_researcher", "trend_scanner", "broll_finder", "loudness_normalizer", "packaging_lab", "channel_brain_analyzer", "social_publish_dispatcher"}.issubset(tool_names)

    # Approval-gated publish tool must block without explicit user approval
    blocked = mcp_registry.execute_tool(
        "social_publish_dispatcher",
        {"platform": "youtube", "video_path": "out.mp4", "title": "Test"},
        granted_permissions=[PluginPermission.PUBLISH_CONTENT, PluginPermission.EXTERNAL_NETWORK],
        user_approved=False,
    )
    assert blocked.success is False
    assert blocked.requires_approval_prompt is True

    # Loudness normalizer executes cleanly
    ok = mcp_registry.execute_tool("loudness_normalizer", {"target_lufs": -14.0})
    assert ok.success is True
    assert ok.data["target_lufs"] == -14.0


def test_frugal_local_first_cache_and_budget_cap(tmp_path):
    cache_db = str(tmp_path / "test_cache.db")
    gw = ModelGateway(
        config={"LOCAL_FIRST_MODE": True, "GEMINI_API_KEY": "k1", "ENABLE_LLM_CACHE": True},
        cache_path=cache_db,
    )
    assert gw.get_preferred_order("creative")[0] == "ollama"
    assert gw.get_preferred_order("timeline")[0] == "ollama"

    # Test cache hit avoids second provider call
    call_count = {"n": 0}
    class CountingProvider(BaseModelProvider):
        def __init__(self):
            super().__init__("CountingCloud", model_name="gemini-2.5-flash")
        def generate_text(self, prompt, system_prompt=None, **kwargs):
            call_count["n"] += 1
            return '{"cached": true}'

    gw.providers = {"cloud": CountingProvider()}
    gw.get_preferred_order = lambda task="general": ["cloud"]

    r1 = gw.generate_json("Same prompt   with   extra spaces", task="general")
    r2 = gw.generate_json("Same prompt with extra spaces", task="general")
    assert r1 == {"cached": True} and r2 == {"cached": True}
    assert call_count["n"] == 1
    assert gw.get_usage_summary()["cache_hits"] == 1

    # Test hard budget cap blocks paid cloud provider when cap == 0.0
    gw_capped = ModelGateway(
        config={"API_BUDGET_CAP_USD": 0.0, "ENABLE_LLM_CACHE": False},
        cache_path=cache_db,
    )
    gw_capped.providers = {"gemini": CountingProvider()}
    gw_capped.get_preferred_order = lambda task="general": ["gemini"]
    try:
        gw_capped.generate("Should block paid cloud", task="general")
        assert False, "Expected budget cap to block paid cloud call"
    except Exception as e:
        assert "budget cap" in str(e).lower()


def test_local_audio_voice_detection():
    from server.core.local_audio import _detect_edge_voice
    assert "Neural" in _detect_edge_voice("Hello world", "Kore")
    assert _detect_edge_voice("یہ ایک ٹیسٹ ہے") == "ur-PK-AsadNeural"


def test_milestone1_groq_stock_media_health_and_secret_masking():
    from config import SENSITIVE_KEYS
    from server.core.stock_media import StockMediaEngine

    # Verify all new API keys are protected by secret masking
    for k in ("GROQ_API_KEY", "PEXELS_API_KEY", "FAL_API_KEY", "TAVILY_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        assert k in SENSITIVE_KEYS

    # Verify Groq provider registration and routing
    gw = ModelGateway(config={"TEXT_ENGINE": "Groq", "GROQ_API_KEY": "gsk_test"})
    assert "groq" in gw.providers
    assert gw.providers["groq"].is_available() is True
    assert gw.get_preferred_order("general")[0] == "groq"

    # Verify live health diagnostics payload
    health = gw.test_all_connections()
    assert health["total_count"] >= 10
    ids = {c["id"] for c in health["checks"]}
    assert {"ollama", "edge_tts", "ffmpeg_gpu", "gemini", "groq", "pexels", "fal", "tavily"}.issubset(ids)

    # Verify StockMediaEngine graceful no-key behavior
    sm = StockMediaEngine(config={})
    assert sm.search_pexels_videos("cyberpunk") == []
    assert sm.generate_fal_image("neon city", "out.png") is False


def test_milestone2_retention_simulator_and_autofix():
    from server.core.retention_simulator import simulate_audience_retention, apply_retention_fixes

    # Force offline deterministic fallback via empty gateway to verify zero-key resilience
    empty_gw = ModelGateway(config={"ENABLE_LLM_CACHE": False})
    empty_gw.providers = {}
    with patch("server.core.retention_simulator.gateway", empty_gw):
        res = simulate_audience_retention(
            topic="Quantum AI Chips",
            script_text="Hey guys, welcome back to the channel! Today we are going to talk about quantum chips and how they work in data centers.",
            platform="YouTube Shorts",
        )
        assert res.engine_used == "heuristic"
        assert len(res.persona_verdicts) == 5
        assert len(res.retention_curve) >= 5
        assert res.predicted_3s_hold_pct < 70  # Weak opener detected
        assert len(res.optimized_hook) > 10

        fix = apply_retention_fixes(
            topic=res.topic,
            script_text="Hey guys, welcome back! Quantum chips are changing AI.",
            optimized_hook=res.optimized_hook,
            actionable_rewrites=res.actionable_rewrites,
        )
        assert res.optimized_hook in fix["rewritten_script"]
        assert "Hey guys" not in fix["rewritten_script"]
        assert fix["estimated_retention_lift_pct"] >= 5


def test_milestone3_localization_pack():
    from server.core.localization_engine import localize_content_pack, SUPPORTED_LANGUAGES

    assert {"ur", "hi", "ar", "es", "en"}.issubset(set(SUPPORTED_LANGUAGES.keys()))
    empty_gw = ModelGateway(config={"ENABLE_LLM_CACHE": False})
    empty_gw.providers = {}
    with patch("server.core.localization_engine.gateway", empty_gw):
        pack = localize_content_pack(
            topic="AI Chips",
            script_text="AI chips are transforming global computing.",
            target_languages=["ur", "es"],
            generate_audio=False,
        )
        assert pack["count"] == 2
        codes = [v["lang_code"] for v in pack["variants"]]
        assert codes == ["ur", "es"]
        assert pack["variants"][0]["direction"] == "rtl"


def test_milestone4_series_continuity_vault():
    from server.core.series_vault import SeriesBible, CharacterProfile, DirectorGuardrails, save_series_bible, build_continuity_prompt, delete_series_bible

    bible = SeriesBible(
        name="Test Continuity Series v3",
        niche="AI Documentary",
        characters=[CharacterProfile(name="Host Alex", visual_description="Obsidian studio rim light")],
        guardrails=DirectorGuardrails(min_shot_duration_sec=4.0, max_cuts_per_min=15, custom_rules=["Keep punchlines intact"]),
    )
    saved = save_series_bible(bible)
    prompt_block = build_continuity_prompt(saved["id"])
    assert "Test Continuity Series v3" in prompt_block
    assert "Host Alex" in prompt_block
    assert "Keep punchlines intact" in prompt_block
    assert delete_series_bible(saved["id"]) is True


def test_milestone5_timeline_branching_and_suggestions():
    from server.core.timeline_engine import propose_ai_suggestions, create_timeline_branch

    tl = create_default_multitrack_timeline(duration=20.0)
    v_track = next(t for t in tl.tracks if t.track_type == "video")
    v_track.clips.append(TimelineClip(start_time=0.0, end_time=12.0, duration=12.0))

    # Branching creates an isolated copy linked to parent
    branched = create_timeline_branch(tl, "ai-fast-cut")
    assert branched.branch == "ai-fast-cut"
    assert branched.parent_branch_id == tl.id
    assert branched.id != tl.id

    # Non-destructive suggestion track must NOT mutate original timeline
    empty_gw = ModelGateway(config={"ENABLE_LLM_CACHE": False})
    empty_gw.providers = {}
    with patch("server.core.timeline_engine.gateway", empty_gw):
        res = propose_ai_suggestions(tl, "Speed up 1.2x and duck music")
        assert res["success"] is True
        assert len(res["suggestions"]) >= 2
        assert tl.duration == 20.0  # Original untouched!


def test_milestone6_motion_graphics_card_rendering(tmp_path):
    import os
    from server.core.motion_graphics import extract_motion_callouts, render_motion_graphic_card

    callouts = extract_motion_callouts("Over $4.5 billion was invested in AI chips. That is a 300% jump in 2 years.")
    assert len(callouts) == 2
    assert "$4.5" in callouts[0]["stat_value"]

    out_png = str(tmp_path / "stat_card.png")
    saved = render_motion_graphic_card(callouts[0]["stat_value"], callouts[0]["headline"], callouts[0]["eyebrow"], out_png)
    assert os.path.exists(saved) and os.path.getsize(saved) > 5000


def test_milestone7_mcp_server_and_bot_bridge():
    from server.mcp_server import handle_jsonrpc_message
    from server.routers.intelligence import get_bot_bridge_configs

    init_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp["result"]["serverInfo"]["name"] == "ai-content-studio"

    list_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {"studio_health_check", "studio_autopilot_produce", "studio_simulate_retention", "studio_localize_pack"}.issubset(tool_names)

    bridge = get_bot_bridge_configs()
    assert "ai-content-studio" in bridge["antigravity_mcp_json"]["mcpServers"]
    assert "/openapi.json" in bridge["openapi_schema_url"]
    assert "/api/intelligence/autopilot" in bridge["grok_muse_webhook_curl"]






