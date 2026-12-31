"""YouTube Autopilot: give a channel idea once, a team of agents makes and uploads videos every day.

Agent team (each one is a small "skill" with its own job, like a plugin):
  Budget Keeper      decides if today's free tokens allow another video, and how rich it can be
  Channel Strategist turns the idea into a channel plan (audience, tone, art style, content pillars)
  Topic Scout        picks the next topic, never repeating earlier ones
  Researcher         collects the key facts and numbers (skipped on lean days)
  Script Writer      writes the narration (or song lyrics) for the chosen format and length
  Script Editor      checks facts, rules and flow, and fixes the script (skipped on lean days)
  SEO Writer         writes the YouTube title, description, tags and thumbnail words
  Producer           voice + illustrations + music + captions -> final video (the studio pipeline)
  Thumbnail Artist   makes a 1280x720 thumbnail from an illustration and the thumbnail words
  Publisher          uploads to the channel's YouTube account

Text comes from server.core.free_ai (FreeLLMAPI -> OmniRoute -> Gemini) and is counted per day.
"""
import datetime
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid

from config import load_config
from server.core.security import DATA_DIR
from server.core import free_ai

STORE_FILE = DATA_DIR / "autopilot.json"
SOURCES_DIR = DATA_DIR / "autopilot_sources"   # long texts (your script, a blog post) of single videos
SOURCE_CHANNELS = {"script": "My scripts", "blog": "Blog videos"}
ASPECTS = ("16:9", "9:16")
_store_lock = threading.RLock()
_scheduler_stop = threading.Event()
_scheduler_thread = None

# --------------------------------------------------------------------------- formats
FORMATS = {
    "Infographic Explainer": {
        "about": "Animated infographic-style explainer videos: 'what if' scenarios, comparisons, how things work, "
                 "history, science, money and world facts. One curious, upbeat narrator; lots of surprising numbers.",
        "style": "flat 2D vector illustration in the style of animated infographic explainer videos, bold clean "
                 "outlines, bright saturated colours, clean shapes, simple backgrounds",
        "palette": "#0b1d3a, #11607a, #ffd23f", "cards": True,
        "voice": "Puck", "kids": False, "category": "27", "music": "Upbeat Pulse (built-in).mp3",
    },
    "Kids Learning": {
        "about": "Learning videos for children aged 3-7: colours, numbers, letters, animals, shapes, good habits. "
                 "Very simple words, short sentences, repetition, warm and cheerful narrator.",
        "style": "cute colourful children's picture-book illustration, soft rounded shapes, friendly smiling "
                 "characters, pastel and primary colours, gentle and safe",
        "palette": "#3a86ff, #8338ec, #ffd60a", "cards": True,
        "voice": "Aoede", "kids": True, "category": "27", "music": "Calm Ambient (built-in).mp3",
    },
    "Kids Song / Nursery Rhyme": {
        "about": "Original nursery rhymes and sing-along songs for toddlers: short rhyming lines, a catchy chorus "
                 "repeated several times, actions to copy (clap, jump, count).",
        "style": "cute colourful children's cartoon, soft rounded shapes, happy animal characters, bright primary "
                 "colours, playful scenes",
        "palette": "#ff5d8f, #7a5cff, #ffe14d", "cards": True,
        "voice": "Aoede", "kids": True, "category": "10", "music": "Upbeat Pulse (built-in).mp3",
    },
    "Product Explainer": {
        "about": "Explainer videos for a product or service: the problem, the solution, how it works step by step, "
                 "benefits, and a clear call to action.",
        "style": "modern flat vector tech illustration, isometric scenes, clean UI-like shapes, friendly people "
                 "using devices, brand-friendly blue and purple palette",
        "palette": "#1e1b4b, #4338ca, #22d3ee", "cards": True,
        "voice": "Kore", "kids": False, "category": "28", "music": "Upbeat Pulse (built-in).mp3",
    },
    "Fun Facts / Top 10": {
        "about": "Fast list videos: top 10s, fun facts, records, 'things you didn't know'. Countdown structure, "
                 "punchy hook, a surprise at the end.",
        "style": "bold flat 2D cartoon illustration, dynamic compositions, bright contrasting colours",
        "palette": "#7f1d1d, #c2410c, #fde047", "cards": True,
        "voice": "Puck", "kids": False, "category": "24", "music": "Upbeat Pulse (built-in).mp3",
    },
    "Story / Fable": {
        "about": "Short illustrated stories and fables with a clear moral, suitable for the whole family.",
        "style": "warm storybook illustration, soft painterly colours, expressive characters, cosy fairytale scenes",
        "palette": "#2d1b4e, #7c3f58, #f9c74f", "cards": False,
        "voice": "Kore", "kids": False, "category": "1", "music": "Calm Ambient (built-in).mp3", "story": True,
    },
    "Short Movie": {
        "about": "An original animated short film (about 5 minutes) with a full story: a hero who wants something, "
                 "a real problem, an adventure with setbacks and a warm ending. New characters and places in every film.",
        "style": "colourful animated family film, expressive cartoon characters, cinematic scenes",
        "palette": "#1b1f4b, #5b3fa8, #ffcf5c", "cards": False,
        "voice": "Kore", "kids": False, "category": "1", "music": "Calm Ambient (built-in).mp3", "story": True,
        "movie": True,
    },
}
MOVIE_FORMAT = "Short Movie"
MOVIE_LENGTH = "Movie (~5 min)"

LENGTHS = {
    "Short (YouTube Short, ~45 s)": {"words": 110, "aspect": "9:16", "seconds_per_picture": 4},
    "Medium (~3 min)": {"words": 430, "aspect": "16:9", "seconds_per_picture": 6},
    "Long (~6 min)": {"words": 850, "aspect": "16:9", "seconds_per_picture": 7},
    "Extra long (~10 min)": {"words": 1400, "aspect": "16:9", "seconds_per_picture": 8},
    MOVIE_LENGTH: {"words": 700, "aspect": "16:9", "seconds_per_picture": 7},
}
UPLOAD_MODES = ["off", "private", "unlisted", "public"]
# How a video is drawn. "3d" and "2d" are real animation made on this server (characters that move and talk);
# "pictures" is the older look: a narrator over photos, drawn pictures and animated graphics.
# "" = automatic. A daily channel then makes animation, 3D and 2D in turn; a pasted script or a blog post is
# animated when it has speaking characters, else it gets pictures.
VISUALS = {"3d": "3D Cartoon (Free)", "2d": "2D Cartoon (Free)", "pictures": "AI Illustrations (Free)"}
ANIMATED = ("3d", "2d")


def pick_visuals(choice, board):
    """The studio look (BG_MODE) for one video made from a ready script."""
    if choice in VISUALS:
        return VISUALS[choice]
    return VISUALS["3d"] if (board or {}).get("characters") else VISUALS["pictures"]


def look_for_channel(ch, made_before=0):
    """'3d', '2d' or 'pictures' for the next video of a daily channel."""
    choice = ch.get("visuals") or ""
    if choice in VISUALS:
        return choice
    return ANIMATED[int(made_before) % 2]


def look_key(bg_mode):
    return next((k for k, v in VISUALS.items() if v == bg_mode), "pictures")

# token cost guesses per agent (used before any real history exists)
AGENTS = [
    {"key": "budget", "name": "Budget Keeper", "emoji": "💰", "tokens": 0,
     "skill": "Checks today's free tokens and decides: full video, lean video, or wait until tomorrow."},
    {"key": "strategist", "name": "Channel Strategist", "emoji": "🧭", "tokens": 4000,
     "skill": "Turns your one-line idea into a channel plan: audience, tone, art style, content pillars, rules."},
    {"key": "scout", "name": "Topic Scout", "emoji": "🔭", "tokens": 3000,
     "skill": "Picks the next video topic from the content pillars and never repeats an earlier one."},
    {"key": "researcher", "name": "Researcher", "emoji": "📚", "tokens": 4000,
     "skill": "Collects the key facts, numbers and examples for the topic (skipped on lean days)."},
    {"key": "writer", "name": "Script Writer", "emoji": "✍️", "tokens": 6000,
     "skill": "Writes the narration or song lyrics in the channel's voice, sized to the chosen length."},
    {"key": "editor", "name": "Script Editor", "emoji": "🧐", "tokens": 7000,
     "skill": "Checks facts, kid-safety and flow, then returns an improved script (skipped on lean days)."},
    {"key": "seo", "name": "SEO Writer", "emoji": "🏷️", "tokens": 3000,
     "skill": "Writes the YouTube title, description, tags, hashtags and the thumbnail words."},
    {"key": "casting", "name": "Casting Director", "emoji": "🧸", "tokens": 0,
     "skill": "Gives every channel its own cartoon characters once; the same faces and voices return in every episode."},
    {"key": "animation_writer", "name": "Animation Writer", "emoji": "🎞️", "tokens": 9000,
     "skill": "Writes the video as cartoon scenes: places, what happens, and lines the characters say to each other."},
    {"key": "movie_writer", "name": "Movie Writer", "emoji": "🎥", "tokens": 0,
     "skill": "Writes the daily short film: story idea and outline first, then the full screenplay."},
    {"key": "script_doctor", "name": "Script Doctor", "emoji": "🩺", "tokens": 0,
     "skill": "On days with free tokens to spare, a second writer improves the hook, the jokes and the facts."},
    {"key": "animator", "name": "Animation Director", "emoji": "🎬", "tokens": 12000,
     "skill": "Plans every shot: who stands where, feelings, gestures, things that appear, the camera; then draws it in 3D or 2D."},
    {"key": "director", "name": "Script Director", "emoji": "🎭", "tokens": 0,
     "skill": "Reads your own script: speaks only the lines, gives every character its own voice, and uses the "
              "scene notes and instructions for the pictures instead of reading them aloud."},
    {"key": "blog", "name": "Blog Explainer", "emoji": "📰", "tokens": 0,
     "skill": "Reads a blog post and writes an explainer video: hook, each main idea with key points on screen, recap."},
    {"key": "producer", "name": "Producer", "emoji": "🎬", "tokens": 25000,
     "skill": "Voice (Edge TTS), free AI illustrations, music and captions, rendered into the final video."},
    {"key": "thumbnail", "name": "Thumbnail Artist", "emoji": "🖼️", "tokens": 0,
     "skill": "Builds a bold 1280x720 thumbnail from an illustration and the thumbnail words."},
    {"key": "picture_checker", "name": "Picture Checker", "emoji": "🛡️", "tokens": 0,
     "skill": "Looks at every drawn picture with a free vision AI; redraws anything not family-safe or blank."},
    {"key": "inspector", "name": "Quality Inspector", "emoji": "🔍", "tokens": 0,
     "skill": "Checks size, sound, black frames, voice-vs-script match, speaking speed and pictures; blocks bad uploads."},
    {"key": "shorts", "name": "Shorts Maker", "emoji": "📱", "tokens": 0,
     "skill": "Cuts a vertical teaser (under 1 minute) from a long video, with the title on top and big captions."},
    {"key": "publisher", "name": "Publisher", "emoji": "🚀", "tokens": 0,
     "skill": "Uploads the video and the Short (with #Shorts), description and thumbnail to YouTube."},
]
DEFAULT_EPISODE_TOKENS = sum(a["tokens"] for a in AGENTS if a["key"] != "strategist")


# --------------------------------------------------------------------------- store
def _now():
    return time.time()


def _load():
    try:
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data.setdefault("channels", [])
    data.setdefault("episodes", [])
    return data


def _save(data):
    data["episodes"] = data["episodes"][-600:]
    tmp = str(STORE_FILE) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, STORE_FILE)


def list_channels():
    with _store_lock:
        return _load()["channels"]


def get_channel(cid):
    return next((c for c in list_channels() if c["id"] == cid), None)


def update_channel(cid, **fields):
    with _store_lock:
        data = _load()
        for c in data["channels"]:
            if c["id"] == cid:
                c.update(fields)
                _save(data)
                return c
    return None


def delete_channel(cid):
    with _store_lock:
        data = _load()
        data["channels"] = [c for c in data["channels"] if c["id"] != cid]
        _save(data)


def list_episodes(channel_id=None, limit=100, include_deleted=False):
    """Newest first. Videos the user deleted in All Videos stay on record (they still count for today's
    schedule and for the token average) but are not shown anywhere unless include_deleted is set."""
    with _store_lock:
        eps = _load()["episodes"]
    if channel_id:
        eps = [e for e in eps if e["channel_id"] == channel_id]
    if not include_deleted:
        eps = [e for e in eps if not e.get("deleted")]
    return list(reversed(eps))[:limit]


def get_episode(eid):
    with _store_lock:
        return next((e for e in _load()["episodes"] if e["id"] == eid), None)


def update_episode(eid, log=None, **fields):
    with _store_lock:
        data = _load()
        for e in data["episodes"]:
            if e["id"] == eid:
                e.update(fields)
                if log:
                    e.setdefault("log", []).append({"t": _now(), "msg": log})
                    e["log"] = e["log"][-80:]
                e["updated_at"] = _now()
                _save(data)
                return e
    return None


def forget_episode(eid):
    """The video of this episode was deleted in All Videos: hide it everywhere and drop its saved source text."""
    ep = update_episode(eid, deleted=True, video_path="", thumbnail_path="", short_path="", upload_state="")
    if not ep or not re.fullmatch(r"[\w-]{6,40}", str(eid)):
        return ep
    try:
        os.remove(SOURCES_DIR / f"{eid}.json")
    except OSError:
        pass
    shutil.rmtree(SOURCES_DIR / f"{eid}_images", ignore_errors=True)
    return ep


def _new_episode(channel_id, job_id, trigger):
    ep = {"id": str(uuid.uuid4())[:12], "channel_id": channel_id, "job_id": job_id, "status": "queued",
          "stage": "Waiting in queue", "trigger": trigger, "created_at": _now(), "updated_at": _now(),
          "topic": "", "title": "", "plan": "", "tokens_used": 0, "video_path": "", "thumbnail_path": "",
          "youtube_id": "", "youtube_url": "", "error": "", "log": [], "source": "topic",
          "short_path": "", "short_youtube_id": "", "short_youtube_url": "", "upload_state": ""}
    with _store_lock:
        data = _load()
        data["episodes"].append(ep)
        _save(data)
    return ep


def save_source(eid, data):
    os.makedirs(SOURCES_DIR, exist_ok=True)
    with open(SOURCES_DIR / f"{eid}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def load_source(eid):
    if not re.fullmatch(r"[\w-]{6,40}", str(eid or "")):
        return None
    try:
        with open(SOURCES_DIR / f"{eid}.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def source_channel(kind):
    """The channel that holds single videos made from your own script or from a blog post."""
    ch = next((c for c in list_channels() if c.get("one_off") == kind), None)
    if ch:
        return ch
    what = "my own scripts" if kind == "script" else "blog posts"
    ch = create_channel(f"Single videos made from {what}", "Infographic Explainer", "Medium (~3 min)", "English", 0,
                        "off", name=SOURCE_CHANNELS[kind])
    return update_channel(ch["id"], one_off=kind)


def looks_like_script(text):
    """True when a 'channel idea' is really a full video script or video prompt."""
    text = str(text or "")
    if len(text) < 500:
        return False
    try:
        from server.core import storyboard
        return storyboard.analyse(text).get("mode") in ("directed", "brief")
    except Exception:
        return False


def fit_length(fmt, length):
    """A film channel always makes films; the film length belongs to film channels only."""
    if FORMATS.get(fmt, {}).get("movie"):
        return MOVIE_LENGTH
    if length not in LENGTHS or length == MOVIE_LENGTH:
        return "Medium (~3 min)"
    return length


def create_channel(idea, fmt, length, language="English", videos_per_day=1, upload="private",
                   voice="", product_info="", name="", also_short=False):
    fmt = fmt if fmt in FORMATS else "Infographic Explainer"
    length = fit_length(fmt, length)
    upload = upload if upload in UPLOAD_MODES else "private"
    ch = {"id": str(uuid.uuid4())[:10], "name": (name or "").strip()[:80], "idea": idea.strip()[:2000],
          "format": fmt, "length": length, "language": (language or "English").strip()[:40],
          "videos_per_day": max(0.0, min(10.0, float(videos_per_day or 1))), "upload": upload,
          "voice": voice or FORMATS[fmt]["voice"], "product_info": (product_info or "").strip()[:4000],
          "music": True, "captions": True, "active": False, "created_at": _now(), "next_run": 0,
          "also_short": bool(also_short),
          "bible": None, "topics_done": [], "youtube": None}
    with _store_lock:
        data = _load()
        data["channels"].append(ch)
        _save(data)
    return ch


# --------------------------------------------------------------------------- agents
def _chat(config, prompt, system, as_json=False, task="general"):
    if as_json:
        return free_ai.chat_json(config, prompt, system, task=task)
    return free_ai.smart_chat(config, prompt, system, task=task)


def _kids_rules(fmt):
    if FORMATS.get(fmt, {}).get("kids"):
        return ("This is for young children: only safe, kind, gentle content; no scary, violent, romantic or "
                "commercial content; no asking children for personal information or to subscribe; simple words "
                "but full, correct sentences.")
    return ""


class BudgetKeeper:
    """Decides how much work today's free tokens allow."""

    @staticmethod
    def average_episode_tokens():
        done = [e["tokens_used"] for e in list_episodes(limit=200, include_deleted=True)
                if e.get("status") == "done" and e.get("tokens_used")]
        return int(sum(done[:10]) / len(done[:10])) if done else DEFAULT_EPISODE_TOKENS

    @classmethod
    def status(cls, config):
        return free_ai.budget_status(config, cls.average_episode_tokens())

    @classmethod
    def plan(cls, config):
        b = cls.status(config)
        per = b["tokens_per_video"]
        if b["remaining"] >= per * 3:
            return "full", b
        if b["remaining"] >= int(per * 1.1):
            return "lean", b
        return "wait", b

    @classmethod
    def rich(cls, config, videos_left=0):
        """True when today's free tokens allow extra quality work (a second writer) on top of the planned videos."""
        if not config.get("AUTOPILOT_USE_ALL_TOKENS", True):
            return False
        b = cls.status(config)
        return b["remaining"] >= b["tokens_per_video"] * (max(0, int(videos_left)) + 3) * 1.5


class ChannelStrategist:
    @staticmethod
    def run(config, ch):
        fmt = FORMATS[ch["format"]]
        prompt = f"""You are the strategist for a new faceless YouTube channel made only with AI narration and illustrations.

Channel idea from the owner: {ch['idea']}
Video format: {ch['format']} - {fmt['about']}
Language of the videos: {ch['language']}
Video length: {ch['length']}
{('Product / business details: ' + ch['product_info']) if ch.get('product_info') else ''}
{_kids_rules(ch['format'])}

Return JSON with these keys:
"channel_name": a short catchy channel name (keep the owner's name if they gave one: "{ch.get('name') or ''}"),
"tagline": one line,
"audience": who watches and why,
"tone": how the narrator sounds,
"narrator_persona": one sentence,
"visual_style": an art-direction sentence for the illustrator (keep it close to: {fmt['style']}),
"recurring_character": a short description of one mascot/character for story videos with a storyboard (or "" if not useful),
"content_pillars": 5 recurring series or themes,
"title_formula": how video titles are written, with 2 examples,
"rules_do": 5 rules,
"rules_dont": 5 rules,
"hashtags": 5 hashtags without spaces,
"made_for_kids": true or false (true only if the audience is children)."""
        bible = _chat(config, prompt, "You plan successful YouTube channels. Answer only with JSON.", as_json=True,
                      task="creative")
        if not isinstance(bible, dict) or not bible.get("content_pillars"):
            raise RuntimeError("The strategist did not return a usable channel plan.")
        bible.setdefault("visual_style", fmt["style"])
        bible["made_for_kids"] = bool(bible.get("made_for_kids")) or fmt["kids"]
        return bible


class TopicScout:
    @staticmethod
    def run(config, ch, bible, required=""):
        done = ch.get("topics_done", [])[-80:]
        pillars = bible.get("content_pillars") or []
        pillar = pillars[len(done) % len(pillars)] if pillars else ""
        prompt = f"""Pick the next video for the YouTube channel "{bible.get('channel_name')}".
Audience: {bible.get('audience')}
Format: {ch['format']}
Use this content pillar this time: {pillar}
Title formula: {bible.get('title_formula')}
Language: {ch['language']}
{('Product / business details: ' + ch['product_info']) if ch.get('product_info') else ''}
{_kids_rules(ch['format'])}
Already made (never repeat or closely copy these):
{chr(10).join('- ' + t for t in done) or '- (nothing yet)'}

{('The owner asked for THIS topic, keep it: ' + required) if required else ''}
Choose a topic with a strong curiosity hook that works with illustrations only (no real people's faces, no
copyrighted characters, no news that needs footage). Return JSON:
{{"topic": "...", "angle": "...", "hook": "first sentence that grabs attention", "key_points": ["5 points"]}}"""
        t = _chat(config, prompt, "You are a YouTube content planner. Answer only with JSON.", as_json=True, task="creative")
        if not isinstance(t, dict) or not t.get("topic"):
            raise RuntimeError("The topic scout did not return a topic.")
        t["pillar"] = pillar
        return t


class Researcher:
    @staticmethod
    def run(config, ch, topic):
        prompt = f"""Collect material for a {ch['format']} video: "{topic['topic']}" ({topic.get('angle', '')}).
Return JSON: {{"facts": ["8-12 accurate, specific facts, numbers or examples, each one sentence"],
"analogies": ["3 simple comparisons that make the numbers easy to picture"],
"be_careful": ["claims that are often wrong or uncertain, to avoid"]}}
Only include facts you are confident are true."""
        r = _chat(config, prompt, "You are a careful researcher. Answer only with JSON.", as_json=True)
        return r if isinstance(r, dict) else {}


class ScriptWriter:
    @staticmethod
    def run(config, ch, bible, topic, research):
        words = LENGTHS[ch["length"]]["words"]
        song = ch["format"] == "Kids Song / Nursery Rhyme"
        shape = ("Write ORIGINAL song lyrics: 3 short verses and a catchy 4-line chorus repeated after every verse, "
                 "short rhyming lines with a steady beat, simple actions to copy. Put each line on its own line."
                 if song else
                 "Structure: a hook in the first two sentences, then clear sections that build curiosity, "
                 "concrete numbers and comparisons, and a satisfying ending with a one-line call to subscribe.")
        facts = "\n".join("- " + f for f in (research.get("facts") or [])[:12])
        careful = "\n".join("- " + f for f in (research.get("be_careful") or [])[:5])
        prompt = f"""Write the narration for a YouTube video on the channel "{bible.get('channel_name')}".
Topic: {topic['topic']}
Angle: {topic.get('angle', '')}
Opening hook idea: {topic.get('hook', '')}
Key points: {'; '.join(topic.get('key_points') or [])}
Audience: {bible.get('audience')}
Narrator: {bible.get('narrator_persona')} Tone: {bible.get('tone')}
Do: {'; '.join(bible.get('rules_do') or [])}
Don't: {'; '.join(bible.get('rules_dont') or [])}
{('Product / business details (use only these facts about the product): ' + ch['product_info']) if ch.get('product_info') else ''}
{('Facts to use:' + chr(10) + facts) if facts else ''}
{('Avoid these doubtful claims:' + chr(10) + careful) if careful else ''}
{_kids_rules(ch['format'])}
Language: {ch['language']}. Length: about {words} words.
{shape}

Output ONLY the words the narrator says: no title, no headings, no labels like "Verse" or "Narrator:",
no stage directions, no emojis, no markdown, no scene descriptions."""
        text = _chat(config, prompt, "You are an award-winning YouTube scriptwriter.", task="creative")
        return clean_script(text)


class ScriptEditor:
    @staticmethod
    def run(config, ch, bible, topic, script):
        words = LENGTHS[ch["length"]]["words"]
        prompt = f"""Edit this YouTube narration for the channel "{bible.get('channel_name')}" ({ch['format']}).
Check: facts that are wrong or doubtful (fix or remove them), a strong hook in the first 2 sentences, clear flow,
easy spoken language for {bible.get('audience')}, about {words} words, language {ch['language']}.
Correct grammar in every sentence: never drop small words like "the", "a" or "is".
{_kids_rules(ch['format'])}
Return JSON: {{"score": 1-10 before your edits, "issues": ["short list"], "script": "the full improved narration,
spoken words only, no headings or labels"}}

Narration:
{script}"""
        r = _chat(config, prompt, "You are a strict, careful script editor. Answer only with JSON.", as_json=True)
        new = clean_script((r or {}).get("script") or "") if isinstance(r, dict) else ""
        if len(new.split()) < len(script.split()) * 0.5:
            return script, r if isinstance(r, dict) else {}
        return new, r


class SEOWriter:
    @staticmethod
    def run(config, ch, bible, topic, script):
        prompt = f"""Write YouTube metadata for this video on "{bible.get('channel_name')}".
Topic: {topic['topic']}. Language: {ch['language']}.
The channel's title style (an example only, do not copy it word for word): {bible.get('title_formula')}.
The title must read naturally and be grammatical for THIS topic, e.g. "Let's Learn Shapes: Circle, Square and Triangle!" rather than "What is Circle, Square and Triangle?".
{'This is a YouTube Short; add #shorts to the hashtags.' if ch['length'].startswith('Short') else ''}
Script (start): {script[:1800]}

Write these five things:
- title: at most 90 characters, makes people curious, promises nothing the video does not deliver
- description: 3 short paragraphs (hook, what the video covers, call to subscribe)
- tags: 12-15 search tags
- hashtags: 3 hashtags
- thumbnail_text: 2-5 big words for the thumbnail
Return JSON with exactly these keys, each filled with the real text for THIS video:
{{"title": "", "description": "", "tags": [], "hashtags": [], "thumbnail_text": ""}}"""
        r = _chat(config, prompt, "You are a YouTube SEO expert. Answer only with JSON.", as_json=True)
        if isinstance(r, dict) and _is_instruction_text(r.get("title")):
            r["title"] = ""                                   # the model copied the instructions instead of writing
        if isinstance(r, dict) and _is_instruction_text(r.get("thumbnail_text")):
            r["thumbnail_text"] = ""
        if isinstance(r, dict) and r.get("title") and _is_instruction_text(r.get("description")):
            r["description"] = topic.get("hook", "")
        if not isinstance(r, dict) or not r.get("title"):
            r = {"title": topic["topic"][:90], "description": topic.get("hook", ""), "tags": [], "hashtags": [],
                 "thumbnail_text": " ".join(topic["topic"].split()[:4])}
        r["title"] = re.sub(r"\s+", " ", str(r["title"])).strip().strip('"')[:100]
        if not str(r.get("thumbnail_text") or "").strip():
            r["thumbnail_text"] = " ".join(str(topic["topic"]).split()[:4])
        tags = [re.sub(r"[<>]", "", str(t)).strip() for t in (r.get("tags") or []) if str(t).strip()
                and not _is_instruction_text(t)]
        total, kept = 0, []
        for t in tags:  # YouTube allows about 500 characters of tags
            if total + len(t) + 1 > 450:
                break
            kept.append(t[:60])
            total += len(t) + 1
        r["tags"] = kept
        r["hashtags"] = ["#" + str(h).lstrip("#").replace(" ", "") for h in (r.get("hashtags") or [])][:5]
        return r


_INSTRUCTION_WORDS = re.compile(
    r"max(?:imum)?\s+\d+\s+char|\bcharacters?\b.*\b(?:curiosity|clickbait)|curiosity[- ]driven|no clickbait|clickbait lies|"
    r"\d+\s*-\s*\d+\s+(?:big words|search tags)|short paragraphs|^\s*\.\.\.\s*$|for the thumbnail|\bhashtags?\s*$", re.I)


def _is_instruction_text(value):
    """True when an AI answer is our own instruction given back ('Max 90 characters, curiosity-driven...')."""
    text = str(value or "").strip()
    return bool(text) and bool(_INSTRUCTION_WORDS.search(text))


def clean_script(text):
    from server.core.speech_text import clean_for_speech
    text = re.sub(r"(?im)^\s*(verse|chorus|bridge|outro|intro|narrator|host)\s*\d*\s*[:\-–]\s*", "", text or "")
    return clean_for_speech(text).strip()


class ThumbnailArtist:
    @staticmethod
    def pictures(output_dir):
        """The video's pictures in the order they appear, checked on-topic ones first (file names in visuals/)."""
        folder = os.path.join(output_dir, "visuals")
        if not os.path.isdir(folder):
            return []
        try:
            with open(os.path.join(folder, "scenes.json"), encoding="utf-8") as f:
                plan = [s for s in json.load(f) if isinstance(s, dict) and s.get("file")
                        and os.path.exists(os.path.join(folder, s["file"]))]
            ordered = [s["file"] for s in plan if s.get("on_topic")] + [s["file"] for s in plan if not s.get("on_topic")]
            if ordered:
                return ordered
        except (OSError, ValueError, TypeError):
            pass

        def number(name):
            digits = re.sub(r"\D", "", name)
            return int(digits) if digits else 0
        return sorted((p for p in os.listdir(folder) if p.startswith("illustration_")), key=number)

    @staticmethod
    def run(output_dir, words, aspect):
        from PIL import Image, ImageDraw, ImageFont, ImageEnhance
        size = (1280, 720)
        pics = ThumbnailArtist.pictures(output_dir)
        if pics:
            base = Image.open(os.path.join(output_dir, "visuals", pics[0])).convert("RGB")
            ratio = max(size[0] / base.width, size[1] / base.height)
            base = base.resize((int(base.width * ratio) + 1, int(base.height * ratio) + 1))
            left, top = (base.width - size[0]) // 2, (base.height - size[1]) // 2
            img = base.crop((left, top, left + size[0], top + size[1]))
            img = ImageEnhance.Color(img).enhance(1.25)
        else:
            img = Image.new("RGB", size, (40, 60, 160))
        draw = ImageDraw.Draw(img)
        text = (words or "").upper().strip()[:40]
        if text:
            font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            lines, cur = [], ""
            for w in text.split():
                if len(cur + " " + w) > 14 and cur:
                    lines.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            lines.append(cur)
            fs = 120 if len(lines) <= 2 else 92
            font = ImageFont.truetype(font_path, fs)
            y = size[1] - (fs + 18) * len(lines) - 40
            for i, line in enumerate(lines):
                tw = draw.textlength(line, font=font)
                x = 50
                color = (255, 230, 0) if i == len(lines) - 1 else (255, 255, 255)
                draw.text((x, y), line, font=font, fill=color, stroke_width=10, stroke_fill=(0, 0, 0))
                y += fs + 18
        out = os.path.join(output_dir, "thumbnail.jpg")
        img.save(out, "JPEG", quality=88)
        return out


# --------------------------------------------------------------------------- YouTube
def _client_ids(config):
    cid, secret = config.get("YOUTUBE_CLIENT_ID"), config.get("YOUTUBE_CLIENT_SECRET")
    if (not cid or not secret) and os.path.exists("client_secrets.json"):
        with open("client_secrets.json", "r", encoding="utf-8") as f:
            info = json.load(f)
        info = info.get("web") or info.get("installed") or {}
        cid, secret = info.get("client_id"), info.get("client_secret")
    return cid, secret


YT_STATE_FILE = DATA_DIR / "youtube_state.json"
_yt_lock = threading.RLock()
SIGN_IN_EXPIRED = ("The YouTube sign-in has expired (Google ended it). Open YouTube Autopilot and press "
                   "'Reconnect YouTube'. Videos that are waiting are uploaded automatically afterwards.")


class YouTubeAuthError(RuntimeError):
    """The saved Google sign-in no longer works: only signing in again fixes it."""


class YouTubeLimitError(RuntimeError):
    """YouTube refuses more uploads for now (the channel's daily limit, or the app's daily allowance)."""

    def __init__(self, message, wait_seconds=3 * 3600):
        super().__init__(message)
        self.wait_seconds = wait_seconds


def youtube_state():
    with _yt_lock:
        try:
            with open(YT_STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = {}
    state = state if isinstance(state, dict) else {}
    state.setdefault("expired", {})
    state.setdefault("paused_until", 0)
    state.setdefault("pause_reason", "")
    state.setdefault("last_upload_at", 0)
    state.setdefault("uploads", [])
    return state


def _yt_update(**fields):
    with _yt_lock:
        state = youtube_state()
        state.update(fields)
        state["uploads"] = [t for t in state.get("uploads", []) if _now() - t < 2 * 86400][-200:]
        tmp = str(YT_STATE_FILE) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(tmp, YT_STATE_FILE)
        return state


def youtube_sign_in_problem(platform="youtube"):
    """'' when the saved sign-in is believed to work, else the text to show."""
    return SIGN_IN_EXPIRED if youtube_state()["expired"].get(platform) else ""


def _mark_sign_in(platform, broken, reason=""):
    with _yt_lock:
        expired = dict(youtube_state()["expired"])
        if broken:
            if platform not in expired:
                logging.warning(f"[Autopilot] YouTube sign-in '{platform}' no longer works: {reason[:200]}")
            expired[platform] = {"at": _now(), "reason": reason[:200]}
        elif platform in expired:
            expired.pop(platform)
        else:
            return
        _yt_update(expired=expired)


def youtube_reconnected(platform="youtube"):
    """Called after a successful Google sign-in: forget the old problem and send the waiting videos."""
    _mark_sign_in(platform, False)
    _yt_update(paused_until=0, pause_reason="")
    for e in upload_backlog():
        if (e.get("upload_state") or "").startswith("waiting"):
            update_episode(e["id"], upload_state="waiting: in the upload queue")
    kick_uploads()


def _youtube_platform(channel_id=None):
    """The saved sign-in a channel uses: its own ('youtube:<id>') when it has one, else the main account."""
    from server.core.database import SessionLocal, OAuthToken
    with SessionLocal() as db:
        if channel_id:
            own = db.query(OAuthToken).filter(OAuthToken.platform == f"youtube:{channel_id}").first()
            if own and (own.refresh_token or own.access_token):
                return own.platform
        main = db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
        return "youtube" if main and (main.refresh_token or main.access_token) else ""


def youtube_credentials(channel_id=None):
    """Credentials for the autopilot channel's own YouTube account, else the studio's main account.
    None when no account is connected. Raises YouTubeAuthError when Google no longer accepts the sign-in."""
    from google.auth.exceptions import RefreshError
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from server.core.database import SessionLocal, OAuthToken
    config = load_config()
    client_id, client_secret = _client_ids(config)
    with SessionLocal() as db:
        token = None
        if channel_id:
            token = db.query(OAuthToken).filter(OAuthToken.platform == f"youtube:{channel_id}").first()
        token = token or db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
        if not token or not (token.refresh_token or token.access_token):
            return None
        platform = token.platform
        creds = Credentials(token=token.access_token, refresh_token=token.refresh_token,
                            token_uri="https://oauth2.googleapis.com/token", client_id=client_id,
                            client_secret=client_secret, expiry=token.expires_at)
        if not creds.valid:
            if not creds.refresh_token:
                _mark_sign_in(platform, True, "no refresh token saved")
                raise YouTubeAuthError(SIGN_IN_EXPIRED)
            try:
                creds.refresh(Request())
            except RefreshError as e:
                text = str(e)
                if any(w in text for w in ("invalid_grant", "invalid_client", "unauthorized_client", "deleted_client",
                                           "revoked", "disabled_client", "access_denied")):
                    _mark_sign_in(platform, True, text)
                    raise YouTubeAuthError(SIGN_IN_EXPIRED) from e
                raise RuntimeError("Google did not renew the YouTube sign-in just now. Please try again in a minute.") from e
            except Exception as e:  # no internet, Google down
                raise RuntimeError("Google could not be reached to renew the YouTube sign-in. Please try again in a "
                                   f"minute. ({str(e)[:120]})") from e
            token.access_token = creds.token
            token.expires_at = creds.expiry
            db.commit()
        _mark_sign_in(platform, False)
        return creds


def youtube_ready(channel_id=None):
    """(True, '') when an upload can be tried now, else (False, what the user should do)."""
    try:
        if not youtube_credentials(channel_id):
            return False, "YouTube is not connected. Open YouTube Autopilot and press 'Connect YouTube' first."
    except YouTubeAuthError as e:
        return False, str(e)
    except RuntimeError as e:
        return False, str(e)
    return True, ""


def _next_pacific_midnight():
    """Seconds until the YouTube API's day starts again (midnight in California), plus ten minutes."""
    try:
        from zoneinfo import ZoneInfo
        now = datetime.datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        now = datetime.datetime.utcnow() - datetime.timedelta(hours=8)
    tomorrow = (now + datetime.timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0)
    return max(900.0, (tomorrow - now).total_seconds())


def upload_problem(e):
    """What went wrong in an upload: (kind, text for the user, seconds to wait before trying again).
    kind: auth (sign in again) | limit (YouTube's daily upload limit of the channel) | quota (the Google app's
    daily allowance) | network | other."""
    text, reason, status = str(e), "", 0
    try:
        from googleapiclient.errors import HttpError
        if isinstance(e, HttpError):
            status = int(getattr(e.resp, "status", 0) or 0)
            details = json.loads(e.content.decode("utf-8", "ignore") or "{}").get("error") or {}
            reason = str(((details.get("errors") or [{}])[0] or {}).get("reason") or "")
            text = str(details.get("message") or text)
    except Exception:
        pass
    low = text.lower()
    if isinstance(e, YouTubeAuthError) or status == 401 or reason in ("authError", "invalidCredentials") \
            or "invalid_grant" in low or "expired or revoked" in low:
        return "auth", SIGN_IN_EXPIRED, 0
    if isinstance(e, YouTubeLimitError):
        return "limit", str(e), e.wait_seconds
    if reason == "uploadLimitExceeded" or "exceeded the number of videos" in low:
        return "limit", ("YouTube's upload limit for this channel is reached for now (YouTube allows a new channel only a "
                         "certain number of uploads in 24 hours). This video is uploaded automatically as soon as "
                         "YouTube allows it."), 3 * 3600
    if reason in ("quotaExceeded", "dailyLimitExceeded") or "quota" in low:
        return "quota", ("Today's upload allowance of your Google app is used up. This video is uploaded automatically "
                         "after it resets (midnight California time)."), _next_pacific_midnight()
    if reason in ("rateLimitExceeded", "userRateLimitExceeded"):
        return "network", "YouTube asked to slow down. The upload is tried again in a few minutes.", 600
    if reason == "youtubeSignupRequired":
        return "other", "This Google account has no YouTube channel yet. Create the channel on youtube.com first.", 0
    if status >= 500 or isinstance(e, (ConnectionError, TimeoutError, OSError)) or any(
            w in low for w in ("timed out", "timeout", "connection", "unable to find the server", "temporarily", "broken pipe")):
        return "network", "YouTube could not be reached. The upload is tried again in a few minutes.", 600
    return "other", text[:300], 0


def youtube_upload(channel, video_path, seo, thumbnail_path, made_for_kids, privacy, log):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds = youtube_credentials(channel.get("account_channel") or channel["id"])
    if not creds:
        raise YouTubeAuthError("YouTube is not connected. Open YouTube Autopilot and press 'Connect YouTube' first.")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    description = (seo.get("description") or "").strip()
    if seo.get("hashtags"):
        description += "\n\n" + " ".join(seo["hashtags"])
    body = {
        "snippet": {"title": seo["title"][:100], "description": description[:4900], "tags": seo.get("tags") or [],
                    "categoryId": FORMATS.get(channel["format"], {}).get("category", "27")},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(made_for_kids),
                   "embeddable": True},
    }
    lang = {"english": "en", "hindi": "hi", "urdu": "ur", "spanish": "es", "french": "fr", "german": "de",
            "arabic": "ar", "portuguese": "pt"}.get(channel.get("language", "").lower())
    if lang:
        body["snippet"]["defaultLanguage"] = lang
        body["snippet"]["defaultAudioLanguage"] = lang
    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log(f"Uploading... {int(status.progress() * 100)}%")
    vid = response.get("id")
    if not vid:
        raise RuntimeError("YouTube did not return a video id.")
    if thumbnail_path and os.path.exists(thumbnail_path):
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumbnail_path, mimetype="image/jpeg")).execute()
        except Exception as e:  # custom thumbnails need a phone-verified channel
            log(f"Thumbnail not set (YouTube needs a verified channel for custom thumbnails): {str(e)[:150]}")
    return vid


# --------------------------------------------------------------------------- episode runner
def ensure_bible(config, ch, log=logging.info):
    if ch.get("bible"):
        return ch["bible"]
    log("🧭 Channel Strategist is planning the channel...")
    bible = ChannelStrategist.run(config, ch)
    update_channel(ch["id"], bible=bible, name=ch.get("name") or bible.get("channel_name", ""))
    ch["bible"] = bible
    return bible


def ensure_cast(config, ch, bible, kids, log=logging.info):
    """The channel's own cartoon characters: chosen once, then the same in every episode."""
    cast = ch.get("cast")
    if isinstance(cast, list) and len(cast) >= 2 and all(isinstance(c, dict) and c.get("name") and c.get("kind") for c in cast):
        return cast
    from server.core import animation_writer as aw
    log("🧸 Casting Director is choosing the channel's cartoon characters...")
    cast = aw.cast_for_channel(config, ch, bible, kids)
    update_channel(ch["id"], cast=cast)
    ch["cast"] = cast
    log("🧸 Cast: " + "; ".join(f'{c["name"]} ({c["look"]})' for c in cast))
    return cast


def _animated_script(config, ch, bible, topic, research, fmt, length, kids, rich, log):
    """The video written as cartoon scenes. Returns (storyboard, spoken text), or (None, "") when the writers failed
    twice; the caller then falls back to one narrator, which the cartoon studio shows as a talking presenter."""
    from server.core import animation_writer as aw, storyboard
    words, aspect = length["words"], length["aspect"]
    story, movie = bool(fmt.get("story")), bool(fmt.get("movie"))
    for attempt in (1, 2):
        try:
            if story:
                log("🎥 Movie Writer is inventing the story and writing the screenplay..." if movie else
                    "🎞️ Animation Writer is writing the story as cartoon scenes...", "Writing screenplay" if movie else "Writing script", 0.12)
                board, _ = aw.write_story(config, ch, bible, topic, words, kids, aspect, movie=movie, log=log)
                cast = board["characters"]
            else:
                cast = ensure_cast(config, ch, bible, kids, log)
                log("🎞️ Animation Writer is writing the scenes and the characters' lines...", "Writing script", 0.12)
                board = aw.write_episode(config, ch, bible, topic, research, words, cast, kids, aspect,
                                         song=ch["format"] == "Kids Song / Nursery Rhyme")
            long = aw.too_long(board, words)
            if rich or long:
                log(f"🩺 Script Doctor is tightening the script ({board.get('spoken_words')} words, wanted about {words})..." if long else
                    "🩺 Script Doctor is improving the hook, the jokes and the facts (free tokens to spare today)...",
                    "Polishing script", 0.17)
                board, issues = aw.polish(config, board, cast, words, kids, "short film" if movie else "video")
                if issues:
                    log("Script Doctor fixed: " + "; ".join(issues)[:300])
            log(f"🎞️ {len(board['scenes'])} scenes, {len(storyboard.flat_lines(board))} lines, about "
                f"{board.get('estimated_seconds', 0)} seconds. Voices: {', '.join(board.get('speakers') or [])}.")
            return board, storyboard.spoken_script(board, labels=False)
        except Exception as e:  # noqa: BLE001 - a bad AI answer must not stop the day's plan
            log(f"⚠️ The animated script did not work on try {attempt} ({str(e)[:160]}).")
    return None, ""


def _plan_from_topic(config, ch, ep, plan, topic_override, log, look="pictures", rich=False):
    """Daily channel: the agent team picks a topic and writes the script.
    look '3d' / '2d': written as cartoon scenes with characters; 'pictures': one narrator over pictures."""
    bible = ensure_bible(config, ch, lambda m: log(m, "Planning channel", 0.04))
    fmt = FORMATS[ch["format"]]
    length = LENGTHS[ch["length"]]
    kids = bool(bible.get("made_for_kids")) or fmt["kids"]
    animated = look in ANIMATED
    log("🔭 Topic Scout is choosing the next topic...", "Choosing topic", 0.06)
    topic = TopicScout.run(config, ch, bible, required=topic_override)
    update_episode(ep["id"], topic=topic["topic"])
    log(f"Topic: {topic['topic']}")

    research = {}
    if plan == "full" and not fmt.get("story"):
        log("📚 Researcher is collecting facts...", "Research", 0.09)
        try:
            research = Researcher.run(config, ch, topic)
        except Exception as e:
            log(f"Research skipped ({str(e)[:120]})")

    board, script = (None, "")
    if animated:
        board, script = _animated_script(config, ch, bible, topic, research, fmt, length, kids, rich and plan == "full", log)
        if not board:
            log("The video is made with one narrator instead; the cartoon studio shows a talking presenter.")
    if not board:
        log("✍️ Script Writer is writing...", "Writing script", 0.12)
        script = ScriptWriter.run(config, ch, bible, topic, research)
        if len(script.split()) < 40:
            raise RuntimeError("The script came back too short.")
        if plan == "full":
            log("🧐 Script Editor is checking facts and flow...", "Editing script", 0.16)
            try:
                script, review = ScriptEditor.run(config, ch, bible, topic, script)
                if isinstance(review, dict) and review.get("issues"):
                    log("Editor fixed: " + "; ".join(str(i) for i in review["issues"][:4])[:300])
            except Exception as e:
                log(f"Editing skipped ({str(e)[:120]})")

    log("🏷️ SEO Writer is preparing title and tags...", "SEO", 0.19)
    film = (board or {}).get("title") if fmt.get("story") else ""
    seo = SEOWriter.run(config, ch, bible, {**topic, "topic": f'"{film}", an original animated short film' if film else topic["topic"]},
                        script)
    if film and fmt.get("movie"):
        seo["title"] = f"{film} | Animated Short Film"[:100]
        seo["thumbnail_text"] = film[:40]
    # Only the look goes to the pictures. The channel's mascot is NOT added: a narrated explainer has no
    # storyboard, and a mascot in every picture request made the picture AI draw faces instead of the topic.
    style = bible.get("visual_style") or fmt["style"]
    return {"topic": (film or topic["topic"]) if fmt.get("story") else topic["topic"], "script": script, "seo": seo,
            "board": board, "format": ch["format"],
            "aspect": length["aspect"], "seconds_per_picture": length["seconds_per_picture"], "style": style,
            "made_for_kids": kids, "script_length": ch["length"] if ch["length"] != MOVIE_LENGTH else "Long (~6 min)",
            "brief": (f"Channel: {bible.get('channel_name')}. Audience: {bible.get('audience')}. "
                      f"Topic: {topic['topic']}. {topic.get('angle', '')}"),
            "compact_captions": animated or not fmt.get("cards", True), "remember_topic": True,
            "remembered": topic["topic"], "end_sign": "The End" if (board and fmt.get("movie")) else ""}


def _plan_from_script(config, ch, ep, source, log):
    """Your own script or video prompt: only the lines are spoken, the directions steer the pictures."""
    from server.core import storyboard
    opts = source.get("options") or {}
    log("🎬 Script Director is reading your script...", "Reading script", 0.06)
    board = storyboard.prepare(config, source.get("text") or "", language=ch["language"])
    directed = board.get("mode") == "directed" and bool(board.get("scenes"))
    if directed:
        script = storyboard.spoken_script(board, labels=False)
        log("🎬 Script Director: " + storyboard.summary(board)
            + (" The AI writer wrote the lines from your instructions." if board.get("written_by_ai") else ""))
    else:
        board, script = None, clean_script(source.get("text") or "")
        log("🎬 Script Director: plain narration, every sentence is spoken.")
    if len(script.split()) < 8:
        raise RuntimeError("No words to speak were found in this script. Add the lines, e.g.  Narrator: \"Hello...\"")
    info = board or {}
    title = (opts.get("title") or source.get("title") or info.get("title") or " ".join(script.split()[:8])).strip()[:100]
    story = bool(info.get("characters")) or len(info.get("speakers") or []) > 1
    fmt_name = opts.get("format") if opts.get("format") in FORMATS else (
        "Story / Fable" if story else "Kids Learning" if info.get("kids") else "Infographic Explainer")
    fmt = FORMATS[fmt_name]
    aspect = opts.get("aspect") if opts.get("aspect") in ASPECTS else (
        info.get("aspect") if info.get("aspect") in ASPECTS else "16:9")
    kids = bool(info.get("kids")) or fmt["kids"]
    seconds = int(info.get("estimated_seconds") or len(script.split()) / 2.4)
    as_short = aspect == "9:16" and seconds <= 175
    bible = {"channel_name": ch.get("name") or "My videos", "audience": info.get("audience") or "",
             "title_formula": "", "made_for_kids": kids}
    log("🏷️ SEO Writer is preparing title and tags...", "SEO", 0.15)
    seo_ch = {**ch, "length": "Short (YouTube Short, ~45 s)" if as_short else "Medium (~3 min)"}
    try:
        seo = SEOWriter.run(config, seo_ch, bible, {"topic": title, "hook": ""}, script)
    except Exception as e:
        log(f"SEO text skipped ({str(e)[:120]})")
        seo = {"title": title, "description": "", "tags": [], "hashtags": [], "thumbnail_text": " ".join(title.split()[:4])}
    if opts.get("title") or source.get("title") or info.get("title"):
        seo["title"] = title  # your own title is kept
    has_cards = any(sc.get("onscreen") or sc.get("points") for sc in info.get("scenes") or [])
    return {"topic": title, "script": script, "seo": seo, "board": board, "format": fmt_name, "aspect": aspect,
            "seconds_per_picture": 4 if aspect == "9:16" else 6, "style": info.get("style") or fmt["style"],
            "made_for_kids": kids, "script_length": "Medium (~3 min)",
            "brief": f"{title}. Audience: {info.get('audience') or 'general'}.",
            "compact_captions": not has_cards, "remember_topic": False,
            "custom_script": None if directed else script,
            "speech_rate": "-10%" if kids else "+0%"}


def _plan_from_blog(config, ch, ep, source, log):
    """A blog post: the AI teacher explains it scene by scene with key points on screen."""
    from server.core import blog_video, storyboard
    opts = source.get("options") or {}
    log("📰 Blog Reader is reading the post...", "Reading blog", 0.05)
    article = source.get("article") or blog_video.read_article(source.get("url") or "", source.get("text") or "",
                                                               source.get("title") or "")
    log(f"Read \"{article['title']}\": {article['words']:,} words in {len(article['sections'])} section(s).")
    update_episode(ep["id"], topic=article["title"][:200])
    if opts.get("use_images", True) and any(s.get("images") for s in article["sections"]):
        try:
            saved = blog_video.download_images(article, str(SOURCES_DIR / f"{ep['id']}_images"))
            if saved:
                log(f"🖼️ {saved} picture(s) from the post will be shown in the video.")
        except Exception as e:
            log(f"Pictures of the post skipped ({str(e)[:120]})")
    length_name = opts.get("length") if opts.get("length") in LENGTHS else blog_video.auto_length(article)
    length = LENGTHS[length_name]
    aspect = opts.get("aspect") if opts.get("aspect") in ASPECTS else length["aspect"]
    log(f"✍️ Blog Explainer is writing the video script ({length_name})...", "Writing script", 0.10)
    board, seo = blog_video.plan_video(config, article, target_words=length["words"], language=ch["language"])
    script = storyboard.spoken_script(board, labels=False)
    if len(script.split()) < 30:
        raise RuntimeError("The video script for this post came back too short. Please try again.")
    if board.get("unverified_numbers"):
        log("⚠️ Numbers in the script that I could not find in the post (please check them): "
            + ", ".join(board["unverified_numbers"]))
    if opts.get("title"):
        seo["title"] = board["title"] = str(opts["title"])[:100]
    fmt_name = opts.get("format") if opts.get("format") in FORMATS else "Infographic Explainer"
    fmt = FORMATS[fmt_name]
    if length_name.startswith("Short") and "#shorts" not in [h.lower() for h in seo["hashtags"]]:
        seo["hashtags"] = ["#Shorts"] + seo["hashtags"][:4]
    seo["hashtags"] = ["#" + str(h).lstrip("#").replace(" ", "") for h in seo["hashtags"]]
    return {"topic": article["title"], "script": script, "seo": seo, "board": board, "format": fmt_name,
            "aspect": aspect, "seconds_per_picture": 4 if aspect == "9:16" else length["seconds_per_picture"],
            "style": fmt["style"], "made_for_kids": fmt["kids"], "script_length": length_name,
            "brief": f"Explainer video of the blog post \"{article['title']}\". {article.get('description', '')}"[:600],
            "compact_captions": False, "remember_topic": False, "speech_rate": "+0%"}


def _spoken_text(out_dir, fallback):
    """The words that should be heard in the video (without speaker names)."""
    try:
        from server.core import storyboard
        with open(os.path.join(out_dir, "storyboard.json"), encoding="utf-8") as f:
            board = json.load(f)
        text = storyboard.spoken_script(board, labels=False)
        if text.strip():
            return text
    except (OSError, ValueError, KeyError):
        pass
    try:
        with open(os.path.join(out_dir, "podcast_script.txt"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return fallback


def _read_seo(ep):
    path = os.path.join(os.path.dirname(ep.get("video_path") or ""), "seo_metadata.json")
    try:
        with open(path, encoding="utf-8") as f:
            seo = json.load(f)
    except (OSError, ValueError):
        seo = {}
    seo.setdefault("title", ep.get("title") or ep.get("topic") or "Video")
    return seo


def make_short(eid, log=None):
    """Build the vertical Short of a finished episode (if it is not one already). Returns its path."""
    from server.core import shorts
    ep = get_episode(eid)
    if not ep or not ep.get("video_path") or not os.path.exists(ep["video_path"]):
        raise RuntimeError("This video file no longer exists.")
    log = log or (lambda m: update_episode(eid, log=m))
    if shorts.is_short(ep["video_path"]):
        update_episode(eid, short_path=ep["video_path"])
        return ep["video_path"]
    ch = get_channel(ep["channel_id"]) or {}
    path = shorts.build_short(os.path.dirname(ep["video_path"]), ep.get("title") or ep.get("topic") or "",
                              captions=bool(ch.get("captions", True)), log=log)
    update_episode(eid, short_path=path, log="📱 Short ready (vertical, under one minute).")
    return path


def publish_episode(eid, what="video", log=None):
    """Upload the finished video and/or its Short to YouTube. what: video | short | both."""
    from server.core import shorts
    ep = get_episode(eid)
    if not ep or not ep.get("video_path") or not os.path.exists(ep["video_path"]):
        raise RuntimeError("This video file no longer exists.")
    ch = get_channel(ep["channel_id"])
    if not ch:
        raise RuntimeError("The channel of this video was deleted.")
    options = (load_source(eid) or {}).get("options") or {}
    ch = {**ch, **{k: v for k, v in options.items() if k in ("upload", "account_channel", "format") and v}}
    log = log or (lambda m: update_episode(eid, log=m))
    seo = _read_seo(ep)
    if seo.get("format") in FORMATS:
        ch["format"] = seo["format"]          # the look decides the YouTube category
    kids = bool(seo.get("made_for_kids", (ch.get("bible") or {}).get("made_for_kids") or FORMATS[ch["format"]]["kids"]))
    privacy = ch.get("upload") if ch.get("upload") in ("private", "unlisted", "public") else "private"
    video = ep["video_path"]
    video_is_short = shorts.is_short(video)
    links = {}
    if what in ("video", "both") and not ep.get("youtube_id"):
        log(f"🚀 Publisher: uploading {'the Short' if video_is_short else 'the video'} to YouTube as {privacy}...")
        vid = youtube_upload(ch, video, shorts.short_seo(seo) if video_is_short else seo,
                             "" if video_is_short else ep.get("thumbnail_path"), kids, privacy, log)
        url = f"https://www.youtube.com/{'shorts/' if video_is_short else 'watch?v='}{vid}"
        fields = {"youtube_id": vid, "youtube_url": url}
        if video_is_short:
            fields.update(short_path=video, short_youtube_id=vid, short_youtube_url=url)
        ep = update_episode(eid, log=f"Uploaded: {url}", **fields)
        _note_upload()
        links["video"] = url
    if what in ("short", "both") and not ep.get("short_youtube_id"):
        short = ep.get("short_path") if ep.get("short_path") and os.path.exists(ep["short_path"]) else make_short(eid, log)
        if short == video and ep.get("youtube_id"):
            update_episode(eid, short_youtube_id=ep["youtube_id"], short_youtube_url=ep["youtube_url"])
        else:
            log(f"🚀 Publisher: uploading the Short to YouTube as {privacy}...")
            sid = youtube_upload(ch, short, shorts.short_seo(seo, ep.get("youtube_url") or ""), "", kids, privacy, log)
            url = f"https://www.youtube.com/shorts/{sid}"
            fields = {"short_youtube_id": sid, "short_youtube_url": url}
            if short == video:
                fields.update(youtube_id=sid, youtube_url=url)
            update_episode(eid, log=f"Short uploaded: {url}", **fields)
            _note_upload()
            links["short"] = url
    return links


# --------------------------------------------------------------------------- upload queue
# Uploads never run inside the video maker. A finished video that should go to YouTube is marked
# (upload_wanted) and one uploader sends the waiting videos one after another. When YouTube says no for a
# reason that passes (its daily upload limit, the app's daily allowance, no connection, sign-in expired),
# the video simply stays in the queue and is sent later, without anyone pressing a button.
_background = {}
_uploader = {"thread": None}
UPLOAD_GAP_MINUTES = 20        # pause between two automatic uploads (uploads you start by hand skip it)
UPLOAD_TRIES = 3               # for errors that are not about limits or sign-in


def _note_upload():
    state = youtube_state()
    _yt_update(last_upload_at=_now(), uploads=[*state.get("uploads", []), _now()])


def uploads_today():
    start = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    return sum(1 for t in youtube_state().get("uploads", []) if t >= start)


def upload_backlog():
    """Finished videos waiting to go to YouTube: uploads started by hand first, then the film, then oldest first."""
    waiting = [e for e in list_episodes(limit=600) if e.get("upload_wanted") and e.get("status") == "done"
               and e.get("video_path") and os.path.exists(e["video_path"])]
    return sorted(waiting, key=lambda e: (0 if e.get("upload_by") == "manual" else 1, 0 if e.get("is_movie") else 1,
                                          e.get("created_at") or 0))


def want_upload(eid, what="video", by="auto"):
    """Put a finished video in the upload queue. what: video | short | both."""
    ep = get_episode(eid)
    if not ep:
        raise RuntimeError("This video no longer exists.")
    have = ep.get("upload_wanted") or ""
    if have and have != what:
        what = "both"
    update_episode(eid, upload_wanted=what, upload_by="manual" if by == "manual" or ep.get("upload_by") == "manual" else "auto",
                   upload_tries=0, upload_retry_at=0,
                   upload_state="working: Uploading to YouTube..." if by == "manual" else "waiting: in the upload queue")
    kick_uploads()


def _next_upload(config=None):
    """The video to upload now, or None (nothing waiting, paused, sign-in expired, or too soon after the last one)."""
    config = config or load_config()
    enabled = bool(config.get("AUTOPILOT_ENABLED", True))
    state = youtube_state()
    now = _now()
    gap = float(config.get("AUTOPILOT_UPLOAD_GAP_MINUTES") or UPLOAD_GAP_MINUTES) * 60
    for e in upload_backlog():
        manual = e.get("upload_by") == "manual"
        if not manual and not enabled:
            continue
        if now < float(e.get("upload_retry_at") or 0):
            continue
        ch = get_channel(e["channel_id"]) or {}
        options = (load_source(e["id"]) or {}).get("options") or {}
        platform = _youtube_platform(options.get("account_channel") or ch.get("id")) or "youtube"
        if state["expired"].get(platform):
            if not (e.get("upload_state") or "").startswith("waiting: The YouTube sign-in"):
                update_episode(e["id"], upload_state="waiting: " + SIGN_IN_EXPIRED)
            continue
        if now < float(state.get("paused_until") or 0):
            if manual and (e.get("upload_state") or "").startswith("working"):
                update_episode(e["id"], upload_state="waiting: " + (state.get("pause_reason") or "YouTube asked to wait."))
            continue
        if not manual and now - float(state.get("last_upload_at") or 0) < gap:
            continue
        return e
    return None


def _upload_one(ep):
    eid, what = ep["id"], ep.get("upload_wanted") or "video"
    update_episode(eid, upload_state="working: Uploading to YouTube...")
    try:
        publish_episode(eid, what)
        update_episode(eid, upload_wanted="", upload_state="", upload_tries=0, upload_retry_at=0)
        return True
    except Exception as e:  # noqa: BLE001 - every failure is sorted into "try later" or "give up"
        kind, text, wait = upload_problem(e)
        logging.warning(f"[Autopilot] upload of {eid} did not work ({kind}): {str(e)[:300]}")
        if kind == "auth":
            ch = get_channel(ep["channel_id"]) or {}
            _mark_sign_in(_youtube_platform(ch.get("id")) or "youtube", True, str(e))
            update_episode(eid, upload_state="waiting: " + text, log="⏸️ " + text)
        elif kind in ("limit", "quota", "network"):
            _yt_update(paused_until=_now() + wait, pause_reason=text)
            update_episode(eid, upload_state="waiting: " + text, log="⏸️ " + text)
        else:
            tries = int(ep.get("upload_tries") or 0) + 1
            if tries >= UPLOAD_TRIES:
                update_episode(eid, upload_wanted="", upload_tries=tries, upload_state="failed: " + text,
                               log=f"❌ Upload did not work after {tries} tries: {text}")
            else:
                update_episode(eid, upload_tries=tries, upload_retry_at=_now() + 600 * tries,
                               upload_state=f"waiting: upload try {tries} did not work ({text[:160]}); trying again soon",
                               log=f"⚠️ Upload try {tries} did not work: {text}")
        return False


def _uploader_loop():
    while True:
        ep = _next_upload()
        if not ep:
            return
        _upload_one(ep)


def kick_uploads():
    """Start the uploader when videos are waiting and it is not already running."""
    with _store_lock:
        running = _uploader.get("thread")
        if running and running.is_alive():
            return
        if not any(e.get("upload_wanted") for e in list_episodes(limit=600)):
            return
        thread = threading.Thread(target=_uploader_loop, daemon=True, name="autopilot-uploader")
        _uploader["thread"] = thread
        thread.start()


def start_background(eid, action, what="video"):
    """Run a slow step in the background; the page shows its progress.
    action 'short' makes the Short of a video; 'upload' puts the video (or its Short) in the upload queue."""
    if action != "short":
        ep = get_episode(eid) or {}
        if (ep.get("upload_state") or "").startswith("working"):
            raise RuntimeError("This video is already being uploaded or prepared. Please wait.")
        want_upload(eid, what, by="manual")
        return
    with _store_lock:
        running = _background.get(eid)
        if running and running.is_alive():
            raise RuntimeError("This video is already being uploaded or prepared. Please wait.")

        def work():
            try:
                make_short(eid)
                update_episode(eid, upload_state="")
            except Exception as e:
                logging.exception("[Autopilot] background step failed")
                update_episode(eid, upload_state="failed: " + str(e)[:300], log=f"❌ {str(e)[:300]}")

        update_episode(eid, upload_state="working: Making the Short...")
        thread = threading.Thread(target=work, daemon=True, name=f"autopilot-{action}-{eid}")
        _background[eid] = thread
        thread.start()


def _watch_production(eid, job_id, stop, report=None):
    """While the video is produced (10-25 minutes), show on the page what is happening right now.
    report(stage): where to show it; by default it is written to the Autopilot episode."""
    import glob
    folder = None
    while not stop.wait(15):
        try:
            if folder is None:
                for marker in glob.glob(os.path.join("workspace", "*", ".job_id")):
                    with open(marker, "r", encoding="utf-8") as f:
                        if f.read().strip() == job_id:
                            folder = os.path.dirname(marker)
                            break
            if not folder:
                continue
            pictures = len(glob.glob(os.path.join(folder, "visuals", "illustration_*.png")))
            clips = len(glob.glob(os.path.join(folder, "visuals", "part_*.mp4")))
            drawn = len(glob.glob(os.path.join(folder, "visuals", "seg_*.mp4")))
            if os.path.exists(os.path.join(folder, "final_podcast_video_raw.mp4")):
                stage = "Adding the captions"
            elif os.path.exists(os.path.join(folder, "background.mp4")):
                stage = "Joining voice, music and pictures"
            elif drawn:
                stage = f"Drawing the animation ({drawn * 2.4:.0f} seconds of video ready)"
            elif os.path.exists(os.path.join(folder, "visuals", "cartoon_show.json")):
                stage = "Building the characters and places"
            elif glob.glob(os.path.join(folder, "*.part.mp4")):
                stage = "Animating the scenes"
            elif clips:
                stage = f"Animating the pictures ({clips} of {max(clips, pictures)})"
            elif pictures:
                stage = f"Finding and checking the pictures ({pictures} ready)"
            elif os.path.exists(os.path.join(folder, "podcast.wav")):
                stage = "Voice is ready, planning the pictures"
            else:
                stage = "Recording the voice"
            if not stop.is_set():
                if report:
                    report(stage)
                else:
                    update_episode(eid, stage=stage)
        except Exception:
            logging.debug("[Autopilot] progress watcher skipped a round", exc_info=True)


def run_episode(job_id, channel_id, topic_override=""):
    """Runs inside the studio job queue. One episode = one finished (and maybe uploaded) video."""
    from server.core.queue import update_job, get_job
    ep = next((e for e in list_episodes(channel_id, 50, include_deleted=True) if e["job_id"] == job_id), None)
    if not ep:
        ep = _new_episode(channel_id, job_id, "manual")
    eid = ep["id"]

    def log(msg, stage=None, progress=None):
        logging.info(f"[Autopilot] {msg}")
        update_episode(eid, log=msg, **({"stage": stage} if stage else {}))
        if stage or progress is not None:
            update_job(job_id, step=stage or None, progress=progress)

    config = load_config()
    ch = get_channel(channel_id)
    if not ch:
        raise RuntimeError("This autopilot channel was deleted.")
    source = load_source(eid)
    kind = (source or {}).get("kind") or "topic"
    if source:  # a single video brings its own choices (look, language, voice, upload...)
        ch = {**ch, **{k: v for k, v in (source.get("options") or {}).items()
                       if k in ("language", "voice", "upload", "also_short", "captions", "music", "account_channel", "visuals")
                       and v not in (None, "")}}
    free_ai.start_meter()
    before = free_ai.budget_status(config)["used_today"]
    day = datetime.date.today()
    update_episode(eid, status="running", started_at=_now(), source=kind)
    try:
        plan, budget = BudgetKeeper.plan(config)
        log(f"💰 Budget Keeper: {budget['remaining']:,} free tokens left today, about "
            f"{budget['tokens_per_video']:,} per video -> plan '{plan}'.", "Budget check", 0.02)
        if plan == "wait" and ep.get("trigger") != "manual":
            raise RuntimeError("Not enough free tokens left today; the next video will be made tomorrow.")
        if plan == "wait":
            plan = "lean"
        update_episode(eid, plan=plan)

        if kind == "script":
            made = _plan_from_script(config, ch, ep, source, log)
        elif kind == "blog":
            made = _plan_from_blog(config, ch, ep, source, log)
        else:
            # a daily channel: real animation unless the channel asks for pictures (3D and 2D take turns)
            wanted = look_for_channel(ch, len(ch.get("topics_done") or []))
            left = plan_progress(config)["left"]
            made = _plan_from_topic(config, ch, ep, plan, topic_override, log, look=wanted,
                                    rich=BudgetKeeper.rich(config, left))
            made["look"] = wanted
        seo, script, board = made["seo"], made["script"], made["board"]
        ch = {**ch, "format": made["format"]}
        update_episode(eid, title=seo["title"], topic=made["topic"][:200], is_movie=bool(FORMATS[made["format"]].get("movie")))

        # ---- produce with the studio pipeline
        from server.routers.generation import GenerationRequest, run_pipeline_task
        fmt = FORMATS[made["format"]]
        aspect = made["aspect"]
        music = fmt["music"] if ch.get("music", True) else ""
        look = VISUALS[made["look"]] if made.get("look") in VISUALS else pick_visuals(ch.get("visuals") or "", board)
        cartoon = look_key(look) in ANIMATED
        update_episode(eid, visuals=look_key(look))
        req = GenerationRequest(
            topic=seo["title"][:80], description=made["brief"],
            custom_script=made.get("custom_script") or script, start_point="Deep Research",
            content_style=("Kids Story" if made["made_for_kids"] else {"Product Explainer": "Product Ad", "Story / Fable": "Story"}
                           .get(made["format"], "Documentary")), style="Illustrated",
            voice=ch.get("voice") or fmt["voice"], aspect_ratio=aspect, bg_mode=look,
            bg_music=bool(music), music_track=music, music_volume=-20 if made["format"] != "Kids Song / Nursery Rhyme" else -14,
            auto_captions=bool(ch.get("captions", True)), generate_seo=False, generate_thumbnail=False,
            generate_timestamps=False, audio_engine="Edge TTS (Free)", illustration_style=made["style"],
            seconds_per_picture=made["seconds_per_picture"], script_length=made["script_length"],
            info_cards=bool(ch.get("info_cards", fmt.get("cards", True))), palette=ch.get("palette") or fmt.get("palette", ""),
            kids_safe=bool(made["made_for_kids"]),
            speech_rate=ch.get("speech_rate") or made.get("speech_rate") or ("-15%" if fmt["kids"] else "+0%"),
            storyboard=board, compact_captions=bool(made.get("compact_captions")), end_sign=made.get("end_sign") or "")
        log(f"🎬 Producer: voices, {look_key(look).upper()} animation, music and captions..." if cartoon else
            "🎬 Producer: voice, illustrations, music and captions...", "Producing video", 0.22)
        watching = threading.Event()
        threading.Thread(target=_watch_production, args=(eid, job_id, watching), daemon=True).start()
        try:
            run_pipeline_task(job_id, req)
        finally:
            watching.set()
        job = get_job(job_id) or {}
        video = job.get("result")
        if job.get("status") != "completed" or not video or not os.path.exists(video):
            raise RuntimeError(job.get("error") or "The video was not produced.")
        out_dir = os.path.dirname(video)
        with open(os.path.join(out_dir, "seo_metadata.json"), "w", encoding="utf-8") as f:
            json.dump({"title": seo["title"], "description": seo.get("description", ""), "tags": seo.get("tags", []),
                       "hashtags": seo.get("hashtags", []), "made_for_kids": bool(made["made_for_kids"]),
                       "format": made["format"]},
                      f, indent=2, ensure_ascii=False)
        update_episode(eid, video_path=video)
        log("🎬 Video finished.", "Video ready", 0.90)

        thumb = ""
        try:
            thumb = ThumbnailArtist.run(out_dir, seo.get("thumbnail_text") or "", aspect)
            update_episode(eid, thumbnail_path=thumb)
            log("🖼️ Thumbnail ready.", "Thumbnail", 0.92)
        except Exception as e:
            log(f"Thumbnail skipped ({str(e)[:120]})")

        log("🔍 Quality Inspector is checking the video...", "Quality check", 0.93)
        from server.core.video_qa import inspect_video
        qa = inspect_video(video, _spoken_text(out_dir, script), aspect, bool(ch.get("captions", True)))
        update_episode(eid, quality=qa)
        facts = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in qa["facts"].items())
        log(f"🔍 Quality score {qa['score']}/100 ({facts})")
        for w in qa["warnings"]:
            log(f"⚠️ {w}")
        for c in qa["critical"]:
            log(f"❌ {c}")

        from server.core import shorts
        want_short = bool(ch.get("also_short")) and not shorts.is_short(video)
        if shorts.is_short(video):
            update_episode(eid, short_path=video)
        elif want_short:
            try:
                log("📱 Making a vertical YouTube Short from this video...", "Making Short", 0.95)
                make_short(eid, lambda m: update_episode(eid, log=m))
            except Exception as e:
                log(f"Short skipped ({str(e)[:200]})")

        upload = ch.get("upload", "private")
        if upload != "off" and not qa["ok"]:
            log("🚫 Not uploaded: the Quality Inspector found a serious problem. Check the video, then use 'Upload now'.")
            upload = "off"
        elif upload != "off":
            want_upload(eid, "both" if want_short else "video", by="auto")
            problem = youtube_sign_in_problem(_youtube_platform(ch.get("account_channel") or ch.get("id")) or "youtube")
            log("⏸️ " + problem if problem else
                f"🚀 Publisher: the video is in the upload queue and goes to YouTube as {upload}.")
        else:
            log("Upload is off for this video; it is saved in All Videos. You can upload it later with one click.")

        if made.get("remember_topic"):
            with _store_lock:
                data = _load()
                for c in data["channels"]:
                    if c["id"] == channel_id:
                        c.setdefault("topics_done", []).append(made.get("remembered") or made["topic"])
                        c["topics_done"] = c["topics_done"][-300:]
                        c["last_video_at"] = _now()
                _save(data)
        status = "done"
        update_job(job_id, status="completed", step="Done" + (", waiting for upload" if upload != "off" else ""), progress=1.0)
        return status
    except Exception as e:
        update_episode(eid, status="failed", error=str(e)[:500], log=f"❌ {str(e)[:300]}", stage="Failed")
        raise
    finally:
        used_now = free_ai.budget_status(load_config())["used_today"]
        tokens = (used_now - before) if datetime.date.today() == day else free_ai.read_meter()
        current = get_episode(eid) or {}
        update_episode(eid, tokens_used=max(0, tokens), finished_at=_now(),
                       **({"status": "done", "stage": "Done"} if current.get("status") == "running" else {}))


# --------------------------------------------------------------------------- scheduler
def _day_start():
    return datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()


def _episodes_today(channel_id):
    start = _day_start()
    return [e for e in list_episodes(channel_id, 100, include_deleted=True)
            if e["created_at"] >= start and e["status"] != "failed"]


# ---- the daily plan: N videos + M short films every day, then more while free tokens are left
def daily_plan(config):
    def number(key, low, high):
        try:
            return max(low, min(high, int(config.get(key) or 0)))
        except (TypeError, ValueError):
            return low
    return {"videos": number("AUTOPILOT_DAILY_VIDEOS", 0, 40), "movies": number("AUTOPILOT_DAILY_MOVIES", 0, 3),
            "use_all": bool(config.get("AUTOPILOT_USE_ALL_TOKENS", True)),
            "max": number("AUTOPILOT_MAX_VIDEOS_PER_DAY", 0, 60) or 24}


def is_plan_channel(ch):
    """Channels the daily plan makes videos for (not the holders of single script / blog videos)."""
    return bool(ch.get("active")) and not isinstance(ch.get("one_off"), str) and ch.get("format") in FORMATS \
        and float(ch.get("videos_per_day") or 0) > 0


def is_movie_channel(ch):
    return bool(FORMATS.get(ch.get("format"), {}).get("movie"))


_plan_note = {"text": "", "at": 0.0}


def _note(text):
    if _plan_note["text"] != text:
        logging.info(f"[Autopilot] {text}")
    _plan_note.update(text=text, at=_now())


def plan_progress(config=None):
    """Today's work against the daily plan (shown on the Autopilot page)."""
    config = config or load_config()
    plan = daily_plan(config)
    channels = [c for c in list_channels() if is_plan_channel(c)]
    movie_ids = {c["id"] for c in channels if is_movie_channel(c)}
    regular_ids = {c["id"] for c in channels} - movie_ids
    start = _day_start()
    today = [e for e in list_episodes(limit=600, include_deleted=True)
             if e["created_at"] >= start and e["channel_id"] in (movie_ids | regular_ids)]
    ok = [e for e in today if e["status"] != "failed"]
    auto = [e for e in ok if e.get("trigger") != "manual"]        # videos started by hand come on top of the plan
    videos = [e for e in auto if e["channel_id"] in regular_ids]
    movies = [e for e in auto if e["channel_id"] in movie_ids]
    return {"plan": plan, "active": plan["videos"] > 0 or plan["movies"] > 0, "manual": len(ok) - len(auto),
            "videos_made": len(videos), "videos_done": sum(1 for e in videos if e["status"] == "done"),
            "movies_made": len(movies), "movies_done": sum(1 for e in movies if e["status"] == "done"),
            "extra": max(0, len(videos) - plan["videos"]),
            "failed": sum(1 for e in today if e["status"] == "failed"),
            "left": max(0, plan["videos"] - len(videos)) + max(0, plan["movies"] - len(movies)),
            "uploaded_today": uploads_today(), "waiting_upload": len(upload_backlog()),
            "regular_channels": len(regular_ids), "movie_channels": len(movie_ids),
            "note": _plan_note["text"]}


def _failure_wait(today, now):
    """Seconds to wait when the last scheduled videos all failed (the text AI is down, the disk is full...):
    10 minutes after two failures in a row, then 20, 40... up to 2 hours, instead of failing all day long."""
    scheduled = sorted((e for e in today if e.get("trigger") != "manual"), key=lambda e: e["created_at"])
    streak = 0
    for e in reversed(scheduled):
        if e["status"] != "failed":
            break
        streak += 1
    if streak < 2:
        return 0
    last = scheduled[-1]
    since = now - float(last.get("finished_at") or last.get("updated_at") or last["created_at"])
    return max(0, min(7200, 600 * 2 ** (streak - 2)) - since)


def _next_regular(channels, made_today, busy_ids):
    """The channel that is furthest behind its share of today's videos ('videos per day' is its weight)."""
    free = [c for c in channels if c["id"] not in busy_ids]
    if not free:
        return None
    count = {c["id"]: sum(1 for e in made_today if e["channel_id"] == c["id"]) for c in free}
    return min(free, key=lambda c: (count[c["id"]] / max(0.1, float(c.get("videos_per_day") or 1)),
                                    c.get("last_video_at") or 0, c.get("created_at") or 0))


def _plan_tick(config, busy, plan):
    now = _now()
    channels = [c for c in list_channels() if is_plan_channel(c)]
    movie_channels = [c for c in channels if is_movie_channel(c)]
    regular = [c for c in channels if not is_movie_channel(c)]
    if not channels:
        _note("The daily plan is on, but no channel is switched on. Switch on at least one channel.")
        return
    ids = {c["id"] for c in channels}
    movie_ids = {c["id"] for c in movie_channels}
    start = _day_start()
    today = [e for e in list_episodes(limit=600, include_deleted=True) if e["created_at"] >= start and e["channel_id"] in ids]
    wait = _failure_wait(today, now)
    if wait > 0:
        _note(f"The last videos failed. The next try is in {int(wait // 60) + 1} minute(s).")
        return
    ok = [e for e in today if e["status"] != "failed"]
    auto = [e for e in ok if e.get("trigger") != "manual"]        # videos started by hand come on top of the plan
    made_movies = [e for e in auto if e["channel_id"] in movie_ids]
    made_regular = [e for e in auto if e["channel_id"] not in movie_ids]
    busy_ids = {e["channel_id"] for e in busy}
    budget_plan, _ = BudgetKeeper.plan(config)
    if budget_plan == "wait":
        _note("Today's free tokens are used up. The plan goes on after midnight.")
        return
    pick, trigger = None, "schedule"
    movie_due = bool(movie_channels) and len(made_movies) < plan["movies"]
    free_movie = [c for c in movie_channels if c["id"] not in busy_ids]
    if movie_due and free_movie and (len(made_regular) >= min(2, plan["videos"]) or not regular):
        pick = min(free_movie, key=lambda c: c.get("last_video_at") or 0)     # the film comes after the first two videos
    elif regular and len(made_regular) < plan["videos"]:
        pick = _next_regular(regular, made_regular, busy_ids)
    elif movie_due and free_movie:
        pick = min(free_movie, key=lambda c: c.get("last_video_at") or 0)
    elif plan["use_all"] and regular and len(ok) < plan["max"]:
        uploading = any((c.get("upload") or "off") != "off" for c in regular)
        waiting = len(upload_backlog())
        if budget_plan != "full":
            _note("Today's plan is complete. The free tokens that are left are not enough for a full extra video.")
        elif uploading and waiting > 3:
            _note(f"Today's plan is complete. {waiting} videos are still waiting for YouTube, so no extra video is "
                  "made until they are uploaded.")
        else:
            pick, trigger = _next_regular(regular, made_regular, busy_ids), "extra"
    else:
        _note("Today's plan is complete. The next videos are made after midnight.")
    if not pick:
        return
    try:
        queue_episode(pick["id"], trigger)
        update_channel(pick["id"], waiting_reason="")
        what = "an extra video (free tokens are left)" if trigger == "extra" else \
            "today's short film" if pick["id"] in movie_ids else f"video {len(made_regular) + 1} of {plan['videos']}"
        _note(f"Making {what}: {pick.get('name') or pick['idea'][:40]}.")
    except Exception as e:
        logging.error(f"[Autopilot] could not queue {pick['id']}: {e}")


def queue_episode(channel_id, trigger="schedule", topic=""):
    from server.core.queue import create_job, submit_to_queue
    from server.routers.autopilot import run_channel_episode
    ch = get_channel(channel_id)
    if not ch:
        raise ValueError("Channel not found")
    job_id = create_job(f"Autopilot: {ch.get('name') or ch['idea'][:40]}", job_type="pipeline",
                        params={"autopilot_channel": channel_id})
    ep = _new_episode(channel_id, job_id, trigger)
    if topic:
        update_episode(ep["id"], topic=topic[:200])
    submit_to_queue(run_channel_episode, job_id, channel_id, topic=(topic or "")[:300])
    return ep


def queue_source_episode(kind, source, options):
    """Queue one video made from your own script (kind 'script') or from a blog post (kind 'blog')."""
    from server.core.queue import create_job, submit_to_queue
    from server.routers.autopilot import run_channel_episode
    ch = source_channel(kind)
    label = (options.get("title") or source.get("title") or ("Script video" if kind == "script" else "Blog video")).strip()[:70]
    job_id = create_job(f"{'Script' if kind == 'script' else 'Blog'} video: {label}", job_type="pipeline",
                        params={"autopilot_channel": ch["id"], "source": kind})
    ep = _new_episode(ch["id"], job_id, "manual")
    save_source(ep["id"], {"kind": kind, **source, "options": options})
    update_episode(ep["id"], source=kind, topic=label, title=label)
    submit_to_queue(run_channel_episode, job_id, ch["id"], topic="")
    return get_episode(ep["id"])


def _fix_stale_episodes():
    """Episodes left 'running' by a restart are marked failed so the schedule can continue."""
    from server.core.queue import get_job
    for e in list_episodes(limit=50):
        if e["status"] in ("queued", "running"):
            job = get_job(e["job_id"]) or {}
            if job.get("status") in ("failed", "interrupted", "cancelled", None) or (
                    job.get("status") == "completed" and e["status"] == "running" and _now() - e["updated_at"] > 1800):
                update_episode(e["id"], status="failed", stage="Stopped",
                               error=job.get("error") or "Stopped by a restart or cancel.")


def _legacy_tick(config, busy):
    """No daily plan set: every channel follows its own 'videos per day'."""
    now = _now()
    for ch in sorted(list_channels(), key=lambda c: c.get("next_run", 0)):
        if not ch.get("active") or float(ch.get("videos_per_day") or 0) <= 0 or now < ch.get("next_run", 0):
            continue
        if any(e["channel_id"] == ch["id"] for e in busy):
            continue
        per_day = float(ch["videos_per_day"])
        if len(_episodes_today(ch["id"])) >= max(1, int(round(per_day))):
            tomorrow = datetime.datetime.combine(datetime.date.today() + datetime.timedelta(days=1), datetime.time(6))
            update_channel(ch["id"], next_run=tomorrow.timestamp())
            continue
        plan, b = BudgetKeeper.plan(config)
        if plan == "wait":
            update_channel(ch["id"], next_run=now + 3600, waiting_reason="Free tokens for today are used up.")
            continue
        try:
            queue_episode(ch["id"], "schedule")
            update_channel(ch["id"], next_run=now + max(1800, 86400 / per_day), waiting_reason="")
        except Exception as e:
            logging.error(f"[Autopilot] could not queue {ch['id']}: {e}")
            update_channel(ch["id"], next_run=now + 900)
        return  # one new episode per tick


def scheduler_tick():
    config = load_config()
    try:
        kick_uploads()                                    # waiting uploads go out even while a video is being made
    except Exception:
        logging.exception("[Autopilot] could not start the uploader")
    if not config.get("AUTOPILOT_ENABLED", True):
        return
    _fix_stale_episodes()
    busy = [e for e in list_episodes(limit=50) if e["status"] in ("queued", "running")]
    if len(busy) >= int(config.get("AUTOPILOT_MAX_PARALLEL") or 1):
        return
    plan = daily_plan(config)
    if plan["videos"] > 0 or plan["movies"] > 0:
        _plan_tick(config, busy, plan)
    else:
        _legacy_tick(config, busy)


def _loop():
    while not _scheduler_stop.is_set():
        try:
            scheduler_tick()
        except Exception:
            logging.exception("[Autopilot] scheduler tick failed")
        _scheduler_stop.wait(60)


def start_autopilot():
    global _scheduler_thread
    if _scheduler_thread and _scheduler_thread.is_alive():
        return
    _scheduler_stop.clear()
    _scheduler_thread = threading.Thread(target=_loop, daemon=True, name="autopilot")
    _scheduler_thread.start()
    logging.info("[Autopilot] YouTube Autopilot scheduler started.")


def stop_autopilot():
    _scheduler_stop.set()
    if _scheduler_thread:
        _scheduler_thread.join(timeout=5)
