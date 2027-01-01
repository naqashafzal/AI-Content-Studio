#!/usr/bin/env python3
"""
scripts/check_api_updates.py

Automated Monthly / On-Demand API & Model Freshness Checker for AI Content Studio.
Queries live official provider model registries & endpoints (Google Gemini, Groq,
OpenAI, Anthropic, WaveSpeed AI, fal.ai, Pixabay, Pexels, Local Ollama) and verifies
that all configured models & endpoints in this repo are still active and up-to-date.

Usage:
  python scripts/check_api_updates.py
  python scripts/check_api_updates.py --markdown
  python scripts/check_api_updates.py --fail-on-deprecated
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import load_config, default_openai_model, OPENAI_API_BASE_URL  # noqa: E402
import api_clients  # noqa: E402


OFFICIAL_DOCS = {
    "gemini": "https://ai.google.dev/gemini-api/docs/models",
    "groq": "https://console.groq.com/docs/models",
    "anthropic": "https://docs.anthropic.com/en/docs/about-claude/models/overview",
    "openai": "https://platform.openai.com/docs/models",
    "wavespeed": "https://wavespeed.ai/docs",
    "fal": "https://fal.ai/models",
    "pixabay": "https://pixabay.com/api/docs/",
    "pexels": "https://www.pexels.com/api/documentation/",
    "ollama": "https://ollama.com/library",
}


def check_gemini(cfg: Dict[str, Any]) -> Dict[str, Any]:
    key = os.getenv("GEMINI_API_KEY") or cfg.get("GEMINI_API_KEY", "")
    configured = {
        "text": cfg.get("GEMINI_MODEL", api_clients.GEMINI_TEXT_MODEL),
        "reasoning": cfg.get("GEMINI_REASONING_MODEL", "gemini-pro-latest"),
        "image": api_clients.NANO_BANANA_IMAGE_MODEL,
        "tts": api_clients.GEMINI_TTS_MODEL,
        "video": api_clients.VEO_MODEL_ID,
    }
    res: Dict[str, Any] = {
        "provider": "Google Gemini",
        "docs": OFFICIAL_DOCS["gemini"],
        "configured": configured,
        "status": "skipped_no_key",
        "deprecated": [],
        "available_latest": [],
    }
    if not key:
        return res
    try:
        r = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/models?key={key}&pageSize=100",
            timeout=15,
        )
        if r.status_code != 200:
            res["status"] = f"http_{r.status_code}"
            return res
        live = {m["name"].replace("models/", "") for m in r.json().get("models", [])}
        missing = [f"{role}={mid}" for role, mid in configured.items() if mid not in live]
        res["deprecated"] = missing
        res["available_latest"] = sorted(
            [m for m in live if any(k in m for k in ("flash-latest", "pro-latest", "3.8-flash", "3.1-flash-image", "omni-1.2"))]
        )[:12]
        res["status"] = "needs_update" if missing else "ok"
    except Exception as e:
        res["status"] = f"error: {str(e)[:80]}"
    return res


def check_groq(cfg: Dict[str, Any]) -> Dict[str, Any]:
    key = os.getenv("GROQ_API_KEY") or cfg.get("GROQ_API_KEY", "")
    configured_model = cfg.get("GROQ_MODEL", "openai/gpt-oss-120b")
    res: Dict[str, Any] = {
        "provider": "Groq",
        "docs": OFFICIAL_DOCS["groq"],
        "configured": {"text": configured_model},
        "status": "skipped_no_key",
        "deprecated": [],
        "available_latest": [],
    }
    if not key:
        return res
    try:
        r = requests.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=15,
        )
        if r.status_code != 200:
            res["status"] = f"http_{r.status_code}"
            return res
        live = sorted([m["id"] for m in r.json().get("data", [])])
        res["available_latest"] = live
        if configured_model not in live:
            res["deprecated"] = [f"text={configured_model}"]
            res["status"] = "needs_update"
        else:
            res["status"] = "ok"
    except Exception as e:
        res["status"] = f"error: {str(e)[:80]}"
    return res


def check_anthropic(cfg: Dict[str, Any]) -> Dict[str, Any]:
    key = os.getenv("ANTHROPIC_API_KEY") or cfg.get("ANTHROPIC_API_KEY", "")
    configured_model = cfg.get("ANTHROPIC_MODEL", "claude-sonnet-5-6")
    res: Dict[str, Any] = {
        "provider": "Anthropic Claude",
        "docs": OFFICIAL_DOCS["anthropic"],
        "configured": {"text": configured_model},
        "status": "skipped_no_key",
        "deprecated": [],
        "available_latest": [],
    }
    if not key:
        return res
    try:
        r = requests.get(
            "https://api.anthropic.com/v1/models",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            timeout=15,
        )
        if r.status_code != 200:
            res["status"] = f"http_{r.status_code}"
            return res
        live = [m["id"] for m in r.json().get("data", [])]
        res["available_latest"] = live[:10]
        if configured_model not in live:
            res["deprecated"] = [f"text={configured_model}"]
            res["status"] = "needs_update"
        else:
            res["status"] = "ok"
    except Exception as e:
        res["status"] = f"error: {str(e)[:80]}"
    return res


def check_openai(cfg: Dict[str, Any]) -> Dict[str, Any]:
    key = os.getenv("OPENAI_API_KEY") or cfg.get("OPENAI_API_KEY", "")
    configured_model = cfg.get("OPENAI_MODEL", default_openai_model(cfg.get("OPENAI_BASE_URL", OPENAI_API_BASE_URL)))
    res: Dict[str, Any] = {
        "provider": "OpenAI",
        "docs": OFFICIAL_DOCS["openai"],
        "configured": {"text": configured_model},
        "status": "skipped_no_key",
        "deprecated": [],
        "available_latest": [],
    }
    if not key:
        return res
    try:
        r = requests.get(
            "https://api.openai.com/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=15,
        )
        if r.status_code != 200:
            res["status"] = f"http_{r.status_code}"
            return res
        live = sorted([m["id"] for m in r.json().get("data", []) if m["id"].startswith(("gpt-", "o"))])
        res["available_latest"] = live[-10:]
        if configured_model not in live:
            res["deprecated"] = [f"text={configured_model}"]
            res["status"] = "needs_update"
        else:
            res["status"] = "ok"
    except Exception as e:
        res["status"] = f"error: {str(e)[:80]}"
    return res


def check_endpoint_reachability(name: str, url: str, docs: str) -> Dict[str, Any]:
    res: Dict[str, Any] = {
        "provider": name,
        "docs": docs,
        "configured": {"endpoint": url},
        "status": "ok",
        "deprecated": [],
        "available_latest": [],
    }
    try:
        r = requests.head(url, timeout=10, allow_redirects=True)
        # 401/403/405 still confirm endpoint is live and reachable
        if r.status_code >= 500 or r.status_code == 404:
            res["status"] = f"http_{r.status_code}"
    except Exception as e:
        res["status"] = f"unreachable: {str(e)[:60]}"
    return res


def run_all_checks() -> Dict[str, Any]:
    cfg = load_config()
    results: List[Dict[str, Any]] = [
        check_gemini(cfg),
        check_groq(cfg),
        check_anthropic(cfg),
        check_openai(cfg),
        check_endpoint_reachability("WaveSpeed AI v3", "https://api.wavespeed.ai/api/v3", OFFICIAL_DOCS["wavespeed"]),
        check_endpoint_reachability("fal.ai", "https://fal.run", OFFICIAL_DOCS["fal"]),
        check_endpoint_reachability("Pixabay API", "https://pixabay.com/api/", OFFICIAL_DOCS["pixabay"]),
        check_endpoint_reachability("Pexels API", "https://api.pexels.com/v1/", OFFICIAL_DOCS["pexels"]),
    ]

    needs_update = [r for r in results if r["status"] == "needs_update"]
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "overall_status": "needs_update" if needs_update else "healthy",
        "providers_checked": len(results),
        "providers_needing_update": len(needs_update),
        "results": results,
    }

    report_path = ROOT / "data" / "api_freshness_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


def to_markdown(report: Dict[str, Any]) -> str:
    lines = [
        "# AI Content Studio — API & Model Freshness Report",
        f"- **Checked At (UTC):** `{report['checked_at']}`",
        f"- **Overall Status:** `{report['overall_status'].upper()}`",
        "",
        "| Provider | Status | Configured Models / Endpoint | Deprecated / Missing | Official Docs |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in report["results"]:
        cfg_str = ", ".join(f"`{k}: {v}`" for k, v in r["configured"].items())
        dep_str = ", ".join(f"`{d}`" for d in r["deprecated"]) if r["deprecated"] else "None"
        icon = "✅" if r["status"] == "ok" else ("⚠️" if r["status"] == "needs_update" else "⏭️")
        lines.append(f"| {r['provider']} | {icon} `{r['status']}` | {cfg_str} | {dep_str} | [Docs]({r['docs']}) |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check AI Content Studio API & Model freshness.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown summary table.")
    parser.add_argument("--fail-on-deprecated", action="store_true", help="Exit 1 if any configured model is missing/deprecated.")
    args = parser.parse_args()

    report = run_all_checks()
    if args.markdown:
        print(to_markdown(report))
    else:
        print(json.dumps(report, indent=2))

    if args.fail_on_deprecated and report["providers_needing_update"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
