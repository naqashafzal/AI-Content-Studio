"""3D Cartoon (Free) and 2D Cartoon (Free): real animated videos drawn on this server, with no picture AI and
no daily limit. Both looks use the same characters, places and animation; "2D" draws them flat with outlines.

Characters are built from shapes, so each one looks exactly the same in every shot; they walk, gesture,
blink and move their mouths with the recorded voices. See director.py (script -> plan), lipsync.py
(voice -> mouth), render.py (plan -> video) and web/ (the three.js engine).
"""
import json
import logging
import os
import zlib

from . import director, lipsync, render
from .render import RenderError, RenderStopped

MODE_NAME = "3D Cartoon (Free)"
MODE_NAME_2D = "2D Cartoon (Free)"


def build_cartoon(google_client, config, topic, script, words, total_duration, aspect, workdir, out_path, log=logging.info,
                  output_dir=None, timeline=None, stop=None, style="3d"):
    """Create the silent background video for a job. Returns a short text for the job log.
    style: "3d" or "toon" (the flat 2D cartoon look)."""
    style = style if style in director.STYLES else "3d"
    name = "2D" if style == "toon" else "3D"
    os.makedirs(workdir, exist_ok=True)
    try:
        os.remove(os.path.join(workdir, "cartoon_done.json"))
    except OSError:
        pass
    board = config.get("STORYBOARD") if isinstance(config.get("STORYBOARD"), dict) else None
    kids = bool(config.get("KIDS_SAFE") or (board or {}).get("kids"))
    title = (board or {}).get("title") or config.get("VIDEO_TITLE") or topic or ""
    lines, scenes, characters = director.gather(board, timeline, script, words, total_duration)
    log(f"🎬 The animation director is planning the {name} scenes...")
    plan = director.make_plan(google_client, title, (board or {}).get("audience") or "", lines, scenes, characters, kids,
                              use_ai=bool(config.get("CARTOON_AI_DIRECTOR", True)))
    if not plan["ai_used"]:
        log("ℹ️ The text AI did not answer, so the scenes follow the simple built-in rules.")
    show = director.build_show(lines, scenes, plan, total_duration, aspect, title=title if config.get("CARTOON_TITLE_SIGN", True) else "",
                               kids=kids, seed=zlib.crc32(str(title).encode("utf-8")) % 9973 + 1, style=style,
                               end_sign=str(config.get("CARTOON_END_SIGN") or ""))
    audio = os.path.join(output_dir or os.path.dirname(out_path), "podcast.wav")
    show["mouth"] = lipsync.mouth_tracks(audio, show["fps"], total_duration, words, lines) if os.path.exists(audio) else \
        {"open": [], "wide": [], "energy": []}
    if str(config.get("CARTOON_QUALITY") or "") in render.QUALITY:
        show["quality"] = str(config["CARTOON_QUALITY"])
    with open(os.path.join(workdir, "cartoon_show.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in show.items() if k != "mouth"}, f, indent=1, ensure_ascii=False)
    log(f"🎭 Cast and places: {director.describe(show)}")
    # a still for the thumbnail: the first moment where the most characters are on stage and one of them speaks
    best = max(show["shots"], key=lambda s: (len(s["targets"]) if s["type"] in ("group", "wide", "sky") else 0, -s["t0"]), default=None)
    poster_at = min(total_duration - 0.2, (best["t0"] + min(2.0, (best["t1"] - best["t0"]) * 0.6)) if best else 1.0)
    poster = os.path.join(workdir, "illustration_0_poster.jpg")
    stats = render.render_show(show, out_path, workdir, log=log, workers=config.get("CARTOON_WORKERS"), stop=stop,
                               stills=[(max(0.6, poster_at), poster)])
    with open(os.path.join(workdir, "cartoon_done.json"), "w", encoding="utf-8") as f:   # read by the Quality Inspector
        json.dump({"characters": len(show["cast"]), "scenes": len(show["scenes"]), "shots": len(show["shots"]),
                   "duration": show["duration"], "frames": stats["frames"], "seconds": stats["seconds"],
                   "workers": stats.get("workers"), "mode": stats.get("mode"), "style": style}, f)
    log(f"✅ {name} animation drawn: {stats['frames']} frames in {int(stats['seconds'] // 60)} min {int(stats['seconds'] % 60)} s.")
    return f"{name} cartoon, {len(show['cast'])} character(s), {len(show['scenes'])} scene(s)"
