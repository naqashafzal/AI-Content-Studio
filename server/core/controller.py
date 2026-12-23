"""AI Chat Controller: talk to the studio in plain words; the AI uses tools to run YouTube Autopilot.

Free models differ in native tool-calling support, so the controller uses a simple JSON protocol that every
model can follow: the model answers {"say": ..., "actions": [{"tool": ..., "args": {...}}], "done": bool}.
Tool results are fed back for up to MAX_STEPS rounds. Deleting things and handling secret keys are
deliberately NOT available here (they stay on the Autopilot page).
"""
import json
import logging
import os
import threading
import time
import uuid

from config import load_config, save_config
from server.core import autopilot as ap
from server.core import free_ai
from server.core.security import DATA_DIR

CHAT_FILE = DATA_DIR / "controller_chat.json"
MAX_STEPS = 4
_lock = threading.Lock()


# --------------------------------------------------------------------------- history
def load_history():
    try:
        with open(CHAT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save_history(items):
    items = items[-200:]
    tmp = str(CHAT_FILE) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=1, ensure_ascii=False)
    os.replace(tmp, CHAT_FILE)


def clear_history():
    with _lock:
        _save_history([])


# --------------------------------------------------------------------------- tools
def _channel_brief(c):
    return {"id": c["id"], "name": c.get("name") or (c.get("bible") or {}).get("channel_name") or c["idea"][:40],
            "format": c["format"], "length": c["length"], "language": c["language"], "active": c["active"],
            "videos_per_day": c["videos_per_day"], "upload": c["upload"], "videos_made": len(c.get("topics_done", [])),
            "planned": bool(c.get("bible")), "one_off": bool(c.get("one_off"))}


def _episode_brief(e):
    return {"id": e["id"], "channel_id": e["channel_id"], "status": e["status"], "stage": e["stage"],
            "title": e.get("title") or e.get("topic"), "tokens": e.get("tokens_used", 0),
            "youtube_url": e.get("youtube_url", ""), "has_video": bool(e.get("video_path")),
            "has_short": bool(e.get("short_path")), "short_youtube_url": e.get("short_youtube_url", ""),
            "made_from": e.get("source") or "topic", "upload_state": (e.get("upload_state") or "")[:120],
            "error": (e.get("error") or "")[:200], "created": time.strftime("%d %b %H:%M", time.localtime(e["created_at"]))}


def tool_status(args):
    config = load_config()
    b = ap.BudgetKeeper.status(config)
    return {"budget": {k: b[k] for k in ("daily_budget", "used_today", "remaining", "tokens_per_video", "videos_possible_today")},
            "autopilot_on": bool(config.get("AUTOPILOT_ENABLED", True)),
            "channels": [_channel_brief(c) for c in ap.list_channels() if not isinstance(c.get("one_off"), str)],
            "recent_videos": [_episode_brief(e) for e in ap.list_episodes(limit=8)],
            "youtube_app_ready": bool(ap._client_ids(config)[0])}


def _pick(value, allowed, default):
    if value in allowed:
        return value
    low = str(value or "").lower()
    for a in allowed:
        if low and (low in a.lower() or a.lower().split(" ")[0] in low):
            return a
    return default


def tool_create_channel(args):
    idea = str(args.get("idea") or "").strip()
    if len(idea) < 5:
        return {"error": "Need a channel idea of a few words."}
    fmt = _pick(args.get("format"), list(ap.FORMATS), "Infographic Explainer")
    length = _pick(args.get("length"), list(ap.LENGTHS), "Medium (~3 min)")
    ch = ap.create_channel(idea, fmt, length, args.get("language") or "English", args.get("videos_per_day") or 1,
                           _pick(args.get("upload"), ap.UPLOAD_MODES, "private"), args.get("voice") or "",
                           args.get("product_info") or "", args.get("name") or "")
    start = bool(args.get("start_daily", True))

    def plan():
        try:
            ap.ensure_bible(load_config(), ch)
            if start:
                ap.update_channel(ch["id"], active=True, next_run=0)
        except Exception as e:
            ap.update_channel(ch["id"], plan_error=str(e)[:300])

    threading.Thread(target=plan, daemon=True).start()
    return {"created": _channel_brief(ch), "note": "The strategist is planning it now (about 1 minute)"
            + ("; daily videos start after planning." if start else "; daily videos are paused.")}


def tool_update_channel(args):
    cid = str(args.get("channel_id") or "")
    if not ap.get_channel(cid):
        return {"error": f"No channel with id {cid}."}
    fields = {}
    for key in ("name", "idea", "language", "voice", "product_info"):
        if args.get(key):
            fields[key] = str(args[key])[:2000]
    if args.get("format"):
        fields["format"] = _pick(args["format"], list(ap.FORMATS), None) or ap.get_channel(cid)["format"]
    if args.get("length"):
        fields["length"] = _pick(args["length"], list(ap.LENGTHS), None) or ap.get_channel(cid)["length"]
    if args.get("upload"):
        fields["upload"] = _pick(args["upload"], ap.UPLOAD_MODES, "private")
    if args.get("videos_per_day") is not None:
        fields["videos_per_day"] = max(0.0, min(10.0, float(args["videos_per_day"])))
    if args.get("active") is not None:
        fields["active"] = bool(args["active"])
        if fields["active"]:
            fields["next_run"] = 0
    ch = ap.update_channel(cid, **fields)
    return {"updated": _channel_brief(ch), "changed": list(fields)}


def tool_make_video(args):
    cid = str(args.get("channel_id") or "")
    topic = str(args.get("topic") or "").strip()
    if cid and not ap.get_channel(cid):
        return {"error": f"No channel with id {cid}."}
    if not cid:
        fmt = _pick(args.get("format"), list(ap.FORMATS), "Infographic Explainer")
        length = _pick(args.get("length"), list(ap.LENGTHS), "Medium (~3 min)")
        language = args.get("language") or "English"
        upload = _pick(args.get("upload"), ap.UPLOAD_MODES, "off")
        name = f"Quick videos – {fmt}"
        ch = next((c for c in ap.list_channels() if c.get("one_off") is True and c["format"] == fmt
                   and c["language"].lower() == language.lower()), None)
        if not ch:
            ch = ap.create_channel(topic or f"One-off {fmt} videos", fmt, length, language, 0, upload, name=name)
            ap.update_channel(ch["id"], one_off=True)
        ap.update_channel(ch["id"], length=length, upload=upload)
        cid = ch["id"]
    if any(e["status"] in ("queued", "running") for e in ap.list_episodes(cid, 10)):
        return {"error": "This channel is already making a video. Wait until it finishes."}
    ep = ap.queue_episode(cid, "manual", topic=topic)
    return {"started": _episode_brief(ep), "channel_id": cid,
            "note": "A video takes about 10-30 minutes with free picture providers."}


def tool_video_details(args):
    eid = str(args.get("episode_id") or "")
    ep = ap.get_episode(eid) if eid else (ap.list_episodes(limit=1) or [None])[0]
    if not ep:
        return {"error": "No such video."}
    out = _episode_brief(ep)
    out["recent_log"] = [l["msg"][:200] for l in (ep.get("log") or [])[-6:]]
    return out


def tool_upload_video(args):
    from server.routers.autopilot import upload_episode
    try:
        return upload_episode(str(args.get("episode_id") or ""))
    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}


def _post_as(args):
    """'video' (normal), 'short' (vertical only) or 'both' (normal video plus a teaser Short)."""
    want = str(args.get("post_as") or "video").lower()
    if "both" in want or "+" in want:
        return "", True
    if "short" in want or "vertical" in want:
        return "9:16", False
    return "", False


def _source_options(args):
    aspect, also_short = _post_as(args)
    fmt = _pick(args.get("format"), list(ap.FORMATS), "") if args.get("format") else ""
    return {"title": str(args.get("title") or "").strip()[:100], "format": fmt, "aspect": aspect, "voice": "",
            "language": str(args.get("language") or "English").strip()[:40],
            "upload": _pick(args.get("upload"), ap.UPLOAD_MODES, "off"), "also_short": also_short,
            "captions": True, "music": True, "account_channel": ""}


def start_script_video(text, args=None):
    """Make one video from the owner's own script. Only the lines meant to be spoken are read aloud."""
    from server.core import storyboard
    text = str(text or "").strip()[:60000]
    options = _source_options(args or {})
    info = storyboard.analyse(text)
    title = options["title"] or str(info.get("title") or "")[:100]
    ep = ap.queue_source_episode("script", {"text": text, "title": title}, options)
    return {"started": _episode_brief(ep), "spoken_words": info.get("spoken_words"),
            "scenes": len(info.get("scenes") or []), "voices": info.get("speakers") or [],
            "note": "Only the spoken lines are read aloud. Directions are used for the pictures."}


def tool_blog_video(args):
    from server.core import blog_video
    url = str(args.get("url") or "").strip()
    text = str(args.get("text") or "").strip()
    if not url and len(text) < 200:
        return {"error": "Give the link of the blog post (url)."}
    try:
        article = blog_video.read_article(url, text, str(args.get("title") or ""))
    except blog_video.BlogError as e:
        return {"error": str(e)}
    options = _source_options(args)
    options["length"] = _pick(args.get("length"), list(ap.LENGTHS), "") if args.get("length") else ""
    options["use_images"] = True
    source = {"url": article.get("url", ""), "title": options["title"] or article["title"], "article": article}
    ep = ap.queue_source_episode("blog", source, options)
    return {"started": _episode_brief(ep), "blog_title": article["title"], "blog_words": article["words"],
            "note": "The video explains the main ideas of the post. It takes about 10-30 minutes."}


def tool_make_short(args):
    eid = str(args.get("episode_id") or "")
    ep = ap.get_episode(eid) if eid else next((e for e in ap.list_episodes(limit=10) if e.get("video_path")), None)
    if not ep or ep["status"] != "done" or not ep.get("video_path"):
        return {"error": "No finished video found for a Short."}
    upload = bool(args.get("upload"))
    if upload and ep.get("short_youtube_id"):
        return {"error": "This Short is already on YouTube.", "short_youtube_url": ep.get("short_youtube_url", "")}
    if upload and not ap.youtube_credentials((ap.get_channel(ep["channel_id"]) or {}).get("id")):
        return {"error": "YouTube is not connected. Connect a YouTube account on the Autopilot page first."}
    try:
        ap.start_background(ep["id"], "upload" if upload else "short", "short")
    except RuntimeError as e:
        return {"error": str(e)}
    return {"episode_id": ep["id"], "title": ep.get("title"), "uploading": upload,
            "note": "The Short is being made (about a minute). It appears next to the video on the Autopilot page."}


def tool_set_budget(args):
    config = load_config()
    try:
        value = int(float(args.get("daily_token_budget")))
    except (TypeError, ValueError):
        return {"error": "Give a number of tokens."}
    config["AUTOPILOT_DAILY_TOKEN_BUDGET"] = max(10_000, min(1_000_000_000, value))
    save_config(config)
    return {"daily_token_budget": config["AUTOPILOT_DAILY_TOKEN_BUDGET"]}


def tool_autopilot_switch(args):
    config = load_config()
    config["AUTOPILOT_ENABLED"] = bool(args.get("on"))
    save_config(config)
    return {"autopilot_on": config["AUTOPILOT_ENABLED"]}


def tool_replan_channel(args):
    cid = str(args.get("channel_id") or "")
    ch = ap.update_channel(cid, bible=None, plan_error="")
    if not ch:
        return {"error": f"No channel with id {cid}."}
    bible = ap.ensure_bible(load_config(), ch)
    return {"channel_name": bible.get("channel_name"), "content_pillars": bible.get("content_pillars")}


TOOLS = {
    "status": (tool_status, "Budget, channels, recent videos. Args: none."),
    "create_channel": (tool_create_channel, "New daily channel. Args: idea (required), format, length, language, "
                       "videos_per_day, upload (off/private/unlisted/public), name, product_info, start_daily (true/false)."),
    "update_channel": (tool_update_channel, "Change a channel. Args: channel_id (required) and any of name, idea, format, "
                       "length, language, voice, videos_per_day, upload, active (true=start daily, false=pause), product_info."),
    "make_video": (tool_make_video, "Make one video now. Args: topic (optional exact topic), channel_id (optional; "
                   "without it a 'Quick videos' channel is used), format, length, language, upload (default off)."),
    "video_details": (tool_video_details, "Progress/result of a video. Args: episode_id (optional, default latest)."),
    "upload_video": (tool_upload_video, "Upload a finished video to YouTube. Args: episode_id."),
    "blog_video": (tool_blog_video, "Turn a blog post or article into one explainer video. Args: url (required, the "
                   "link of the post), post_as (video = normal, short = vertical YouTube Short, both = normal video plus "
                   "a teaser Short), length, language, upload (default off), title (optional)."),
    "make_short": (tool_make_short, "Make a vertical YouTube Short (under 60 s) from a finished video. Args: episode_id "
                   "(optional, default latest finished video), upload (true = also send it to YouTube Shorts)."),
    "set_budget": (tool_set_budget, "Daily free-token budget. Args: daily_token_budget (number)."),
    "autopilot_switch": (tool_autopilot_switch, "Turn the whole daily autopilot on/off. Args: on (true/false)."),
    "replan_channel": (tool_replan_channel, "Re-plan a channel's strategy. Args: channel_id."),
}


def _system_prompt():
    tools = "\n".join(f"- {name}: {desc}" for name, (_, desc) in TOOLS.items())
    formats = "\n".join(f"- {k}: {v['about']}" for k, v in ap.FORMATS.items())
    return f"""You are the AI Controller of an automatic YouTube studio. It makes illustrated, AI-narrated videos
(no humans on camera) with free AI tokens, and can upload them to YouTube. You help the owner by using tools.
The owner's English is simple: answer in short, plain sentences. Never invent results; use tools to check.

Video types (format):
{formats}
Lengths: {', '.join(ap.LENGTHS)}
Upload modes: off (keep for review), private, unlisted, public.

Tools:
{tools}

Rules:
- Reply ONLY with JSON: {{"say": "message for the owner", "actions": [{{"tool": "name", "args": {{}}}}], "done": true|false}}
- Put tools to run in "actions" (max 3). Set "done": false when you need to see tool results before answering;
  after results arrive, answer with "done": true and no actions.
- Use channel ids exactly as given in the state. If the owner's request is unclear, ask one short question (no actions).
- Before uploading as "public" or making more than 3 videos per day, make sure the owner asked for it.
- You cannot delete channels or handle API keys; tell the owner to use the Autopilot page for that.
- A channel idea is ONE short sentence. Never put a full script into create_channel or make_video.
- If the owner wants a video from their own written script: tell them to paste the whole script here in the chat
  (it is detected and made automatically), or to use the tab "My script" on the Autopilot page.
- A link to a blog post or article -> use blog_video. "Short"/"Shorts"/"vertical" -> post_as "short", or make_short
  for a video that is already finished.
- When a video is started, say it takes about 10-30 minutes and that they can ask "status" any time."""


def _compact_state():
    s = tool_status({})
    return json.dumps(s, ensure_ascii=False)[:5000]


def _pasted_script(text):
    """The owner pasted a whole video script (scenes, speaker lines, directions) into the chat."""
    if len(text) < 500 or len(text) > 60000:
        return ""
    return text if ap.looks_like_script(text) else ""


def _script_reply(script):
    """Start the video of a pasted script and say in plain words what will happen."""
    try:
        result = start_script_video(script)
        e = result["started"]
        voices = ", ".join(str(v) for v in (result.get("voices") or [])[:6])
        if result.get("spoken_words"):
            say = (f"This is a full script, so I am making one video from it now: \"{e.get('title')}\".\n"
                   f"I found {result.get('scenes')} scene(s). {result.get('spoken_words')} words will be spoken"
                   + (f" (voices: {voices})" if voices else "") + ". "
                   "All the other text (directions, camera, quality notes) is used for the pictures and is NOT read aloud.\n"
                   "It takes about 10-30 minutes. It is not uploaded. Ask \"status\" any time, or open the Autopilot page.")
        else:
            say = (f"This is a video brief (it describes a video but has no spoken lines), so I am writing the narration "
                   f"from it and making one video now: \"{e.get('title')}\".\n"
                   "It takes about 10-30 minutes. It is not uploaded. Ask \"status\" any time.")
        action = {"tool": "script_video", "args": {}, "ok": True, "summary": f"🎬 Script video started (id {e.get('id')})"}
    except Exception as e:
        logging.exception("Controller script video failed")
        say = f"I could not start the video from this script: {str(e)[:200]}"
        action = {"tool": "script_video", "args": {}, "ok": False, "summary": f"❌ {str(e)[:150]}"}
    with _lock:
        history = load_history()
        bot = {"id": uuid.uuid4().hex[:10], "role": "assistant", "content": say, "t": time.time(), "actions": [action]}
        history.append(bot)
        _save_history(history)
    return bot


def chat(message: str):
    """Handle one owner message. Returns the new messages added to the history."""
    full = (message or "").strip()
    message = full[:4000]
    if not message:
        return []
    config = load_config()
    script = _pasted_script(full)
    with _lock:
        history = load_history()
        shown = message if not script else (full[:600].rstrip() + f"\n… (script, {len(full.split()):,} words)")
        user_msg = {"id": uuid.uuid4().hex[:10], "role": "user", "content": shown, "t": time.time()}
        history.append(user_msg)
        _save_history(history)
    if script:
        return [user_msg, _script_reply(script)]

    convo = []
    for h in history[-14:]:
        if h["role"] in ("user", "assistant"):
            convo.append(f"{'OWNER' if h['role'] == 'user' else 'YOU'}: {h['content']}")
    transcript = "\n".join(convo)
    actions_done = []
    scratch = ""
    answer = None
    for step in range(MAX_STEPS):
        prompt = (f"Current studio state (JSON): {_compact_state()}\n\nConversation so far:\n{transcript}\n"
                  + (f"\nTool results so far:\n{scratch}\n" if scratch else "")
                  + "\nReply with the JSON now.")
        try:
            reply = free_ai.chat_json(config, prompt, _system_prompt(), task="controller")
        except Exception as e:
            answer = f"Sorry, the free AI did not answer ({str(e)[:150]}). Please try again in a minute."
            break
        if not isinstance(reply, dict):
            reply = {"say": str(reply)[:1500], "actions": [], "done": True}
        actions = reply.get("actions") or []
        if not isinstance(actions, list):
            actions = []
        results = []
        for act in actions[:3]:
            if not isinstance(act, dict):
                continue
            name = str(act.get("tool") or "")
            args = act.get("args") if isinstance(act.get("args"), dict) else {}
            fn = TOOLS.get(name, (None,))[0]
            once = name in ("make_video", "create_channel", "upload_video", "blog_video", "make_short")
            if once and any(a["tool"] == name for a in actions_done):
                result = {"error": f"{name} was already done for this message; not repeated."}
            elif not fn:
                result = {"error": f"Unknown tool {name}"}
            else:
                try:
                    result = fn(args)
                except Exception as e:
                    logging.exception("Controller tool failed")
                    result = {"error": str(e)[:300]}
            actions_done.append({"tool": name, "args": args, "result": result})
            results.append(f"{name}({json.dumps(args, ensure_ascii=False)[:300]}) -> {json.dumps(result, ensure_ascii=False)[:1500]}")
        answer = str(reply.get("say") or "").strip() or answer
        if not results or reply.get("done") is True and step > 0:
            break
        scratch += "\n".join(results) + "\n"
        transcript += f"\nYOU (before tools): {answer or ''}"
    answer = answer or "Done."

    with _lock:
        history = load_history()
        bot = {"id": uuid.uuid4().hex[:10], "role": "assistant", "content": answer, "t": time.time(),
               "actions": [{"tool": a["tool"], "args": a["args"],
                            "ok": not (isinstance(a["result"], dict) and a["result"].get("error")),
                            "summary": _summarise(a)} for a in actions_done]}
        history.append(bot)
        _save_history(history)
    return [user_msg, bot]


def _summarise(action):
    r = action["result"] if isinstance(action["result"], dict) else {}
    if r.get("error"):
        return f"❌ {r['error']}"
    t = action["tool"]
    if t == "make_video":
        e = r.get("started", {})
        return f"🎬 Video started (id {e.get('id')})"
    if t == "create_channel":
        return f"🧭 Channel created: {r.get('created', {}).get('name')}"
    if t == "update_channel":
        return f"✏️ Changed: {', '.join(r.get('changed', [])) or 'nothing'}"
    if t == "video_details":
        return f"📺 {r.get('title') or 'video'}: {r.get('status')} – {r.get('stage')}"
    if t == "upload_video":
        return f"🚀 {r.get('youtube_url') or r.get('message') or 'Upload started'}"
    if t == "blog_video":
        return f"📰 Blog video started: {r.get('blog_title') or ''} (id {r.get('started', {}).get('id')})"
    if t == "make_short":
        return f"📱 Short {'is being made and uploaded' if r.get('uploading') else 'is being made'}: {r.get('title') or ''}"
    if t == "set_budget":
        return f"💰 Budget: {r.get('daily_token_budget'):,} tokens/day"
    if t == "autopilot_switch":
        return f"Autopilot {'ON' if r.get('autopilot_on') else 'OFF'}"
    if t == "status":
        b = r.get("budget", {})
        return f"📊 {b.get('used_today', 0):,}/{b.get('daily_budget', 0):,} tokens used today"
    return "✅ done"
