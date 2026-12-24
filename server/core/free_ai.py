"""Free AI router for the studio: FreeLLMAPI first, then OmniRoute, then Gemini.

* Every call is counted in data/ai_usage.json (tokens and requests per day and per provider),
  so the Autopilot can plan how many videos fit in today's free budget.
* FreeLLMAPI (self-hosted, OpenAI-compatible) pools the free tiers of many providers behind one key.
* OmniRoute is the second free router already used by the studio.
* Gemini (direct) is the last resort when a key is set.
"""
import base64
import datetime
import json
import logging
import os
import re
import threading
import time

import requests

from server.core.security import DATA_DIR

FREE_AUTO_ENGINE = "Free Auto (FreeLLMAPI + OmniRoute)"
FREELLMAPI_ENGINE = "FreeLLMAPI"
DEFAULT_FREELLMAPI_URL = "http://127.0.0.1:3011/v1"
DEFAULT_DAILY_TOKEN_BUDGET = 3_000_000
DEFAULT_TOKENS_PER_VIDEO = 60_000

USAGE_FILE = DATA_DIR / "ai_usage.json"
_usage_lock = threading.Lock()
_meter = threading.local()  # per-thread token meter, used to know what one episode cost


# --------------------------------------------------------------------------- usage ledger
def _today() -> str:
    return datetime.date.today().isoformat()


def _load_usage() -> dict:
    try:
        with open(USAGE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_usage(data: dict):
    # keep 45 days
    keep = sorted(data.keys())[-45:]
    data = {k: data[k] for k in keep}
    tmp = str(USAGE_FILE) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, USAGE_FILE)


def record_usage(provider: str, tokens: int, ok: bool = True, kind: str = "text"):
    tokens = max(0, int(tokens or 0))
    with _usage_lock:
        data = _load_usage()
        day = data.setdefault(_today(), {})
        p = day.setdefault(provider, {"tokens": 0, "requests": 0, "failures": 0, "images": 0})
        if ok:
            p["requests"] += 1
            p["tokens"] += tokens
            if kind == "image":
                p["images"] = p.get("images", 0) + 1
        else:
            p["failures"] += 1
        _save_usage(data)
    if ok:
        _meter.tokens = getattr(_meter, "tokens", 0) + tokens


def start_meter():
    _meter.tokens = 0


def read_meter() -> int:
    return getattr(_meter, "tokens", 0)


def usage_today() -> dict:
    with _usage_lock:
        return _load_usage().get(_today(), {})


def usage_history(days: int = 14) -> list:
    with _usage_lock:
        data = _load_usage()
    out = []
    for key in sorted(data.keys())[-days:]:
        out.append({"date": key, "tokens": sum(p.get("tokens", 0) for p in data[key].values()),
                    "requests": sum(p.get("requests", 0) for p in data[key].values())})
    return out


def _estimate_tokens(*texts) -> int:
    return sum(len(t or "") for t in texts) // 4 + 1


# --------------------------------------------------------------------------- budget
def budget_status(config: dict, tokens_per_video: int = None) -> dict:
    budget = int(config.get("AUTOPILOT_DAILY_TOKEN_BUDGET") or DEFAULT_DAILY_TOKEN_BUDGET)
    today = usage_today()
    used = sum(p.get("tokens", 0) for p in today.values())
    per_video = int(tokens_per_video or DEFAULT_TOKENS_PER_VIDEO)
    remaining = max(0, budget - used)
    return {
        "date": _today(),
        "daily_budget": budget,
        "used_today": used,
        "remaining": remaining,
        "tokens_per_video": per_video,
        "videos_possible_today": remaining // max(1, per_video),
        "by_provider": today,
    }


# --------------------------------------------------------------------------- providers
def freellmapi_configured(config: dict) -> bool:
    return bool(config.get("FREELLMAPI_API_KEY"))


def _freellmapi_base(config: dict) -> str:
    return (config.get("FREELLMAPI_BASE_URL") or DEFAULT_FREELLMAPI_URL).rstrip("/")


def _clean_answer(text: str, as_json: bool) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    if as_json:
        fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
    return text


def _openai_chat(provider: str, url: str, key: str, model: str, messages: list, as_json: bool,
                 timeout: int, max_tokens: int = None) -> str:
    body = {"model": model, "messages": messages, "stream": False}
    if max_tokens:
        body["max_tokens"] = max_tokens
    r = requests.post(f"{url}/chat/completions", timeout=timeout, json=body,
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    choice = (data.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    text = _clean_answer(message.get("content") or "", as_json)
    if not text:
        raise RuntimeError("empty answer")
    if choice.get("finish_reason") == "length" and (message.get("reasoning") or "") and text in (message.get("reasoning") or ""):
        raise RuntimeError("model ran out of room while thinking")
    if as_json:
        try:
            json.loads(text)
        except ValueError:
            match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
            if not match:
                raise RuntimeError("answer was not JSON")
            json.loads(match.group(1))  # raises when still broken -> next provider
            text = match.group(1)
    usage = data.get("usage") or {}
    tokens = usage.get("total_tokens") or _estimate_tokens(json.dumps(messages), text)
    record_usage(provider, tokens)
    via = data.get("_routed_via") or {}
    logging.info(f"AI text via {provider}" + (f" ({via.get('platform')}/{via.get('model')})" if via else f" ({model})")
                 + f", {tokens} tokens")
    return text


def provider_order(config: dict) -> list:
    raw = config.get("AI_PROVIDER_ORDER") or "freellmapi, omniroute, gemini"
    return [p.strip().lower() for p in str(raw).split(",") if p.strip()]


def smart_chat(config: dict, prompt: str, system_prompt: str = None, as_json: bool = False,
               task: str = "general", timeout: int = 240) -> str:
    """Generate text with the first free provider that answers."""
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    user = prompt
    if as_json:
        user = f"{prompt}\n\nRespond ONLY with valid JSON. No markdown fences, no commentary."
    messages.append({"role": "user", "content": user})

    errors = []
    order = provider_order(config)
    if config.get("TEXT_ENGINE") == FREELLMAPI_ENGINE:
        order = ["freellmapi"]
    strategy = config.get("FREELLMAPI_MODEL") or "auto"
    if task == "creative" and strategy == "auto":
        strategy = config.get("FREELLMAPI_CREATIVE_MODEL") or "auto:smart"
    elif task == "controller" and strategy == "auto":
        strategy = config.get("FREELLMAPI_CONTROLLER_MODEL") or "auto:fast"

    for round_no in range(2):
        if round_no:
            time.sleep(15)
        for provider in order:
            try:
                if provider == "freellmapi" and freellmapi_configured(config):
                    # two tries: the router itself moves to another free model on failure
                    for attempt in range(2):
                        try:
                            return _openai_chat("FreeLLMAPI", _freellmapi_base(config), config["FREELLMAPI_API_KEY"],
                                                strategy if attempt == 0 else "auto", messages, as_json, timeout,
                                                max_tokens=8000)
                        except Exception as e:
                            if attempt:
                                raise
                            logging.warning(f"FreeLLMAPI try 1 failed ({e}); trying again")
                elif provider == "omniroute" and config.get("OMNIROUTE_API_KEY"):
                    from api_clients import omniroute_models
                    base = (config.get("OMNIROUTE_BASE_URL") or "http://127.0.0.1:20128/api/v1").rstrip("/")
                    last = None
                    for model in omniroute_models(config):
                        try:
                            return _openai_chat("OmniRoute", base, config["OMNIROUTE_API_KEY"], model, messages,
                                                as_json, timeout)
                        except Exception as e:
                            last = e
                            logging.warning(f"OmniRoute {model} failed: {e}")
                    if last:
                        raise last
                elif provider == "gemini" and config.get("GEMINI_API_KEY"):
                    return _gemini_chat(config, messages, as_json, timeout)
            except Exception as e:
                record_usage({"freellmapi": "FreeLLMAPI", "omniroute": "OmniRoute"}.get(provider, provider), 0, ok=False)
                errors.append(f"{provider}: {str(e)[:160]}")
                logging.warning(f"Free AI provider {provider} failed: {e}")
    raise RuntimeError("No free AI provider could answer. " + " | ".join(errors[-4:]))


def _gemini_chat(config, messages, as_json, timeout):
    model = config.get("GEMINI_TEXT_MODEL") or "gemini-3.5-flash"
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    user = "\n".join(m["content"] for m in messages if m["role"] == "user")
    body = {"contents": [{"role": "user", "parts": [{"text": user}]}]}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if as_json:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      params={"key": config["GEMINI_API_KEY"]}, json=body, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text = _clean_answer("".join(p.get("text", "") for p in parts), as_json)
    if not text:
        raise RuntimeError("empty answer")
    tokens = (data.get("usageMetadata") or {}).get("totalTokenCount") or _estimate_tokens(user, text)
    record_usage("Gemini", tokens)
    return text


def chat_json(config: dict, prompt: str, system_prompt: str = None, task: str = "general"):
    raw = smart_chat(config, prompt, system_prompt, as_json=True, task=task)
    try:
        return json.loads(raw)
    except ValueError:
        match = re.search(r"(\{.*\}|\[.*\])", raw, re.DOTALL)
        return json.loads(match.group(1)) if match else {}


# --------------------------------------------------------------------------- images
IMAGE_TOKEN_COST = 1500  # counted against the daily budget so picture-heavy days are visible


class ImageRateLimited(RuntimeError):
    """The free picture providers asked us to wait (e.g. keyless Pollinations: 1 picture / 45 s)."""

    def __init__(self, message, wait_seconds=46, interval_seconds=None):
        super().__init__(message)
        self.wait_seconds = wait_seconds            # how long until the next picture is allowed
        self.interval_seconds = interval_seconds or wait_seconds  # the provider's steady pace


def freellmapi_image(config: dict, prompt: str, out_path: str, aspect: str = "16:9", timeout: int = 240) -> str:
    """Draw one picture through FreeLLMAPI. Returns the provider name."""
    if not freellmapi_configured(config):
        raise RuntimeError("FreeLLMAPI is not connected (Settings > Free AI).")
    size = "1024x1792" if aspect.startswith("9:16") else "1024x1024" if aspect.startswith("1:1") else "1792x1024"
    body = {"model": config.get("FREELLMAPI_IMAGE_MODEL") or "auto", "prompt": prompt[:1500], "size": size,
            "response_format": "b64_json", "n": 1}
    r = requests.post(f"{_freellmapi_base(config)}/images/generations", json=body, timeout=timeout,
                      headers={"Authorization": f"Bearer {config['FREELLMAPI_API_KEY']}"})
    if r.status_code != 200:
        record_usage("FreeLLMAPI images", 0, ok=False)
        text = r.text[:400]
        if r.status_code == 429 or re.search(r"FREE_LIMIT|rate.?limit|retry after|too many", text, re.I):
            retry = re.search(r"retry after (\d+)\s*s", text, re.I)
            every = re.search(r"every (\d+) seconds", text, re.I)
            interval = int(every.group(1)) + 2 if every else None
            wait = int(retry.group(1)) + 2 if retry else (interval or 46)
            raise ImageRateLimited(f"picture providers are rate limited: {text[:160]}", wait, interval)
        raise RuntimeError(f"picture failed (HTTP {r.status_code}): {text[:200]}")
    data = r.json()
    item = (data.get("data") or [{}])[0]
    raw = item.get("b64_json")
    if not raw and (item.get("url") or "").startswith("data:"):
        raw = item["url"].split(",", 1)[1]
    if not raw:
        raise RuntimeError("no picture in the answer")
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(raw))
    via = data.get("_routed_via") or {}
    provider = (data.get("provider") or via.get("platform") or r.headers.get("X-Provider")
                or r.headers.get("x-routed-via", "").split("/")[0] or "")
    record_usage("FreeLLMAPI images", IMAGE_TOKEN_COST, kind="image")
    return provider


# --------------------------------------------------------------------------- picture engines
# Tried in this order (PICTURE_PROVIDERS in config.json changes it):
#   flux_space   FLUX.1-schnell on its public Hugging Face Space. No key needed, sharp 1344x768 pictures in a few
#                seconds. Hugging Face gives every visitor a daily amount of free GPU time; a free Hugging Face
#                token (HF_TOKEN) raises it.
#   freellmapi   whatever picture keys were added to FreeLLMAPI (Cloudflare, Pollinations, ...)
#   pollinations keyless "sana": small soft pictures, one every 45 s. Last resort.
DEFAULT_PICTURE_PROVIDERS = "flux_space, freellmapi, pollinations"
DEFAULT_FLUX_SPACE = "black-forest-labs/FLUX.1-schnell"
PICTURE_ENGINE_NAMES = {
    "flux_space": "FLUX (sharp)", "freellmapi": "FreeLLMAPI picture keys", "pollinations": "Pollinations basic (free)"}
_space_info = {}           # space url -> (fetched_at, [parameter names])
_provider_pause = {}       # provider -> (until timestamp, reason)
_pause_lock = threading.Lock()


def picture_providers(config: dict) -> list:
    raw = config.get("PICTURE_PROVIDERS") or DEFAULT_PICTURE_PROVIDERS
    order = [p.strip().lower() for p in str(raw).split(",") if p.strip()]
    return [p for p in order if p in PICTURE_ENGINE_NAMES] or ["flux_space", "pollinations"]


def _pause_file():
    from server.core.security import DATA_DIR
    return os.path.join(str(DATA_DIR), "picture_pauses.json")


def _load_pauses():
    """Pauses survive a restart, so the page does not promise sharp pictures that are not available."""
    if _provider_pause.get("__loaded__"):
        return
    _provider_pause["__loaded__"] = (0, "")
    try:
        with open(_pause_file(), "r", encoding="utf-8") as f:
            for provider, (until, reason) in (json.load(f) or {}).items():
                if provider in PICTURE_ENGINE_NAMES and float(until) > time.time():
                    _provider_pause[provider] = (float(until), str(reason)[:200])
    except (OSError, ValueError, TypeError):
        pass


def _store_pauses():
    try:
        with open(_pause_file(), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in _provider_pause.items() if k != "__loaded__" and v[0] > time.time()}, f)
    except OSError:
        pass


def _paused(provider: str) -> str:
    with _pause_lock:
        _load_pauses()
        until, reason = _provider_pause.get(provider, (0, ""))
    return reason if time.time() < until else ""


def _pause(provider: str, seconds: float, reason: str):
    with _pause_lock:
        _load_pauses()
        _provider_pause[provider] = (time.time() + seconds, reason[:200])
        _store_pauses()
    logging.warning(f"Picture engine '{provider}' paused for {int(seconds / 60)} min: {reason[:200]}")


def unpause(provider):
    """Forget a pause, e.g. after the user added a token."""
    with _pause_lock:
        _load_pauses()
        _provider_pause.pop(provider, None)
        _store_pauses()


def _picture_size(aspect: str, provider: str):
    tall, square = str(aspect).startswith("9:16"), str(aspect).startswith("1:1")
    if provider == "flux_space":
        return (768, 1344) if tall else (1024, 1024) if square else (1344, 768)
    return (576, 1024) if tall else (1024, 1024) if square else (1024, 576)


def _space_url(config: dict) -> str:
    space = (config.get("FLUX_SPACE") or DEFAULT_FLUX_SPACE).strip().strip("/")
    if space.startswith("http"):
        return space.rstrip("/")
    return "https://" + re.sub(r"[^a-z0-9-]+", "-", space.lower()).strip("-") + ".hf.space"


def flux_space_image(config: dict, prompt: str, out_path: str, aspect: str = "16:9", seed: int = 0, timeout: int = 150):
    """One picture from the public FLUX.1-schnell Space (Gradio API)."""
    base = _space_url(config) + "/gradio_api"
    headers = {"User-Agent": "AIContentStudio/2.0"}
    if config.get("HF_TOKEN"):
        headers["Authorization"] = f"Bearer {config['HF_TOKEN']}"
    cached = _space_info.get(base)
    if not cached or time.time() - cached[0] > 3600:
        info = requests.get(f"{base}/info", headers=headers, timeout=25)
        info.raise_for_status()
        params = (info.json().get("named_endpoints") or {}).get("/infer", {}).get("parameters") or []
        names = [p.get("parameter_name") for p in params]
        if "prompt" not in names:
            raise RuntimeError("the picture Space changed its controls")
        _space_info[base] = cached = (time.time(), names)
    width, height = _picture_size(aspect, "flux_space")
    values = {"prompt": prompt[:1800], "seed": int(seed) % 2147483647, "randomize_seed": not seed, "width": width,
              "height": height, "num_inference_steps": 4}
    start = requests.post(f"{base}/call/infer", headers=headers, timeout=40,
                          json={"data": [values.get(n) for n in cached[1]]})
    if start.status_code != 200:
        raise RuntimeError(f"HTTP {start.status_code}: {start.text[:160]}")
    event_id = start.json().get("event_id")
    event, url, error = None, None, ""
    with requests.get(f"{base}/call/infer/{event_id}", headers=headers, stream=True, timeout=timeout) as stream:
        for line in stream.iter_lines(decode_unicode=True):
            if not line:
                continue
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
                if event == "complete":
                    first = (json.loads(data) or [None])[0]
                    url = first.get("url") if isinstance(first, dict) else first
                    break
                if event == "error":
                    error = data or "the Space reported an error"
                    break
    if not url:
        text = error or "no picture came back"
        if text.strip() in ("null", "None", ""):
            # the Space hides the reason; in practice this is the daily free allowance
            text = "the free daily allowance is used up (quota)"
        if re.search(r"quota|exceeded|unlogged|sign ?up|log ?in|too many|rate", text, re.I):
            wait = re.search(r"(\d+):(\d\d):(\d\d)", text)
            seconds = (int(wait.group(1)) * 3600 + int(wait.group(2)) * 60 + int(wait.group(3)) + 30) if wait else 3600
            _pause("flux_space", min(seconds, 6 * 3600), "today's free GPU time on Hugging Face is used up"
                   + ("" if config.get("HF_TOKEN") else " (a free Hugging Face token gives more)"))
        raise RuntimeError(f"FLUX Space: {text[:200]}")
    img = requests.get(url, headers=headers, timeout=90)
    if not img.ok or len(img.content) < 3000:
        raise RuntimeError("FLUX Space: the picture could not be downloaded")
    with open(out_path, "wb") as f:
        f.write(img.content)
    record_usage("FLUX pictures", IMAGE_TOKEN_COST, kind="image")
    return "flux_space"


def pollinations_image(config: dict, prompt: str, out_path: str, aspect: str = "16:9", seed: int = 0, timeout: int = 120):
    """Keyless Pollinations (basic quality, one picture every 45 s per network)."""
    from urllib.parse import quote
    width, height = _picture_size(aspect, "pollinations")
    params = {"width": width, "height": height, "nologo": "true", "enhance": "false", "seed": int(seed) or 1}
    headers = {}
    if config.get("POLLINATIONS_TOKEN"):
        headers["Authorization"] = f"Bearer {config['POLLINATIONS_TOKEN']}"
        params["model"] = config.get("POLLINATIONS_MODEL") or "flux"
    r = requests.get("https://image.pollinations.ai/prompt/" + quote(prompt[:900]), params=params, headers=headers,
                     timeout=timeout)
    if "image" not in r.headers.get("content-type", ""):
        text = r.text[:300]
        if r.status_code in (402, 429, 503) or re.search(r"FREE_LIMIT|limit|retry after", text, re.I):
            retry = re.search(r"retry after (\d+)\s*s", text, re.I)
            every = re.search(r"every (\d+) seconds", text, re.I)
            interval = int(every.group(1)) + 2 if every else 47
            raise ImageRateLimited(f"Pollinations asks to wait: {text[:120]}", int(retry.group(1)) + 2 if retry else interval, interval)
        raise RuntimeError(f"Pollinations HTTP {r.status_code}: {text[:160]}")
    with open(out_path, "wb") as f:
        f.write(r.content)
    record_usage("Pollinations pictures", IMAGE_TOKEN_COST, kind="image")
    return "pollinations"


def draw_picture(config: dict, prompt: str, out_path: str, aspect: str = "16:9", seed: int = 0, only: str = "",
                 skip=()) -> str:
    """Draw one picture with the best engine that answers. Returns the engine name.
    Raises ImageRateLimited when the only engine left asks to wait. skip: engines not to use this time."""
    errors, limited = [], None
    for provider in ([only] if only else [p for p in picture_providers(config) if p not in skip]):
        reason = _paused(provider)
        if reason:
            errors.append(f"{provider}: {reason}")
            continue
        try:
            if provider == "flux_space":
                return flux_space_image(config, prompt, out_path, aspect, seed)
            if provider == "freellmapi":
                if not freellmapi_configured(config):
                    continue
                return freellmapi_image(config, prompt, out_path, aspect) or "freellmapi"
            if provider == "pollinations":
                return pollinations_image(config, prompt, out_path, aspect, seed)
        except ImageRateLimited as e:
            limited = limited or e
            errors.append(f"{provider}: rate limited")
        except Exception as e:
            errors.append(f"{provider}: {str(e)[:140]}")
            logging.warning(f"Picture engine {provider} failed: {e}")
            if provider == "freellmapi" and re.search(r"All image providers failed|HTTP 400", str(e)):
                _pause("freellmapi", 1800, "no working picture key in FreeLLMAPI")
            elif provider == "flux_space" and not _paused("flux_space") and re.search(r"HTTP 5\d\d|changed its controls", str(e)):
                _pause("flux_space", 600, "the FLUX Space is not answering")
    if limited:
        raise limited
    raise RuntimeError("No picture engine answered. " + " | ".join(errors[-3:]))


def picture_engine_status(config: dict) -> dict:
    """For the page: which engine draws the pictures right now, and how good it is."""
    order = picture_providers(config)
    active = next((p for p in order if not _paused(p) and (p != "freellmapi" or freellmapi_configured(config))), "")
    quality = {"flux_space": "high", "freellmapi": "depends on your keys", "pollinations": "basic"}.get(active, "none")
    if active == "flux_space" and not config.get("HF_TOKEN"):
        quality = "limited"   # sharp, but only a few pictures per day without a token
    if active == "pollinations" and config.get("POLLINATIONS_TOKEN"):
        quality = "good"
    return {"order": order, "active": active, "active_name": PICTURE_ENGINE_NAMES.get(active, "none"),
            "quality": quality, "hf_token_set": bool(config.get("HF_TOKEN")),
            "paused": {p: _paused(p) for p in order if _paused(p)}}


_VISION_TURN = threading.Lock()
_VISION_GAP = 2.0           # seconds between two questions to the free vision models
_vision_last = [0.0]
_vision_rest = {}           # route name -> time until which it is skipped after a failure
_vision_fails = [0]         # questions in a row that no route answered
_vision_down = [0.0]        # time until which the checker is taken as down
_LOOSE_PAIR = re.compile(r'"(\w+)"\s*:\s*(true|false|null|-?\d+(?:\.\d+)?|"(?:[^"\\]|\\.)*"?)', re.I)


def _loose_json(text: str) -> dict:
    """The "key": value pairs of an answer that is not valid JSON, most often because the model ran out of room
    in the middle of the last text value ('{"best": 6, "reason": "stunning view'). {} when nothing is readable."""
    out = {}
    for key, raw in _LOOSE_PAIR.findall(text or ""):
        low = raw.lower()
        if low in ("true", "false"):
            out.setdefault(key, low == "true")
        elif low == "null":
            out.setdefault(key, None)
        elif raw.startswith('"'):
            out.setdefault(key, raw.strip('"'))
        else:
            out.setdefault(key, float(raw) if "." in raw else int(raw))
    return out


def vision_routes(config: dict) -> list:
    """The free vision models that can check a picture, best first: [(name, base url, key, model)]."""
    routes = []
    if freellmapi_configured(config):
        routes.append(("FreeLLMAPI", _freellmapi_base(config), config["FREELLMAPI_API_KEY"], "auto"))
    if config.get("OMNIROUTE_API_KEY"):
        from api_clients import omniroute_models
        base = (config.get("OMNIROUTE_BASE_URL") or "http://127.0.0.1:20128/api/v1").rstrip("/")
        for model in omniroute_models(config):
            if "gemini" in model.lower():       # the models of that list that can see pictures
                routes.append((f"OmniRoute {model}", base, config["OMNIROUTE_API_KEY"], model))
    return routes


def vision_configured(config: dict) -> bool:
    return bool(vision_routes(config))


def _vision_json(config: dict, question: str, jpeg: bytes, max_tokens: int = 1500, need: tuple = ()) -> dict:
    """Ask a free vision model one question about one picture; the answer must be a JSON object.
    need: the keys the answer must have. A cut-off answer is still used when those keys are readable.

    Free models are busy now and then. Every route is tried, a route that just failed rests for a while, and the
    whole round is repeated twice. When nothing answers two questions in a row the checker is taken as down for
    ten minutes, so that a video is not held up by one slow retry per picture."""
    if time.time() < _vision_down[0]:
        raise RuntimeError("vision check failed (the free vision models did not answer; pausing the checker)")
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    messages = [{"role": "user", "content": [{"type": "text", "text": question},
                                             {"type": "image_url", "image_url": {"url": url}}]}]
    routes = vision_routes(config)
    if not routes:
        raise RuntimeError("vision check failed (no free vision model is connected)")
    last_error = ""
    for round_no, wait in enumerate([5, 15, 0]):
        for name, base, key, model in routes:
            if time.time() < _vision_rest.get(name, 0) and len(routes) > 1:
                continue
            with _VISION_TURN:  # one question at a time and a breath between them keeps the free models answering
                gap = _VISION_GAP - (time.time() - _vision_last[0])
                if gap > 0:
                    time.sleep(gap)
                try:
                    r = requests.post(f"{base}/chat/completions", timeout=60,
                                      json={"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False},
                                      headers={"Authorization": f"Bearer {key}"})
                except requests.RequestException as e:
                    r, last_error = None, f"{name}: no answer ({str(e)[:100]})"
                _vision_last[0] = time.time()
            if r is None or r.status_code != 200:
                if r is not None:
                    last_error = f"{name}: HTTP {r.status_code}: {r.text[:120]}"
                _vision_rest[name] = time.time() + 90
                continue
            try:
                data = r.json()
            except ValueError:
                last_error = f"{name}: unreadable answer"
                continue
            text = _clean_answer(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "", True)
            match = re.search(r"\{.*\}", text, re.DOTALL)
            try:
                found = json.loads(match.group(0) if match else text)
            except ValueError:
                found = _loose_json(text)
            if isinstance(found, dict) and found and all(k in found for k in need):
                _vision_fails[0] = 0
                record_usage(f"{name.split()[0]} vision", (data.get("usage") or {}).get("total_tokens") or 800)
                return found
            last_error = f"{name}: unreadable answer: {text[:80]!r}"
        if wait:
            time.sleep(wait)
    _vision_fails[0] += 1
    if _vision_fails[0] >= 2:
        _vision_down[0] = time.time() + 600
        _vision_fails[0] = 0
        logging.warning("The free vision models did not answer twice in a row: the Picture Checker rests for 10 minutes.")
    raise RuntimeError(f"vision check failed ({last_error})")


def vision_check(config: dict, image_path: str, topic: str, scene: str = "", kids: bool = False) -> dict:
    """Ask a free vision model whether a picture is safe and really shows what the scene is about.
    Returns {"safe", "matches", "abstract", "ugly": bool, "reason": str} or raises when no model answers.
    A picture is good for the video only when it is safe, matches, and is neither abstract nor ugly: see picture_ok()."""
    from PIL import Image
    import io
    with Image.open(image_path) as im:
        im = im.convert("RGB")
        im.thumbnail((448, 448))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
    audience = "young children" if kids else "a general audience"
    unsafe = ("false if any nudity, sexy or suggestive body poses, gore, violence, horror, weapons, drugs, or anything "
              "not fine for children" if kids else
              "false if any nudity, sexual or suggestive content, gore, graphic injury or death, cruelty, hate symbols "
              "or drug use. Documentary, historic or scientific pictures that fit the topic (for example a rocket, a "
              "storm, an explosion test, a volcano, a predator, a machine) are safe when no victims are shown")
    question = (f"This picture is for an illustrated educational video for {audience}. Video topic: {topic}. "
                f"This scene should show: {scene[:300]}. Answer ONLY JSON: "
                '{"safe": true/false (' + unsafe + '), "matches": true/false (true only if the MAIN '
                'SUBJECT of the scene is clearly recognisable in the picture; small details, colours and framing may '
                'differ. false if it shows something else, for example only faces or people when the scene is about '
                'an object, an animal, a place or space), "abstract": true/false (only shapes/blur, nothing '
                'recognisable), "ugly": true/false (the main subject is badly deformed, melted, smeared or '
                'broken-looking), "reason": "max 12 words"}')
    verdict = _vision_json(config, question, buf.getvalue(), need=("safe", "matches"))
    return {"safe": bool(verdict.get("safe")), "matches": bool(verdict.get("matches")),
            "abstract": bool(verdict.get("abstract")), "ugly": bool(verdict.get("ugly")),
            "reason": str(verdict.get("reason") or "")[:120]}


def picture_ok(verdict: dict) -> bool:
    """Is a checked picture good enough to be shown? (A check that could not run counts as fine.)"""
    if verdict.get("unchecked"):
        return bool(verdict.get("safe", True))
    return bool(verdict.get("safe") and verdict.get("matches") and not verdict.get("abstract") and not verdict.get("ugly"))


def vision_pick(config: dict, sheet_jpeg: bytes, count: int, topic: str, want: str, kids: bool = False,
                says: str = "") -> dict:
    """Choose the best of several numbered candidate photos (one sheet). Returns {"best": 1..count or 0, "reason"}.
    want: the subject the photo must show. says: what the narrator says meanwhile (context only)."""
    audience = ("It is for young children: nothing scary, sad, violent or adult. " if kids else
                "It is for a general audience: no nudity, gore or graphic injury; documentary or scientific photos "
                "that fit the topic (an explosion test, a storm, a predator, a machine) are fine. ")
    context = f'(The narrator says meanwhile: "{says[:240]}". A good real photo of the subject is enough; it does ' \
              f"not have to show everything that is said.) " if says else ""
    question = (f"The image is a sheet of {count} numbered candidate photos for ONE scene of a video about: {topic}. "
                f"The photo must clearly show this subject: {want[:200]}. {context}{audience}"
                "Choose the single best photo. It must clearly show that subject, look good as a large picture "
                "(sharp, well lit, striking). The subject must be big and easy to see: not a tiny "
                "dot or a far-away speck in a mostly empty photo. The photo must also fit the place and situation "
                "of the video: do not choose a photo from another setting just because it matches a word (for "
                "example an astronaut holding a water bubble in a space station for a scene about the deep sea). "
                "Do not choose photos that are mostly text, a diagram, a chart, a screenshot, a collage, a logo, a "
                "false-colour measurement map, a picture with missing blocks or stripes, or that have a big "
                "watermark. NEVER choose a photo in which a real person can be recognised as the main thing: no "
                "portraits, no speakers at an event, no posed people, no faces close to the camera, whatever the "
                "subject is. People who are small, far away, seen from behind or only partly in the photo are fine. "
                "Prefer photos without a prominent brand name. "
                'Answer ONLY JSON: {"best": <its number, or 0 if none of them fits>, "reason": "max 10 words"}')
    verdict = _vision_json(config, question, sheet_jpeg, need=("best",))
    try:
        best = int(verdict.get("best") or 0)
    except (TypeError, ValueError):
        best = 0
    return {"best": best if 0 <= best <= count else 0, "reason": str(verdict.get("reason") or "")[:120]}


# --------------------------------------------------------------------------- status / admin
def provider_status(config: dict) -> dict:
    status = {}
    if freellmapi_configured(config):
        try:
            r = requests.get(_freellmapi_base(config).rsplit("/v1", 1)[0] + "/api/ping", timeout=5)
            ok = r.status_code == 200
            month = {}
            u = requests.get(f"{_freellmapi_base(config)}/usage", timeout=8,
                             headers={"Authorization": f"Bearer {config['FREELLMAPI_API_KEY']}"})
            if u.status_code == 200:
                month = u.json()
            status["freellmapi"] = {"connected": ok, "month_tokens": month.get("tokens"),
                                    "month_requests": month.get("requests")}
        except requests.RequestException as e:
            status["freellmapi"] = {"connected": False, "error": str(e)[:120]}
    else:
        status["freellmapi"] = {"connected": False, "error": "No FreeLLMAPI key in Settings"}
    status["omniroute"] = {"connected": bool(config.get("OMNIROUTE_API_KEY"))}
    status["gemini"] = {"connected": bool(config.get("GEMINI_API_KEY"))}
    return status


class FreeLLMAPIAdmin:
    """Small client for the FreeLLMAPI dashboard API (adding provider keys from the studio)."""

    def __init__(self, config: dict):
        self.base = _freellmapi_base(config).rsplit("/v1", 1)[0]
        self.email = config.get("FREELLMAPI_ADMIN_EMAIL") or ""
        self.password = config.get("FREELLMAPI_ADMIN_PASSWORD") or ""
        self._token = None

    def _login(self):
        if not self.email or not self.password:
            raise RuntimeError("FreeLLMAPI admin login is not saved in Settings.")
        r = requests.post(f"{self.base}/api/auth/login", json={"email": self.email, "password": self.password}, timeout=15)
        if r.status_code != 200:
            raise RuntimeError(f"FreeLLMAPI login failed (HTTP {r.status_code})")
        self._token = r.json().get("token")

    def _call(self, method, path, **kw):
        if not self._token:
            self._login()
        r = requests.request(method, f"{self.base}{path}", timeout=60,
                             headers={"Authorization": f"Bearer {self._token}"}, **kw)
        if r.status_code == 401:
            self._login()
            r = requests.request(method, f"{self.base}{path}", timeout=60,
                                 headers={"Authorization": f"Bearer {self._token}"}, **kw)
        return r

    def list_keys(self) -> list:
        r = self._call("GET", "/api/keys")
        r.raise_for_status()
        return [{"id": k["id"], "platform": k["platform"], "label": k.get("label", ""), "status": k.get("status"),
                 "enabled": k.get("enabled"), "keyless": k.get("keyless", False), "masked": k.get("maskedKey"),
                 "month_tokens": (k.get("monthlyUsage") or {}).get("tokens", 0)} for k in r.json()]

    def add_key(self, platform: str, key: str, label: str = "studio") -> dict:
        r = self._call("POST", "/api/keys", json={"platform": platform, "key": key, "label": label})
        if r.status_code not in (200, 201):
            try:
                msg = r.json().get("error", {}).get("message")
            except ValueError:
                msg = r.text[:200]
            raise RuntimeError(msg or f"HTTP {r.status_code}")
        data = r.json()
        try:
            self._call("POST", f"/api/health/check/{data.get('id')}")
        except requests.RequestException:
            pass
        return data

    def delete_key(self, key_id: int):
        r = self._call("DELETE", f"/api/keys/{int(key_id)}")
        if r.status_code not in (200, 204):
            raise RuntimeError(f"HTTP {r.status_code}")
