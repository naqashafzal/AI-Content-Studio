"""Quality Inspector: automatic checks on a finished video before it is uploaded.

Checks (all local and free):
  * the file plays: video + audio streams, expected size, sensible length
  * sound: not silent, not clipping
  * no long black parts
  * the spoken words (Whisper word timings from the captions step) match the script
  * speaking speed is natural (words per minute)
  * enough different pictures were drawn
  * captions were made when they were asked for
A "critical" problem blocks the automatic upload; "warnings" are only reported.
"""
import json
import os
import re
import subprocess

EXPECTED_SIZE = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,width,height", "-of", "json", path],
                         capture_output=True, text=True, timeout=60).stdout
    return json.loads(out or "{}")


def _ffmpeg_log(args, timeout=600):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args, "-f", "null", "-"],
                          capture_output=True, text=True, timeout=timeout).stderr


def _scene_plan(visuals):
    """The scene list the animated explainer saved (visuals/scenes.json), or None for older / other kinds of video."""
    try:
        with open(os.path.join(visuals, "scenes.json"), encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, ValueError):
        return None
    if isinstance(plan, list) and plan and all(isinstance(s, dict) and "kind" in s and "file" in s for s in plan):
        return plan
    return None


def _words(text):
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def inspect_video(video_path, script="", aspect="16:9", expect_captions=True, scene_count=None):
    issues, warnings, facts = [], [], {}
    if not video_path or not os.path.exists(video_path):
        return {"ok": False, "score": 0, "critical": ["The video file is missing."], "warnings": [], "facts": {}}
    out_dir = os.path.dirname(video_path)

    info = _probe(video_path)
    streams = info.get("streams") or []
    duration = float((info.get("format") or {}).get("duration") or 0)
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    facts["duration_s"] = round(duration, 1)
    if not video:
        issues.append("No picture track in the video.")
    else:
        facts["size"] = f"{video.get('width')}x{video.get('height')}"
        want = EXPECTED_SIZE.get(str(aspect)[:4].strip())
        if want and (video.get("width"), video.get("height")) != want:
            issues.append(f"Wrong video size {facts['size']} (expected {want[0]}x{want[1]}).")
    if not audio:
        issues.append("No sound track in the video.")
    if duration < 15:
        issues.append(f"The video is too short ({duration:.0f} s).")

    if audio:
        log = _ffmpeg_log(["-i", video_path, "-vn", "-af", "volumedetect"])
        mean = re.search(r"mean_volume: (-?[\d.]+) dB", log)
        peak = re.search(r"max_volume: (-?[\d.]+) dB", log)
        if mean:
            facts["mean_volume_db"] = float(mean.group(1))
            if facts["mean_volume_db"] < -35:
                issues.append(f"The sound is almost silent ({facts['mean_volume_db']} dB).")
            elif facts["mean_volume_db"] < -26:
                warnings.append(f"The sound is quiet ({facts['mean_volume_db']} dB).")
        if peak and float(peak.group(1)) >= 0:
            warnings.append("The sound may be clipping (peaks at 0 dB).")

    if video and duration:
        log = _ffmpeg_log(["-i", video_path, "-an", "-vf", "blackdetect=d=0.5:pix_th=0.10"])
        black = sum(float(m) for m in re.findall(r"black_duration:([\d.]+)", log))
        facts["black_seconds"] = round(black, 1)
        if black > max(3.0, duration * 0.08):
            issues.append(f"{black:.0f} s of the video is black.")
        elif black > 1.0:
            warnings.append(f"{black:.1f} s of black frames.")

    spoken = []
    # timestamps_heard.json = what Whisper really heard; timestamps.json is spelled like the script.
    ts_file = os.path.join(out_dir, "timestamps_heard.json")
    if not os.path.exists(ts_file):
        ts_file = os.path.join(out_dir, "timestamps.json")
    if os.path.exists(ts_file):
        try:
            spoken = _words(" ".join(w.get("word", "") for w in json.load(open(ts_file, encoding="utf-8"))))
        except (OSError, ValueError):
            spoken = []
    script_words = _words(script)
    if spoken and script_words:
        heard, wanted = set(spoken), set(w for w in script_words if len(w) > 2)
        match = len(wanted & heard) / max(1, len(wanted))
        facts["speech_matches_script"] = f"{match:.0%}"
        if match < 0.6:
            issues.append(f"The voice does not match the script well (only {match:.0%} of the words were heard).")
        elif match < 0.8:
            warnings.append(f"Some script words were not clearly heard ({match:.0%} match).")
        if duration:
            wpm = len(spoken) / (duration / 60)
            facts["words_per_minute"] = round(wpm)
            if wpm < 90 or wpm > 210:
                warnings.append(f"Unusual speaking speed: {wpm:.0f} words per minute.")
    elif script_words:
        warnings.append("Could not compare the voice with the script (no word timings).")

    visuals = os.path.join(out_dir, "visuals")
    cartoon = None
    try:        # written by the 3D cartoon when its animation was drawn: such a video has no drawn pictures to count
        with open(os.path.join(visuals, "cartoon_done.json"), encoding="utf-8") as f:
            cartoon = json.load(f)
    except (OSError, ValueError):
        pass
    if isinstance(cartoon, dict):
        look = "2D cartoon" if cartoon.get("style") == "toon" else "3D cartoon"
        facts["animation"] = (f"{look}, {cartoon.get('characters', 0)} character(s), {cartoon.get('scenes', 0)} scene(s), "
                              f"{cartoon.get('shots', 0)} camera shots")
        if not cartoon.get("shots") or not cartoon.get("characters"):
            issues.append("The 3D animation has no characters or no camera shots.")
        elif duration and abs(float(cartoon.get("duration") or 0) - duration) > max(2.0, duration * 0.05):
            warnings.append("The 3D animation and the voice have different lengths.")
    elif os.path.isdir(visuals):
        plan = _scene_plan(visuals)
        if plan:
            # animated scenes: a scene is a checked picture or a planned graphic (number, comparison, question, ...).
            # "fallback" marks a scene that should have had a picture but no fitting one was found.
            shown = [s for s in plan if s.get("file")]
            missed = [s for s in plan if s.get("fallback")]
            graphics = len(plan) - len(shown)
            facts["scenes"] = f"{len(shown)} picture(s), {graphics} animated graphic(s)"
            wanted = len(shown) + len(missed)
            if wanted >= 3 and len(missed) > wanted * 0.5:
                issues.append(f"A fitting picture was found for only {len(shown)} of {wanted} picture scenes.")
            elif missed:
                warnings.append(f"{len(missed)} scene(s) had no fitting picture and show an animated icon instead.")
        else:
            pics = [p for p in os.listdir(visuals) if p.startswith("illustration_")]
            scenes = scene_count or len([p for p in os.listdir(visuals) if p.startswith("scene_")]) or len(pics)
            facts["pictures"] = f"{len(pics)} drawn for {scenes} scenes"
            if scenes and len(pics) < max(2, scenes * 0.4):
                issues.append(f"Too few pictures were drawn ({len(pics)} for {scenes} scenes).")
            elif scenes and len(pics) < scenes * 0.8:
                warnings.append(f"Some pictures are reused ({len(pics)} drawn for {scenes} scenes).")

    checks_file = os.path.join(visuals, "picture_checks.json")
    if os.path.exists(checks_file):
        try:
            pc = json.load(open(checks_file, encoding="utf-8"))
            kept = [c for c in pc.get("checks", {}).values() if not c.get("removed")]
            unsafe_kept = [c for c in kept if not c.get("safe")]
            on_topic = sum(1 for c in kept if c.get("matches") and not c.get("abstract") and not c.get("ugly"))
            unchecked = sum(1 for c in kept if c.get("unchecked"))
            facts["pictures_on_topic"] = f"{on_topic}/{len(kept)}"
            facts["unsafe_pictures_removed"] = pc.get("rejected_unsafe", 0)
            if unsafe_kept:
                issues.append(f"{len(unsafe_kept)} picture(s) flagged as not family-safe are still in the video.")
            # pictures that do not show what the voice talks about make the whole video look wrong: that blocks the upload
            if kept and on_topic < len(kept) * 0.5:
                issues.append(f"Only {on_topic} of {len(kept)} pictures clearly show the topic.")
            elif kept and on_topic < len(kept) * 0.8:
                warnings.append(f"{len(kept) - on_topic} of {len(kept)} pictures do not clearly show the topic.")
            if unchecked and unchecked >= len(kept) * 0.5:
                warnings.append(f"{unchecked} of {len(kept)} pictures could not be checked (the picture checker did not answer).")
        except (OSError, ValueError):
            pass

    if expect_captions and not os.path.exists(os.path.join(out_dir, "captions.ass")):
        warnings.append("Captions were not made.")

    score = max(0, 100 - 35 * len(issues) - 8 * len(warnings))
    report = {"ok": not issues, "score": score, "critical": issues, "warnings": warnings, "facts": facts}
    with open(os.path.join(out_dir, "quality_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    return report
