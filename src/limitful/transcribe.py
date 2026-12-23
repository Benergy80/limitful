"""Speech-to-text for exported audio.

Engines implement `Transcriber`. The default runs Whisper locally through
faster-whisper, so audio never leaves the machine.
"""

from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

DEFAULT_MODEL = "large-v3-turbo"

# Whisper invents short phrases ("Thank you.") for noise that slips past the
# silence filter. On pendant audio those score around -1.0 and real speech
# around -0.1 to -0.6, so drop anything the model itself is this unsure of.
MIN_AVG_LOGPROB = -0.8


def default_device() -> str:
    """Where local Whisper runs when nothing is chosen.

    On an Apple Silicon Mac that is the GPU: on an M1 Pro it transcribed pendant
    audio 3 to 5 times faster than the CPU, with text that differed no more than
    two CPU runs do. Elsewhere the library picks (CUDA if present, else CPU).
    `LIMITFUL_DEVICE=cpu` or `--device cpu` goes back.
    """
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "mps"
    return "auto"


def _cached(model: str) -> bool:
    """True if the model's files are already on this computer."""
    try:
        from faster_whisper import utils

        utils.download_model(model, local_files_only=True)
        return True
    except Exception:
        return False


@dataclass(frozen=True)
class Utterance:
    start_ms: int  # offset from the start of the audio file
    end_ms: int
    text: str


class Transcriber(Protocol):
    name: str

    def transcribe(self, audio_path: Path) -> list[Utterance]: ...


class WhisperTranscriber:
    """Local Whisper via faster-whisper. The model downloads on first use."""

    def __init__(
        self, model: str = DEFAULT_MODEL, language: str | None = None, device: str = "auto"
    ) -> None:
        from faster_whisper import WhisperModel  # imported lazily: it is slow to load

        self.name = f"whisper:{model}"
        self._language = language
        if device == "auto":
            device = os.environ.get("LIMITFUL_DEVICE") or default_device()
        def load(on: str):
            # A model already on this computer loads without asking Hugging Face about it.
            # That check ran before every round of transcribing, and with the network
            # half up it could wait for ever, which stopped syncing until a restart.
            try:
                return WhisperModel(model, device=on, compute_type="auto", local_files_only=True)
            except Exception:
                if _cached(model):
                    raise  # it is here, so the trouble is the device or the files, not a download
                return WhisperModel(model, device=on, compute_type="auto")

        try:
            self._model = load(device)
        except (RuntimeError, ValueError):
            if device != "mps":
                raise
            device = "cpu"  # the Apple GPU backend is experimental: never let it stop transcription
            self._model = load(device)
        self.device = device

    reports_progress = True  # `transcribe` can say how far into the audio it has got
    takes_hints = True       # and can be told names to expect

    def transcribe(self, audio_path: Path, on_heard=None, hints: list[str] | None = None) -> list[Utterance]:
        """`on_heard(seconds)` is called as the work moves through the recording.

        `hints` are names and phrases likely to be said (from the calendar), so they
        come out spelled right. They nudge the model; they are not inserted.
        """
        segments, _info = self._model.transcribe(
            str(audio_path),
            language=self._language,
            hotwords=", ".join(hints) if hints else None,
            vad_filter=True,  # skip non-speech, where Whisper tends to invent text
            condition_on_previous_text=False,  # stops one bad guess repeating itself
        )
        utterances = []
        for seg in segments:
            if on_heard:
                on_heard(seg.end)
            text = seg.text.strip()
            if text and seg.avg_logprob >= MIN_AVG_LOGPROB:
                utterances.append(Utterance(int(seg.start * 1000), int(seg.end * 1000), text))
        return utterances

    def words(self, audio_path: Path) -> list[tuple[float, str]]:
        """Every word heard in a recording with the second it starts at.

        Used to place lines transcribed elsewhere at the right moment in the audio.
        """
        segments, _info = self._model.transcribe(
            str(audio_path),
            language=self._language,
            vad_filter=True,
            condition_on_previous_text=False,
            word_timestamps=True,
        )
        return [(word.start, word.word) for seg in segments for word in (seg.words or [])]


def make_transcriber(engine: str = "local", model: str = DEFAULT_MODEL, language: str | None = None,
                     device: str = "auto"):
    """The engine the user chose: local Whisper, or a hosted service with speaker labels."""
    if engine == "deepgram":
        from . import config
        from .hosted import DeepgramTranscriber

        return DeepgramTranscriber(config.deepgram_api_key() or "", language=language)
    if engine != "local":
        raise ValueError(f"unknown transcription engine {engine!r}; use local or deepgram")
    return WhisperTranscriber(model, language, device)
