"""Script Director: understand whatever the user pasted and turn it into a storyboard.

People paste three kinds of text into the studio:

  1. plain narration       -> spoken as it is (handled by speech_text.clean_for_speech)
  2. a directed script     -> scenes with picture notes and "Narrator:" / character lines.
                              ONLY the lines are spoken. Everything else ("Act as a director",
                              "VIDEO REQUIREMENTS", "Animation style: ...", "Use a slow tone") is
                              a direction: it steers the pictures and voices and is never read aloud.
  3. a prompt / brief      -> instructions with no lines at all ("Create a 60 second video about ...").
                              The AI writer turns it into a directed script first.

A storyboard is a plain dict:
  {"mode": "directed" | "plain" | "brief", "title", "style", "audience", "kids", "aspect", "language",
   "characters": [{"name", "look", "gender", "child"}],
   "scenes": [{"title", "visual", "onscreen", "lines": [{"speaker", "text"}]}]}
"""
import json
import logging
import re

NARRATOR = "Narrator"
GROUP = "Everyone"

_NARRATOR_LABELS = re.compile(
    r"^(?:voice[\s-]?over(?:\s+(?:script|text|narration))?|vo|v\.o\.?|narrat(?:or|ion)(?:\s+voice)?|"
    r"spoken(?:\s+text)?|audio\s+script|voice\s+script|script|host|presenter|speaker|announcer|storyteller)$", re.I)
_GROUP_LABELS = re.compile(
    r"^(?:all|everyone|everybody|together|both|all\s+together|all\s+(?:the\s+)?(?:characters|friends|kids|children|"
    r"three|four|of\s+them)(?:\s+together)?|the\s+(?:friends|group|team|kids|children)|chorus|crowd)$", re.I)
# Labels whose text describes the picture.
_VISUAL_LABELS = re.compile(
    r"^(?:visuals?|scene(?:\s+description)?|shot|camera|action|setting|location|background|animation|b[\s-]?roll|"
    r"footage|image|picture|video|what\s+we\s+see|on\s+screen|description|visual\s+description)$", re.I)
_ONSCREEN_LABELS = re.compile(
    r"^(?:on[\s-]?screen\s+text|text\s+on\s+screen|screen\s+text|text\s+overlay|overlay(?:\s+text)?|title\s+card|"
    r"caption|lower\s+third|super)$", re.I)
_STYLE_LABELS = re.compile(r"^(?:animation|visual|art|video|illustration|drawing|picture|image)?\s*styles?$", re.I)
_CHARACTER_SECTION = re.compile(r"^(?:the\s+|main\s+|key\s+)?(?:characters?|cast)(?:\s+(?:list|descriptions?|details|sheet))?$", re.I)
_SCENE_HEADING = re.compile(
    r"^(?:scene|shot|segment|part|chapter|act|clip|slide)\s*#?\s*(\d{1,3})\b\s*[-–—:.|]?\s*(.*)$", re.I)
_LABEL = re.compile(
    r"^(?P<label>[A-Za-z][\w'’.&/ -]{0,48}?)\s*(?:\((?P<note>[^)]{0,90})\))?\s*[:：]\s*(?P<rest>.*)$")
_QUOTES_OPEN, _QUOTES_CLOSE = "\"“«'‘", "\"”»'’"
_TIME_NOTE = re.compile(r"\(?\s*\d{1,2}:\d{2}\s*(?:[-–—]|to)\s*\d{1,2}:\d{2}\s*\)?")
_INSTRUCTION_START = re.compile(
    r"^\W*(?:act\s+as|you\s+are\s+an?|as\s+an?\s+(?:professional|expert)|create|generate|make|produce|write|design|"
    r"build|develop)\b[^.\n]{0,200}\b(?:video|animation|animated|film|movie|short|reel|clip|cartoon|explainer|story)", re.I)
_SPEC_LABELS = re.compile(
    r"^(?:aspect\s+ratio|duration|video\s+duration|length|target\s+audience|audience|resolution|fps|frame\s+rate|"
    r"tone|mood|language|visual\s+quality|format|platform|genre|music|audio|voice|voice[\s-]?over\s+style|title)$", re.I)
_SECTION_WORDS = re.compile(
    r"requirements?|quality\s+control|final\s+objective|objective|cinematography|sound\s+design|instructions?|"
    r"negative\s+prompt|guidelines?|constraints?|deliverables?|output|consistency|notes?|technical|specifications?", re.I)
_IMPERATIVE = re.compile(
    r"^(?:use|ensure|do\s+not|don't|never|no|add|include|keep|maintain|show|avoid|make\s+sure|synchroni[sz]e|"
    r"must|should|always)\b", re.I)


# --------------------------------------------------------------------------- line helpers
def _prep(raw):
    """Return (text, is_heading, is_bullet) with markdown decoration removed."""
    line = raw.strip()
    heading = bool(re.match(r"^#{1,6}\s*\S", line))
    line = re.sub(r"^#{1,6}\s*", "", line)
    line = re.sub(r"^>+\s*", "", line)
    bullet = bool(re.match(r"^(?:[-*•+–]|\d{1,2}[.)])\s+", line))
    line = re.sub(r"^(?:[-*•+–]|\d{1,2}[.)])\s+", "", line)
    line = re.sub(r"\*\*|__|`", "", line)
    line = re.sub(r"(?<!\w)[*_]([^*_\n]+)[*_](?!\w)", r"\1", line)
    return line.strip(), heading, bullet


def _unquote(text):
    text = text.strip()
    while len(text) >= 2 and text[0] in _QUOTES_OPEN and text[-1] in _QUOTES_CLOSE:
        text = text[1:-1].strip()
    if text[:1] in "\"“«" and not re.search(r"[\"”»]", text[1:]):
        text = text[1:].strip()
    if text[-1:] in "\"”»" and not re.search(r"[\"“«]", text[:-1]):
        text = text[:-1].strip()
    return text


def _is_quoted(text):
    text = text.strip()
    return len(text) > 2 and text[0] in "\"“«" and text.rstrip(" .")[-1:] in "\"”»"


def _starts_quote(text):
    return text.strip()[:1] in "\"“«"


def _clean_spoken(text):
    """Dialogue text as the voice should say it: no quotes, notes in brackets, emojis or markdown."""
    from server.core.speech_text import _clean_line
    return _clean_line(_unquote(text))


def _looks_like_section(text, heading):
    """'VIDEO REQUIREMENTS:', '## Main story and script', 'QUALITY CONTROL' ..."""
    bare = text.rstrip(":：").strip()
    if not bare or len(bare) > 70 or len(bare.split()) > 9:
        return False
    if heading:
        return True
    letters = [c for c in bare if c.isalpha()]
    return len(letters) >= 3 and all(c.isupper() for c in letters) and (text.endswith((":", "：")) or len(bare.split()) >= 2)


def _name_key(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


# --------------------------------------------------------------------------- parser
def analyse(text, known_speakers=()):
    """Parse a pasted script. Never calls the internet; see prepare() for the AI step.
    known_speakers: names that are certainly speaker labels (e.g. from an earlier pass)."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    raw_lines = text.split("\n")
    lines = [_prep(l) for l in raw_lines]

    sb = {"mode": "plain", "title": "", "style": "", "audience": "", "kids": False, "aspect": "", "language": "",
          "duration_hint": "", "characters": [], "scenes": [], "notes": []}

    # ---- pass 1: characters, title and settings (they can come before or after the story)
    _read_settings(lines, sb)
    known = {_name_key(c["name"]): c["name"] for c in sb["characters"]}
    for name in known_speakers or ():
        if str(name).strip() and not _NARRATOR_LABELS.match(str(name).strip()):
            known.setdefault(_name_key(name), str(name).strip())

    # ---- pass 2: scenes and spoken lines
    scenes, current = [], None
    pending = None           # speaker waiting for its (quoted) text on the next lines
    pending_blank = 0
    pending_filled = False   # the waiting speaker already got text
    quote_open = False       # inside a quoted speech that runs over several paragraphs
    in_scene_area = False    # True once the first scene heading was seen
    silent_block = False     # inside "On-screen text:" / "Sound:" block until a blank line
    section_is_story = True  # False inside sections like "QUALITY CONTROL:"
    spoken_labels = 0

    def scene():
        nonlocal current
        if current is None:
            current = {"title": "", "visual": "", "onscreen": "", "lines": []}
            scenes.append(current)
        return current

    def say(speaker, content):
        nonlocal pending_filled, quote_open
        raw_content = content.strip()
        if raw_content[:1] in "\"“«" and raw_content.count('"') % 2 == 1 or (
                raw_content[:1] in "“«" and not re.search(r"[”»]", raw_content)):
            quote_open = True
        elif quote_open and re.search(r"[\"”»][.!?]?$", raw_content):
            quote_open = False
        content = _clean_spoken(content)
        if not content:
            return
        pending_filled = True
        sc = scene()
        if sc["lines"] and sc["lines"][-1]["speaker"] == speaker and sc["lines"][-1].get("_open"):
            sc["lines"][-1]["text"] += " " + content
        else:
            sc["lines"].append({"speaker": speaker, "text": content, "_open": True})

    def close_line():
        if current and current["lines"]:
            current["lines"][-1].pop("_open", None)

    def next_text(i):
        """The next non-empty line after line i (after markdown clean-up), or ''."""
        for j in range(i + 1, min(i + 4, len(lines))):
            if lines[j][0]:
                return lines[j][0]
        return ""

    for i, ((line, heading, bullet), raw) in enumerate(zip(lines, raw_lines)):
        if not line:
            pending_blank += 1
            # A label may be followed by one empty line before its text; after the text, an empty line ends it.
            if pending and not quote_open and (pending_blank > 1 or pending_filled):
                pending = None
            silent_block = False
            close_line()
            continue

        m_scene = _SCENE_HEADING.match(line)
        if m_scene and len(line) < 140 and not re.search(r"[.!?]\s*$", _TIME_NOTE.sub("", line).strip() or "x"):
            close_line()
            title = _TIME_NOTE.sub("", m_scene.group(2)).strip(" -–—:.|()")
            current = {"title": title[:120], "visual": "", "onscreen": "", "lines": []}
            scenes.append(current)
            in_scene_area, section_is_story, pending, silent_block = True, True, None, False
            pending_blank, quote_open = 0, False
            continue

        if re.match(r"^\s*([-*_=])\1{2,}\s*$", raw):
            continue

        m = _LABEL.match(line)
        label = re.sub(r"\s+", " ", m.group("label")).strip(" .") if m else ""
        rest = m.group("rest").strip() if m else ""
        words = len(label.split())
        key = _name_key(label)

        # ---- 1. a label we know is spoken
        speaker = None
        quoted = _starts_quote(rest) if rest else _starts_quote(next_text(i))
        # Inside "MAIN CHARACTERS:" or "AUDIO:" a line such as "Toto: a tiny yellow dinosaur" or
        # "Narrator: warm voice" describes; it is speech only when the words are in quotes.
        if m and words <= 5 and (section_is_story or quoted):
            look = next((c.get("look", "") for c in sb["characters"] if _name_key(c["name"]) == key), "")
            describes = bool(rest and not quoted and look and _name_key(rest)[:40] == _name_key(look)[:40])
            if _NARRATOR_LABELS.match(label):
                speaker = NARRATOR
            elif _GROUP_LABELS.match(label) and (_starts_quote(rest) or (not rest and _starts_quote(next_text(i)))):
                speaker = GROUP
            elif key in known and not describes:
                speaker = known[key]
            elif describes:
                pass
            elif words <= 2 and key.split(" ")[0] in known:
                speaker = known[key.split(" ")[0]]
            elif (words <= 4 and not bullet and not _SPEC_LABELS.match(label) and not _STYLE_LABELS.match(label)
                  and not _VISUAL_LABELS.match(label) and not _ONSCREEN_LABELS.match(label)
                  and (_starts_quote(rest) if rest else _starts_quote(next_text(i)))
                  and (in_scene_area or spoken_labels or not rest)):
                # "Mystery Name:" followed by a quoted line is a character we were not told about.
                name = label.title() if label.isupper() else label
                known.setdefault(key, name)
                speaker = known[key]
        if speaker:
            close_line()
            spoken_labels += 1
            pending, pending_blank, silent_block, pending_filled, quote_open = speaker, 0, False, False, False
            if rest:
                say(speaker, rest)
            continue

        # ---- 2. picture notes and on-screen text
        if m and words <= 5 and _VISUAL_LABELS.match(label):
            close_line()
            pending, silent_block, quote_open = None, False, False
            if rest and (in_scene_area or current is not None or spoken_labels):
                sc = scene()
                sc["visual"] = (sc["visual"] + " " + _TIME_NOTE.sub("", rest)).strip()
            elif not rest:
                pending = "__visual__"
                pending_blank, pending_filled = 0, False
            continue
        if m and words <= 5 and _ONSCREEN_LABELS.match(label):
            close_line()
            pending, silent_block, quote_open = None, True, False
            if rest and current is not None:
                current["onscreen"] = _unquote(rest)[:120]
                silent_block = False
            elif not rest:
                pending = "__onscreen__"
                pending_blank, pending_filled = 0, False
            continue

        # ---- 3. section titles: "VIDEO REQUIREMENTS:", "## Story", "QUALITY CONTROL"
        if _looks_like_section(line, heading):
            close_line()
            pending, silent_block, quote_open = None, False, False
            bare = line.rstrip(":：").strip()
            story = bool(re.search(r"\b(?:story|script|scenes?|storyboard|screenplay|narration|dialogue)\b", bare, re.I))
            section_is_story = story and not _SECTION_WORDS.search(bare)
            if not section_is_story:
                current = None
            continue

        # ---- 4. any other "Label: value" is a direction (Sound:, Music:, Duration:, Tone: ...)
        if m and words <= 5:
            pending, quote_open = None, False
            silent_block = not rest
            close_line()
            continue

        # ---- 5. ordinary text
        if pending == "__visual__":
            sc = scene()
            sc["visual"] = (sc["visual"] + " " + _TIME_NOTE.sub("", line)).strip()
            pending_blank, pending_filled = 0, True
            continue
        if pending == "__onscreen__":
            if current is not None and not current["onscreen"]:
                current["onscreen"] = _unquote(line)[:120]
            pending_blank, pending_filled = 0, True
            continue
        if pending:
            say(pending, line)
            pending_blank = 0
            continue
        if silent_block or not section_is_story:
            continue
        note = line[1:-1].strip() if re.fullmatch(r"[\[(（].{3,400}[\])）]", line) else _TIME_NOTE.sub("", line).strip()
        if in_scene_area and current is not None:
            if _is_quoted(line) and len(line.split()) >= 3:
                say(NARRATOR, line)          # a quoted paragraph inside a scene is narration
                close_line()
                spoken_labels += 1
            else:
                current["visual"] = (current["visual"] + " " + note).strip()
            continue
        if spoken_labels and not in_scene_area and not bullet:
            # A script without "Scene 1" headings: a stage direction after some lines starts the next scene.
            if current is None or current["lines"]:
                current = {"title": "", "visual": note, "onscreen": "", "lines": []}
                scenes.append(current)
            else:
                current["visual"] = (current["visual"] + " " + note).strip()
            continue
        sb["notes"].append(line)

    for sc in scenes:
        for ln in sc["lines"]:
            ln.pop("_open", None)
        sc["visual"] = re.sub(r"\s+", " ", sc["visual"]).strip()[:900]
    scenes = [sc for sc in scenes if sc["lines"] or sc["visual"]]
    spoken = sum(len(sc["lines"]) for sc in scenes)

    # Characters that speak but were never described still need an entry (for a voice).
    described = {_name_key(c["name"]) for c in sb["characters"]}
    for sc in scenes:
        for ln in sc["lines"]:
            if ln["speaker"] not in (NARRATOR, GROUP) and _name_key(ln["speaker"]) not in described:
                described.add(_name_key(ln["speaker"]))
                sb["characters"].append({"name": ln["speaker"], "look": "", "gender": "", "child": False})

    score = instruction_score(text)
    sb["instruction_score"] = score
    directed = spoken >= 1 and spoken_labels >= 1 and (
        len(scenes) >= 1 and (in_scene_area or score >= 2 or any(sc["visual"] for sc in scenes) or spoken_labels >= 2))
    # "strong": the text clearly separates directions from speech (scene headings, picture notes, instructions)
    sb["strong"] = bool(directed and (in_scene_area or score >= 2 or any(sc["visual"] for sc in scenes)))
    if directed:
        sb["mode"] = "directed"
        # visual-only scenes (no line) hand their picture notes to the neighbour so nothing is lost
        merged = []
        for sc in scenes:
            if not sc["lines"] and merged:
                merged[-1]["visual"] = (merged[-1]["visual"] + " " + sc["visual"]).strip()[:900]
            elif not sc["lines"]:
                merged.append(sc)
            else:
                if merged and not merged[-1]["lines"]:
                    sc["visual"] = (merged[-1]["visual"] + " " + sc["visual"]).strip()[:900]
                    sc["title"] = sc["title"] or merged[-1]["title"]
                    merged.pop()
                merged.append(sc)
        sb["scenes"] = [sc for sc in merged if sc["lines"]]
    elif score >= 4:
        sb["mode"] = "brief"
        sb["scenes"] = []
    else:
        sb["mode"] = "plain"
        sb["scenes"] = []
    if not sb["title"]:
        sb["title"] = _guess_title(lines)
    sb["title"] = _title_case(sb["title"])
    sb.pop("notes", None)
    sb["speakers"] = speakers(sb)
    sb["spoken_words"] = len(spoken_script(sb, labels=False).split())
    sb["estimated_seconds"] = int(round(sb["spoken_words"] / 2.35 + 0.4 * spoken)) if sb["spoken_words"] else 0
    return sb


def _read_settings(lines, sb):
    """Title, style, audience, aspect and the character sheet."""
    in_chars, pending_char, expect_title = False, None, False
    for line, heading, bullet in lines:
        if not line:
            continue
        if expect_title:
            expect_title = False
            if len(line) < 160:
                sb["title"] = _unquote(line).strip(" .")[:140]
                continue
        m_title = re.search(r"\btitled?\b\s*[:\-–]?\s*[\"“«]([^\"”»]{3,140})[\"”»]", line, re.I)
        if m_title and not sb["title"]:
            sb["title"] = m_title.group(1).strip(" .")
        elif re.search(r"\b(?:titled|called|named)\s*[:：]\s*$", line, re.I) and not sb["title"]:
            expect_title = True
        m = _LABEL.match(line)
        label = re.sub(r"\s+", " ", m.group("label")).strip(" .") if m else ""
        rest = (m.group("rest").strip() if m else "")
        if _SCENE_HEADING.match(line):
            in_chars, pending_char = False, None
            continue
        if _looks_like_section(line, heading) and not (in_chars and len(line.split()) <= 3 and not line.endswith(":")):
            in_chars = bool(_CHARACTER_SECTION.match(line.rstrip(":：").strip()))
            pending_char = None
            continue
        if m and rest:
            if _STYLE_LABELS.match(label) and not sb["style"]:
                sb["style"] = rest.rstrip(".")[:300]
            elif re.match(r"^(?:target\s+)?audience$", label, re.I):
                sb["audience"] = rest.rstrip(".")[:200]
            elif re.match(r"^aspect\s+ratio$", label, re.I):
                found = re.search(r"\b(16:9|9:16|1:1)\b", rest)
                sb["aspect"] = found.group(1) if found else ""
            elif re.match(r"^language$", label, re.I):
                sb["language"] = rest.rstrip(".")[:60]
            elif re.match(r"^(?:video\s+)?(?:duration|length)$", label, re.I):
                sb["duration_hint"] = rest.rstrip(".")[:80]
            elif re.match(r"^(?:video\s+)?title$", label, re.I) and not sb["title"]:
                sb["title"] = _unquote(rest).strip(" .")[:140]
        if in_chars:
            if m and rest and len(label.split()) <= 3 and not _SPEC_LABELS.match(label):
                _add_character(sb, label, rest)          # "Toto: a tiny yellow dinosaur"
                pending_char = None
            elif re.match(r"^[A-Z][\w'’ -]{0,30}\s+[–—-]\s+\S", line) and len(line.split(" ")[0]) <= 20:
                name, look = re.split(r"\s+[–—-]\s+", line, maxsplit=1)
                _add_character(sb, name, look)
                pending_char = None
            elif len(line.split()) <= 4 and len(line) <= 40 and not re.search(r"[.!?,]$", line):
                pending_char = line.rstrip(":：")
            elif pending_char:
                _add_character(sb, pending_char, line)
                pending_char = None
    blob = " ".join(l for l, _, _ in lines[:60]).lower() + " " + sb["audience"].lower()
    sb["kids"] = bool(re.search(r"\b(?:children|kids?|toddlers?|preschool\w*|nursery|aged?\s+[2-8]\b|ages?\s+[2-8]\b)", blob))


def _add_character(sb, name, look):
    name = re.sub(r"\s+", " ", name).strip(" .:-–—")
    name = name.title() if name.isupper() else name
    if not name or len(name) > 40 or any(_name_key(c["name"]) == _name_key(name) for c in sb["characters"]):
        return
    look = re.sub(r"\s+", " ", look).strip()
    low = " " + look.lower() + " "
    gender = "male" if re.search(r"\b(?:he|his|him|boy|man|father|dad|brother|king|prince|grandpa)\b", low) else \
        "female" if re.search(r"\b(?:she|her|girl|woman|mother|mom|mum|sister|queen|princess|grandma)\b", low) else ""
    child = bool(re.search(r"\b(?:baby|little|tiny|small|young|kid|child|toddler|cub|puppy|kitten|chick|boy|girl)\b", low))
    # The first sentence is how the character looks; later ones are usually personality.
    first = re.split(r"(?<=[.!?])\s+", look)[0]
    sb["characters"].append({"name": name, "look": (first if len(first) > 25 else look)[:260].rstrip("."),
                             "gender": gender, "child": child})


_SMALL_WORDS = {"a", "an", "and", "the", "of", "in", "on", "to", "for", "at", "by", "with", "or", "from", "vs"}


def _title_case(title):
    """'THE LITTLE DINOSAUR AND THE RAINBOW' -> 'The Little Dinosaur and the Rainbow' (other titles stay as written)."""
    title = str(title or "").strip()
    if not title or not title.isupper():
        return title
    words = title.split()
    out = []
    for i, word in enumerate(words):
        low = word.lower()
        if i and low in _SMALL_WORDS:
            out.append(low)
        elif any(ch.isdigit() for ch in word) or len(word) <= 2 and low not in _SMALL_WORDS and not low.isalpha():
            out.append(word)
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


def _guess_title(lines):
    """A markdown heading, or a line in CAPITALS standing alone near the top, is the title."""
    def without_prompt_word(text):
        return re.sub(r"^(?:ai\s+)?(?:video\s+)?(?:generation\s+)?prompt\s*[:\-–]\s*", "", text, flags=re.I).strip()
    seen = 0
    for line, heading, bullet in lines:
        if not line:
            continue
        seen += 1
        if seen > 12:
            break
        if heading and 3 < len(line) < 120:
            return without_prompt_word(line)
        bare = _unquote(line).strip()
        letters = [c for c in bare if c.isalpha()]
        if (not bullet and len(letters) >= 6 and all(c.isupper() for c in letters) and 2 <= len(bare.split()) <= 14
                and len(bare) < 120 and not bare.endswith((":", "："))
                and not _SCENE_HEADING.match(bare) and not _CHARACTER_SECTION.match(bare)):
            title = without_prompt_word(bare)
            if title and not _SECTION_WORDS.search(title):
                return title
    return ""


def instruction_score(text):
    """How much the text reads like instructions to a film maker instead of words to speak."""
    score = 0.0
    if _INSTRUCTION_START.search(text[:400]):
        score += 3
    sections = specs = imperatives = 0
    for raw in text.split("\n"):
        line, heading, bullet = _prep(raw)
        if not line:
            continue
        if _looks_like_section(line, heading) and _SECTION_WORDS.search(line):
            sections += 1
        m = _LABEL.match(line)
        if m and (_SPEC_LABELS.match(m.group("label").strip()) or _STYLE_LABELS.match(m.group("label").strip())):
            specs += 1
        if bullet and _IMPERATIVE.match(line):
            imperatives += 1
    return score + min(6, sections * 2) + min(4, specs) + min(3, imperatives * 0.5)


# --------------------------------------------------------------------------- using a storyboard
def speakers(sb):
    seen = []
    for sc in sb.get("scenes") or []:
        for ln in sc.get("lines") or []:
            if ln["speaker"] not in seen:
                seen.append(ln["speaker"])
    return seen


def flat_lines(sb):
    """[{scene, speaker, text}] in speaking order."""
    out = []
    for i, sc in enumerate(sb.get("scenes") or []):
        for ln in sc.get("lines") or []:
            if (ln.get("text") or "").strip():
                out.append({"scene": i, "speaker": ln["speaker"], "text": ln["text"].strip()})
    return out


def spoken_script(sb, labels=True):
    """The words the voices say. With labels: 'Toto: Wow!' per line (only when there is more than one voice)."""
    lines = flat_lines(sb)
    many = len({l["speaker"] for l in lines}) > 1
    return "\n".join(f"{l['speaker']}: {l['text']}" if (labels and many) else l["text"] for l in lines)


# Free Microsoft voices that sound right for cartoon characters. (voice, pitch, rate)
_CHILD_FEMALE = [("en-US-AnaNeural", "+0Hz", "+0%"), ("en-GB-MaisieNeural", "+0Hz", "+0%"),
                 ("en-US-JennyNeural", "+35Hz", "+4%"), ("en-AU-NatashaNeural", "+30Hz", "+4%")]
_CHILD_MALE = [("en-US-EricNeural", "+45Hz", "+6%"), ("en-GB-ThomasNeural", "+40Hz", "+5%"),
               ("en-US-RogerNeural", "+55Hz", "+8%"), ("en-AU-WilliamMultilingualNeural", "+45Hz", "+6%")]
_ADULT_FEMALE = [("en-US-AvaNeural", "+0Hz", "+0%"), ("en-GB-SoniaNeural", "+0Hz", "+0%"),
                 ("en-US-MichelleNeural", "+0Hz", "+0%"), ("en-US-JennyNeural", "+0Hz", "+0%")]
_ADULT_MALE = [("en-US-BrianNeural", "+0Hz", "+0%"), ("en-GB-RyanNeural", "+0Hz", "+0%"),
               ("en-US-GuyNeural", "+0Hz", "+0%"), ("en-US-ChristopherNeural", "+0Hz", "+0%")]


def cast_voices(sb, narrator_voice="", rate="+0%"):
    """Give every speaker its own voice: {speaker: {"voice", "pitch", "rate"}}.
    The narrator keeps the voice the user picked; characters get different free voices."""
    from api_clients import edge_voice_for
    sample = spoken_script(sb, labels=False)[:400]
    narrator = edge_voice_for(narrator_voice or "Kore", sample)
    cast = {NARRATOR: {"voice": narrator, "pitch": "+0Hz", "rate": rate}}
    native_other = not narrator.startswith("en-")   # Hindi / Urdu: only two voices exist -> vary the pitch
    used = {narrator}
    pools = {"cf": list(_CHILD_FEMALE), "cm": list(_CHILD_MALE), "af": list(_ADULT_FEMALE), "am": list(_ADULT_MALE)}
    chars = {_name_key(c["name"]): c for c in sb.get("characters") or []}
    index = 0
    for name in speakers(sb):
        if name in cast or name == GROUP:
            continue
        c = chars.get(_name_key(name), {})
        child = c.get("child") or sb.get("kids")
        gender = c.get("gender") or ("female" if index % 2 else "male")
        if native_other:
            alt = edge_voice_for("Kore" if gender == "female" else "Puck", sample)
            cast[name] = {"voice": alt, "pitch": f"+{20 + 12 * (index % 4)}Hz" if child else f"{'-' if index % 2 else '+'}{6 * (index % 3)}Hz",
                          "rate": rate}
        else:
            pool = pools[("c" if child else "a") + ("f" if gender == "female" else "m")]
            pick = next((p for p in pool if p[0] not in used), pool[index % len(pool)])
            used.add(pick[0])
            cast[name] = {"voice": pick[0], "pitch": pick[1], "rate": _add_rate(rate, pick[2])}
        index += 1
    if GROUP in speakers(sb):
        first = next((v for k, v in cast.items() if k != NARRATOR), cast[NARRATOR])
        cast[GROUP] = dict(first)
    return cast


def _add_rate(a, b):
    def pct(v):
        m = re.fullmatch(r"([+-]\d{1,2})%", str(v or "+0%"))
        return int(m.group(1)) if m else 0
    total = max(-40, min(40, pct(a) + pct(b)))
    return f"{total:+d}%"


def character_sheet(sb, names=None):
    """'Toto: a tiny yellow baby dinosaur ...' for every (named) character, used in each picture prompt."""
    out = []
    for c in sb.get("characters") or []:
        if c.get("look") and (names is None or c["name"] in names):
            out.append(f"{c['name']} is {c['look'][0].lower() + c['look'][1:]}")
    return ". ".join(out)


def characters_in(sb, text):
    low = " " + _name_key(text) + " "
    return [c["name"] for c in sb.get("characters") or [] if f" {_name_key(c['name'])} " in low]


# --------------------------------------------------------------------------- AI writer for briefs
def write_from_brief(config, text, target_words=None, language="", chat=None):
    """A prompt with no spoken lines ('Create a video about ...'): the AI writes the directed script."""
    from server.core import free_ai
    chat = chat or (lambda prompt, system: free_ai.chat_json(config, prompt, system, task="creative"))
    words = int(target_words or 0)
    length_rule = f"about {words} words of narration in total" if words else \
        "the length the instructions ask for (if they give no length: about 150 words)"
    prompt = f"""Below are a customer's INSTRUCTIONS for a video. They are directions for you, not words to read out.
Write the finished video as a storyboard that follows the instructions exactly.

Rules:
- "lines" hold ONLY the words spoken by the narrator or a character. Never put an instruction, a heading,
  a camera move, a tone note or a description of the picture into a line.
- "visual" describes what the picture shows in that scene (one or two sentences).
- Keep every character, name, fact and plot point the customer gave. Invent nothing that contradicts them.
- Length: {length_rule}. {('Language of the lines: ' + language + '.') if language else ''}
- Use "Narrator" as the speaker for narration.

Return JSON:
{{"title": "...", "style": "art style the customer asked for, or ''",
 "characters": [{{"name": "...", "look": "how the character looks, one sentence"}}],
 "scenes": [{{"title": "...", "visual": "...", "lines": [{{"speaker": "Narrator", "text": "..."}}]}}]}}

INSTRUCTIONS:
{text[:14000]}"""
    data = chat(prompt, "You are a film director who turns client briefs into finished scripts. Answer only with JSON.")
    return normalise(data, base=analyse(text))


def normalise(data, base=None):
    """Clean a storyboard that came from an AI model."""
    base = dict(base or {"title": "", "style": "", "audience": "", "kids": False, "aspect": "", "language": "",
                         "characters": []})
    if not isinstance(data, dict):
        raise ValueError("The AI writer did not return a storyboard.")
    sb = dict(base)
    sb["mode"] = "directed"
    sb["title"] = str(data.get("title") or base.get("title") or "").strip()[:140]
    sb["style"] = str(data.get("style") or base.get("style") or "").strip()[:300]
    chars = list(base.get("characters") or [])
    have = {_name_key(c["name"]) for c in chars}
    tmp = {"characters": chars}
    for c in data.get("characters") or []:
        if isinstance(c, dict) and c.get("name") and _name_key(c["name"]) not in have:
            _add_character(tmp, str(c["name"]), str(c.get("look") or ""))
    sb["characters"] = tmp["characters"]
    scenes = []
    for sc in data.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        lines = []
        for ln in sc.get("lines") or []:
            if isinstance(ln, dict) and str(ln.get("text") or "").strip():
                speaker = str(ln.get("speaker") or NARRATOR).strip()[:40] or NARRATOR
                if _NARRATOR_LABELS.match(speaker):
                    speaker = NARRATOR
                text = _clean_spoken(str(ln["text"]))
                if text:
                    lines.append({"speaker": speaker, "text": text})
            elif isinstance(ln, str) and ln.strip():
                lines.append({"speaker": NARRATOR, "text": _clean_spoken(ln)})
        if isinstance(sc.get("narration"), str) and sc["narration"].strip():
            lines.append({"speaker": NARRATOR, "text": _clean_spoken(sc["narration"])})
        if lines:
            scene = {"title": str(sc.get("title") or sc.get("heading") or "").strip()[:120],
                     "visual": str(sc.get("visual") or sc.get("picture") or "").strip()[:900],
                     "onscreen": str(sc.get("onscreen") or sc.get("headline") or "").strip()[:120], "lines": lines}
            for extra in ("points", "stat", "emoji", "image", "search"):
                if sc.get(extra) not in (None, "", []):
                    scene[extra] = sc[extra]
            scenes.append(scene)
    if not scenes:
        raise ValueError("The AI writer returned a storyboard without any spoken lines.")
    sb["scenes"] = scenes
    sb["speakers"] = speakers(sb)
    sb["spoken_words"] = len(spoken_script(sb, labels=False).split())
    sb["estimated_seconds"] = int(round(sb["spoken_words"] / 2.35 + 0.4 * len(flat_lines(sb))))
    return sb


def prepare(config, text, target_words=None, language="", chat=None):
    """Full job: parse, and when the text is only a brief let the AI write the lines.
    Returns a storyboard with mode 'directed', or mode 'plain' (caller speaks the cleaned text)."""
    sb = analyse(text)
    if sb["mode"] == "brief":
        logging.info("Script Director: the text is a set of instructions; the AI writer is turning it into a script.")
        try:
            written = write_from_brief(config, text, target_words, language or sb.get("language", ""), chat)
        except Exception as e:
            raise RuntimeError(
                "This text is a list of instructions for a video, not a script, so it cannot be read aloud. "
                f"The AI writer could not turn it into a script right now ({str(e)[:160]}). Please try again in a "
                "few minutes, or add the exact words to speak, e.g.  Narrator: \"Once upon a time...\"") from e
        written["written_by_ai"] = True
        return written
    return sb


def summary(sb):
    """Short human text for logs and the preview box."""
    if sb.get("mode") != "directed":
        return {"plain": "Plain narration: every sentence is spoken.",
                "brief": "Instructions only: the AI writer will write the script first."}.get(sb.get("mode"), "")
    who = ", ".join(sb.get("speakers") or [])
    return (f"{len(sb['scenes'])} scene(s), {len(flat_lines(sb))} spoken line(s), voices: {who}. "
            f"About {sb.get('estimated_seconds', 0)} seconds. Directions are used for the pictures, not read aloud.")


def to_json(sb):
    return json.dumps(sb, indent=1, ensure_ascii=False)
