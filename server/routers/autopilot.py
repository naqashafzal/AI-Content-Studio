"""API for the YouTube Autopilot page (/autopilot) and the Free AI settings."""
import logging
import threading
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from config import load_config, save_config
from server.core import autopilot as ap
from server.core import free_ai

router = APIRouter()


# Called by the job queue (module must be listed in queue.TASK_MODULES and the name must start with run_).
def run_channel_episode(job_id: str, channel_id: str, topic: str = ""):
    ap.run_episode(job_id, channel_id, topic_override=topic)


class ChannelCreate(BaseModel):
    idea: str
    format: str = "Infographic Explainer"
    length: str = "Medium (~3 min)"
    language: str = "English"
    videos_per_day: float = 1
    upload: str = "private"
    voice: Optional[str] = ""
    product_info: Optional[str] = ""
    name: Optional[str] = ""
    start_now: bool = True
    also_short: bool = False     # also post a vertical teaser Short of every long video
    visuals: Optional[str] = ""  # "" automatic (animation, 3D and 2D in turn), "3d", "2d", or "pictures"


class ChannelUpdate(BaseModel):
    name: Optional[str] = None
    idea: Optional[str] = None
    format: Optional[str] = None
    length: Optional[str] = None
    language: Optional[str] = None
    videos_per_day: Optional[float] = None
    upload: Optional[str] = None
    voice: Optional[str] = None
    product_info: Optional[str] = None
    active: Optional[bool] = None
    music: Optional[bool] = None
    captions: Optional[bool] = None
    also_short: Optional[bool] = None
    visuals: Optional[str] = None


class FreeAISettings(BaseModel):
    daily_token_budget: Optional[int] = None
    autopilot_enabled: Optional[bool] = None
    max_parallel: Optional[int] = None
    provider_order: Optional[str] = None
    freellmapi_base_url: Optional[str] = None
    freellmapi_api_key: Optional[str] = None
    youtube_client_id: Optional[str] = None
    youtube_client_secret: Optional[str] = None
    daily_videos: Optional[int] = None        # daily plan: videos / Shorts made every day (0 = no daily plan)
    daily_movies: Optional[int] = None        # daily plan: short films made every day
    use_all_tokens: Optional[bool] = None     # keep making videos (and polish scripts) while free tokens are left
    max_videos_per_day: Optional[int] = None  # upper limit for the extra videos
    upload_all: Optional[str] = None          # set the YouTube visibility of every daily channel at once
    hf_token: Optional[str] = None            # free Hugging Face token: more sharp FLUX pictures per day ("" removes it)
    pollinations_token: Optional[str] = None  # optional free Pollinations token ("" removes it)


class VideoChoices(BaseModel):
    """Choices shared by 'My script -> video' and 'Blog -> video'."""
    title: Optional[str] = ""
    format: Optional[str] = ""       # the look; empty = chosen automatically
    aspect: Optional[str] = ""       # "16:9" (normal), "9:16" (Short) or empty = automatic
    voice: Optional[str] = ""
    language: Optional[str] = "English"
    upload: Optional[str] = "off"
    also_short: Optional[bool] = False
    captions: Optional[bool] = True
    music: Optional[bool] = True
    account_channel: Optional[str] = ""  # use the YouTube account connected to this channel
    visuals: Optional[str] = ""      # "" automatic, "3d" / "2d" = cartoon animation, "pictures" = AI illustrations


class ScriptText(BaseModel):
    text: str


class ScriptVideo(VideoChoices):
    text: str


class BlogSource(BaseModel):
    url: Optional[str] = ""
    text: Optional[str] = ""
    title: Optional[str] = ""


class BlogVideo(VideoChoices):
    url: Optional[str] = ""
    text: Optional[str] = ""
    length: Optional[str] = ""       # empty = chosen from the length of the post
    use_images: Optional[bool] = True


class ShortRequest(BaseModel):
    upload: bool = False


class ProviderKey(BaseModel):
    platform: str
    key: str
    label: Optional[str] = "studio"


def _public_channel(ch):
    from server.core.database import SessionLocal, OAuthToken
    with SessionLocal() as db:
        own = db.query(OAuthToken).filter(OAuthToken.platform == f"youtube:{ch['id']}").first()
        main = db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
    out = {k: v for k, v in ch.items() if k != "topics_done"}
    out["topics_done_count"] = len(ch.get("topics_done", []))
    out["recent_topics"] = ch.get("topics_done", [])[-5:]
    out["youtube_connected"] = bool(own and (own.refresh_token or own.access_token))
    out["youtube_uses_main_account"] = not out["youtube_connected"] and bool(main and (main.refresh_token or main.access_token))
    out["videos_today"] = len(ap._episodes_today(ch["id"]))
    out["source_kind"] = ch["one_off"] if isinstance(ch.get("one_off"), str) else ""
    return out


def _choices(req: VideoChoices):
    """Checked options of one single video."""
    upload = req.upload if req.upload in ap.UPLOAD_MODES else "off"
    account = req.account_channel if req.account_channel and ap.get_channel(req.account_channel) else ""
    return {"title": (req.title or "").strip()[:100], "format": req.format if req.format in ap.FORMATS else "",
            "aspect": req.aspect if req.aspect in ap.ASPECTS else "", "voice": (req.voice or "").strip()[:60],
            "language": (req.language or "English").strip()[:40], "upload": upload, "also_short": bool(req.also_short),
            "captions": bool(req.captions), "music": bool(req.music), "account_channel": account,
            "visuals": req.visuals if req.visuals in ap.VISUALS else ""}


def _youtube_overview(config):
    """What the 'YouTube upload' box needs: is the Google app set, and is a main account signed in."""
    import json
    from server.core.database import SessionLocal, OAuthToken
    from server.core.security import DATA_DIR
    from server.routers.social import youtube_redirect_uri
    with SessionLocal() as db:
        main = db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
        connected = bool(main and (main.refresh_token or main.access_token))
    title = ""
    try:
        with open(DATA_DIR / "youtube_main_account.json", "r", encoding="utf-8") as f:
            title = (json.load(f) or {}).get("title", "")
    except Exception:
        pass
    client_id = ap._client_ids(config)[0] or ""
    state = ap.youtube_state()
    import time
    paused = float(state.get("paused_until") or 0) > time.time()
    return {
        "client_set": bool(client_id),
        "client_id_hint": (client_id[:12] + "…") if client_id else "",
        "redirect_uri": youtube_redirect_uri(config),
        "main_connected": connected,
        "main_title": title if connected else "",
        # Google ended the saved sign-in (it happens every 7 days while the Google app is in "Testing")
        "needs_reconnect": connected and bool(state["expired"].get("youtube")),
        "paused_until": float(state.get("paused_until") or 0) if paused else 0,
        "pause_reason": state.get("pause_reason") or "" if paused else "",
        "uploads_today": ap.uploads_today(),
        "waiting": len(ap.upload_backlog()),
    }


@router.get("/overview")
def overview():
    config = load_config()
    budget = ap.BudgetKeeper.status(config)
    plan, _ = ap.BudgetKeeper.plan(config)
    return {
        "channels": [_public_channel(c) for c in ap.list_channels()],
        "episodes": [{k: v for k, v in e.items() if k != "log"} | {"last_log": (e.get("log") or [{}])[-1].get("msg", "")}
                     for e in ap.list_episodes(limit=60)],
        "budget": budget,
        "plan_today": plan,
        "daily": ap.plan_progress(config),
        "history": free_ai.usage_history(14),
        "providers": free_ai.provider_status(config),
        "settings": {
            "daily_token_budget": int(config.get("AUTOPILOT_DAILY_TOKEN_BUDGET") or free_ai.DEFAULT_DAILY_TOKEN_BUDGET),
            "autopilot_enabled": bool(config.get("AUTOPILOT_ENABLED", True)),
            "max_parallel": int(config.get("AUTOPILOT_MAX_PARALLEL") or 1),
            "daily_videos": ap.daily_plan(config)["videos"],
            "daily_movies": ap.daily_plan(config)["movies"],
            "use_all_tokens": ap.daily_plan(config)["use_all"],
            "max_videos_per_day": ap.daily_plan(config)["max"],
            "provider_order": config.get("AI_PROVIDER_ORDER") or "freellmapi, omniroute, gemini",
            "freellmapi_base_url": config.get("FREELLMAPI_BASE_URL") or free_ai.DEFAULT_FREELLMAPI_URL,
            "freellmapi_key_set": bool(config.get("FREELLMAPI_API_KEY")),
            "youtube_client_set": bool(ap._client_ids(config)[0]),
        },
        "youtube": _youtube_overview(config),
        "pictures": free_ai.picture_engine_status(config) | {"pollinations_token_set": bool(config.get("POLLINATIONS_TOKEN"))},
    }


@router.get("/options")
def options():
    return {"formats": {k: v["about"] for k, v in ap.FORMATS.items()}, "lengths": list(ap.LENGTHS.keys()),
            "movie_format": ap.MOVIE_FORMAT, "movie_length": ap.MOVIE_LENGTH,
            "uploads": ap.UPLOAD_MODES, "agents": ap.AGENTS,
            "voices": ["Puck", "Kore", "Aoede", "Charon", "Fenrir", "Brian", "Rachel", "Drew",
                       "en-US-AnaNeural", "en-GB-SoniaNeural", "en-IN-NeerjaNeural", "hi-IN-SwaraNeural",
                       "hi-IN-MadhurNeural", "ur-PK-UzmaNeural"]}


@router.get("/channels/{cid}")
def channel_detail(cid: str):
    ch = ap.get_channel(cid)
    if not ch:
        raise HTTPException(404, "Channel not found")
    return {"channel": _public_channel(ch) | {"topics_done": ch.get("topics_done", [])},
            "episodes": ap.list_episodes(cid, 30)}


@router.post("/channels")
def create_channel(req: ChannelCreate):
    if len(req.idea.strip()) < 5:
        raise HTTPException(400, "Describe the channel idea in a few words.")
    if ap.looks_like_script(req.idea):
        raise HTTPException(400, "This text is a full video script, not a channel idea. Open the tab "
                                 "'My script → video' and paste it there: then only the spoken lines are read aloud.")
    ch = ap.create_channel(req.idea, req.format, req.length, req.language, req.videos_per_day, req.upload,
                           req.voice, req.product_info, req.name, also_short=req.also_short)
    if req.visuals in ap.VISUALS:
        ch = ap.update_channel(ch["id"], visuals=req.visuals) or ch
    config = load_config()

    def plan_then_start():
        try:
            ap.ensure_bible(config, ch)
            if req.start_now:
                ap.update_channel(ch["id"], active=True, next_run=0)
        except Exception as e:
            logging.exception("Channel planning failed")
            ap.update_channel(ch["id"], plan_error=str(e)[:300])

    threading.Thread(target=plan_then_start, daemon=True).start()
    return {"channel": ch, "message": "Channel created. The strategist is planning it now."}


@router.patch("/channels/{cid}")
def edit_channel(cid: str, req: ChannelUpdate):
    fields = {k: v for k, v in req.model_dump().items() if v is not None}
    if "format" in fields and fields["format"] not in ap.FORMATS:
        raise HTTPException(400, "Unknown format")
    if "length" in fields and fields["length"] not in ap.LENGTHS:
        raise HTTPException(400, "Unknown length")
    if "format" in fields or "length" in fields:
        now = ap.get_channel(cid) or {}
        fields["length"] = ap.fit_length(fields.get("format") or now.get("format"), fields.get("length") or now.get("length"))
    if "upload" in fields and fields["upload"] not in ap.UPLOAD_MODES:
        raise HTTPException(400, "Unknown upload mode")
    if "visuals" in fields and fields["visuals"] not in ap.VISUALS:
        fields["visuals"] = ""       # anything else means: choose automatically
    if "videos_per_day" in fields:
        fields["videos_per_day"] = max(0.0, min(10.0, float(fields["videos_per_day"])))
    if fields.get("active"):
        fields["next_run"] = 0
    ch = ap.update_channel(cid, **fields)
    if not ch:
        raise HTTPException(404, "Channel not found")
    return {"channel": _public_channel(ch)}


@router.post("/channels/{cid}/replan")
def replan_channel(cid: str):
    ch = ap.update_channel(cid, bible=None, plan_error="")
    if not ch:
        raise HTTPException(404, "Channel not found")
    try:
        bible = ap.ensure_bible(load_config(), ch)
    except Exception as e:
        ap.update_channel(cid, plan_error=str(e)[:300])
        raise HTTPException(502, f"Planning failed: {e}")
    return {"bible": bible}


@router.post("/channels/{cid}/run")
def run_now(cid: str):
    if not ap.get_channel(cid):
        raise HTTPException(404, "Channel not found")
    busy = [e for e in ap.list_episodes(cid, 10) if e["status"] in ("queued", "running")]
    if busy:
        raise HTTPException(409, "This channel is already making a video.")
    ep = ap.queue_episode(cid, "manual")
    return {"episode": ep}


@router.delete("/channels/{cid}")
def remove_channel(cid: str):
    ap.delete_channel(cid)
    return {"message": "Deleted"}


@router.get("/episodes/{eid}")
def episode_detail(eid: str):
    ep = ap.get_episode(eid)
    if not ep:
        raise HTTPException(404, "Episode not found")
    return ep


def _finished_episode(eid):
    import os
    ep = ap.get_episode(eid)
    if not ep or not ep.get("video_path") or not os.path.exists(ep["video_path"]):
        raise HTTPException(404, "No finished video for this episode")
    return ep


@router.post("/episodes/{eid}/upload")
def upload_episode(eid: str):
    """Upload a finished episode by hand. Runs in the background; the page shows the progress."""
    ep = _finished_episode(eid)
    if ep.get("youtube_id"):
        raise HTTPException(409, "Already uploaded")
    ok, problem = ap.youtube_ready((ap.get_channel(ep["channel_id"]) or {}).get("id"))
    if not ok and problem != ap.SIGN_IN_EXPIRED:
        raise HTTPException(400, problem)
    try:
        ap.start_background(eid, "upload", "video")       # with an expired sign-in the video waits in the queue
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    if not ok:
        raise HTTPException(400, problem)
    return {"message": "Upload started. It appears here when YouTube has the video."}


@router.post("/episodes/{eid}/short")
def short_episode(eid: str, req: ShortRequest):
    """Make the vertical Short of a finished video; with upload=true it is also sent to YouTube Shorts."""
    ep = _finished_episode(eid)
    if req.upload:
        if ep.get("short_youtube_id"):
            raise HTTPException(409, "The Short is already on YouTube")
        ok, problem = ap.youtube_ready((ap.get_channel(ep["channel_id"]) or {}).get("id"))
        if not ok and problem != ap.SIGN_IN_EXPIRED:
            raise HTTPException(400, problem)
    try:
        ap.start_background(eid, "upload" if req.upload else "short", "short")
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    if req.upload and not ok:
        raise HTTPException(400, problem)
    return {"message": "Uploading the Short to YouTube..." if req.upload else "Making the Short. It takes about a minute."}


# --------------------------------------------------------------------------- my script -> video
@router.post("/script/preview")
def script_preview(req: ScriptText):
    """Show what will be spoken and what is used as directions, before any video is made."""
    from server.core import storyboard
    from server.core.speech_text import clean_for_speech
    text = req.text.strip()
    if len(text) < 20:
        raise HTTPException(400, "Paste your script first.")
    if len(text) > 60000:
        raise HTTPException(400, "This script is too long (60,000 characters is the limit).")
    board = storyboard.analyse(text)
    mode = board.get("mode")
    total_words = len(text.split())
    out = {"mode": mode, "summary": storyboard.summary(board), "title": board.get("title", ""),
           "style": board.get("style", ""), "audience": board.get("audience", ""), "kids": bool(board.get("kids")),
           "aspect": board.get("aspect", ""), "total_words": total_words, "characters": [], "voices": [], "scenes": []}
    if mode == "directed":
        cast = storyboard.cast_voices(board, "", "+0%")
        out["characters"] = [{"name": c.get("name", ""), "look": (c.get("look") or "")[:200]} for c in board.get("characters") or []][:12]
        out["voices"] = [{"speaker": name, "voice": v.get("voice", "")} for name, v in cast.items()]
        out["scenes"] = [{"title": sc.get("title", ""), "visual": (sc.get("visual") or "")[:400],
                          "onscreen": sc.get("onscreen", ""),
                          "lines": [{"speaker": l["speaker"], "text": l["text"]} for l in sc.get("lines") or []]}
                         for sc in board.get("scenes") or []][:60]
        out["spoken_words"] = int(board.get("spoken_words") or 0)
        out["estimated_seconds"] = int(board.get("estimated_seconds") or 0)
    elif mode == "brief":
        out["spoken_words"], out["estimated_seconds"] = 0, 0
    else:
        spoken = clean_for_speech(text)
        out["spoken_text"] = spoken[:8000]
        out["spoken_words"] = len(spoken.split())
        out["estimated_seconds"] = int(out["spoken_words"] / 2.4)
    out["not_spoken_words"] = max(0, total_words - out["spoken_words"])
    return out


@router.post("/script/video")
def script_video(req: ScriptVideo):
    text = req.text.strip()
    if len(text) < 20:
        raise HTTPException(400, "Paste your script first.")
    if len(text) > 60000:
        raise HTTPException(400, "This script is too long (60,000 characters is the limit).")
    options = _choices(req)
    title = options["title"]
    if not title:  # show the script's own title in the list right away
        from server.core import storyboard
        title = storyboard.analyse(text).get("title", "")[:100]
    ep = ap.queue_source_episode("script", {"text": text, "title": title}, options)
    return {"episode": {k: v for k, v in ep.items() if k != "log"}, "message": "Your video is being made."}


# --------------------------------------------------------------------------- blog -> video
def _read_blog(url, text, title):
    from server.core import blog_video
    if not (url or "").strip() and len((text or "").strip()) < 200:
        raise HTTPException(400, "Give the link of the blog post, or paste its text (at least a few paragraphs).")
    try:
        return blog_video.read_article(url or "", text or "", title or "")
    except blog_video.BlogError as e:
        raise HTTPException(400, str(e))


@router.post("/blog/preview")
def blog_preview(req: BlogSource):
    from server.core import blog_video
    article = _read_blog(req.url, req.text, req.title)
    return blog_video.summary(article) | {"suggested_length": blog_video.auto_length(article)}


@router.post("/blog/file")
async def blog_file(file: UploadFile = File(...)):
    """Read an uploaded blog file (.txt .md .html .docx .pdf) and return its text for the box on the page."""
    from server.core import blog_video
    data = await file.read(blog_video.MAX_UPLOAD_BYTES + 1)
    try:
        article = blog_video.article_from_upload(file.filename or "", data)
    except blog_video.BlogError as e:
        raise HTTPException(400, str(e))
    if article["words"] < 60:
        raise HTTPException(400, "Almost no text was found in this file.")
    parts = []
    for section in article["sections"]:
        if section["heading"]:
            parts.append("## " + section["heading"])
        parts.append(section["text"])
    return {"title": article["title"], "text": "\n\n".join(parts)[:200000], "words": article["words"]}


@router.post("/blog/video")
def blog_video_start(req: BlogVideo):
    article = _read_blog(req.url, req.text, req.title)
    options = _choices(req) | {"length": req.length if req.length in ap.LENGTHS else "", "use_images": bool(req.use_images)}
    source = {"url": article.get("url", ""), "title": options["title"] or article["title"], "article": article}
    ep = ap.queue_source_episode("blog", source, options)
    return {"episode": {k: v for k, v in ep.items() if k != "log"},
            "message": f"Making a video from \"{article['title']}\" ({article['words']:,} words)."}


# --------------------------------------------------------------------------- picture quality
@router.post("/pictures/test")
def pictures_test():
    """Draw one test picture so the user sees which engine works and how it looks."""
    import base64
    import io
    import tempfile
    import time
    from PIL import Image
    config = load_config()
    started = time.time()
    with tempfile.TemporaryDirectory() as folder:
        path = folder + "/test.jpg"
        try:
            engine = free_ai.draw_picture(
                config, "A friendly yellow baby dinosaur and a small blue bird in a sunny green valley with a rainbow, "
                        "colourful 3D cartoon for children, soft light, no text", path, "16:9", seed=4242)
        except free_ai.ImageRateLimited:
            raise HTTPException(429, "The basic free engine asks to wait about 45 seconds between pictures. Try again in a minute.")
        except Exception as e:
            raise HTTPException(502, f"No picture engine answered: {str(e)[:300]}")
        with Image.open(path) as im:
            size = im.size
            im = im.convert("RGB")
            im.thumbnail((960, 960))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
    return {"engine": engine, "engine_name": free_ai.PICTURE_ENGINE_NAMES.get(engine, engine), "size": f"{size[0]}x{size[1]}",
            "seconds": round(time.time() - started, 1), "image": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
            "status": free_ai.picture_engine_status(load_config())}


@router.post("/settings")
def save_settings(req: FreeAISettings):
    config = load_config()
    if req.daily_token_budget is not None:
        config["AUTOPILOT_DAILY_TOKEN_BUDGET"] = max(10_000, min(1_000_000_000, int(req.daily_token_budget)))
    if req.autopilot_enabled is not None:
        config["AUTOPILOT_ENABLED"] = bool(req.autopilot_enabled)
    if req.max_parallel is not None:
        config["AUTOPILOT_MAX_PARALLEL"] = max(1, min(2, int(req.max_parallel)))
    if req.daily_videos is not None:
        config["AUTOPILOT_DAILY_VIDEOS"] = max(0, min(40, int(req.daily_videos)))
    if req.daily_movies is not None:
        config["AUTOPILOT_DAILY_MOVIES"] = max(0, min(3, int(req.daily_movies)))
    if req.use_all_tokens is not None:
        config["AUTOPILOT_USE_ALL_TOKENS"] = bool(req.use_all_tokens)
    if req.max_videos_per_day is not None:
        config["AUTOPILOT_MAX_VIDEOS_PER_DAY"] = max(1, min(60, int(req.max_videos_per_day)))
    if req.upload_all is not None:
        if req.upload_all not in ap.UPLOAD_MODES:
            raise HTTPException(400, "Unknown upload mode")
        for ch in ap.list_channels():
            if ap.is_plan_channel(ch):
                ap.update_channel(ch["id"], upload=req.upload_all)
    if req.provider_order:
        allowed = [p.strip().lower() for p in req.provider_order.split(",") if p.strip().lower() in ("freellmapi", "omniroute", "gemini")]
        if allowed:
            config["AI_PROVIDER_ORDER"] = ", ".join(allowed)
    if req.freellmapi_base_url:
        config["FREELLMAPI_BASE_URL"] = req.freellmapi_base_url.strip()
    if req.freellmapi_api_key and "****" not in req.freellmapi_api_key:
        config["FREELLMAPI_API_KEY"] = req.freellmapi_api_key.strip()
    if req.youtube_client_id is not None or req.youtube_client_secret is not None:
        cid = (req.youtube_client_id or "").strip()
        secret = (req.youtube_client_secret or "").strip()
        if not cid.endswith(".apps.googleusercontent.com"):
            raise HTTPException(400, "That does not look like a Google Client ID. It must end with .apps.googleusercontent.com")
        if len(secret) < 10 or "****" in secret:
            raise HTTPException(400, "Please paste the Client Secret too (Google shows it next to the Client ID).")
        config["YOUTUBE_CLIENT_ID"], config["YOUTUBE_CLIENT_SECRET"] = cid, secret
    if req.hf_token is not None and "****" not in req.hf_token:
        token = req.hf_token.strip()
        if token and not (token.startswith("hf_") and 20 <= len(token) <= 120 and token.isascii() and " " not in token):
            raise HTTPException(400, "That does not look like a Hugging Face token. It starts with hf_")
        config["HF_TOKEN"] = token
        free_ai.unpause("flux_space")
    if req.pollinations_token is not None and "****" not in req.pollinations_token:
        token = req.pollinations_token.strip()
        if token and (len(token) > 200 or " " in token or not token.isascii()):
            raise HTTPException(400, "That does not look like a Pollinations token.")
        config["POLLINATIONS_TOKEN"] = token
    save_config(config)
    return {"message": "Saved"}


@router.post("/test-ai")
def test_ai():
    config = load_config()
    try:
        answer = free_ai.smart_chat(config, "Reply with the words: free AI is working", timeout=60)
    except Exception as e:
        raise HTTPException(502, str(e))
    return {"answer": answer[:200], "budget": free_ai.budget_status(config)}


@router.get("/provider-keys")
def provider_keys():
    try:
        return {"keys": free_ai.FreeLLMAPIAdmin(load_config()).list_keys()}
    except Exception as e:
        raise HTTPException(502, f"FreeLLMAPI is not reachable: {e}")


@router.post("/provider-keys")
def add_provider_key(req: ProviderKey):
    platform = req.platform.strip().lower()
    if not platform.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(400, "Unknown provider")
    try:
        added = free_ai.FreeLLMAPIAdmin(load_config()).add_key(platform, req.key.strip(), req.label or "studio")
    except Exception as e:
        raise HTTPException(400, f"FreeLLMAPI refused the key: {e}")
    return {"key": {k: added.get(k) for k in ("id", "platform", "status", "maskedKey", "modelsAvailable")}}


@router.delete("/provider-keys/{key_id}")
def delete_provider_key(key_id: int):
    try:
        free_ai.FreeLLMAPIAdmin(load_config()).delete_key(key_id)
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"message": "Removed"}


# --------------------------------------------------------------------------- AI chat controller
class ChatMessage(BaseModel):
    message: str


@router.get("/chat")
def chat_history():
    from server.core import controller
    return {"messages": controller.load_history()[-100:]}


@router.post("/chat")
def chat_send(req: ChatMessage):
    from server.core import controller
    if not req.message.strip():
        raise HTTPException(400, "Empty message")
    return {"messages": controller.chat(req.message)}


@router.delete("/chat")
def chat_clear():
    from server.core import controller
    controller.clear_history()
    return {"message": "Cleared"}
