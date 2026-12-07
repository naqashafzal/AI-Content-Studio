"""
server/core/media_accel.py

Hardware-accelerated media utilities:
- Auto-detects best available FFmpeg H.264 encoder (NVENC, QSV, AMF, VideoToolbox, fallback libx264)
- Builds Ken Burns / framing motion filter expressions mapped to camera_framing
- Resolves crisp TrueType fonts cross-platform for high-resolution typography cards
"""

from __future__ import annotations

import os
import functools
import logging
import subprocess
from typing import List, Optional


@functools.lru_cache(maxsize=1)
def detect_best_h264_encoder() -> str:
    """Probes FFmpeg for GPU H.264 hardware encoders and falls back to libx264."""
    if os.getenv("STUDIO_FORCE_CPU_ENCODE", "").lower() in ("1", "true", "yes"):
        return "libx264"
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        out = proc.stdout or ""
        for candidate in ("h264_nvenc", "h264_videotoolbox", "h264_qsv", "h264_amf"):
            if candidate in out:
                # Quick smoke probe using null muxer to confirm hardware device is actually usable
                probe = subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-f", "lavfi",
                        "-i", "color=c=black:s=64x64:d=0.1",
                        "-c:v", candidate, "-f", "null", "-",
                    ],
                    capture_output=True,
                    timeout=5,
                )
                if probe.returncode == 0:
                    logging.info(f"[MediaAccel] Active hardware video encoder: {candidate}")
                    return candidate
    except Exception as e:
        logging.debug(f"[MediaAccel] Hardware probe fallback to libx264: {e}")
    return "libx264"


def get_video_encode_args(fast: bool = True) -> List[str]:
    """Returns FFmpeg video encoder CLI args tuned for the detected encoder."""
    enc = detect_best_h264_encoder()
    if enc == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p1" if fast else "p4", "-cq", "23", "-pix_fmt", "yuv420p"]
    if enc == "h264_videotoolbox":
        return ["-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p"]
    if enc == "h264_qsv":
        return ["-c:v", "h264_qsv", "-preset", "veryfast" if fast else "medium", "-pix_fmt", "yuv420p"]
    if enc == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "speed" if fast else "balanced", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast" if fast else "medium", "-crf", "22", "-pix_fmt", "yuv420p"]


def build_camera_motion_filter(camera_framing: str, duration_sec: float, width: int = 1280, height: int = 720, fps: int = 24) -> str:
    """
    Maps a ScriptScene's camera_framing ('Close-up', 'Punch-in', 'Wide', 'Medium')
    to a smooth FFmpeg zoompan filter so still AI keyframes feel cinematic.
    """
    frames = max(24, int(duration_sec * fps))
    framing = (camera_framing or "Wide").lower()
    if "punch" in framing:
        # Energetic push-in from 1.0 to 1.20
        z_expr = f"min(zoom+0.20/{frames},1.20)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif "close" in framing:
        # Intimate slow zoom from 1.08 to 1.18
        z_expr = f"if(eq(on,1),1.08,min(zoom+0.10/{frames},1.18))"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif "medium" in framing:
        # Subtle horizontal pan across frame
        z_expr = "1.10"
        x_expr = f"(iw-iw/zoom)*on/{frames}"
        y_expr = "ih/2-(ih/zoom/2)"
    else:
        # Wide establishing slow pull-in
        z_expr = f"min(zoom+0.08/{frames},1.08)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"

    return (
        f"scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
        f"crop={width*2}:{height*2},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={width}x{height}:fps={fps}"
    )


def find_system_ttf(bold: bool = True) -> Optional[str]:
    """Locates a crisp TrueType font on Windows/macOS/Linux for Pillow typography."""
    candidates = [
        # Windows
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None
