"""Which processor local Whisper runs on."""

import sys
import types

from limitful import transcribe


def _fake_whisper(monkeypatch, fail_on=()):
    made = []

    class Model:
        def __init__(self, model, device, compute_type):
            made.append(device)
            if device in fail_on:
                raise RuntimeError("unsupported device")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    return made


def test_apple_silicon_uses_the_gpu(monkeypatch):
    monkeypatch.delenv("LIMITFUL_DEVICE", raising=False)
    monkeypatch.setattr(transcribe.sys, "platform", "darwin")
    monkeypatch.setattr(transcribe.platform, "machine", lambda: "arm64")
    made = _fake_whisper(monkeypatch)
    assert transcribe.WhisperTranscriber().device == "mps"
    assert made == ["mps"]


def test_other_computers_let_the_library_pick(monkeypatch):
    monkeypatch.delenv("LIMITFUL_DEVICE", raising=False)
    monkeypatch.setattr(transcribe.sys, "platform", "linux")
    made = _fake_whisper(monkeypatch)
    transcribe.WhisperTranscriber()
    assert made == ["auto"]


def test_a_gpu_that_will_not_load_falls_back_to_the_cpu(monkeypatch):
    monkeypatch.delenv("LIMITFUL_DEVICE", raising=False)
    monkeypatch.setattr(transcribe, "default_device", lambda: "mps")
    made = _fake_whisper(monkeypatch, fail_on=("mps",))
    assert transcribe.WhisperTranscriber().device == "cpu"
    assert made == ["mps", "cpu"]


def test_the_environment_and_an_explicit_choice_win(monkeypatch):
    monkeypatch.setattr(transcribe, "default_device", lambda: "mps")
    monkeypatch.setenv("LIMITFUL_DEVICE", "cpu")
    made = _fake_whisper(monkeypatch)
    transcribe.WhisperTranscriber()
    transcribe.WhisperTranscriber(device="cuda")
    assert made == ["cpu", "cuda"]
