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
import subprocess
from typing import Dict, Any, Optional, List

from server.core.agent_system import (
    StrategyAgent, TrendDiscoveryAgent, ResearchAgent, 
    CreativeDirectorAgent, QualityAssuranceAgent, LearningAgent,
    VideoScriptPlan
)
from server.core.queue import update_job, add_log, save_stage_checkpoint, get_stage_checkpoint, get_job, manager
from config import load_config, VOICE_OPTIONS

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

        # 1. Learning Check: Inject saved user preferences & Channel Performance Brain
        preferred_style = self.learning_agent.get_preference("user_preference", "default_style", style)
        channel_context = self.learning_agent.get_channel_context_prompt()
        self._log(f"Loaded active style profile: '{preferred_style}'")
        if channel_context:
            self._log("Injected Channel Performance Brain learnings into Creative Director.")

        # 2. Research Phase (Live Web-Grounded)
        self._update_progress("Deep Grounded Research & Fact Verification", 0.20)
        research = self.research_agent.research_topic(topic)
        self._log(f"Research complete: {len(research.key_insights)} insights, {len(research.facts_ledger)} verified facts, {len(research.grounded_sources)} live sources.")
        if self.job_id:
            save_stage_checkpoint(self.job_id, "research", research.model_dump())

        # 3. Creative Storyboard & Scriptwriting
        self._update_progress("Directing Scenes & Writing Script", 0.45)
        script_plan = self.director_agent.create_storyboard_plan(
            topic=topic,
            research=research,
            target_duration_sec=duration_sec,
            style=preferred_style,
            channel_context=channel_context or None,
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

    def render_approved_storyboard(self, scenes_override: Optional[List[Dict[str, Any]]] = None) -> str:
        """
        Synthesizes narration, visual frames/B-roll, and renders the approved Storyboard plan
        into a master MP4 video file inside workspace/plan_<job_id>/master_render.mp4.
        """
        if not self.job_id:
            raise ValueError("job_id is required to render storyboard.")

        storyboard_data = get_stage_checkpoint(self.job_id, "storyboard")
        if not storyboard_data:
            job = get_job(self.job_id)
            if job and job.get("result"):
                try:
                    storyboard_data = json.loads(job["result"])
                except Exception:
                    pass
        if not storyboard_data:
            raise ValueError(f"Storyboard checkpoint not found for job {self.job_id}")

        if scenes_override:
            storyboard_data["scenes"] = scenes_override
            save_stage_checkpoint(self.job_id, "storyboard", storyboard_data)

        scenes = storyboard_data.get("scenes", [])
        if not scenes:
            raise ValueError("Storyboard has no scenes to render.")

        title = storyboard_data.get("title", "Autonomous Studio Production")
        safe_id = re.sub(r'[^a-zA-Z0-9_\-]', '_', self.job_id[:12])
        output_dir = os.path.join("workspace", f"plan_{safe_id}")
        os.makedirs(output_dir, exist_ok=True)

        # Save storyboard & SEO metadata for History and Publish Hub
        with open(os.path.join(output_dir, "storyboard.json"), "w", encoding="utf-8") as f:
            json.dump(storyboard_data, f, indent=2)
        with open(os.path.join(output_dir, "seo_metadata.json"), "w", encoding="utf-8") as f:
            json.dump({
                "title": title,
                "description": storyboard_data.get("research_summary") or storyboard_data.get("hook", ""),
                "tags": ["ai studio", "autonomous director", storyboard_data.get("style", "documentary")]
            }, f, indent=2)

        config = load_config()
        from PIL import Image, ImageDraw, ImageFont
        from api_clients import PixabayClient, GoogleClient, WaveSpeedClient

        pixabay_key = config.get("PIXABAY_API_KEY", "")
        ws_key = config.get("WAVESPEED_API_KEY") or config.get("WAVESPEED_AI_KEY") or ""
        gemini_key = config.get("GEMINI_API_KEY", "")

        segment_files = []
        total_scenes = len(scenes)

        for idx, scene in enumerate(scenes):
            scene_num = scene.get("scene_number", idx + 1)
            dur = max(3.0, float(scene.get("duration_estimate_sec", 6.0)))
            narration = str(scene.get("narration", f"Scene {scene_num}")).strip()
            visual_desc = str(scene.get("visual_description", title)).strip()
            prog = 0.75 + (0.20 * (idx / max(1, total_scenes)))
            self._update_progress(f"Rendering Scene {scene_num}/{total_scenes}", round(prog, 2))
            self._log(f"Synthesizing media for Scene {scene_num}/{total_scenes}: {narration[:50]}...")

            # 1. Generate or synthesize audio for scene (Local-First Free Neural TTS -> Cloud -> Offline SAPI)
            from server.core.local_audio import synthesize_free_tts

            audio_path = os.path.join(output_dir, f"scene_{scene_num}.wav")
            audio_ok = False
            local_first = bool(config.get("LOCAL_FIRST_MODE", False))
            voice_pref = config.get("SPEAKER1", "Kore")

            if local_first:
                audio_ok = synthesize_free_tts(narration, audio_path, voice=voice_pref)
            if not audio_ok and gemini_key:
                try:
                    g_client = GoogleClient(config)
                    g_client.generate_tts(narration, audio_path, {"SPEAKER1": voice_pref, "CONTENT_STYLE": "Narration"})
                    audio_ok = os.path.exists(audio_path) and os.path.getsize(audio_path) > 0
                except Exception as e:
                    logging.warning(f"Gemini TTS fallback for scene {scene_num}: {e}")
            if not audio_ok and ws_key:
                try:
                    ws_client = WaveSpeedClient(ws_key)
                    wave_voice = config.get("VOICE_NAME") or "Brian"
                    if wave_voice in VOICE_OPTIONS or wave_voice in {"Charon", "Fenrir"}:
                        wave_voice = "Brian"  # automatic fallback needs a WaveSpeed-compatible voice
                    ws_client.generate_speech(narration, wave_voice, audio_path, model_id=config.get("WAVESPEED_AUDIO_MODEL") or "elevenlabs/multilingual-v2")
                    audio_ok = os.path.exists(audio_path) and os.path.getsize(audio_path) > 0
                except Exception as e:
                    logging.warning(f"WaveSpeed TTS fallback for scene {scene_num}: {e}")
            if not audio_ok and not local_first:
                # Zero-cost neural / offline TTS fallback so videos always have real speech
                audio_ok = synthesize_free_tts(narration, audio_path, voice=voice_pref)

            if not audio_ok:
                # Final safety ambient track if all TTS engines are unavailable
                subprocess.run([
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", f"sine=frequency=220:duration={dur}",
                    "-af", "volume=0.03",
                    "-c:a", "pcm_s16le", audio_path
                ], check=True, capture_output=True)

            # 2. Generate visual frame / AI image / B-roll for scene with camera_framing motion
            from server.core.media_accel import get_video_encode_args, build_camera_motion_filter, find_system_ttf

            seg_video_path = os.path.join(output_dir, f"scene_{scene_num}_seg.mp4")
            broll_path = os.path.join(output_dir, f"scene_{scene_num}_raw.mp4")
            ai_img_path = os.path.join(output_dir, f"scene_{scene_num}_ai.png")
            framing = str(scene.get("camera_framing", "Wide"))
            broll_query = str(scene.get("broll_query") or "").strip() or " ".join(visual_desc.split()[:4]) or title
            enc_args = get_video_encode_args(fast=True)

            has_broll = False
            has_ai_image = False

            # Priority 1: Free HD Stock B-Roll (Pexels -> Pixabay)
            from server.core.stock_media import StockMediaEngine
            stock_engine = StockMediaEngine(config)
            has_broll = stock_engine.download_best_broll(broll_query, broll_path, is_vertical=False)

            # Priority 2: AI Keyframe Image Generation (fal.ai Flux -> Gemini Imagen) + Ken Burns camera motion
            if not has_broll:
                has_ai_image = stock_engine.generate_fal_image(visual_desc, ai_img_path, aspect_ratio="16:9")
            if not has_broll and not has_ai_image and gemini_key:
                try:
                    g_client = GoogleClient(config)
                    if hasattr(g_client, "generate_image"):
                        g_client.generate_image(visual_desc, ai_img_path, aspect_ratio="16:9")
                        has_ai_image = os.path.exists(ai_img_path) and os.path.getsize(ai_img_path) > 1000
                except Exception as e:
                    logging.debug(f"AI keyframe skipped for scene {scene_num}: {e}")

            if has_broll and os.path.exists(broll_path):
                subprocess.run([
                    "ffmpeg", "-y",
                    "-stream_loop", "-1", "-i", broll_path,
                    "-i", audio_path,
                    "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=24",
                    "-map", "0:v:0", "-map", "1:a:0",
                    *enc_args,
                    "-c:a", "aac", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-shortest", "-t", str(dur),
                    seg_video_path
                ], check=True, capture_output=True)
            elif has_ai_image:
                vf_motion = build_camera_motion_filter(framing, dur, width=1280, height=720, fps=24)
                subprocess.run([
                    "ffmpeg", "-y",
                    "-loop", "1", "-i", ai_img_path,
                    "-i", audio_path,
                    "-vf", vf_motion,
                    *enc_args,
                    "-c:a", "aac", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-shortest", "-t", str(dur),
                    seg_video_path
                ], check=True, capture_output=True)
            else:
                # High-resolution styled cinema storyboard card with TrueType typography + camera motion
                img_path = os.path.join(output_dir, f"scene_{scene_num}.png")
                img = Image.new("RGB", (1280, 720), color=(11, 15, 25))
                draw = ImageDraw.Draw(img)
                bold_ttf = find_system_ttf(bold=True)
                reg_ttf = find_system_ttf(bold=False)
                font_tag = ImageFont.truetype(bold_ttf, 22) if bold_ttf else ImageFont.load_default()
                font_body = ImageFont.truetype(bold_ttf, 44) if bold_ttf else ImageFont.load_default()
                font_sub = ImageFont.truetype(reg_ttf, 24) if reg_ttf else ImageFont.load_default()

                draw.rectangle([(0, 0), (1280, 10)], fill=(102, 252, 241))
                draw.rectangle([(60, 56), (480, 102)], fill=(18, 36, 46), outline=(102, 252, 241), width=2)
                draw.text((80, 66), f"SCENE {scene_num}  •  {framing.upper()}", fill=(102, 252, 241), font=font_tag)
                draw.text((60, 130), f"{title.upper()[:52]}", fill=(148, 163, 184), font=font_sub)

                words = narration.split()
                lines, cur = [], []
                for w in words:
                    cur.append(w)
                    if len(" ".join(cur)) > 36:
                        lines.append(" ".join(cur))
                        cur = []
                if cur:
                    lines.append(" ".join(cur))
                y_pos = 235
                for line in lines[:5]:
                    draw.text((60, y_pos), line, fill=(248, 250, 252), font=font_body)
                    y_pos += 62
                draw.text((60, 645), f"Visual Cue: {visual_desc[:90]}", fill=(100, 116, 139), font=font_sub)
                img.save(img_path)

                vf_motion = build_camera_motion_filter(framing, dur, width=1280, height=720, fps=24)
                subprocess.run([
                    "ffmpeg", "-y",
                    "-loop", "1", "-i", img_path,
                    "-i", audio_path,
                    "-vf", vf_motion,
                    *enc_args,
                    "-c:a", "aac", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-shortest", "-t", str(dur),
                    seg_video_path
                ], check=True, capture_output=True)

            segment_files.append(seg_video_path)

        # 3. Concatenate all scene segments into master_render.mp4
        self._update_progress("Assembling Final Master Video", 0.95)
        self._log("Concatenating rendered scenes into master MP4...")
        concat_list_path = os.path.join(output_dir, "concat_list.txt")
        with open(concat_list_path, "w", encoding="utf-8") as f:
            for seg in segment_files:
                abs_seg = os.path.abspath(seg).replace("\\", "/")
                f.write(f"file '{abs_seg}'\n")

        master_out = os.path.join(output_dir, "master_render.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", concat_list_path,
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            master_out
        ], check=True, capture_output=True)

        normalized_out = master_out.replace("\\", "/")
        storyboard_data["status"] = "completed"
        storyboard_data["video_path"] = normalized_out
        save_stage_checkpoint(self.job_id, "storyboard", storyboard_data)
        update_job(self.job_id, status="completed", progress=1.0, step="Master Video Ready", result=normalized_out)
        self._log(f"Master video rendered successfully: {normalized_out}")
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

        storyboard_data = get_stage_checkpoint(job_id, "storyboard")
        if not storyboard_data:
            job = get_job(job_id)
            if job and job.get("result"):
                try:
                    res = json.loads(job["result"])
                    storyboard_data = res
                except Exception:
                    pass
        if not storyboard_data or "scenes" not in storyboard_data:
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
        save_stage_checkpoint(job_id, "storyboard", storyboard_data)
        update_job(job_id, result=json.dumps(storyboard_data))
        manager.broadcast(job_id, {"type": "storyboard_updated", "data": storyboard_data})
        return storyboard_data

    @classmethod
    def update_storyboard_scenes(cls, job_id: str, updated_scenes: list) -> Dict[str, Any]:
        """Updates storyboard scene modifications (locks, edits) and persists them."""
        storyboard_data = get_stage_checkpoint(job_id, "storyboard")
        if not storyboard_data:
            job = get_job(job_id)
            if job and job.get("result"):
                try:
                    storyboard_data = json.loads(job["result"])
                except Exception:
                    pass
        if not storyboard_data:
            storyboard_data = {"scenes": []}

        storyboard_data["scenes"] = updated_scenes
        save_stage_checkpoint(job_id, "storyboard", storyboard_data)
        update_job(job_id, result=json.dumps(storyboard_data))
        manager.broadcast(job_id, {"type": "storyboard_updated", "data": storyboard_data})
        return storyboard_data
