"""
server/core/model_gateway.py

v3.0 Multi-Model AI Gateway supporting:
- Google Gemini (native systemInstruction, JSON mode, Google Search Grounding, Multimodal)
- Anthropic Claude
- OpenAI / OpenRouter / OpenAI-compatible APIs
- WaveSpeed LLM
- Local Ollama inference

Features:
- Task-aware smart routing (fast vs reasoning vs creative vs grounded vs multimodal)
- Automated provider failover with error isolation
- Real-time token usage & estimated USD cost ledger
- Robust structured JSON extraction
"""

import os
import re
import json
import time
import base64
import hashlib
import sqlite3
import logging
import threading
import requests
from datetime import datetime
from typing import Dict, Any, Optional, List
from config import load_config, default_openai_model, OPENAI_API_BASE_URL, OPENAI_DEFAULT_MODEL
from server.core.security import DATA_DIR


# Rough per-1M token pricing (input, output) in USD for transparent studio budgeting
MODEL_PRICING_USD_PER_1M: Dict[str, tuple[float, float]] = {
    "gemini-flash-latest": (0.15, 0.60),
    "gemini-3.8-flash": (0.15, 0.60),
    "gemini-pro-latest": (1.25, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-5-mini": (0.25, 2.00),
    "gpt-5": (1.25, 10.00),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "claude-sonnet-5-6": (3.00, 15.00),
    "claude-haiku-5-5": (0.80, 4.00),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    "openai/gpt-oss-120b": (0.0, 0.0),
    "qwen/qwen3.8-27b": (0.0, 0.0),
    "llama-3.3-70b-versatile": (0.0, 0.0),
    "meta-llama/llama-3.3-70b-instruct": (0.20, 0.60),
    "local": (0.0, 0.0),
}

# Task tiers: controls default model selection & temperature hints
TASK_PROFILES: Dict[str, Dict[str, Any]] = {
    "research": {"tier": "grounded", "temperature": 0.3, "use_search": True},
    "trend": {"tier": "grounded", "temperature": 0.4, "use_search": True},
    "strategy": {"tier": "reasoning", "temperature": 0.6, "use_search": False},
    "creative": {"tier": "creative", "temperature": 0.8, "use_search": False},
    "packaging": {"tier": "creative", "temperature": 0.75, "use_search": False},
    "qa": {"tier": "reasoning", "temperature": 0.2, "use_search": False},
    "timeline": {"tier": "fast", "temperature": 0.2, "use_search": False},
    "director": {"tier": "fast", "temperature": 0.3, "use_search": False},
    "repurpose": {"tier": "creative", "temperature": 0.7, "use_search": False},
    "vision": {"tier": "multimodal", "temperature": 0.3, "use_search": False},
    "general": {"tier": "fast", "temperature": 0.7, "use_search": False},
}


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def _estimate_cost(model_name: str, input_tokens: int, output_tokens: int) -> float:
    m = (model_name or "").lower()
    in_rate, out_rate = (0.15, 0.60)
    for key, rates in MODEL_PRICING_USD_PER_1M.items():
        if key in m:
            in_rate, out_rate = rates
            break
    return round((input_tokens * in_rate + output_tokens * out_rate) / 1_000_000.0, 6)


class BaseModelProvider:
    def __init__(self, name: str, model_name: str = "unknown"):
        self.name = name
        self.model_name = model_name

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None, **kwargs) -> str:
        raise NotImplementedError

    def generate_multimodal(
        self,
        prompt: str,
        media_paths: List[str],
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> str:
        """Default fallback for text-only providers."""
        return self.generate_text(prompt, system_prompt=system_prompt, **kwargs)

    def supports_multimodal(self) -> bool:
        return False

    def supports_search_grounding(self) -> bool:
        return False

    def is_available(self) -> bool:
        return True


class GeminiProvider(BaseModelProvider):
    def __init__(self, api_key: str, model_name: str = "gemini-flash-latest", reasoning_model: str = "gemini-pro-latest"):
        super().__init__("Gemini", model_name=model_name)
        self.api_key = api_key
        self.reasoning_model = reasoning_model

    def is_available(self) -> bool:
        return bool(self.api_key)

    def supports_multimodal(self) -> bool:
        return True

    def supports_search_grounding(self) -> bool:
        return True

    def _select_model(self, kwargs: Dict[str, Any]) -> str:
        tier = kwargs.get("tier", "fast")
        if tier == "reasoning" and self.reasoning_model:
            return self.reasoning_model
        return kwargs.get("model_override") or self.model_name

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None, **kwargs) -> str:
        model = self._select_model(kwargs)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"

        gen_config: Dict[str, Any] = {
            "temperature": kwargs.get("temperature", 0.7),
            "maxOutputTokens": kwargs.get("max_tokens", 4096),
        }
        if kwargs.get("json_mode"):
            gen_config["responseMimeType"] = "application/json"

        body: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        # Enable native Google Search Grounding when requested (and not in strict JSON mode,
        # since some Gemini endpoints disallow responseMimeType + google_search simultaneously)
        if kwargs.get("use_search") and not kwargs.get("json_mode"):
            body["tools"] = [{"google_search": {}}]

        res = requests.post(url, json=body, timeout=60)
        if res.status_code != 200 and model != self.model_name:
            # Automatic downgrade from reasoning model to fast model on quota/model errors
            fallback_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent?key={self.api_key}"
            res = requests.post(fallback_url, json=body, timeout=60)
        if res.status_code != 200:
            raise Exception(f"Gemini API returned {res.status_code}: {res.text[:300]}")

        data = res.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise Exception("Gemini returned empty candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        if not parts:
            raise Exception("Gemini candidate content empty.")
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        return text

    def generate_multimodal(
        self,
        prompt: str,
        media_paths: List[str],
        system_prompt: Optional[str] = None,
        **kwargs
    ) -> str:
        model = kwargs.get("model_override") or self.model_name
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"

        parts: List[Dict[str, Any]] = []
        for path in media_paths[:6]:
            if not path or not os.path.exists(path):
                continue
            ext = os.path.splitext(path)[1].lower()
            mime = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".mp3": "audio/mpeg",
                ".wav": "audio/wav",
                ".mp4": "video/mp4",
            }.get(ext, "image/jpeg")
            with open(path, "rb") as f:
                raw = f.read()
            if len(raw) > 12 * 1024 * 1024:
                continue
            parts.append({
                "inline_data": {
                    "mime_type": mime,
                    "data": base64.b64encode(raw).decode("ascii")
                }
            })
        parts.append({"text": prompt})

        gen_config: Dict[str, Any] = {
            "temperature": kwargs.get("temperature", 0.4),
            "maxOutputTokens": kwargs.get("max_tokens", 4096),
        }
        if kwargs.get("json_mode"):
            gen_config["responseMimeType"] = "application/json"

        body: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": gen_config,
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        res = requests.post(url, json=body, timeout=90)
        if res.status_code != 200:
            raise Exception(f"Gemini Multimodal API returned {res.status_code}: {res.text[:300]}")
        data = res.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise Exception("Gemini multimodal returned empty candidates.")
        out_parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in out_parts if isinstance(p, dict))


class AnthropicProvider(BaseModelProvider):
    def __init__(self, api_key: str, model_name: str = "claude-sonnet-5-6"):
        super().__init__("Anthropic Claude", model_name=model_name)
        self.api_key = api_key

    def is_available(self) -> bool:
        return bool(self.api_key)

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None, **kwargs) -> str:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "max_tokens": kwargs.get("max_tokens", 4096),
            "temperature": kwargs.get("temperature", 0.7),
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt

        res = requests.post(url, json=payload, headers=headers, timeout=60)
        if res.status_code != 200:
            raise Exception(f"Anthropic API returned {res.status_code}: {res.text[:300]}")
        data = res.json()
        blocks = data.get("content", [])
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")


class _DefaultOpenAIModel:
    """Distinguish an omitted model from explicitly configured values."""


class OpenAICompatibleProvider(BaseModelProvider):
    def __init__(
        self,
        api_key: str,
        base_url: str = OPENAI_API_BASE_URL,
        model_name: str | _DefaultOpenAIModel = _DefaultOpenAIModel(),
        provider_label: str = "OpenAI-Compatible",
    ):
        if isinstance(model_name, _DefaultOpenAIModel):
            model_name = default_openai_model(base_url, compatible_default="gpt-4o-mini")
        super().__init__(provider_label, model_name=model_name)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def is_available(self) -> bool:
        return bool(self.api_key)

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None, **kwargs) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens", 4096),
        }
        # Native Luna uses the modern completion cap; disable hidden reasoning
        # to preserve temperature control and the existing output budget.
        # Keep the request contracts of compatible endpoints and other models.
        if self.base_url == OPENAI_API_BASE_URL and self.model_name == OPENAI_DEFAULT_MODEL:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
            payload["reasoning_effort"] = "none"
        if kwargs.get("json_mode") and "openai.com" in self.base_url:
            payload["response_format"] = {"type": "json_object"}

        res = requests.post(url, json=payload, headers=headers, timeout=60)
        if res.status_code != 200:
            raise Exception(f"{self.name} API returned {res.status_code}: {res.text[:300]}")
        data = res.json()
        choices = data.get("choices", [])
        if not choices:
            raise Exception(f"{self.name} returned no choices.")
        return choices[0].get("message", {}).get("content", "")


class OllamaProvider(BaseModelProvider):
    def __init__(self, base_url: str = "http://localhost:11434", model_name: str = "llama3"):
        super().__init__("Ollama (Local)", model_name=model_name)
        self.base_url = base_url.rstrip("/")

    def is_available(self) -> bool:
        try:
            res = requests.get(f"{self.base_url}/api/tags", timeout=2)
            return res.status_code == 200
        except Exception:
            return False

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None, **kwargs) -> str:
        url = f"{self.base_url}/api/generate"
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "prompt": prompt,
            "system": system_prompt or "",
            "stream": False,
        }
        if kwargs.get("json_mode"):
            payload["format"] = "json"
        res = requests.post(url, json=payload, timeout=90)
        if res.status_code != 200:
            raise Exception(f"Ollama returned {res.status_code}: {res.text[:300]}")
        return res.json().get("response", "")


class _SQLiteResponseCache:
    """FrugalGPT-style persistent response cache so repeated prompts cost $0 and 0ms."""
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        try:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS llm_cache (
                        cache_key TEXT PRIMARY KEY,
                        task TEXT,
                        provider TEXT,
                        response TEXT,
                        saved_usd REAL DEFAULT 0.0,
                        created_at REAL
                    )"""
                )
        except Exception as e:
            logging.debug(f"[ModelGateway] Cache init skipped: {e}")

    @staticmethod
    def make_key(task: str, system_prompt: Optional[str], prompt: str, json_mode: bool) -> str:
        raw = f"{task}|{int(json_mode)}|{system_prompt or ''}|{prompt}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str, ttl_sec: int = 86400) -> Optional[str]:
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    row = conn.execute(
                        "SELECT response, created_at FROM llm_cache WHERE cache_key = ?",
                        (key,),
                    ).fetchone()
                    if row and (time.time() - float(row[1])) <= ttl_sec:
                        return str(row[0])
            except Exception:
                return None
        return None

    def set(self, key: str, task: str, provider: str, response: str, est_cost: float = 0.0):
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute(
                        """INSERT OR REPLACE INTO llm_cache
                           (cache_key, task, provider, response, saved_usd, created_at)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (key, task, provider, response, est_cost, time.time()),
                    )
            except Exception as e:
                logging.debug(f"[ModelGateway] Cache write skipped: {e}")


def _compress_prompt(text: str) -> str:
    """FrugalGPT prompt adaptation: trims redundant whitespace/blank lines to cut token spend."""
    if not text:
        return text
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class ModelGateway:
    def __init__(self, config: Optional[Dict[str, Any]] = None, cache_path: Optional[str] = None):
        self._has_explicit_config = config is not None
        self.config = config or load_config()
        self._lock = threading.Lock()
        self._usage_log: List[Dict[str, Any]] = []
        self._cache_hits: int = 0
        self._estimated_savings_usd: float = 0.0
        self._cache = _SQLiteResponseCache(cache_path or str(DATA_DIR / "llm_cache.db"))
        self._init_providers()

    def refresh_config(self):
        """Reloads config.json dynamically unless a custom config/mock provider was injected."""
        if self._has_explicit_config:
            return
        if "mock" in getattr(self, "providers", {}):
            return
        self.config = load_config()
        self._init_providers()

    def _init_providers(self):
        gemini_key = self.config.get("GEMINI_API_KEY", "")
        groq_key = self.config.get("GROQ_API_KEY", "")
        openai_key = self.config.get("OPENAI_API_KEY", "")
        openai_base_url = self.config.get("OPENAI_BASE_URL", OPENAI_API_BASE_URL)
        anthropic_key = self.config.get("ANTHROPIC_API_KEY", "")
        openrouter_key = self.config.get("OPENROUTER_API_KEY", "")
        wavespeed_key = self.config.get("WAVESPEED_API_KEY") or self.config.get("WAVESPEED_AI_KEY") or ""
        ollama_url = self.config.get("OLLAMA_BASE_URL", "http://localhost:11434")
        ollama_model = self.config.get("OLLAMA_MODEL", "llama3")

        self.providers: Dict[str, BaseModelProvider] = {
            "gemini": GeminiProvider(
                gemini_key,
                model_name=self.config.get("GEMINI_MODEL", "gemini-flash-latest"),
                reasoning_model=self.config.get("GEMINI_REASONING_MODEL", "gemini-pro-latest"),
            ),
            "groq": OpenAICompatibleProvider(
                api_key=groq_key,
                base_url="https://api.groq.com/openai/v1",
                model_name=self.config.get("GROQ_MODEL", "openai/gpt-oss-120b"),
                provider_label="Groq (Free Fast)",
            ),
            "anthropic": AnthropicProvider(
                anthropic_key,
                model_name=self.config.get("ANTHROPIC_MODEL", "claude-sonnet-5-6"),
            ),
            "openrouter": OpenAICompatibleProvider(
                api_key=openrouter_key,
                base_url="https://openrouter.ai/api/v1",
                model_name=self.config.get("OPENROUTER_MODEL", "google/gemini-2.5-flash"),
                provider_label="OpenRouter",
            ),
            "wavespeed": OpenAICompatibleProvider(
                api_key=wavespeed_key,
                base_url="https://llm.wavespeed.ai/v1",
                model_name=self.config.get("WAVESPEED_TEXT_MODEL", "meta-llama/llama-3.3-70b-instruct"),
                provider_label="WaveSpeed LLM",
            ),
            "openai": OpenAICompatibleProvider(
                api_key=openai_key,
                base_url=openai_base_url,
                model_name=self.config.get("OPENAI_MODEL", default_openai_model(openai_base_url)),
                provider_label="OpenAI",
            ),
            "ollama": OllamaProvider(base_url=ollama_url, model_name=ollama_model),
        }

    def get_preferred_order(self, task: str = "general") -> List[str]:
        profile = TASK_PROFILES.get(task, TASK_PROFILES["general"])
        tier = profile["tier"]
        engine_pref = self.config.get("TEXT_ENGINE", "Gemini API").lower()
        local_first = bool(self.config.get("LOCAL_FIRST_MODE", False))

        # FrugalGPT / RouteLLM Local-First Mode:
        # Routine & text tasks try free local Ollama FIRST, then free-tier Gemini/Groq, then pro cloud.
        if local_first and tier != "multimodal":
            return ["ollama", "gemini", "groq", "openrouter", "wavespeed", "openai", "anthropic"]

        if tier in ("grounded", "multimodal"):
            return ["gemini", "groq", "openrouter", "openai", "anthropic", "wavespeed", "ollama"]
        if tier in ("creative", "reasoning"):
            if "anthropic" in engine_pref or "claude" in engine_pref:
                return ["anthropic", "gemini", "groq", "openai", "openrouter", "wavespeed", "ollama"]
            if "openai" in engine_pref:
                return ["openai", "anthropic", "gemini", "groq", "openrouter", "wavespeed", "ollama"]
            return ["gemini", "groq", "anthropic", "openai", "openrouter", "wavespeed", "ollama"]

        if "groq" in engine_pref:
            return ["groq", "gemini", "openrouter", "wavespeed", "openai", "anthropic", "ollama"]
        if "gemini" in engine_pref:
            return ["gemini", "groq", "wavespeed", "openai", "openrouter", "anthropic", "ollama"]
        elif "wavespeed" in engine_pref:
            return ["wavespeed", "gemini", "groq", "openai", "openrouter", "anthropic", "ollama"]
        elif "anthropic" in engine_pref or "claude" in engine_pref:
            return ["anthropic", "gemini", "groq", "openai", "openrouter", "wavespeed", "ollama"]
        elif "ollama" in engine_pref or "local" in engine_pref:
            return ["ollama", "groq", "gemini", "wavespeed", "openai", "openrouter", "anthropic"]
        return ["openai", "gemini", "groq", "openrouter", "anthropic", "wavespeed", "ollama"]

    def _current_spend_usd(self) -> float:
        with self._lock:
            return round(sum(e["estimated_cost_usd"] for e in self._usage_log), 6)

    def _budget_cap_usd(self) -> Optional[float]:
        raw = self.config.get("API_BUDGET_CAP_USD")
        if raw is None or raw == "":
            return None
        try:
            val = float(raw)
            return val if val >= 0 else None
        except (TypeError, ValueError):
            return None

    def _record_usage(self, provider: BaseModelProvider, task: str, prompt: str, output: str):
        in_tok = _estimate_tokens(prompt)
        out_tok = _estimate_tokens(output)
        cost = 0.0 if "ollama" in provider.name.lower() else _estimate_cost(provider.model_name, in_tok, out_tok)
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "provider": provider.name,
            "model": provider.model_name,
            "task": task,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "estimated_cost_usd": cost,
        }
        with self._lock:
            self._usage_log.append(entry)
            if len(self._usage_log) > 500:
                self._usage_log = self._usage_log[-500:]

    def get_usage_summary(self) -> Dict[str, Any]:
        with self._lock:
            entries = list(self._usage_log)
        total_in = sum(e["input_tokens"] for e in entries)
        total_out = sum(e["output_tokens"] for e in entries)
        total_cost = round(sum(e["estimated_cost_usd"] for e in entries), 6)
        by_task: Dict[str, Dict[str, Any]] = {}
        for e in entries:
            t = e["task"]
            bucket = by_task.setdefault(t, {"calls": 0, "tokens": 0, "cost_usd": 0.0})
            bucket["calls"] += 1
            bucket["tokens"] += e["input_tokens"] + e["output_tokens"]
            bucket["cost_usd"] = round(bucket["cost_usd"] + e["estimated_cost_usd"], 6)
        available = [
            {"key": k, "name": p.name, "model": p.model_name, "available": p.is_available(),
             "multimodal": p.supports_multimodal(), "search_grounding": p.supports_search_grounding()}
            for k, p in self.providers.items()
        ]
        cap = self._budget_cap_usd()
        return {
            "total_calls": len(entries),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_estimated_cost_usd": total_cost,
            "cache_hits": self._cache_hits,
            "estimated_savings_usd": round(self._estimated_savings_usd, 6),
            "local_first_mode": bool(self.config.get("LOCAL_FIRST_MODE", False)),
            "budget_cap_usd": cap,
            "budget_remaining_usd": round(max(0.0, cap - total_cost), 6) if cap is not None else None,
            "by_task": by_task,
            "recent_calls": entries[-20:],
            "providers": available,
        }

    def reset_usage(self):
        with self._lock:
            self._usage_log.clear()
            self._cache_hits = 0
            self._estimated_savings_usd = 0.0

    def test_all_connections(self) -> Dict[str, Any]:
        """Runs a fast, non-destructive health check across local & cloud studio engines."""
        import importlib.util
        from server.core.media_accel import detect_best_h264_encoder

        self.refresh_config()
        cfg = self.config
        ollama_ok = self.providers["ollama"].is_available() if "ollama" in self.providers else False
        edge_tts_ok = bool(importlib.util.find_spec("edge_tts"))
        faster_whisper_ok = bool(importlib.util.find_spec("faster_whisper"))
        whisper_ok = bool(importlib.util.find_spec("whisper"))
        encoder = detect_best_h264_encoder()

        checks = [
            {"id": "ollama", "name": "Ollama (Local LLM)", "tier": "free_local", "ready": ollama_ok, "detail": cfg.get("OLLAMA_MODEL", "llama3") if ollama_ok else "Not running on :11434"},
            {"id": "edge_tts", "name": "Edge-TTS Neural Voice", "tier": "free_local", "ready": edge_tts_ok, "detail": "40+ neural voices ($0)" if edge_tts_ok else "Install edge-tts"},
            {"id": "whisper", "name": "Local Whisper ASR", "tier": "free_local", "ready": faster_whisper_ok or whisper_ok, "detail": "faster-whisper" if faster_whisper_ok else ("openai-whisper" if whisper_ok else "Not installed")},
            {"id": "ffmpeg_gpu", "name": "FFmpeg Encoder", "tier": "free_local", "ready": True, "detail": encoder},
            {"id": "gemini", "name": "Google Gemini API", "tier": "free_cloud", "ready": bool(cfg.get("GEMINI_API_KEY")), "detail": cfg.get("GEMINI_MODEL", "gemini-flash-latest") if cfg.get("GEMINI_API_KEY") else "Add free AI Studio key"},
            {"id": "groq", "name": "Groq Fast LLM", "tier": "free_cloud", "ready": bool(cfg.get("GROQ_API_KEY")), "detail": cfg.get("GROQ_MODEL", "openai/gpt-oss-120b") if cfg.get("GROQ_API_KEY") else "Add free Groq key"},
            {"id": "pexels", "name": "Pexels Stock HD", "tier": "free_cloud", "ready": bool(cfg.get("PEXELS_API_KEY")), "detail": "Free 1080p/9:16 B-roll" if cfg.get("PEXELS_API_KEY") else "Add free Pexels key"},
            {"id": "pixabay", "name": "Pixabay Stock", "tier": "free_cloud", "ready": bool(cfg.get("PIXABAY_API_KEY")), "detail": "Free stock B-roll" if cfg.get("PIXABAY_API_KEY") else "Add free Pixabay key"},
            {"id": "tavily", "name": "Tavily Deep Search", "tier": "free_cloud", "ready": bool(cfg.get("TAVILY_API_KEY")), "detail": "1,000 free AI searches/mo" if cfg.get("TAVILY_API_KEY") else "Fallback: Free RSS/Wiki/HN"},
            {"id": "fal", "name": "fal.ai Cinema Hub", "tier": "pro_cloud", "ready": bool(cfg.get("FAL_API_KEY")), "detail": "Wan 3.0 / Seedance / Kling / Flux" if cfg.get("FAL_API_KEY") else "Optional pro video/image key"},
            {"id": "openai", "name": "OpenAI API", "tier": "pro_cloud", "ready": bool(cfg.get("OPENAI_API_KEY")), "detail": cfg.get("OPENAI_MODEL", default_openai_model(cfg.get("OPENAI_BASE_URL", OPENAI_API_BASE_URL))) if cfg.get("OPENAI_API_KEY") else "Optional OpenAI key"},
            {"id": "wavespeed", "name": "WaveSpeed AI", "tier": "pro_cloud", "ready": bool(cfg.get("WAVESPEED_API_KEY") or cfg.get("WAVESPEED_AI_KEY")), "detail": "Configured" if (cfg.get("WAVESPEED_API_KEY") or cfg.get("WAVESPEED_AI_KEY")) else "Optional pro key"},
            {"id": "openrouter", "name": "OpenRouter", "tier": "pro_cloud", "ready": bool(cfg.get("OPENROUTER_API_KEY")), "detail": "Configured" if cfg.get("OPENROUTER_API_KEY") else "Optional multi-model router"},
        ]
        ready_count = sum(1 for c in checks if c["ready"])
        return {
            "ready_count": ready_count,
            "total_count": len(checks),
            "checks": checks,
            "local_first_mode": bool(cfg.get("LOCAL_FIRST_MODE", False)),
            "cache_enabled": cfg.get("ENABLE_LLM_CACHE", True) is not False,
            "budget_cap_usd": self._budget_cap_usd(),
        }

    def generate(self, prompt: str, system_prompt: Optional[str] = None, task: str = "general", **kwargs) -> str:
        self.refresh_config()
        profile = TASK_PROFILES.get(task, TASK_PROFILES["general"])
        merged_kwargs = {
            "tier": profile["tier"],
            "temperature": profile["temperature"],
            "use_search": profile["use_search"],
            **kwargs,
        }
        compact_prompt = _compress_prompt(prompt)
        compact_system = _compress_prompt(system_prompt) if system_prompt else None

        # 1. FrugalGPT Response Cache check (enabled by default unless bypass_cache=True)
        use_cache = bool(self.config.get("ENABLE_LLM_CACHE", True)) and not kwargs.get("bypass_cache", False)
        cache_key = _SQLiteResponseCache.make_key(task, compact_system, compact_prompt, bool(merged_kwargs.get("json_mode")))
        if use_cache:
            cached = self._cache.get(cache_key)
            if cached:
                with self._lock:
                    self._cache_hits += 1
                    self._estimated_savings_usd += _estimate_cost("gemini-2.5-flash", _estimate_tokens(compact_prompt), _estimate_tokens(cached))
                logging.info(f"[ModelGateway] Cache HIT for task '{task}' ($0.00 spent)")
                return cached

        # 2. Enforce Hard API Budget Cap (fallback exclusively to free local providers if cap reached)
        cap = self._budget_cap_usd()
        budget_exhausted = cap is not None and self._current_spend_usd() >= cap
        order = self.get_preferred_order(task)
        if budget_exhausted:
            logging.warning(f"[ModelGateway] API budget cap (${cap}) reached. Restricting to free local providers.")
            order = [k for k in order if k in ("ollama", "mock")]

        last_error = None
        for provider_key in order:
            provider = self.providers.get(provider_key)
            if not provider or not provider.is_available():
                continue
            try:
                logging.info(f"[ModelGateway] Routing task '{task}' (tier={merged_kwargs['tier']}) -> '{provider.name}'")
                text = provider.generate_text(compact_prompt, system_prompt=compact_system, **merged_kwargs)
                if text and text.strip():
                    cleaned = text.strip()
                    self._record_usage(provider, task, (compact_system or "") + compact_prompt, cleaned)
                    if use_cache:
                        est_cost = _estimate_cost(provider.model_name, _estimate_tokens(compact_prompt), _estimate_tokens(cleaned))
                        self._cache.set(cache_key, task, provider.name, cleaned, est_cost)
                    return cleaned
            except Exception as e:
                logging.warning(f"[ModelGateway] Provider '{provider.name}' failed for task '{task}': {e}. Failing over...")
                last_error = e

        if budget_exhausted:
            raise Exception(f"API budget cap (${cap}) reached and no local Ollama provider is running.")
        if last_error:
            raise Exception(f"All configured AI model providers failed. Last error: {last_error}")
        raise Exception("No AI model provider is currently configured or available. Please provide an API key in Settings.")

    def generate_multimodal(
        self,
        prompt: str,
        media_paths: List[str],
        system_prompt: Optional[str] = None,
        task: str = "vision",
        **kwargs
    ) -> str:
        self.refresh_config()
        order = self.get_preferred_order(task)
        last_error = None
        for provider_key in order:
            provider = self.providers.get(provider_key)
            if not provider or not provider.is_available():
                continue
            try:
                text = provider.generate_multimodal(prompt, media_paths, system_prompt=system_prompt, **kwargs)
                if text and text.strip():
                    self._record_usage(provider, task, prompt, text)
                    return text.strip()
            except Exception as e:
                logging.warning(f"[ModelGateway] Multimodal provider '{provider.name}' failed: {e}")
                last_error = e
        if last_error:
            raise Exception(f"All multimodal providers failed. Last error: {last_error}")
        raise Exception("No AI model provider is available for multimodal inference.")

    @staticmethod
    def _extract_json(raw: str) -> Any:
        clean = raw.strip()
        clean = re.sub(r"^```(?:json)?\s*", "", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\s*```$", "", clean).strip()
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            pass
        # Locate first balanced JSON object or array
        for open_c, close_c in (("{", "}"), ("[", "]")):
            start = clean.find(open_c)
            end = clean.rfind(close_c)
            if start != -1 and end > start:
                snippet = clean[start:end + 1]
                try:
                    return json.loads(snippet)
                except json.JSONDecodeError:
                    # Strip trailing commas
                    fixed = re.sub(r",\s*([\]}])", r"\1", snippet)
                    try:
                        return json.loads(fixed)
                    except json.JSONDecodeError:
                        continue
        raise json.JSONDecodeError("Could not extract valid JSON from model output", clean, 0)

    def generate_json(self, prompt: str, system_prompt: Optional[str] = None, task: str = "general", **kwargs) -> Any:
        full_system = (system_prompt or "") + "\nYou MUST return valid JSON ONLY with NO surrounding markdown or backticks."
        raw = self.generate(prompt, system_prompt=full_system, task=task, json_mode=True, **kwargs)
        return self._extract_json(raw)


# Global gateway singleton
gateway = ModelGateway()
