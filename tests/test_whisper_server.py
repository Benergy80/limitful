"""Transcription by a Whisper server of the user's own, against a stand-in for one.

The stand-in answers the way OpenAI's audio API describes (and faster-whisper-server and
Speaches follow): `GET /v1/models` and `POST /v1/audio/transcriptions` with a multipart form.
"""

import json
import socket
import threading
import time
from datetime import datetime
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from limitful import config, whisper_server
from limitful.hosted import HostedError
from limitful.protocol import FlashPage
from limitful.store import Store
from limitful.transcribe import Utterance, make_transcriber
from limitful.whisper_server import ExternalWhisperTranscriber, WhisperServerError

from wire import flash_page, opus_frame

REPLY = {
    "task": "transcribe", "language": "en", "duration": 2.0, "text": "first thing said second thing",
    "segments": [
        {"id": 0, "start": 0.0, "end": 0.9, "text": " first thing said", "avg_logprob": -0.21},
        {"id": 1, "start": 1.2, "end": 1.9, "text": " second thing ", "avg_logprob": -0.4},
    ],
}


@pytest.fixture
def server():
    """A stand-in Whisper server that records each request and replies as configured."""
    state = {"reply": REPLY, "status": 200, "requests": [], "delay": 0.0,
             "models": {"object": "list", "data": [{"id": "large-v3", "object": "model"}]}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            state["requests"].append({
                "method": self.command, "path": self.path, "headers": dict(self.headers),
                "body": self.rfile.read(length)})
            time.sleep(state["delay"])
            reply = state["models"] if self.path.endswith("/models") else state["reply"]
            body = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
            self.send_response(state["status"])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:  # the caller gave up waiting, as one test makes it do
                pass

        do_POST = do_GET = _answer

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{httpd.server_port}/v1"
    yield state
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def nobody_home():
    """An address where nothing is listening."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{probe.getsockname()[1]}/v1"


def form_of(request):
    """The fields and the file of a multipart request the stand-in received."""
    message = BytesParser().parsebytes(
        b"Content-Type: " + request["headers"]["Content-Type"].encode() + b"\r\n\r\n" + request["body"])
    fields, files = {}, {}
    for part in message.get_payload():
        name = part.get_param("name", header="content-disposition")
        if part.get_filename():
            files[name] = (part.get_filename(), part.get_content_type(), part.get_payload(decode=True))
        else:
            fields[name] = part.get_payload(decode=True).decode()
    return fields, files


class LocalWhisper:
    """Stands in for local Whisper, which is slow to load and not needed to test the fallback."""
    name = "whisper:local-model"

    def __init__(self):
        self.heard = []

    def transcribe(self, audio_path):
        self.heard.append(audio_path.name)
        return [Utterance(0, 800, "said on this computer")]


@pytest.fixture
def audio(tmp_path):
    path = tmp_path / "2026-11-13-09-07-00.ogg"
    path.write_bytes(b"OggS-pretend-audio")
    return path


def quiet(messages=None):
    return (messages if messages is not None else []).append


# --- the request ----------------------------------------------------------------------

def test_the_request_carries_the_audio_the_model_and_asks_for_segments(server, audio):
    service = ExternalWhisperTranscriber(server["url"], "large-v3", language="en", log=quiet())
    service.transcribe(audio, duration_ms=2000)
    request = server["requests"][0]
    assert (request["method"], request["path"]) == ("POST", "/v1/audio/transcriptions")
    fields, files = form_of(request)
    assert fields == {"model": "large-v3", "response_format": "verbose_json", "language": "en"}
    assert files["file"] == (audio.name, "audio/ogg", b"OggS-pretend-audio")
    assert "Authorization" not in request["headers"]  # no key, no header


def test_the_language_is_left_to_the_server_unless_known_and_the_key_goes_as_a_bearer_token(server, audio):
    ExternalWhisperTranscriber(server["url"] + "/", api_key="sk-local-1234", log=quiet()).transcribe(audio)
    request = server["requests"][0]
    assert request["path"] == "/v1/audio/transcriptions"  # a trailing slash on the address does no harm
    assert request["headers"]["Authorization"] == "Bearer sk-local-1234"
    fields, _files = form_of(request)
    assert fields["model"] == "whisper-1" and "language" not in fields


def test_the_wait_grows_with_the_audio(server, audio, monkeypatch):
    waits = []
    real = whisper_server._call
    monkeypatch.setattr(whisper_server, "_call",
                        lambda method, url, headers, body, timeout, base: waits.append(timeout) or real(
                            method, url, headers, body, timeout, base))
    service = ExternalWhisperTranscriber(server["url"], log=quiet())
    service.transcribe(audio, duration_ms=30_000)
    service.transcribe(audio, duration_ms=600_000)
    assert waits == [whisper_server.timeout_for(30), whisper_server.timeout_for(600)]
    assert whisper_server.timeout_for(0) == 60 and whisper_server.timeout_for(600) > whisper_server.timeout_for(30)


# --- the reply, in the form local Whisper gives ----------------------------------------

def test_segments_become_the_lines_local_whisper_makes(server, audio):
    service = ExternalWhisperTranscriber(server["url"], log=quiet())
    assert service.transcribe(audio) == [Utterance(0, 900, "first thing said"), Utterance(1200, 1900, "second thing")]
    assert service.name == "whisper-server:whisper-1"


def test_doubtful_empty_and_broken_segments_are_dropped_as_local_whisper_drops_them():
    reply = {"segments": [
        {"start": 0.5, "end": 1.5, "text": "Hello.", "avg_logprob": -0.3},
        {"start": 2.0, "end": 3.0, "text": "Thank you.", "avg_logprob": -1.0},   # the model's own guess at noise
        {"start": 3.0, "end": 4.0, "text": "   "},
        {"start": "soon", "end": 5.0, "text": "No usable time."},
        {"start": 6.0, "end": 7.25, "text": "No score given."},
        "not a segment",
    ]}
    assert whisper_server.parse_transcription(reply) == [
        Utterance(500, 1500, "Hello."), Utterance(6000, 7250, "No score given.")]
    assert whisper_server.parse_transcription({"segments": [], "text": ""}) == []  # silence


def test_a_server_that_sends_only_text_gives_one_line_for_the_recording():
    assert whisper_server.parse_transcription({"text": " Just words. ", "duration": 4.5}) == [
        Utterance(0, 4500, "Just words.")]
    assert whisper_server.parse_transcription({"text": ""}) == []
    with pytest.raises(WhisperServerError, match="not in the expected format"):
        whisper_server.parse_transcription(["nonsense"])


# --- which engine, and the fallback --------------------------------------------------------

def test_the_external_engine_is_chosen_from_settings_and_needs_an_address():
    config.update(transcriber="external", whisper_url="http://colossus:8000/v1/", whisper_model="large-v3",
                  whisper_api_key="sk-abc")
    assert config.transcriber() == "external"
    engine = make_transcriber("external")
    assert isinstance(engine, ExternalWhisperTranscriber) and engine.name == "whisper-server:large-v3"
    config.update(whisper_url=None)
    with pytest.raises(HostedError, match="address in Settings"):
        make_transcriber("external")
    with pytest.raises(ValueError, match="local, deepgram or external"):
        make_transcriber("elsewhere")


def test_the_fallback_is_local_whisper_only_if_its_model_is_already_here(monkeypatch):
    from limitful import speech_model

    config.update(whisper_url="http://colossus:8000/v1")
    made = []

    class Loaded:
        def __init__(self, model, language, device):
            made.append(model)

    monkeypatch.setattr("limitful.transcribe.WhisperTranscriber", Loaded)
    monkeypatch.setattr(speech_model, "ready", lambda model=None: False)
    assert make_transcriber("external", "large-v3-turbo")._local() is None and made == []  # nothing to download
    monkeypatch.setattr(speech_model, "ready", lambda model=None: True)
    assert isinstance(make_transcriber("external", "large-v3-turbo")._local(), Loaded) and made == ["large-v3-turbo"]


def test_an_unreachable_server_falls_back_to_local_whisper_and_says_so(nobody_home, audio):
    said, local = [], LocalWhisper()
    service = ExternalWhisperTranscriber(nobody_home, fallback=lambda: local, log=quiet(said))
    assert service.transcribe(audio) == [Utterance(0, 800, "said on this computer")]
    assert service.name == "whisper:local-model" and local.heard == [audio.name]  # the record says who did it
    assert len(said) == 1 and "could not reach the Whisper server" in said[0] and "local Whisper" in said[0]


@pytest.mark.parametrize("status", [500, 502, 503, 429])
def test_a_server_that_is_broken_or_busy_falls_back_too(server, audio, status):
    server["status"], server["reply"] = status, {"error": {"message": "overloaded"}}
    local = LocalWhisper()
    service = ExternalWhisperTranscriber(server["url"], fallback=lambda: local, log=quiet())
    assert service.transcribe(audio)[0].text == "said on this computer"


def test_a_server_that_takes_too_long_falls_back(server, audio, monkeypatch):
    monkeypatch.setattr(whisper_server, "BASE_TIMEOUT", 0.2)
    server["delay"] = 1.5
    said, local = [], LocalWhisper()
    service = ExternalWhisperTranscriber(server["url"], fallback=lambda: local, log=quiet(said))
    assert service.transcribe(audio, duration_ms=100)[0].text == "said on this computer"
    assert "took too long" in said[0]


def test_the_server_is_asked_again_once_the_wait_is_over_and_used_when_it_is_back(server, nobody_home, audio):
    now = [1000.0]
    said, local = [], LocalWhisper()
    service = ExternalWhisperTranscriber(nobody_home, fallback=lambda: local, log=quiet(said), clock=lambda: now[0])
    service.transcribe(audio)
    service.transcribe(audio)  # still within the wait: the server is not tried again for each recording
    assert local.heard == [audio.name, audio.name] and len(said) == 1
    service._base = server["url"]  # the server comes back
    service.transcribe(audio)
    assert local.heard == [audio.name] * 3 and server["requests"] == []  # not yet: it was down a moment ago
    now[0] += whisper_server.RETRY_SERVER_AFTER + 1
    assert service.transcribe(audio)[0].text == "first thing said"
    assert service.name == "whisper-server:whisper-1" and len(server["requests"]) == 1
    assert len(said) == 2 and said[-1].startswith("transcribing on the Whisper server at http://127.0.0.1")


def test_without_a_local_model_the_recording_is_left_to_try_again(nobody_home, audio):
    service = ExternalWhisperTranscriber(nobody_home, fallback=lambda: None, log=quiet())
    with pytest.raises(WhisperServerError, match="could not reach.*not downloaded.*kept for the next try") as err:
        service.transcribe(audio)
    assert isinstance(err.value, HostedError) and err.value.unavailable
    assert service._server_down_until == 0.0  # nothing stands in, so the server is asked again next time


@pytest.mark.parametrize("status, words", [(401, "did not accept the key"), (404, "no such address or model"),
                                          (400, "refused the request")])
def test_a_refusal_is_a_setting_to_fix_not_an_outage(server, audio, status, words):
    server["status"], server["reply"] = status, {"detail": "Model 'nope' is not installed locally"}
    local = LocalWhisper()
    service = ExternalWhisperTranscriber(server["url"], "nope", fallback=lambda: local, log=quiet())
    with pytest.raises(WhisperServerError, match=words) as err:
        service.transcribe(audio)
    assert not err.value.unavailable and local.heard == []


def test_a_reply_that_is_not_json_is_an_error_not_silence(server, audio):
    server["reply"] = b"<html>login</html>"
    with pytest.raises(WhisperServerError, match="not in the expected format"):
        ExternalWhisperTranscriber(server["url"], log=quiet()).transcribe(audio)


# --- through the store: lines, times, and audio that stays queued ----------------------------

def _store_with_audio(tmp_path):
    t0 = int(datetime(2026, 11, 13, 9, 7, 0).timestamp() * 1000)
    store = Store(tmp_path)
    frames = [opus_frame(i) for i in range(50)]  # 1 s per page
    for index, ts in [(0, t0), (1, t0 + 1000), (2, t0 + 60_000), (3, t0 + 120_000)]:
        store.add_page(FlashPage(index=index, session=1, seq=0,
                                 data=flash_page(ts, frames if index != 3 else frames[:10])))
    store.commit()
    store.export_audio()
    return store, t0


def test_lines_keep_their_times_so_playback_and_search_work(server, tmp_path):
    store, t0 = _store_with_audio(tmp_path)
    service = ExternalWhisperTranscriber(server["url"], log=quiet())
    added, _files = store.transcribe_pending(service)
    assert added == 4 and len(server["requests"]) == 2  # the 0.2 s recording is too short to send
    rows = store.db.execute("SELECT start_ms, end_ms, text FROM utterances ORDER BY start_ms").fetchall()
    assert rows[:2] == [(t0, t0 + 900, "first thing said"), (t0 + 1200, t0 + 1900, "second thing")]
    assert {engine for (engine,) in store.db.execute("SELECT engine FROM transcriptions")} == {"whisper-server:whisper-1"}
    assert store.pending_transcription() == []  # the too-short recording is settled with no lines, as for local
    store.close()


def test_what_the_server_cannot_do_stays_queued_and_what_local_does_is_recorded(nobody_home, tmp_path):
    store, _t0 = _store_with_audio(tmp_path)
    waiting = len(store.pending_transcription())
    with pytest.raises(WhisperServerError):
        store.transcribe_pending(ExternalWhisperTranscriber(nobody_home, fallback=lambda: None, log=quiet()))
    assert len(store.pending_transcription()) == waiting  # nothing was dropped or marked done

    local = LocalWhisper()
    store.transcribe_pending(ExternalWhisperTranscriber(nobody_home, fallback=lambda: local, log=quiet()))
    assert len(local.heard) == 2
    assert {engine for (engine,) in store.db.execute("SELECT engine FROM transcriptions")} == {"whisper:local-model"}
    store.close()


# --- checking the settings before they are saved ---------------------------------------------

def test_checking_a_server_sends_no_audio_and_sends_the_key(server):
    whisper_server.check_whisper_server(server["url"], "large-v3", "sk-1234")
    request = server["requests"][0]
    assert (request["method"], request["path"], request["body"]) == ("GET", "/v1/models", b"")
    assert request["headers"]["Authorization"] == "Bearer sk-1234" and len(server["requests"]) == 1


def test_whisper_1_is_accepted_whatever_the_server_lists_and_other_names_are_not(server):
    whisper_server.check_whisper_server(server["url"], "whisper-1")   # an alias servers answer to
    whisper_server.check_whisper_server(server["url"], "large-v3")
    server["models"] = {"data": [{"id": "Systran/faster-whisper-large-v3"}]}
    whisper_server.check_whisper_server(server["url"], "Systran/faster-whisper-large-v3")
    whisper_server.check_whisper_server(server["url"], "faster-whisper-large-v3")  # without the owner's name
    with pytest.raises(WhisperServerError, match="does not have the model small"):
        whisper_server.check_whisper_server(server["url"], "small")


def test_checking_explains_each_way_it_can_go_wrong_in_plain_words(server, nobody_home):
    with pytest.raises(WhisperServerError, match="could not reach the Whisper server at http://127.0.0.1"):
        whisper_server.check_whisper_server(nobody_home)
    server["status"] = 401
    with pytest.raises(WhisperServerError, match="did not accept the key, or needs one"):
        whisper_server.check_whisper_server(server["url"], api_key="wrong")
    server["status"] = 404
    with pytest.raises(WhisperServerError, match="does not answer like a Whisper server.*ends in /v1"):
        whisper_server.check_whisper_server(server["url"])
    server["status"], server["models"] = 200, b"<html>hello</html>"
    with pytest.raises(WhisperServerError, match="does not answer like a Whisper server"):
        whisper_server.check_whisper_server(server["url"])
    server["status"] = 503
    with pytest.raises(WhisperServerError, match="not working right now"):
        whisper_server.check_whisper_server(server["url"])
