"""Turn a video script into the words a voice should actually say.

AI models (and scripts pasted by users) often contain things that must never be read aloud:
markdown headings ("## Scene 1" -> "hashtag hashtag scene one"), bold markers, hashtags, emojis,
acting notes such as "(Excited voice tone)" or "[Pause]", timestamps, and screenplay parts like
"Visual:", "On-screen text:" or "Camera:". `clean_for_speech` keeps only the spoken narration.

Screenplay-style scripts that label their narration ("Voiceover:", "Narration:", "VO:") keep only
those parts. Podcast speaker labels ("Alex:", "Maya:") are kept so two voices can be used.
"""
import re

# Labels whose text is spoken.
_SPOKEN_LABELS = r"voice[\s-]?over|vo|v\.o\.|narration|narrator|spoken(?:\s+text)?|script|dialogue|speech|audio\s+script"
# Labels whose text is for the editor, not the voice.
_SILENT_LABELS = (
    r"visuals?|on[\s-]?screen(?:\s+text)?|text\s+on\s+screen|screen\s+text|text\s+overlay|overlay(?:\s+text)?|"
    r"super|lower\s+third|captions?|subtitles?|scene(?:\s+\d+)?|shot(?:\s+\d+)?|camera|angle|b[\s-]?roll|footage|"
    r"stock\s+footage|graphics?|animation|music(?:\s+cue)?|background\s+music|bgm|sfx|sound(?:\s+effects?)?|"
    r"transition|cut\s+to|fade\s+(?:in|out)|title(?:\s+card)?|thumbnail|duration|length|time(?:stamp)?|setting|"
    r"location|image|video|clip|notes?|director'?s?\s+notes?|production\s+notes?|(?:voice|vocal)\s+(?:tone|style)|"
    r"tone|style|mood|emotion|delivery|direction|pace|pacing|hashtags?|tags|keywords|description|caption\s+text|"
    r"seo(?:\s+title)?|cta\s+(?:button|text)|end\s+card|logo|branding|props?|characters?|cast|format|target\s+audience"
)
_LABEL = re.compile(
    r"^\s*(?:[-*•>]\s*)?(?:\*\*|__|\*|_)?\s*(?P<label>[A-Za-z][A-Za-z0-9'.\s-]{0,40}?)\s*"
    r"(?:\([^)]{0,40}\))?\s*(?:\*\*|__|\*|_)?\s*:\s*(?:\*\*|__|\*|_)?\s*(?P<rest>.*)$"
)
# Silent labels that only appear in screenplay-style scripts (shot lists with separate narration).
_SCREENPLAY_RE = re.compile(
    r"^\s*(?:[-*•>]\s*)?(?:\*\*|__|\*|_)?\s*(?:visuals?|on[\s-]?screen(?:\s+text)?|text\s+on\s+screen|text\s+overlay|"
    r"scene(?:\s+\d+)?|shot(?:\s+\d+)?|camera|b[\s-]?roll|footage|graphics?|animation|sfx|transition|cut\s+to|"
    r"lower\s+third|super)\b", re.I)
# "Scene 2 - The problem (0:10-0:20)" written without "#" is still a heading.
_SCENE_HEADING = re.compile(r"^[*_\s]*(?:scene|shot|segment|act)\s*\d+\b(?:(?![.!?]\s*$).){0,80}$", re.I)
_SPOKEN_RE = re.compile(rf"^(?:{_SPOKEN_LABELS})$", re.I)
_SILENT_RE = re.compile(rf"^(?:{_SILENT_LABELS})$", re.I)

# Words that show a "*...*" span is an acting note rather than an emphasised word.
_DIRECTION_WORDS = re.compile(
    r"\b(?:tone|voice|vocal|pause|beat|laugh\w*|chuckl\w*|giggl\w*|sigh\w*|inhal\w*|exhal\w*|breath\w*|whisper\w*|"
    r"excit\w*|enthusias\w*|energetic\w*|serious\w*|smil\w*|grin\w*|gasp\w*|shout\w*|yell\w*|softly|warmly|"
    r"dramatic\w*|upbeat|calm\w*|confident\w*|music|sfx|sound|applause|silence|clears?\s+throat|sarcastic\w*|"
    r"thoughtful\w*|surprised|amazed|intrigued|cheerful\w*|happily|sadly|angrily|slowly|quickly|emphatic\w*|"
    r"persuasive\w*|playful\w*|mysterious\w*|ominous\w*|urgent\w*|speaking|said|says|reads?)\b", re.I)

_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF⬀-⯿️‍⃣]+")
_URL = re.compile(r"\b(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[^\s)\]]*)?)", re.I)
_TIME_RANGE = re.compile(r"^\s*\d{1,2}:\d{2}(?::\d{2})?\s*(?:[-–—]|to)\s*\d{1,2}:\d{2}(?::\d{2})?\s*[-–—:|]*\s*")


def _speaker_labels(names):
    names = [re.escape(n.strip()) for n in (names or []) if n and n.strip()]
    if not names:
        return None
    return re.compile(rf"^\s*(?:[-*•>]\s*)?(?:\*\*|__|\*|_)?\s*({'|'.join(names)})\s*(?:\*\*|__|\*|_)?\s*:\s*"
                      rf"(?:\*\*|__|\*|_)?\s*", re.I)


def _classify(line):
    """Return ('spoken'|'silent', rest) when the line starts with a known label, else None."""
    m = _LABEL.match(line)
    if not m:
        return None
    label = re.sub(r"\s+", " ", m.group("label").strip().strip("*_ ").rstrip("."))
    label_key = label.lower()
    if label_key in ("vo", "v.o"):
        label_key = "vo"
    if _SPOKEN_RE.match(label_key) or label_key == "v.o.":
        return "spoken", m.group("rest")
    if _SILENT_RE.match(label_key):
        return "silent", m.group("rest")
    if len(label_key.split()) <= 5 and _DIRECTION_WORDS.search(label_key):
        # "Excited voice tone: Welcome back!" -> the label is an acting note, the rest is spoken.
        return "direction", m.group("rest")
    return None


def _clean_line(line):
    line = _EMOJI.sub(" ", line)
    line = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", line)            # markdown images
    line = re.sub(r"\[([^\]\n]+)\]\((?:[^)\s]+)\)", r"\1", line)  # markdown links -> text
    line = re.sub(r"^\s*>+\s*", "", line)                          # quotes
    line = re.sub(r"^\s*(?:[-*•+]|\d{1,2}[.)])\s+", "", line)      # list markers
    line = _TIME_RANGE.sub("", line)                               # "0:10 - 0:20" at line start
    # Acting notes and timestamps in brackets: (Excited tone), [Pause], {music}, <beat>
    for _ in range(2):  # twice, for notes nested one level deep
        line = re.sub(r"\([^()\n]{0,300}\)|\[[^\[\]\n]{0,300}\]|\{[^{}\n]{0,300}\}|<[^<>\n]{0,80}>", " ", line)

    # *laughs* / _whispering_ are notes; *really* is emphasis -> keep the word.
    def _emphasis(m):
        inner = m.group(2)
        return " " if _DIRECTION_WORDS.search(inner) and len(inner.split()) <= 8 else inner
    line = re.sub(r"(\*{1,3}|(?<!\w)_{1,3})([^*_\n]{1,200}?)\1(?!\w)", _emphasis, line)

    # Hashtags: a run of two or more is social-media tagging -> drop; a single one keeps its word.
    line = re.sub(r"(?:(?<!\w)#\w+[\s,]*){2,}", " ", line)
    line = re.sub(r"(?<!\w)#(\d+)", r"number \1", line)
    line = re.sub(r"(?<!\w)#(\w+)", r"\1", line)
    line = re.sub(r"(?<!\w)@(\w{2,})", r"\1", line)                # @handles

    # Web addresses: say "querynza.com", not "h t t p s colon slash slash".
    line = _URL.sub(lambda m: m.group(1).rstrip("/.,"), line)

    line = re.sub(r"[*_`~|#^=<>]+", " ", line)                     # leftover markdown symbols
    line = line.replace(" ", " ")
    line = re.sub(r"\s+([,.!?;:])", r"\1", line)
    line = re.sub(r"^[\s,.;:!?\-–—]+", "", line)
    line = re.sub(r"\s{2,}", " ", line).strip()
    # Voiceover blocks are often wrapped in quotes, sometimes across several lines -> unwrap.
    quotes = sum(line.count(q) for q in '"“”')
    if len(line) > 2 and quotes == 2 and line[0] in '"“' and line[-1] in '"”':
        line = line[1:-1].strip()
    elif quotes % 2 == 1:
        line = re.sub(r'^["“]\s*|\s*["”]$', "", line, count=1).strip()
    if not re.search(r"\w", line):
        return ""
    return line


def clean_for_speech(text, speaker_names=()):
    """Return only the narration to speak, one paragraph per line."""
    if not text:
        return ""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    # Some engines prefix the script with "Text :"
    if "Text :" in text:
        text = text.split("Text :")[-1]
    # Directed scripts and video prompts (scene headings, "Narrator:" / character lines, instruction
    # sections such as "VIDEO REQUIREMENTS"): only the lines are spoken, never the directions.
    try:
        from server.core import storyboard
        board = storyboard.analyse(text, known_speakers=speaker_names)
    except Exception:  # the simple cleaner below still works
        board = None
    if board and board.get("mode") == "directed" and board.get("strong"):
        keep = {str(n).strip().lower() for n in (speaker_names or []) if n}
        return "\n".join(f"{l['speaker']}: {l['text']}" if l["speaker"].lower() in keep else l["text"]
                         for l in storyboard.flat_lines(board)).strip()
    if board and board.get("mode") == "brief":
        return ""  # instructions only: there are no words to speak (the Script Director writes them first)
    speaker_re = _speaker_labels(speaker_names)
    raw_lines = text.split("\n")

    # Screenplay format (narration labels next to "Visual:"-style labels): keep only the narration.
    kinds = [(_classify(l) or ("", ""))[0] for l in raw_lines]
    screenplay = sum(1 for l, k in zip(raw_lines, kinds) if k == "silent" and _SCREENPLAY_RE.match(l))
    labelled = "spoken" in kinds and screenplay > 0

    out, state = [], ("spoken" if not labelled else None)
    for raw in raw_lines:
        line = raw.strip()
        if not line:
            if not labelled and state == "silent":
                state = "spoken"   # a silent block ("On-screen text:" + lines) ends at a blank line
            continue
        if re.match(r"^#{1,6}(\s|$)", line) or re.match(r"^\s*([-*_=])\1{2,}\s*$", line) or _SCENE_HEADING.match(line):
            # Headings ("## Scene 1 - Hook") and dividers are never spoken.
            if labelled:
                state = None
            continue
        speaker = speaker_re.match(line) if speaker_re else None
        if speaker:
            rest = _clean_line(line[speaker.end():])
            if rest:
                out.append(f"{speaker.group(1)}: {rest}")
            state = "spoken"
            continue
        kind = _classify(line)
        if kind and kind[0] == "direction":
            if state == "spoken":
                rest = _clean_line(kind[1])
                if rest:
                    out.append(rest)
            continue
        if kind and kind[0] == "silent" and not labelled and kind[1].strip():
            continue  # "Tone: upbeat" - drop just this line
        if kind:
            state, rest = kind
            if state == "spoken":
                rest = _clean_line(rest)
                if rest:
                    out.append(rest)
            continue
        if state != "spoken":
            continue
        cleaned = _clean_line(line)
        if cleaned:
            out.append(cleaned)
    return "\n".join(out).strip()
