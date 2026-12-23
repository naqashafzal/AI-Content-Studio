"""Mouth movement from the recorded voice.

For every video frame it gives: how far the mouth is open (from the loudness of the voice), how wide or
round it is (from the vowels of the word being said, using the word timings the captions already have)
and a slower "energy" value that drives head and hand movement while talking.
"""
import logging
import re
import subprocess

import numpy as np

RATE = 16000
HOP = 160            # 10 ms
_VOWEL_SHAPE = {"a": 0.15, "e": 0.6, "i": 0.85, "o": -0.7, "u": -0.9, "y": 0.5, "w": -0.8}
_CLOSED = "mbp"


def _load_mono(path):
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                             capture_output=True, timeout=300).stdout
    except (OSError, subprocess.SubprocessError) as e:
        logging.warning(f"Could not read the voice for lip-sync: {e}")
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _envelope(samples):
    """Loudness every 10 ms (25 ms window)."""
    if samples.size < HOP * 3:
        return np.zeros(1, dtype=np.float32)
    n = samples.size // HOP
    sq = samples[: n * HOP] ** 2
    frame = sq.reshape(n, HOP).mean(axis=1)
    win = np.convolve(frame, np.array([0.25, 0.5, 0.25]), mode="same")
    return np.sqrt(win).astype(np.float32)


def _word_shape(word):
    """The mouth shapes a word goes through, e.g. 'rainbow' -> a, i, o."""
    letters = re.sub(r"[^\w]", "", word.lower())
    shapes = [_VOWEL_SHAPE[c] for c in letters if c in _VOWEL_SHAPE]
    if not shapes and letters:      # other alphabets: still vary the mouth from letter to letter
        shapes = [((ord(c) % 7) / 3.0) - 1.0 for c in letters[:6]]
    return shapes or [0.1], letters


def mouth_tracks(audio_path, fps, duration, words=None, lines=None):
    total = int(round(duration * fps)) + 2
    env = _envelope(_load_mono(audio_path))
    times = np.arange(env.size) * (HOP / RATE)
    level = np.zeros_like(env)
    spans = [(float(l["start"]), float(l["end"])) for l in (lines or []) if l.get("end", 0) > l.get("start", 0)]
    if not spans:
        spans = [(0.0, float(duration))]
    for a, b in spans:                       # every voice is levelled on its own, quiet speakers still open the mouth
        sel = (times >= a - 0.05) & (times <= b + 0.15)
        if not sel.any():
            continue
        ref = float(np.percentile(env[sel], 93)) or 1e-6
        level[sel] = np.clip((env[sel] / max(ref, 1e-4) - 0.1) / 0.72, 0, 1) ** 0.72
    smooth = np.zeros_like(level)
    prev = 0.0
    for i, v in enumerate(level):            # opens fast, closes a little slower
        prev += (0.75 if v > prev else 0.36) * (v - prev)
        smooth[i] = prev
    per = RATE / HOP / fps
    idx = (np.arange(total + 1) * per).astype(int)
    open_ = np.zeros(total, dtype=np.float32)
    for f in range(total):
        a, b = min(idx[f], smooth.size), min(max(idx[f + 1], idx[f] + 1), smooth.size)
        open_[f] = float(smooth[a:b].mean()) if b > a else 0.0
    kernel = np.ones(max(3, int(fps * 0.32)))
    energy = np.clip(np.convolve(open_, kernel / kernel.size, mode="same") * 1.5, 0, 1)

    wide = np.zeros(total, dtype=np.float32)
    for w in words or []:
        try:
            a, b, text = float(w["start"]), float(w["end"]), str(w.get("word") or "").strip()
        except (KeyError, TypeError, ValueError):
            continue
        if b <= a or not text:
            continue
        shapes, letters = _word_shape(text)
        f0, f1 = int(a * fps), min(total, int(b * fps) + 1)
        for f in range(max(0, f0), f1):
            u = (f / fps - a) / (b - a)
            wide[f] = shapes[min(len(shapes) - 1, max(0, int(u * len(shapes))))]
        # lips meet for m, b, p
        edge = max(1, int(round(0.05 * fps)))
        if letters[:1] and letters[0] in _CLOSED:
            open_[max(0, f0): max(0, f0) + edge] *= 0.25
        if letters[-1:] and letters[-1] in _CLOSED:
            open_[max(0, f1 - edge): f1] *= 0.3
    if total > 3:
        wide = np.convolve(wide, np.array([0.25, 0.5, 0.25]), mode="same")
    return {"open": [round(float(v), 3) for v in open_], "wide": [round(float(v), 3) for v in wide],
            "energy": [round(float(v), 3) for v in energy]}
