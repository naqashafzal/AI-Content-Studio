"""Offline request-contract coverage for the default OpenAI model migration."""
import json
from unittest.mock import Mock, patch

import config as studio_config
from api_clients import GoogleClient

import pytest
import requests

from scripts.check_api_updates import check_openai
from server.core.model_gateway import ModelGateway, OpenAICompatibleProvider


@pytest.fixture(autouse=True)
def prevent_live_requests(monkeypatch):
    """Unmocked HTTP must fail instead of reaching a paid service."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def deny(*args, **kwargs):
        raise AssertionError("Unexpected unmocked HTTP request")

    monkeypatch.setattr(requests.sessions.Session, "request", deny)


def response(content="result", status=200):
    res = Mock(status_code=status, text="mock provider error")
    res.json.return_value = {"choices": [{"message": {"content": content}}]}
    return res


def gateway(tmp_path, **config):
    return ModelGateway(config=config, cache_path=str(tmp_path / "cache.db"))


@pytest.mark.parametrize("base_url", [None, "https://api.openai.com/v1/", "https://api.openai.com/v1"])
def test_native_default_uses_luna_payload(tmp_path, base_url):
    config = {"OPENAI_API_KEY": "fixture", "TEXT_ENGINE": "OpenAI"}
    if base_url is not None:
        config["OPENAI_BASE_URL"] = base_url
    gw = gateway(tmp_path, **config)
    with patch("server.core.model_gateway.requests.post", return_value=response()) as post:
        assert gw.generate("Write a title", system_prompt="Be brief", task="creative", max_tokens=123) == "result"
    post.assert_called_once_with(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=60,
        json={"model": "gpt-6-luna", "messages": [{"role": "system", "content": "Be brief"},
                  {"role": "user", "content": "Write a title"}], "temperature": 0.8,
              "reasoning_effort": "none", "max_completion_tokens": 123},
    )


def test_native_luna_json_mode_override_and_cache(tmp_path):
    gw = gateway(tmp_path, OPENAI_API_KEY="fixture", OPENAI_MODEL="gpt-6-luna", TEXT_ENGINE="OpenAI")
    with patch("server.core.model_gateway.requests.post", return_value=response('{"ok": true}')) as post:
        assert gw.generate_json("Return JSON", system_prompt="Schema", temperature=0.15) == {"ok": True}
        assert gw.generate_json("Return JSON", system_prompt="Schema", temperature=0.15) == {"ok": True}
    post.assert_called_once_with(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=60,
        json={"model": "gpt-6-luna", "messages": [{"role": "system", "content":
                  "Schema\nYou MUST return valid JSON ONLY with NO surrounding markdown or backticks."},
                  {"role": "user", "content": "Return JSON"}], "temperature": 0.15,
              "reasoning_effort": "none", "max_completion_tokens": 4096,
              "response_format": {"type": "json_object"}},
    )
    assert gw._cache_hits == 1


@pytest.mark.parametrize("model", ["gpt-4o-mini", "gpt-5-mini", "gpt-6.1-terra", "my-custom-model", "", None])
def test_explicit_native_custom_model_keeps_legacy_request(tmp_path, model):
    gw = gateway(tmp_path, OPENAI_API_KEY="fixture", OPENAI_MODEL=model, TEXT_ENGINE="OpenAI")
    with patch("server.core.model_gateway.requests.post", return_value=response()) as post:
        assert gw.generate("A", task="general", json_mode=True) == "result"
    post.assert_called_once_with(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=60,
        json={"model": model, "messages": [{"role": "user", "content": "A"}],
              "temperature": 0.7, "max_tokens": 4096, "response_format": {"type": "json_object"}},
    )


@pytest.mark.parametrize("config, url, model, json_mode", [
    ({"OPENAI_API_KEY": "fixture"}, "https://proxy.example/v1", "gpt-5-mini", False),
    ({"OPENAI_API_KEY": "fixture", "OPENAI_MODEL": "gpt-6-luna"}, "https://proxy.example/v1", "gpt-6-luna", False),
    ({"OPENAI_API_KEY": "fixture", "OPENAI_MODEL": "gpt-6-luna"}, "https://api.openai.com.proxy.example/v1", "gpt-6-luna", True),
    ({"GROQ_API_KEY": "fixture"}, "https://api.groq.com/openai/v1", "openai/gpt-oss-120b", False),
    ({"GROQ_API_KEY": "fixture", "GROQ_MODEL": None}, "https://api.groq.com/openai/v1", None, False),
    ({"GROQ_API_KEY": "fixture", "GROQ_MODEL": "gpt-6-luna"}, "https://api.groq.com/openai/v1", "gpt-6-luna", False),
    ({"OPENROUTER_API_KEY": "fixture"}, "https://openrouter.ai/api/v1", "google/gemini-2.5-flash", False),
    ({"OPENROUTER_API_KEY": "fixture", "OPENROUTER_MODEL": "gpt-6-luna"}, "https://openrouter.ai/api/v1", "gpt-6-luna", False),
    ({"WAVESPEED_API_KEY": "fixture"}, "https://llm.wavespeed.ai/v1", "meta-llama/llama-3.3-70b-instruct", False),
    ({"WAVESPEED_API_KEY": "fixture", "WAVESPEED_TEXT_MODEL": "gpt-6-luna"}, "https://llm.wavespeed.ai/v1", "gpt-6-luna", False),
])
def test_compatible_providers_keep_exact_legacy_body(tmp_path, config, url, model, json_mode):
    cfg = dict(config)
    if "OPENAI_API_KEY" in cfg:
        cfg.update(OPENAI_BASE_URL=url + "/", TEXT_ENGINE="OpenAI")
    gw = gateway(tmp_path, **cfg)
    with patch("server.core.model_gateway.requests.post", return_value=response()) as post:
        assert gw.generate("A", task="qa", temperature=0.25, max_tokens=17, json_mode=True) == "result"
    body = {"model": model, "messages": [{"role": "user", "content": "A"}],
            "temperature": 0.25, "max_tokens": 17}
    if json_mode:
        # Preserve the existing proxy response_format convention, not just the body fields.
        body["response_format"] = {"type": "json_object"}
    post.assert_called_once_with(url + "/chat/completions", json=body,
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"}, timeout=60)


def test_native_provider_error_keeps_failover(tmp_path):
    gw = gateway(tmp_path, OPENAI_API_KEY="fixture", GROQ_API_KEY="groq-fixture", TEXT_ENGINE="OpenAI")
    with patch("server.core.model_gateway.requests.post", side_effect=[response(status=400), response()]) as post:
        assert gw.generate("A", bypass_cache=True) == "result"
    assert [c.args[0] for c in post.call_args_list] == [
        "https://api.openai.com/v1/chat/completions", "https://api.groq.com/openai/v1/chat/completions"]
    assert post.call_args_list[1].kwargs["json"] == {"model": "openai/gpt-oss-120b", "messages": [
        {"role": "user", "content": "A"}], "temperature": 0.7, "max_tokens": 4096}


@pytest.mark.parametrize("config,expected", [
    ({}, "gpt-6-luna"),
    ({"OPENAI_BASE_URL": "https://api.openai.com/v1/"}, "gpt-6-luna"),
    ({"OPENAI_MODEL": "my-custom-model"}, "my-custom-model"),
    ({"OPENAI_MODEL": "gpt-4o-mini"}, "gpt-4o-mini"),
    ({"OPENAI_MODEL": None}, None),
    ({"OPENAI_MODEL": ""}, ""),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1"}, "gpt-5-mini"),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1", "OPENAI_MODEL": "proxy-custom"}, "proxy-custom"),
])
def test_freshness_checker_matches_gateway_default(tmp_path, config, expected):
    gw = gateway(tmp_path, TEXT_ENGINE="OpenAI", **config)
    with patch("scripts.check_api_updates.requests.get") as get:
        report = check_openai(config)
    assert report["configured"] == {"text": expected}
    assert report["status"] == "skipped_no_key"
    get.assert_not_called()
    assert gw.providers["openai"].model_name == expected


def test_freshness_checker_recognizes_available_luna():
    res = Mock(status_code=200)
    res.json.return_value = {"data": [{"id": "gpt-6-luna"}]}
    with patch("scripts.check_api_updates.requests.get", return_value=res) as get:
        report = check_openai({"OPENAI_API_KEY": "fixture"})
    assert report["status"] == "ok"
    assert report["deprecated"] == []
    get.assert_called_once_with("https://api.openai.com/v1/models",
        headers={"Authorization": "Bearer fixture"}, timeout=15)


def test_direct_compatible_provider_defaults():
    assert OpenAICompatibleProvider("fixture").model_name == "gpt-6-luna"
    assert OpenAICompatibleProvider("fixture", base_url="https://proxy.example/v1").model_name == "gpt-4o-mini"


@pytest.mark.parametrize("initial,expected", [
    ({}, "gpt-6-luna"),
    ({"OPENAI_BASE_URL": "https://api.openai.com/v1/"}, "gpt-6-luna"),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1"}, "gpt-5-mini"),
    ({"OPENAI_BASE_URL": "https://api.openai.com.proxy.example/v1"}, "gpt-5-mini"),
    ({"OPENAI_MODEL": "gpt-5-mini"}, "gpt-5-mini"),
    ({"OPENAI_MODEL": "gpt-4o-mini"}, "gpt-4o-mini"),
    ({"OPENAI_MODEL": "gpt-6.1-terra"}, "gpt-6.1-terra"),
    ({"OPENAI_MODEL": "", "OPENAI_BASE_URL": "https://proxy.example/v1"}, ""),
    ({"OPENAI_MODEL": None}, None),
])
def test_config_seed_preserves_explicit_models(tmp_path, monkeypatch, initial, expected):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(initial))
    monkeypatch.setattr(studio_config, "CONFIG_FILE", str(path))
    assert studio_config.load_config()["OPENAI_MODEL"] == expected
    assert json.loads(path.read_text())["OPENAI_MODEL"] == expected
    assert studio_config.load_config()["OPENAI_MODEL"] == expected


@pytest.mark.parametrize("extra,as_json,expected_model,reasoning", [
    ({}, False, "gpt-6-luna", True),
    ({"OPENAI_BASE_URL": "https://api.openai.com/v1/"}, True, "gpt-6-luna", True),
    ({"OPENAI_MODEL": "gpt-6-luna"}, True, "gpt-6-luna", True),
    ({"OPENAI_MODEL": "gpt-5-mini"}, True, "gpt-5-mini", False),
    ({"OPENAI_MODEL": "custom"}, False, "custom", False),
    ({"OPENAI_MODEL": None}, False, None, False),
    ({"OPENAI_MODEL": ""}, False, "", False),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1/"}, True, "gpt-5-mini", False),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1", "OPENAI_MODEL": "gpt-6-luna"}, True, "gpt-6-luna", False),
    ({"OPENAI_BASE_URL": "https://api.openai.com.proxy.example/v1", "OPENAI_MODEL": "gpt-6-luna"}, True, "gpt-6-luna", False),
])
def test_direct_openai_client_payload(extra, as_json, expected_model, reasoning):
    cfg = {"TEXT_ENGINE": "OpenAI", "OPENAI_API_KEY": "fixture", **extra}
    client = GoogleClient(cfg)
    with patch("api_clients.requests.post", return_value=response()) as post:
        assert client._generate_text("Write a title", as_json=as_json) == "result"
    payload = {"model": expected_model, "messages": [{"role":"user", "content":"Write a title" +
        ("\n\nRespond ONLY with valid JSON." if as_json else "")}]}
    if as_json:
        payload["response_format"] = {"type": "json_object"}
    if reasoning:
        payload["reasoning_effort"] = "none"
    post.assert_called_once_with(
        cfg.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions",
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        json=payload, timeout=90)


@pytest.mark.parametrize("extra,expected", [
    ({}, "gpt-6-luna"),
    ({"OPENAI_BASE_URL": "https://proxy.example/v1"}, "gpt-5-mini"),
    ({"OPENAI_MODEL": "my-explicit-model"}, "my-explicit-model"),
])
def test_health_check_displays_same_openai_default(tmp_path, extra, expected):
    gw = gateway(tmp_path, OPENAI_API_KEY="fixture", **extra)
    with patch.object(gw.providers["ollama"], "is_available", return_value=False), \
         patch("server.core.media_accel.detect_best_h264_encoder", return_value="libx264"):
        checks = gw.test_all_connections()["checks"]
    assert next(c for c in checks if c["id"] == "openai")["detail"] == expected
    assert gw.providers["openai"].model_name == expected
