"""Background visuals for the Studio pipeline.

Every mode produces one silent background.mp4 that matches the video shape and the voice length:

* Website Recording   - full-page captures of web pages, scrolled smoothly (headless Chromium)
* My Images & Clips   - the user's own pictures (slow zoom) and video clips (trimmed / looped)
* Free Photos         - openly licensed photos from Openverse, one per few seconds, with credits
* AI Pictures         - Gemini-generated pictures, one per few seconds
* AI Illustrations    - animated explainer scenes: a checked picture of what is being said (free picture AI or a
                        real photo from NASA / public-domain libraries) or an animated graphic (server/core/motion.py)
* Stock Video (Free)  - the user's own clip library (assets/stock_clips, matched by file name), then free
                        Wikimedia Commons clips (no key; Pixabay too if a key is set), then free photos
"""
import base64
import ipaddress
import hashlib
import json
import logging
import os
import re
import socket
import subprocess
import threading
import time
from urllib.parse import urlparse

import requests

WEBSITE_MODE = "Website Recording"
MY_MEDIA_MODE = "My Images & Clips"
OPENVERSE_MODE = "Free Photos (Openverse)"
GEMINI_PICTURES_MODE = "AI Pictures (Gemini)"
STOCK_VIDEO_MODE = "Stock Video (Free)"
ILLUSTRATION_MODE = "AI Illustrations (Free)"
CARTOON_MODE = "3D Cartoon (Free)"  # real 3D animation drawn on this server (server/core/cartoon3d)
CARTOON_2D_MODE = "2D Cartoon (Free)"  # the same animation drawn flat with outlines, like a classic 2D cartoon
CARTOON_MODES = (CARTOON_MODE, CARTOON_2D_MODE)
DEFAULT_ILLUSTRATION_STYLE = ("flat 2D vector cartoon illustration, bold clean outlines, bright friendly colours, "
                              "simple shapes, explainer-video style, clear focal point, plain background")
LEGACY_STOCK_VIDEO_MODE = "Stock Video (Pixabay)"  # old name, still accepted
VISUAL_MODES = {WEBSITE_MODE, MY_MEDIA_MODE, OPENVERSE_MODE, GEMINI_PICTURES_MODE, STOCK_VIDEO_MODE,
                LEGACY_STOCK_VIDEO_MODE, ILLUSTRATION_MODE, CARTOON_MODE, CARTOON_2D_MODE}

MEDIA_DIR = os.path.join("assets", "media")
STOCK_CLIPS_DIR = os.path.join("assets", "stock_clips")  # the user's own reusable stock footage
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v", ".mkv"}
FPS = 25
USER_AGENT = "AIContentStudio/2.0 (+self-hosted video tool)"
GEMINI_IMAGE_MODEL = "gemini-3.1-flash-image"


class VisualsError(RuntimeError):
    pass


# --------------------------------------------------------------------------- helpers
def output_size(aspect: str):
    aspect = str(aspect or "16:9")
    if aspect.startswith("9:16"):
        return 1080, 1920
    if aspect.startswith("1:1"):
        return 1080, 1080
    return 1920, 1080


def _ffmpeg(args, what):
    result = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise VisualsError(f"FFmpeg failed while {what}: {result.stderr[-400:]}")


# Intermediate clips are encoded again later, so they are kept almost lossless here.
_ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def render_image_clip(image_path, out_path, duration, width, height, index=0):
    """Still picture -> clip with a slow zoom (alternating in / out) so it never looks frozen.

    Pictures whose shape is far from the screen's (e.g. a wide screenshot in a vertical video) are shown
    whole on top of a blurred copy of themselves instead of being cropped.
    """
    from PIL import Image
    with Image.open(image_path) as img:
        img_ratio = img.width / max(1, img.height)
    screen_ratio = width / height
    if img_ratio / screen_ratio < 0.5:
        # Very tall picture (e.g. a full-page screenshot): scroll through it like a web page.
        render_scroll_clip(image_path, out_path, duration, width, height)
        return
    fits = 0.8 < img_ratio / screen_ratio < 1.25
    frames = max(1, int(round(duration * FPS)))
    big_w, big_h = width * 2, height * 2  # zoom on a larger canvas to avoid jitter
    max_zoom = 1.12 if fits else 1.06
    step = (max_zoom - 1) / frames
    zoom = f"min(1+{step:.6f}*on,{max_zoom})" if index % 2 == 0 else f"max({max_zoom}-{step:.6f}*on,1)"
    # Zoom towards a different point each time (centre, left third, right third) so shots do not feel the same.
    px, py = [(0.5, 0.5), (0.5, 0.45), (0.32, 0.5), (0.68, 0.45)][index % 4] if fits else (0.5, 0.5)
    zoompan = (f"zoompan=z='{zoom}':x='(iw-iw/zoom)*{px}':y='(ih-ih/zoom)*{py}':d={frames}:s={width}x{height}:fps={FPS}")
    if fits:
        graph = f"[0:v]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},setsar=1,{zoompan}[v]"
    else:
        pad_w, pad_h = int(big_w * 0.92), int(big_h * 0.92)
        graph = (f"[0:v]split[a][b];"
                 f"[a]scale={big_w // 4}:{big_h // 4}:force_original_aspect_ratio=increase,crop={big_w // 4}:{big_h // 4},"
                 f"boxblur=20:2,eq=brightness=-0.12,scale={big_w}:{big_h}[bg];"
                 f"[b]scale={pad_w}:{pad_h}:force_original_aspect_ratio=decrease[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,{zoompan}[v]")
    _ffmpeg(["-i", image_path, "-filter_complex", graph, "-map", "[v]", "-frames:v", str(frames), *_ENCODE, out_path],
            "animating a picture")


def render_video_clip(video_path, out_path, duration, width, height, start=0.0):
    """Clip -> exact length (looped if short), cropped to fill the screen, no sound."""
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1,fps={FPS}"
    seek = ["-ss", f"{start:.2f}"] if start > 0 else ["-stream_loop", "-1"]
    _ffmpeg([*seek, "-i", video_path, "-t", f"{duration:.3f}", "-vf", vf, *_ENCODE, out_path], "preparing a video clip")


def render_scroll_clip(screenshot_path, out_path, duration, width, height):
    """Full-page screenshot -> pause at the top, smooth eased scroll, short pause at the end."""
    from PIL import Image
    with Image.open(screenshot_path) as img:
        shot_w, shot_h = img.size
    scaled_h = int(shot_h * width / shot_w)
    if scaled_h <= height:
        render_image_clip(screenshot_path, out_path, duration, width, height)
        return
    hold_start, hold_end = 1.2, 1.0
    travel_time = max(0.5, duration - hold_start - hold_end)
    # Keep the scroll readable: at most ~260 output pixels per second.
    distance = min(scaled_h - height, int(travel_time * 260))
    progress = f"clip((t-{hold_start})/{travel_time:.3f},0,1)"
    y_expr = f"{distance}*(1-cos(PI*{progress}))/2"
    vf = (f"scale={width}:-2,loop=loop=-1:size=1:start=0,setpts=N/{FPS}/TB,"
          f"crop={width}:{height}:0:'{y_expr}',setsar=1")
    _ffmpeg(["-i", screenshot_path, "-vf", vf, "-t", f"{duration:.3f}", *_ENCODE, out_path], "scrolling a web page")


def concat_clips(clip_paths, out_path):
    list_file = out_path + ".txt"
    with open(list_file, "w") as f:
        for p in clip_paths:
            f.write(f"file '{os.path.abspath(p)}'\n")
    _ffmpeg(["-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", out_path], "joining clips")
    os.remove(list_file)


def crossfade_clips(clip_paths, lengths, fade, out_path):
    """Join clips with a soft cross-fade. `lengths` are the real clip lengths (already including the overlap)."""
    if len(clip_paths) == 1:
        os.replace(clip_paths[0], out_path)
        return
    inputs, graph, position, last = [], [], 0.0, "[0:v]"
    for p in clip_paths:
        inputs += ["-i", p]
    for i in range(1, len(clip_paths)):
        position += lengths[i - 1] - fade
        tag = f"[x{i}]"
        graph.append(f"{last}[{i}:v]xfade=transition=fade:duration={fade:.3f}:offset={position:.3f}{tag}")
        last = tag
    _ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", last, *_ENCODE, out_path], "joining scenes")


def render_panel_clip(scene, out_path, duration, width, height, index=0):
    """Infographic scene: the layout (card, frame) stays still and sharp; only the picture inside its
    frame moves slowly. `scene` = {"picture", "overlay", "box"} from compose_scene()."""
    x0, y0, x1, y1 = scene["box"]
    bw, bh = x1 - x0, y1 - y0
    frames = max(1, int(round(duration * FPS)))
    max_zoom = 1.10
    step = (max_zoom - 1) / frames
    zoom = f"min(1+{step:.6f}*on,{max_zoom})" if index % 2 == 0 else f"max({max_zoom}-{step:.6f}*on,1)"
    px = [0.5, 0.5, 0.35, 0.65][index % 4]
    graph = (f"[1:v]scale={bw * 2}:{bh * 2}:force_original_aspect_ratio=increase,crop={bw * 2}:{bh * 2},setsar=1,"
             f"zoompan=z='{zoom}':x='(iw-iw/zoom)*{px}':y='(ih-ih/zoom)*0.5':d={frames}:s={bw}x{bh}:fps={FPS}[pic];"
             f"color=c=black:s={width}x{height}:r={FPS}[bg];[bg][pic]overlay={x0}:{y0}[a];"
             f"[a][0:v]overlay=0:0:format=auto[v]")
    _ffmpeg(["-loop", "1", "-framerate", str(FPS), "-i", scene["overlay"], "-i", scene["picture"],
             "-filter_complex", graph, "-map", "[v]", "-frames:v", str(frames), *_ENCODE, out_path],
            "animating an infographic scene")


def build_from_items(items, total_duration, width, height, workdir, out_path, log=logging.info, durations=None, fade=0.0):
    """items: list of (kind, source) with kind in {'image', 'video', 'scroll', 'panel'}.
    Each gets an equal share of the time, or `durations[i]` seconds. `fade` > 0 cross-fades between items."""
    if not items:
        raise VisualsError("No pictures or clips to build the background from.")
    os.makedirs(workdir, exist_ok=True)
    if durations and len(durations) == len(items):
        shares = [max(0.6, float(d)) for d in durations]
    else:
        shares = [max(1.5, total_duration / len(items))] * len(items)
    fade = min(float(fade or 0), min(shares) / 3) if len(items) > 1 else 0.0
    if fade < 0.12:
        fade = 0.0
    clips, lengths = [], []
    for i, (kind, path) in enumerate(items):
        clip = os.path.join(workdir, f"part_{i:03d}.mp4")
        # with cross-fades each clip also covers half of the fade before and after it
        length = shares[i] + (fade / 2 if i > 0 else 0) + (fade / 2 if i < len(items) - 1 else 0)
        log(f"Preparing visual {i + 1}/{len(items)} ({kind})...")
        if kind == "video":
            start = 0.0
            source_len = _media_duration(path)
            if source_len > length + 2:
                # Skip intros/titles: start about a quarter in, but keep a full share of footage.
                start = min(source_len * 0.25, source_len - length - 0.5)
            render_video_clip(path, clip, length, width, height, start=start)
        elif kind == "scroll":
            render_scroll_clip(path, clip, length, width, height)
        elif kind == "panel":
            render_panel_clip(path, clip, length, width, height, index=i)
        else:
            render_image_clip(path, clip, length, width, height, index=i)
        clips.append(clip)
        lengths.append(max(1, int(round(length * FPS))) / FPS)
    if fade:
        crossfade_clips(clips, lengths, fade, out_path)
    else:
        concat_clips(clips, out_path)
    for c in clips:
        try:
            os.remove(c)
        except OSError:
            pass


def _media_duration(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except (ValueError, subprocess.SubprocessError, OSError):
        return 0.0


def segment_texts(words, script, total_duration, count):
    """Split the narration into `count` time slices and return the words spoken in each."""
    if words:
        span = total_duration / count
        texts = []
        for i in range(count):
            chunk = " ".join(w["word"].strip() for w in words if i * span <= w.get("start", 0) < (i + 1) * span)
            texts.append(chunk.strip())
        if any(texts):
            return [t or script[:200] for t in texts]
    tokens = re.sub(r"\([^)]*\)", " ", script or "").split()
    size = max(1, len(tokens) // count)
    return [" ".join(tokens[i * size:(i + 1) * size]) or " ".join(tokens[:30]) for i in range(count)]


def _ask_json_list(google_client, prompt, count):
    try:
        raw = google_client._generate_text(prompt, as_json=True)
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        data = json.loads(match.group(0) if match else raw)
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [])
        items = [str(x).strip() for x in data if str(x).strip()]
        return items[:count] if len(items) >= count else items + [items[-1] if items else ""] * (count - len(items))
    except Exception as e:
        logging.warning(f"Could not get a list from the text AI: {e}")
        return [""] * count


# --------------------------------------------------------------------------- A. website recording
def check_public_url(url: str) -> str:
    """Only allow public http(s) pages, never this server or private networks."""
    url = (url or "").strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise VisualsError(f"Not a valid web address: {url}")
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror:
        raise VisualsError(f"Could not find the website {parsed.hostname}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise VisualsError(f"{parsed.hostname} is not a public website")
    return url


def find_urls(*texts):
    found = []
    for text in texts:
        for m in re.finditer(r"(https?://[^\s,)]+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|ai|co|app|dev|in|uk|de|pk|me|xyz|tech|store|shop)\b(?:/[^\s,)]*)?)", text or "", re.I):
            url = m.group(1).rstrip(".")
            if url.lower() not in (u.lower() for u in found):
                found.append(url)
    return found


def capture_website(url, out_png, aspect):
    """Full-page screenshot at a viewport that maps exactly onto the output size."""
    from playwright.sync_api import sync_playwright
    width, height = output_size(aspect)
    if width == 1080 and height == 1920:
        viewport, scale, mobile = (432, 768), 2.5, True
    elif width == height:
        viewport, scale, mobile = (720, 720), 1.5, False
    else:
        viewport, scale, mobile = (1280, 720), 1.5, False
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            context = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]},
                                          device_scale_factor=scale, is_mobile=mobile, has_touch=mobile,
                                          user_agent=None if not mobile else
                                          "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
                                          "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
            page = context.new_page()
            try:
                page.goto(url, wait_until="networkidle", timeout=45000)
            except Exception:
                page.goto(url, wait_until="load", timeout=45000)
            # Scroll through once so lazy images and scroll animations load, then return to the top.
            page.evaluate("""async () => {
                const delay = ms => new Promise(r => setTimeout(r, ms));
                const max = Math.min(document.body.scrollHeight, 20000);
                for (let y = 0; y < max; y += Math.floor(window.innerHeight * 0.8)) { window.scrollTo(0, y); await delay(150); }
                window.scrollTo(0, 0); await delay(600);
            }""")
            page.wait_for_timeout(800)
            # Chromium cannot capture images taller than ~16k device pixels, so cap the captured height.
            max_css_height = int(15500 / scale)
            page_height = page.evaluate("() => document.documentElement.scrollHeight")
            page.screenshot(path=out_png, full_page=True,
                            clip={"x": 0, "y": 0, "width": viewport[0],
                                  "height": max(viewport[1], min(page_height, max_css_height))})
        finally:
            browser.close()


def build_website(urls, total_duration, width, height, aspect, workdir, out_path, log):
    os.makedirs(workdir, exist_ok=True)
    items = []
    for i, raw in enumerate(urls[:6]):
        try:
            url = check_public_url(raw)
            shot = os.path.join(workdir, f"page_{i + 1}.png")
            log(f"Opening {url} ...")
            capture_website(url, shot, aspect)
            items.append(("scroll", shot))
        except Exception as e:
            log(f"Could not capture {raw}: {e}")
    if not items:
        raise VisualsError("None of the web pages could be opened. Check the addresses in step 3.")
    build_from_items(items, total_duration, width, height, workdir, out_path, log)
    return len(items)


# --------------------------------------------------------------------------- B. my images & clips
def resolve_media(name, folder=MEDIA_DIR):
    name = os.path.basename(str(name or "").strip())
    ext = os.path.splitext(name)[1].lower()
    path = os.path.join(folder, name)
    allowed = VIDEO_EXTENSIONS if folder == STOCK_CLIPS_DIR else IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
    if name and ext in allowed and os.path.isfile(path):
        return ("video" if ext in VIDEO_EXTENSIONS else "image"), path
    return None


def build_my_media(names, total_duration, width, height, workdir, out_path, log):
    items = [m for m in (resolve_media(n) for n in names) if m]
    if not items:
        raise VisualsError("No pictures or clips were selected in step 3.")
    # Repeat the selection if each item would otherwise stay on screen for more than ~8 seconds.
    repeats = max(1, int(total_duration // (8 * len(items))))
    build_from_items(items * repeats, total_duration, width, height, workdir, out_path, log)
    return len(items)


# --------------------------------------------------------------------------- D. Openverse
_ARCHIVE_WORDS = re.compile(r"poster|vintage|illustration|drawing|painting|engraving|lithograph|etching|"
                            r"historic|antique|retro|archive|woodcut|\b1[6-9]\d\d\b|public domain art|"
                            r"advertisement|advert|newspaper|magazine|catalog|label|stamp|manuscript|ephemera|"
                            r"chromolithograph|postcard|tablets|medicine|victorian|old book|book page", re.I)


def openverse_download(query, out_path, aspect, used_ids):
    """Search Openverse for an openly licensed photo and download it. Returns a credit line or None."""
    shape = "tall" if aspect.startswith("9:16") else "square" if aspect.startswith("1:1") else "wide"
    # Professional CC0 stock sources first (no credit needed), then the wider Openverse library.
    stock = {"source": "stocksnap,rawpixel,nappy,wordpress"}
    for params in ({**stock, "aspect_ratio": shape}, stock, {"aspect_ratio": shape}, {}):
        try:
            r = requests.get("https://api.openverse.org/v1/images/", timeout=25, headers={"User-Agent": USER_AGENT},
                             params={"q": query, "license_type": "commercial,modification", "page_size": 20,
                                     "mature": "false", **params})
            if r.status_code == 429:
                raise VisualsError("Openverse is busy (too many requests). Try again in a few minutes.")
            results = r.json().get("results", []) if r.ok else []
        except (requests.RequestException, ValueError):
            results = []
        # Modern stock photos first; skip archive artwork (posters, engravings, old prints).
        rank = {"stocksnap": 0, "nappy": 1, "wordpress": 1}
        results.sort(key=lambda it: rank.get(it.get("source"), 2))
        for item in results:
            if item.get("id") in used_ids or (item.get("width") or 0) < 500:
                continue
            if _ARCHIVE_WORDS.search(f"{item.get('title') or ''} {' '.join(t.get('name', '') for t in item.get('tags') or [])}"):
                continue
            for src in (item.get("url"), item.get("thumbnail")):
                if not src:
                    continue
                try:
                    img = requests.get(src, timeout=60, headers={"User-Agent": USER_AGENT})
                    if (not img.ok or not img.headers.get("content-type", "").startswith("image/")
                            or not 10_000 < len(img.content) < 40_000_000):
                        continue
                    with open(out_path, "wb") as f:
                        f.write(img.content)
                    from PIL import Image
                    with Image.open(out_path) as im:
                        im = im.convert("RGB")
                        im.thumbnail((2600, 2600))  # plenty for 1080p with zoom, keeps rendering fast
                        im.save(out_path, "JPEG", quality=92)
                    used_ids.add(item.get("id"))
                    lic = f"{(item.get('license') or '').upper()} {item.get('license_version') or ''}".strip()
                    if (item.get("license") or "").lower() in ("cc0", "pdm"):
                        return f"(no credit required, {lic}) {item.get('foreign_landing_url') or src}"
                    return (f"\"{item.get('title') or 'Untitled'}\" by {item.get('creator') or 'unknown'} "
                            f"({lic}), {item.get('foreign_landing_url') or src}")
                except Exception:
                    continue
    return None


# Used when the text AI cannot suggest searches (e.g. rate limited): safe, professional stock subjects.
FALLBACK_PHOTO_QUERIES = ["laptop office", "smiling woman phone", "team meeting", "online shopping", "customer service",
                          "business people", "working laptop", "city skyline", "coffee laptop", "happy customer"]


def build_openverse(google_client, topic, texts, total_duration, width, height, aspect, workdir, out_path, log):
    os.makedirs(workdir, exist_ok=True)
    count = len(texts)
    numbered = "\n".join(f"{i + 1}. {t[:300]}" for i, t in enumerate(texts))
    queries = _ask_json_list(google_client, (
        f"A video about '{topic}' is split into {count} parts. For each part, give a SHORT stock-photo search query "
        f"(2 or 3 plain English words) for a positive, professional photo that fits it, using common stock-photo "
        f"subjects such as 'laptop office', 'smiling woman phone', 'online shopping', 'team meeting', 'customer service'. "
        f"No brand names, no abstract words, no negative scenes. Use a different subject for each part. "
        f"Return a JSON array of exactly {count} strings.\n\nParts:\n{numbered}"), count)
    used, items, credits = set(), [], []
    for i, query in enumerate(queries):
        query = re.sub(r"[^A-Za-z0-9 ]", " ", query).strip() or FALLBACK_PHOTO_QUERIES[i % len(FALLBACK_PHOTO_QUERIES)]
        out = os.path.join(workdir, f"photo_{i + 1}.jpg")
        log(f"Finding a free photo {i + 1}/{count}: '{query}'")
        credit = openverse_download(query, out, aspect, used)
        if not credit and " " in query:
            credit = openverse_download(query.split()[-1], out, aspect, used)
        if credit:
            items.append(("image", out))
            credits.append(credit)
        elif items:
            items.append(items[-1])  # keep the timing; reuse the previous photo
    if not items:
        raise VisualsError("No free photos were found for this video.")
    build_from_items(items, total_duration, width, height, workdir, out_path, log)
    return credits


# --------------------------------------------------------------------------- E. free stock video
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Talks, lectures, tutorials, news and event recordings make poor background footage.
_NOT_BROLL = re.compile(
    r"\b(?:interviews?|lectures?|workshops?|webinars?|conferences?|keynotes?|press|speech(?:es)?|president\w*|"
    r"ministers?|senators?|parliament\w*|congress\w*|senate|hearings?|ceremon\w*|meeting with|summit|how to|"
    r"tutorials?|disassembl\w*|unboxing|reviews?|wiki\w*|anthem|trailers?|episodes?|podcasts?|news\w*|reports?|"
    r"sessions?|presentations?|talks?|lessons?|courses?|classes|seminars?|briefings?|documentar\w*|screencast|"
    r"screen ?record\w*|gameplay|let'?s play|walkthrough|songs?|music video|concerts?|sermons?|debates?|"
    r"campaigns?|elections?|protests?|wars?|military|army|weapons?|shootings?|accidents?|crash\w*|funerals?|"
    r"surgery|1[89]\d\d|part \d+|films?|movies?|cartoons?|vintage|historic\w*|archives?|killed|kill\w*|"
    r"collisions?|hit[\s&-]+(?:and[\s-]+)?run|felony|fatal\w*|police|polic\w*|crimes?|criminal|murder\w*|arrest\w*|"
    r"suspects?|victims?|robber\w*|theft|tear gas|riots?|protestors?|protesters?|injur\w*|dead|death|"
    r"terror\w*|bomb\w*|explosion|fire ?fight\w*|disaster|flood|earthquake|hurricane|naked|nude|sex\w*)\b", re.I)
_FREE_LICENSES = re.compile(r"public domain|\bpd\b|cc0|cc-zero", re.I)


def _strip_html(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def _commons_candidates(query, used_ids, vertical):
    """Search Wikimedia Commons (no key needed) for short, openly licensed video clips."""
    try:
        r = requests.get(COMMONS_API, timeout=25, headers={"User-Agent": USER_AGENT}, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 30,
            "gsrsearch": f"{query} filetype:video", "prop": "videoinfo",
            "viprop": "url|size|mime|extmetadata|derivatives",
            "viextmetadatafilter": "LicenseShortName|Artist|ObjectName"})
        pages = (r.json().get("query") or {}).get("pages") or {} if r.ok else {}
    except (requests.RequestException, ValueError):
        return []
    found = []
    for page in pages.values():
        info = (page.get("videoinfo") or [{}])[0]
        title = page.get("title", "")
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value"))
        duration = float(info.get("duration") or 0)
        w, h = int(info.get("width") or 0), int(info.get("height") or 0)
        if (page.get("pageid") in used_ids or not lic or not 3 <= duration <= 300 or min(w, h) < 360
                or _NOT_BROLL.search(title) or not str(info.get("mime", "")).startswith(("video/", "application/ogg"))):
            continue
        if not re.search(r"public domain|cc0|cc-zero|cc by|cc-by|attribution", lic, re.I):
            continue  # only licences that allow reuse in a commercial video
        # Wikimedia refuses bulk downloads of full-size originals, so use its ready-made smaller copies.
        copies = sorted(((int(d.get("height") or 0), d.get("src", "")) for d in info.get("derivatives") or []
                         if "/transcoded/" in d.get("src", "") and str(d.get("type", "")).startswith("video/webm")
                         and 480 <= int(d.get("height") or 0) <= 1080), reverse=True)
        if not copies:
            continue
        shape_ok = (h > w) == vertical
        # Search relevance first; short clips, the right shape and public-domain licences rank higher.
        score = (page.get("index", 99) + (0 if duration <= 60 else 8) + (0 if shape_ok else 5)
                 + (0 if _FREE_LICENSES.search(lic) else 2) + (0 if copies[0][0] >= 720 else 4))
        found.append((score, page.get("index", 99), {
            "id": page.get("pageid"), "sources": [src for _, src in copies[:2]],
            "height": h, "duration": duration, "license": lic, "page": info.get("descriptionurl", ""),
            "title": re.sub(r"^File:|\.\w+$", "", title),
            "artist": _strip_html((meta.get("Artist") or {}).get("value")) or "unknown"}))
    found.sort(key=lambda x: (x[0], x[1]))
    return [c for _, _, c in found]


_COMMONS_LOCK = threading.Lock()  # Wikimedia asks for one download at a time
_commons_paused_until = [0.0]     # after repeated "too many requests", skip Wikimedia for a while


def _download(url, out_path, max_bytes=120_000_000):
    """Stream a file to disk; False if it is missing, not a video, too big, or refused.

    Wikimedia answers 429 with a Retry-After of a few seconds when downloads come quickly;
    wait as asked once, then leave Wikimedia alone for 6 hours (library clips / free photos fill in).
    """
    polite = "wikimedia.org" in url
    if not polite:
        return _download_once(url, out_path, max_bytes) is True
    with _COMMONS_LOCK:
        for attempt in range(2):
            if time.time() < _commons_paused_until[0]:
                return False
            result = _download_once(url, out_path, max_bytes)
            if not isinstance(result, float):
                return result
            if attempt == 0:
                time.sleep(result)
        _commons_paused_until[0] = time.time() + 6 * 3600  # don't keep knocking on a closed door
        logging.warning("Wikimedia Commons is limiting downloads right now; using free photos for the rest.")
        return False


def _download_once(url, out_path, max_bytes):
    """True / False, or the number of seconds to wait when the server says 'too many requests'."""
    try:
        with requests.get(url, stream=True, timeout=(15, 60), headers={"User-Agent": USER_AGENT}) as r:
            if r.status_code == 429:
                try:
                    return min(30.0, max(2.0, float(r.headers.get("retry-after") or 10)))
                except ValueError:
                    return 10.0
            if not r.ok or "html" in r.headers.get("content-type", ""):
                return False
            if int(r.headers.get("content-length") or 0) > max_bytes:
                return False
            size = 0
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError("too big")
                    f.write(chunk)
        return size > 50_000 and _media_duration(out_path) > 1
    except (requests.RequestException, ValueError, OSError):
        if os.path.exists(out_path):
            os.remove(out_path)
        return False


def commons_video_download(query, out_path, aspect, used_ids):
    """Download one free Wikimedia Commons clip for `query`. Returns a credit line or None."""
    vertical = aspect.startswith("9:16")
    if time.time() < _commons_paused_until[0]:
        return None
    for cand in _commons_candidates(query, used_ids, vertical)[:3]:
        if time.time() < _commons_paused_until[0]:
            return None
        if cand["id"] in used_ids:
            continue
        used_ids.add(cand["id"])  # reserve it so parallel downloads never pick the same clip
        for src in cand["sources"]:
            if _download(src, out_path):
                if _FREE_LICENSES.search(cand["license"]):
                    return f"(no credit required, {cand['license']}) {cand['page']}"
                return f"\"{cand['title']}\" by {cand['artist']} ({cand['license']}), {cand['page']}"
    return None


def pixabay_video_download(query, out_path, aspect, api_key):
    """Optional: Pixabay clips when the user has added a (free) Pixabay key."""
    if not api_key:
        return None
    try:
        r = requests.get("https://pixabay.com/api/videos/", timeout=20, params={
            "key": api_key, "q": query, "per_page": 5, "safesearch": "true"})
        hits = r.json().get("hits", []) if r.ok else []
    except (requests.RequestException, ValueError):
        return None
    for hit in hits:
        videos = hit.get("videos") or {}
        for size in ("large", "medium", "small"):
            url = (videos.get(size) or {}).get("url")
            if url and _download(url, out_path):
                return f"(no credit required, Pixabay Content License) {hit.get('pageURL', url)}"
    return None


_STOP_WORDS = set("""a an and are as at be but by for from has have in into is it its of on or our so that the
their them they this to was we were will with you your clip clips video videos footage stock free hd 4k 1080p 720p
mp4 mov webm final copy new edit mixkit coverr pexels pixabay vecteezy videvo""".split())


def _keywords(text):
    """Simple word set for matching: lower case, no numbers or filler words, plural 's' removed."""
    words = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or "")).lower())
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if len(w) > 2 and w not in _STOP_WORDS}


def library_clips():
    """The user's stock clip library: [(path, keywords from the file name)]."""
    if not os.path.isdir(STOCK_CLIPS_DIR):
        return []
    clips = []
    for name in sorted(os.listdir(STOCK_CLIPS_DIR)):
        found = resolve_media(name, STOCK_CLIPS_DIR)
        if found:
            clips.append((found[1], _keywords(os.path.splitext(name)[0])))
    return clips


def pick_library_clip(query, text, clips, uses):
    """Best clip for this part: search words count 3x, narration words 1x; reused clips rank lower."""
    q, t = _keywords(query), _keywords(text)
    best, best_score = None, 0.0
    for path, tags in clips:
        match = 3 * len(q & tags) + len(t & tags)
        if not match:
            continue
        score = match - 2.5 * uses.get(path, 0)
        if best is None or score > best_score:
            best, best_score = path, score
    return best


FALLBACK_VIDEO_QUERIES = ["typing laptop", "city traffic", "people walking", "office work", "coffee shop",
                          "smartphone", "clouds sky", "ocean waves", "forest", "city night"]


def build_stock_video(google_client, config, topic, texts, total_duration, width, height, aspect, workdir, out_path, log):
    """Real footage per part of the narration. Free photos fill any part without a matching clip."""
    from concurrent.futures import ThreadPoolExecutor
    os.makedirs(workdir, exist_ok=True)
    count = len(texts)
    numbered = "\n".join(f"{i + 1}. {t[:300]}" for i, t in enumerate(texts))
    queries = _ask_json_list(google_client, (
        f"A video about '{topic}' is split into {count} parts. For each part, give a SHORT stock-footage search "
        f"query (1 or 2 plain English words) for real filmed b-roll that fits it, using simple filmable subjects such "
        f"as 'typing laptop', 'city traffic', 'people walking', 'coffee shop', 'smartphone', 'ocean waves'. "
        f"No brand names, no abstract ideas, no people's names. Use a different subject for each part. "
        f"Return a JSON array of exactly {count} strings.\n\nParts:\n{numbered}"), count)
    queries = [re.sub(r"[^A-Za-z0-9 ]", " ", q).strip() or FALLBACK_VIDEO_QUERIES[i % len(FALLBACK_VIDEO_QUERIES)]
               for i, q in enumerate(queries)]
    pixabay_key = (config.get("PIXABAY_API_KEY") or "").strip()
    used, used_photos = set(), set()

    # 1. The user's own clip library, matched by file name (no internet needed).
    library = library_clips()
    uses, from_library, uses_lock = {}, {}, threading.Lock()
    for i in range(count):
        clip = pick_library_clip(queries[i], texts[i], library, uses)
        if clip:
            uses[clip] = uses.get(clip, 0) + 1
            from_library[i] = ("video", clip, f"(your own clip) {os.path.basename(clip)}")
    if library:
        log(f"Your clip library: {len(library)} clip(s), {len(from_library)} of {count} part(s) matched by name")

    def fetch(i):
        if i in from_library:
            return from_library[i]
        query = queries[i]
        out = os.path.join(workdir, f"stock_{i + 1}.video")
        tries = [query] + ([query.split()[-1]] if " " in query else []) + \
                [FALLBACK_VIDEO_QUERIES[(i + 3) % len(FALLBACK_VIDEO_QUERIES)]]
        for q in tries:
            credit = pixabay_video_download(q, out, aspect, pixabay_key) or commons_video_download(q, out, aspect, used)
            if credit:
                log(f"Stock clip {i + 1}/{count}: '{q}' found")
                return ("video", out, credit)
        if library:
            # Real footage beats a photo: use the least-used library clip.
            with uses_lock:
                clip = min((p for p, _ in library), key=lambda p: uses.get(p, 0))
                uses[clip] = uses.get(clip, 0) + 1
            log(f"Stock clip {i + 1}/{count}: no match for '{query}', using your clip {os.path.basename(clip)}")
            return ("video", clip, f"(your own clip) {os.path.basename(clip)}")
        photo = os.path.join(workdir, f"stock_{i + 1}.jpg")
        try:
            credit = openverse_download(query, photo, aspect, used_photos)
        except VisualsError as e:
            log(f"Free photos unavailable: {e}")
            credit = None
        if credit:
            log(f"Stock clip {i + 1}/{count}: no video for '{query}', using a free photo")
            return ("image", photo, credit)
        log(f"Stock clip {i + 1}/{count}: nothing found for '{query}'")
        return None

    if len(from_library) < count:
        log(f"Finding free stock video for {count - len(from_library)} part(s) "
            f"(Wikimedia Commons{', Pixabay' if pixabay_key else ''})...")
    # Downloads are network-bound, so fetch a few at once (a small pool keeps the free services happy).
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(fetch, range(count)))
    items, credits = [], []
    for res in results:
        if res:
            items.append(res[:2])
            credits.append(res[2])
        elif items:
            items.append(items[-1])  # keep the timing; reuse the previous clip
    if not items:
        raise VisualsError("No free stock clips or photos were found for this video.")
    build_from_items(items, total_duration, width, height, workdir, out_path, log)
    videos = sum(1 for r in results if r and r[0] == "video")
    return credits, videos, sum(1 for r in results if r and r[0] == "image")


# --------------------------------------------------------------------------- C. Gemini pictures
def gemini_image(prompt, out_path, aspect, api_key):
    ratio = "9:16" if aspect.startswith("9:16") else "1:1" if aspect.startswith("1:1") else "16:9"
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_IMAGE_MODEL}:generateContent",
        params={"key": api_key}, timeout=180,
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}})
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200:
        message = (data.get("error") or {}).get("message") or r.text[:300]
        if r.status_code == 429:
            raise VisualsError(f"Gemini picture limit reached (your plan may not include free pictures): {message[:200]}")
        raise VisualsError(f"Gemini picture failed (HTTP {r.status_code}): {message[:200]}")
    for part in ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts", []):
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            with open(out_path, "wb") as f:
                f.write(base64.b64decode(inline["data"]))
            return
    raise VisualsError("Gemini did not return a picture.")


def build_gemini_pictures(google_client, config, topic, texts, total_duration, width, height, aspect, workdir, out_path, log):
    api_key = config.get("GEMINI_API_KEY")
    if not api_key:
        raise VisualsError("AI Pictures need a Gemini API key in Settings.")
    os.makedirs(workdir, exist_ok=True)
    count = len(texts)
    numbered = "\n".join(f"{i + 1}. {t[:300]}" for i, t in enumerate(texts))
    brief = (config.get("VIDEO_DESCRIPTION") or "")[:800]
    prompts = _ask_json_list(google_client, (
        f"A video about '{topic}' is split into {count} parts. Write one image-generation prompt per part: a single "
        f"vivid, concrete, modern scene (people, places, devices, objects) that illustrates what is said. "
        f"Photorealistic, cinematic light, no text, no logos, no letters in the image. "
        f"Return a JSON array of exactly {count} strings.\n\nBackground: {brief}\n\nParts:\n{numbered}"), count)
    items = []
    for i, prompt in enumerate(prompts):
        out = os.path.join(workdir, f"ai_picture_{i + 1}.png")
        if not os.path.exists(out):  # a retry reuses pictures already paid for
            log(f"Drawing AI picture {i + 1}/{count}...")
            gemini_image((prompt or topic) + ". No text or lettering in the image.", out, aspect, api_key)
        items.append(("image", out))
    build_from_items(items, total_duration, width, height, workdir, out_path, log)
    return len(items)


# --------------------------------------------------------------------------- infographic scene layout
CARD_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
DEFAULT_PALETTE = ["#0b1d3a", "#11607a", "#ffd23f"]  # background top, background bottom, accent


def _hex(c, fallback):
    try:
        c = str(c).strip().lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return fallback


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(CARD_FONT, size)
    except OSError:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)


def _wrap(draw, text, font, max_width, max_lines=3):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:  # show that the text was shortened
        last = lines[max_lines - 1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines = lines[:max_lines - 1] + [last.rstrip(",;:") + "…"]
    return lines


def _emoji_image(emoji, size):
    from PIL import Image, ImageDraw, ImageFont
    if not emoji:
        return None
    try:
        font = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), emoji[:2], font=font, embedded_color=True)
        box = im.getbbox()
        if not box:
            return None
        return im.crop(box).resize((size, size))
    except Exception:
        return None


def compose_scene(picture, card, out_path, width, height, palette=None, index=0):
    """Crisp infographic frame: gradient background, framed picture panel, and an info card
    (emoji + headline + big number, or up to three key points).

    Saves the finished still to out_path and returns {"picture", "overlay", "box"} for render_panel_clip():
    "overlay" is the same frame with a see-through window where the picture goes, so the layout stays
    still and sharp in the video while only the picture moves."""
    from PIL import Image, ImageDraw, ImageFilter
    palette = palette or DEFAULT_PALETTE
    top, bottom = _hex(palette[0], (11, 29, 58)), _hex(palette[1] if len(palette) > 1 else "", (17, 96, 122))
    accent = _hex(palette[2] if len(palette) > 2 else "", (255, 210, 63))
    canvas = Image.new("RGB", (width, height), top)
    grad = Image.linear_gradient("L").resize((width, height))
    canvas = Image.composite(Image.new("RGB", (width, height), bottom), canvas, grad)
    draw = ImageDraw.Draw(canvas, "RGBA")
    step = 48 if width > height else 54  # soft dot pattern
    for y in range(0, height, step):
        for x in range((y // step % 2) * step // 2, width, step):
            draw.ellipse((x, y, x + 5, y + 5), fill=(255, 255, 255, 18))

    card = card or {}
    headline = str(card.get("headline") or "").strip()
    stat = str(card.get("stat") or "").strip()
    points = [str(p).strip() for p in (card.get("points") or []) if str(p).strip()][:3]
    has_card = bool(headline or stat or points)
    vertical = height > width

    # Card text is measured first, so the vertical layout can stack card -> picture -> captions.
    if vertical:
        right = width - 60
    elif has_card:
        right = width - 60 - 1100 - 50
    else:
        right = 0
    if has_card:
        inner_x, inner_w = 120, right - 60 - 100
        emoji = _emoji_image(str(card.get("emoji") or "").strip(), 100 if vertical else 120)
        hfont = _font(62 if vertical else 66)
        line_h = 72 if vertical else 80
        hlines = _wrap(draw, headline, hfont, inner_w, 2 if vertical else 3) if headline else []
        sfont = _font((100 if vertical else 110) if len(stat) <= 10 else 76)
        slines = _wrap(draw, stat, sfont, inner_w, 1 if vertical else 2) if stat else []
        pfont = _font(38 if vertical else 40)
        point_h = 50
        plines = []  # [(is_first_line_of_point, text)]
        if points and not slines:
            for pt in points[:2 if vertical else 3]:
                wrapped = _wrap(draw, pt, pfont, inner_w - 44, 2)
                plines += [(k == 0, w) for k, w in enumerate(wrapped)]
        content = ((emoji.height + 22) if emoji else 0) + line_h * len(hlines) + \
            ((8 + (sfont.size + 14) * len(slines)) if slines else 0) + \
            ((18 + point_h * len(plines) + 10 * sum(1 for first, _ in plines if first)) if plines else 0)
        height_card = content + 76

    if vertical:
        # Captions sit around y=1200-1490 of a 1920-high Short; the area below is covered by the Shorts buttons.
        panel_bottom = int(height * 0.61)
        top = (90 + height_card + 50) if has_card else 160
        bw = width - 80
        bh = max(500, min(int(bw * 0.75), panel_bottom - top))
        y0 = top + max(0, (panel_bottom - top - bh) // 2)
        box = (40, y0, width - 40, y0 + bh)
    else:
        box = (width - 60 - 1100, 150, width - 60, 0) if has_card else ((width - 1400) // 2, 80, (width + 1400) // 2, 0)
        bw = box[2] - box[0]
        bh = int(bw * 9 / 16)
        box = (box[0], box[1], box[2], box[1] + bh)
    bw, bh = bw - bw % 2, bh - bh % 2                    # even sizes for the video encoder
    box = (box[0], box[1], box[0] + bw, box[1] + bh)

    shadow = Image.new("L", (width, height), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((box[0] + 10, box[1] + 18, box[2] + 10, box[3] + 18), 34, fill=150)
    canvas.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(18)))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rounded_rectangle((box[0] - 8, box[1] - 8, box[2] + 8, box[3] + 8), 36, fill=(255, 255, 255))

    if has_card:
        if vertical:
            cb = (60, 90, right, 0)
        else:
            mid = (box[1] + box[3]) // 2
            cb = (60, max(60, mid - height_card // 2), right, 0)
        cb = (cb[0], cb[1], cb[2], cb[1] + height_card)
        draw.rounded_rectangle((cb[0] + 6, cb[1] + 10, cb[2] + 6, cb[3] + 10), 34, fill=(0, 0, 0, 90))
        draw.rounded_rectangle(cb, 34, fill=(255, 255, 255, 245))
        draw.rounded_rectangle((cb[0], cb[1], cb[0] + 18, cb[3]), 9, fill=accent + (255,))
        y = cb[1] + 38
        if emoji:
            canvas.paste(emoji, (inner_x, y), emoji)
            y += emoji.height + 22
        for line in hlines:
            draw.text((inner_x, y), line, font=hfont, fill=(20, 24, 40))
            y += line_h
        if slines:
            y += 8
            for line in slines:
                draw.text((inner_x, y), line, font=sfont, fill=accent, stroke_width=4, stroke_fill=(20, 24, 40))
                y += sfont.size + 14
        elif plines:
            y += 18
            for first, line in plines:
                if first:
                    y += 10
                    draw.ellipse((inner_x + 2, y + 14, inner_x + 22, y + 34), fill=accent + (255,), outline=(20, 24, 40), width=3)
                draw.text((inner_x + 44, y), line, font=pfont, fill=(45, 52, 74))
                y += point_h

    # The window for the picture: see-through in the overlay, filled with the picture in the still.
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), 28, fill=255)
    hole = Image.new("L", (width, height), 255)
    hole.paste(Image.eval(mask, lambda v: 255 - v), (box[0], box[1]))
    overlay = canvas.convert("RGBA")
    overlay.putalpha(hole)
    overlay_path = os.path.splitext(out_path)[0] + "_overlay.png"
    overlay.save(overlay_path, "PNG")

    with Image.open(picture) as pic:
        pic = pic.convert("RGB")
        ratio = max(bw / pic.width, bh / pic.height)
        pic = pic.resize((max(bw, int(pic.width * ratio)), max(bh, int(pic.height * ratio))), Image.LANCZOS)
        left, upper = (pic.width - bw) // 2, (pic.height - bh) // 2
        pic = pic.crop((left, upper, left + bw, upper + bh))
    canvas.paste(pic, (box[0], box[1]), mask)
    canvas.save(out_path, "PNG")
    return {"picture": picture, "overlay": overlay_path, "box": box, "still": out_path}


def _ask_scene_list(google_client, prompt, count):
    """Ask for `count` scene objects {picture, emoji, headline, stat}; tolerate plain strings."""
    try:
        raw = google_client._generate_text(prompt, as_json=True)
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        data = json.loads(match.group(0) if match else raw)
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [])
    except Exception as e:
        logging.warning(f"Could not get scene list from the text AI: {e}")
        data = []
    scenes = []
    for item in data:
        if isinstance(item, dict):
            scenes.append({"picture": str(item.get("picture") or item.get("prompt") or "").strip(),
                           "emoji": str(item.get("emoji") or "").strip()[:4],
                           "headline": str(item.get("headline") or "").strip()[:60],
                           "stat": str(item.get("stat") or "").strip()[:24],
                           "characters": [str(c) for c in (item.get("characters") or []) if str(c).strip()][:6]
                           if isinstance(item.get("characters"), list) else [],
                           # explainer scenes: what kind of scene, a search phrase for a real photo, graphic texts
                           "kind": str(item.get("kind") or "").strip().lower()[:12],
                           "search": str(item.get("search") or "").strip()[:60],
                           "search2": str(item.get("search2") or "").strip()[:60],
                           "label": str(item.get("label") or "").strip()[:40],
                           "small": str(item.get("small") or "").strip()[:26],
                           "big": str(item.get("big") or "").strip()[:26],
                           "times": str(item.get("times") or "").strip()[:14]})
        elif str(item).strip():
            scenes.append({"picture": str(item).strip(), "emoji": "", "headline": "", "stat": "", "characters": []})
    while len(scenes) < count:
        scenes.append(dict(scenes[-1]) if scenes else {"picture": "", "emoji": "", "headline": "", "stat": "", "characters": []})
    return scenes[:count]


# --------------------------------------------------------------------------- F. free AI illustrations
def _tidy_picture(path, provider):
    """Save as PNG; cut off the small watermark strip some free providers add at the bottom."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGB")
            if provider in ("pollinations",):
                w, h = im.size
                im = im.crop((0, 0, w, int(h * 0.92)))
            im.save(path, "PNG")
    except Exception as e:
        logging.warning(f"Could not tidy picture {path}: {e}")


def load_timeline(output_dir):
    """Who speaks when (written by the free voice engine for storyboards), or []."""
    try:
        with open(os.path.join(output_dir, "podcast_timeline.json"), encoding="utf-8") as f:
            return json.load(f).get("lines") or []
    except (OSError, ValueError):
        return []


def plan_shots(board, timeline, duration, seconds_per_picture=6.0, max_shots=40):
    """Storyboard -> shots that follow the spoken lines: [{start, end, scene, text, speaker}].
    A new picture starts with each line (long lines get several, very short ones share one)."""
    from server.core import storyboard as sb_mod
    lines = [dict(l) for l in (timeline or [])]
    if not lines:  # no exact timing (e.g. another voice engine): spread the lines by their length
        flat = sb_mod.flat_lines(board)
        total = sum(len(l["text"]) + 12 for l in flat) or 1
        t = 0.0
        for l in flat:
            share = duration * (len(l["text"]) + 12) / total
            lines.append({**l, "start": t, "end": t + share})
            t += share
    if not lines:
        return []
    spp = max(3.0, float(seconds_per_picture or 6))
    while True:
        shots = []
        for i, ln in enumerate(lines):
            start = 0.0 if i == 0 else max(0.0, ln["start"] - 0.12)
            end = (lines[i + 1]["start"] - 0.12) if i + 1 < len(lines) else duration
            length = max(0.3, end - start)
            pieces = max(1, int(round(length / spp))) if length > spp * 1.5 else 1
            words = ln["text"].split()
            for k in range(pieces):
                part = " ".join(words[len(words) * k // pieces: len(words) * (k + 1) // pieces]) or ln["text"]
                shots.append({"start": start + length * k / pieces, "end": start + length * (k + 1) / pieces,
                              "scene": ln["scene"], "text": part, "speaker": ln["speaker"]})
        merged = []
        for sh in shots:
            prev = merged[-1] if merged else None
            if prev and prev["scene"] == sh["scene"] and (sh["end"] - sh["start"] < 2.0 or prev["end"] - prev["start"] < 1.4) \
                    and sh["end"] - prev["start"] <= spp * 1.3:
                prev["end"] = sh["end"]
                prev["text"] += " " + sh["text"]
                if sh["speaker"] != prev["speaker"]:
                    prev["speaker"] = f"{prev['speaker']}, {sh['speaker']}"
            else:
                merged.append(sh)
        if len(merged) <= max_shots or spp > 30:
            return merged
        spp *= 1.3


def _shot_prompts(google_client, board, shots, topic, cards_on, brief, photos=False):
    """One picture idea per shot, written by the text AI from the storyboard.
    photos: also ask for the words that find a real photo of the shot (narrated scenes without drawn characters)."""
    from server.core import storyboard as sb_mod
    scenes = board.get("scenes") or []
    sheet = sb_mod.character_sheet(board)
    listing = []
    for i, sh in enumerate(shots):
        sc = scenes[sh["scene"]] if sh["scene"] < len(scenes) else {}
        listing.append(f"{i + 1}. Scene \"{sc.get('title') or sh['scene'] + 1}\". Director's notes: {(sc.get('visual') or '-')[:420]} "
                       f"| {sh['speaker']} says: \"{sh['text'][:260]}\"")
    card_rule = ('Also give "emoji" (one fitting emoji), "headline" (a catchy title for the shot: 2-5 words of natural '
                 'language in Title Case, like "A Monster Star Awakens", not a clipped note like "Radius 2150 times Sun") '
                 'and "stat" (a short number said in that shot, or ""), in the language of the narration.' if cards_on else
                 'Set "emoji", "headline" and "stat" to "".')
    photo_rule = ('Also give "search": 1 to 3 plain English words that find a REAL photo for this shot in a photo '
                  'library: the one real thing the shot shows, for example "server room", "industrial robot", '
                  '"stock exchange", "circuit board", "city skyline". No adjectives like "glowing" or "futuristic", '
                  'no imagined scenes, never a person ("person", "man", "scientist"): name the object or place '
                  'instead. And "search2": a broader or other real thing that also fits (for example "data center" '
                  'for "server room"). Shots of the same scene get DIFFERENT search phrases. ' if photos else '')
    keys = '"picture", "characters", "emoji", "headline", "stat"' + (', "search", "search2"' if photos else '')
    prompt = (
        f"You are the storyboard artist of the video \"{board.get('title') or topic}\".\n"
        f"{('Characters (they must look exactly like this in every picture): ' + sheet) if sheet else ''}\n"
        f"For each numbered shot write a \"picture\" prompt for an image generator: ONE clear image, one or two "
        f"sentences, showing what happens or what is said at that moment (who, doing what, with which objects, where, "
        f"expression, light). Follow the director's notes. Use the characters' names. Begin each prompt with the main "
        f"character and its colours, then the action, then the place. Change the framing from shot to shot (wide view, "
        f"medium view, two characters together) but never ask for extreme close-ups, blur or depth of field: "
        f"everything stays in sharp focus. When a line names a colour, number, animal or object, make that thing "
        f"large and obvious in the picture. Never ask for written words, letters, numbers, labels or logos. "
        f"Add \"characters\": the names of the characters visible in the picture. {card_rule} {photo_rule}\n"
        f"Return a JSON array of exactly {len(shots)} objects with keys {keys}."
        f"\n\nBackground: {brief}\n\nShots:\n" + "\n".join(listing))
    planned = _ask_scene_list(google_client, prompt, len(shots))
    for i, (sh, pl) in enumerate(zip(shots, planned)):
        sc = scenes[sh["scene"]] if sh["scene"] < len(scenes) else {}
        if not pl["picture"]:  # the text AI did not answer: build the idea from the script itself
            pl["picture"] = f"{(sc.get('visual') or sc.get('title') or topic)[:300]} {sh['text'][:160]}"
        names = [n for n in pl.get("characters") or [] if n in {c["name"] for c in board.get("characters") or []}]
        for n in sb_mod.characters_in(board, f"{pl['picture']} {sh['speaker']}"):
            if n not in names:
                names.append(n)
        pl["characters"] = names
    return planned


def _fit_ready_picture(source, out_path, size=(1536, 1024), keep=0.78):
    """A picture that came with the blog post (often a banner with words on it) is shown whole: it is placed
    on a soft blurred copy of itself with room around it, so the frame and the slow zoom never cut it."""
    from PIL import Image, ImageEnhance, ImageFilter
    with Image.open(source) as im:
        im = im.convert("RGB")
        backdrop = im.resize(size).filter(ImageFilter.GaussianBlur(40))
        backdrop = ImageEnhance.Brightness(backdrop).enhance(0.55)
        scale = min(size[0] * keep / im.width, size[1] * keep / im.height)
        front = im.resize((max(2, int(im.width * scale)), max(2, int(im.height * scale))), Image.LANCZOS)
        backdrop.paste(front, ((size[0] - front.width) // 2, (size[1] - front.height) // 2))
        backdrop.save(out_path, "PNG")


# --------------------------------------------------------------------------- shots that follow the sentences
_SENT_END = re.compile(r"[.!?…。！？][\"'”’)\]]*$")
_CLAUSE_END = re.compile(r"[,;:—–][\"'”’)\]]*$")


def plan_plain_shots(script, words, duration, seconds_per_picture=6.0, max_shots=40):
    """Narration without a storyboard -> shots that begin and end with the sentences: [{start, end, text}].
    The picture then changes when the narrator moves on to the next idea, not in the middle of a sentence.
    Long sentences are cut at a comma, very short ones share a picture."""
    spp = max(3.0, float(seconds_per_picture or 6))
    duration = max(1.0, float(duration or 0))
    words = [w for w in (words or []) if str(w.get("word") or "").strip() and w.get("start") is not None]
    pieces = []                                   # {"start", "end", "text", "words"}

    def piece(ws):
        return {"start": float(ws[0]["start"]), "end": float(ws[-1].get("end") or ws[-1]["start"]),
                "text": " ".join(str(w["word"]).strip() for w in ws), "words": ws}

    if len(words) >= 4:
        cur = []
        for w in words:
            cur.append(w)
            if _SENT_END.search(str(w["word"]).strip()):
                pieces.append(piece(cur))
                cur = []
        if cur:
            pieces.append(piece(cur))
        if len(pieces) < 2 and duration > spp * 1.6:   # the words carry no punctuation: cut by time
            pieces, cur = [], []
            for w in words:
                cur.append(w)
                if float(w.get("end") or w["start"]) - float(cur[0]["start"]) >= spp:
                    pieces.append(piece(cur))
                    cur = []
            if cur:
                pieces.append(piece(cur))
    if not pieces:                                # no word timings: spread the sentences by their length
        sentences = [s.strip() for s in re.split(r"(?<=[.!?…。！？])\s+", str(script or "")) if s.strip()]
        if not sentences:
            return []
        total, t = sum(len(s) + 10 for s in sentences), 0.0
        for s in sentences:
            share = duration * (len(s) + 10) / total
            pieces.append({"start": t, "end": t + share, "text": s, "words": []})
            t += share

    def split(p):
        ws, length = p["words"], p["end"] - p["start"]
        if length <= spp * 1.4 or len(ws) < 6:
            return [p]
        parts = max(2, int(round(length / spp)))
        target = p["start"] + length / parts
        best, best_score = None, None
        for idx in range(2, len(ws) - 2):
            end = float(ws[idx].get("end") or ws[idx]["start"])
            if end - p["start"] < 1.8 or p["end"] - end < 1.8:
                continue
            clause = bool(_CLAUSE_END.search(str(ws[idx]["word"]).strip()))
            if not clause and length <= spp * 2:
                continue                           # only cut mid-phrase when the sentence is really long
            score = abs(end - target) - (spp * 0.5 if clause else 0)
            if best_score is None or score < best_score:
                best, best_score = idx, score
        if best is None:
            return [p]
        return [piece(ws[:best + 1])] + split(piece(ws[best + 1:]))

    pieces = [q for p in pieces for q in split(p)]

    def merge(a, b):
        return {"start": a["start"], "end": b["end"], "text": f"{a['text']} {b['text']}".strip(), "words": a["words"] + b["words"]}

    limit = spp * 1.8
    while len(pieces) > 1:
        lengths = [p["end"] - p["start"] for p in pieces]
        i = min(range(len(pieces)), key=lambda k: lengths[k])
        if lengths[i] >= 1.6 and len(pieces) <= max_shots:
            break
        left = lengths[i - 1] if i > 0 else None
        right = lengths[i + 1] if i + 1 < len(pieces) else None
        j = i - 1 if right is None or (left is not None and left < right) else i
        if len(pieces) <= max_shots and pieces[j + 1]["end"] - pieces[j]["start"] > limit:
            break                                   # merging would make a far too long shot: keep the short one
        pieces[j:j + 2] = [merge(pieces[j], pieces[j + 1])]
    shots = []
    for i, p in enumerate(pieces):
        start = 0.0 if i == 0 else max(0.0, p["start"] - 0.12)
        shots.append({"start": start, "end": duration, "text": p["text"]})
        if i:
            shots[i - 1]["end"] = start
    return [s for s in shots if s["end"] - s["start"] > 0.05] or shots[:1]


_WHO = re.compile(r"\b(characters?|mascots?|faces?|heads?|people|persons?|presenter|narrator|host|man|woman|boy|girl)\b", re.I)


def look_only(style):
    """The art direction without the parts that say WHO is in the picture ("simple characters with round heads",
    "Recurring character: ..."): those made every picture a face. What is shown comes from the scene, not the style."""
    style = re.split(r"\.?\s*Recurring character:", str(style or ""), flags=re.I)[0]
    parts = [p.strip() for p in re.split(r"[,;]|\.\s", style) if p.strip()]
    kept = [p for p in parts if not _WHO.search(p)]
    return ", ".join(kept).strip(" .") or DEFAULT_ILLUSTRATION_STYLE


_PIC_STOP = set("""a an and are as at be by for from in into is it its of on or over that the their this to with near
next very big large small huge giant tiny glowing bright dark showing shows shown view shot picture image photo scene
flat cartoon illustration vector style background while under above behind front inside outside against""".split())


# A search phrase that only means "some person". The photo libraries answer it with photos of real, recognisable
# people (a speaker at an event for "tall person"): such a scene gets a drawing or an animated graphic, never a photo.
_PERSON_ONLY = re.compile(
    r"^(?:(?:a|an|the|one|two|some|many|very|tall|taller|short|young|old|big|giant|huge|tiny|small|average|normal|"
    r"adult|human|real|single|whole|standing|ordinary|modern)\s+)*"
    r"(?:person|persons|people|humans?|human beings?|man|men|woman|women|boys?|girls?|child|children|kids?|adults?|"
    r"teenagers?|teens?|bab(?:y|ies)|toddlers?|crowds?|you|someone|somebody|everyone|body|bodies|faces?|guys?|"
    r"students?|patients?|workers?|viewers?|friends?|family|families)$", re.I)


def photo_phrases(scene):
    """The search phrases of a scene that may be looked up in the photo libraries (see _PERSON_ONLY)."""
    phrases = [str(scene.get(k) or "").strip() for k in ("search", "search2")]
    return [p for p in phrases if p and not _PERSON_ONLY.match(p)]


def _search_words(text, limit=3):
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z-]+", str(text or "")) if w.lower() not in _PIC_STOP and len(w) > 2]
    return " ".join(words[:limit])


def _heuristic_scenes(shots, topic):
    """Scene plan without the text AI (it did not answer): decided from the words of each shot."""
    from server.core import motion
    scenes = []
    for i, sh in enumerate(shots):
        text = sh["text"]
        number = re.search(r"\d[\d,.]*\s?(?:%|x|times|billion|million|thousand|years?|km|miles?|kg|mg|°[CF])?", text)
        kind = "picture"
        if i and re.search(r"\bsubscribe\b|\bfollow\b", text, re.I):
            kind = "cta"
        elif i and text.rstrip().endswith("?"):
            kind = "question"
        stat = number.group(0).strip()[:14] if number else ""
        scenes.append({"kind": kind, "picture": text[:240], "search": _search_words(text) or _search_words(topic),
                       "emoji": "", "headline": " ".join(text.split()[:5]).rstrip(",.;:!?"),
                       "stat": stat if motion.parse_stat(stat) else "", "label": "", "small": "", "big": "", "times": "",
                       "characters": []})
    return scenes


def _spread_searches(google_client, topic, shots, scenes):
    """The planner sometimes gives the same photo search phrase to most shots ("red supergiant star" x7): there are
    not that many different good photos of one thing, and the video would show one subject all the way through.
    When a phrase is used for more than two shots, ask once more, only for what each of those shots names."""
    def key(sc):
        return re.sub(r"\s+", " ", str(sc.get("search") or "").strip().lower())

    counts = {}
    for sc in scenes:
        if key(sc):
            counts[key(sc)] = counts.get(key(sc), 0) + 1
    repeated = {k for k, n in counts.items() if n > 2}
    if not repeated:
        return
    again = [i for i, sc in enumerate(scenes) if i and key(sc) in repeated]     # the opening shot keeps the main subject
    if not again:
        return
    lines = "\n".join(f'{n + 1}. "{shots[i]["text"][:300]}"' for n, i in enumerate(again))
    prompt = (
        f"These are {len(again)} lines from the narration of a video about '{topic}'. For each line, name the ONE real "
        "thing that line itself talks about and that a photo library has photos of, in 1 to 3 plain English words "
        '(for example "Saturn", "Jupiter", "Mars", "passenger airplane", "human heart"). Take a specific thing that '
        'the line names. When a line names no such thing (it only says "it", "this star", a number, or asks the '
        f'viewer something), answer with an empty text. Return a JSON array of exactly {len(again)} objects: '
        f'{{"search": "..."}}.\n\nLines:\n{lines}')
    try:
        raw = google_client._generate_text(prompt, as_json=True)
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        data = json.loads(match.group(0) if match else raw)
        if isinstance(data, dict):
            data = next((v for v in data.values() if isinstance(v, list)), [])
    except Exception as e:
        logging.warning(f"Could not get better photo search phrases: {e}")
        return
    if not isinstance(data, list) or len(data) != len(again):
        return
    for i, item in zip(again, data):
        phrase = str(item.get("search") if isinstance(item, dict) else item or "").strip()[:60]
        if phrase and phrase.lower() != key(scenes[i]):
            scenes[i]["search2"] = scenes[i]["search"]      # the general phrase stays as the backup search
            scenes[i]["search"] = phrase


def _explainer_scenes(google_client, topic, shots, brief, cards_on):
    """What the viewer sees in each shot of a plain narration: a picture of the thing being talked about,
    or an animated graphic (big number, size comparison, question, subscribe button)."""
    from server.core import motion
    count = len(shots)
    numbered = "\n".join(f'{i + 1}. "{s["text"][:300]}"' for i, s in enumerate(shots))
    card_rule = ('"emoji": one fitting emoji. "headline": a catchy title for the shot in the SAME LANGUAGE as the '
                 'narration: 2-5 words of natural language in Title Case, like "A Monster Star Awakens" or "Buried Deep '
                 'Inside" (not a clipped note like "Radius 2150 times Sun").\n'
                 if cards_on else '"emoji": one fitting emoji. "headline": "".\n')
    prompt = (
        f"You are the visual director of a narrated explainer video about '{topic}'. The narration is cut into "
        f"{count} shots (listed below). Decide what the viewer SEES during each shot. Return a JSON array of exactly "
        f"{count} objects with these keys:\n"
        '"kind": one of\n'
        '  "picture"  - a picture of the thing being talked about. Use this for most shots.\n'
        '  "number"   - a big animated number: only when the shot is mainly about ONE number that is said in it.\n'
        '  "compare"  - an animated size comparison of two things: use it whenever the shot says one thing is N '
        'times bigger, wider, heavier, longer, faster or more than another named thing (for example "its radius is '
        '2,150 times the Sun\'s").\n'
        '  "question" - only when the narrator asks the viewer a question.\n'
        '  "cta"      - only when the narrator asks the viewer to subscribe, follow or like.\n'
        '"picture": a prompt for an image generator (needed for EVERY shot, it is the backup for the other kinds): '
        'describe ONLY what is seen, the main subject FIRST, then the setting and colours. One sentence, at most 28 '
        'words. Show the real thing THIS shot talks about (an object, animal, place, planet, machine, food, body '
        'part...): when the shot names Saturn, show Saturn; when it names an airplane, show an airplane. Do NOT '
        'invent a presenter, host, narrator or mascot, and do not put people in the picture unless the narration '
        'itself is about people. No text in the picture.\n'
        '"search": 1 to 3 plain English words that find a REAL photo for THIS shot in a photo library: the one '
        'real thing this shot names, for example "Saturn", "Jupiter", "Mars", "passenger airplane", "energy drink", '
        '"human heart". Use the main subject of the video only for shots that name nothing else, so most shots '
        'have a DIFFERENT search phrase. If the exact thing is obscure, name its general kind (for example "red '
        'supergiant star"). No adjectives like "giant" or "tiny", no imagined scenes. Never a person ("person", '
        '"man", "scientist", "tall person"): for a shot about people or the human body name the object, organ or '
        'thing involved instead ("human skeleton", "running shoes", "doorway", "measuring tape").\n'
        '"search2": a backup search phrase for the same shot: a broader or other real thing that also fits what is '
        'said (for example "planet" for Saturn, "airliner" for passenger airplane, "red supergiant star" for a named '
        'star).\n'
        '"stat": the number said in this shot, written short with its unit (at most 14 characters, for example '
        '"2,150x", "10 billion", "1,000 years", "400 mg"), or "" when the shot has no number. Only numbers that are '
        'really said in the shot.\n'
        '"label": for kind "number": 2-5 words that finish the number without repeating its unit (for "1,000 years": '
        '"to fly around it"; for "10 billion": "times the Sun\'s volume"); for kind "cta": ONE word for the '
        'button in the narration language (for example SUBSCRIBE); otherwise "".\n'
        '"small", "big", "times": only for kind "compare": the names of the two things (1-3 words each) and how many '
        'times bigger the big one is, as digits (for example "2150"); otherwise "".\n'
        + card_rule +
        'The first shot must be kind "picture" and must show the main subject of the whole video (it is the '
        'opening image). At least two thirds of the shots must be kind "picture", each with a different main '
        'subject where the narration allows it.\n'
        f"\nBackground: {brief}\n\nShots:\n{numbered}")
    scenes = _ask_scene_list(google_client, prompt, count)
    if not any(sc.get("picture") or sc.get("headline") for sc in scenes):
        logging.warning("The text AI gave no scene plan; planning the scenes from the words of the narration.")
        scenes = _heuristic_scenes(shots, topic)
    _spread_searches(google_client, topic, shots, scenes)
    graphics, last_pair = 0, None
    for i, (sc, sh) in enumerate(zip(scenes, shots)):
        kind = str(sc.get("kind") or "picture").strip().lower()
        if kind not in ("picture", "number", "compare", "question", "cta") or not cards_on or i == 0:
            kind = "picture"
        sc["times"] = str(sc.get("times") or "").strip()
        if kind == "number" and not str(sc.get("stat") or "").strip():
            kind = "picture"
        ratio = motion.parse_stat(sc["times"].lstrip("x×").strip(), years=False) if kind == "compare" else None
        pair = (str(sc.get("small") or "").lower(), str(sc.get("big") or "").lower())
        if kind == "compare" and not (ratio and all(pair)):
            kind = "number" if str(sc.get("stat") or "").strip() else "picture"
        elif kind == "compare" and (ratio["value"] >= 100_000 or pair == last_pair):
            # two balls cannot show "ten billion times", and the same two balls twice in a row look like a repeat:
            # the number itself is the picture then
            kind = "number" if motion.parse_stat(sc.get("stat")) else "picture"
            if kind == "number" and not sc.get("label"):
                sc["label"] = f"× {sc['small']}"
        last_pair = pair if kind == "compare" else None
        if kind in ("number", "compare"):
            graphics += 1
            if graphics > max(1, round(count * 0.3)):   # keep the video mostly pictures
                kind = "picture"
        sc["kind"] = kind
        if not sc.get("picture"):
            sc["picture"] = sh["text"][:240]
        sc["search"] = re.sub(r"[^\w\s-]", " ", str(sc.get("search") or "")).strip()[:60] or _search_words(sc["picture"]) \
            or _search_words(topic)
        sc["search2"] = re.sub(r"[^\w\s-]", " ", str(sc.get("search2") or "")).strip()[:60]
        if sc["search2"].lower() == sc["search"].lower():
            sc["search2"] = ""
        if kind == "number" and not sc.get("label"):
            sc["label"] = sc.get("headline") or ""
    return scenes


def build_illustrations(google_client, config, topic, texts, total_duration, width, height, aspect, workdir, out_path, log,
                        output_dir=None, script="", words=None, stop=None):
    """Pictures and animated graphics for every part of the narration, laid out and animated (server/core/motion.py).

    * With a storyboard (config["STORYBOARD"]) the pictures follow the spoken lines exactly, use the director's
      notes and repeat each character's description so they look the same in every shot.
    * A plain narration is cut at its sentences; each shot shows the thing being talked about.
    * Every picture is checked against its scene. A picture that does not show the subject is never used:
      another source is tried (picture AI, real photo from NASA / free libraries), and if nothing fits the
      scene becomes an animated graphic instead.

    Returns a short summary text for the job log."""
    from concurrent.futures import ThreadPoolExecutor
    from server.core import free_ai, motion, photo_sources
    from server.core.free_ai import draw_picture, ImageRateLimited, vision_check, picture_ok, PICTURE_ENGINE_NAMES
    from server.core import storyboard as sb_mod
    os.makedirs(workdir, exist_ok=True)
    board = config.get("STORYBOARD") if isinstance(config.get("STORYBOARD"), dict) else None
    style = (config.get("ILLUSTRATION_STYLE") or (board or {}).get("style") or DEFAULT_ILLUSTRATION_STYLE).strip()
    cards_on = bool(config.get("INFO_CARDS", True))
    brief = (config.get("VIDEO_DESCRIPTION") or "")[:800]
    story = bool(board and board.get("characters"))   # drawn characters: only the picture AI can keep them alike

    # ---- 1. shots: when each scene is shown and what it should show
    shots = []
    if board and board.get("scenes"):
        shots = plan_shots(board, load_timeline(output_dir) if output_dir else [], total_duration,
                           config.get("SECONDS_PER_PICTURE") or 6)
    narrated = False   # a storyboard without drawn characters: real photos and animated graphics may stand in
    if shots:
        narrated = not story
        own_cards = any(sc.get("onscreen") or sc.get("points") or sc.get("stat") for sc in board["scenes"])
        # a directed story is shown full screen; a narrated board may ask for the explainer layout (picture frame
        # + headline card), where a scene without a fitting picture becomes an animated graphic
        cards_on = cards_on and (own_cards or (narrated and board.get("layout") == "cards"))
        scenes = _shot_prompts(google_client, board, shots, topic, narrated, brief, photos=narrated)
        seen_scene, seen_search = set(), {}
        for sh, sc in zip(shots, scenes):
            src = board["scenes"][sh["scene"]]
            sc["kind"] = "picture"
            sc["emoji"] = str(src.get("emoji") or (sc.get("emoji") if narrated else "") or "")[:4]
            sc["headline"] = str(src.get("onscreen") or (sc.get("headline") if narrated else "") or "")[:60]
            sc["stat"] = str(src.get("stat") or "")[:24]
            sc["points"] = src.get("points") or []
            title = str(src.get("title") or "")
            if re.fullmatch(r"(?:scene|part|shot|chapter)?\s*#?\d+", title.strip(), re.I):
                title = ""                               # "Scene 1" says nothing about what is shown
            planned = [re.sub(r"[^\w\s-]", " ", str(sc.get(k) or "")).strip()[:60] if narrated else "" for k in ("search", "search2")]
            own = _search_words(src.get("search")) if src.get("search") else ""
            sc["search"] = planned[0] or own or _search_words(title or sc["picture"]) or _search_words(topic)
            backups = [b for b in (planned[1], own, _search_words(sc["picture"], 2)) if b and b.lower() != sc["search"].lower()]
            sc["search2"] = backups[0] if backups else ""
            if narrated and seen_search.get(sc["search"].lower(), sh["scene"]) != sh["scene"] and sc["search2"]:
                sc["search"], sc["search2"] = sc["search2"], sc["search"]   # another scene already looks for this
            seen_search.setdefault(sc["search"].lower(), sh["scene"])
            if src.get("image") and sh["scene"] not in seen_scene:
                sc["ready_image"] = src["image"]     # e.g. a picture that came with the blog post
            seen_scene.add(sh["scene"])
    else:
        shots = plan_plain_shots(script, words, total_duration, config.get("SECONDS_PER_PICTURE") or 6)
        if not shots:                                # nothing to go by: equal slices of the narration
            n = max(1, len(texts))
            shots = [{"start": total_duration * i / n, "end": total_duration * (i + 1) / n, "text": t}
                     for i, t in enumerate(texts or [topic])]
        for sh in shots:
            sh.setdefault("speaker", "")
        scenes = _explainer_scenes(google_client, topic, shots, brief, cards_on)
    count = len(scenes)
    pic_aspect = "16:9" if cards_on else aspect  # the card layout shows a wide picture frame in every shape

    # ---- 2. a fitting picture for every "picture" scene
    check_on = bool(config.get("PICTURE_CHECK", True))
    kids = bool(config.get("KIDS_SAFE", False))
    source = str(config.get("PICTURE_SOURCE") or "auto").strip().lower()     # auto | ai | photos
    photos_on = (check_on and not story and source != "ai" and bool(config.get("REAL_PHOTOS", True))
                 and (free_ai.freellmapi_configured(config) or free_ai.vision_configured(config)))
    checks, engines, credits = {}, {}, {}
    seed = int(config.get("PICTURE_SEED") or (abs(hash(str(config.get("JOB_ID") or topic))) % 2_000_000_000) or 7)
    deadline = time.time() + 60 * float(config.get("ILLUSTRATION_MAX_MINUTES") or 30)
    pace = {"next": 0.0, "interval": 0.0, "limited": 0}  # one shared queue of request times
    pace_lock = threading.Lock()
    used_photos = set()
    # The basic keyless picture engine draws soft pictures that are often blobs or faces. A narrated explainer uses
    # it only when asked to (BASIC_PICTURE_TRIES > 0): a real photo or a clean animated graphic looks better.
    # (Stories with drawn characters, and "AI pictures only", have nothing else and keep using it.)
    basic_budget = None if (story or not photos_on) else max(0, int(config.get("BASIC_PICTURE_TRIES") or 0))
    people_safety = ("Family-friendly and safe for children: fully clothed characters, no nudity, no suggestive poses, "
                     "no gore. No text, no letters, no numbers, no watermark.")
    plain_safety = "No text, no letters, no numbers, no watermark."

    def pic_path(i):
        return os.path.join(workdir, f"illustration_{i + 1}.png")

    def made_for(i):
        """What the picture of shot i shows: the spoken words and the director's note of its scene. A picture
        of an earlier run is kept only when these are unchanged (the storyboard may have been edited since)."""
        note = ""
        if board and shots[i].get("scene") is not None and shots[i]["scene"] < len(board.get("scenes") or []):
            note = str(board["scenes"][shots[i]["scene"]].get("visual") or "")
        return hashlib.sha1(f"{shots[i]['text']}|{note}".encode("utf-8")).hexdigest()[:12]

    earlier = []        # the scene list of the run before this one, when there was one
    try:
        with open(os.path.join(workdir, "scenes.json"), "r", encoding="utf-8") as f:
            earlier = [e for e in json.load(f) if isinstance(e, dict)]
    except (OSError, ValueError):
        pass

    def prompt_for(i, simple=False):
        sc = scenes[i]
        sheet = sb_mod.character_sheet(board, sc.get("characters")) if board else ""
        subject = sc["picture"] or shots[i]["text"] or topic
        if story or sheet:
            return f"{style}. {subject}. {(sheet + '. ') if sheet else ''}{people_safety}"
        if simple and sc.get("search"):
            subject = sc["search"]
        return f"{subject}. {look_only(style)}. {people_safety if kids else plain_safety}"

    def draw_ai(i, prompt, out, seed_shift=0, max_failures=2, sharp_only=False, want=""):
        """One drawn picture, checked. Returns (engine, verdict) or (None, None).
        sharp_only: do not fall back to the basic engine (one soft picture every 45 s, often wrong).
        want: what the picture was asked to show, when that is simpler than the scene's full description."""
        failures = 0
        while failures < max_failures:
            if stop and stop():
                raise InterruptedError("stopped")
            with pace_lock:  # book the next free slot (providers that allow one picture every N seconds)
                slot = max(pace["next"], time.time())
                pace["next"] = slot + pace["interval"]
            if slot > deadline:
                break
            if slot > time.time():
                time.sleep(slot - time.time())
            try:
                if basic_budget is not None and not sharp_only \
                        and free_ai.picture_engine_status(config).get("active") == "pollinations":
                    with pace_lock:      # the basic engine is slow and misses often: only a few tries per video
                        if pace.get("basic", 0) >= basic_budget:
                            return None, None
                        pace["basic"] = pace.get("basic", 0) + 1
                skip = ()
                if sharp_only:      # FreeLLMAPI without picture keys hands the job to the same basic engine
                    skip = ("pollinations", "freellmapi") if pace.get("freellmapi_basic") else ("pollinations",)
                provider = draw_picture(config, prompt, out, pic_aspect, seed=seed + seed_shift, skip=skip)
                if sharp_only and provider == "pollinations":
                    pace["freellmapi_basic"] = True     # this one is checked like any other; no more are asked for
                _tidy_picture(out, provider)
                verdict = {"safe": True, "matches": True, "abstract": False, "ugly": False, "reason": "not checked",
                           "unchecked": True}
                if check_on:
                    try:
                        verdict = vision_check(config, out, topic, want or scenes[i]["picture"] or shots[i]["text"], kids)
                    except Exception as e:
                        verdict = {"safe": not kids, "matches": True, "abstract": False, "ugly": False,
                                   "reason": f"not checked ({str(e)[:80]})", "unchecked": True}
                verdict = dict(verdict, attempt=failures + 1, engine=provider)
                if not verdict["safe"]:
                    os.remove(out)
                    failures += 1
                    pace["unsafe"] = pace.get("unsafe", 0) + 1
                    log(f"🛡️ Picture {i + 1} rejected by the Picture Checker ({verdict['reason']}); drawing again.")
                    continue
                return provider, verdict
            except ImageRateLimited as e:
                with pace_lock:
                    pace["limited"] += 1
                    pace["interval"] = max(pace["interval"], float(e.interval_seconds))
                    pace["next"] = max(pace["next"], time.time() + e.wait_seconds)
            except InterruptedError:
                raise
            except Exception as e:
                failures += 1
                pace["errors"] = pace.get("errors", 0) + 1
                logging.warning(f"Illustration {i + 1} try {failures} failed: {e}")
                if sharp_only:
                    break                # the sharp engine is not available right now: use another source
                time.sleep(3 * failures)
        return None, None

    def obtain(i):
        sc, out = scenes[i], pic_path(i)
        if sc.get("kind", "picture") != "picture":
            return None
        if os.path.exists(out) and os.path.getsize(out) > 1000:  # a retry reuses pictures already accepted
            was = earlier[i] if i < len(earlier) else {}
            if was.get("made_for") in (None, made_for(i)):
                engines.setdefault(i, was.get("engine") or "kept")
                return out
            os.remove(out)                                       # this scene was changed since: a new picture
        ready = sc.get("ready_image")
        if ready and os.path.exists(ready):
            try:
                _fit_ready_picture(ready, out)
                engines[i] = "blog picture"
                return out
            except Exception as e:
                logging.warning(f"Could not use the ready picture {ready}: {e}")
        sharp = free_ai.picture_engine_status(config).get("active") in ("flux_space", "freellmapi")
        if story or not photos_on:
            steps = ["ai", "ai2"]
        else:   # the sharp picture AI first (when it is available), a real photo if it draws the wrong thing
            steps = (["sharp"] if sharp and source != "photos" else []) + ["photo"] + (["ai2"] if basic_budget else [])
        spare = out[:-4] + "_spare.png"          # a story keeps its best try even when the checker is not happy
        for step in steps:
            if stop and stop():
                raise InterruptedError("stopped")
            if step == "photo":
                info = None
                for phrase in photo_phrases(sc):    # the scene's own phrase, then its broader backup phrase
                    try:
                        info = photo_sources.find_photo(
                            config, [phrase, " ".join(phrase.split()[-2:]), " ".join(phrase.split()[:1]),
                                     _search_words(sc["picture"], 2)],
                            phrase or sc["picture"], topic, out, used_photos, kids, says=shots[i]["text"])
                    except photo_sources.CheckerBusy:
                        with pace_lock:
                            pace["checker_busy"] = pace.get("checker_busy", 0) + 1
                        break
                    except Exception as e:
                        logging.warning(f"Photo search for scene {i + 1} failed: {e}")
                        info = None
                    if info:
                        break
                if info:
                    engines[i] = info["source"]
                    credits[i] = info
                    checks[i + 1] = {"safe": True, "matches": True, "abstract": False, "ugly": False,
                                     "reason": info["reason"], "engine": info["source"], "attempt": 1}
                    log(f"Picture {i + 1}/{count}: real photo from {photo_sources.SOURCE_NAMES.get(info['source'], info['source'])} ✓")
                    return out
                continue
            simple = step == "ai2" and not story     # the basic engine draws one plain subject, not a whole scene
            provider, verdict = draw_ai(
                i, prompt_for(i, simple=simple), out, seed_shift=17 if step == "ai2" else 0, sharp_only=(step == "sharp"),
                want=(f"{sc['search']} (the narrator says: \"{shots[i]['text'][:200]}\")" if simple and sc.get("search") else ""))
            if not provider:
                continue
            if verdict.get("unchecked") and check_on and basic_budget is not None and provider != "flux_space":
                # the checker did not answer, and only the sharp engine draws well enough to be used without a check
                with pace_lock:
                    pace["checker_busy"] = pace.get("checker_busy", 0) + 1
                os.remove(out)
                continue
            if picture_ok(verdict):
                checks[i + 1] = verdict
                engines[i] = provider
                log(f"Picture {i + 1}/{count}: drawn by {PICTURE_ENGINE_NAMES.get(provider, provider)} ✓")
                if os.path.exists(spare):
                    os.remove(spare)
                return out
            log(f"🔎 Picture {i + 1} does not show the scene ({verdict.get('reason') or 'wrong subject'}); trying another way.")
            if story:
                os.replace(out, spare)
                checks[i + 1] = dict(verdict, kept_anyway=True)
                engines[i] = provider
            else:
                os.remove(out)
        if story and os.path.exists(spare):
            os.replace(spare, out)
            return out
        checks[i + 1] = {"safe": True, "matches": False, "abstract": False, "ugly": False, "removed": True,
                         "reason": "no fitting picture found", "attempt": len(steps)}
        engines.pop(i, None)
        return None

    wanted = sum(1 for sc in scenes if sc.get("kind", "picture") == "picture")
    log(f"Finding {wanted} picture(s) for {count} scenes"
        + (f" ({count - wanted} scene(s) are animated graphics)" if count - wanted else "") + "...")
    with ThreadPoolExecutor(max_workers=int(config.get("ILLUSTRATION_PARALLEL") or 3)) as pool:
        results = list(pool.map(obtain, range(count)))
    done = [r for r in results if r]
    if pace.get("checker_busy"):
        log(f"⚠️ The Picture Checker did not answer for {pace['checker_busy']} picture(s) (the free AI was busy). "
            "No unchecked picture was used.")
    if "pollinations" in engines.values():
        log("ℹ️ Some pictures came from the basic free picture engine (softer, one every 45 s). "
            "A free Hugging Face token in Autopilot > Picture quality gives sharp drawn pictures.")
    if wanted and not done and narrated and not cards_on:
        cards_on = True     # the explainer layout can show every scene as an animated graphic with its headline
        log("ℹ️ No fitting picture was found (the picture services are busy or have nothing for these scenes). "
            "The scenes are shown as animated graphics.")
    if wanted and not done and (story or not cards_on):
        raise VisualsError("No picture engine answered.")

    # scenes without a fitting picture: the picture before it when both show the same thing (it keeps moving while
    # the card changes), else an animated graphic when the layout has a frame for it, else the nearest picture
    fallbacks = 0
    own = list(results)
    for i, sc in enumerate(scenes):
        if sc.get("kind", "picture") != "picture" or results[i]:
            continue
        same = (i > 0 and own[i - 1] and scenes[i - 1].get("kind", "picture") == "picture" and sc.get("search")
                and str(sc["search"]).lower() == str(scenes[i - 1].get("search") or "").lower())
        if same and cards_on and not story:
            results[i] = own[i - 1]              # own[]: never stretch one picture over three scenes
            engines[i] = engines.get(i - 1, "")
            checks.pop(i + 1, None)
            sc["shared"] = True
            continue
        if cards_on and not story:
            sc["kind"] = "number" if motion.parse_stat(sc.get("stat")) else "icon"
            sc["fallback"] = True                # the Quality Inspector counts these
            if sc["kind"] == "number" and not sc.get("label"):
                sc["label"] = sc.get("headline") or ""
            fallbacks += 1
        else:
            near = next((results[j] for j in sorted(range(count), key=lambda j: abs(j - i)) if results[j]), None)
            results[i] = near
    if fallbacks:
        log(f"ℹ️ {fallbacks} scene(s) had no fitting picture and are shown as animated graphics instead.")

    # ---- 3. animate
    palette = config.get("ILLUSTRATION_PALETTE") or DEFAULT_PALETTE
    if isinstance(palette, str):
        palette = [c.strip() for c in palette.split(",") if c.strip()]
    m_scenes = []
    for i, sc in enumerate(scenes):
        m_scenes.append({"kind": sc.get("kind") or "picture", "picture": results[i], "emoji": sc.get("emoji") or "",
                         "headline": sc.get("headline") or "", "stat": sc.get("stat") or "", "points": sc.get("points") or [],
                         "label": sc.get("label") or "", "small": sc.get("small") or "", "big": sc.get("big") or "",
                         "times": sc.get("times") or "", "start": shots[i]["start"], "end": shots[i]["end"]})
    with open(os.path.join(workdir, "scenes.json"), "w", encoding="utf-8") as f:
        json.dump([{k: v for k, v in sc.items() if k != "ready_image"} |
                   {"start": round(shots[i]["start"], 2), "end": round(shots[i]["end"], 2), "says": shots[i]["text"],
                    "speaker": shots[i].get("speaker", ""), "engine": engines.get(i, ""), "made_for": made_for(i),
                    "file": os.path.basename(results[i]) if results[i] else "",
                    "on_topic": (True if sc.get("shared") else
                                 picture_ok(checks[i + 1]) if (i + 1) in checks and results[i] else None)}
                   for i, sc in enumerate(scenes)], f, indent=1, ensure_ascii=False)
    if checks:
        with open(os.path.join(workdir, "picture_checks.json"), "w", encoding="utf-8") as f:
            json.dump({"checks": checks, "rejected_unsafe": pace.get("unsafe", 0)}, f, indent=1, ensure_ascii=False)
    if credits and output_dir:
        with open(os.path.join(output_dir, "photo_credits.txt"), "w", encoding="utf-8") as f:
            f.write("Real photos used in this video (public domain / CC0: no credit is required).\n\n")
            for i in sorted(credits):
                c = credits[i]
                f.write(f"Scene {i + 1}: \"{c['title']}\" - {photo_sources.SOURCE_NAMES.get(c['source'], c['source'])} - {c['page']}\n")
    try:
        log("Animating the scenes...")
        motion.render(m_scenes, out_path, width, height, total_duration, palette=palette, cards=cards_on,
                      stills_dir=workdir, log=log, stop=stop)
    except InterruptedError:
        raise
    except Exception as e:
        # never lose the video over the animation: fall back to the simple still layout
        logging.exception("Motion graphics failed")
        log(f"⚠️ The animation could not be drawn ({str(e)[:160]}). Using the simple picture layout instead.")
        if not done:
            raise VisualsError("No pictures to build the background from.")
        items, last = [], done[0]
        for i, r in enumerate(results):
            last = r or last
            if cards_on:
                try:
                    items.append(("panel", compose_scene(last, scenes[i], os.path.join(workdir, f"scene_{i + 1}.png"),
                                                         width, height, palette, i)))
                    continue
                except Exception as e2:
                    logging.warning(f"Scene layout {i + 1} failed: {e2}")
            items.append(("image", last))
        build_from_items(items, total_duration, width, height, workdir, out_path, log,
                         durations=[sh["end"] - sh["start"] for sh in shots],
                         fade=float(config.get("SCENE_FADE_SECONDS", 0.35)))
        for item in items:
            if item[0] == "panel":
                try:
                    os.remove(item[1]["overlay"])
                except OSError:
                    pass
    photos = sum(1 for i in range(count) if own[i] and engines.get(i) in photo_sources.SOURCE_NAMES)
    drawn = len(done) - photos
    graphics = sum(1 for sc in scenes if sc.get("kind") in motion.GRAPHIC_KINDS)
    parts = []
    if photos:
        parts.append(f"{photos} real photo(s)")
    if drawn:
        names = sorted({PICTURE_ENGINE_NAMES.get(v, v) for i, v in engines.items()
                        if own[i] and v and v not in photo_sources.SOURCE_NAMES})
        parts.append(f"{drawn} drawn picture(s)" + (f" by {', '.join(names)}" if names else ""))
    if graphics:
        parts.append(f"{graphics} animated graphic(s)")
    return ", ".join(parts) or "animated scenes"


# --------------------------------------------------------------------------- entry point
def build_background(mode, config, google_client, topic, script, words, audio_len, output_dir, out_path, log=logging.info,
                     stop=None):
    """Create background.mp4 for one of VISUAL_MODES. Returns a short status text.
    stop: optional function that returns True when the user pressed Stop (long renders check it)."""
    aspect = config.get("VIDEO_ASPECT_RATIO", "16:9")
    width, height = output_size(aspect)
    duration = max(3.0, float(audio_len or 0) or 30.0)
    workdir = os.path.join(output_dir, "visuals")
    if mode in CARTOON_MODES:
        from server.core import cartoon3d
        try:
            return cartoon3d.build_cartoon(google_client, config, topic, script, words, duration, aspect, workdir, out_path, log,
                                           output_dir=output_dir, timeline=load_timeline(output_dir), stop=stop,
                                           style="toon" if mode == CARTOON_2D_MODE else "3d")
        except cartoon3d.RenderStopped:
            raise
        except Exception as e:
            # the cartoon studio needs Chromium and a virtual screen on the server; never lose the video over it
            logging.exception("cartoon render failed")
            kind = "2D" if mode == CARTOON_2D_MODE else "3D"
            log(f"⚠️ The {kind} animation could not be drawn ({str(e)[:200]}). Using AI illustrations instead.")
            if os.path.exists(out_path):
                os.remove(out_path)
            return build_background(ILLUSTRATION_MODE, config, google_client, topic, script, words, audio_len,
                                    output_dir, out_path, log, stop=stop) + f" (illustrations; {kind} animation unavailable)"
    if mode == WEBSITE_MODE:
        urls = [u for u in re.split(r"[\s,]+", config.get("WEBSITE_URLS") or "") if u.strip()]
        urls = urls or find_urls(topic, config.get("VIDEO_DESCRIPTION", ""))
        if not urls:
            raise VisualsError("Add at least one web address for Website Recording (step 3).")
        n = build_website(urls, duration, width, height, aspect, workdir, out_path, log)
        return f"{n} page(s)"
    if mode == MY_MEDIA_MODE:
        n = build_my_media(config.get("MEDIA_FILES") or [], duration, width, height, workdir, out_path, log)
        return f"{n} item(s)"
    if mode == OPENVERSE_MODE:
        count = max(2, min(30, int(round(duration / 5))))
        credits = build_openverse(google_client, topic, segment_texts(words, script, duration, count),
                                  duration, width, height, aspect, workdir, out_path, log)
        with open(os.path.join(output_dir, "photo_credits.txt"), "w", encoding="utf-8") as f:
            f.write("Photos from Openverse (openly licensed). Credit them in your video description:\n\n")
            f.write("\n".join(dict.fromkeys(credits)) + "\n")
        log(f"Photo credits saved to {os.path.join(output_dir, 'photo_credits.txt')}")
        return f"{len(credits)} photo(s)"
    if mode in (STOCK_VIDEO_MODE, LEGACY_STOCK_VIDEO_MODE):
        count = max(2, min(25, int(round(duration / 6))))
        credits, videos, photos = build_stock_video(google_client, config, topic,
                                                    segment_texts(words, script, duration, count),
                                                    duration, width, height, aspect, workdir, out_path, log)
        credits_file = os.path.join(output_dir, "video_credits.txt")
        with open(credits_file, "w", encoding="utf-8") as f:
            f.write("Free stock footage (Wikimedia Commons / Pixabay) and photos (Openverse).\n"
                    "Lines marked 'no credit required' are public domain. Credit the others in your video description:\n\n")
            f.write("\n".join(dict.fromkeys(credits)) + "\n")
        log(f"Footage credits saved to {credits_file}")
        return f"{videos} clip(s)" + (f" + {photos} photo(s)" if photos else "")
    if mode == GEMINI_PICTURES_MODE:
        count = max(2, min(20, int(round(duration / 8))))
        try:
            n = build_gemini_pictures(google_client, config, topic, segment_texts(words, script, duration, count),
                                      duration, width, height, aspect, workdir, out_path, log)
            return f"{n} AI picture(s)"
        except VisualsError as e:
            log(f"⚠️ AI pictures unavailable ({e}). Using free photos instead.")
            return build_background(OPENVERSE_MODE, config, google_client, topic, script, words, audio_len,
                                    output_dir, out_path, log) + " (free photos; AI pictures unavailable)"
    if mode == ILLUSTRATION_MODE:
        seconds = float(config.get("SECONDS_PER_PICTURE") or 6)
        count = max(2, min(40, int(round(duration / seconds))))
        try:
            return build_illustrations(google_client, config, topic, segment_texts(words, script, duration, count),
                                       duration, width, height, aspect, workdir, out_path, log, output_dir=output_dir,
                                       script=script, words=words, stop=stop)
        except VisualsError as e:
            log(f"⚠️ AI illustrations unavailable ({e}). Using free photos instead.")
            return build_background(OPENVERSE_MODE, config, google_client, topic, script, words, audio_len,
                                    output_dir, out_path, log) + " (free photos; illustrations unavailable)"
    raise VisualsError(f"Unknown visuals mode: {mode}")
