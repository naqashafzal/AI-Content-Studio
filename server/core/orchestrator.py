"""
server/core/orchestrator.py

Unified Autonomous Content Creation Orchestrator that coordinates:
Strategy -> Trend Discovery -> Deep Research -> Storyboard & Scriptwriting ->
Technical & Creative QA -> Editing Timeline -> Export -> Learning.
"""

import os
import re
import json
import logging
from typing import Dict, Any, Optional, List

from server.core.agent_system import (
    StrategyAgent, TrendDiscoveryAgent, ResearchAgent, 
    CreativeDirectorAgent, QualityAssuranceAgent, LearningAgent,
    VideoScriptPlan
)
from server.core.queue import update_job, add_log, save_stage_checkpoint, get_stage_checkpoint, get_job, manager
from config import load_config

class AutonomousStudioOrchestrator:
    def __init__(self, job_id: Optional[str] = None):
        self.job_id = job_id
        self.strategy_agent = StrategyAgent()
        self.trend_agent = TrendDiscoveryAgent()
        self.research_agent = ResearchAgent()
        self.director_agent = CreativeDirectorAgent()
        self.qa_agent = QualityAssuranceAgent()
        self.learning_agent = LearningAgent()

    def _log(self, msg: str):
        logging.info(f"[Orchestrator:{self.job_id}] {msg}")
        if self.job_id:
            add_log(self.job_id, msg)

    def _update_progress(self, step: str, progress: float):
        if self.job_id:
            update_job(self.job_id, step=step, progress=progress)

    def produce_content_pipeline(
        self, 
        topic: str, 
        duration_sec: int = 45, 
        style: str = "Cinematic Documentary", 
        region: str = "Global",
        auto_approve: bool = False
    ) -> Dict[str, Any]:
        """
        Executes end-to-end intelligent creative pipeline with checkpoints and validation.
        """
        self._update_progress("Synthesizing Strategy & Preferences", 0.05)
        self._log(f"Starting Autonomous Creative Production for topic: '{topic}'")

        # 1. Learning Check: Inject saved user preferences
        preferred_style = self.learning_agent.get_preference("user_preference", "default_style", style)
        self._log(f"Loaded active style profile: '{preferred_style}'")

        # 2. Research Phase
        self._update_progress("Deep Research & Fact Verification", 0.20)
        research = self.research_agent.research_topic(topic)
        self._log(f"Research complete: {len(research.key_insights)} insights, {len(research.facts_ledger)} verified facts.")
        if self.job_id:
            save_stage_checkpoint(self.job_id, "research", research.model_dump())

        # 3. Creative Storyboard & Scriptwriting
        self._update_progress("Directing Scenes & Writing Script", 0.45)
        script_plan = self.director_agent.create_storyboard_plan(
            topic=topic,
            research=research,
            target_duration_sec=duration_sec,
            style=preferred_style
        )
        self._log(f"Script planned: '{script_plan.title}' with {len(script_plan.scenes)} scenes.")

        # 4. Quality Assurance Review & Autonomous Self-Healing Retry Loop
        self._update_progress("Quality Assurance Inspection", 0.65)
        qa_result = self.qa_agent.review_plan(script_plan, research)
        self._log(f"Initial QA Score: {qa_result.score}/100. Passed: {qa_result.passed}")

        # Self-healing loop: if QA score < 80, automatically critique and rewrite
        max_retries = 2
        retry_count = 0
        while (not qa_result.passed or qa_result.score < 80) and retry_count < max_retries:
            retry_count += 1
            critique_feedback = (
                f"Issues to fix:\n"
                f"- Defects: {', '.join(qa_result.technical_defects) if qa_result.technical_defects else 'None'}\n"
                f"- Improvements needed: {', '.join(qa_result.creative_improvements)}\n"
                f"- Recommendations: {', '.join(qa_result.recommended_repairs)}"
            )
            self._update_progress(f"Autonomous Script Revision (Pass {retry_count})", 0.50 + (retry_count * 0.08))
            self._log(f"QA threshold not met ({qa_result.score}/100). Triggering autonomous revision pass {retry_count}/{max_retries}...")
            
            # Preserve any scenes marked locked
            locked = [s for s in script_plan.scenes if s.locked]
            script_plan = self.director_agent.create_storyboard_plan(
                topic=topic,
                research=research,
                target_duration_sec=duration_sec,
                style=preferred_style,
                feedback=critique_feedback,
                locked_scenes=locked
            )
            qa_result = self.qa_agent.review_plan(script_plan, research)
            self._log(f"Revision pass {retry_count} QA Score: {qa_result.score}/100. Passed: {qa_result.passed}")

        if self.job_id:
            save_stage_checkpoint(self.job_id, "storyboard", script_plan.model_dump())
            save_stage_checkpoint(self.job_id, "qa_review", qa_result.model_dump())

        # 5. Output Packaging
        output_data = {
            "topic": topic,
            "title": script_plan.title,
            "hook": script_plan.hook,
            "duration": script_plan.target_duration_sec,
            "style": preferred_style,
            "scenes": [s.model_dump() for s in script_plan.scenes],
            "research_summary": research.summary,
            "qa_score": qa_result.score,
            "qa_passed": qa_result.passed,
            "status": "ready_for_render" if auto_approve else "awaiting_approval"
        }

        if auto_approve:
            self._update_progress("Production Approved & Ready", 1.0)
            if self.job_id:
                update_job(self.job_id, status="completed", progress=1.0, result=json.dumps(output_data))
        else:
            self._update_progress("Awaiting User Approval", 0.75)
            if self.job_id:
                update_job(self.job_id, status="awaiting_approval", progress=0.75, result=json.dumps(output_data))

        # Store creative decision in memory
        self.learning_agent.record_preference("creative_memory", f"topic_{topic[:30]}", {
            "title": script_plan.title,
            "hook": script_plan.hook,
            "score": qa_result.score
        })

        self._log("Autonomous Orchestrator completed planning stage successfully.")
        return output_data

    # How each directing style looks and moves once the storyboard becomes a video.
    RENDER_LOOKS = {
        "Cinematic Documentary": {
            "look": "cinematic documentary illustration, dramatic lighting, rich detail, deep contrast, wide establishing shots",
            "palette": "#0b1d3a, #11607a, #ffd23f", "seconds": 6, "music": "Calm Ambient (built-in).mp3"},
        "MrBeast Fast Paced": {
            "look": "bold high-energy flat 2D illustration, bright saturated colours, dynamic angles, big clear subjects",
            "palette": "#7f1d1d, #c2410c, #fde047", "seconds": 4, "music": "Upbeat Pulse (built-in).mp3"},
        "Hormozi Explainer": {
            "look": "clean bold business infographic illustration, strong shapes, high contrast, simple backgrounds",
            "palette": "#111827, #1f2937, #facc15", "seconds": 5, "music": "Upbeat Pulse (built-in).mp3"},
        "Minimalist Tech": {
            "look": "minimal flat vector tech illustration, clean lines, lots of empty space, cool blue and white palette",
            "palette": "#0f172a, #1e3a8a, #38bdf8", "seconds": 6, "music": "Calm Ambient (built-in).mp3"},
        "Dark Storytelling": {
            "look": "dark moody cinematic illustration, deep shadows, muted colours, mysterious atmosphere",
            "palette": "#0a0a0f, #3b0764, #f59e0b", "seconds": 6, "music": "Calm Ambient (built-in).mp3"},
    }

    @staticmethod
    def load_storyboard(job_id: str) -> Optional[Dict[str, Any]]:
        """The whole storyboard of a job, or None while it is still being written.

        The planner's answer (topic, style, QA score, research summary) is the job's result until a video
        replaces it; the scenes as last saved are the "storyboard" checkpoint. Both are joined here, so
        the chosen style and the score are not lost after scene edits or after the video was made."""
        job = get_job(job_id) or {}
        plan: Dict[str, Any] = {}
        result = job.get("result") or ""
        if result.lstrip().startswith("{"):
            try:
                loaded = json.loads(result)
                if isinstance(loaded, dict):
                    plan.update(loaded)
            except ValueError:
                pass
        saved = get_stage_checkpoint(job_id, "storyboard")
        if isinstance(saved, dict):
            plan.update(saved)
        if not plan.get("scenes"):
            return None
        if not plan.get("duration"):
            plan["duration"] = plan.get("target_duration_sec") or int(round(sum(
                float(sc.get("duration_estimate_sec") or 0) for sc in plan["scenes"] if isinstance(sc, dict))))
        if plan.get("qa_score") is None:
            qa = get_stage_checkpoint(job_id, "qa_review") or {}
            if "score" in qa:
                plan["qa_score"], plan["qa_passed"] = qa["score"], qa.get("passed")
        if not plan.get("research_summary") or not plan.get("topic"):
            research = get_stage_checkpoint(job_id, "research") or {}
            plan["research_summary"] = plan.get("research_summary") or research.get("summary") or ""
            plan["topic"] = plan.get("topic") or research.get("topic") or ""
        return plan

    @staticmethod
    def save_storyboard(job_id: str, storyboard_data: Dict[str, Any]):
        """Keep the storyboard. The job's result is only refreshed while it still holds the storyboard
        (once a video was made, the result is that video and must stay)."""
        save_stage_checkpoint(job_id, "storyboard", storyboard_data)
        result = ((get_job(job_id) or {}).get("result") or "").strip()
        if not result or result.startswith("{"):
            update_job(job_id, result=json.dumps(storyboard_data))

    @staticmethod
    def storyboard_to_board(storyboard_data: Dict[str, Any]) -> Dict[str, Any]:
        """Director storyboard -> the studio's script board: the narration is what is spoken, the visual
        notes of every scene steer its pictures and are never read aloud."""
        from server.core import storyboard as sb_mod
        look = AutonomousStudioOrchestrator.RENDER_LOOKS.get(
            storyboard_data.get("style") or "", AutonomousStudioOrchestrator.RENDER_LOOKS["Cinematic Documentary"])
        scenes = []
        for idx, scene in enumerate(storyboard_data.get("scenes") or []):
            narration = str(scene.get("narration") or "").strip()
            if not narration:
                continue
            visual = str(scene.get("visual_description") or "").strip()
            framing = str(scene.get("camera_framing") or "").strip()
            if framing and framing.lower() not in visual.lower():
                visual = f"{visual} ({framing} shot)" if visual else f"{framing} shot"
            scenes.append({"title": f"Scene {scene.get('scene_number', idx + 1)}", "visual": visual, "narration": narration,
                           "search": str(scene.get("broll_query") or "").strip()[:120]})
        if not scenes:
            raise ValueError("This storyboard has no narration to speak. Write the spoken text of at least one scene.")
        board = sb_mod.normalise({"title": storyboard_data.get("title") or storyboard_data.get("topic") or "Video",
                                  "style": look["look"], "scenes": scenes})
        # Picture frame + animated headline card: a scene the picture AI cannot draw today gets a real photo or
        # an animated graphic, so the video never ends up as a plain coloured background.
        board["layout"] = "cards"
        return board

    def render_approved_storyboard(self, scenes_override: Optional[List[Dict[str, Any]]] = None) -> str:
        """
        Makes the approved storyboard into a finished video with the studio's normal video maker:
        a voice reads the narration, the pictures follow each scene's visual note, with captions and music.
        The video is saved like every other studio video (workspace/<Title>/final_podcast_video.mp4).
        """
        if not self.job_id:
            raise ValueError("job_id is required to render storyboard.")

        storyboard_data = self.load_storyboard(self.job_id)
        if not storyboard_data:
            raise ValueError(f"Storyboard checkpoint not found for job {self.job_id}")

        if scenes_override:
            storyboard_data["scenes"] = scenes_override
        if not storyboard_data.get("scenes"):
            raise ValueError("Storyboard has no scenes to render.")
        storyboard_data["status"] = "rendering"
        storyboard_data.pop("video_path", None)
        save_stage_checkpoint(self.job_id, "storyboard", storyboard_data)  # the whole plan, incl. the chosen style

        from server.core import storyboard as sb_mod
        from server.routers.generation import GenerationRequest, run_pipeline_task

        title = str(storyboard_data.get("title") or storyboard_data.get("topic") or "Director Mode video").strip()
        board = self.storyboard_to_board(storyboard_data)
        script = sb_mod.spoken_script(board, labels=False)
        look = self.RENDER_LOOKS.get(storyboard_data.get("style") or "", self.RENDER_LOOKS["Cinematic Documentary"])
        config = load_config()
        summary = str(storyboard_data.get("research_summary") or storyboard_data.get("hook") or "").strip()

        self._update_progress("Starting the video", 0.01)  # the video has its own 0-100%
        self._log(f"Storyboard approved: making \"{title}\" ({len(board['scenes'])} scenes, "
                  f"about {board.get('estimated_seconds', 0)} seconds).")
        request = GenerationRequest(
            topic=title[:80], description=f"{title}. {summary}"[:1500], custom_script=script,
            start_point="Deep Research", content_style="Documentary", style="Illustrated",
            voice=config.get("VOICE_NAME") or config.get("SPEAKER1") or "Puck", aspect_ratio="16:9",
            bg_mode="AI Illustrations (Free)", bg_music=True, music_track=look["music"], music_volume=-20,
            auto_captions=True, generate_seo=False, generate_thumbnail=False, generate_timestamps=False,
            audio_engine="Edge TTS (Free)", illustration_style=look["look"], seconds_per_picture=look["seconds"],
            script_length="Micro (< 1 minute)", info_cards=True, palette=look["palette"], kids_safe=False,
            storyboard=board, compact_captions=True)
        # While the pictures are made (the long part) say what is happening, as the Autopilot does.
        import threading
        from server.core.autopilot import _watch_production
        watching = threading.Event()
        threading.Thread(target=_watch_production, daemon=True, name=f"director-watch-{self.job_id[:8]}",
                         args=("", self.job_id, watching, lambda stage: update_job(self.job_id, step=stage))).start()
        try:
            run_pipeline_task(self.job_id, request)
        finally:
            watching.set()

        job = get_job(self.job_id) or {}
        video = job.get("result") or ""
        if job.get("status") == "cancelled":
            raise RuntimeError("Cancelled before the video was finished.")
        if job.get("status") != "completed" or not video.endswith(".mp4") or not os.path.exists(video):
            raise RuntimeError(job.get("error") or "The video was not produced.")

        normalized_out = video.replace("\\", "/")
        output_dir = os.path.dirname(normalized_out)
        try:  # title and description for All Videos and the Publish page
            with open(os.path.join(output_dir, "seo_metadata.json"), "w", encoding="utf-8") as f:
                json.dump({"title": title, "description": summary,
                           "tags": ["ai studio", "director mode", storyboard_data.get("style", "documentary")]},
                          f, indent=2, ensure_ascii=False)
        except OSError:
            pass

        storyboard_data["status"] = "completed"
        storyboard_data["video_path"] = normalized_out
        save_stage_checkpoint(self.job_id, "storyboard", storyboard_data)
        update_job(self.job_id, status="completed", progress=1.0, step="Video ready", result=normalized_out)
        self._log(f"Video ready: {normalized_out}")
        manager.broadcast(self.job_id, {
            "type": "render_complete",
            "video_path": normalized_out,
            "data": storyboard_data
        })
        return normalized_out

    @classmethod
    def regenerate_single_scene(cls, job_id: str, scene_number: int, instruction: str) -> Dict[str, Any]:
        """Regenerates a single scene in the storyboard and persists the updated plan."""
        from server.core.agent_system import ScriptScene, CreativeDirectorAgent

        storyboard_data = cls.load_storyboard(job_id)
        if not storyboard_data:
            raise ValueError(f"No storyboard plan found for job {job_id}")

        director = CreativeDirectorAgent()
        scenes = [ScriptScene(**s) for s in storyboard_data["scenes"]]
        target_scene_idx = next((i for i, s in enumerate(scenes) if s.scene_number == scene_number), None)
        if target_scene_idx is None:
            raise ValueError(f"Scene number {scene_number} not found in storyboard")

        # Regenerate target scene
        updated_scene = director.revise_scene(scenes[target_scene_idx], instruction)
        scenes[target_scene_idx] = updated_scene

        storyboard_data["scenes"] = [s.model_dump() for s in scenes]
        cls.save_storyboard(job_id, storyboard_data)
        manager.broadcast(job_id, {"type": "storyboard_updated", "data": storyboard_data})
        return storyboard_data

    @classmethod
    def update_storyboard_scenes(cls, job_id: str, updated_scenes: list) -> Dict[str, Any]:
        """Updates storyboard scene modifications (locks, edits) and persists them."""
        storyboard_data = cls.load_storyboard(job_id) or {"scenes": []}
        storyboard_data["scenes"] = updated_scenes
        cls.save_storyboard(job_id, storyboard_data)
        manager.broadcast(job_id, {"type": "storyboard_updated", "data": storyboard_data})
        return storyboard_data
