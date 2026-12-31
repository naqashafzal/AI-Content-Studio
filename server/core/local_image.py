"""
server/core/local_image.py

$0 Unlimited Local GPU Cinematic Storyboard Image Generator (RTX 4060 / CUDA).
Uses Lykon/dreamshaper-8 (fp16, DPMSolverMultistepScheduler) to generate cohesive,
script-matched photorealistic film stills in ~2 seconds per beat with zero API keys.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

_PIPE = None
_MODEL_ID = os.getenv("LOCAL_IMAGE_MODEL", "Lykon/dreamshaper-8")

STYLE_PROMPT_SUFFIX = {
    "Scary Story": (
        "A24 psychological horror film still, eerie volumetric shadows, dark moody lighting, "
        "35mm cinema lens, subtle film grain, unsettling atmosphere, hyper-realistic, 8k, no text, no watermark"
    ),
    "Horror Story": (
        "A24 psychological horror film still, eerie volumetric shadows, dark moody lighting, "
        "35mm cinema lens, subtle film grain, unsettling atmosphere, hyper-realistic, 8k, no text, no watermark"
    ),
    "Dark Thriller / Noir": (
        "neo-noir thriller cinematography, dramatic chiaroscuro lighting, rain-slicked shadows, "
        "35mm anamorphic lens, photorealistic film still, 8k, no text, no watermark"
    ),
    "Motivation / Hustle": (
        "cinematic golden-hour documentary photography, dramatic rim lighting, intense focus, "
        "shallow depth of field, ARRI Alexa film still, photorealistic, 8k, no text, no watermark"
    ),
    "Tech News Short": (
        "sleek futuristic editorial tech photography, moody dark studio lighting, crisp bokeh, "
        "clean metallic and glass reflections, photorealistic 8k, no text, no watermark"
    ),
    "Historical Deep Dive": (
        "epic historical cinema film still, painterly chiaroscuro lighting, rich authentic period detail, "
        "35mm film grain, photorealistic 8k, no text, no watermark"
    ),
    "Product Promo": (
        "Apple keynote commercial studio photography, minimalist dark luxury lighting, crisp specular highlights, "
        "macro shallow depth of field, photorealistic 8k, no text, no watermark"
    ),
}

DEFAULT_NEGATIVE_PROMPT = (
    "text, watermark, logo, signature, subtitles, caption, blurry, low quality, worst quality, "
    "cartoon, anime, 3d render, deformed hands, extra fingers, distorted face, oversaturated, collage, split screen"
)


def is_local_gpu_image_available() -> bool:
    try:
        import torch  # type: ignore
        import diffusers  # type: ignore
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _get_pipeline():
    global _PIPE
    if _PIPE is not None:
        return _PIPE

    import torch  # type: ignore
    from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler  # type: ignore

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    logging.info(f"[LocalImage] Loading {_MODEL_ID} on {device} ({dtype})...")

    pipe = StableDiffusionPipeline.from_pretrained(
        _MODEL_ID,
        torch_dtype=dtype,
        safety_checker=None,
        requires_safety_checker=False,
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config,
        algorithm_type="dpmsolver++",
        use_karras_sigmas=True,
        final_sigmas_type="sigma_min",
    )
    pipe = pipe.to(device)
    if device == "cuda":
        pipe.enable_attention_slicing()
        try:
            pipe.enable_vae_slicing()
        except Exception:
            pass
    _PIPE = pipe
    logging.info(f"[LocalImage] {_MODEL_ID} ready on {device}.")
    return _PIPE


def generate_local_storyboard_image(
    prompt: str,
    output_path: str,
    aspect_ratio: str = "9:16",
    visual_style: str = "Cinematic Documentary",
    seed: Optional[int] = None,
) -> str:
    """
    Generates a photorealistic cinematic storyboard frame locally on GPU ($0)
    and upscales cleanly with Lanczos to full HD target dimensions.
    """
    import torch  # type: ignore
    from PIL import Image  # type: ignore

    pipe = _get_pipeline()

    if "9:16" in aspect_ratio:
        gen_w, gen_h = 512, 896
        out_w, out_h = 1080, 1920
    elif "1:1" in aspect_ratio:
        gen_w, gen_h = 768, 768
        out_w, out_h = 1080, 1080
    else:
        gen_w, gen_h = 896, 512
        out_w, out_h = 1920, 1080

    style_suffix = STYLE_PROMPT_SUFFIX.get(
        visual_style,
        "cinematic film still, ARRI Alexa 35mm lens, dramatic motivated lighting, photorealistic, 8k, no text, no watermark",
    )
    full_prompt = f"{prompt.strip().rstrip('.')}, {style_suffix}"

    generator = None
    if seed is not None:
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        generator = torch.Generator(device=dev).manual_seed(int(seed))

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with torch.inference_mode():
        result = pipe(
            prompt=full_prompt,
            negative_prompt=DEFAULT_NEGATIVE_PROMPT,
            width=gen_w,
            height=gen_h,
            num_inference_steps=20,
            guidance_scale=7.5,
            generator=generator,
        )
    img = result.images[0]
    img = img.resize((out_w, out_h), Image.Resampling.LANCZOS)
    img.save(output_path, quality=95)
    return output_path
