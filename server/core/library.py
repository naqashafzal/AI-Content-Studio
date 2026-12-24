"""All Videos: one list of every video the studio made, whichever tool made it.

The tools keep their results in different places:

  Quick Creator, Autopilot, My script, Blog   workspace/<Title>/final_podcast_video.mp4 (+ short.mp4)
  Director Mode (storyboard)                  the storyboard is a job; the video is made like a Quick Creator video
  Raw Footage Editor                          workspace/director_<job>/final_master.mp4
  Magic Clipper                               workspace/clipper_<job>/Final_*.mp4
  Movie Explainer                             outputs/explainer_<id>/final_explainer.mp4
  VideoFX Flow                                videofx_outputs/<job>.mp4
  Media Utilities                             workspace/tools_output/*.mp4

and what is still being made, waiting for an answer or failed is only known to the job list. This module
joins the jobs, the Autopilot episodes and the folders on disk into one list, so nothing has to be searched for.
"""
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from server.core.security import DATA_DIR

WORKSPACE, OUTPUTS, VIDEOFX = "workspace", "outputs", "videofx_outputs"
TOOLS_FOLDER = "tools_output"
THUMBS_DIR = DATA_DIR / "library_thumbs"
PROBE_FILE = DATA_DIR / "library_probe.json"

# The finished video of a project folder, best first. Working files (background.mp4, scene_3_seg.mp4...) are not listed.
MAIN_FILES = ("final_podcast_video.mp4", "final_podcast.mp4", "final_explainer.mp4", "final_master.mp4",
              "master_render.mp4", "final_director.mp4", "edited_output.mp4")
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}

SOURCES = {
    "quick": {"label": "Quick Creator", "href": "/studio"},
    "director": {"label": "Director Mode", "href": "/director"},
    "raw": {"label": "Raw Footage Editor", "href": "/director"},
    "clipper": {"label": "Magic Clipper", "href": "/clipper"},
    "explainer": {"label": "Movie Explainer", "href": "/explainer"},
    "autopilot": {"label": "YouTube Autopilot", "href": "/autopilot"},
    "script": {"label": "My script", "href": "/autopilot"},
    "blog": {"label": "Blog post", "href": "/autopilot"},
    "videofx": {"label": "VideoFX Flow", "href": "/videofx"},
    "tool": {"label": "Media Utilities", "href": "/tools"},
}

ACTIVE = ("queued", "running", "processing")

_probe_lock = threading.Lock()
_probe_cache = None
_thumb_slots = threading.BoundedSemaphore(3)


def _norm(path):
    return str(path).replace("\\", "/")


def _inside(path, root):
    """True when path is a real location inside root (and not root itself)."""
    try:
        p, r = Path(path).resolve(), Path(root).resolve()
    except OSError:
        return False
    return p != r and p.is_relative_to(r)


# --------------------------------------------------------------------------- video facts (length, shape)
def _load_probe_cache():
    global _probe_cache
    if _probe_cache is None:
        try:
            with open(PROBE_FILE, "r", encoding="utf-8") as f:
                _probe_cache = json.load(f)
        except (OSError, ValueError):
            _probe_cache = {}
    return _probe_cache


def _save_probe_cache():
    try:
        tmp = str(PROBE_FILE) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_probe_cache, f)
        os.replace(tmp, PROBE_FILE)
    except OSError:
        pass


def _probe(path, stat):
    """Length and picture size of a video, remembered per file version."""
    key = f"{_norm(path)}|{int(stat.st_mtime)}|{stat.st_size}"
    with _probe_lock:
        cache = _load_probe_cache()
        if key in cache:
            return cache[key], False
    info = {"duration": 0.0, "width": 0, "height": 0}
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
             "-of", "json", path], capture_output=True, text=True, timeout=20)
        data = json.loads(out.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        info = {"duration": round(float((data.get("format") or {}).get("duration") or 0), 1),
                "width": int(stream.get("width") or 0), "height": int(stream.get("height") or 0)}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    with _probe_lock:
        _load_probe_cache()[key] = info
    return info, True


def _video_entry(path, label, role="main"):
    try:
        stat = os.stat(path)
    except OSError:
        return None
    if stat.st_size < 1024:  # an empty or broken file is not a video anyone can play
        return None
    info, _ = _probe(path, stat)
    return {"label": label, "role": role, "path": _norm(path), "size": stat.st_size, "modified": stat.st_mtime,
            "duration": info["duration"], "width": info["width"], "height": info["height"],
            "vertical": bool(info["height"] and info["height"] > info["width"]),
            "thumb": f"/api/library/thumb?path={_quote(_norm(path))}&v={int(stat.st_mtime)}"}


def _quote(text):
    from urllib.parse import quote
    return quote(text, safe="")


# --------------------------------------------------------------------------- folders
def _folder_videos(folder):
    """The finished videos of one project folder: the main video, its Short, or the clips."""
    videos = []
    name = os.path.basename(folder.rstrip("/"))
    try:
        files = sorted(os.listdir(folder))
    except OSError:
        return videos
    main = next((f for f in MAIN_FILES if f in files), None)
    if main:
        entry = _video_entry(os.path.join(folder, main), "Video")
        if entry:
            if entry["vertical"] and entry["duration"] <= 180:
                entry["label"] = "Short"
            videos.append(entry)
    if "short.mp4" in files:
        entry = _video_entry(os.path.join(folder, "short.mp4"), "Short", "short")
        if entry:
            videos.append(entry)
    for f in files:  # Magic Clipper
        if f.startswith("Final_") and os.path.splitext(f)[1].lower() in VIDEO_EXTENSIONS:
            title = re.sub(r"^\d+_", "", f[len("Final_"):].rsplit(".", 1)[0]).replace("_", " ").strip()
            entry = _video_entry(os.path.join(folder, f), title or "Clip", "clip")
            if entry:
                videos.append(entry)
    if not videos and name.startswith(("director_", "explainer_")):
        for f in files:  # older tools wrote other names
            if os.path.splitext(f)[1].lower() in VIDEO_EXTENSIONS and not re.match(r"(chunk_|trimmed|temp_|scene_)", f):
                entry = _video_entry(os.path.join(folder, f), f, "clip")
                if entry:
                    videos.append(entry)
    return videos


def _folder_size(folder):
    total = 0
    for root, _, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _folder_title(folder):
    for name in ("seo_metadata.json", "storyboard.json"):
        title = str(_read_json(os.path.join(folder, name)).get("title") or "").strip()
        if title:
            return title
    return ""


def _pretty(name):
    name = re.sub(r"^(clipper|director|explainer|plan)_", "", name)
    return re.sub(r"\s+", " ", name.replace("_", " ")).strip() or "Video"


def _job_folders():
    """Folder of each job that left its id in the folder (Quick Creator, Autopilot, Director renders)."""
    found = {}
    try:
        names = os.listdir(WORKSPACE)
    except OSError:
        return found
    for name in names:
        marker = os.path.join(WORKSPACE, name, ".job_id")
        try:
            with open(marker, "r", encoding="utf-8") as f:
                found[f.read().strip()] = os.path.join(WORKSPACE, name)
        except OSError:
            continue
    return found


# --------------------------------------------------------------------------- jobs
def _all_jobs(limit=1000):
    from server.core.database import SessionLocal, Job
    with SessionLocal() as db:
        rows = db.query(Job).order_by(Job.created_at.desc()).limit(limit).all()
        return [{"id": j.id, "topic": j.topic or "", "job_type": j.job_type or "", "status": j.status or "",
                 "progress": (j.progress / 100.0) if (j.progress or 0) > 1 else float(j.progress or 0),
                 "step": j.step or "", "result": j.result or "", "error": j.error or "",
                 "created": _epoch(j.created_at), "updated": _epoch(j.updated_at or j.created_at)} for j in rows]


def _epoch(value):
    """Job times are stored as UTC without a zone."""
    if not value:
        return 0.0
    return value.replace(tzinfo=datetime.timezone.utc).timestamp()


def _plan_of(job):
    """The storyboard a Director Mode job holds, or {} while it is still being written."""
    from server.core.orchestrator import AutonomousStudioOrchestrator
    return AutonomousStudioOrchestrator.load_storyboard(job["id"]) or {}


def _source_of(job, episode, channels):
    topic, kind = job["topic"], job["job_type"]
    if episode:
        one_off = (channels.get(episode.get("channel_id")) or {}).get("one_off")
        if episode.get("source") in ("script", "blog"):
            return episode["source"]
        return one_off if one_off in ("script", "blog") else "autopilot"
    if kind == "plan" or topic.startswith("plan_"):
        return "director"
    if topic.startswith("director_"):
        return "raw"
    if topic.startswith("clipper_"):
        return "clipper"
    if topic == "explainer":
        return "explainer"
    if topic == "videofx":
        return "videofx"
    if topic.startswith("Autopilot: "):
        return "autopilot"
    if topic.startswith("Script video: "):
        return "script"
    if topic.startswith("Blog video: "):
        return "blog"
    return "quick"


def _job_title(job, source):
    topic = job["topic"]
    for prefix in ("Autopilot: ", "Script video: ", "Blog video: ", "plan_", "director_", "clipper_local_", "clipper_"):
        if topic.startswith(prefix):
            topic = topic[len(prefix):]
            break
    topic = topic.strip()
    if source == "videofx" or not topic:
        return SOURCES[source]["label"] + " video"
    if source == "explainer" and topic == "explainer":
        return "Movie explainer"
    if source in ("clipper", "raw"):  # the job only kept the first letters of the link or file
        what = "Clips" if source == "clipper" else "Edited footage"
        return f"{what} from {topic}…" if topic.startswith("http") else f"{what} from an uploaded video"
    return topic


def _clean_title(title):
    """Titles are shown as written, minus heading marks and stray spaces ("## Turn Your..." -> "Turn Your...")."""
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    return re.sub(r"^[#*\s]+", "", title).strip() or "Untitled video"


def _plain_error(text):
    """A short reason a person can read, instead of a command dump."""
    text = (text or "").strip()
    if not text:
        return ""
    low = text.lower()
    if "sign in to confirm" in low or "bot protection" in low:
        return "YouTube refused the download from this server (it asks for a sign-in)."
    if "interrupted" in low and "restart" in low:
        return "The server was restarted while this was being made."
    if text.startswith("Command '[") or "returned non-zero exit status" in low:
        return "A video processing step (FFmpeg) stopped with an error."
    if "no audio was received" in low:
        return "The free voice service returned no sound. Trying again usually works."
    if "no google account is connected" in low:
        return "No Google account is connected for VideoFX."
    return text if len(text) <= 220 else text[:217].rstrip() + "..."


STATUS_WORDS = {
    "ready": "Ready",
    "working": "Being made",
    "waiting": "Waiting in line",
    "needs_you": "Waiting for you",
    "failed": "Failed",
    "cancelled": "Cancelled",
}


def _state(job, has_video):
    status = job["status"]
    if status in ("running", "processing"):
        return "working"
    if status == "queued":
        return "waiting"
    if status == "awaiting_approval":
        return "needs_you"
    if has_video:
        return "ready"
    if status == "cancelled":
        return "cancelled"
    return "failed"


def _step_words(job, episode):
    stage = ((episode or {}).get("stage") or "").strip()
    step = (job.get("step") or "").strip()
    for text in (stage, step):
        if re.search(r"[A-Za-z]{3}", text) and text.lower() not in ("waiting in queue...", "waiting in queue"):
            return text
    return ""


# --------------------------------------------------------------------------- the list
def pictures_note(folder, source=""):
    """A warning for a video whose picture step failed (the video maker then uses a plain coloured background
    and leaves no_pictures.txt in the folder). "" for a normal video."""
    if not folder or not os.path.exists(os.path.join(folder, "no_pictures.txt")):
        return ""
    again = ("Open the storyboard and press \"Make Video Again\" later." if source == "director"
             else "Make it again later.")
    return ("This video has no pictures, only a coloured background: the free picture services did not answer "
            "when it was made. " + again)


def build_library(only=""):
    """Every video and every unfinished job, newest first. only: just the items of one tool (a SOURCES key)."""
    from server.core import autopilot as ap

    jobs = _all_jobs()
    episodes = ap.list_episodes(limit=600, include_deleted=True)
    episode_by_job = {e.get("job_id"): e for e in episodes if e.get("job_id")}
    channels = {c["id"]: c for c in ap.list_channels()}
    marker_folders = _job_folders()
    probe_before = len(_load_probe_cache())

    items, claimed = [], {}  # claimed: absolute folder or file -> item

    def claim(path, item):
        claimed[os.path.abspath(path)] = item

    def new_item(source, title, state, when):
        item = {"id": "", "title": _clean_title(title), "source": source, "source_label": SOURCES[source]["label"],
                "open_href": SOURCES[source]["href"], "open_label": f"Open {SOURCES[source]['label']}",
                "status": state, "status_label": STATUS_WORDS[state], "step": "", "progress": 0,
                "note": "", "error": "", "time": when, "created": when, "videos": [], "folder": "", "files": [],
                "folder_size": 0, "job_id": "", "job_ids": [], "episode_id": "", "channel": "",
                "youtube": [], "upload_state": "", "upload_privacy": "private",
                "can_upload": False, "can_short": False, "can_upload_short": False,
                "quality": None, "can_retry": False, "can_cancel": False, "can_delete": True}
        items.append(item)
        return item

    for job in jobs:
        ep = episode_by_job.get(job["id"])
        if ep and ep.get("deleted"):
            continue
        source = _source_of(job, ep, channels)
        result = job["result"]
        result_is_file = bool(result) and os.path.splitext(result)[1].lower() in VIDEO_EXTENSIONS

        # ---- where this job keeps its files
        folder, single = "", ""
        if source == "videofx":
            single = result if result_is_file else os.path.join(VIDEOFX, f"{job['id']}.mp4")
        elif result_is_file:
            folder = os.path.dirname(result)
        elif ep and ep.get("video_path"):
            folder = os.path.dirname(ep["video_path"])
        elif job["id"] in marker_folders:
            folder = marker_folders[job["id"]]
        elif source == "clipper":
            folder = os.path.join(WORKSPACE, f"clipper_{job['id']}")
        elif source == "raw":
            folder = os.path.join(WORKSPACE, f"director_{job['id']}")
        if folder and not (_inside(folder, WORKSPACE) or _inside(folder, OUTPUTS)):
            folder = ""
        if folder and os.path.basename(folder.rstrip("/")) == TOOLS_FOLDER:
            folder = ""

        owner = claimed.get(os.path.abspath(folder)) if folder else None
        if owner is not None:  # an older job that wrote into the same folder: the newest one shows it
            owner["job_ids"].append(job["id"])
            continue

        videos = []
        if single and os.path.isfile(single) and _inside(single, VIDEOFX):
            entry = _video_entry(single, "Video")
            videos = [entry] if entry else []
        elif folder and os.path.isdir(folder):
            videos = _folder_videos(folder)

        state = _state(job, bool(videos))
        if job["status"] == "completed" and not videos:
            continue  # finished long ago and its files were removed: nothing to show or manage

        plan = _plan_of(job) if source == "director" else {}
        title = ((ep or {}).get("title") or (ep or {}).get("topic") or (folder and _folder_title(folder))
                 or plan.get("title") or _job_title(job, source))
        newest = max([v["modified"] for v in videos] or [0])
        item = new_item(source, str(title).strip(), state, newest if state == "ready" else (job["updated"] or job["created"]))
        item.update(id=f"job:{job['id']}", job_id=job["id"], job_ids=[job["id"]], videos=videos,
                    created=job["created"], progress=round(job["progress"] * 100),
                    step=_step_words(job, ep) if state in ("working", "waiting") else "")
        if folder and os.path.isdir(folder):
            item["folder"] = _norm(folder)
            item["folder_size"] = _folder_size(folder)
            claim(folder, item)
        elif single and os.path.isfile(single):
            item["files"] = [_norm(single)]
            claim(single, item)

        if state == "waiting":
            item["note"] = "Other videos are being made first. It starts by itself; you can leave the page."
        elif state == "needs_you":
            scenes = len(plan.get("scenes") or [])
            item["note"] = (f"The storyboard is ready ({scenes} scenes). Open it, change what you like, then press "
                            "\"Approve & Make Video\".")
        elif state in ("failed", "cancelled"):
            item["error"] = _plain_error(job["error"]) or ("Cancelled before it finished." if state == "cancelled"
                                                           else "It stopped before the video was finished.")
        elif job["status"] in ("failed", "interrupted") and videos:
            item["note"] = "The video was made, but a later step did not finish: " + (_plain_error(job["error"]) or "unknown reason.")
        item["can_retry"] = job["status"] in ("failed", "interrupted")
        item["can_cancel"] = job["status"] in ACTIVE
        item["can_delete"] = job["status"] not in ACTIVE

        if source == "director":
            item["open_href"] = f"/director?job={job['id']}"
            item["open_label"] = "Open storyboard"
        if ep:
            _add_episode_facts(item, ep, channels, videos)

    # ---- Autopilot videos whose job is no longer in the job list
    for ep in episodes:
        if ep.get("deleted") or not ep.get("video_path"):
            continue
        folder = os.path.dirname(ep["video_path"])
        if not _inside(folder, WORKSPACE) or os.path.abspath(folder) in claimed or not os.path.isdir(folder):
            continue
        videos = _folder_videos(folder)
        if not videos:
            continue
        source = _source_of({"topic": "", "job_type": ""}, ep, channels)
        item = new_item(source, ep.get("title") or ep.get("topic") or _pretty(os.path.basename(folder)), "ready",
                        max(v["modified"] for v in videos))
        item.update(id=f"dir:{_norm(folder)}", videos=videos, folder=_norm(folder), folder_size=_folder_size(folder),
                    created=float(ep.get("created_at") or 0))
        claim(folder, item)
        _add_episode_facts(item, ep, channels, videos)

    # ---- folders nobody claimed (made before the job list existed, or copied in by hand)
    for root in (WORKSPACE, OUTPUTS):
        try:
            names = sorted(os.listdir(root))
        except OSError:
            continue
        for name in names:
            folder = os.path.join(root, name)
            if not os.path.isdir(folder) or name == TOOLS_FOLDER or os.path.abspath(folder) in claimed:
                continue
            videos = _folder_videos(folder)
            if not videos:
                continue
            source = ("clipper" if name.startswith("clipper_") else "raw" if name.startswith("director_") else
                      "director" if name.startswith("plan_") else "explainer" if name.startswith("explainer_") else "quick")
            item = new_item(source, _folder_title(folder) or _pretty(name), "ready", max(v["modified"] for v in videos))
            item.update(id=f"dir:{_norm(folder)}", videos=videos, folder=_norm(folder), folder_size=_folder_size(folder))
            claim(folder, item)

    # ---- single files: Media Utilities results and VideoFX clips
    for folder, source in ((os.path.join(WORKSPACE, TOOLS_FOLDER), "tool"), (VIDEOFX, "videofx")):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            if os.path.splitext(name)[1].lower() not in VIDEO_EXTENSIONS or os.path.abspath(path) in claimed:
                continue
            entry = _video_entry(path, "Video")
            if not entry:
                continue
            title = ("Captioned video" if name.endswith("_captioned.mp4") else "Resized video" if source == "tool"
                     else "VideoFX clip")
            item = new_item(source, title, "ready", entry["modified"])
            item.update(id=f"file:{_norm(path)}", videos=[entry], files=[_norm(path)], folder_size=entry["size"])
            claim(path, item)

    for item in items:
        if item["status"] == "ready" and not item["note"]:
            item["note"] = pictures_note(item["folder"], item["source"])
        if not item["folder_size"]:
            item["folder_size"] = sum(v["size"] for v in item["videos"])
        if not item["created"]:
            item["created"] = item["time"]
    items.sort(key=lambda i: i["time"], reverse=True)
    if only:
        items = [i for i in items if i["source"] == only]

    if len(_load_probe_cache()) != probe_before:
        with _probe_lock:
            _save_probe_cache()

    counts = {key: sum(1 for i in items if i["status"] == key) for key in STATUS_WORDS}
    return {"items": items,
            "summary": {"total": len(items), **counts,
                        "videos": sum(len(i["videos"]) for i in items),
                        "bytes": sum(i["folder_size"] for i in items)},
            "sources": [{"key": k, "label": v["label"], "count": sum(1 for i in items if i["source"] == k)}
                        for k, v in SOURCES.items() if any(i["source"] == k for i in items)],
            "youtube_connected": _youtube_connected()}


def _add_episode_facts(item, ep, channels, videos):
    """What only the Autopilot knows: the YouTube links, the Short, the quality check."""
    ch = channels.get(ep.get("channel_id")) or {}
    item["episode_id"] = ep["id"]
    if not ch.get("one_off"):
        item["channel"] = ch.get("name") or ""
    if ep.get("youtube_url"):
        item["youtube"].append({"label": "Short on YouTube" if "/shorts/" in ep["youtube_url"] else "On YouTube",
                                "url": ep["youtube_url"]})
    if ep.get("short_youtube_url") and ep.get("short_youtube_url") != ep.get("youtube_url"):
        item["youtube"].append({"label": "Short on YouTube", "url": ep["short_youtube_url"]})
    item["upload_state"] = ep.get("upload_state") or ""
    quality = ep.get("quality") or {}
    if isinstance(quality, dict) and "score" in quality:
        item["quality"] = quality.get("score")
    ready = item["status"] == "ready" and bool(videos)
    busy = item["upload_state"].startswith("working")
    main_is_short = any(v["role"] == "main" and v["label"] == "Short" for v in videos)
    has_short_file = any(v["role"] == "short" for v in videos)
    saved = bool(ep.get("video_path")) and os.path.exists(ep["video_path"])  # the Autopilot can only send what it recorded
    item["can_upload"] = ready and saved and not busy and bool(ch) and not ep.get("youtube_id")
    item["can_short"] = ready and saved and not busy and not main_is_short and not has_short_file
    item["can_upload_short"] = (ready and saved and not busy and bool(ch) and not main_is_short and has_short_file
                                and not ep.get("short_youtube_id"))
    if item["can_upload"] or item["can_upload_short"] or item["can_short"]:
        from server.core import autopilot as ap  # the same choice publish_episode() makes
        upload = ((ap.load_source(ep["id"]) or {}).get("options") or {}).get("upload") or ch.get("upload")
        item["upload_privacy"] = upload if upload in ("private", "unlisted", "public") else "private"
    if item["status"] == "failed" and ep.get("error") and not item["error"]:
        item["error"] = _plain_error(ep["error"])


def _youtube_connected():
    try:
        from server.core.database import SessionLocal, OAuthToken
        with SessionLocal() as db:
            main = db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
            return bool(main and (main.refresh_token or main.access_token))
    except Exception:
        return False


# --------------------------------------------------------------------------- small preview pictures
def thumbnail(video_path):
    """A small preview picture of a video (made once, then kept). Returns the picture's path or None."""
    try:
        stat = os.stat(video_path)
    except OSError:
        return None
    key = hashlib.sha1(f"{os.path.abspath(video_path)}|{int(stat.st_mtime)}|{stat.st_size}".encode()).hexdigest()
    out = THUMBS_DIR / f"{key}.jpg"
    if out.exists() and out.stat().st_size > 0:
        return str(out)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = str(out) + f".{threading.get_ident()}.tmp.jpg"
    with _thumb_slots:
        if out.exists() and out.stat().st_size > 0:
            return str(out)
        cover = os.path.join(os.path.dirname(video_path), "thumbnail.jpg")
        made = False
        if os.path.basename(video_path) in MAIN_FILES and os.path.isfile(cover):
            try:  # the cover picture that was made for YouTube
                from PIL import Image
                with Image.open(cover) as img:
                    img = img.convert("RGB")
                    img.thumbnail((640, 640))
                    img.save(tmp, "JPEG", quality=82)
                made = True
            except Exception:
                made = False
        if not made:
            info, _ = _probe(video_path, stat)
            at = min(3.0, max(0.0, info["duration"] * 0.25))
            for seek in (at, 0.0):
                try:
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{seek:.2f}", "-i", video_path,
                                    "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-q:v", "4", tmp],
                                   capture_output=True, timeout=30, check=True)
                    made = os.path.exists(tmp) and os.path.getsize(tmp) > 0
                except (OSError, subprocess.SubprocessError):
                    made = False
                if made:
                    break
        if not made:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return None
        os.replace(tmp, out)
    return str(out)


# --------------------------------------------------------------------------- delete
def _forget_jobs(job_ids):
    from server.core.database import SessionLocal, Job, JobLog, JobStage, QueueTask
    from server.core.queue import _JOBS
    if not job_ids:
        return
    with SessionLocal() as db:
        for model in (JobLog, JobStage, QueueTask):
            db.query(model).filter(model.job_id.in_(job_ids)).delete(synchronize_session=False)
        db.query(Job).filter(Job.id.in_(job_ids)).delete(synchronize_session=False)
        db.commit()
    for jid in job_ids:
        _JOBS.pop(jid, None)


def delete_items(ids):
    """Remove videos (their files, and their entry in the job list) for good.
    Only what build_library() itself lists can be removed, so a made-up id can never reach another folder."""
    from server.core import autopilot as ap

    wanted = [str(i) for i in ids][:500]
    listed = {i["id"]: i for i in build_library()["items"]}
    deleted, skipped = [], []
    for item_id in wanted:
        item = listed.get(item_id)
        if not item:
            skipped.append({"id": item_id, "reason": "It is no longer in the list."})
            continue
        if not item["can_delete"]:
            skipped.append({"id": item_id, "title": item["title"],
                            "reason": "It is being made right now. Cancel it first, then delete it."})
            continue
        try:
            folder = item["folder"]
            if folder:
                if not (_inside(folder, WORKSPACE) or _inside(folder, OUTPUTS)) or os.path.basename(folder) == TOOLS_FOLDER:
                    raise RuntimeError("This folder is outside the studio's video folders.")
                if os.path.isdir(folder):
                    shutil.rmtree(folder)
            for path in item["files"]:
                if not (_inside(path, VIDEOFX) or _inside(path, os.path.join(WORKSPACE, TOOLS_FOLDER))):
                    raise RuntimeError("This file is outside the studio's video folders.")
                if os.path.isfile(path):
                    os.remove(path)
            # Folders the older tools named after the job, which may hold only leftovers.
            for jid in item["job_ids"]:
                for leftover in (os.path.join(WORKSPACE, f"clipper_{jid}"), os.path.join(WORKSPACE, f"director_{jid}")):
                    if os.path.isdir(leftover) and _inside(leftover, WORKSPACE):
                        shutil.rmtree(leftover)
            if item["episode_id"]:
                ap.forget_episode(item["episode_id"])
            _forget_jobs(item["job_ids"])
            deleted.append(item_id)
        except Exception as e:
            logging.exception("[Library] delete failed")
            skipped.append({"id": item_id, "title": item["title"], "reason": str(e)[:200]})
    return {"deleted": deleted, "skipped": skipped}
