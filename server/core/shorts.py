"""YouTube Shorts: turn a finished video into a vertical Short (under one minute).

A video that is already vertical and short enough IS a Short. A wide (16:9) video gets a vertical teaser:
the opening of the video in the middle of the screen, the title above it and big captions below it.
"""
import json
import logging
import os
import re
import subprocess

SHORT_MAX_SECONDS = 58       # safely under one minute
YOUTUBE_SHORT_LIMIT = 180    # YouTube counts vertical videos up to 3 minutes as Shorts
SHORT_SIZE = (1080, 1920)


class ShortError(RuntimeError):
    pass


def probe(path):
    """(width, height, seconds) of a video file."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", path],
                         capture_output=True, text=True, timeout=60)
    try:
        data = json.loads(out.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        return int(stream.get("width") or 0), int(stream.get("height") or 0), float(data.get("format", {}).get("duration") or 0)
    except (ValueError, TypeError):
        return 0, 0, 0.0


def is_short(path):
    """True when YouTube will treat this file as a Short (vertical or square, up to 3 minutes)."""
    width, height, seconds = probe(path)
    return bool(width and height >= width and 0 < seconds <= YOUTUBE_SHORT_LIMIT)


def _words(output_dir):
    for name in ("timestamps.json", "timestamps_heard.json"):
        try:
            with open(os.path.join(output_dir, name), encoding="utf-8") as f:
                data = json.load(f)
            words = [w for w in data if isinstance(w, dict) and "start" in w and "end" in w and str(w.get("word", "")).strip()]
            if words:
                return words
        except (OSError, ValueError):
            continue
    return []


def pick_cut(words, total, max_seconds=SHORT_MAX_SECONDS, min_seconds=18):
    """Where to end the Short: at the end of the last full sentence before the limit."""
    if total and total <= max_seconds + 1:
        return round(total, 2)
    best = 0.0
    for i, w in enumerate(words):
        end = float(w["end"])
        if end > max_seconds - 0.4:
            break
        if re.search(r"[.!?…।۔][\"')\]]*$", str(w.get("word", "")).strip()):
            nxt = float(words[i + 1]["start"]) if i + 1 < len(words) else end + 0.5
            best = min(end + 0.4, max(end + 0.05, nxt - 0.03))
    if best >= min_seconds:
        return round(best, 2)
    return float(max_seconds if not total else min(max_seconds, total))


def _wrap(draw, text, font, max_width, max_lines):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
    return lines


def _title_overlay(path, title, box, footer=""):
    """Transparent 1080x1920 picture: the title above the video frame, a white border around it."""
    from PIL import Image, ImageDraw
    from server.core.visuals import _font
    width, height = SHORT_SIZE
    left, top, right, bottom = box
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((left - 6, top - 6, right + 6, bottom + 6), radius=30, outline=(255, 255, 255, 235), width=6)
    title = re.sub(r"\s+", " ", re.sub(r"#\w+", "", title or "")).strip()
    # no colour emoji in the title font: drop symbols it cannot draw
    title = "".join(ch for ch in title if ord(ch) < 0x1F000 and not 0x2600 <= ord(ch) <= 0x27BF).strip()
    if title:
        for size in (92, 80, 68, 58):
            font = _font(size)
            lines = _wrap(draw, title, font, width - 150, 4)
            if len(lines) <= 3 or size == 58:
                break
        line_height = int(size * 1.2)
        y = max(170, top - 70 - line_height * len(lines))
        for i, line in enumerate(lines):
            x = (width - draw.textlength(line, font=font)) / 2
            draw.text((x, y), line, font=font, fill=(255, 221, 51, 255) if i == len(lines) - 1 else (255, 255, 255, 255),
                      stroke_width=7, stroke_fill=(0, 0, 0, 255))
            y += line_height
    if footer:
        font = _font(40)
        text_width = draw.textlength(footer, font=font)
        x0, y0 = (width - text_width) / 2 - 34, bottom + 38
        draw.rounded_rectangle((x0, y0, x0 + text_width + 68, y0 + 76), radius=38, fill=(255, 255, 255, 235))
        draw.text((x0 + 34, y0 + 14), footer, font=font, fill=(20, 20, 30, 255))
    img.save(path)


def build_short(output_dir, title="", max_seconds=SHORT_MAX_SECONDS, captions=True, footer="Full video on the channel",
                log=logging.info):
    """Make <output_dir>/short.mp4 from the finished video in that folder. Returns its path."""
    final = os.path.join(output_dir, "final_podcast_video.mp4")
    if not os.path.exists(final):
        raise ShortError("The finished video file is missing, so a Short cannot be made.")
    width, height, seconds = probe(final)
    if not width or not seconds:
        raise ShortError("The finished video could not be read.")
    out = os.path.join(output_dir, "short.mp4")
    words = _words(output_dir)
    cut = pick_cut(words, seconds, max_seconds)
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
              "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]
    fade = f"afade=t=out:st={max(0, cut - 0.5):.2f}:d=0.5"

    if height >= width:  # already vertical: just keep the first part
        if seconds <= YOUTUBE_SHORT_LIMIT:
            return final
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", final, "-t", f"{cut:.2f}", "-af", fade, *encode, out]
        subprocess.run(cmd, check=True, capture_output=True, timeout=1800)
        return out

    clean = os.path.join(output_dir, "background.mp4")  # the pictures without burned-in captions
    source = clean if os.path.exists(clean) and probe(clean)[2] >= cut - 1 else final
    burn = bool(captions and words and source == clean)
    audio = next((p for p in (os.path.join(output_dir, "podcast_with_music.mp3"), os.path.join(output_dir, "podcast.wav"))
                  if os.path.exists(p)), final)
    out_w, out_h = SHORT_SIZE
    fg_w = out_w - 48                             # the whole picture is kept: nothing is cut off at the sides
    fg_h = int(round(fg_w * height / width / 2) * 2)
    top = (out_h - fg_h) // 2 - 70
    overlay_png = os.path.join(output_dir, "short_overlay.png")
    _title_overlay(overlay_png, title, (0 + 24, top, out_w - 24, top + fg_h), footer=footer)
    filters = [
        f"[0:v]trim=0:{cut:.2f},setpts=PTS-STARTPTS,fps=30,split=2[a][b]",
        # the blurred backdrop is made small and enlarged again: same look, many times faster
        f"[a]scale={out_w // 4}:{out_h // 4}:force_original_aspect_ratio=increase,crop={out_w // 4}:{out_h // 4},"
        f"boxblur=8:2,scale={out_w}:{out_h}:flags=bilinear,eq=brightness=-0.16:saturation=1.15[bg]",
        f"[b]scale={fg_w}:{fg_h}:flags=lanczos[fg]",
        f"[bg][fg]overlay=24:{top}[v0]",
        "[v0][2:v]overlay=0:0:eof_action=repeat[v1]",
    ]
    last = "v1"
    if burn:
        from pipeline import write_caption_file
        short_words = [w for w in words if float(w["end"]) <= cut + 0.05]
        caption_file = os.path.join(output_dir, "short_captions.ass")
        below = out_h - (top + fg_h)          # room under the video frame
        write_caption_file(short_words, caption_file, "9:16",
                           {"fontsize": 84, "marginv": max(330, below - 330)}, compact=True)
        if os.path.exists(caption_file):
            filters.append("[v1]subtitles=short_captions.ass[v2]")
            last = "v2"
    # The title picture is read once and held (no -loop): decoding it for every frame made this very slow.
    limit = f"{cut + 1:.2f}"
    cmd = ["ffmpeg", "-y", "-v", "error", "-t", limit, "-i", os.path.abspath(source), "-t", limit,
           "-i", os.path.abspath(audio), "-i", os.path.abspath(overlay_png), "-filter_complex", ";".join(filters),
           "-map", f"[{last}]", "-map", "1:a:0", "-af", fade, "-t", f"{cut:.2f}", *encode, os.path.abspath(out)]
    log(f"Making a vertical Short ({cut:.0f} s) from the video...")
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, cwd=output_dir)
    if done.returncode != 0 or not os.path.exists(out):
        raise ShortError("The Short could not be rendered: " + (done.stderr or "")[-300:])
    return out


def short_seo(seo, full_url=""):
    """Title, description and tags for the Short (with #Shorts)."""
    seo = dict(seo or {})
    title = re.sub(r"\s*#shorts\b", "", str(seo.get("title") or "Short"), flags=re.I).strip()
    seo["title"] = (title[:91].rstrip() + " #Shorts")
    description = str(seo.get("description") or "").strip()
    if full_url:
        description = f"Watch the full video: {full_url}\n\n{description}"
    seo["description"] = description.strip()
    tags = [h for h in (seo.get("hashtags") or []) if str(h).lower() != "#shorts"]
    seo["hashtags"] = ["#Shorts"] + tags[:4]
    return seo
