"""Speech-to-text for exported audio.

Engines implement `Transcriber`. The default runs Whisper locally through
faster-whisper, so audio never leaves the machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

DEFAULT_MODEL = "large-v3-turbo"

# Whisper invents short phrases ("Thank you.") for noise that slips past the
# silence filter. On pendant audio those score around -1.0 and real speech
# around -0.1 to -0.6, so drop anything the model itself is this unsure of.
MIN_AVG_LOGPROB = -0.8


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
        self._model = WhisperModel(model, device=device, compute_type="auto")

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
    """The engine the user chose: local Whisper, a hosted service with speaker labels, or a Whisper
    server of their own. `model`, `language` and `device` are local Whisper's; they are also what
    stands in for the server when it cannot be reached."""
    if engine == "external":
        from . import config, speech_model
        from .whisper_server import ExternalWhisperTranscriber

        def local():
            # Only if its model is here already: a fallback must not start a 1.6 GB download.
            return WhisperTranscriber(model, language, device) if speech_model.ready(model) else None

        return ExternalWhisperTranscriber(
            config.whisper_url() or "", config.whisper_model(), config.whisper_api_key(),
            language=language, fallback=local)
    if engine == "deepgram":
        from . import config
        from .hosted import DeepgramTranscriber

        return DeepgramTranscriber(config.deepgram_api_key() or "", language=language)
    if engine != "local":
        raise ValueError(f"unknown transcription engine {engine!r}; use local, deepgram or external")
    return WhisperTranscriber(model, language, device)
