"""Scripts for real animation: instead of one narrator over pictures, cartoon characters act the video out.

Three writers, all using the free text AI:
  Casting Director   gives a daily channel its own recurring characters (same faces in every episode)
  Animation Writer   turns a topic into scenes with places and spoken lines for those characters
  Movie Writer       writes an original short film: idea and outline first, then the screenplay, then a
                     script doctor pass

Every writer returns a storyboard (the same shape the Script Director makes from a pasted script), so the
3D / 2D cartoon studio and the multi-voice recorder can use it directly.
"""
import logging
import re

from server.core import free_ai, storyboard
from server.core.cartoon3d import director

NARRATOR = storyboard.NARRATOR
# places the cartoon studio can build (server/core/cartoon3d/web/sets.js)
PLACES = ["meadow", "forest", "jungle", "beach", "island", "underwater", "snow", "mountain", "desert", "city", "village",
          "farm", "park", "garden", "castle", "cave", "space", "room", "bedroom", "kitchen", "classroom", "shop",
          "hospital", "lab", "office"]
TIMES = ("morning", "day", "sunset", "night")
WEATHER = ("clear", "cloudy", "rain", "storm", "snow", "fog")
KINDS = list(director.MAIN_KINDS)

# used when the text AI gives no usable cast
DEFAULT_CASTS = {
    "kids": [
        {"name": "Toto", "kind": "dinosaur", "look": "a small yellow dinosaur with a cream belly and big blue eyes",
         "gender": "male", "child": True, "role": "the curious learner who asks questions"},
        {"name": "Mimi", "kind": "bunny", "look": "a little pink bunny with a white belly and a blue bow",
         "gender": "female", "child": True, "role": "the cheerful friend who knows the answer"}],
    "general": [
        {"name": "Bolt", "kind": "robot", "look": "a friendly blue robot with orange antennae and glasses",
         "gender": "male", "child": False, "role": "the expert who explains with clear numbers and comparisons"},
        {"name": "Mia", "kind": "girl", "look": "a curious girl with a brown ponytail and a yellow jacket",
         "gender": "female", "child": True, "role": "asks the questions the viewer has and reacts with surprise"}],
}


def _chat(config, prompt, system):
    return free_ai.chat_json(config, prompt, system, task="creative")


def _kind_of(text, fallback=""):
    return director.resolve_kind(str(text or "")) or fallback


def _clean_character(c, kids=False):
    """One checked character, or None."""
    if not isinstance(c, dict):
        return None
    name = re.sub(r"[^\w '\-]", "", str(c.get("name") or "")).strip()[:24]
    if not name or name.lower() in ("narrator", "everyone", "all"):
        return None
    kind = _kind_of(c.get("kind")) or director.first_kind(str(c.get("look") or ""))
    if not kind:
        return None
    look = re.sub(r"\s+", " ", str(c.get("look") or "")).strip().rstrip(".")[:220]
    if kind not in look.lower():                      # the body must be named in the look: the animators read it
        look = f"a {kind}" + (f", {look}" if look else "")
    gender = str(c.get("gender") or "").lower()
    gender = "female" if gender.startswith("f") else "male" if gender.startswith("m") else ""
    child = c.get("child")
    child = bool(child) if isinstance(child, bool) else (kids or kind in ("boy", "girl", "kid", "baby"))
    return {"name": name, "kind": kind, "look": look, "gender": gender, "child": child,
            "role": re.sub(r"\s+", " ", str(c.get("role") or c.get("personality") or "")).strip()[:160]}


def _distinct(chars, limit):
    out, names = [], set()
    for c in chars:
        if c and c["name"].lower() not in names:
            names.add(c["name"].lower())
            out.append(c)
    return out[:limit]


# ----------------------------------------------------------------------------- casting
def cast_for_channel(config, ch, bible, kids=False):
    """Two recurring characters for a daily channel (made once, then saved with the channel)."""
    prompt = f"""Create the two recurring cartoon characters of the animated YouTube channel "{bible.get('channel_name') or ch.get('name') or ''}".
Channel idea: {str(ch.get('idea') or '')[:500]}
Format: {ch.get('format')}. Audience: {bible.get('audience')}. Tone: {bible.get('tone')}.
{'The audience is young children: cute, gentle, friendly animal or child characters.' if kids else
 'One character is the expert who explains; the other is curious, asks what the viewer wonders, and reacts.'}

Each character must be ONE of these bodies (the animators can only build these): {", ".join(KINDS)}.
Give them short, catchy, easy-to-say names (not names of existing cartoon or film characters), clearly different
colours, and different voices (one male, one female).

Return JSON: {{"characters": [{{"name": "...", "kind": "one body from the list", "look": "one sentence: body, main colour,
second colour, and one or two things it wears (cap, glasses, scarf, bow, backpack, cape, crown, vest)",
"gender": "male" or "female", "child": true or false, "role": "what this character does in every episode"}}]}}"""
    try:
        data = _chat(config, prompt, "You design the cast of animated YouTube channels. Answer only with JSON.")
        found = _distinct([_clean_character(c, kids) for c in (data if isinstance(data, dict) else {}).get("characters") or []], 2)
    except Exception as e:  # noqa: BLE001 - a channel must never be stuck without a cast
        logging.warning(f"[Animation] casting failed, using the standard cast: {e}")
        found = []
    if len(found) < 2:
        found = [dict(c) for c in DEFAULT_CASTS["kids" if kids else "general"]]
    if found[0].get("gender") == found[1].get("gender"):      # two different voices
        found[1]["gender"] = "female" if found[0].get("gender") == "male" else "male"
    return found


# ----------------------------------------------------------------------------- storyboard from AI scenes
def _scene_count(words, story=False):
    if story:
        return max(4, min(10, round(words / 85)))
    return max(2, min(8, round(words / 75)))


def _board(data, cast, title, kids, aspect, language, audience=""):
    """Checked storyboard from the AI's {"scenes": [...]}; every scene keeps its place, time and weather."""
    names = {c["name"].lower(): c["name"] for c in cast}
    raw = []
    data = data if isinstance(data, dict) else {}
    for sc in data.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        lines = []
        for ln in sc.get("lines") or []:
            if not isinstance(ln, dict) or not str(ln.get("text") or "").strip():
                continue
            who = str(ln.get("speaker") or "").strip()
            who = names.get(who.lower()) or (storyboard.GROUP if who.lower() in ("everyone", "all", "both", "together")
                                             else NARRATOR)
            lines.append({"speaker": who, "text": str(ln["text"])})
        if not lines:
            continue
        place = director.resolve_set(str(sc.get("place") or "")) or ""
        time = str(sc.get("time") or "").lower().strip()
        weather = str(sc.get("weather") or "").lower().strip()
        raw.append({"title": sc.get("title") or "", "visual": sc.get("visual") or "", "onscreen": sc.get("onscreen") or "",
                    "lines": lines, "place": place, "time": time if time in TIMES else "",
                    "weather": weather if weather in WEATHER else ""})
    base = {"title": title, "style": "", "audience": audience, "kids": bool(kids), "aspect": aspect, "language": language,
            "characters": []}
    board = storyboard.normalise({"title": title, "scenes": raw}, base=base)
    # normalise keeps title / visual / onscreen / lines: put the stage facts back, in the same order
    kept = [r for r in raw if any(storyboard._clean_spoken(l["text"]) for l in r["lines"])]
    for scene, r in zip(board["scenes"], kept):
        for key in ("place", "time", "weather"):
            if r[key]:
                scene[key] = r[key]
    board["characters"] = [{"name": c["name"], "look": c["look"], "gender": c.get("gender") or "",
                            "child": bool(c.get("child")), "kind": c.get("kind") or ""} for c in cast]
    board["kids"] = bool(kids)
    board["animated"] = True
    return board


def _spoken_by_cast(board, cast):
    names = {c["name"] for c in cast}
    return sum(1 for l in storyboard.flat_lines(board) if l["speaker"] in names)


def _scene_rules(words, n_scenes, kids):
    per_scene = max(3, round(words / max(1, n_scenes) / 15))
    return f"""Places the animators can build (choose one per scene; change the place when the story moves on):
{", ".join(PLACES)}.

Write {n_scenes} scenes with about {words} spoken words in total. Count them: the total must be between
{int(words * 0.9)} and {int(words * 1.15)} words, not fewer and not more. That is about {per_scene} lines in every scene
(at most {per_scene + 1}), each line 8 to 18 words. For every scene give:
"title" (2-5 words), "place" (one from the list), "time" (morning, day, sunset or night), "weather" (clear, cloudy,
rain, storm, snow or fog), "visual" (one or two sentences: who is there, what they do, what appears or changes),
"onscreen" (a 2-5 word headline shown on screen, or ""), and "lines".
"lines" is a list of {{"speaker": "name", "text": "..."}} in speaking order.

Rules for the lines:
- Only words that are spoken aloud. No stage directions, no brackets, no emojis, no sound effects like *gasp*.
- Short and lively: never more than 24 words in a line; the characters talk TO EACH OTHER and react to each other.
- Name the things the viewer should see (objects, animals, numbers with units), so they can be shown on screen.
- Every fact and number must be true. If you are not sure of a number, say it in words without the number.
{'- For young children: only kind, gentle, safe content; very simple words; no asking to subscribe or for personal details.' if kids else
 '- The very last line invites the viewer to subscribe, in one short friendly sentence.'}"""


# ----------------------------------------------------------------------------- explainers and learning videos
def write_episode(config, ch, bible, topic, research, words, cast, kids=False, aspect="16:9", song=False):
    """An animated episode of a daily channel: the channel's own characters explain the topic in scenes."""
    n_scenes = _scene_count(words)
    facts = "\n".join("- " + str(f) for f in (research.get("facts") or [])[:12])
    analogies = "\n".join("- " + str(f) for f in (research.get("analogies") or [])[:4])
    careful = "\n".join("- " + str(f) for f in (research.get("be_careful") or [])[:5])
    people = "\n".join(f'- {c["name"]}: {c["look"]}. {c.get("role") or ""}' for c in cast)
    shape = ("It is a sing-along rhyme: short rhyming lines with a steady beat, a catchy 4-line chorus that comes back after "
             "every verse, and actions to copy (clap, jump, count). The characters take turns with the lines."
             if song else
             "The first line is a hook that makes people stay. Then the characters work through the topic step by step, "
             "with concrete numbers, comparisons and at least one surprise. End with a clear, satisfying answer.")
    prompt = f"""Write the script of an ANIMATED CARTOON video (characters who move and talk, not a slideshow) for the YouTube
channel "{bible.get('channel_name')}".

Topic: {topic.get('topic')}
Angle: {topic.get('angle', '')}
Opening hook idea: {topic.get('hook', '')}
Key points: {'; '.join(str(p) for p in (topic.get('key_points') or []))}
Audience: {bible.get('audience')}. Tone: {bible.get('tone')}.
Do: {'; '.join(str(r) for r in (bible.get('rules_do') or []))}
Don't: {'; '.join(str(r) for r in (bible.get('rules_dont') or []))}
{('Product / business details (use only these facts about the product): ' + ch['product_info']) if ch.get('product_info') else ''}
{('Facts to use:' + chr(10) + facts) if facts else ''}
{('Comparisons that help:' + chr(10) + analogies) if analogies else ''}
{('Avoid these doubtful claims:' + chr(10) + careful) if careful else ''}
Language of the lines: {ch.get('language') or 'English'}.

The characters (use exactly these names as speakers; "Narrator" may speak the hook and short links between scenes):
{people}

{shape}

{_scene_rules(words, n_scenes, kids)}

Return JSON: {{"title": "...", "scenes": [{{"title": "...", "place": "...", "time": "...", "weather": "...", "visual": "...",
"onscreen": "...", "lines": [{{"speaker": "...", "text": "..."}}]}}]}}"""
    data = _chat(config, prompt, "You are the head writer of a hit animated YouTube channel. Answer only with JSON.")
    data = data if isinstance(data, dict) else {}
    board = _board(data, cast, str(data.get("title") or topic.get("topic") or "")[:140], kids, aspect,
                   ch.get("language") or "English", str(bible.get("audience") or ""))
    if board["spoken_words"] < max(30, words * 0.45):
        raise RuntimeError("The animated script came back too short.")
    if _spoken_by_cast(board, cast) < 2:
        raise RuntimeError("The animated script has no lines for the characters.")
    return board


# ----------------------------------------------------------------------------- stories and short movies
def write_story(config, ch, bible, topic, words, kids=False, aspect="16:9", movie=False, log=logging.info):
    """An original story with its own characters. Returns (storyboard, outline). `movie` = the longer daily film."""
    n_scenes = _scene_count(words, story=True)
    ask_words = words
    what = "animated short film (about %d minutes)" % max(2, round(words / 140)) if movie else "short animated story"
    prompt = f"""Invent an original {what} for the YouTube channel "{bible.get('channel_name')}".
Story idea to build on: {topic.get('topic')}. {topic.get('angle', '')}
Audience: {bible.get('audience') or 'the whole family'}. Tone: {bible.get('tone') or 'warm, funny and full of wonder'}.
{'For young children: gentle, safe and kind; nothing scary.' if kids else 'Family friendly: no violence, nothing frightening for small children.'}

It needs a hero who wants something, a real problem, two or three attempts with a setback, a turning point and a warm
ending that shows what the hero learned (never state the moral as a lecture).

Characters: 2 to 4. Each must be ONE of these bodies (the animators can only build these): {", ".join(KINDS)}.
Give original, short names (not names of existing film or cartoon characters) and clearly different colours.
Places the animators can build: {", ".join(PLACES)}.

Return JSON: {{"title": "a film title of 2-6 words", "logline": "one sentence", "theme": "what it is about underneath",
"characters": [{{"name": "...", "kind": "...", "look": "one sentence: body, colours, one or two things it wears",
"gender": "male" or "female", "child": true or false, "personality": "..."}}],
"beats": [{{"title": "...", "place": "...", "time": "morning, day, sunset or night", "weather": "clear, cloudy, rain, storm, snow or fog",
"what_happens": "two sentences"}}]}}
Give exactly {n_scenes} beats; use at least {3 if movie else 2} different places."""
    outline = _chat(config, prompt, "You are an award-winning writer of animated family films. Answer only with JSON.")
    if not isinstance(outline, dict):
        raise RuntimeError("The story writer did not return a story.")
    cast = _distinct([_clean_character(c, kids) for c in outline.get("characters") or []], 4)
    if len(cast) < 2:
        raise RuntimeError("The story writer did not return usable characters.")
    beats = [b for b in outline.get("beats") or [] if isinstance(b, dict)][:12]
    if len(beats) < 3:
        raise RuntimeError("The story writer did not return a story outline.")
    title = str(outline.get("title") or topic.get("topic") or "A Short Film").strip()[:90]
    log(f"🎞️ Story: \"{title}\" - {str(outline.get('logline') or '')[:200]}")

    people = "\n".join(f'- {c["name"]}: {c["look"]}. {c.get("role") or ""}' for c in cast)
    plan = "\n".join(f'{i + 1}. {b.get("title") or "Scene"} [{b.get("place") or "meadow"}, {b.get("time") or "day"}, '
                     f'{b.get("weather") or "clear"}]: {str(b.get("what_happens") or "")[:400]}' for i, b in enumerate(beats))
    prompt = f"""Write the full screenplay of the animated {'short film' if movie else 'story'} "{title}".
Logline: {outline.get('logline')}
Theme: {outline.get('theme')}
Language of the lines: {ch.get('language') or 'English'}.

Characters (use exactly these names as speakers):
{people}
"Narrator" tells the story between the spoken lines (warm storyteller voice), but most of the film is the characters
talking: at least two thirds of the lines belong to the characters.

Scene plan (keep this order, the places, the time of day and the weather):
{plan}

{_scene_rules(ask_words, len(beats), kids).replace("- The very last line invites the viewer to subscribe, in one short friendly sentence.",
                                               "- The last line is the Narrator closing the story in one warm sentence. No request to subscribe.")}
Give every character its own way of talking. Use humour. Let feelings show in what they say.

Return JSON: {{"scenes": [{{"title": "...", "place": "...", "time": "...", "weather": "...", "visual": "...", "onscreen": "",
"lines": [{{"speaker": "...", "text": "..."}}]}}]}}"""
    data = _chat(config, prompt, "You are an award-winning screenwriter of animated family films. Answer only with JSON.")
    board = _board(data, cast, title, kids, aspect, ch.get("language") or "English", str(bible.get("audience") or ""))
    if board["spoken_words"] < max(60, words * 0.4):
        raise RuntimeError("The screenplay came back too short.")
    if board["spoken_words"] > words * 2.6:
        raise RuntimeError("The screenplay came back far too long.")
    if _spoken_by_cast(board, cast) < 4:
        raise RuntimeError("The screenplay has almost no lines for the characters.")
    # scenes the writer left without a place get the one from the outline
    for scene, beat in zip(board["scenes"], beats):
        if not scene.get("place") and director.resolve_set(str(beat.get("place") or "")):
            scene["place"] = director.resolve_set(str(beat["place"]))
    return board, {"title": title, "logline": str(outline.get("logline") or ""), "theme": str(outline.get("theme") or "")}


# ----------------------------------------------------------------------------- script doctor (days with tokens to spare)
TOO_LONG = 1.3      # a script with more than this many times the wanted words is tightened


def too_long(board, words):
    return bool(words) and (board.get("spoken_words") or 0) > words * TOO_LONG


def polish(config, board, cast, words, kids=False, purpose="video"):
    """A second writer improves the lines (hook, jokes, clarity, facts) without changing the scenes. A script that is
    much longer than wanted is tightened to the wanted length; any other script keeps its length.
    Returns (the improved storyboard, what was fixed), or the same storyboard when the answer is not clearly usable."""
    scenes = board.get("scenes") or []
    have = board.get("spoken_words") or len(storyboard.spoken_script(board, labels=False).split())
    tighten = too_long(dict(board, spoken_words=have), words)
    if tighten:
        length_rule = (f"It is TOO LONG: it has {have} spoken words and must have about {words} (between {int(words * 0.9)} and "
                       f"{int(words * 1.15)}). Tighten it: cut repetition and filler, merge lines, delete lines that do not move "
                       f"the story forward or teach anything. Keep every scene and keep the story complete and clear.")
    else:
        length_rule = (f"Keep the length: it has {have} spoken words and your version must have between {int(have * 0.92)} and "
                       f"{int(have * 1.08)}. Keep every line (you may reword it); do not add scenes or long new lines.")
    listing = []
    for i, sc in enumerate(scenes):
        listing.append(f'SCENE {i + 1} "{sc.get("title") or ""}" [{sc.get("place") or ""}]: {sc.get("visual") or ""}')
        listing += [f'  {l["speaker"]}: {l["text"]}' for l in sc.get("lines") or []]
    prompt = f"""You are the script doctor of an animated {purpose}. Improve the spoken lines below.
Fix: a weak first line (it must hook in 3 seconds), flat or repeated lines, anything unclear, any fact or number that is
wrong or doubtful (correct it or say it without the number), lines longer than 24 words, and any line that is not
something a character would really say aloud. Keep the same scenes in the same order, the same speakers
({", ".join(c["name"] for c in cast)}, Narrator) and the same story.
{length_rule}
{'Young children watch this: keep every line gentle, kind and very simple.' if kids else ''}

Return JSON: {{"issues": ["what you fixed, short"], "scenes": [{{"n": 1, "lines": [{{"speaker": "...", "text": "..."}}]}}]}}
with one entry for every scene.

{chr(10).join(listing)[:14000]}"""
    try:
        data = _chat(config, prompt, "You are a strict, brilliant script doctor for animation. Answer only with JSON.")
    except Exception as e:  # noqa: BLE001 - polishing is optional
        logging.warning(f"[Animation] script doctor skipped: {e}")
        return board, []
    names = {c["name"].lower(): c["name"] for c in cast}
    fixed = {}
    data = data if isinstance(data, dict) else {}
    for sc in data.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        try:
            n = int(sc.get("n")) - 1
        except (TypeError, ValueError):
            continue
        lines = []
        for ln in sc.get("lines") or []:
            if isinstance(ln, dict) and str(ln.get("text") or "").strip():
                who = str(ln.get("speaker") or "").strip()
                who = names.get(who.lower()) or (storyboard.GROUP if who.lower() in ("everyone", "all", "both") else NARRATOR)
                text = storyboard._clean_spoken(str(ln["text"]))
                if text:
                    lines.append({"speaker": who, "text": text})
        if lines:
            fixed[n] = lines
    if len(fixed) < len(scenes):                      # a partial answer would cut the video short
        return board, []
    new = dict(board, scenes=[dict(sc, lines=fixed[i]) for i, sc in enumerate(scenes)])
    new["speakers"] = storyboard.speakers(new)
    new["spoken_words"] = len(storyboard.spoken_script(new, labels=False).split())
    new["estimated_seconds"] = int(round(new["spoken_words"] / 2.35 + 0.4 * len(storyboard.flat_lines(new))))
    low, high = (words * 0.8, have) if tighten else (have * 0.85, have * 1.2)
    if not low <= new["spoken_words"] <= high or _spoken_by_cast(new, cast) < 2:
        return board, []                                   # a doctor who cuts the film short (or bloats it) is not followed
    issues = [str(i)[:120] for i in (data.get("issues") or []) if str(i).strip()][:5]
    return new, issues
