"""Speech-to-text on a Whisper server of the user's own, as a third choice beside local Whisper
and Deepgram.

Any server that speaks OpenAI's audio API will do (faster-whisper-server, Speaches, a
llama.cpp or whisper.cpp server, OpenAI itself): `POST {url}/audio/transcriptions` with the
audio as a multipart form, and `GET {url}/models` to see what it has. The usual case is a
GPU machine on the user's own network, so the audio goes there and nowhere else.

The audio is never dropped. If the server cannot be reached, is overloaded or broken, the
recording is transcribed by local Whisper when its model is already on this computer (a
fallback must not start a 1.6 GB download), and otherwise it stays queued and is tried again
at the next sync. A server that refuses the request (a wrong key, a missing model) is not
fallen back from: that is a setting to fix, and the error says which.
"""

from __future__ import annotations

import http.client
import json
import mimetypes
import socket
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .config import DEFAULT_WHISPER_MODEL as DEFAULT_MODEL
from .hosted import HostedError
from .transcribe import MIN_AVG_LOGPROB, Utterance

CONNECT_TIMEOUT = 10.0     # seconds to reach the server; a machine that is off should not hold things up
BASE_TIMEOUT = 60.0        # seconds to wait for a transcript, plus the audio's own length twice over
CHECK_TIMEOUT = 30.0
RETRY_SERVER_AFTER = 300.0  # having fallen back, ask the server again after this many seconds
BYTES_PER_SECOND = 1000    # for a file of unknown length: far more than Opus at pendant quality needs


class WhisperServerError(HostedError):
    """The server could not be used. `unavailable` means it might work later (it is down, busy
    or broken) and so local Whisper may stand in; otherwise a setting needs changing."""

    def __init__(self, message: str, *, unavailable: bool = False) -> None:
        super().__init__(message)
        self.unavailable = unavailable


def timeout_for(seconds: float) -> float:
    """How long to wait for a transcript of this much audio: a server working at half the speed of
    speech still finishes in time."""
    return BASE_TIMEOUT + 2 * max(seconds, 0.0)


def _say(message: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}", file=sys.stderr, flush=True)


def _call(method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float,
          base: str) -> tuple[int, bytes]:
    """One request. Returns (status, body); only a server that cannot be talked to raises."""
    parts = urlsplit(url)
    connect = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = connect(parts.hostname or "", parts.port, timeout=CONNECT_TIMEOUT)
    try:
        connection.connect()
        connection.sock.settimeout(timeout)  # from here the server may take as long as the audio needs
        connection.request(method, parts.path or "/", body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()
    except (TimeoutError, socket.timeout):
        raise WhisperServerError(f"the Whisper server at {base} took too long to answer",
                                 unavailable=True) from None
    except (OSError, http.client.HTTPException):
        raise WhisperServerError(f"could not reach the Whisper server at {base}", unavailable=True) from None
    finally:
        connection.close()


def _detail(body: bytes) -> str:
    """The reason a server gave for refusing, from the usual `{"error": {"message": ...}}` or
    `{"detail": ...}` shapes, or else the start of what it said."""
    text = body.decode(errors="replace")
    try:
        found = json.loads(text)
    except ValueError:
        return " ".join(text.split())[:200]
    if isinstance(found, dict):
        error = found.get("error")
        found = error.get("message") if isinstance(error, dict) else (error or found.get("detail") or found)
    return " ".join(str(found).split())[:200]


def _refused(status: int, body: bytes, base: str, missing: str) -> WhisperServerError:
    """The plain explanation for a reply that was not a success."""
    if status in (401, 403):
        return WhisperServerError(f"the Whisper server at {base} did not accept the key, or needs one")
    if status == 404:
        return WhisperServerError(missing)
    if status >= 500 or status in (408, 429):
        return WhisperServerError(f"the Whisper server at {base} is not working right now (error {status})",
                                  unavailable=True)
    return WhisperServerError(f"the Whisper server at {base} refused the request (error {status}): {_detail(body)}")


def _headers(api_key: str | None, more: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json", **(more or {})}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def check_whisper_server(url: str, model: str = DEFAULT_MODEL, api_key: str | None = None) -> None:
    """Confirm a Whisper server is there, accepts the key, and has the model, sending no audio.

    Raises WhisperServerError with a plain explanation if not. `whisper-1` is accepted
    whatever the server lists: servers answer to it as an alias for the model they run.
    """
    base = url.rstrip("/")
    status, body = _call("GET", f"{base}/models", _headers(api_key), None, CHECK_TIMEOUT, base)
    if status != 200:
        raise _refused(status, body, base,
                       f"the server at {base} does not answer like a Whisper server. "
                       "The address usually ends in /v1")
    try:
        listed = json.loads(body)["data"]
        names = {item["id"] for item in listed if isinstance(item, dict) and isinstance(item.get("id"), str)}
    except (ValueError, KeyError, TypeError):
        raise WhisperServerError(f"the server at {base} does not answer like a Whisper server. "
                                 "The address usually ends in /v1") from None
    # A server may list a model by its full name, such as Systran/faster-whisper-large-v3.
    if model != DEFAULT_MODEL and model not in names and not any(n.endswith("/" + model) for n in names):
        raise WhisperServerError(f"the Whisper server does not have the model {model}")


def parse_transcription(reply: object) -> list[Utterance]:
    """Lines with their times from a `verbose_json` reply, in the form local Whisper gives them.

    Segments below the confidence local Whisper is held to are dropped, as it drops them. A
    server that sent plain text with no segments gives one line for the whole recording.
    """
    if not isinstance(reply, dict):
        raise WhisperServerError("the Whisper server's reply was not in the expected format")
    segments = reply.get("segments")
    number = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool)  # noqa: E731
    if not isinstance(segments, list):
        text = str(reply.get("text") or "").strip()
        length = reply.get("duration")
        return [Utterance(0, int(length * 1000) if number(length) else 0, text)] if text else []
    utterances = []
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        start, end = seg.get("start"), seg.get("end")
        if not text or not number(start) or not number(end):
            continue
        confidence = seg.get("avg_logprob")
        if number(confidence) and confidence < MIN_AVG_LOGPROB:
            continue
        utterances.append(Utterance(int(start * 1000), int(end * 1000), text))
    return utterances


def _form(fields: dict[str, str], filename: str, content: bytes, content_type: str) -> tuple[bytes, str]:
    """A multipart/form-data body with one file, and the Content-Type header that goes with it."""
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
             for name, value in fields.items()]
    safe = filename.replace('"', "").replace("\r", "").replace("\n", "")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{safe}"\r\n'
                 f"Content-Type: {content_type}\r\n\r\n".encode())
    parts += [content, f"\r\n--{boundary}--\r\n".encode()]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class ExternalWhisperTranscriber:
    """Sends each recording to a Whisper server, and to local Whisper if the server is out."""

    takes_length = True  # `transcribe` is told how long the recording is, to set its patience

    def __init__(self, url: str, model: str = DEFAULT_MODEL, api_key: str | None = None,
                 language: str | None = None, fallback: Callable[[], object] | None = None,
                 log: Callable[[str], None] = _say, clock: Callable[[], float] = time.monotonic) -> None:
        if not url:
            raise WhisperServerError("add the Whisper server's address in Settings first")
        self._base = url.rstrip("/")
        self._model = model or DEFAULT_MODEL
        self._key = api_key
        self._language = language
        self._fallback_factory = fallback  # makes local Whisper if it is ready here, else returns None
        self._fallback = None
        self._fallback_made = False
        self._log = log
        self._clock = clock
        self._server_down_until = 0.0
        self._path: str | None = None  # "server" or "local": which one handled the last recording
        self._server_name = f"whisper-server:{self._model}"
        self.name = self._server_name  # becomes local Whisper's name for a recording it had to do

    def transcribe(self, audio_path: Path, duration_ms: int | None = None) -> list[Utterance]:
        seconds = duration_ms / 1000 if duration_ms else audio_path.stat().st_size / BYTES_PER_SECOND
        if self._clock() >= self._server_down_until:
            try:
                utterances = self._on_server(audio_path, seconds)
            except WhisperServerError as err:
                if not err.unavailable:
                    raise  # a setting to fix, not an outage: leave the recording queued
                reason = str(err)
            else:
                self.name = self._server_name
                self._used("server", f"transcribing on the Whisper server at {self._base} ({self._model})")
                return utterances
        else:
            reason = "the Whisper server was unavailable a moment ago"
        local = self._local()
        if local is None:
            raise WhisperServerError(
                f"{reason}, and this computer's speech model is not downloaded, so the recording is kept "
                "for the next try", unavailable=True)
        self._server_down_until = self._clock() + RETRY_SERVER_AFTER
        self._used("local", f"{reason}; transcribing on this computer with local Whisper instead")
        utterances = local.transcribe(audio_path)
        self.name = local.name
        return utterances

    def _used(self, path: str, message: str) -> None:
        """Say which engine is working, when that changes."""
        if self._path != path:
            self._path = path
            self._log(message)

    def _local(self):
        if not self._fallback_made:
            self._fallback_made = True
            self._fallback = self._fallback_factory() if self._fallback_factory else None
        return self._fallback

    def _on_server(self, audio_path: Path, seconds: float) -> list[Utterance]:
        fields = {"model": self._model, "response_format": "verbose_json"}
        if self._language:
            fields["language"] = self._language
        kind = mimetypes.guess_type(audio_path.name)[0] or "application/octet-stream"
        body, content_type = _form(fields, audio_path.name, audio_path.read_bytes(), kind)
        status, reply = _call("POST", f"{self._base}/audio/transcriptions",
                              _headers(self._key, {"Content-Type": content_type}), body,
                              timeout_for(seconds), self._base)
        if status != 200:
            raise _refused(status, reply, self._base,
                           f"the Whisper server at {self._base} has no such address or model "
                           f"({self._model}): {_detail(reply)}")
        try:
            return parse_transcription(json.loads(reply))
        except ValueError:
            raise WhisperServerError("the Whisper server's reply was not in the expected format") from None
