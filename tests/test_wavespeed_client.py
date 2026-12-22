import json
from unittest.mock import MagicMock, patch

import config
from api_clients import GoogleClient, WaveSpeedClient


def _json_response(payload):
    response = MagicMock()
    response.ok = True
    response.json.return_value = payload
    return response


def test_stale_wavespeed_defaults_are_replaced(tmp_path, monkeypatch):
    """Model ids saved by earlier versions are replaced; custom model ids are kept."""
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({
        "WAVESPEED_IMAGE_MODEL": "black-forest-labs/flux-1.1-pro-ultra",
        "WAVESPEED_VIDEO_MODEL": "wavespeed-ai/ltx-2.3-text-to-video",
        "WAVESPEED_AUDIO_MODEL": "my-org/custom-tts",
    }), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setattr(config, "save_config", lambda data, config_path=None: None)

    loaded = config.load_config()

    assert loaded["WAVESPEED_IMAGE_MODEL"] == "bytedance/seedream-v5.5"
    assert loaded["WAVESPEED_VIDEO_MODEL"] == "alibaba/wan-3.0/text-to-video"
    assert loaded["WAVESPEED_AUDIO_MODEL"] == "my-org/custom-tts"


def test_text_to_speech_sends_voice_id_and_polls_result(tmp_path):
    client = WaveSpeedClient("ws-key")
    out_file = tmp_path / "speech.mp3"
    submit = _json_response({"code": 200, "data": {"id": "pred123", "status": "created"}})
    result = _json_response({"code": 200, "data": {"status": "completed", "outputs": ["https://cdn.example.com/a.mp3"]}})
    audio = MagicMock(content=b"audio-bytes")

    with patch("api_clients.requests.post", return_value=submit) as mock_post, \
            patch("api_clients.requests.get", side_effect=[result, audio]) as mock_get:
        client.generate_speech("Hello there", "Brian", str(out_file))

    assert mock_post.call_args.args[0] == "https://api.wavespeed.ai/api/v3/elevenlabs/multilingual-v2"
    assert mock_post.call_args.kwargs["json"] == {"text": "Hello there", "voice_id": "Brian"}
    assert mock_get.call_args_list[0].args[0] == "https://api.wavespeed.ai/api/v3/predictions/pred123/result"
    assert out_file.read_bytes() == b"audio-bytes"


def test_poll_stops_on_terminal_failure_status(tmp_path):
    client = WaveSpeedClient("ws-key")
    cancelled = _json_response({"code": 200, "data": {"status": "cancelled", "error": ""}})

    with patch("api_clients.requests.get", return_value=cancelled), \
            patch("api_clients.time.sleep") as mock_sleep:
        try:
            client._poll_and_download("pred123", str(tmp_path / "out.png"), timeout=2)
        except RuntimeError as e:
            assert "cancelled" in str(e)
        else:
            raise AssertionError("expected RuntimeError")
    mock_sleep.assert_not_called()


def test_text_to_image_uses_output_format(tmp_path):
    client = WaveSpeedClient("ws-key")
    submit = _json_response({"code": 200, "data": {"id": "pred456", "status": "created"}})
    result = _json_response({"code": 200, "data": {"status": "completed", "outputs": ["https://cdn.example.com/a.png"]}})

    with patch("api_clients.requests.post", return_value=submit) as mock_post, \
            patch("api_clients.requests.get", side_effect=[result, MagicMock(content=b"png")]):
        client.text_to_image("bytedance/seedream-v5.5", "a lighthouse", str(tmp_path / "out.png"))

    assert mock_post.call_args.kwargs["json"] == {"prompt": "a lighthouse", "output_format": "png", "aspect_ratio": "16:9"}


def test_wavespeed_text_engine_uses_llm_endpoint():
    google_client = GoogleClient({"TEXT_ENGINE": "WaveSpeed AI", "WAVESPEED_API_KEY": "ws-key"})
    response = _json_response({"choices": [{"message": {"content": "hi"}}]})
    response.raise_for_status = MagicMock()

    with patch("api_clients.requests.post", return_value=response) as mock_post:
        assert google_client._generate_text("Say hi") == "hi"

    assert mock_post.call_args.args[0] == "https://llm.wavespeed.ai/v1/chat/completions"
    assert mock_post.call_args.kwargs["json"]["model"] == "meta-llama/llama-3.3-70b-instruct"


def test_migration_save_does_not_persist_environment_secrets(tmp_path, monkeypatch):
    """Rewriting stale defaults must not write secrets that only come from the environment."""
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"WAVESPEED_IMAGE_MODEL": "black-forest-labs/flux-1.1-pro-ultra"}), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setenv("WAVESPEED_API_KEY", "env-only-key")
    monkeypatch.delenv("WAVESPEED_AI_KEY", raising=False)
    saved = []
    monkeypatch.setattr(config, "save_config", lambda data, config_path=None: saved.append(dict(data)))

    loaded = config.load_config()

    assert loaded["WAVESPEED_API_KEY"] == "env-only-key"
    assert saved and saved[0]["WAVESPEED_IMAGE_MODEL"] == "bytedance/seedream-v5.5"
    assert not saved[0].get("WAVESPEED_API_KEY")
    assert not saved[0].get("WAVESPEED_AI_KEY")


def test_migration_real_disk_does_not_save_environment_key(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"WAVESPEED_AUDIO_MODEL": "elevenlabs/text-to-speech",
                                    "WAVESPEED_VIDEO_MODEL": "custom/video"}))
    monkeypatch.setattr(config, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setenv("WAVESPEED_API_KEY", "isolated-env-key")
    monkeypatch.delenv("WAVESPEED_AI_KEY", raising=False)
    loaded = config.load_config()
    persisted = json.loads(cfg_file.read_text())
    assert loaded["WAVESPEED_API_KEY"] == "isolated-env-key"
    assert persisted["WAVESPEED_AUDIO_MODEL"] == "elevenlabs/multilingual-v2"
    assert persisted["WAVESPEED_VIDEO_MODEL"] == "custom/video"
    assert not persisted.get("WAVESPEED_API_KEY")
    assert not persisted.get("WAVESPEED_AI_KEY")


def test_vertical_image_and_missing_id(tmp_path):
    import pytest
    client = WaveSpeedClient("ws-key")
    with patch("api_clients.requests.post", return_value=_json_response({"code": 200, "data": {}})) as post, \
            patch("api_clients.requests.get") as get, pytest.raises(RuntimeError, match="prediction ID"):
        client.text_to_image("bytedance/seedream-v5.5", "test", str(tmp_path / "out.png"), "9:16 (Vertical)")
    assert post.call_args.kwargs["json"]["aspect_ratio"] == "9:16"
    get.assert_not_called()


def test_failed_asset_download_does_not_create_file(tmp_path):
    import pytest
    import requests
    client = WaveSpeedClient("ws-key")
    path = tmp_path / "out.mp4"
    completed = _json_response({"data": {"status": "completed", "outputs": ["https://cdn.example.com/video.mp4"]}})
    download = MagicMock()
    download.raise_for_status.side_effect = requests.HTTPError("not found")
    with patch("api_clients.requests.get", side_effect=[completed, download]), pytest.raises(requests.HTTPError):
        client._poll_and_download("pred123", str(path))
    assert not path.exists()


def test_gateway_uses_correct_endpoint_and_preserves_custom_model(tmp_path):
    from server.core.model_gateway import ModelGateway
    gateway = ModelGateway({"WAVESPEED_API_KEY": "ws-key",
                            "WAVESPEED_TEXT_MODEL": "custom/text"}, cache_path=str(tmp_path / "test.db"))
    provider = gateway.providers["wavespeed"]
    response = _json_response({"choices": [{"message": {"content": "local fixture"}}]})
    response.status_code = 200
    with patch("server.core.model_gateway.requests.post", return_value=response) as post:
        assert provider.generate_text("test") == "local fixture"
    assert post.call_args.args[0] == "https://llm.wavespeed.ai/v1/chat/completions"
    assert post.call_args.kwargs["json"]["model"] == "custom/text"


def test_tools_tts_auto_selects_wavespeed_voice_without_gemini(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server.routers import tools
    app = FastAPI()
    app.include_router(tools.router, prefix="/api/tools")
    monkeypatch.setattr(tools, "TOOLS_DIR", str(tmp_path))
    monkeypatch.setattr(tools, "load_config", lambda: {
        "WAVESPEED_API_KEY": "fake", "WAVESPEED_AUDIO_MODEL": "verified/custom-tts"
    })
    client = TestClient(app)
    submit = _json_response({"data": {"id": "pred123"}})
    result = _json_response({"data": {"status": "completed", "outputs": ["https://cdn.example.com/a.mp3"]}})
    audio = MagicMock(content=b"audio-fixture")
    with patch("api_clients.requests.post", return_value=submit) as post, \
            patch("api_clients.requests.get", side_effect=[result, audio]):
        response = client.post("/api/tools/tts", json={"text": "test"})
        assert response.status_code == 200, response.text
        assert post.call_args.args[0].endswith("/verified/custom-tts")
        assert post.call_args.kwargs["json"]["voice_id"] == "Brian"
        rejected = client.post("/api/tools/tts", json={"text": "test", "voice": "Kore"})
        assert rejected.status_code == 400
        post.assert_called_once()
