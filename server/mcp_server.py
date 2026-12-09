"""
server/mcp_server.py

Standard Model Context Protocol (MCP) JSON-RPC 2.0 stdio server for AI Content Studio Pro v3.0.
Allows Antigravity, Claude Desktop, Cursor, and any MCP-compatible AI agent to
autonomously operate the studio (trends, grounded research, retention simulation,
1-call autopilot production, localization, packaging, and motion graphics).

Run:
    python server/mcp_server.py
"""

from __future__ import annotations

import os
import sys
import json
import urllib.request
from typing import Any, Dict, List

STUDIO_API_URL = os.getenv("STUDIO_API_URL", "http://127.0.0.1:8008").rstrip("/")
STUDIO_API_TOKEN = os.getenv("STUDIO_API_TOKEN", "")

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "studio_health_check",
        "description": "Check health of all 12 local & cloud AI Content Studio engines (Ollama, Edge-TTS, GPU FFmpeg, Gemini, Groq, Pexels, fal.ai).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "studio_discover_trends",
        "description": "Scan live web-grounded breakout video opportunities by niche and region.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "niche": {"type": "string", "default": "AI & Technology"},
                "region": {"type": "string", "default": "Global"},
                "count": {"type": "integer", "default": 4},
            },
        },
    },
    {
        "name": "studio_research_topic",
        "description": "Run live web-grounded fact research with clickable source citations.",
        "inputSchema": {
            "type": "object",
            "properties": {"topic": {"type": "string"}},
            "required": ["topic"],
        },
    },
    {
        "name": "studio_simulate_retention",
        "description": "Simulate 5 synthetic viewer personas watching a draft script to predict 3s hook hold, retention curve, and exact drop-off fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script_text": {"type": "string"},
                "platform": {"type": "string", "default": "YouTube Shorts"},
            },
            "required": ["topic", "script_text"],
        },
    },
    {
        "name": "studio_autopilot_produce",
        "description": "1-call autonomous content production: grounded research -> storyboard & QA self-healing -> 5-persona retention check -> packaging/thumbnail lab -> optional multilingual dubbing & motion cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "platform": {"type": "string", "default": "YouTube Shorts"},
                "duration_sec": {"type": "integer", "default": 45},
                "style": {"type": "string", "default": "Cinematic Documentary"},
                "target_languages": {"type": "array", "items": {"type": "string"}, "default": []},
                "simulate_retention": {"type": "boolean", "default": True},
                "generate_motion_cards": {"type": "boolean", "default": True},
            },
            "required": ["topic"],
        },
    },
    {
        "name": "studio_localize_pack",
        "description": "Culturally adapt a script into multiple languages (ur, hi, ar, es, pt, fr, de, en) with optional $0 Edge-TTS neural WAV dubs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "script_text": {"type": "string"},
                "target_languages": {"type": "array", "items": {"type": "string"}, "default": ["ur", "es"]},
                "generate_audio": {"type": "boolean", "default": False},
            },
            "required": ["topic", "script_text"],
        },
    },
    {
        "name": "studio_generate_packaging",
        "description": "Generate CTR-ranked A/B titles, thumbnail concepts, SEO tags, and pinned comment hook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "niche": {"type": "string", "default": "General"},
                "script_summary": {"type": "string", "default": ""},
            },
            "required": ["topic"],
        },
    },
]


def _call_studio_api(method: str, path: str, payload: Dict[str, Any] | None = None) -> Any:
    url = f"{STUDIO_API_URL}{path}"
    headers = {"Content-Type": "application/json"}
    if STUDIO_API_TOKEN:
        headers["Authorization"] = f"Bearer {STUDIO_API_TOKEN}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def dispatch_tool(name: str, args: Dict[str, Any]) -> Any:
    if name == "studio_health_check":
        return _call_studio_api("GET", "/api/intelligence/health-check")
    if name == "studio_discover_trends":
        return _call_studio_api("POST", "/api/intelligence/trends", args)
    if name == "studio_research_topic":
        return _call_studio_api("POST", "/api/intelligence/research", args)
    if name == "studio_simulate_retention":
        return _call_studio_api("POST", "/api/intelligence/retention/simulate", args)
    if name == "studio_autopilot_produce":
        return _call_studio_api("POST", "/api/intelligence/autopilot", args)
    if name == "studio_localize_pack":
        return _call_studio_api("POST", "/api/localize/pack", args)
    if name == "studio_generate_packaging":
        return _call_studio_api("POST", "/api/intelligence/packaging", args)
    raise ValueError(f"Unknown MCP tool: {name}")


def handle_jsonrpc_message(msg: Dict[str, Any]) -> Dict[str, Any] | None:
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ai-content-studio", "version": "3.1.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        try:
            output = dispatch_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(output, indent=2, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error executing {tool_name}: {e}"}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            reply = handle_jsonrpc_message(msg)
            if reply is not None:
                sys.stdout.write(json.dumps(reply) + "\n")
                sys.stdout.flush()
        except Exception as e:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
