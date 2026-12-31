"""The animation director: turns a script (who says what, when, plus the director's notes) into a "show",
the exact plan the 3D engine draws: a body for every character, a place for every scene, and for every
moment who is on stage, where they stand, what they feel and do, what appears, and where the camera is.

The text AI is asked for the creative choices; simple word rules fill in whatever it leaves out, so a
video is always made even when no AI answers.
"""
import json
import logging
import os
import re

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
NARRATOR, GROUP = "Narrator", "Everyone"
FPS = 25
HOVER = 1.05                    # how high flying characters stay above the ground
HOST_ID = "host"


# ----------------------------------------------------------------------------- what the engine can draw
def _read(name):
    try:
        with open(os.path.join(WEB, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _block(text, const):
    m = re.search(r"const %s = \{(.*?)\n\};" % re.escape(const), text, re.S)
    return m.group(1) if m else ""


def _load_catalog():
    chars, sets, items, util = _read("characters.js"), _read("sets.js"), _read("items.js"), _read("util.js")
    species = {}
    for name, body in re.findall(r"(\w+): \{(.*?)\}", _block(chars, "SPECIES"), re.S):
        base = re.search(r"base: '(\w+)'", body)
        fly = re.search(r"fly: (true|false)", body)
        species[name] = {"base": base.group(1) if base else "", "fly": fly.group(1) if fly else "",
                         "human": "human: true" in body}
    aliases = dict(re.findall(r"'?([a-z][a-z\- ]*)'?:\s*'([a-z]+)'", _block(chars, "ALIASES")))

    def flies(kind, depth=0):
        s = species.get(kind) or {}
        if s.get("fly"):
            return s["fly"] == "true"
        return bool(s.get("base")) and depth < 5 and flies(s["base"], depth + 1)

    arr = lambda text, const: re.findall(r"'([a-z_]+)'", (re.search(r"%s = \[(.*?)\];" % const, text, re.S) or [0, ""])[1])
    cat = {
        "kinds": set(species) or {"critter", "dinosaur", "bunny", "bird", "cat", "dog", "bear", "robot", "boy", "girl", "man", "woman"},
        "aliases": aliases,
        "fly": {k for k in species if flies(k)} or {"bird", "bee", "fish"},
        "human": {k for k, v in species.items() if v["human"]} or {"boy", "girl", "man", "woman", "kid", "baby"},
        "sets": set(re.findall(r"(\w+): \{", _block(sets, "SETS"))) or {"meadow", "forest", "beach", "city", "room"},
        "set_aliases": dict(re.findall(r"(\w+): '(\w+)'", _block(sets, "SET_ALIASES"))),
        "emotions": re.findall(r"^  (\w+): \{", _block(chars, "EMO"), re.M) or ["neutral", "happy", "sad", "surprised"],
        "actions": arr(chars, "ACTIONS") or ["jump", "wave", "cheer", "nod", "point", "dance"],
        "items": arr(items, "SOLID_ITEMS") or ["star", "heart", "orb", "ball"],
        "effects": re.findall(r"(\w+): \[", _block(items, "STYLES")) or ["sparkles", "hearts", "stars", "confetti"],
        "colours": set(re.findall(r"(\w+): '#", _block(util, "NAMED"))) or {"red", "orange", "yellow", "green", "blue", "purple", "pink"},
    }
    return cat


CAT = _load_catalog()
MAIN_KINDS = ["dinosaur", "dragon", "bunny", "cat", "dog", "fox", "bear", "panda", "mouse", "squirrel", "monkey", "lion", "tiger",
              "elephant", "pig", "cow", "sheep", "horse", "unicorn", "deer", "frog", "turtle", "penguin", "bird", "owl", "parrot",
              "duck", "chicken", "bee", "butterfly", "fish", "shark", "whale", "octopus", "robot", "alien", "monster", "snowman",
              "star", "sun", "cloud", "drop", "blob", "boy", "girl", "baby", "man", "woman", "grandpa", "grandma"]
PROPS = ["rainbow", "butterflies", "flowers", "big tree", "pond", "boat", "helicopter", "plane", "rocket", "car", "bus",
         "fire truck", "campfire", "tent", "balloons", "kite", "gifts", "snowman", "castle", "volcano", "treasure chest",
         "bench", "fence", "house", "mushrooms", "table", "birds", "bubbles"]
ACTION_SECONDS = {"jump": 1.15, "hop": 1.3, "cheer": 2.2, "wave": 1.9, "nod": 1.3, "shake": 1.3, "look_up": 2.2, "look_down": 1.8,
                  "look_around": 2.2, "point": 1.7, "point_up": 1.9, "think": 2.4, "laugh": 1.7, "surprised": 1.1, "spin": 1.0,
                  "clap": 1.7, "bow": 1.4, "wiggle": 1.4, "hold": 2.4, "stomp": 1.4, "eat": 2.2, "push": 2.0, "dig": 2.2, "fly_loop": 2.2}
LONG_ACTIONS = {"dance", "sing", "sleep", "swim", "run", "shiver", "scared", "sad"}
WEAR_WORDS = ["cap", "hat", "helmet", "crown", "tophat", "partyhat", "bow", "ribbon", "flower", "glasses", "sunglasses", "scarf",
              "cape", "backpack", "bag", "vest", "jacket", "lifejacket"]
EXTRA_WORDS = {"spikes": "spikes", "spiky": "spikes", "spots": "spots", "spotted": "spots", "stripes": "stripes", "striped": "stripes",
               "horns": "horns", "horn": "horn", "mane": "mane", "antennae": "antennae", "shell": "shell", "whiskers": "whiskers"}
NOUN_EMOJI = {
    "apple": "🍎", "banana": "🍌", "orange": "🍊", "grapes": "🍇", "strawberry": "🍓", "carrot": "🥕", "cake": "🎂", "bread": "🍞",
    "milk": "🥛", "egg": "🥚", "pizza": "🍕", "cookie": "🍪", "candy": "🍬", "honey": "🍯", "cheese": "🧀", "fish": "🐟",
    "sunshine": "☀️", "sun": "☀️", "moon": "🌙", "star": "⭐", "stars": "✨", "cloud": "☁️", "rain": "🌧️", "snow": "❄️",
    "rainbow": "🌈", "fire": "🔥", "water": "💧", "ocean": "🌊", "sea": "🌊", "tree": "🌳", "grass": "🌿",
    "leaf": "🍃", "flower": "🌸", "flowers": "💐", "rose": "🌹", "mushroom": "🍄", "mountain": "⛰️", "earth": "🌍", 
    "house": "🏠", "school": "🏫", "hospital": "🏥", "car": "🚗", "bus": "🚌", "train": "🚆", "plane": "✈️",
    "rocket": "🚀", "boat": "⛵", "ship": "🚢", "bike": "🚲", "ball": "⚽", "book": "📖", "books": "📚", "pencil": "✏️",
    "key": "🔑", "gift": "🎁", "balloon": "🎈", "music": "🎵", "song": "🎵", "phone": "📱", "computer": "💻", "robot": "🤖",
    "money": "💰", "clock": "⏰", "heart": "❤️", "brain": "🧠", "idea": "💡", 
    "tooth": "🦷", "teeth": "🦷", "doctor": "🩺", "medicine": "💊",
    "dog": "🐶", "cat": "🐱", "cow": "🐮", "pig": "🐷", "horse": "🐴", "sheep": "🐑", "chicken": "🐔", "duck": "🦆",
    "bee": "🐝", "butterfly": "🦋", "bird": "🐦", "elephant": "🐘", "lion": "🦁", "tiger": "🐯", "monkey": "🐵", "bear": "🐻",
    "rabbit": "🐰", "frog": "🐸", "turtle": "🐢", "whale": "🐳", "dinosaur": "🦕", "dragon": "🐉", "spider": "🕷️", "ant": "🐜",
    "energy": "⚡", "electricity": "⚡", "battery": "🔋", "planet": "🪐", "volcano": "🌋", "ice": "🧊",
    "bone": "🦴", "blood": "🩸", "food": "🍽️", "trophy": "🏆", "medal": "🥇", "crown": "👑", "gem": "💎",
    "treasure": "💎", "map": "🗺️", "camera": "📷", "letter": "✉️", "email": "📧", "chart": "📈", "growth": "📈", "sales": "📈",
    "customer": "🧑", "customers": "👥", "team": "👥", "chatbot": "🤖", "website": "🌐", "internet": "🌐", "shop": "🛒", "store": "🛒",
}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
    return s or "character"


def resolve_kind(text):
    """The engine's kind for a free description ('adorable baby dinosaur' -> 'dinosaur'), or ''."""
    words = re.sub(r"[^a-z\- ]", " ", str(text or "").lower()).split()
    for w in reversed(words):
        for k in (w, w[:-1] if w.endswith("s") else w):
            if k in CAT["kinds"]:
                return k
            if k in CAT["aliases"]:
                return CAT["aliases"][k]
    return ""


_NOT_A_KIND = {"fly", "bug", "ball", "egg", "fruit", "apple", "planet", "moon", "pet", "animal", "person", "human", "child",
               "children", "creature", "machine", "bot", "light", "bow", "class", "seal", "bat"}
_OBJECT_KINDS = {"star", "sun", "cloud", "drop", "blob", "ghost", "snowman", "critter"}


def first_kind(text):
    """The kind a description means. 'An adorable yellow baby dinosaur with a bird friend' -> dinosaur:
    the first animal named wins; words like 'baby' or 'little boy' only count when no animal is named."""
    people, things = "", ""
    for w in re.sub(r"[^a-z\- ]", " ", str(text or "").lower()).split():
        if w in _NOT_A_KIND:
            continue
        k = resolve_kind(w)
        if not k:
            continue
        if k in CAT["human"]:
            people = people or k
        elif k in _OBJECT_KINDS:
            things = things or k
        else:
            return k
    return people or things


def resolve_set(text):
    key = re.sub(r"[\s\-]+", "_", str(text or "").lower().strip())
    if key in CAT["sets"]:
        return key
    if key in CAT["set_aliases"]:
        return CAT["set_aliases"][key]
    for w in key.split("_"):
        if w in CAT["sets"]:
            return w
        if w in CAT["set_aliases"]:
            return CAT["set_aliases"][w]
    return ""


# ----------------------------------------------------------------------------- word rules
def guess_character(ch):
    """A body for a character from its written description."""
    look = str(ch.get("look") or "")
    low = re.sub(r"[^a-z\- ]", " ", look.lower())
    words = low.split()
    given = resolve_kind(str(ch.get("kind") or ""))
    kind = given or first_kind(low) or resolve_kind(str(ch.get("name") or ""))
    if not kind:
        female, child = str(ch.get("gender") or "").lower().startswith("f"), bool(ch.get("child"))
        kind = ("girl" if female else "boy") if child else ("woman" if female else "man")
    spec = {"kind": kind, "sure": bool(given or first_kind(low) or resolve_kind(str(ch.get("name") or ""))), "extras": [], "wear": []}
    part_of = {"eyes": "eye", "eye": "eye", "belly": "color2", "tummy": "color2", "chest": "color2", "stomach": "color2",
               "spots": "color3", "stripes": "color3", "spikes": "color3", "hair": "hair", "skin": "skin",
               "beak": "-", "bill": "-", "nose": "-", "cheeks": "-", "tongue": "-", "wings": "-", "feet": "-"}
    for i, w in enumerate(words):
        if w not in CAT["colours"]:
            continue
        shade_word = words[i - 1] if i and words[i - 1] in ("light", "dark", "pale", "deep", "baby") else ""
        colour = f"{shade_word} {w}".strip() if shade_word != "baby" else w
        target = "body"
        for nxt in words[i + 1: i + 4]:
            if nxt in part_of:
                target = part_of[nxt]
                break
            if nxt in WEAR_WORDS or nxt in ("dress", "shirt", "sweater", "coat"):
                target = "wear:" + nxt
                break
            if nxt in ("with", "and", "who", "that", "has"):
                break
        if target == "body":
            if "color" not in spec:
                spec["color"] = colour
            elif "color2" not in spec:
                spec["color2"] = colour
        elif target.startswith("wear:"):
            item = target[5:]
            if item in WEAR_WORDS:
                spec["wear"].append(f"{colour} {item}")
            elif "color" not in spec:
                spec["color"] = colour
            if item == "dress":
                spec["dress"] = True
        elif target != "-" and target not in spec:
            spec[target] = colour
    for w in words:
        if w in WEAR_WORDS and not any(x.endswith(w) for x in spec["wear"]):
            spec["wear"].append(w)
        if w in EXTRA_WORDS and EXTRA_WORDS[w] not in spec["extras"]:
            spec["extras"].append(EXTRA_WORDS[w])
    if "wings" in words and kind not in CAT["fly"]:
        spec["extras"].append("wings")
    for style in ("ponytail", "pigtails", "bun", "curly", "bald"):
        if style in words:
            spec["hairStyle"] = style
    if re.search(r"\b(tiny|small|little|baby|young|mini)\b", low):
        spec["size"] = 0.9
    elif re.search(r"\b(big|large|huge|giant|tall|enormous)\b", low):
        spec["size"] = 1.2
    return spec


_WEAK_PLACE = {"sky", "hill", "hills", "grass", "outdoor", "outside", "ice", "moon", "planet", "house", "home", "inside", "indoor",
               "class", "tower", "mine", "studio", "wood", "road", "store", "shop", "office", "lab", "room", "camp", "sea"}
_SCENE_ACTIONS = ((r"\b(danc(e|es|ing))\b", "dance"), (r"\b(sing(s|ing)?)\b", "sing"), (r"\b(swim(s|ming)?)\b", "swim"),
                  (r"\b(sleep(s|ing)?|asleep)\b", "sleep"), (r"\b(shiver(s|ing)?|freezing)\b", "shiver"))


def scene_action(notes):
    """Something everybody keeps doing in a scene, when the notes say so ('all three dancing happily')."""
    for pattern, action in _SCENE_ACTIONS:
        if re.search(pattern, str(notes or "").lower()):
            return action
    return ""


def _has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def guess_scene(meta, previous=None):
    text = f"{meta.get('title') or ''}. {meta.get('visual') or ''}".lower()
    prev = previous or {}
    found = ""
    for w in re.sub(r"[^a-z ]", " ", text).split():
        if w in _WEAK_PLACE:
            continue
        found = resolve_set(w)
        if found:
            break
    time = "night" if _has(r"\b(night|midnight|moonlight|stars? (shine|twinkle)|dark sky)\b", text) else \
        "sunset" if _has(r"\b(sunset|dusk|evening|sunrise|dawn)\b", text) else \
        "morning" if _has(r"\bmorning\b", text) else prev.get("time", "day")
    weather = "storm" if _has(r"\b(storm|thunder|lightning)\b", text) else "rain" if _has(r"\b(rain|raining|rainy|downpour)\b", text) else \
        "snow" if _has(r"\b(snow|snowing|snowy|blizzard)\b", text) else "fog" if _has(r"\b(fog|mist)\b", text) else \
        (prev.get("weather", "clear") if not found else "clear")
    props = []
    for p, pattern in (("rainbow", r"rainbow"), ("butterflies", r"butterfl"), ("flowers", r"flower|blossom"), ("big tree", r"(big|large|giant|old|tall) tree"),
                       ("pond", r"\b(pond|lake|river|stream)\b"), ("boat", r"\b(boat|ship|raft)\b"), ("helicopter", r"helicopter"),
                       ("plane", r"\b(air)?plane\b"), ("rocket", r"\b(rocket|spaceship)\b"), ("car", r"\bcars?\b"), ("bus", r"\bbus\b"),
                       ("fire truck", r"\b(fire ?truck|truck|ambulance)\b"), ("campfire", r"\b(campfire|bonfire)\b"), ("tent", r"\btent\b"),
                       ("balloons", r"balloon"), ("kite", r"\bkite\b"), ("gifts", r"\b(gift|present)s?\b"), ("snowman", r"snowman"),
                       ("castle", r"\b(castle|palace)\b"), ("volcano", r"volcano"), ("treasure chest", r"\b(treasure|chest)\b"),
                       ("bench", r"\bbench\b"), ("fence", r"\bfence\b"), ("house", r"\b(house|cottage|hut|cabin)\b"),
                       ("mushrooms", r"mushroom"), ("table", r"\b(table|picnic)\b"), ("birds", r"\bbirds?\b"), ("bubbles", r"bubble")):
        if _has(pattern, text):
            props.append(p)
    return {"set": found or prev.get("set", "meadow"), "time": time, "weather": weather, "props": props[:6]}


def guess_rainbow(text):
    """'on', 'off' or '' for a piece of script or notes."""
    t = str(text or "").lower()
    if "rainbow" not in t:
        return ""
    if _has(r"(disappear|vanish|missing|is gone|has gone|no rainbow|lost|where did|faded|fades away)", t):
        return "off"
    if _has(r"(form|appear|return|back|shine|shining|glow|light up|under the rainbow|beautiful rainbow|bright rainbow|new rainbow)", t):
        return "on"
    return ""


def guess_line(text, speaker_is_narrator, kids, names=()):
    """Feeling, body movement, things to show and effects for one spoken line."""
    t = str(text or "")
    low = t.lower()
    out = {"emotion": "happy" if kids else "neutral", "action": "", "show": None, "effect": "", "rainbow": "", "focus": "", "enter": []}
    if _has(r"\b(oh no|uh oh|oh dear|sad|sorry|cry|crying|miss you|lost|gone|alone|where did)\b", low):
        out["emotion"] = "worried" if "?" in t or "oh no" in low else "sad"
    elif _has(r"\b(scared|afraid|help!|danger|run!|watch out|monster)\b", low):
        out["emotion"] = "scared"
    elif _has(r"\b(angry|mad|grr|stop it|unfair)\b", low):
        out["emotion"] = "angry"
    elif _has(r"\b(what is that|what's that|what was that|really\?|no way)\b", low):
        out["emotion"] = "surprised"
    elif _has(r"\b(wow|whoa|look!|amazing|incredible|unbelievable)\b", low):
        out["emotion"] = "excited"
    elif _has(r"\b(yay|hooray|hurray|we did it|let's go|adventure|i love|awesome|great|fantastic|wonderful)\b", low) or t.count("!") >= 2:
        out["emotion"] = "excited"
    elif _has(r"\b(hmm|i wonder|maybe|perhaps|i think|let me think)\b", low):
        out["emotion"] = "thinking"
    elif "?" in t:
        out["emotion"] = "curious"
    for pattern, action in ((r"\b(hello|hi there|hi,|hi!|welcome|goodbye|bye|see you)\b", "wave"), (r"\b(yay|hooray|hurray|we did it|we found)\b", "cheer"),
                            (r"\b(dance|dancing|sing|singing|la la)\b", "dance"), (r"\b(haha|ha ha|hehe|funny|giggle)\b", "laugh"),
                            (r"\b(thank you|thanks)\b", "bow"), (r"\b(hmm|i wonder|let me think)\b", "think"),
                            (r"\b(look!|look at|over there|see that|this way|right here)\b", "point"), (r"\b(let's go|come on|adventure time|follow me)\b", "hop"),
                            (r"\b(sky|above|up there|stars|moon|clouds|rainbow go)\b", "look_up"), (r"^(yes|yeah|right|okay|ok|sure|of course|good idea)\b", "nod"),
                            (r"^(no|nope|never|not really)\b", "shake"), (r"\b(wow|whoa)\b", "jump"), (r"\b(clap|well done|bravo)\b", "clap")):
        if _has(pattern, low):
            out["action"] = action
            break
    out["rainbow"] = guess_rainbow(low) if not speaker_is_narrator or "rainbow" in low else ""
    # something to show: a list of colours, a colour with a thing, a counted thing, or a known thing
    words = re.findall(r"[a-z']+", low)
    colours = [w for w in words if w in CAT["colours"] and w not in ("light", "sky", "rainbow", "golden")]
    nouns = [w for w in words if w in NOUN_EMOJI or (w.endswith("s") and w[:-1] in NOUN_EMOJI)]
    noun = next((w if w in NOUN_EMOJI else w[:-1] for w in nouns if w not in colours), "")
    # a colour card belongs to a line that is about the colour ("Red! Like a yummy apple!"), not to a long
    # sentence that only mentions one ("...a little dinosaur lived in a green forest"); its picture is the
    # thing named after the colour word
    at = words.index(colours[0]) if colours else 0
    teaches = bool(colours) and (at < 3 or len(words) <= 9)
    colour_noun = next((w if w in NOUN_EMOJI else w[:-1] for w in words[at + 1:] if w in nouns and w not in colours), "") if colours else ""
    if not colour_noun and colours and colours.count(colours[0]) > 1 and colours[0] in NOUN_EMOJI:
        colour_noun = colours[0]                            # "Orange! Just like a juicy orange!"
    count = next((NUMBER_WORDS[w] for w in words if w in NUMBER_WORDS), 0)
    digit = re.search(r"\b([2-9]|1[0-2])\b", low)
    count = count or (int(digit.group(1)) if digit else 0)
    if len(dict.fromkeys(colours)) >= 3:
        out["show"] = {"item": "orb", "colors": list(dict.fromkeys(colours))[:10]}
    elif teaches and (kids or colour_noun):
        colour = colours[0]
        out["show"] = ({"emoji": NOUN_EMOJI[colour_noun], "label": colour.capitalize(), "color": colour}
                       if colour_noun and colour_noun != "rainbow" else {"item": "orb", "color": colour})
    elif noun and kids and 2 <= count <= 10 and noun != "rainbow":
        out["show"] = {"emoji": NOUN_EMOJI[noun], "count": count}
    elif noun and noun != "rainbow" and (speaker_is_narrator or kids):
        out["show"] = {"emoji": NOUN_EMOJI[noun]}
    if _has(r"\b(magic|magical|sparkle|shiny|glow)\b", low):
        out["effect"] = "sparkles"
    elif _has(r"\b(we did it|hooray|hurray|congratulations|happy birthday|celebrate)\b", low):
        out["effect"] = "confetti"
    elif _has(r"\b(i love|best friends?|friendship|hug)\b", low):
        out["effect"] = "hearts"
    elif _has(r"\b(great idea|i have an idea|i know!)\b", low):
        out["effect"] = "idea"
    elif _has(r"\b(sing|song|music|la la)\b", low):
        out["effect"] = "notes"
    if speaker_is_narrator:
        out["focus"] = next((n for n in names if re.search(r"\b%s\b" % re.escape(n.lower()), low)), "")
    return out


# ----------------------------------------------------------------------------- the script, with times
def gather(board, timeline, script, words, duration):
    """-> (lines, scenes, characters). lines: [{i, scene, speaker, text, start, end}], scenes: [{title, visual, onscreen}]."""
    duration = float(duration)
    if board and board.get("scenes"):
        scenes = [{"title": str(s.get("title") or ""), "visual": str(s.get("visual") or ""), "onscreen": str(s.get("onscreen") or ""),
                   "place": str(s.get("place") or ""), "time": str(s.get("time") or ""), "weather": str(s.get("weather") or "")}
                  for s in board["scenes"]]
        lines = [dict(l) for l in (timeline or [])]
        if not lines:                                    # another voice engine: spread the lines by their length
            flat = [{"scene": si, "speaker": l.get("speaker") or NARRATOR, "text": l.get("text") or ""}
                    for si, s in enumerate(board["scenes"]) for l in s.get("lines") or []]
            total = sum(len(l["text"]) + 12 for l in flat) or 1
            t = 0.0
            for l in flat:
                share = duration * (len(l["text"]) + 12) / total
                lines.append({**l, "start": t + 0.1, "end": t + share - 0.15})
                t += share
        for i, l in enumerate(lines):
            l["i"] = i
            l["scene"] = min(int(l.get("scene") or 0), len(scenes) - 1)
        return lines, scenes, [dict(c) for c in board.get("characters") or []]
    # a plain narration: sentences timed by the caption words, a new scene about every 18 seconds
    text = re.sub(r"\s+", " ", str(script or "")).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", text) if len(s.strip()) > 1] or ([text] if text else ["..."])
    counts = [max(1, len(s.split())) for s in sentences]
    total_words = sum(counts)
    stamps = [w for w in (words or []) if isinstance(w, dict) and "start" in w and "end" in w]
    lines, at = [], 0
    for i, (s, n) in enumerate(zip(sentences, counts)):
        if stamps:
            a = min(len(stamps) - 1, int(round(at * len(stamps) / total_words)))
            b = min(len(stamps) - 1, max(a, int(round((at + n) * len(stamps) / total_words)) - 1))
            start, end = float(stamps[a]["start"]), float(stamps[b]["end"])
        else:
            start, end = duration * at / total_words, duration * (at + n) / total_words - 0.1
        lines.append({"i": i, "speaker": NARRATOR, "text": s, "start": max(0.0, start), "end": max(start + 0.2, end)})
        at += n
    scene, scene_start = 0, 0.0
    for l in lines:
        if l["start"] - scene_start > 18 and l is not lines[0]:
            scene += 1
            scene_start = l["start"]
        l["scene"] = scene
    return lines, [{"title": "", "visual": "", "onscreen": ""} for _ in range(scene + 1)], []


# ----------------------------------------------------------------------------- asking the text AI
def _json_object(raw):
    m = re.search(r"\{.*\}", raw or "", re.S)
    data = json.loads(m.group(0) if m else raw)
    return data if isinstance(data, dict) else {}


def _listing(lines):
    return "\n".join(f'{l["i"] + 1}. [scene {l["scene"] + 1}] {l["speaker"]}: "{l["text"][:240]}"' for l in lines)


LINE_RULES = (
    'For each numbered line give an object with: "n" (the line number); "emotion" (the speaker\'s feeling), one of {emotions}; '
    '"action" (what the speaker\'s body does), one of {actions} or ""; "focus": for Narrator lines the name of the character the '
    'line is about, else ""; "enter": names of characters who walk in at this line (only characters who were not on stage yet); '
    '"show": null, or something that appears in the air next to the speaker: a picture card {{"emoji": "🍎", "label": "Red", '
    '"color": "red"}} (label = one or two words, or ""), or a card with a big number or word {{"text": "300,000 km/s", '
    '"label": "speed of light"}} (text = at most 14 characters, exactly as said in the line), or a 3D object '
    '{{"item": "orb", "color": "red"}} with item one of {items}; '
    'add "count": 2-10 to show several (counting) or "colors": ["red", "blue", ...] for several coloured copies; '
    '"effect": one of {effects} or ""; "rainbow": "on" when a rainbow appears at this line, "off" when it disappears, else "". '
    'Use "show" whenever a line names a colour, number, shape, animal, food or object the viewer should see; '
    'for an important number use the text card. '
    'Vary the actions; do not give every line an action.')


def ask_plan(google_client, title, audience, lines, scenes, characters, kids, batch=45):
    """The AI's creative choices, as {"cast": [...], "host": {...}, "scenes": [...], "lines": [...]} (possibly partly empty)."""
    rules = LINE_RULES.format(emotions=", ".join(CAT["emotions"]), actions=", ".join(CAT["actions"]),
                              items=", ".join(CAT["items"]), effects=", ".join(CAT["effects"]))
    cast_part = (
        'Give every character a body in "cast": {"name", "kind" (the closest of: ' + ", ".join(MAIN_KINDS) + '), "color" (main body '
        'colour word; for people the shirt colour), "color2" (belly or second colour, or ""), "eye" (eye colour or ""), "size" '
        '("small", "normal" or "big"), "extras" (any of: spikes, wings, horns, horn, spots, stripes, mane, antennae, shell, whiskers), '
        '"wear" (things like "red cap", "yellow helmet", "glasses", "blue scarf", "cape", "crown", "bow", "backpack", "orange vest"); '
        'for people also "hair" (colour) and "hairStyle" (short, long, ponytail, pigtails, bun, curly or bald)}.\n'
        "Characters:\n" + "\n".join(f'- {c.get("name")}: {str(c.get("look") or "no description")[:260]}' for c in characters)
        if characters else
        'Nobody appears in this script, so invent ONE friendly presenter who speaks the narration on screen: "host": {"kind" (one of: '
        + ", ".join(MAIN_KINDS) + '), "color", "color2", "eye", "wear": [...]}. Pick a presenter that fits the topic and the audience.')
    scene_part = (
        'For each scene in "scenes" give {"n" (scene number), "set" (one of: ' + ", ".join(sorted(CAT["sets"])) + '), "time" (morning, day, '
        'sunset or night), "weather" (clear, cloudy, rain, storm, snow or fog), "props" (up to 5 of: ' + ", ".join(PROPS) + '), '
        '"present" (names of the characters on stage in that scene, in the order they stand from left to right), "all_do" ("dance", '
        '"sing", "swim", "sleep" or "shiver" only when everybody keeps doing that for the whole scene, else "")}.\n'
        "Scenes:\n" + "\n".join(f'{i + 1}. "{s["title"] or "scene " + str(i + 1)}"' + (f' [place: {s["place"]}]' if s.get("place") else "") +
                                f': {(s["visual"] or "(no notes: choose from the lines)")[:420]}' for i, s in enumerate(scenes)))
    plan = {"cast": [], "host": None, "scenes": [], "lines": []}
    for start in range(0, len(lines), batch):
        part = lines[start:start + batch]
        if start == 0:
            prompt = (f'You are the animation director of the 3D cartoon video "{title}"' + (f" for {audience}" if audience else "") +
                      ". Turn the script into stage directions. Answer with ONE JSON object and nothing else: "
                      '{"cast": [...], "host": {...} or null, "scenes": [...], "lines": [...]}.\n\n' + cast_part + "\n\n" + scene_part +
                      "\n\n" + rules + "\n\nLines:\n" + _listing(part))
        else:
            prompt = (f'You are the animation director of the 3D cartoon video "{title}". Continue the stage directions for the next '
                      'lines. Answer with ONE JSON object and nothing else: {"lines": [...]}.\n'
                      f'Characters: {", ".join(c.get("name", "") for c in characters) or "one presenter"}.\n\n' + rules +
                      "\n\nLines:\n" + _listing(part))
        try:
            data = _json_object(google_client._generate_text(prompt, as_json=True))
        except Exception as e:  # noqa: BLE001 - any AI failure just means the word rules are used
            logging.warning(f"The animation director AI did not answer for lines {start + 1}+: {e}")
            continue
        if start == 0:
            plan["cast"] = data.get("cast") if isinstance(data.get("cast"), list) else []
            plan["host"] = data.get("host") if isinstance(data.get("host"), dict) else None
            plan["scenes"] = data.get("scenes") if isinstance(data.get("scenes"), list) else []
        if isinstance(data.get("lines"), list):
            plan["lines"].extend(x for x in data["lines"] if isinstance(x, dict))
    return plan


# ----------------------------------------------------------------------------- cleaning the plan
def _text(v, limit=40):
    return str(v or "").strip()[:limit]


def _clean_spec(ai, base):
    spec = dict(base)
    if not isinstance(ai, dict):
        return spec
    kind = resolve_kind(_text(ai.get("kind")))
    if kind and not base.get("sure") and (kind != "critter" or not base.get("kind")):
        spec["kind"] = kind                                  # a kind named in the script itself is kept
    for key in ("color", "color2", "eye", "hair", "skin"):
        if _text(ai.get(key)) and key not in base:           # what the script itself says wins over the AI
            spec[key] = _text(ai[key], 24)
    size = ai.get("size")
    if "size" not in base:
        spec["size"] = {"small": 0.9, "big": 1.2, "large": 1.2}.get(str(size).lower(), 1.0) if isinstance(size, str) else \
            min(1.4, max(0.7, float(size))) if isinstance(size, (int, float)) else 1.0
    extras = [EXTRA_WORDS.get(str(e).lower(), str(e).lower()) for e in ai.get("extras") or [] if isinstance(e, str)]
    spec["extras"] = list(dict.fromkeys([*base.get("extras", []), *[e for e in extras if e in set(EXTRA_WORDS.values()) | {"wings"}]]))[:5]
    wear = [_text(w, 30).lower() for w in ai.get("wear") or [] if isinstance(w, str) and str(w).split() and str(w).split()[-1].lower() in WEAR_WORDS]
    have = {w.split()[-1] for w in base.get("wear", [])}
    spec["wear"] = [*base.get("wear", []), *[w for w in wear if w.split()[-1] not in have]][:4]
    if _text(ai.get("hairStyle")).lower() in ("short", "long", "ponytail", "pigtails", "bun", "curly", "bald") and "hairStyle" not in base:
        spec["hairStyle"] = _text(ai["hairStyle"]).lower()
    return spec


# pictures that never belong on a card (weapons, drugs, drink, rude or scary signs), whatever the text AI suggests
_BAD_EMOJI = set("🗡⚔🔪🔫💣🧨🪓🏹🛡⛓🚬🍺🍻🍷🥂🥃🍸🍹🍾💊💉🩸☠💀👿😈👹👺🖕🍑🍆💋👙🔞🎰⚰🪦⚱🧟🧛🤬🤮💩")


def _clean_show(v):
    if not isinstance(v, dict):
        return None
    item = _text(v.get("item")).lower()
    out = {}
    if item in CAT["items"]:
        out["item"] = item
    elif _text(v.get("emoji"), 8) and not (set(_text(v.get("emoji"), 8)) & _BAD_EMOJI):
        out["emoji"] = _text(v.get("emoji"), 8)
    elif item in NOUN_EMOJI:
        out["emoji"] = NOUN_EMOJI[item]
    elif _text(v.get("text"), 40) and len(_text(v.get("text"), 40)) <= 16 and not (set(_text(v.get("text"), 40)) & _BAD_EMOJI):
        out["text"] = _text(v.get("text"), 16)
    else:
        return None
    if _text(v.get("label")) and ("emoji" in out or "text" in out):
        out["label"] = _text(v.get("label"), 22)
    if _text(v.get("color")):
        out["color"] = _text(v.get("color"), 24)
    colors = [_text(c, 24) for c in v.get("colors") or [] if isinstance(c, str) and c.strip()][:10] if isinstance(v.get("colors"), list) else []
    if len(colors) > 1 and "item" in out:
        out["colors"] = colors
    try:
        count = int(v.get("count") or 0)
    except (TypeError, ValueError):
        count = 0
    if 2 <= count <= 10:
        out["count"] = count
    return out


def make_plan(google_client, title, audience, lines, scenes, characters, kids, use_ai=True):
    """Word rules first, then the AI's choices on top where they are valid."""
    ai = ask_plan(google_client, title, audience, lines, scenes, characters, kids) if use_ai and google_client is not None else \
        {"cast": [], "host": None, "scenes": [], "lines": []}
    names = [c.get("name") for c in characters if c.get("name")]
    by_name = {str(c.get("name") or "").strip().lower(): c for c in ai.get("cast") or [] if isinstance(c, dict)}
    cast = {n: _clean_spec(by_name.get(n.lower()), guess_character(c)) for n, c in ((c.get("name"), c) for c in characters) if n}
    for spec in cast.values():
        spec.pop("sure", None)
    host = None
    if not cast:
        host = _clean_spec(ai.get("host"), {"extras": [], "wear": []})
        if not host.get("kind"):
            host["kind"] = "bear" if kids else "robot"
    plan_scenes, prev = [], None
    ai_scenes = {int(s.get("n") or i + 1): s for i, s in enumerate(ai.get("scenes") or []) if isinstance(s, dict) and str(s.get("n") or i + 1).isdigit()}
    for i, meta in enumerate(scenes):
        sc = guess_scene(meta, prev)
        a = ai_scenes.get(i + 1) or {}
        if resolve_set(_text(a.get("set"))):
            sc["set"] = resolve_set(_text(a.get("set")))
        if _text(a.get("time")).lower() in ("morning", "day", "sunset", "night"):
            sc["time"] = _text(a.get("time")).lower()
        if _text(a.get("weather")).lower() in ("clear", "cloudy", "rain", "storm", "snow", "fog"):
            sc["weather"] = _text(a.get("weather")).lower()
        # what the script itself says about the stage wins over every guess
        if resolve_set(_text(meta.get("place"))):
            sc["set"] = resolve_set(_text(meta.get("place")))
        if _text(meta.get("time")).lower() in ("morning", "day", "sunset", "night"):
            sc["time"] = _text(meta.get("time")).lower()
        if _text(meta.get("weather")).lower() in ("clear", "cloudy", "rain", "storm", "snow", "fog"):
            sc["weather"] = _text(meta.get("weather")).lower()
        extra = [_text(p, 24).lower() for p in a.get("props") or [] if isinstance(p, str)] if isinstance(a.get("props"), list) else []
        sc["props"] = list(dict.fromkeys([*sc["props"], *[p for p in extra if p in PROPS]]))[:7]
        if _text(a.get("all_do")).lower() in ("dance", "sing", "swim", "sleep", "shiver"):
            sc["all_do"] = _text(a.get("all_do")).lower()
        sc["present"] = [n for n in (next((x for x in names if x.lower() == str(p).strip().lower()), None)
                                     for p in (a.get("present") or []) if isinstance(p, str)) if n] if isinstance(a.get("present"), list) else []
        plan_scenes.append(sc)
        prev = sc
    ai_lines = {}
    for x in ai.get("lines") or []:
        try:
            ai_lines[int(x.get("n")) - 1] = x
        except (TypeError, ValueError):
            continue
    plan_lines = {}
    kinds_on_stage = {c.get("kind") for c in cast.values()} | ({host.get("kind")} if host else set())
    own_faces = {e for w, e in NOUN_EMOJI.items() if resolve_kind(w) in kinds_on_stage}
    for l in lines:
        narrator = l["speaker"] not in cast and l["speaker"] != GROUP
        d = guess_line(l["text"], narrator, kids, names)
        if d["show"] and d["show"].get("emoji") in own_faces and not d["show"].get("label"):
            d["show"] = None                                # no picture of a dinosaur next to the dinosaur itself
        a = ai_lines.get(l["i"]) or {}
        if _text(a.get("emotion")).lower() in CAT["emotions"]:
            d["emotion"] = _text(a.get("emotion")).lower()
        if "action" in a and (_text(a.get("action")).lower() in CAT["actions"] or not _text(a.get("action"))):
            d["action"] = _text(a.get("action")).lower()
        d["show"] = _clean_show(a.get("show")) or d["show"]
        if _text(a.get("effect")).lower() in CAT["effects"]:
            d["effect"] = _text(a.get("effect")).lower()
        if _text(a.get("rainbow")).lower() in ("on", "off"):
            d["rainbow"] = _text(a.get("rainbow")).lower()
        focus = next((n for n in names if n.lower() == _text(a.get("focus")).lower()), "")
        if focus:
            d["focus"] = focus
        if isinstance(a.get("enter"), list):
            d["enter"] = [n for n in (next((x for x in names if x.lower() == str(p).strip().lower()), None) for p in a["enter"]) if n]
        plan_lines[l["i"]] = d
    # the clock only runs forward inside one place: no sunset followed by midday in the same forest
    clock = {"morning": 0, "day": 1, "sunset": 2, "night": 3}
    for before, sc in zip(plan_scenes, plan_scenes[1:]):
        if sc.get("set") == before.get("set") and clock.get(sc.get("time"), 1) < clock.get(before.get("time"), 1) \
                and not (before.get("time") == "night" and sc.get("time") == "morning"):
            sc["time"] = before["time"]
    return {"cast": cast, "host": host, "scenes": plan_scenes, "lines": plan_lines, "ai_used": bool(ai.get("lines") or ai.get("cast") or ai.get("host"))}


# ----------------------------------------------------------------------------- the show
def _kind_flies(spec):
    return spec.get("kind") in CAT["fly"]


STYLES = ("3d", "toon")         # toon = the flat "2D cartoon" look (outlines, flat colours)


def build_show(lines, scenes, plan, duration, aspect="16:9", title="", kids=False, seed=1, style="3d", end_sign=""):
    duration = float(duration)
    portrait = str(aspect).startswith("9:16")
    width, height = (1080, 1920) if portrait else (1080, 1080) if str(aspect).startswith("1:1") else (1920, 1080)
    cast = dict(plan["cast"])
    host_mode = not cast
    if host_mode:
        cast = {HOST_ID: dict(plan.get("host") or {"kind": "robot"})}
    ids = {name: (HOST_ID if host_mode else slug(name)) for name in cast}
    show_cast = [{"id": ids[n], "name": n if not host_mode else "Presenter", **{k: v for k, v in spec.items() if v not in (None, "", [])}}
                 for n, spec in cast.items()]
    tracks = {c["id"]: {"on": [], "pos": [], "talk": [], "emo": [], "acts": [], "look": []} for c in show_cast}
    order = sorted({l["scene"] for l in lines})
    if not order:
        order = [0]
    first = {k: min((l["start"] for l in lines if l["scene"] == k), default=0.0) for k in order}
    bounds = {}
    for n, k in enumerate(order):
        t0 = 0.0 if n == 0 else max(0.0, first[k] - 0.35)
        t1 = max(0.0, first[order[n + 1]] - 0.35) if n + 1 < len(order) else duration + 2.0
        bounds[k] = (t0, max(t0 + 0.5, t1))
    names = list(cast)
    out_scenes, items, effects, signs, shots = [], [], [], [], []
    rainbow_on = False
    shot_n = 0
    stage_now = []
    place_seed = {}             # one place looks the same every time the story comes back to it
    things = {}                 # ...with the same things in it (the rainbow comes and goes, so it stays per scene)
    for sp in plan["scenes"]:
        things[sp["set"]] = list(dict.fromkeys([*things.get(sp["set"], []), *(p for p in sp.get("props", []) if p != "rainbow")]))[:8]
    for sp in plan["scenes"]:
        sp["props"] = things[sp["set"]] + (["rainbow"] if "rainbow" in sp.get("props", []) else [])

    def add_shot(t0, t1, kind, targets, **extra):
        nonlocal shot_n
        if t1 - t0 < 0.05:
            return
        prev = shots[-1] if shots else None
        if prev and not extra.get("establish") and abs(prev["t1"] - t0) < 0.01 and (
                (prev["type"] == kind and prev["targets"] == targets and not prev.get("establish")) or t1 - t0 < 1.3):
            prev["t1"] = t1
            return
        shot_n += 1
        shots.append({"t0": round(t0, 3), "t1": round(t1, 3), "type": kind, "targets": targets, "v": shot_n,
                      "stage": list(stage_now), **extra})

    for k in order:
        t0, t1 = bounds[k]
        sp = plan["scenes"][k] if k < len(plan["scenes"]) else guess_scene({})
        meta = scenes[k] if k < len(scenes) else {"title": "", "visual": "", "onscreen": ""}
        L = sorted((l for l in lines if l["scene"] == k), key=lambda l: l["start"])
        notes = meta.get("visual") or ""
        # ---- who is on stage, and who walks in later
        if host_mode:
            present, entering = [HOST_ID], {}
        else:
            speakers = [l["speaker"] for l in L if l["speaker"] in cast]
            mentioned = [n for n in names if re.search(r"\b%s\b" % re.escape(n.lower()), notes.lower())]
            focused = [plan["lines"][l["i"]]["focus"] for l in L if plan["lines"].get(l["i"], {}).get("focus")]
            present = list(dict.fromkeys([*[n for n in sp.get("present", []) if n in cast], *speakers, *focused, *mentioned]))
            if not present:
                present = names[:3]
            if any(l["speaker"] == GROUP for l in L) or re.search(r"\b(all|everyone|together|three characters|friends)\b", notes.lower()):
                present = list(dict.fromkeys([*present, *names]))
            present = present[:6]
            entering = {}
            for l in L:
                for n in plan["lines"].get(l["i"], {}).get("enter") or []:
                    if n in present and n not in entering:
                        entering[n] = l["start"]
            for n in present:
                if n not in entering and re.search(r"\b%s\b[^.]{0,40}\b(enters?|arrives?|comes? in|joins?|flies in|flies into|hops in|runs in|walks in|appears)\b"
                                                   % re.escape(n.lower()), notes.lower()):
                    own = next((l["start"] for l in L if l["speaker"] == n), None)
                    entering[n] = own if own is not None else t0 + (t1 - t0) * 0.35
            if len(entering) >= len(present):                 # somebody has to be there when the scene opens
                entering.pop(present[0], None)
        n_on = len(present)
        spacing = (1.8 if n_on <= 3 else 1.45) * (0.66 if portrait else 1.0)
        off_x = 4.4 if portrait else 7.6
        slot = {}
        for i, n in enumerate(present):
            cid = ids[n]
            spec = cast[n]
            x = round((i - (n_on - 1) / 2) * spacing, 3)
            z = -0.3 if (i % 2 and n_on > 2) else 0.0
            air = HOVER if _kind_flies(spec) else 0.0
            slot[n] = x
            tr = tracks[cid]
            if n in entering:
                te = max(t0 + 0.25, entering[n] - 1.6)
                side = -1 if x < 0 or (x == 0 and i % 2 == 0) else 1
                tr["on"].append({"t0": round(te, 3), "t1": round(t1, 3)})
                tr["pos"].append({"t": round(te, 3), "x": side * off_x, "z": z, "air": air + (1.3 if air else 0), "cut": True})
                tr["pos"].append({"t": round(te + 1.45, 3), "x": x, "z": z, "air": air})
            else:
                tr["on"].append({"t0": round(t0, 3), "t1": round(t1, 3)})
                tr["pos"].append({"t": round(t0, 3), "x": x, "z": z, "air": air, "cut": True})
        on_stage = [ids[n] for n in present]
        stage_now = on_stage
        ambient = scene_action(notes) or sp.get("all_do") or ""
        if ambient:
            for n_c, cid in enumerate(on_stage):
                tracks[cid]["acts"].append({"t0": round(t0 + 0.4 + 0.1 * n_c, 3), "t1": round(t1 - 0.3, 3), "name": ambient})
        # ---- rainbow
        scene_rainbow = guess_rainbow(f"{meta.get('title') or ''}. {notes}")
        if "rainbow" in sp.get("props", []) and scene_rainbow != "off" and not any(plan["lines"].get(l["i"], {}).get("rainbow") for l in L):
            scene_rainbow = scene_rainbow or "on"
        events, state0 = [], rainbow_on
        if scene_rainbow == "off":
            state0 = rainbow_on = False
        for l in L:
            r = plan["lines"].get(l["i"], {}).get("rainbow")
            if r == "on" and not rainbow_on:
                events.append({"t": round(l["start"] + 0.3, 3), "on": True})
                rainbow_on = True
            elif r == "off" and rainbow_on:
                events.append({"t": round(l["start"] + 0.3, 3), "on": False})
                rainbow_on = False
        if scene_rainbow == "on" and not rainbow_on and not events:
            events.append({"t": round(t0 + min(2.0, (t1 - t0) * 0.25), 3), "on": True})
            rainbow_on = True
        out_scenes.append({"t0": round(t0, 3), "t1": round(t1, 3), "set": sp["set"], "time": sp["time"], "weather": sp["weather"],
                           "props": [p for p in sp["props"] if p != "rainbow"], "seed": place_seed.setdefault(sp["set"], seed + k * 13),
                           "rainbow0": bool(state0), "rainbow": events})
        if events and events[0]["on"]:
            effects.append({"t": events[0]["t"] + 0.6, "name": "sparkles", "at": on_stage[len(on_stage) // 2] if on_stage else ""})
        if meta.get("onscreen"):
            signs.append({"t0": round(t0 + 0.6, 3), "t1": round(min(t0 + 4.8, t1 - 0.3), 3), "text": meta["onscreen"][:60]})
        elif k == order[0] and title and len(title) <= 60:
            signs.append({"t0": 0.7, "t1": round(min(4.4, t1 - 0.3), 3), "text": title})

        # ---- the lines
        for j, l in enumerate(L):
            P = plan["lines"].get(l["i"]) or guess_line(l["text"], True, kids)
            s, e = float(l["start"]), float(l["end"])
            nxt = L[j + 1]["start"] if j + 1 < len(L) else t1
            speaker = l["speaker"]
            if host_mode:
                who = [HOST_ID]
            elif speaker == GROUP:
                who = list(on_stage)
            elif speaker in cast and speaker in present:
                who = [ids[speaker]]
            else:
                who = []
            focus = ids.get(P.get("focus")) if P.get("focus") in present else None
            actors = who or ([focus] if focus else [])
            for cid in who:
                tracks[cid]["talk"].append({"t0": round(s, 3), "t1": round(e, 3)})
            for cid in actors:
                tracks[cid]["emo"].append({"t0": round(s - 0.1, 3), "t1": round(e + 0.45, 3), "name": P["emotion"]})
            mood = {"excited": "happy", "happy": "happy", "laughing": "happy", "proud": "happy", "love": "happy", "sad": "worried",
                    "scared": "worried", "worried": "worried", "surprised": "curious"}.get(P["emotion"])
            for cid in on_stage:
                if cid in actors:
                    continue
                if len(actors) == 1:
                    tracks[cid]["look"].append({"t0": round(s, 3), "t1": round(e + 0.2, 3), "to": actors[0]})
                if mood:
                    tracks[cid]["emo"].append({"t0": round(s + 0.25, 3), "t1": round(e + 0.3, 3), "name": mood})
            if len(who) == 1 and not host_mode:               # a speaker turns to the friend it names
                other = next((ids[n] for n in present if ids[n] != who[0] and re.search(r"\b%s\b" % re.escape(n.lower()), l["text"].lower())), None)
                if other:
                    tracks[who[0]]["look"].append({"t0": round(s, 3), "t1": round(min(e, s + 2.6), 3), "to": other})
            action = P.get("action") or ""
            if action and actors:
                a0 = s + 0.12
                a1 = e + 0.2 if action in LONG_ACTIONS else min(a0 + ACTION_SECONDS.get(action, 1.6), max(a0 + 0.9, e + 0.5))
                for n_actor, cid in enumerate(actors):
                    d = 0.12 * n_actor if len(actors) > 1 else 0
                    tracks[cid]["acts"].append({"t0": round(a0 + d, 3), "t1": round(min(a1 + d, nxt + 0.4), 3), "name": action})
            elif not who and on_stage and e - s > 3.5:        # a long narrator line: somebody moves a little
                picks = ["look_around", "hop", "wiggle", "nod", "wave"]
                for n_c, cid in enumerate(on_stage[:3]):
                    a0 = s + (e - s) * (0.2 + 0.27 * n_c)
                    name = picks[(l["i"] + n_c) % len(picks)]
                    tracks[cid]["acts"].append({"t0": round(a0, 3), "t1": round(a0 + ACTION_SECONDS.get(name, 1.4), 3), "name": name})
            show = P.get("show")
            if show:
                many = len(show.get("colors") or []) or int(show.get("count") or 1)
                it1 = min(e + 0.8, t1 - 0.1, s + (8.5 if many > 1 else 6.0))
                if j + 1 < len(L) and (plan["lines"].get(L[j + 1]["i"]) or {}).get("show"):
                    it1 = min(it1, L[j + 1]["start"] + 0.15)
                new_item = {"t0": round(s + 0.3, 3), "t1": round(max(s + 1.0, it1), 3), "item": show.get("item", ""),
                            "emoji": show.get("emoji", ""), "text": show.get("text", ""), "label": show.get("label", ""),
                            "color": show.get("color", ""),
                            "colors": show.get("colors") or [], "count": many, "near": actors[0] if len(actors) == 1 else ""}
                same = items and all(items[-1][k] == new_item[k] for k in ("item", "emoji", "text", "label", "color", "colors", "near"))
                if same and new_item["t0"] - items[-1]["t1"] < 1.2:
                    items[-1]["t1"] = new_item["t1"]        # the same thing again: it simply stays in the air
                else:
                    items.append(new_item)
                if len(actors) == 1 and not action:
                    tracks[actors[0]]["acts"].append({"t0": round(s + 0.2, 3), "t1": round(min(e, s + 2.4), 3), "name": "hold"})
            if P.get("effect"):
                effects.append({"t": round(s + 0.25, 3), "name": P["effect"], "at": actors[0] if actors else (on_stage[0] if on_stage else "")})
            # ---- camera
            c0 = t0 if j == 0 else s - 0.18
            c1 = (L[j + 1]["start"] - 0.18) if j + 1 < len(L) else t1
            many_items = bool(show) and (len(show.get("colors") or []) > 1 or int(show.get("count") or 1) > 1)
            if j == 0 and not who:
                if c1 - c0 > 8 and focus:
                    add_shot(c0, c0 + (c1 - c0) * 0.55, "wide", on_stage, establish=True)
                    add_shot(c0 + (c1 - c0) * 0.55, c1, "single", [focus])
                else:
                    add_shot(c0, c1, "wide", on_stage, establish=True)
                continue
            if j == 0:
                est = min(1.8, max(1.1, (c1 - c0) * 0.3), (c1 - c0) * 0.5)
                add_shot(c0, c0 + est, "wide", on_stage, establish=True)
                c0 += est
            if P.get("rainbow") == "on" or (many_items and len(on_stage) > 1):
                add_shot(c0, c1, "sky" if P.get("rainbow") == "on" else "group", on_stage)
            elif len(who) > 1:
                add_shot(c0, c1, "group", on_stage)
            elif len(who) == 1:
                if host_mode and c1 - c0 > 7.5:
                    half = c0 + (c1 - c0) * 0.5
                    add_shot(c0, half, "show" if show else "single", who)
                    add_shot(half, c1, "show" if show else "wide", who)
                else:
                    add_shot(c0, c1, "show" if show else "single", who)
            elif focus:
                add_shot(c0, c1, "show" if show else "single", [focus])
            else:
                add_shot(c0, c1, "group" if l["i"] % 2 else "wide", on_stage)
        if not L:
            add_shot(t0, t1, "wide", on_stage, establish=True)
    shots = _split_long(shots)
    if end_sign and duration > 12:                        # closing words of a film ("The End")
        signs = [s for s in signs if s["t1"] <= duration - 3.4]
        signs.append({"t0": round(duration - 3.2, 3), "t1": round(duration + 1.5, 3), "text": str(end_sign)[:40]})
    for tr in tracks.values():
        for key in ("on", "talk", "emo", "acts", "look"):
            tr[key].sort(key=lambda x: x["t0"])
        tr["pos"].sort(key=lambda x: x["t"])
    return {"fps": FPS, "width": width, "height": height, "duration": round(duration, 3), "title": title, "cast": show_cast,
            "scenes": out_scenes, "chars": tracks, "items": items, "effects": effects, "signs": signs, "shots": shots,
            "host_mode": host_mode, "style": style if style in STYLES else "3d"}


def _split_long(shots, longest=7.0):
    """No shot stays on screen for too long: long ones alternate between a close and a wider view."""
    many = {"single": "group", "show": "show", "two": "group", "group": "wide", "wide": "group", "sky": "group"}
    alone = {"single": "wide", "show": "show", "two": "single", "group": "single", "wide": "single", "sky": "wide"}
    out = []
    for s in shots:
        stage = s.pop("stage", None) or []
        length = s["t1"] - s["t0"]
        if length <= longest:
            out.append(s)
            continue
        swap = many if len(stage) > 1 else alone
        parts = max(2, int(round(length / 5.0)))
        for i in range(parts):
            p = dict(s, t0=round(s["t0"] + length * i / parts, 3), t1=round(s["t0"] + length * (i + 1) / parts, 3), v=s["v"] * 7 + i)
            if i:
                p.pop("establish", None)
            if i % 2:
                p["type"] = swap.get(s["type"], s["type"])
                if p["type"] in ("group", "wide") and stage:
                    p["targets"] = list(stage)
            out.append(p)
    return out


def describe(show):
    """One line for the job log: who and where."""
    cast = ", ".join(f'{c["name"]} ({c.get("color", "")} {c["kind"]})'.replace("( ", "(") for c in show["cast"])
    places = ", ".join(dict.fromkeys(s["set"] for s in show["scenes"]))
    return f"{cast} in {places}"
