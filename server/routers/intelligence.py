"""
server/routers/intelligence.py

v3.0 Intelligence Hub API:
- Model Gateway & GPU Hardware Telemetry
- Live Web-Grounded Trend Discovery & Fact Research
- Packaging & AI Thumbnail Lab (A/B Titles + CTR Scoring)
- 1-to-10 Omnichannel Content Repurposing
- Closed-Loop Channel Performance Brain
- MCP Plugin Tools Explorer & Executor
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

from server.core.model_gateway import gateway
from server.core.media_accel import detect_best_h264_encoder
from server.core.agent_system import (
    TrendDiscoveryAgent,
    ResearchAgent,
    PackagingAgent,
    LearningAgent,
)
from server.core.retention_simulator import (
    simulate_audience_retention,
    apply_retention_fixes,
)
from server.core.mcp_gateway import mcp_registry

router = APIRouter()


class TrendRequest(BaseModel):
    niche: str = "AI & Technology"
    region: str = "Global"
    count: int = Field(default=4, ge=1, le=10)
    live_grounding: bool = True


class ResearchRequest(BaseModel):
    topic: str
    live_grounding: bool = True


class PackagingRequest(BaseModel):
    topic: str
    script_summary: str = ""
    niche: str = "General"
    platform: str = "YouTube"


class RepurposeRequest(BaseModel):
    topic: str
    script_text: str
    brand_voice: str = "Sharp, insightful, zero fluff"


class AnalyticsSnapshotRequest(BaseModel):
    platform: str = "youtube"
    video_id: str
    title: str
    views: int = 0
    ctr: float = 0.0
    avg_retention: float = 0.0
    hook_hold_3s: float = 0.0
    style: str = ""


class MCPExecuteRequest(BaseModel):
    tool_name: str
    params: Dict[str, Any] = {}
    user_approved: bool = False


class RetentionSimulateRequest(BaseModel):
    topic: str
    script_text: str
    platform: str = "YouTube Shorts"


class RetentionAutoFixRequest(BaseModel):
    topic: str
    script_text: str
    optimized_hook: str
    actionable_rewrites: List[str] = []
    platform: str = "YouTube Shorts"


@router.get("/telemetry")
def get_telemetry():
    """Returns active model providers, task-level token/cost metrics, and hardware encoder status."""
    summary = gateway.get_usage_summary()
    summary["hardware_encoder"] = detect_best_h264_encoder()
    summary["studio_version"] = "3.1.0"
    return summary


@router.get("/health-check")
def run_engine_health_check():
    """Tests local & cloud studio engines (Ollama, Edge-TTS, Whisper, FFmpeg GPU, Gemini, Groq, Pexels, fal.ai, etc.)."""
    return gateway.test_all_connections()


@router.post("/trends")
def discover_grounded_trends(req: TrendRequest):
    agent = TrendDiscoveryAgent()
    opps = agent.discover_opportunities(
        niche=req.niche,
        region=req.region,
        count=req.count,
        live_grounding=req.live_grounding,
    )
    return {"opportunities": [o.model_dump() for o in opps]}


@router.post("/research")
def run_grounded_research(req: ResearchRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required")
    agent = ResearchAgent()
    ledger = agent.research_topic(req.topic.strip(), live_grounding=req.live_grounding)
    return ledger.model_dump()


@router.post("/packaging")
def generate_packaging_lab(req: PackagingRequest):
    if not req.topic.strip():
        raise HTTPException(400, "Topic is required")
    agent = PackagingAgent()
    bundle = agent.create_packaging_bundle(
        topic=req.topic.strip(),
        script_summary=req.script_summary,
        niche=req.niche,
        platform=req.platform,
    )
    return bundle.model_dump()


@router.post("/repurpose")
def repurpose_content(req: RepurposeRequest):
    if not req.topic.strip() or not req.script_text.strip():
        raise HTTPException(400, "Both topic and script_text are required")
    agent = PackagingAgent()
    pack = agent.repurpose_omnichannel(
        topic=req.topic.strip(),
        script_text=req.script_text,
        brand_voice=req.brand_voice,
    )
    return pack.model_dump()


@router.get("/brain")
def get_channel_brain():
    agent = LearningAgent()
    analysis = agent.analyze_channel_performance()
    analysis["injected_prompt_preview"] = agent.get_channel_context_prompt()
    return analysis


@router.post("/brain/snapshot")
def record_channel_snapshot(req: AnalyticsSnapshotRequest):
    agent = LearningAgent()
    saved = agent.record_analytics_snapshot(
        platform=req.platform,
        video_id=req.video_id,
        title=req.title,
        metrics={
            "views": req.views,
            "ctr": req.ctr,
            "avg_retention": req.avg_retention,
            "hook_hold_3s": req.hook_hold_3s,
            "style": req.style,
        },
    )
    updated_brain = agent.analyze_channel_performance()
    return {"saved": saved, "brain": updated_brain}


@router.get("/mcp/tools")
def list_mcp_tools():
    return {"tools": mcp_registry.list_tools()}


@router.post("/mcp/execute")
def execute_mcp_tool(req: MCPExecuteRequest):
    res = mcp_registry.execute_tool(
        tool_name=req.tool_name,
        params=req.params,
        user_approved=req.user_approved,
    )
    return res.model_dump()


@router.post("/retention/simulate")
def simulate_retention_endpoint(req: RetentionSimulateRequest):
    if not req.script_text.strip():
        raise HTTPException(400, "script_text is required")
    res = simulate_audience_retention(
        topic=req.topic.strip() or "Untitled Video",
        script_text=req.script_text,
        platform=req.platform,
    )
    return res.model_dump()


@router.post("/retention/autofix")
def autofix_retention_endpoint(req: RetentionAutoFixRequest):
    if not req.script_text.strip():
        raise HTTPException(400, "script_text is required")
    return apply_retention_fixes(
        topic=req.topic.strip() or "Untitled Video",
        script_text=req.script_text,
        optimized_hook=req.optimized_hook,
        actionable_rewrites=req.actionable_rewrites,
        platform=req.platform,
    )


class MotionCardsRequest(BaseModel):
    topic: str
    script_text: str
    max_cards: int = Field(default=4, ge=1, le=8)


@router.post("/motion-cards")
def create_motion_cards_endpoint(req: MotionCardsRequest):
    from server.core.motion_graphics import generate_script_motion_pack
    if not req.script_text.strip():
        raise HTTPException(400, "script_text is required")
    return generate_script_motion_pack(req.topic.strip() or "Untitled", req.script_text, max_cards=req.max_cards)


@router.get("/outliers")
def get_viral_outliers(niche: str = "AI", limit: int = 6):
    from server.core.web_grounding import discover_viral_outliers
    return discover_viral_outliers(niche=niche, limit=max(1, min(15, limit)))


class AutopilotRequest(BaseModel):
    topic: str
    platform: str = "YouTube Shorts"
    duration_sec: int = Field(default=45, ge=15, le=180)
    style: str = "Cinematic Documentary"
    target_languages: List[str] = []
    simulate_retention: bool = True
    generate_motion_cards: bool = True
    generate_audio: bool = False


@router.post("/autopilot")
def run_bot_autopilot(req: AutopilotRequest):
    """
    1-Call Universal Bot Webhook for ChatGPT Actions, Antigravity MCP, Grok, and Muse AI.
    Executes: Grounded Research -> Storyboard & QA -> 5-Persona Retention Check ->
    Packaging & Thumbnail Lab -> Optional Motion Cards & Multilingual Localization.
    """
    if not req.topic.strip():
        raise HTTPException(400, "topic is required")

    from server.core.orchestrator import AutonomousStudioOrchestrator
    from server.core.motion_graphics import generate_script_motion_pack
    from server.core.localization_engine import localize_content_pack

    topic = req.topic.strip()
    orch = AutonomousStudioOrchestrator()
    plan = orch.produce_content_pipeline(
        topic=topic,
        duration_sec=req.duration_sec,
        style=req.style,
        auto_approve=True,
    )
    full_script = " ".join(str(s.get("narration", "")).strip() for s in plan.get("scenes", []) if s.get("narration"))

    retention = (
        simulate_audience_retention(topic=topic, script_text=full_script or topic, platform=req.platform).model_dump()
        if req.simulate_retention
        else None
    )
    packaging = PackagingAgent().create_packaging_bundle(
        topic=topic,
        script_summary=plan.get("research_summary", ""),
        platform=req.platform,
    ).model_dump()
    motion_cards = (
        generate_script_motion_pack(topic, full_script or topic, max_cards=3)
        if req.generate_motion_cards
        else None
    )
    localization = (
        localize_content_pack(topic, full_script or topic, req.target_languages, generate_audio=req.generate_audio)
        if req.target_languages
        else None
    )

    return {
        "status": "completed",
        "topic": topic,
        "platform": req.platform,
        "storyboard_plan": plan,
        "retention_simulation": retention,
        "packaging": packaging,
        "motion_cards": motion_cards,
        "localization": localization,
    }


@router.get("/bot-bridge")
def get_bot_bridge_configs():
    """Returns 1-click copy-paste connection configs for Antigravity MCP, ChatGPT Actions, Grok, and Muse AI."""
    import os
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")).replace("\\", "/")
    mcp_config = {
        "mcpServers": {
            "ai-content-studio": {
                "command": "python",
                "args": [f"{project_root}/server/mcp_server.py"],
                "env": {
                    "STUDIO_API_URL": "http://127.0.0.1:8008",
                    "STUDIO_API_TOKEN": "<YOUR_STUDIO_API_TOKEN>",
                },
            }
        }
    }
    webhook_curl = (
        'curl -X POST http://127.0.0.1:8008/api/intelligence/autopilot \\\n'
        '  -H "Content-Type: application/json" \\\n'
        '  -H "Authorization: Bearer <YOUR_STUDIO_API_TOKEN>" \\\n'
        '  -d \'{"topic": "Why AI Chips Changed Computing", "platform": "YouTube Shorts", "target_languages": ["ur", "es"]}\''
    )
    return {
        "openapi_schema_url": "http://127.0.0.1:8008/openapi.json",
        "autopilot_endpoint": "POST http://127.0.0.1:8008/api/intelligence/autopilot",
        "antigravity_mcp_json": mcp_config,
        "chatgpt_actions_instructions": "Expose :8008 via Cloudflare Tunnel or ngrok, import /openapi.json in ChatGPT Custom GPT Actions, and set Bearer Auth = STUDIO_API_TOKEN.",
        "grok_muse_webhook_curl": webhook_curl,
    }
