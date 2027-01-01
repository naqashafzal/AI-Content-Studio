"""
config.py

Handles loading and saving of application configuration settings from a JSON file.
"""

import json
import os
import logging

CONFIG_FILE = os.getenv("STUDIO_CONFIG_FILE", "config.json")

OPENAI_API_BASE_URL = "https://api.openai.com/v1"
OPENAI_DEFAULT_MODEL = "gpt-6-luna"


def default_openai_model(base_url: str = OPENAI_API_BASE_URL, compatible_default: str = "gpt-5-mini") -> str:
    """Use Luna at the native endpoint, without changing legacy proxy defaults."""
    if isinstance(base_url, str) and base_url.rstrip("/") == OPENAI_API_BASE_URL:
        return OPENAI_DEFAULT_MODEL
    return compatible_default

SENSITIVE_KEYS = {
    "SERPER_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "ANTHROPIC_API_KEY",
    "WAVESPEED_API_KEY",
    "WAVESPEED_AI_KEY",
    "OPENAI_API_KEY",
    "NEWS_API_KEY",
    "TAVILY_API_KEY",
    "PIXABAY_API_KEY",
    "PEXELS_API_KEY",
    "FAL_API_KEY",
    "ELEVENLABS_API_KEY",
    "YOUTUBE_CLIENT_SECRET",
    "FACEBOOK_ACCESS_TOKEN",
    "JWT_SECRET",
    "API_AUTH_TOKEN"
}

# Stale model ids that earlier versions saved as defaults and that have been retired by providers.
STALE_WAVESPEED_DEFAULTS = {
    "WAVESPEED_IMAGE_MODEL": "black-forest-labs/flux-1.1-pro-ultra",
    "WAVESPEED_VIDEO_MODEL": "wavespeed-ai/ltx-2.3-text-to-video",
    "WAVESPEED_AUDIO_MODEL": "elevenlabs/text-to-speech",
    "GROQ_MODEL": "llama-3.3-70b-versatile",
    "ANTHROPIC_MODEL": "claude-3-5-sonnet-20241022",
}

def mask_secret(value: str) -> str:
    """Masks secret values to prevent exposure while allowing recognition."""
    if not value or not isinstance(value, str):
        return ""
    val = value.strip()
    if len(val) <= 6:
        return "******"
    return f"{val[:3]}****{val[-3:]}"

def is_masked_value(value: str) -> bool:
    """Checks if a string represents an already-masked secret."""
    if not isinstance(value, str):
        return False
    return "****" in value

def load_config(masked: bool = False):
    """
    Loads config with environment variable fallbacks.
    If masked=True, all sensitive API keys and tokens are masked.
    """
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except json.JSONDecodeError:
            logging.error("Configuration file '%s' is corrupted. Loading default config.", CONFIG_FILE)
            config_data = {}
    else:
        config_data = {}

    default_config = {
        "GEMINI_API_KEY": "",
        "GEMINI_MODEL": "gemini-flash-latest",
        "GEMINI_REASONING_MODEL": "gemini-pro-latest",
        "GROQ_API_KEY": "",
        "GROQ_MODEL": "openai/gpt-oss-120b",
        "OPENROUTER_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_MODEL": "claude-sonnet-5-6",
        "OPENAI_API_KEY": "",
        "OPENAI_MODEL": default_openai_model(config_data.get("OPENAI_BASE_URL", OPENAI_API_BASE_URL)),
        "OPENAI_BASE_URL": OPENAI_API_BASE_URL,
        "TAVILY_API_KEY": "",
        "PEXELS_API_KEY": "",
        "FAL_API_KEY": "",
        "FAL_VIDEO_MODEL": "fal-ai/wan/v2.2-a14b/text-to-video",
        "FAL_IMAGE_MODEL": "fal-ai/flux/schnell",
        "ELEVENLABS_API_KEY": "",
        "LOCAL_FIRST_MODE": False,
        "ENABLE_LLM_CACHE": True,
        "API_BUDGET_CAP_USD": "",
        "WAVESPEED_API_KEY": "",
        "WAVESPEED_AI_KEY": "",
        "WAVESPEED_IMAGE_MODEL": "bytedance/seedream-v5.5",
        "WAVESPEED_VIDEO_MODEL": "alibaba/wan-3.0/text-to-video",
        "WAVESPEED_AUDIO_MODEL": "elevenlabs/multilingual-v2",
        "NEWS_API_KEY": "",
        "PIXABAY_API_KEY": "",
        "VIDEO_ENGINE": "WaveSpeed AI",
        "IMAGE_ENGINE": "Local GPU (DreamShaper $0)",
        "TEXT_ENGINE": "Gemini API",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OLLAMA_MODEL": "llama3",
        "WAVESPEED_TEXT_MODEL": "meta-llama/llama-3.3-70b-instruct",
        "SPEAKER1": "Kore",
        "SPEAKER2": "Puck",
        "HOST_NAME": "Alex",
        "GUEST_NAME": "Maya",
        "HOST_PERSONA": "A friendly podcast host who loves technology.",
        "GUEST_PERSONA": "An expert on the topic with a calm and informative style.",
        "CHANNEL_NAME": "My AI Channel",
        "SUBSCRIBE_COUNT": 3,
        "SUBSCRIBE_MESSAGE": "Don’t forget to subscribe to {channel} for more awesome content!",
        "SUBSCRIBE_RANDOM": True,
        "PODCAST_STYLE": "Informative News",
        "VIDEO_PROMPT_BASE_STYLE": "An animated and cinematic video. High-quality, 24fps.",
        "IMAGE_PROMPT_STYLE": "A cinematic, photorealistic image representing the podcast topic: {topic}",
        "STORY_ARC": "None",
        "API_DELAY": 2,
        "FACT_CHECK_ENABLED": False,
        "CAPTION_ENABLED": True,
        "CAPTION_FONT": "Segoe UI Black",
        "CAPTION_FONT_SIZE": 72,
        "CAPTION_THEME": "Viral Pop",
        "CAPTION_ACCENT": "Cyan",
        "CAPTION_POSITION": "Bottom",
        "CAPTION_WORDS_PER_GROUP": 3,
        "CAPTION_UPPERCASE": True,
        "GENERATE_METADATA": False,
        "GENERATE_THUMBNAIL": False,
        "GENERATE_TIMED_IMAGES": False,
        "GENERATE_TIMESTAMPS": True,
        "BG_MODE": "AI Video",
        "IMAGE_COUNT": 8,
        "VIDEO_CLIP_COUNT": 1,
        "YOUTUBE_CLIENT_ID": "",
        "YOUTUBE_CLIENT_SECRET": "",
        "FACEBOOK_ACCESS_TOKEN": "",
        "VIDEO_TITLE": "",
        "VIDEO_DESCRIPTION": "",
        "VIDEO_TAGS": "",
        "LANGUAGE_ENABLED": False,
        "PODCAST_LANGUAGE": "English",
        "VIDEO_ASPECT_RATIO": "16:9 (Horizontal)",
        "SCRIPT_LENGTH": "Medium (~5 minutes)",
        "ADD_MUSIC": False,
        "GENERATE_SNIPPETS": False,
        "IMAGE_GENERATION_INTERVAL": 10,
        "TIMED_IMAGES_AS_SLIDESHOW": False,
        "BRAND_PRIMARY_COLOR": "#6366f1",
        "BRAND_SECONDARY_COLOR": "#a855f7",
        "BRAND_HEADING_FONT": "Montserrat",
        "BRAND_BODY_FONT": "Inter",
        "BRAND_LOGO_POSITION": "Top Right",
        "BRAND_WATERMARK_OPACITY": 85,
        "BRAND_LOGO_PATH": "",
        "BRAND_INTRO_PATH": "",
    }

    config_updated = False
    for key, value in default_config.items():
        if key not in config_data:
            config_data[key] = value
            config_updated = True

    # Replace stale WaveSpeed defaults saved by earlier versions; custom values are kept.
    for key, stale_value in STALE_WAVESPEED_DEFAULTS.items():
        if config_data.get(key) == stale_value:
            config_data[key] = default_config[key]
            config_updated = True

    # Save before the environment fallback below, so environment-only secrets are not written to disk.
    if config_updated:
        logging.info("Configuration updated with new default values. Saving.")
        save_config(config_data, config_path=CONFIG_FILE)

    # Support Environment Variables for sensitive keys if not set in config
    for key in SENSITIVE_KEYS:
        env_val = os.getenv(key)
        if env_val and not config_data.get(key):
            config_data[key] = env_val

    # Synchronize WAVESPEED_API_KEY and WAVESPEED_AI_KEY aliases
    ws_key = config_data.get("WAVESPEED_API_KEY") or config_data.get("WAVESPEED_AI_KEY") or ""
    if ws_key:
        config_data["WAVESPEED_API_KEY"] = ws_key
        config_data["WAVESPEED_AI_KEY"] = ws_key

    if masked:
        masked_data = dict(config_data)
        for key in SENSITIVE_KEYS:
            if key in masked_data and masked_data[key]:
                masked_data[key] = mask_secret(masked_data[key])
        return masked_data

    return config_data

def save_config(config, config_path=CONFIG_FILE):
    try:
        # Prevent saving masked strings back into configuration file
        existing = {}
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            except Exception:
                existing = {}

        cleaned_config = dict(config)
        for key in SENSITIVE_KEYS:
            if key in cleaned_config and is_masked_value(cleaned_config[key]):
                # Retain the unmasked secret from existing config if available
                cleaned_config[key] = existing.get(key, "")

        # Keep WAVESPEED_API_KEY and WAVESPEED_AI_KEY synchronized on save
        ws_key = cleaned_config.get("WAVESPEED_API_KEY") or cleaned_config.get("WAVESPEED_AI_KEY") or ""
        if ws_key:
            cleaned_config["WAVESPEED_API_KEY"] = ws_key
            cleaned_config["WAVESPEED_AI_KEY"] = ws_key

        import tempfile
        directory = os.path.dirname(os.path.abspath(config_path))
        fd, temporary = tempfile.mkstemp(dir=directory, prefix=".config-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cleaned_config, f, indent=4)
            os.replace(temporary, config_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        logging.info(f"Configuration saved to {config_path}")
    except Exception as e:
        logging.error(f"Error saving config: {e}")
        raise

DEFAULT_PIPELINE_STEPS = [
    "Write Script", "Generate Voiceover", "Generate Images", "Video Generation",
    "Add Background Music", "Create Final Video", "Generate SEO Metadata", "Generate Timestamps", "Generate Snippets"
]

VOICE_OPTIONS = {
    "Achernar": "Clear, mid-range, enthusiastic & approachable", "Achird": "Youthful, breathy, inquisitive tone",
    "Algenib": "Warm, confident, friendly authority", "Alnilam": "Energetic, low pitch, promotional tone",
    "Aoede": "Clear, conversational, thoughtful", "Autonoe": "Mature, resonant, calm and wise",
    "Callirrhoe": "Confident, professional, energetic", "Despina": "Warm, inviting, trustworthy",
    "Erinome": "Professional, articulate, thoughtful", "Gacrux": "Authoritative yet approachable",
    "Iapetus": "Casual, relatable, ‘everyman’ tone", "Kore": "Energetic, youthful, clear & bright",
    "Laomedeia": "Inquisitive, intelligent & engaging", "Leda": "Composed, professional, calm",
    "Orus": "Resonant, authoritative, thoughtful", "Puck": "Confident, informal, trustworthy",
    "Pulcherrima": "Bright, enthusiastic, youthful", "Rasalgethi": "Conversational, thoughtful, quirky",
    "Sadachbia": "Deep, textured, confident, cool", "Sadaltager": "Friendly, enthusiastic, professional",
    "Schedar": "Down-to-earth, approachable", "Sulafat": "Warm, persuasive, articulate",
    "Umbriel": "Authoritative, clear, engaging", "Vindemiatrix": "Calm, mature, smooth, reassuring",
    "Zephyr": "Energetic, bright, perky & enthusiastic", "Zubenelgenubi": "Deep, resonant, powerful authority"
}

PODCAST_STYLES = ["Informative News", "Comedy / Entertaining", "Educational / Explainer", "Motivational / Inspiring", "Casual Conversational", "Serious Debate", "Story Mode", "Documentary", "ASMR"]
STORY_ARCS = ["None", "Hero's Journey", "Three-Act Structure", "Man vs. Nature", "Rags to Riches", "Voyage and Return"]
CONTENT_STYLES = ["Podcast", "ASMR Video", "Documentary", "Product Ad", "Story", "Kids Story", "Horror Story", "Viral Video"]
SCRIPT_LENGTHS = ["Micro (< 1 minute)", "Short (~2 minutes)", "Medium (~5 minutes)", "Long (~10 minutes)"]
