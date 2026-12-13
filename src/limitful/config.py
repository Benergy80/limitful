"""User settings, kept outside the data folder.

The data folder is something people back up and sync; an API key does not
belong in it. Settings live in ~/.config/limitful/config.json, readable only
by the user.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

PROVIDERS = ("claude", "ollama")
# local Whisper, a hosted service with speaker labels, or a Whisper server of the user's own
TRANSCRIBERS = ("local", "deepgram", "external")
DEFAULT_OLLAMA_MODEL = "llama3.1"
DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_WHISPER_MODEL = "whisper-1"  # what OpenAI-compatible Whisper servers answer to


def config_path() -> Path:
    return Path(os.environ.get("LIMITFUL_CONFIG")
                or Path.home() / ".config" / "limitful" / "config.json")


def load() -> dict:
    try:
        data = json.loads(config_path().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(settings: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".tmp")
    # Create the file private from the start, so the key is never world-readable.
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(settings, out, indent=2)
    os.chmod(partial, 0o600)
    os.replace(partial, path)


_KEEP: Any = object()  # "leave this setting as it is"
_updating = threading.Lock()


def update(provider: Any = _KEEP, api_key: Any = _KEEP, led_brightness: Any = _KEEP,
           transcriber: Any = _KEEP, deepgram_api_key: Any = _KEEP,
           ollama_model: Any = _KEEP, ollama_host: Any = _KEEP, claude_model: Any = _KEEP,
           voice_memos: Any = _KEEP, voice_memos_since: Any = _KEEP, calendar: Any = _KEEP,
           google_calendar: Any = _KEEP, whisper_url: Any = _KEEP, whisper_model: Any = _KEEP,
           whisper_api_key: Any = _KEEP) -> dict:
    """Change the given settings and return the result. `None` clears a setting."""
    with _updating:  # two requests saving at once must not undo each other
        settings = _update(provider, api_key, led_brightness, transcriber, deepgram_api_key,
                           ollama_model, ollama_host, claude_model, whisper_url, whisper_model,
                           whisper_api_key)
        if google_calendar is not _KEEP:
            if google_calendar:
                settings["google_calendar"] = dict(google_calendar)
            else:
                settings.pop("google_calendar", None)
            save(settings)
        if voice_memos is not _KEEP or voice_memos_since is not _KEEP or calendar is not _KEEP:
            if voice_memos is not _KEEP:
                settings["voice_memos"] = bool(voice_memos)
            if voice_memos_since is not _KEEP:
                settings["voice_memos_since"] = int(voice_memos_since or 0)
            if calendar is not _KEEP:
                if calendar:
                    settings["calendar"] = calendar
                else:
                    settings.pop("calendar", None)
            save(settings)
        return settings


def _update(provider: Any, api_key: Any, led_brightness: Any, transcriber: Any, deepgram_api_key: Any,
            ollama_model: Any, ollama_host: Any, claude_model: Any, whisper_url: Any = _KEEP,
            whisper_model: Any = _KEEP, whisper_api_key: Any = _KEEP) -> dict:
    settings = load()
    if provider is not _KEEP:
        if provider is not None and provider not in PROVIDERS:
            raise ValueError(f"provider must be one of {', '.join(PROVIDERS)}, or empty for none")
        settings["provider"] = provider
    if api_key is not _KEEP:
        key = (api_key or "").strip()
        if key:
            settings["anthropic_api_key"] = key
        else:
            settings.pop("anthropic_api_key", None)
    if transcriber is not _KEEP:
        if transcriber not in TRANSCRIBERS:
            raise ValueError(f"transcription must be one of {', '.join(TRANSCRIBERS)}")
        settings["transcriber"] = transcriber
    if deepgram_api_key is not _KEEP:
        key = (deepgram_api_key or "").strip()
        if key:
            settings["deepgram_api_key"] = key
        else:
            settings.pop("deepgram_api_key", None)
    if whisper_api_key is not _KEEP:
        key = (whisper_api_key or "").strip()
        if key:
            settings["whisper_api_key"] = key
        else:
            settings.pop("whisper_api_key", None)
    if whisper_url is not _KEEP:
        url = (whisper_url or "").strip().rstrip("/")
        if url:
            settings["whisper_url"] = url
        else:
            settings.pop("whisper_url", None)
    if whisper_model is not _KEEP:
        model = (whisper_model or "").strip()
        if model:
            settings["whisper_model"] = model
        else:
            settings.pop("whisper_model", None)
    if ollama_model is not _KEEP:
        model = (ollama_model or "").strip()
        if model:
            settings["ollama_model"] = model
        else:
            settings.pop("ollama_model", None)
    if claude_model is not _KEEP:
        model = (claude_model or "").strip()
        if model:
            settings["claude_model"] = model
        else:
            settings.pop("claude_model", None)
    if ollama_host is not _KEEP:
        host = (ollama_host or "").strip().rstrip("/")
        if host:
            settings["ollama_host"] = host
        else:
            settings.pop("ollama_host", None)
    if led_brightness is not _KEEP:
        settings["led_brightness"] = led_brightness  # the pendant cannot be asked, so remember it
    save(settings)
    return settings


def provider() -> str | None:
    """What writes summaries: the environment wins over the saved setting."""
    chosen = os.environ.get("LIMITFUL_LLM") or load().get("provider")
    return chosen if chosen in PROVIDERS else None


def api_key() -> str | None:
    return load().get("anthropic_api_key") or None


def ollama_model() -> str:
    return load().get("ollama_model") or DEFAULT_OLLAMA_MODEL


def claude_model() -> str:
    return load().get("claude_model") or DEFAULT_CLAUDE_MODEL


def llm_model(provider: str | None) -> str:
    """The model chosen for a provider."""
    return ollama_model() if provider == "ollama" else claude_model()


def ollama_host() -> str:
    return load().get("ollama_host") or DEFAULT_OLLAMA_HOST


def transcriber() -> str:
    """What turns audio into text: local Whisper unless the user chose a hosted service."""
    chosen = os.environ.get("LIMITFUL_TRANSCRIBER") or load().get("transcriber")
    return chosen if chosen in TRANSCRIBERS else "local"


def voice_memos() -> tuple[bool, int]:
    """Whether Voice Memos on this Mac are brought in, and from what moment on (ms)."""
    settings = load()
    since = settings.get("voice_memos_since")
    return bool(settings.get("voice_memos")), since if isinstance(since, int) else 0


def deepgram_api_key() -> str | None:
    return load().get("deepgram_api_key") or None


def whisper_url() -> str | None:
    """The address of the user's Whisper server, ending in /v1, or None if none is set."""
    saved = load().get("whisper_url")
    return saved if isinstance(saved, str) and saved else None


def whisper_model() -> str:
    saved = load().get("whisper_model")
    return saved if isinstance(saved, str) and saved else DEFAULT_WHISPER_MODEL


def whisper_api_key() -> str | None:
    """The Whisper server's key, if it asks for one. Kept like the other keys."""
    saved = load().get("whisper_api_key")
    return saved if isinstance(saved, str) and saved else None


def calendar() -> str | None:
    """The private calendar link (or .ics file) events are read from. It works like a password."""
    saved = load().get("calendar")
    return saved if isinstance(saved, str) and saved else None


def google_calendar() -> dict:
    """The Google sign-in: the user's own client_id and client_secret, and once connected the
    refresh_token and account. All of it is kept like a key."""
    saved = load().get("google_calendar")
    return {k: v for k, v in saved.items() if isinstance(v, str) and v} if isinstance(saved, dict) else {}
