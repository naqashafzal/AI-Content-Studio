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
import base64
import logging
import threading
import requests
from datetime import datetime
from typing import Dict, Any, Optional, List
from config import load_config


# Rough per-1M token pricing (input, output) in USD for transparent studio budgeting
MODEL_PRICING_USD_PER_1M: Dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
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
    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash", reasoning_model: str = "gemini-2.5-pro"):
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
    def __init__(self, api_key: str, model_name: str = "claude-3-5-sonnet-20241022"):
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


class OpenAICompatibleProvider(BaseModelProvider):
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model_name: str = "gpt-4o-mini",
        provider_label: str = "OpenAI-Compatible",
    ):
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


class ModelGateway:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self._has_explicit_config = config is not None
        self.config = config or load_config()
        self._lock = threading.Lock()
        self._usage_log: List[Dict[str, Any]] = []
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
        openai_key = self.config.get("OPENAI_API_KEY", "")
        anthropic_key = self.config.get("ANTHROPIC_API_KEY", "")
        openrouter_key = self.config.get("OPENROUTER_API_KEY", "")
        wavespeed_key = self.config.get("WAVESPEED_API_KEY") or self.config.get("WAVESPEED_AI_KEY") or ""
        ollama_url = self.config.get("OLLAMA_BASE_URL", "http://localhost:11434")
        ollama_model = self.config.get("OLLAMA_MODEL", "llama3")

        self.providers: Dict[str, BaseModelProvider] = {
            "gemini": GeminiProvider(
                gemini_key,
                model_name=self.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
                reasoning_model=self.config.get("GEMINI_REASONING_MODEL", "gemini-2.5-pro"),
            ),
            "anthropic": AnthropicProvider(
                anthropic_key,
                model_name=self.config.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
            ),
            "openrouter": OpenAICompatibleProvider(
                api_key=openrouter_key,
                base_url="https://openrouter.ai/api/v1",
                model_name=self.config.get("OPENROUTER_MODEL", "google/gemini-2.5-flash"),
                provider_label="OpenRouter",
            ),
            "wavespeed": OpenAICompatibleProvider(
                api_key=wavespeed_key,
                base_url="https://api.wavespeed.ai/v1",
                model_name=self.config.get("WAVESPEED_TEXT_MODEL", "meta-llama/llama-3.3-70b-instruct"),
                provider_label="WaveSpeed LLM",
            ),
            "openai": OpenAICompatibleProvider(
                api_key=openai_key,
                base_url=self.config.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                model_name=self.config.get("OPENAI_MODEL", "gpt-4o-mini"),
            ),
            "ollama": OllamaProvider(base_url=ollama_url, model_name=ollama_model),
        }

    def get_preferred_order(self, task: str = "general") -> List[str]:
        profile = TASK_PROFILES.get(task, TASK_PROFILES["general"])
        tier = profile["tier"]
        engine_pref = self.config.get("TEXT_ENGINE", "Gemini API").lower()

        # Task-aware routing:
        # - Grounded & multimodal tasks strongly prefer Gemini first (native Search Grounding & Vision)
        # - Creative & reasoning tasks prefer Claude/Gemini/OpenAI when configured
        if tier in ("grounded", "multimodal"):
            return ["gemini", "openrouter", "openai", "anthropic", "wavespeed", "ollama"]
        if tier in ("creative", "reasoning"):
            if "anthropic" in engine_pref or "claude" in engine_pref:
                return ["anthropic", "gemini", "openai", "openrouter", "wavespeed", "ollama"]
            if "openai" in engine_pref:
                return ["openai", "anthropic", "gemini", "openrouter", "wavespeed", "ollama"]
            return ["gemini", "anthropic", "openai", "openrouter", "wavespeed", "ollama"]

        if "gemini" in engine_pref:
            return ["gemini", "wavespeed", "openai", "openrouter", "anthropic", "ollama"]
        elif "wavespeed" in engine_pref:
            return ["wavespeed", "gemini", "openai", "openrouter", "anthropic", "ollama"]
        elif "anthropic" in engine_pref or "claude" in engine_pref:
            return ["anthropic", "gemini", "openai", "openrouter", "wavespeed", "ollama"]
        elif "ollama" in engine_pref or "local" in engine_pref:
            return ["ollama", "gemini", "wavespeed", "openai", "openrouter", "anthropic"]
        return ["openai", "gemini", "openrouter", "anthropic", "wavespeed", "ollama"]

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
        return {
            "total_calls": len(entries),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_estimated_cost_usd": total_cost,
            "by_task": by_task,
            "recent_calls": entries[-20:],
            "providers": available,
        }

    def reset_usage(self):
        with self._lock:
            self._usage_log.clear()

    def generate(self, prompt: str, system_prompt: Optional[str] = None, task: str = "general", **kwargs) -> str:
        self.refresh_config()
        profile = TASK_PROFILES.get(task, TASK_PROFILES["general"])
        merged_kwargs = {
            "tier": profile["tier"],
            "temperature": profile["temperature"],
            "use_search": profile["use_search"],
            **kwargs,
        }
        order = self.get_preferred_order(task)
        last_error = None

        for provider_key in order:
            provider = self.providers.get(provider_key)
            if not provider or not provider.is_available():
                continue
            try:
                logging.info(f"[ModelGateway] Routing task '{task}' (tier={merged_kwargs['tier']}) -> '{provider.name}'")
                text = provider.generate_text(prompt, system_prompt=system_prompt, **merged_kwargs)
                if text and text.strip():
                    self._record_usage(provider, task, (system_prompt or "") + prompt, text)
                    return text.strip()
            except Exception as e:
                logging.warning(f"[ModelGateway] Provider '{provider.name}' failed for task '{task}': {e}. Failing over...")
                last_error = e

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
