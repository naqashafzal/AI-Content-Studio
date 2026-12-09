"""
server/core/retention_simulator.py

Milestone 2: Pre-Publish Synthetic Audience Retention Simulator.
Evaluates any video script or storyboard BEFORE rendering using 5 distinct viewer personas
(Busy Scroller, Skeptical Fact-Checker, Niche Enthusiast, Visual & Pacing Critic, Story & Payoff Viewer),
predicts second-by-second retention curves, flags exact swipe-away timestamps, and performs
1-click script auto-rewriting to eliminate drop-offs.
"""

from __future__ import annotations

import re
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from server.core.model_gateway import gateway


class PersonaVerdict(BaseModel):
    persona_name: str
    persona_role: str
    hook_score: int = Field(ge=0, le=100)
    completion_probability: int = Field(ge=0, le=100)
    drop_off_second: Optional[float] = None
    drop_off_reason: str
    exact_fix: str


class RetentionPoint(BaseModel):
    second: float
    retention_pct: int = Field(ge=0, le=100)
    note: str = ""


class RetentionSimulationResult(BaseModel):
    topic: str
    platform: str = "YouTube Shorts"
    estimated_duration_sec: float
    overall_retention_score: int = Field(ge=0, le=100)
    predicted_3s_hold_pct: int = Field(ge=0, le=100)
    predicted_avg_view_pct: int = Field(ge=0, le=100)
    viral_verdict: str
    optimized_hook: str
    critical_drop_offs: List[Dict[str, Any]] = []
    retention_curve: List[RetentionPoint] = []
    persona_verdicts: List[PersonaVerdict] = []
    actionable_rewrites: List[str] = []
    engine_used: str = "llm"


WEAK_OPENERS = (
    "hey guys",
    "welcome back",
    "in this video",
    "today we are going to",
    "today i want to talk",
    "hello everyone",
    "what's up guys",
    "before we start",
    "don't forget to subscribe",
)


def _estimate_duration_sec(script_text: str) -> float:
    words = len(re.findall(r"\w+", script_text or ""))
    # Typical energetic narration: ~2.6 words/sec (~155 WPM)
    return round(max(8.0, words / 2.6), 1)


def _deterministic_retention_fallback(
    topic: str,
    script_text: str,
    platform: str = "YouTube Shorts",
) -> RetentionSimulationResult:
    """Offline heuristic retention engine when no LLM provider is configured."""
    dur = _estimate_duration_sec(script_text)
    lower = (script_text or "").lower().strip()
    first_120 = lower[:120]
    has_weak_opener = any(w in first_120 for w in WEAK_OPENERS)
    has_numbers = bool(re.search(r"\d+", script_text or ""))
    has_question = "?" in (script_text or "")[:180]
    sentences = [s.strip() for s in re.split(r"[.!?]+", script_text or "") if s.strip()]
    long_sentences = [s for s in sentences if len(s.split()) > 24]

    hold_3s = 58 if has_weak_opener else (84 if (has_numbers or has_question) else 74)
    avg_view = max(35, min(88, hold_3s - (10 if len(long_sentences) >= 2 else 4)))
    overall = int(round(hold_3s * 0.45 + avg_view * 0.55))

    drop_sec = 2.5 if has_weak_opener else round(min(dur * 0.45, 14.0), 1)
    drop_reason = (
        "Slow generic greeting in the first 3 seconds triggers immediate thumb-swipe."
        if has_weak_opener
        else "Mid-script exposition runs too long without a fresh pattern interrupt or concrete number."
    )

    curve: List[RetentionPoint] = []
    steps = 8
    for i in range(steps + 1):
        sec = round((dur * i) / steps, 1)
        if i == 0:
            pct, note = 100, "Start"
        elif i == 1:
            pct, note = hold_3s, "3s Hook Hold"
        else:
            decay = (100 - avg_view) * (i / steps) * 0.85
            pct = max(18, min(98, int(round(hold_3s - decay * 0.55))))
            note = "Drop-off risk" if abs(sec - drop_sec) <= (dur / steps) else ""
        curve.append(RetentionPoint(second=sec, retention_pct=pct, note=note))

    personas = [
        PersonaVerdict(
            persona_name="Maya — Busy Scroller",
            persona_role="Mobile Shorts / TikTok Viewer",
            hook_score=hold_3s,
            completion_probability=max(25, hold_3s - 12),
            drop_off_second=2.5 if has_weak_opener else round(dur * 0.6, 1),
            drop_off_reason=drop_reason,
            exact_fix="Cut any greeting; open directly with the most surprising claim or number in under 8 words.",
        ),
        PersonaVerdict(
            persona_name="Dr. Tariq — Skeptical Fact-Checker",
            persona_role="Analytical / Data-Driven Viewer",
            hook_score=80 if has_numbers else 62,
            completion_probability=78 if has_numbers else 56,
            drop_off_second=round(dur * 0.35, 1),
            drop_off_reason="Needs a concrete stat, date, or named source to trust the premise." if not has_numbers else "Strong evidence; keep claims concise.",
            exact_fix="Insert one concrete metric or real-world example within the first 10 seconds.",
        ),
        PersonaVerdict(
            persona_name="Alex — Niche Enthusiast",
            persona_role="Core Subscriber",
            hook_score=76,
            completion_probability=74,
            drop_off_second=round(dur * 0.55, 1),
            drop_off_reason="Wants a non-obvious counter-intuitive insight rather than surface summary.",
            exact_fix="Add one 'most people miss this' reveal in the middle beat.",
        ),
        PersonaVerdict(
            persona_name="Zara — Visual & Pacing Critic",
            persona_role="Short-Form Retention Editor",
            hook_score=72 if not long_sentences else 58,
            completion_probability=70 if not long_sentences else 52,
            drop_off_second=round(dur * 0.4, 1),
            drop_off_reason=f"Found {len(long_sentences)} long sentence(s) (>24 words) that slow visual cut cadence." if long_sentences else "Pacing is crisp; reinforce with a B-roll cut every 3-4 seconds.",
            exact_fix="Split any sentence longer than 16 words into two punchy beats with a visual cut.",
        ),
        PersonaVerdict(
            persona_name="Omar — Story & Payoff Viewer",
            persona_role="Narrative Audience",
            hook_score=75,
            completion_probability=72,
            drop_off_second=round(dur * 0.85, 1),
            drop_off_reason="Ending needs a sharper payoff callback to the opening hook.",
            exact_fix="Close by directly resolving the question opened in line 1 with a memorable 1-line takeaway.",
        ),
    ]

    verdict = "High Viral Potential" if overall >= 80 else ("Solid — Needs Hook Polish" if overall >= 65 else "High Drop-Off Risk — Rewrite Hook")
    optimized_hook = f"Stop scrolling — here is what nobody told you about {topic}."

    return RetentionSimulationResult(
        topic=topic,
        platform=platform,
        estimated_duration_sec=dur,
        overall_retention_score=overall,
        predicted_3s_hold_pct=hold_3s,
        predicted_avg_view_pct=avg_view,
        viral_verdict=verdict,
        optimized_hook=optimized_hook,
        critical_drop_offs=[{"second": drop_sec, "severity": "high" if has_weak_opener else "medium", "reason": drop_reason}],
        retention_curve=curve,
        persona_verdicts=personas,
        actionable_rewrites=[
            "Replace the opening line with an immediate curiosity-gap hook (under 10 words).",
            "Break long exposition sentences into 10–14 word punchy beats.",
            "Inject a visual/data pattern interrupt near the 40% mark to reset viewer attention.",
        ],
        engine_used="heuristic",
    )


def simulate_audience_retention(
    topic: str,
    script_text: str,
    platform: str = "YouTube Shorts",
) -> RetentionSimulationResult:
    """
    Simulates 5 distinct synthetic viewer personas watching the script before rendering,
    returning second-by-second retention curve, drop-off timestamps, and exact rewrite fixes.
    """
    est_dur = _estimate_duration_sec(script_text)
    prompt = f"""You are a world-class YouTube & Short-Form Audience Retention Scientist.
Simulate 5 realistic viewer personas watching this video script BEFORE it is rendered:
1. Maya — Busy Scroller (Mobile Shorts/TikTok thumb — ruthless on seconds 0-3)
2. Dr. Tariq — Skeptical Fact-Checker (demands proof, numbers, zero fluff)
3. Alex — Niche Enthusiast (wants novel insight, hates recycled basics)
4. Zara — Visual & Pacing Critic (flags slow sentences, dead air, lack of pattern interrupts)
5. Omar — Story & Payoff Viewer (judges narrative tension and ending payoff)

Topic: {topic}
Platform: {platform}
Estimated Spoken Duration: {est_dur} seconds

SCRIPT TO SIMULATE:
{script_text[:5500]}

Return JSON ONLY matching this exact schema:
{{
  "topic": "{topic}",
  "platform": "{platform}",
  "estimated_duration_sec": {est_dur},
  "overall_retention_score": int (1-100),
  "predicted_3s_hold_pct": int (1-100),
  "predicted_avg_view_pct": int (1-100),
  "viral_verdict": "Short 3-5 word verdict",
  "optimized_hook": "Rewritten ultra-high-retention 3-second opening hook line",
  "critical_drop_offs": [
    {{"second": float, "severity": "high | medium", "reason": "Why viewers swipe away at this exact second"}}
  ],
  "retention_curve": [
    {{"second": 0.0, "retention_pct": 100, "note": "Start"}},
    {{"second": 3.0, "retention_pct": 82, "note": "3s Hook Hold"}}
  ],
  "persona_verdicts": [
    {{
      "persona_name": "Maya — Busy Scroller",
      "persona_role": "Mobile Shorts Viewer",
      "hook_score": int (1-100),
      "completion_probability": int (1-100),
      "drop_off_second": float,
      "drop_off_reason": "Specific reason tied to the script",
      "exact_fix": "Concrete 1-sentence edit to keep this viewer watching"
    }}
  ],
  "actionable_rewrites": ["Specific edit 1", "Specific edit 2", "Specific edit 3"]
}}

Include 8-10 evenly spaced points in retention_curve from 0.0 to {est_dur}s and all 5 personas in persona_verdicts."""

    try:
        data = gateway.generate_json(
            prompt,
            system_prompt="You are a ruthless, data-driven audience retention simulator.",
            task="qa",
        )
        data["engine_used"] = "llm"
        return RetentionSimulationResult(**data)
    except Exception as e:
        logging.warning(f"[RetentionSimulator] Falling back to offline retention engine: {e}")
        return _deterministic_retention_fallback(topic, script_text, platform=platform)


def apply_retention_fixes(
    topic: str,
    script_text: str,
    optimized_hook: str,
    actionable_rewrites: List[str],
    platform: str = "YouTube Shorts",
) -> Dict[str, Any]:
    """Rewrites the script applying all retention simulator fixes in 1 click."""
    fixes_block = "\n".join(f"- {r}" for r in (actionable_rewrites or []))
    prompt = f"""You are an elite viral script doctor.
Rewrite this {platform} script on "{topic}" so it achieves 85%+ 3-second hold and maximum completion rate.

USE THIS OPENING HOOK (or make it even sharper):
{optimized_hook}

FIX THESE EXACT RETENTION DROP-OFFS:
{fixes_block}

ORIGINAL SCRIPT:
{script_text[:5500]}

Return JSON ONLY:
{{
  "rewritten_script": "Full tightened, high-retention spoken script ready for TTS",
  "changes_summary": ["Change 1", "Change 2", "Change 3"],
  "estimated_retention_lift_pct": int (5-35)
}}"""

    try:
        data = gateway.generate_json(
            prompt,
            system_prompt="You are an elite short-form & YouTube script doctor.",
            task="creative",
        )
        return {
            "rewritten_script": str(data.get("rewritten_script", "")).strip() or script_text,
            "changes_summary": data.get("changes_summary", actionable_rewrites[:3]),
            "estimated_retention_lift_pct": int(data.get("estimated_retention_lift_pct", 15)),
            "engine_used": "llm",
        }
    except Exception as e:
        logging.warning(f"[RetentionSimulator] Auto-fix offline fallback: {e}")
        # Clean deterministic polish: swap opening sentence with optimized_hook & trim greetings
        cleaned = re.sub(r"^(?:hey guys|welcome back|hello everyone|in this video)[^.!?]*[.!?]\s*", "", script_text.strip(), flags=re.IGNORECASE)
        rewritten = f"{optimized_hook.strip()}\n\n{cleaned}"
        return {
            "rewritten_script": rewritten,
            "changes_summary": ["Replaced opening with high-retention 3-second hook", "Stripped slow intro filler"],
            "estimated_retention_lift_pct": 14,
            "engine_used": "heuristic",
        }
