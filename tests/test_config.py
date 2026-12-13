import json

import pytest

from limitful import config


def test_settings_round_trip_and_environment_override(monkeypatch):
    assert config.load() == {} and config.provider() is None and config.api_key() is None
    assert (config.ollama_model(), config.ollama_host()) == ("llama3.1", "http://localhost:11434")
    config.update(provider="claude", api_key="  key-1  ")
    assert (config.provider(), config.api_key()) == ("claude", "key-1")
    config.update(ollama_model=" qwen2.5:7b ", ollama_host=" http://ollama.local:11434/ ")
    assert (config.ollama_model(), config.ollama_host()) == ("qwen2.5:7b", "http://ollama.local:11434")
    config.update(ollama_model=None, ollama_host=None)
    assert (config.ollama_model(), config.ollama_host()) == ("llama3.1", "http://localhost:11434")
    assert config.claude_model() == config.llm_model("claude") == config.DEFAULT_CLAUDE_MODEL
    config.update(claude_model=" claude-haiku-5-5 ")
    assert (config.claude_model(), config.llm_model("ollama")) == ("claude-haiku-5-5", "llama3.1")
    config.update(claude_model=None)
    assert config.claude_model() == config.DEFAULT_CLAUDE_MODEL
    config.update(provider=None)
    assert (config.provider(), config.api_key()) == (None, "key-1")
    monkeypatch.setenv("LIMITFUL_LLM", "ollama")
    assert config.provider() == "ollama"
    with pytest.raises(ValueError):
        config.update(provider="gpt")


def test_a_damaged_settings_file_is_treated_as_empty():
    config.config_path().parent.mkdir(parents=True)
    config.config_path().write_text("{not json")
    assert config.load() == {}
    config.config_path().write_text(json.dumps(["a list"]))
    assert config.load() == {}


def test_whisper_server_settings_round_trip_and_the_key_stays_private():
    import os
    import stat

    assert config.TRANSCRIBERS == ("local", "deepgram", "external")
    assert config.whisper_url() is None and config.whisper_api_key() is None
    assert config.whisper_model() == config.DEFAULT_WHISPER_MODEL == "whisper-1"
    config.update(transcriber="external", whisper_url=" http://colossus:8000/v1/ ", whisper_model=" large-v3 ",
                  whisper_api_key="  sk-whisper-1234  ")
    assert (config.transcriber(), config.whisper_url(), config.whisper_model(), config.whisper_api_key()) == (
        "external", "http://colossus:8000/v1", "large-v3", "sk-whisper-1234")
    assert stat.S_IMODE(os.stat(config.config_path()).st_mode) == 0o600  # as with every other key
    config.update(transcriber="local")  # going back keeps the server's details for next time
    assert (config.whisper_url(), config.whisper_api_key()) == ("http://colossus:8000/v1", "sk-whisper-1234")
    config.update(whisper_api_key="   ", whisper_model="", whisper_url=None)  # empty clears
    assert (config.whisper_url(), config.whisper_api_key(), config.whisper_model()) == (None, None, "whisper-1")
    assert not any(name.startswith("whisper") for name in config.load())
    with pytest.raises(ValueError):
        config.update(transcriber="whisper")
