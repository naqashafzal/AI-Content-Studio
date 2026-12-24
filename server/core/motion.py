"""Motion graphics for explainer videos.

Every scene is animated instead of being a still picture with a slow zoom:

* the background drifts softly
* the picture frame slides in, the picture inside it pans and zooms, the old one is pushed out
* the info card pops in, its emoji bounces, the headline appears word by word, numbers count up
* scenes that need no picture are drawn here: a big counting number, a size comparison of two
  things, a question, a "subscribe" button that gets pressed, or a big icon

Everything is drawn frame by frame with OpenCV / Pillow and piped to FFmpeg, so it needs no browser
and no picture AI. About 40-60 frames per second on one core.

    scenes = [{"kind": "picture", "picture": "a.png", "emoji": "🪐", "headline": "...", "stat": "2,150x",
               "start": 0.0, "end": 4.2}, ...]
    render(scenes, "background.mp4", 1080, 1920, 42.6, palette=[top, bottom, accent])
"""
import logging
import math
import os
import random
import re
import subprocess

FPS = 25
KINDS = ("picture", "number", "compare", "question", "cta", "icon")
GRAPHIC_KINDS = ("number", "compare", "question", "cta", "icon")
DEFAULT_PALETTE = ["#0b1d3a", "#11607a", "#ffd23f"]  # background top, background bottom, accent
INK = (20, 24, 40)

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
FONT_DIR = os.path.join(_ROOT, "assets", "fonts")
EMOJI_DIR = os.path.join(_ROOT, "assets", "emoji")
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
EMOJI_URL = "https://fonts.gstatic.com/s/e/notoemoji/latest/{code}/512.png"  # Noto emoji (Apache 2.0), 512 px
_FALLBACK_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
_CJK_FONTS = ["/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
              "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"]


class MotionError(RuntimeError):
    pass


# --------------------------------------------------------------------------- small helpers
def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in(x):
    x = clamp(x)
    return x ** 3


def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_back(x, s=1.6):
    """Overshoots a little past 1 and settles: the 'pop' of an element arriving."""
    x = clamp(x) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def hex_rgb(c, fallback=(255, 210, 63)):
    try:
        c = str(c).strip().lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return fallback


def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _even(n):
    n = int(n)
    return n - n % 2


# --------------------------------------------------------------------------- fonts and text
_font_cache = {}


def _script_of(text):
    for ch in text or "":
        cp = ord(ch)
        if 0x3000 <= cp <= 0x9FFF or 0xAC00 <= cp <= 0xD7AF or 0xFF00 <= cp <= 0xFFEF:
            return "cjk"
        if not (cp < 0x250 or 0x1E00 <= cp <= 0x1EFF or 0x2000 <= cp <= 0x20CF or 0x0900 <= cp <= 0x097F
                or 0x2190 <= cp <= 0x21FF or cp in (0x2212, 0x00D7)):
            return "other"
    return "latin"


def font(size, weight="Bold", text=""):
    """Poppins for Latin and Devanagari text, a wide-coverage system font for everything else."""
    from PIL import ImageFont
    script = _script_of(text)
    key = (int(size), weight, script)
    if key in _font_cache:
        return _font_cache[key]
    paths = []
    if script == "latin":
        paths.append(os.path.join(FONT_DIR, f"Poppins-{weight}.ttf"))
        paths.append(os.path.join(FONT_DIR, "Poppins-Bold.ttf"))
    elif script == "cjk":
        paths += _CJK_FONTS
    paths += _FALLBACK_FONTS
    for p in paths:
        try:
            f = ImageFont.truetype(p, int(size))
            _font_cache[key] = f
            return f
        except OSError:
            continue
    raise MotionError("No usable font was found on this server.")


def wrap_words(text, fnt, max_width, max_lines):
    """[[word, ...], ...] lines; too long text ends with an ellipsis."""
    words = str(text or "").split()
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if not cur or fnt.getlength(trial) <= max_width:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and fnt.getlength(" ".join(last) + "…") > max_width:
            last = last[:-1]
        if last:
            last[-1] = last[-1].rstrip(",;:") + "…"
        lines = lines[:max_lines - 1] + [last or ["…"]]
    return lines


# --------------------------------------------------------------------------- sprites
class Sprite:
    """A small picture with transparency, stored ready for fast drawing (colour already multiplied by alpha)."""
    __slots__ = ("rgb", "a3", "a1", "w", "h")

    def __init__(self, rgb, a3):
        import numpy as np
        self.rgb, self.a3 = rgb, a3
        self.a1 = np.ascontiguousarray(a3[..., 0])
        self.h, self.w = rgb.shape[:2]

    @classmethod
    def from_pil(cls, im):
        import numpy as np
        arr = np.asarray(im.convert("RGBA"))
        a = arr[..., 3:4].astype(np.uint16)
        rgb = ((arr[..., :3].astype(np.uint16) * a + 127) // 255).astype(np.uint8)
        return cls(np.ascontiguousarray(rgb), np.ascontiguousarray(np.repeat(arr[..., 3:4], 3, axis=2)))

    def copy(self):
        return Sprite(self.rgb.copy(), self.a3.copy())


def _blit_arrays(frame, rgb, a3, x, y, opacity=1.0):
    import cv2
    x, y = int(round(x)), int(round(y))
    fh, fw = frame.shape[:2]
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, fw), min(y + h, fh)
    if x0 >= x1 or y0 >= y1 or opacity <= 0.004:
        return
    sx, sy = x0 - x, y0 - y
    rgb = rgb[sy:sy + y1 - y0, sx:sx + x1 - x0]
    a3 = a3[sy:sy + y1 - y0, sx:sx + x1 - x0]
    if opacity < 0.996:
        rgb = cv2.convertScaleAbs(rgb, alpha=float(opacity))
        a3 = cv2.convertScaleAbs(a3, alpha=float(opacity))
    roi = frame[y0:y1, x0:x1]
    cv2.multiply(roi, cv2.bitwise_not(a3), dst=roi, scale=1 / 255.0)
    cv2.add(roi, rgb, dst=roi)


def blit(frame, spr, x, y, opacity=1.0):
    """Draw a sprite with its top-left corner at (x, y)."""
    _blit_arrays(frame, spr.rgb, spr.a3, x, y, opacity)


def blit_xf(frame, spr, cx, cy, scale=1.0, angle=0.0, opacity=1.0):
    """Draw a sprite centred at (cx, cy), scaled and rotated (degrees)."""
    import cv2
    if scale <= 0.01 or opacity <= 0.004:
        return
    if abs(scale - 1) < 0.002 and abs(angle) < 0.05:
        return blit(frame, spr, cx - spr.w / 2, cy - spr.h / 2, opacity)
    rad = math.radians(angle)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    ow = int(math.ceil((spr.w * c + spr.h * s) * scale)) + 2
    oh = int(math.ceil((spr.w * s + spr.h * c) * scale)) + 2
    m = cv2.getRotationMatrix2D((spr.w / 2, spr.h / 2), angle, scale)
    m[0, 2] += ow / 2 - spr.w / 2
    m[1, 2] += oh / 2 - spr.h / 2
    flag = cv2.INTER_AREA if scale < 0.6 and abs(angle) < 0.05 else cv2.INTER_LINEAR
    if flag == cv2.INTER_AREA:
        size = (max(1, int(round(spr.w * scale))), max(1, int(round(spr.h * scale))))
        rgb = cv2.resize(spr.rgb, size, interpolation=cv2.INTER_AREA)
        a3 = cv2.cvtColor(cv2.resize(spr.a1, size, interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2RGB)
        return _blit_arrays(frame, rgb, a3, cx - size[0] / 2, cy - size[1] / 2, opacity)
    rgb = cv2.warpAffine(spr.rgb, m, (ow, oh), flags=flag)
    a3 = cv2.cvtColor(cv2.warpAffine(spr.a1, m, (ow, oh), flags=flag), cv2.COLOR_GRAY2RGB)
    _blit_arrays(frame, rgb, a3, cx - ow / 2, cy - oh / 2, opacity)


def rounded_mask(w, h, r, ss=3):
    """Anti-aliased rounded rectangle as a PIL 'L' image."""
    from PIL import Image, ImageDraw
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), r * ss, fill=255)
    return m.resize((w, h), Image.LANCZOS)


_text_cache = {}


def text_sprite(text, fnt, fill, stroke=0, stroke_fill=INK):
    """One line of text on its font's own line box, so words drawn next to each other share a baseline."""
    from PIL import Image, ImageDraw
    key = (text, id(fnt), fill, stroke, stroke_fill)
    spr = _text_cache.get(key)
    if spr is None:
        asc, desc = fnt.getmetrics()
        w = int(math.ceil(fnt.getlength(text))) + 2 * stroke + 4
        h = asc + desc + 2 * stroke + 2
        im = Image.new("RGBA", (max(2, w), max(2, h)), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((stroke + 2, stroke), text, font=fnt, fill=fill + (255,),
                                stroke_width=stroke, stroke_fill=stroke_fill + (255,) if stroke else None)
        spr = Sprite.from_pil(im)
        if len(_text_cache) > 4000:
            _text_cache.clear()
        _text_cache[key] = spr
    return spr


def soft_disc(radius, colour, peak=255, power=1.6):
    """Round glow that fades to nothing at its edge."""
    import numpy as np
    r = int(radius)
    yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)
    a = np.clip(1 - np.sqrt(xx * xx + yy * yy) / r, 0, 1) ** power * peak
    a = a.astype(np.uint8)
    rgb = np.empty((2 * r, 2 * r, 3), np.uint8)
    for k in range(3):
        rgb[..., k] = (a.astype(np.uint16) * colour[k] // 255).astype(np.uint8)
    return Sprite(rgb, np.ascontiguousarray(np.repeat(a[..., None], 3, axis=2)))


def ball(radius, inner, outer, ss=2):
    """A shaded ball (light spot top-left), crisp edge."""
    import numpy as np
    import cv2
    r = int(radius) * ss
    yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy) / r
    light = np.clip(1 - np.sqrt((xx + r * 0.32) ** 2 + (yy + r * 0.34) ** 2) / (r * 1.35), 0, 1) ** 1.3
    img = np.empty((2 * r, 2 * r, 4), np.float32)
    for k in range(3):
        img[..., k] = outer[k] + (inner[k] - outer[k]) * light
    img[..., 3] = np.clip((1 - d) * r / 1.5, 0, 1) * 255
    img = cv2.resize(img, (2 * int(radius), 2 * int(radius)), interpolation=cv2.INTER_AREA)
    a = img[..., 3:4]
    rgb = (img[..., :3] * a / 255).clip(0, 255).astype(np.uint8)
    a8 = a.clip(0, 255).astype(np.uint8)
    return Sprite(np.ascontiguousarray(rgb), np.ascontiguousarray(np.repeat(a8, 3, axis=2)))


# --------------------------------------------------------------------------- emoji
_emoji_cache = {}


def _emoji_codes(emoji):
    cps = [ord(c) for c in emoji.strip()]
    if not cps or max(cps) < 0x203C:
        return []
    full = "_".join(f"{c:x}" for c in cps)
    bare = "_".join(f"{c:x}" for c in cps if c != 0xFE0F)
    return list(dict.fromkeys([full, bare, f"{cps[0]:x}"]))


def emoji_image(emoji, size, download=True):
    """A sharp emoji picture (PIL RGBA, size x size) or None. Large Noto emoji are fetched once and kept in
    assets/emoji; without internet the small emoji font is enlarged instead."""
    from PIL import Image, ImageDraw, ImageFont
    emoji = str(emoji or "").strip()
    codes = _emoji_codes(emoji)
    if not codes:
        return None
    key = (codes[0], int(size))
    if key in _emoji_cache:
        return _emoji_cache[key]
    src = None
    for code in codes:
        path = os.path.join(EMOJI_DIR, f"{code}.png")
        if os.path.exists(path) and os.path.getsize(path) > 300:
            src = path
            break
    if not src and download and size > 120:
        import requests
        os.makedirs(EMOJI_DIR, exist_ok=True)
        for code in codes:
            try:
                r = requests.get(EMOJI_URL.format(code=code), timeout=12)
                if r.ok and r.headers.get("content-type", "").startswith("image/") and len(r.content) > 300:
                    src = os.path.join(EMOJI_DIR, f"{code}.png")
                    with open(src, "wb") as f:
                        f.write(r.content)
                    break
            except requests.RequestException:
                break
    im = None
    try:
        if src:
            im = Image.open(src).convert("RGBA")
        else:
            fnt = ImageFont.truetype(EMOJI_FONT, 109)
            canvas = Image.new("RGBA", (340, 180), (0, 0, 0, 0))
            ImageDraw.Draw(canvas).text((10, 10), emoji[:8], font=fnt, embedded_color=True)
            box = canvas.getbbox()
            if box and box[2] - box[0] > 190:  # several emoji were drawn: keep the first one
                canvas = Image.new("RGBA", (340, 180), (0, 0, 0, 0))
                ImageDraw.Draw(canvas).text((10, 10), emoji[:1], font=fnt, embedded_color=True)
                box = canvas.getbbox()
            im = canvas.crop(box) if box else None
        if im is not None:
            box = im.getbbox()
            im = im.crop(box) if box else im
            side = max(im.size)
            sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
            im = sq.resize((int(size), int(size)), Image.LANCZOS)
    except Exception as e:
        logging.warning(f"Emoji {emoji!r} could not be drawn: {e}")
        im = None
    _emoji_cache[key] = im
    return im


# --------------------------------------------------------------------------- numbers that count up
_NUM = re.compile(r"\d[\d,.\u00a0 ]*\d|\d")


def parse_stat(stat, years=True):
    """'2,150x' -> how to count up to it; None when the text is not one plain number (a range, a time,
    and with years=True also a year such as 1969, which should not count up from zero)."""
    stat = str(stat or "").strip()
    found = _NUM.findall(stat)
    if len(found) != 1:
        return None
    m = _NUM.search(stat)
    raw = m.group(0).rstrip(" \u00a0")
    prefix, suffix = stat[:m.start()], stat[m.start() + len(raw):]
    if re.search(r"[:/]|\d\s*[-–]\s*$", prefix[-2:] + suffix[:1]) or (m.start() and stat[m.start() - 1] in "#-–"):
        return None
    digits = raw.replace(" ", "").replace("\u00a0", "")
    thousands = decimal = ""
    if "," in digits and "." in digits:
        thousands, decimal = (",", ".") if digits.rfind(",") < digits.rfind(".") else (".", ",")
    elif "," in digits:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", digits):
            thousands = ","
        else:
            decimal = ","
    elif "." in digits:
        if digits.count(".") > 1 and re.fullmatch(r"\d{1,3}(\.\d{3})+", digits):
            thousands = "."
        else:
            decimal = "."
    elif " " in raw or "\u00a0" in raw:
        thousands = " "
    whole, _, frac = (digits.replace(thousands, "") if thousands else digits).partition(decimal or "\x00")
    try:
        value = float(f"{whole}.{frac}" if frac else whole)
    except ValueError:
        return None
    if years and not thousands and not frac and 1000 <= value <= 2100 and not suffix.strip() and not prefix.strip():
        return None  # most likely a year
    return {"prefix": prefix, "suffix": suffix, "value": value, "decimals": len(frac), "thousands": thousands,
            "decimal": decimal or "."}


def format_stat(p, value):
    s = f"{value:,.{p['decimals']}f}"
    s = s.replace(",", "\x00").replace(".", p["decimal"]).replace("\x00", p["thousands"])
    return f"{p['prefix']}{s}{p['suffix']}"


def stat_at(stat, parsed, progress):
    """The text shown while the number is still counting (progress 0..1)."""
    if not parsed or progress >= 1:
        return stat
    return format_stat(parsed, parsed["value"] * ease_out(progress))


# --------------------------------------------------------------------------- layout
class Layout:
    """Where the card and the picture frame sit for this video shape."""

    def __init__(self, width, height, card_heights, has_cards):
        self.w, self.h = width, height
        self.vertical = height > width
        self.stack = width > height          # horizontal video: card left (stacked), picture right
        self.has_cards = has_cards
        max_card = max(card_heights) if card_heights else 0
        if self.stack:
            if has_cards:
                self.card_w, self.card_x = 640, 60
                bw, bh = 1110, 716
                x0, y0 = width - 60 - bw, 84
            else:
                bw, bh = 1270, 716
                x0, y0 = (width - bw) // 2, 84
            if width != 1920:  # other horizontal sizes: scale the 1920x1080 design
                k = width / 1920
                bw, bh, x0, y0 = int(bw * k), int(bh * k), int(x0 * k), int(y0 * k)
                self.card_w, self.card_x = int(640 * k), int(60 * k)
        else:
            # The captions sit under the frame. Measured on a 1920-high Short: one line starts at y=1378, a
            # second line above it at y=1285, so the frame must end before that. A square video likewise.
            limit = int(height * 0.655) if self.vertical else int(height * 0.70)
            self.card_w, self.card_x = width - 120, 60
            top = (84 + max_card + 34) if has_cards else int(height * 0.08)
            bw = width - 80
            avail = max(300, limit - top)
            bh = min(int(bw * 0.86), avail)
            x0, y0 = 40, top + (avail - bh) // 2
        bw, bh = _even(bw), _even(bh)
        self.box = (int(x0), int(y0), int(x0) + bw, int(y0) + bh)
        self.bw, self.bh = bw, bh

    def card_xy(self, card_h):
        x0, y0, x1, y1 = self.box
        if self.stack:
            return self.card_x, int((y0 + y1) / 2 - card_h / 2)
        return self.card_x, y0 - 34 - card_h   # the card sits on top of the picture frame


# --------------------------------------------------------------------------- info card
class Card:
    """Emoji + headline + big number (or key points). Pops in, then its parts appear one after another."""
    SHADOW = 26

    def __init__(self, scene, width, stack, accent, instant=False, show_stat=True):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFilter
        self.accent, self.instant = accent, instant
        headline = str(scene.get("headline") or "").strip()
        stat = str(scene.get("stat") or "").strip() if show_stat else ""
        points = [str(p).strip() for p in (scene.get("points") or []) if str(p).strip()]
        emoji = str(scene.get("emoji") or "").strip()
        self.empty = not (headline or stat or points)
        self.elements = []   # {"kind", "spr", "x", "y", "t0", ...} positions relative to the card
        self.w, self.h = width, 0
        if self.empty:
            return
        e_size = 116 if stack else 108
        em = emoji_image(emoji, e_size, download=False) if emoji else None
        pad_y = 38 if stack else 30
        left = 16 + (34 if stack else 30)
        if stack:
            text_x, text_w = left, width - left - 36
            y = pad_y + ((e_size + 20) if em else 0)
        else:
            text_x = left + ((e_size + 26) if em else 4)
            text_w = width - text_x - 34
            y = 0
        hfont = font(60 if stack else 58, "Bold", headline)
        line_h = int(hfont.size * 1.2)
        hlines = wrap_words(headline, hfont, text_w, 3 if stack else 2) if headline else []
        sfont = font((100 if stack else 92) if len(stat) <= 10 else (74 if len(stat) <= 16 else 58), "ExtraBold", stat)
        while stat and sfont.size > 40 and sfont.getlength(stat) > text_w - 12:
            sfont = font(sfont.size - 6, "ExtraBold", stat)
        pfont = font(38 if stack else 36, "SemiBold", " ".join(points))
        point_h = int(pfont.size * 1.3)
        plines = []
        if points and not stat:
            for pt in points[:3 if stack else 2]:
                for k, words in enumerate(wrap_words(pt, pfont, text_w - 44, 2)):
                    plines.append((k == 0, " ".join(words)))
        text_h = line_h * len(hlines) + ((6 + sfont.size + 22) if stat else 0) + \
            ((14 + point_h * len(plines) + 8 * sum(1 for first, _ in plines if first)) if plines else 0)
        if stack:
            self.h = y + text_h + pad_y
            ty = y
        else:
            self.h = max(e_size if em else 0, text_h) + 2 * pad_y
            ty = (self.h - text_h) // 2
        # timing of the parts (seconds after the card starts to appear)
        t = 0.16
        if em:
            ex, ey = left, (pad_y if stack else (self.h - e_size) // 2)
            self.elements.append({"kind": "emoji", "spr": Sprite.from_pil(em), "x": ex, "y": ey, "t0": t})
            t += 0.08
        space = hfont.getlength(" ")
        for words in hlines:
            x = text_x
            for w in words:
                self.elements.append({"kind": "word", "spr": text_sprite(w, hfont, INK), "x": x - 2, "y": ty, "t0": t})
                x += hfont.getlength(w) + space
                t += 0.07
            ty += line_h
        self.stat_parsed = parse_stat(stat) if stat else None
        if stat:
            ty += 6
            self.elements.append({"kind": "stat", "text": stat, "font": sfont, "x": text_x - 6, "y": ty, "t0": t + 0.08})
            ty += sfont.size + 22
            t += 0.2
        if plines:
            ty += 14
            for first, line in plines:
                if first:
                    ty += 8
                    dot = Image.new("RGBA", (26, 26), (0, 0, 0, 0))
                    ImageDraw.Draw(dot).ellipse((2, 2, 23, 23), fill=accent + (255,), outline=INK + (255,), width=3)
                    self.elements.append({"kind": "word", "spr": Sprite.from_pil(dot), "x": text_x,
                                          "y": ty + (point_h - 26) // 2, "t0": t})
                self.elements.append({"kind": "word", "spr": text_sprite(line, pfont, (45, 52, 74)),
                                      "x": text_x + 42, "y": ty, "t0": t + 0.04})
                ty += point_h
                t += 0.3 if first else 0.05
        self.ready_at = t + 1.0

        s = self.SHADOW
        im = Image.new("RGBA", (width + 2 * s, self.h + 2 * s), (0, 0, 0, 0))
        shadow = Image.new("L", im.size, 0)
        ImageDraw.Draw(shadow).rounded_rectangle((s + 4, s + 10, s + width + 4, s + self.h + 10), 32, fill=110)
        im.putalpha(shadow.filter(ImageFilter.GaussianBlur(11)))
        body = Image.new("RGBA", (width, self.h), (255, 255, 255, 250))
        ImageDraw.Draw(body).rectangle((0, 0, 15, self.h), fill=accent + (255,))
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        layer.paste(body, (s, s), rounded_mask(width, self.h, 32))
        self.bg = Sprite.from_pil(Image.alpha_composite(im, layer))
        self.full = self.bg.copy()          # everything visible: used for the first scene and while leaving
        for el in self.elements:
            spr = el.get("spr") or text_sprite(el["text"], el["font"], accent, 4)
            blit(self.full.rgb, spr, s + el["x"], s + el["y"])
        self._np = np

    def draw(self, frame, x, y, t, leaving=0.0):
        """t = seconds since the card's scene began; leaving 0..1 while it goes away."""
        if self.empty:
            return
        s = self.SHADOW
        if leaving > 0:
            blit(frame, self.full, x - s, y - s - 26 * ease_in(leaving), 1 - ease_in(leaving))
            return
        if self.instant and not self.stat_parsed:
            blit(frame, self.full, x - s, y - s)
            return
        if not self.instant:
            p = t / 0.34
            if p < 1:
                blit_xf(frame, self.bg, x + self.w / 2, y + self.h / 2 + 22 * (1 - ease_out(p)),
                        0.92 + 0.08 * ease_back(p), 0, clamp(p * 2.6))
            else:
                blit(frame, self.bg, x - s, y - s)
        else:
            blit(frame, self.bg, x - s, y - s)
        for el in self.elements:
            dt = t - (0 if self.instant and el["kind"] != "stat" else el["t0"])
            if self.instant and el["kind"] == "stat":
                dt = t - 0.15
            if dt < 0:
                continue
            if el["kind"] == "emoji":
                spr = el["spr"]
                pop = 1.0 if self.instant else ease_back(dt / 0.34, 2.4)
                bob = 4 * math.sin(2 * math.pi * t / 2.6)
                blit_xf(frame, spr, x + el["x"] + spr.w / 2, y + el["y"] + spr.h / 2 + bob, pop,
                        5 * math.sin(2 * math.pi * t / 3.4), clamp(dt / 0.1) if not self.instant else 1)
            elif el["kind"] == "word":
                a = 1.0 if self.instant else clamp(dt / 0.18)
                blit(frame, el["spr"], x + el["x"], y + el["y"] + 14 * (1 - ease_out(a)), a)
            else:
                count = clamp(dt / 0.95)
                text = stat_at(el["text"], self.stat_parsed, count)
                spr = text_sprite(text, el["font"], self.accent, 4)
                pulse = 1 + 0.09 * math.sin(math.pi * clamp((dt - 0.95) / 0.28)) if self.stat_parsed else 1
                if abs(pulse - 1) > 0.003:
                    blit_xf(frame, spr, x + el["x"] + spr.w / 2, y + el["y"] + spr.h / 2, pulse)
                else:
                    blit(frame, spr, x + el["x"], y + el["y"], clamp(dt / 0.12))


# --------------------------------------------------------------------------- what is inside the frame
class PicturePanel:
    """A picture that slowly pans and zooms inside its frame (never frozen)."""
    QUALITY = 1.22   # the picture is kept a little larger than the frame so zooming in stays sharp

    def __init__(self, path, bw, bh, index=0, quality=None):
        import cv2
        import numpy as np
        from PIL import Image
        try:
            with Image.open(path) as im:
                src = np.asarray(im.convert("RGB"))
        except Exception as e:
            raise MotionError(f"picture {os.path.basename(str(path))} could not be opened: {e}")
        q = quality or self.QUALITY
        sh, sw = src.shape[:2]
        want = bw / bh
        if sw / sh > want:      # too wide: cut the sides
            cw = int(round(sh * want))
            x = (sw - cw) // 2
            src = src[:, x:x + cw]
        else:                   # too tall: cut top and bottom, keeping a little more of the top (faces, skies)
            ch = int(round(sw / want))
            y = int((sh - ch) * 0.42)
            src = src[y:y + ch]
        tw, th = int(bw * q), int(bh * q)
        grow = tw / src.shape[1]
        src = cv2.resize(np.ascontiguousarray(src), (tw, th), interpolation=cv2.INTER_AREA if grow < 1 else cv2.INTER_CUBIC)
        if grow > 1.15:         # enlarged pictures get a light sharpening
            soft = cv2.GaussianBlur(src, (0, 0), 2.2)
            src = cv2.addWeighted(src, 1.45, soft, -0.45, 0)
        self.src, self.bw, self.bh = src, bw, bh
        self.zoom = (1.0, 1.14) if index % 2 == 0 else (1.14, 1.0)
        self.focus = [((0.5, 0.5), (0.5, 0.42)), ((0.3, 0.5), (0.62, 0.5)),
                      ((0.68, 0.42), (0.4, 0.56)), ((0.5, 0.62), (0.5, 0.4))][index % 4]

    def content(self, t, dur):
        import cv2
        import numpy as np
        u = clamp(t / max(0.5, dur), -0.08, 1.08)
        z = max(1.0, self.zoom[0] + (self.zoom[1] - self.zoom[0]) * u)
        fx = self.focus[0][0] + (self.focus[1][0] - self.focus[0][0]) * u
        fy = self.focus[0][1] + (self.focus[1][1] - self.focus[0][1]) * u
        sh, sw = self.src.shape[:2]
        vw, vh = sw / z, sh / z
        m = np.float32([[vw / self.bw, 0, (sw - vw) * clamp(fx)], [0, vh / self.bh, (sh - vh) * clamp(fy)]])
        return cv2.warpAffine(self.src, m, (self.bw, self.bh), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)


class GraphicPanel:
    """Base for scenes drawn here (no picture needed): dark glass panel with a soft light in the middle."""

    def __init__(self, bw, bh, palette, accent):
        import numpy as np
        self.bw, self.bh, self.accent = bw, bh, accent
        top = mix(hex_rgb(palette[0], (11, 29, 58)), (0, 0, 0), 0.45)
        bottom = mix(hex_rgb(palette[1], (17, 96, 122)), (0, 0, 0), 0.5)
        ramp = np.linspace(0, 1, bh, dtype=np.float32)[:, None, None]
        bg = np.float32(top)[None, None, :] * (1 - ramp) + np.float32(bottom)[None, None, :] * ramp
        bg = np.repeat(bg, bw, axis=1).astype(np.uint8)
        glow(bg, soft_disc(int(max(bw, bh) * 0.62), mix(accent, (255, 255, 255), 0.5), 40, 1.8), bw / 2, bh * 0.48)
        self.bg = bg

    def content(self, t, dur):
        frame = self.bg.copy()
        self.paint(frame, t, dur)
        return frame

    def paint(self, frame, t, dur):
        pass


def _rays(size, count=14, alpha=22):
    """Light rays as one grey layer (brightness to add), fading out towards the edge."""
    import numpy as np
    from PIL import Image, ImageDraw
    ss = 2
    im = Image.new("L", (size * ss, size * ss), 0)
    d = ImageDraw.Draw(im)
    for k in range(count):
        a0 = 360 / count * k
        d.pieslice((0, 0, size * ss, size * ss), a0, a0 + 360 / count / 2, fill=alpha)
    arr = np.asarray(im.resize((size, size), Image.LANCZOS), dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    fade = np.clip(1 - np.sqrt((xx - size / 2) ** 2 + (yy - size / 2) ** 2) / (size / 2), 0, 1)
    return np.ascontiguousarray((arr * fade).astype(np.uint8))


def add_rays(frame, rays, cx, cy, angle):
    """Turn the rays by `angle` degrees around (cx, cy) and add their light to the frame."""
    import cv2
    size = rays.shape[0]
    m = cv2.getRotationMatrix2D((size / 2, size / 2), angle, 1.0)
    m[0, 2] += cx - size / 2
    m[1, 2] += cy - size / 2
    grey = cv2.warpAffine(rays, m, (frame.shape[1], frame.shape[0]), flags=cv2.INTER_LINEAR)
    cv2.add(frame, cv2.cvtColor(grey, cv2.COLOR_GRAY2RGB), dst=frame)


def add_light(frame, spr, x, y, strength=1.0):
    """Add a soft light with its top-left corner at (x, y) (cheaper than a see-through blit; right for glows)."""
    import cv2
    x, y = int(round(x)), int(round(y))
    fh, fw = frame.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + spr.w, fw), min(y + spr.h, fh)
    if x0 >= x1 or y0 >= y1 or strength <= 0.01:
        return
    roi = frame[y0:y1, x0:x1]
    light = spr.rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    if strength < 0.99:
        light = cv2.convertScaleAbs(light, alpha=float(strength))
    cv2.add(roi, light, dst=roi)


def glow(frame, spr, cx, cy, strength=1.0):
    add_light(frame, spr, cx - spr.w / 2, cy - spr.h / 2, strength)


def _ring(radius, colour, width=10):
    from PIL import Image, ImageDraw
    ss = 2
    size = (radius * 2 + width * 2) * ss
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((width * ss, width * ss, size - width * ss, size - width * ss),
                               outline=colour + (255,), width=width * ss)
    return Sprite.from_pil(im.resize((size // ss, size // ss), Image.LANCZOS))


def _fit_font(text, max_width, start, weight="ExtraBold", smallest=60):
    size = start
    f = font(size, weight, text)
    while size > smallest and f.getlength(text) > max_width:
        size -= 8
        f = font(size, weight, text)
    return f


class NumberPanel(GraphicPanel):
    """One big number that counts up, with turning light rays behind it."""

    def __init__(self, bw, bh, palette, accent, stat, label=""):
        super().__init__(bw, bh, palette, accent)
        self.stat, self.label = str(stat or "").strip(), str(label or "").strip()
        self.parsed = parse_stat(self.stat)
        self.font = _fit_font(self.stat, bw * 0.84, int(min(bh * 0.36, 300)))
        self.rays = _rays(_even(max(bw, bh) * 1.2))
        self.ring = _ring(int(bh * 0.2), accent, 9)
        lfont = font(52, "SemiBold", self.label)
        self.label_lines = [text_sprite(" ".join(w), lfont, (255, 255, 255))
                            for w in wrap_words(self.label, lfont, bw * 0.86, 2)] if self.label else []

    def paint(self, frame, t, dur):
        cx, cy = self.bw / 2, self.bh * (0.44 if self.label_lines else 0.5)
        add_rays(frame, self.rays, cx, cy, t * 9)
        count = clamp((t - 0.2) / min(1.15, max(0.5, dur * 0.4)))
        spr = text_sprite(stat_at(self.stat, self.parsed, count), self.font, self.accent, 6)
        done = t - 0.2 - min(1.15, max(0.5, dur * 0.4))
        pulse = 1 + 0.1 * math.sin(math.pi * clamp(done / 0.3)) if self.parsed else 1
        blit_xf(frame, spr, cx, cy, ease_back(t / 0.4, 1.4) * pulse, 0, clamp(t / 0.15))
        if 0 < done < 0.7:
            blit_xf(frame, self.ring, cx, cy, 0.6 + 2.4 * ease_out(done / 0.7), 0, 0.7 * (1 - done / 0.7))
        y = cy + self.font.size * 0.62
        for k, line in enumerate(self.label_lines):
            a = clamp((t - 0.45 - 0.12 * k) / 0.25)
            blit(frame, line, cx - line.w / 2, y + 16 * (1 - ease_out(a)), a)
            y += line.h + 2


class ComparePanel(GraphicPanel):
    """Two balls: the small thing and the big thing growing to its real proportion (as far as the screen allows)."""

    def __init__(self, bw, bh, palette, accent, small, big, times):
        super().__init__(bw, bh, palette, accent)
        self.small, self.big = str(small or "").strip()[:26], str(big or "").strip()[:26]
        parsed = parse_stat(str(times or "").lstrip("x×").strip(), years=False)
        if parsed and not parsed["thousands"] and parsed["value"] >= 1000:
            parsed["thousands"] = "," if parsed["decimal"] != "," else "."
        self.ratio = max(1.0, parsed["value"]) if parsed else 2.0
        self.times = parsed
        self.top = int(bh * 0.24)                       # room for the "x 2,150" line
        self.R = int(min(bh * 0.31, bw * 0.29, (bh - self.top - 84) / 2))
        self.r = int(max(7, min(self.R * 0.7, self.R / self.ratio)))
        self.big_ball = ball(self.R, (255, 176, 92), (214, 48, 36))
        self.small_ball = ball(max(self.r, 10), mix(accent, (255, 255, 255), 0.55), accent)
        self.halo = _ring(max(self.r + 16, 26), (255, 255, 255), 4)
        lfont = font(44, "SemiBold", self.small + self.big)
        # the small thing's name stays in its own part of the frame, left of the big ball (two lines if long)
        room = max(120, int(bw * 0.63 - self.R - 40))
        sfont = lfont if lfont.getlength(self.small) <= room else font(40, "SemiBold", self.small)
        lines = wrap_words(self.small, sfont, room, 2) if self.small else []
        self.small_labels = [text_sprite(" ".join(line), sfont, (255, 255, 255), 3) for line in lines if line]
        self.big_label = text_sprite(self.big, _fit_font(self.big, bw - 60, 44, "SemiBold", smallest=30),
                                     (255, 255, 255), 3) if self.big else None
        self.tfont = _fit_font("×" + (str(times) or ""), bw * 0.5, int(min(bh * 0.17, 132)), smallest=48)
        self.glow = soft_disc(int(self.R * 1.55), (255, 120, 60), 62, 1.5)

    def paint(self, frame, t, dur):
        grow_time = min(1.6, max(0.8, dur * 0.5))
        g = ease_io((t - 0.35) / grow_time)
        base_y = self.top + self.R + 6
        sx, bx = self.bw * 0.17, self.bw * 0.63
        r_now = self.r + (self.R - self.r) * g
        glow(frame, self.glow, bx, base_y, 0.25 + 0.75 * g)
        blit_xf(frame, self.big_ball, bx, base_y, max(0.02, r_now / self.R), 0, clamp(t / 0.25))
        a = clamp(t / 0.25)
        blit_xf(frame, self.small_ball, sx, base_y, self.r / max(self.r, 10), 0, a)
        if self.r < 26:  # a tiny dot needs a ring around it to be noticed
            pulse = (t % 1.4) / 1.4
            blit_xf(frame, self.halo, sx, base_y, 0.8 + 0.9 * pulse, 0, 0.8 * (1 - pulse))
        y = base_y + max(self.r, 26) + 26
        for spr in self.small_labels:
            blit(frame, spr, clamp(sx - spr.w / 2, 14, self.bw - spr.w - 14), y, a)
            y += int(spr.h * 0.86)
        if self.big_label:
            la = clamp((t - 0.35 - grow_time * 0.6) / 0.3)
            blit(frame, self.big_label, clamp(bx - self.big_label.w / 2, 14, self.bw - self.big_label.w - 14),
                 base_y + self.R + 14 + 12 * (1 - ease_out(la)), la)
        if self.times:
            text = "×" + format_stat({**self.times, "prefix": "", "suffix": ""}, max(1.0, self.times["value"] * g)
                                     if self.times["value"] >= 1 else self.times["value"])
            spr = text_sprite(text, self.tfont, self.accent, 5)
            done = t - 0.35 - grow_time
            pulse = 1 + 0.1 * math.sin(math.pi * clamp(done / 0.3))
            blit_xf(frame, spr, self.bw / 2, self.top * 0.5, pulse, 0, clamp((t - 0.2) / 0.2))


class QuestionPanel(GraphicPanel):
    """A big bouncing question mark with small ones floating up."""

    def __init__(self, bw, bh, palette, accent):
        super().__init__(bw, bh, palette, accent)
        self.mark = text_sprite("?", font(int(bh * 0.62), "ExtraBold", "?"), accent, 8)
        rnd = random.Random(7)
        self.small = []
        for k in range(7):
            size = rnd.randint(60, 130)
            self.small.append((text_sprite("?", font(size, "Bold", "?"), (255, 255, 255)),
                               rnd.uniform(0.06, 0.94), rnd.uniform(0, 1), rnd.uniform(26, 60), rnd.uniform(0, 6)))
        self.glow = soft_disc(int(bh * 0.5), accent, 60, 1.6)

    def paint(self, frame, t, dur):
        for spr, fx, fy, speed, phase in self.small:
            y = (fy * self.bh - speed * t) % (self.bh + spr.h) - spr.h
            blit_xf(frame, spr, fx * self.bw + 14 * math.sin(t * 1.3 + phase), y + spr.h / 2, 1, 12 * math.sin(t + phase), 0.2)
        cx, cy = self.bw / 2, self.bh * 0.5
        glow(frame, self.glow, cx, cy, 0.8 + 0.2 * math.sin(t * 2.2))
        blit_xf(frame, self.mark, cx, cy + 10 * math.sin(2 * math.pi * t / 2.2), ease_back(t / 0.45, 2.2),
                9 * math.sin(2 * math.pi * t / 2.6), clamp(t / 0.12))


class CtaPanel(GraphicPanel):
    """A subscribe button: a finger presses it, it turns into 'done', a bell rings."""

    def __init__(self, bw, bh, palette, accent, label="SUBSCRIBE"):
        from PIL import Image, ImageDraw
        super().__init__(bw, bh, palette, accent)
        label = (str(label or "").strip() or "SUBSCRIBE")[:16].upper()
        bfont = _fit_font(label, bw * 0.5, 70, "Bold", 40)
        tw = int(bfont.getlength(label))
        w, h = _even(tw + 150), 150
        self.buttons = []
        for colour, tick in (((240, 28, 44), False), ((52, 58, 74), True)):
            im = Image.new("RGBA", (w + 40, h + 44), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            body = Image.new("RGBA", (w, h), colour + (255,))
            shade = Image.new("RGBA", (w, h), mix(colour, (0, 0, 0), 0.35) + (255,))
            im.paste(shade, (20, 26), rounded_mask(w, h, h // 2))
            im.paste(body, (20, 14), rounded_mask(w, h, h // 2))
            asc, desc = bfont.getmetrics()
            tx = 20 + (w - tw) // 2 + (34 if tick else 0)
            d.text((tx, 14 + (h - asc - desc) // 2), label, font=bfont, fill=(255, 255, 255, 255))
            if tick:
                x0, y0 = tx - 62, 14 + h // 2
                d.line([(x0, y0), (x0 + 16, y0 + 18), (x0 + 44, y0 - 20)], fill=(255, 255, 255, 255), width=9, joint="curve")
            self.buttons.append(Sprite.from_pil(im))
        bell = emoji_image("🔔", int(bh * 0.24))
        hand = emoji_image("👆", int(bh * 0.2))
        self.bell = Sprite.from_pil(bell) if bell else None
        self.hand = Sprite.from_pil(hand) if hand else None
        self.dot = soft_disc(16, accent, 255, 0.5)
        self.glow = soft_disc(int(bh * 0.5), (255, 60, 70), 54, 1.6)

    def paint(self, frame, t, dur):
        click = min(1.25, max(0.6, dur * 0.42))
        cx, cy = self.bw / 2, self.bh * 0.58
        after = t - click
        glow(frame, self.glow, cx, cy, 0.8 + 0.2 * math.sin(t * 2.4))
        press = 1 - 0.08 * math.sin(math.pi * clamp((after + 0.06) / 0.2)) if -0.06 < after < 0.14 else 1
        idle = 1 + 0.035 * math.sin(2 * math.pi * t / 1.1) if after < 0 else 1 + 0.05 * math.sin(math.pi * clamp((after - 0.14) / 0.3))
        blit_xf(frame, self.buttons[1 if after >= 0.05 else 0], cx, cy, ease_back(t / 0.4, 1.8) * press * idle, 0, clamp(t / 0.12))
        if 0 <= after < 0.7:
            u = after / 0.7
            for k in range(12):
                ang = 2 * math.pi * k / 12
                blit_xf(frame, self.dot, cx + math.cos(ang) * (90 + 300 * ease_out(u)),
                        cy + math.sin(ang) * (70 + 190 * ease_out(u)), 1.3 - u, 0, 1 - u)
        if self.bell:
            ring = 24 * math.sin(2 * math.pi * 4.2 * after) * math.exp(-2.4 * after) if after > 0 else 4 * math.sin(t * 2)
            blit_xf(frame, self.bell, cx, self.bh * 0.24, ease_back((t - 0.15) / 0.4, 2.0), ring, clamp((t - 0.15) / 0.12))
        if self.hand and after < 0.5:
            u = ease_io(clamp(t / max(0.2, click - 0.05)))
            hx = cx + self.bw * 0.3 * (1 - u) + 50
            hy = cy + self.bh * 0.34 * (1 - u) + 70 + (-12 if -0.06 < after < 0.1 else 0)
            blit_xf(frame, self.hand, hx, hy, 1.0 if not -0.06 < after < 0.1 else 0.9, -18, clamp(t / 0.2) * clamp(1 - after / 0.4))


class IconPanel(GraphicPanel):
    """A big emoji with a glow and dots circling it: used when no fitting picture could be found."""

    def __init__(self, bw, bh, palette, accent, emoji):
        super().__init__(bw, bh, palette, accent)
        im = emoji_image(emoji or "✨", int(bh * 0.5)) or emoji_image("✨", int(bh * 0.5))
        self.icon = Sprite.from_pil(im) if im else None
        self.glow = soft_disc(int(bh * 0.5), accent, 66, 1.5)
        self.rays = _rays(_even(max(bw, bh) * 1.2), 12, 16)
        self.dots = [soft_disc(13, c, 255, 0.5) for c in (accent, (255, 255, 255))]

    def paint(self, frame, t, dur):
        cx, cy = self.bw / 2, self.bh / 2
        add_rays(frame, self.rays, cx, cy, -t * 7)
        glow(frame, self.glow, cx, cy, 0.8 + 0.2 * math.sin(t * 2.1))
        for k in range(10):
            ang = 2 * math.pi * k / 10 + t * 0.7
            dot = self.dots[k % 2]
            blit(frame, dot, cx + math.cos(ang) * self.bh * 0.4 - dot.w / 2, cy + math.sin(ang) * self.bh * 0.34 - dot.h / 2,
                 0.6 + 0.35 * math.sin(t * 3 + k))
        if self.icon:
            blit_xf(frame, self.icon, cx, cy + 12 * math.sin(2 * math.pi * t / 2.4), ease_back(t / 0.45, 2.0),
                    4 * math.sin(2 * math.pi * t / 3.1), clamp(t / 0.12))


def make_panel(scene, bw, bh, palette, accent, index):
    kind = scene.get("kind") or "picture"
    if kind == "picture" and scene.get("picture"):
        return PicturePanel(scene["picture"], bw, bh, index)
    if kind == "number" and str(scene.get("stat") or "").strip():
        return NumberPanel(bw, bh, palette, accent, scene["stat"], scene.get("label") or "")
    if kind == "compare" and parse_stat(str(scene.get("times") or "").lstrip("x×").strip(), years=False):
        return ComparePanel(bw, bh, palette, accent, scene.get("small"), scene.get("big"), scene.get("times"))
    if kind == "question":
        return QuestionPanel(bw, bh, palette, accent)
    if kind == "cta":
        return CtaPanel(bw, bh, palette, accent, scene.get("label") or "SUBSCRIBE")
    return IconPanel(bw, bh, palette, accent, scene.get("emoji") or "✨")


# --------------------------------------------------------------------------- the frame around the content
class Frame:
    """White rounded frame with a soft shadow; the content is put inside it every frame."""
    PAD, BORDER, RADIUS = 46, 8, 28

    def __init__(self, bw, bh):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFilter
        p, b = self.PAD, self.BORDER
        self.bw, self.bh = bw, bh
        size = (bw + 2 * p, bh + 2 * p)
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        shadow = Image.new("L", size, 0)
        ImageDraw.Draw(shadow).rounded_rectangle((p - b + 8, p - b + 18, p + bw + b + 8, p + bh + b + 18), 36, fill=150)
        im.putalpha(shadow.filter(ImageFilter.GaussianBlur(16)))
        layer = Image.new("RGBA", size, (0, 0, 0, 0))
        layer.paste(Image.new("RGBA", (bw + 2 * b, bh + 2 * b), (255, 255, 255, 255)), (p - b, p - b),
                    rounded_mask(bw + 2 * b, bh + 2 * b, self.RADIUS + b))
        self.spr = Sprite.from_pil(Image.alpha_composite(im, layer))
        r = self.RADIUS
        mask = np.asarray(rounded_mask(bw, bh, r), dtype=np.float32) / 255.0
        self.corners = [(slice(0, r), slice(0, r)), (slice(0, r), slice(bw - r, bw)),
                        (slice(bh - r, bh), slice(0, r)), (slice(bh - r, bh), slice(bw - r, bw))]
        self.corner_masks = [mask[ys, xs][..., None].copy() for ys, xs in self.corners]

    def _round(self, content):
        for (ys, xs), m in zip(self.corners, self.corner_masks):
            c = content[ys, xs]
            c[:] = (c * m + 255.0 * (1 - m)).astype("uint8")

    def draw(self, frame, content, x, y, dx=0.0, dy=0.0, scale=1.0, opacity=1.0):
        p = self.PAD
        self._round(content)
        if abs(scale - 1) < 0.002 and opacity > 0.996:
            blit(frame, self.spr, x - p + dx, y - p + dy)
            xi, yi = int(round(x + dx)), int(round(y + dy))
            fh, fw = frame.shape[:2]
            x0, y0, x1, y1 = max(xi, 0), max(yi, 0), min(xi + self.bw, fw), min(yi + self.bh, fh)
            if x0 < x1 and y0 < y1:
                frame[y0:y1, x0:x1] = content[y0 - yi:y1 - yi, x0 - xi:x1 - xi]
            return
        rgb = self.spr.rgb.copy()
        rgb[p:p + self.bh, p:p + self.bw] = content
        blit_xf(frame, Sprite(rgb, self.spr.a3), x + self.bw / 2 + dx, y + self.bh / 2 + dy, scale, 0, opacity)


# --------------------------------------------------------------------------- background
class Backdrop:
    """Colour gradient with a faint dot pattern and big soft lights drifting upwards."""

    def __init__(self, width, height, palette, seed=3):
        import numpy as np
        top, bottom = hex_rgb(palette[0], (11, 29, 58)), hex_rgb(palette[1] if len(palette) > 1 else "", (17, 96, 122))
        accent = hex_rgb(palette[2] if len(palette) > 2 else "", (255, 210, 63))
        ramp = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
        bg = np.float32(top)[None, None, :] * (1 - ramp) + np.float32(bottom)[None, None, :] * ramp
        bg = np.ascontiguousarray(np.repeat(bg, width, axis=1).astype(np.uint8))
        dot = soft_disc(4, (255, 255, 255), 30, 0.4)
        step = 54 if height >= width else 48
        for row, y in enumerate(range(10, height, step)):
            for x in range(10 + (row % 2) * step // 2, width, step):
                blit(bg, dot, x, y)
        self.bg, self.w, self.h = bg, width, height
        rnd = random.Random(seed)
        unit = max(width, height) / 1920
        sprites = [soft_disc(int(r * unit), c, a, 1.4) for r, c, a in
                   ((230, (255, 255, 255), 20), (150, accent, 26), (95, (255, 255, 255), 24), (300, accent, 14))]
        self.lights = [(sprites[k % len(sprites)], rnd.uniform(0, 1), rnd.uniform(0, 1), rnd.uniform(10, 34) * unit,
                        rnd.uniform(20, 70) * unit, rnd.uniform(0.15, 0.5), rnd.uniform(0, 6.3)) for k in range(11)]

    def draw(self, frame, t):
        import numpy as np
        np.copyto(frame, self.bg)
        for spr, fx, fy, speed, sway, ws, phase in self.lights:
            span = self.h + spr.h
            y = (fy * span - speed * t) % span - spr.h
            add_light(frame, spr, fx * self.w - spr.w / 2 + sway * math.sin(t * ws + phase), y)


# --------------------------------------------------------------------------- putting a video together
def _palette(palette):
    if isinstance(palette, str):
        palette = [c.strip() for c in palette.split(",") if c.strip()]
    palette = list(palette or [])
    return (palette + DEFAULT_PALETTE[len(palette):])[:3]


PART = ".part.mp4"   # the video is written under this name and renamed when it is complete


def _encoder(out_path, width, height, fps):
    log = open(out_path + ".ffmpeg.log", "w")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "15", "-pix_fmt", "yuv420p", "-r", str(fps), out_path + PART],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
    try:
        import fcntl
        fcntl.fcntl(proc.stdin.fileno(), 1031, 1 << 20)   # F_SETPIPE_SZ (Linux)
    except (ImportError, OSError, ValueError):
        pass
    return proc, log


def _finish(proc, log, out_path):
    try:
        proc.stdin.close()
    except OSError:
        pass
    code = proc.wait()
    log.close()
    err = ""
    try:
        with open(out_path + ".ffmpeg.log") as f:
            err = f.read()[-400:]
        os.remove(out_path + ".ffmpeg.log")
    except OSError:
        pass
    if code != 0 or not os.path.exists(out_path + PART):
        _drop(out_path)
        raise MotionError(f"FFmpeg could not encode the animation: {err}")
    os.replace(out_path + PART, out_path)


def _abort(proc, log, out_path):
    """Stop the encoder and leave no half-written video behind."""
    proc.kill()
    try:
        proc.wait(timeout=10)
    except Exception:
        pass
    log.close()
    _drop(out_path)


def _drop(out_path):
    for name in (out_path + PART, out_path + ".ffmpeg.log"):
        try:
            os.remove(name)
        except OSError:
            pass


def _timed(scenes, duration):
    """Scenes with start/end on the timeline (missing times are spread evenly); the last one ends with the video."""
    scenes = [dict(s) for s in scenes]
    n = len(scenes)
    if not n:
        raise MotionError("No scenes to animate.")
    if any(s.get("start") is None or s.get("end") is None for s in scenes):
        for i, s in enumerate(scenes):
            s["start"], s["end"] = duration * i / n, duration * (i + 1) / n
    for i, s in enumerate(scenes):
        s["start"] = 0.0 if i == 0 else float(scenes[i - 1]["end"])
        s["end"] = duration if i == n - 1 else max(s["start"] + 0.4, float(s["end"]))
    return scenes


def _panel_key(s):
    kind = s.get("kind") or "picture"
    return ("picture", s.get("picture")) if kind == "picture" and s.get("picture") else None


def render(scenes, out_path, width, height, duration, palette=None, cards=True, stills_dir=None, log=None, stop=None,
           fps=FPS, seed=3):
    """Draw the whole background video. scenes: see the module text. cards=False shows the pictures full screen.
    stills_dir: one PNG per scene (scene_1.png ...) is saved there for the quality check and the thumbnail.
    stop: function returning True when the user pressed Stop."""
    import cv2
    import numpy as np
    from PIL import Image
    log = log or logging.info
    cv2.setNumThreads(4)     # more threads only fight with the video encoder for the same cores
    palette = _palette(palette)
    accent = hex_rgb(palette[2])
    duration = max(1.0, float(duration))
    scenes = _timed(scenes, duration)
    total = max(1, int(round(duration * fps)))
    if not cards:
        return _render_full(scenes, out_path, width, height, total, fps, stills_dir, log, stop)

    stack = width > height
    card_w = 640 if stack else width - 120
    if stack and width != 1920:
        card_w = int(640 * width / 1920)
    card_objs = []
    for i, s in enumerate(scenes):
        # the big number of a "number" or "compare" scene is shown in the frame, not on the card as well
        card_objs.append(Card(s, card_w, stack, accent, instant=(i == 0),
                              show_stat=(s.get("kind") not in ("number", "compare"))))
    has_cards = any(not c.empty for c in card_objs)
    lay = Layout(width, height, [c.h for c in card_objs if not c.empty], has_cards)
    frame_art = Frame(lay.bw, lay.bh)
    backdrop = Backdrop(width, height, palette, seed)

    # consecutive scenes that show the same picture share one frame (it keeps moving instead of re-entering)
    runs = []
    for i, s in enumerate(scenes):
        key = _panel_key(s)
        if runs and key and runs[-1]["key"] == key:
            runs[-1]["end"] = s["end"]
            runs[-1]["scenes"].append(i)
        else:
            runs.append({"key": key, "start": s["start"], "end": s["end"], "scenes": [i], "scene": s, "index": len(runs)})
    panels = {}

    def panel_of(run):
        if run["index"] not in panels:
            try:
                panels[run["index"]] = make_panel(run["scene"], lay.bw, lay.bh, palette, accent, run["index"])
            except MotionError as e:
                logging.warning(f"Scene {run['scenes'][0] + 1}: {e}; showing an icon instead.")
                panels[run["index"]] = IconPanel(lay.bw, lay.bh, palette, accent, run["scene"].get("emoji"))
            for old in [k for k in panels if k < run["index"] - 1]:
                del panels[old]
        return panels[run["index"]]

    still_at = {}
    if stills_dir:
        os.makedirs(stills_dir, exist_ok=True)
        for i, s in enumerate(scenes):
            # late enough for the animations to have settled, never past the scene
            still_at[min(total - 1, int((s["start"] + min((s["end"] - s["start"]) * 0.8, 2.6)) * fps))] = i

    x0, y0 = lay.box[0], lay.box[1]
    frame = np.empty((height, width, 3), np.uint8)
    proc, enc_log = _encoder(out_path, width, height, fps)
    IN, OUT, LEAD = 0.5, 0.36, 0.08
    try:
        run_i = card_i = 0
        for n in range(total):
            if stop and n % 25 == 0 and stop():
                raise InterruptedError("stopped")
            t = n / fps
            backdrop.draw(frame, t)
            while run_i + 1 < len(runs) and t >= runs[run_i + 1]["start"] - LEAD:
                run_i += 1
            # the frame that is leaving (pushed out by the next one)
            if run_i > 0:
                prev = runs[run_i - 1]
                q = (t - (prev["end"] - LEAD - 0.04)) / OUT
                if 0 <= q < 1:
                    side = -1 if run_i % 2 else 1
                    e = ease_in(q)
                    frame_art.draw(frame, panel_of(prev).content(t - prev["start"], prev["end"] - prev["start"]), x0, y0,
                                   dx=side * 190 * e, scale=1 - 0.1 * e, opacity=1 - e)
            run = runs[run_i]
            local = t - run["start"]
            content = panel_of(run).content(local, run["end"] - run["start"])
            if run_i == 0:
                frame_art.draw(frame, content, x0, y0)
            else:
                p = (t - (run["start"] - LEAD)) / IN
                side = 1 if run_i % 2 else -1
                frame_art.draw(frame, content, x0, y0, dx=side * 210 * (1 - ease_back(p, 1.1)),
                               scale=0.9 + 0.1 * ease_out(p), opacity=clamp(p * 2.4))
            # cards
            while card_i + 1 < len(scenes) and t >= scenes[card_i + 1]["start"]:
                card_i += 1
            if card_i > 0:
                prev_card, ps = card_objs[card_i - 1], scenes[card_i - 1]
                q = (t - ps["end"] + 0.06) / 0.24
                if not prev_card.empty and 0 <= q < 1:
                    cx, cy = lay.card_xy(prev_card.h)
                    prev_card.draw(frame, cx, cy, t - ps["start"], leaving=max(q, 0.001))
            card, cs = card_objs[card_i], scenes[card_i]
            if not card.empty:
                cx, cy = lay.card_xy(card.h)
                lt = t - cs["start"] - (0 if card_i == 0 else 0.1)
                if lt >= 0:
                    card.draw(frame, cx, cy, lt)
            proc.stdin.write(frame.data)
            if n in still_at:
                Image.fromarray(frame).save(os.path.join(stills_dir, f"scene_{still_at[n] + 1}.png"))
            if n and n % (fps * 20) == 0:
                log(f"Animating... {int(100 * n / total)}%")
    except BrokenPipeError:
        pass
    except BaseException:
        _abort(proc, enc_log, out_path)
        raise
    _finish(proc, enc_log, out_path)
    return {"scenes": len(scenes), "frames": total}


def _render_full(scenes, out_path, width, height, total, fps, stills_dir, log, stop, fade=0.45):
    """Story pictures shown full screen: each one pans and zooms, and melts into the next."""
    import cv2
    import numpy as np
    from PIL import Image
    runs = []
    for i, s in enumerate(scenes):
        key = s.get("picture")
        if runs and (not key or runs[-1]["key"] == key):
            runs[-1]["end"] = s["end"]          # a scene without its own picture keeps the one before it
        elif key:
            runs.append({"key": key, "start": s["start"] if runs else 0.0, "end": s["end"], "index": len(runs), "first": i})
    if not runs:
        raise MotionError("No pictures to show.")
    panels = {}

    def panel_of(run):
        if run["index"] not in panels:
            panels[run["index"]] = PicturePanel(run["key"], width, height, run["index"], quality=1.14)
            for old in [k for k in panels if k < run["index"] - 1]:
                del panels[old]
        return panels[run["index"]]

    still_at = {}
    if stills_dir:
        os.makedirs(stills_dir, exist_ok=True)
        for i, s in enumerate(scenes):
            still_at[min(total - 1, int((s["start"] + s["end"]) / 2 * fps))] = i
    proc, enc_log = _encoder(out_path, width, height, fps)
    try:
        run_i = 0
        for n in range(total):
            if stop and n % 25 == 0 and stop():
                raise InterruptedError("stopped")
            t = n / fps
            while run_i + 1 < len(runs) and t >= runs[run_i + 1]["start"]:
                run_i += 1
            run = runs[run_i]
            frame = panel_of(run).content(t - run["start"], run["end"] - run["start"] + fade)
            a = (t - run["start"]) / fade
            if run_i > 0 and a < 1:
                prev = runs[run_i - 1]
                old = panel_of(prev).content(t - prev["start"], prev["end"] - prev["start"] + fade)
                frame = cv2.addWeighted(old, 1 - ease_io(a), frame, ease_io(a), 0)
            frame = np.ascontiguousarray(frame)
            proc.stdin.write(frame.data)
            if n in still_at:
                Image.fromarray(frame).save(os.path.join(stills_dir, f"scene_{still_at[n] + 1}.png"))
            if n and n % (fps * 20) == 0:
                log(f"Animating... {int(100 * n / total)}%")
    except BrokenPipeError:
        pass
    except BaseException:
        _abort(proc, enc_log, out_path)
        raise
    _finish(proc, enc_log, out_path)
    return {"scenes": len(scenes), "frames": total}
