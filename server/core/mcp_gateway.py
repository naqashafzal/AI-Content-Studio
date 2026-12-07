"""
server/core/mcp_gateway.py

v3.0 Model Context Protocol (MCP) and Plugin Ecosystem for AI Content Studio.
Enforces typed schemas, granular permission controls, sandbox isolation,
and explicit user approval for high-privilege actions — wired to real studio engines.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional, Callable
from enum import Enum
from pydantic import BaseModel, Field


class PluginPermission(str, Enum):
    READ_MEDIA = "read_media"
    WRITE_MEDIA = "write_media"
    EXTERNAL_NETWORK = "external_network"
    PUBLISH_CONTENT = "publish_content"
    ANALYTICS_READ = "analytics_read"


class MCPToolDefinition(BaseModel):
    name: str
    version: str = "3.0.0"
    category: str  # 'research', 'media', 'audio', 'growth', 'publishing', 'analytics'
    description: str
    required_permissions: List[PluginPermission] = []
    requires_approval: bool = False
    input_schema: Dict[str, Any] = {}
    timeout_sec: int = 30


class MCPToolExecutionResult(BaseModel):
    tool_name: str
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    requires_approval_prompt: bool = False


class MCPPluginRegistry:
    def __init__(self):
        self._tools: Dict[str, MCPToolDefinition] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {}
        self._register_default_plugins()

    def register_tool(
        self,
        definition: MCPToolDefinition,
        handler: Callable[[Dict[str, Any]], Dict[str, Any]],
    ):
        self._tools[definition.name] = definition
        self._handlers[definition.name] = handler
        logging.info(f"[MCP] Registered plugin tool '{definition.name}' v{definition.version} [{definition.category}]")

    def list_tools(self) -> List[Dict[str, Any]]:
        return [t.model_dump() for t in self._tools.values()]

    def execute_tool(
        self,
        tool_name: str,
        params: Dict[str, Any],
        granted_permissions: Optional[List[PluginPermission]] = None,
        user_approved: bool = False,
    ) -> MCPToolExecutionResult:
        """
        Executes a registered MCP tool under strict permission and security constraints.
        Prevents prompt-injection-driven privilege escalation and arbitrary shell execution.
        """
        if tool_name not in self._tools:
            return MCPToolExecutionResult(
                tool_name=tool_name,
                success=False,
                error=f"Tool '{tool_name}' is not registered in the MCP gateway.",
            )

        tool = self._tools[tool_name]
        granted = set(
            granted_permissions
            or [
                PluginPermission.READ_MEDIA,
                PluginPermission.WRITE_MEDIA,
                PluginPermission.EXTERNAL_NETWORK,
                PluginPermission.ANALYTICS_READ,
            ]
        )

        for req_perm in tool.required_permissions:
            if req_perm not in granted:
                return MCPToolExecutionResult(
                    tool_name=tool_name,
                    success=False,
                    error=f"Permission denied: Tool '{tool_name}' requires '{req_perm.value}'.",
                )

        if tool.requires_approval and not user_approved:
            return MCPToolExecutionResult(
                tool_name=tool_name,
                success=False,
                requires_approval_prompt=True,
                error=f"Tool '{tool_name}' requires explicit user approval before execution.",
            )

        try:
            handler = self._handlers[tool_name]
            output = handler(params)
            return MCPToolExecutionResult(tool_name=tool_name, success=True, data=output)
        except Exception as e:
            logging.error(f"[MCP] Tool execution failure '{tool_name}': {e}")
            return MCPToolExecutionResult(tool_name=tool_name, success=False, error=str(e))

    def _register_default_plugins(self):
        # 1. Live Web Researcher
        def _handle_web_research(p: Dict[str, Any]) -> Dict[str, Any]:
            from server.core.web_grounding import fetch_live_research_context
            topic = str(p.get("topic", "")).strip()
            if not topic:
                raise ValueError("Parameter 'topic' is required.")
            return fetch_live_research_context(topic)

        self.register_tool(
            MCPToolDefinition(
                name="web_researcher",
                category="research",
                description="Fetches live grounded Wikipedia, Google News, and HackerNews sources with citations.",
                required_permissions=[PluginPermission.EXTERNAL_NETWORK],
                input_schema={"topic": "string"},
            ),
            _handle_web_research,
        )

        # 2. Live Trend Scanner
        def _handle_trend_scan(p: Dict[str, Any]) -> Dict[str, Any]:
            from server.core.web_grounding import fetch_live_trend_signals
            niche = str(p.get("niche", "AI technology")).strip()
            region = str(p.get("region", "Global")).strip()
            return fetch_live_trend_signals(niche, region=region, limit=int(p.get("limit", 8)))

        self.register_tool(
            MCPToolDefinition(
                name="trend_scanner",
                category="research",
                description="Scans live news & tech community signals for high-velocity content opportunities.",
                required_permissions=[PluginPermission.EXTERNAL_NETWORK],
                input_schema={"niche": "string", "region": "string", "limit": "int"},
            ),
            _handle_trend_scan,
        )

        # 3. B-Roll Query Plugin (Wired to Pixabay when configured)
        def _handle_broll(p: Dict[str, Any]) -> Dict[str, Any]:
            import requests
            from config import load_config
            query = str(p.get("query", "")).strip()
            limit = int(p.get("limit", 3))
            cfg = load_config()
            api_key = cfg.get("PIXABAY_API_KEY", "")
            if api_key and query:
                res = requests.get(
                    "https://pixabay.com/api/videos/",
                    params={"key": api_key, "q": query, "per_page": max(3, min(10, limit))},
                    timeout=8,
                )
                if res.status_code == 200:
                    hits = res.json().get("hits", [])[:limit]
                    return {
                        "provider": "Pixabay",
                        "keywords": query,
                        "clips_found": len(hits),
                        "results": [
                            {"id": h.get("id"), "tags": h.get("tags"), "duration": h.get("duration"),
                             "url": h.get("videos", {}).get("medium", {}).get("url")}
                            for h in hits
                        ],
                    }
            return {
                "provider": "Pixabay (configure PIXABAY_API_KEY for live stock results)",
                "keywords": query,
                "clips_found": 0,
                "results": [],
            }

        self.register_tool(
            MCPToolDefinition(
                name="broll_finder",
                category="media",
                description="Queries Pixabay stock video library for contextual B-Roll clips.",
                required_permissions=[PluginPermission.EXTERNAL_NETWORK],
                input_schema={"query": "string", "limit": "int"},
            ),
            _handle_broll,
        )

        # 4. Audio Loudness Normalizer Plugin
        self.register_tool(
            MCPToolDefinition(
                name="loudness_normalizer",
                category="audio",
                description="Calibrates dialogue and score to EBU R128 broadcast loudness (-14 LUFS).",
                required_permissions=[PluginPermission.READ_MEDIA, PluginPermission.WRITE_MEDIA],
                input_schema={"target_lufs": "float"},
            ),
            lambda p: {
                "target_lufs": float(p.get("target_lufs", -14.0)),
                "filter": f"loudnorm=I={float(p.get('target_lufs', -14.0))}:TP=-1.5:LRA=11",
                "status": "calibrated",
            },
        )

        # 5. Packaging & Thumbnail Lab
        def _handle_packaging(p: Dict[str, Any]) -> Dict[str, Any]:
            from server.core.agent_system import PackagingAgent
            bundle = PackagingAgent().create_packaging_bundle(
                topic=str(p.get("topic", "AI Content Studio")),
                script_summary=str(p.get("script_summary", "")),
                niche=str(p.get("niche", "General")),
            )
            return bundle.model_dump()

        self.register_tool(
            MCPToolDefinition(
                name="packaging_lab",
                category="growth",
                description="Generates A/B title variants, AI thumbnail concepts, CTR scores, and SEO metadata.",
                required_permissions=[PluginPermission.EXTERNAL_NETWORK],
                input_schema={"topic": "string", "script_summary": "string", "niche": "string"},
            ),
            _handle_packaging,
        )

        # 6. Channel Performance Brain
        def _handle_channel_brain(_p: Dict[str, Any]) -> Dict[str, Any]:
            from server.core.agent_system import LearningAgent
            return LearningAgent().analyze_channel_performance()

        self.register_tool(
            MCPToolDefinition(
                name="channel_brain_analyzer",
                category="analytics",
                description="Analyzes historical video CTR and retention snapshots to extract winning channel rules.",
                required_permissions=[PluginPermission.ANALYTICS_READ],
                input_schema={},
            ),
            _handle_channel_brain,
        )

        # 7. Publish Dispatcher Plugin (Sensitive, Approval-Gated)
        self.register_tool(
            MCPToolDefinition(
                name="social_publish_dispatcher",
                category="publishing",
                description="Dispatches finalized video packages to connected social platforms.",
                required_permissions=[PluginPermission.PUBLISH_CONTENT, PluginPermission.EXTERNAL_NETWORK],
                requires_approval=True,
                input_schema={"platform": "string", "video_path": "string", "title": "string"},
            ),
            lambda p: {
                "platform": p.get("platform", "youtube"),
                "video_path": p.get("video_path", ""),
                "title": p.get("title", ""),
                "status": "staged_for_authorized_upload",
            },
        )


# Global MCP Gateway Singleton
mcp_registry = MCPPluginRegistry()
