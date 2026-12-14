"""The relay: pages kept until the Lifelog has them, freeing only after confirmation,
and the back-off timing. Fake pendant and fake Lifelog; no Bluetooth, no network."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request

import pytest

from limitful import relay as relay_mod
from limitful.protocol import FlashPage, StorageState, parse_pendant_message
from limitful.relay import (Computer, Queue, Relay, SignedOut, Unreachable, encode_pages,
                            page_id, reading_body, tidy_address)

from wire import flash_page, opus_frame

T0 = 1_763_000_000_000


class SyncOutcome:
    """What a pendant sync hands back here: how it ended, and what the pendant held."""

    def __init__(self, reason: str, pages_received: int, state) -> None:
        self.reason = reason
        self.pages_received = pages_received
        self.state = state


def page(index: int, seed: int = 1) -> FlashPage:
    data = flash_page(T0 + index * 1450, [opus_frame(seed + index)])
    return FlashPage(index=index, session=7, seq=0, data=data)


def state(count: int, oldest: int = 1, free: int = 90, total: int = 100) -> StorageState:
    if count == 0:  # the pendant counts nothing when its storage is empty
        return StorageState(oldest_flash_page=0, newest_flash_page=0,
                            current_storage_session=7, free_capture_pages=free,
                            total_capture_pages=total)
    return StorageState(oldest_flash_page=oldest, newest_flash_page=oldest + count - 1,
                        current_storage_session=7, free_capture_pages=free,
                        total_capture_pages=total)


# --- fakes --------------------------------------------------------------------


class FakeQueue:
    """The queue, in memory: pages, and which of them the Lifelog has."""

    def __init__(self) -> None:
        self.pages: dict[str, FlashPage] = {}  # id -> page, insertion ordered
        self.have: set[str] = set()
        self.notes: list[str] = []

    def save(self, pages) -> None:
        for p in pages:
            self.pages.setdefault(page_id(p), p)

    def pending(self, max_bytes: int = relay_mod.UPLOAD_BYTES):
        out, size = [], 0
        for pid, p in self.pages.items():
            if pid in self.have:
                continue
            if out and size + len(p.data) > max_bytes:
                break
            out.append(p)
            size += len(p.data)
        return out

    def mark_uploaded(self, ids) -> None:
        self.have.update(ids)

    def uploaded(self, ids) -> list[bool]:
        return [pid in self.have for pid in ids]

    def stored_order(self):
        return [(p.index, pid) for pid, p in self.pages.items()]

    def waiting(self) -> int:
        return sum(1 for pid in self.pages if pid not in self.have)

    def note(self, what) -> None:
        self.notes.append(what)


class FakeConnection:
    """A pendant, minus the Bluetooth: hands out pages, remembers what it was told to free."""

    def __init__(self, pages, st, reason: str = "caught_up") -> None:
        self.pages = pages
        self.state = st
        self.reason = reason
        self.acked: list[int] = []
        self.closed = False
        self.battery_level = 87
        self.sync_error: Exception | None = None

    async def battery(self):
        return self.battery_level

    async def sync(self, queue, *, on_progress=None):
        if self.sync_error:
            raise self.sync_error
        queue.save(self.pages)
        if on_progress:
            on_progress(len(self.pages), self.state.page_count)
        return SyncOutcome(self.reason, len(self.pages), self.state)

    def write_acknowledge(self, up_to) -> None:
        self.acked.append(up_to)

    async def close(self) -> None:
        self.closed = True  # closing twice is harmless


class FakeComputer:
    """The Lifelog, minus the network: what it got, in what order."""

    def __init__(self, *, up: bool = True) -> None:
        self.up = up
        self.sent: list[list[FlashPage]] = []
        self.finishes = 0
        self.reports: list[dict] = []
        self.calls: list[str] = []

    def _check_up(self, what: str) -> None:
        self.calls.append(what)
        if not self.up:
            raise Unreachable("no route to host")

    def upload(self, pages) -> dict:
        self._check_up("upload")
        assert all(p.data for p in pages), "an empty page is not a page"
        self.sent.append(list(pages))
        return {"received": len(pages), "new": len(pages), "discarded": 0}

    def finish(self) -> dict:
        self._check_up("finish")
        self.finishes += 1
        return {"recordings": 1, "waiting": 0}

    def report(self, reading) -> dict:
        self._check_up("report")
        self.reports.append(reading)
        return {}


async def one_pass(pages, st=None, computer=None, queue=None, **kwargs):
    connection = FakeConnection(pages, st or state(len(pages)))
    computer = computer if computer is not None else FakeComputer()
    queue = queue if queue is not None else FakeQueue()
    relay = Relay(queue, lambda _timeout: connection, computer, **kwargs)
    await relay.cycle()
    return relay, connection, computer, queue


# --- the rules -----------------------------------------------------------------


def test_nothing_is_freed_before_the_server_confirms_it():
    async def go():
        pages = [page(1), page(2)]
        computer = FakeComputer()
        computer.up = False  # the Lifelog is down: nothing can be confirmed yet
        relay, connection, computer, queue = await one_pass(pages, computer=computer)
        assert connection.acked == [], "freed before the Lifelog confirmed"
        assert queue.waiting() == 2
        # The Lifelog comes back. A fresh pass: the pages go out, and only then does
        # the pendant hear it may free them.
        computer.up = True
        relay2, connection2, _, queue2 = await one_pass([], state(0), computer=computer)
        assert queue2.waiting() == 0, "the pages that waited never went out"
        assert connection2.acked == [], "freed pages the Lifelog never confirmed"
        assert connection.acked == [], "freed on a connection the pass had closed"
    asyncio.run(go())


def test_freed_only_after_the_lifelog_has_the_pages():
    async def go():
        pages = [page(1), page(2)]
        queue = FakeQueue()
        connection = FakeConnection(pages, state(2, oldest=1, free=80, total=100))
        computer = FakeComputer()
        relay = Relay(queue, lambda _t: connection, computer)
        # A pass where the pendant is there and the Lifelog has the pages from before.
        await relay.cycle()
        assert queue.waiting() == 0
        assert connection.acked == [2], "never freed after the Lifelog confirmed"
        assert any("may delete" in note for note in queue.notes), "no freeing was noted"
    asyncio.run(go())


def test_a_page_the_server_never_got_stops_the_freeing():
    async def go():
        pages = [page(1), page(2), page(3)]
        queue = FakeQueue()
        queue.save(pages)
        connection = FakeConnection([], state(0))
        relay = Relay(queue, lambda _t: connection, FakeComputer())
        relay._open = connection
        # The Lifelog has the first two; the third is missing in transfer.
        queue.mark_uploaded([page_id(pages[0]), page_id(pages[1])])
        assert relay.free_after_upload() is None
        assert connection.acked == [], "freed past a page the Lifelog is missing"
        # When the missing page arrives, freeing may go up to the newest.
        queue.mark_uploaded([page_id(pages[2])])
        assert relay.free_after_upload() == 3
        assert connection.acked == [3]
    asyncio.run(go())


def test_a_failed_upload_keeps_the_pages_here():
    async def go():
        pages = [page(1), page(2)]
        computer = FakeComputer()
        computer.up = False
        relay, connection, computer, queue = await one_pass(pages, computer=computer)
        assert queue.waiting() == 2
        assert relay.status["computer"] == "unreachable"
        assert connection.acked == []
        # Nothing was lost: the same pages go out when the Lifelog comes back.
        computer.up = True
        relay.computer_failed_at = float("-inf")  # past the retry wait
        await asyncio.to_thread(relay.pass_on)
        assert queue.waiting() == 0
        assert [p.index for batch in computer.sent for p in batch] == [1, 2]
    asyncio.run(go())


def test_a_server_that_is_down_does_not_lose_pages():
    async def go():
        clock = {"t": 0.0}
        pages = [page(i) for i in (1, 2, 3)]
        computer = FakeComputer(up=False)
        queue = FakeQueue()
        connection = FakeConnection(pages, state(3, oldest=1))
        relay = Relay(queue, lambda _t: connection, computer, now=lambda: clock["t"])

        await relay.cycle()
        assert queue.waiting() == 3, "pages were lost while the server was down"
        assert connection.acked == [], "freed while the server was down"
        assert connection.closed, "the connection was left open"

        # More recordings arrive while the server is still down; the pendant keeps them.
        clock["t"] += relay_mod.AGAIN_AFTER_S + 1
        connection2 = FakeConnection([page(4), page(5)], state(2, oldest=4))
        relay._find = lambda _t: connection2
        await relay.cycle()
        assert queue.waiting() == 5, "the new pages were lost too"
        assert connection2.acked == []

        # The Lifelog returns: everything that waited goes out, oldest first.
        computer.up = True
        clock["t"] += relay_mod.PASS_EVERY_S + 1
        relay._find = lambda _t: None
        await relay.cycle()
        assert queue.waiting() == 0
        assert [p.index for batch in computer.sent for p in batch] == [1, 2, 3, 4, 5]
        assert computer.finishes >= 1, "the batch was never finished"
    asyncio.run(go())


def test_the_finish_call_comes_after_the_upload():
    async def go():
        relay, _, computer, _ = await one_pass([page(1), page(2)])
        kinds = computer.calls
        assert kinds[0] == "upload"
        assert "finish" in kinds and kinds.index("finish") > kinds.index("upload")
        # A pass with nothing new does not call finish again.
        relay2, _, computer2, _ = await one_pass([], state(0))
        assert "finish" not in computer2.calls
    asyncio.run(go())


def test_the_reading_goes_with_action_and_units():
    body = reading_body({"battery": 87, "pages": 10, "free_pages": 50, "total_pages": 100})
    assert body["action"] == "reading"
    assert body["minutes_waiting"] == round(10 * relay_mod.PAGE_SECONDS / 60, 1)
    assert body["hours_free"] == round(50 * relay_mod.PAGE_SECONDS / 3600, 1)


def test_the_reading_counts_what_was_just_freed():
    async def go():
        pages = [page(1), page(2)]
        queue = FakeQueue()
        connection = FakeConnection(pages, state(2, oldest=1, free=80, total=100))
        computer = FakeComputer()
        relay = Relay(queue, lambda _t: connection, computer)
        await relay.cycle()
        assert computer.reports, "no reading was sent"
        reading = computer.reports[0]
        assert reading["pages"] == 0, "pages just freed are not still waiting"
        # The two freed pages are space again: 80 free + 2 freed = 82, of 100.
        assert reading["free_pages"] == 82
        assert reading["battery"] == 87
    asyncio.run(go())


# --- back-off timing -----------------------------------------------------------


def test_the_pendant_is_not_synced_every_time_it_appears():
    async def go():
        clock = {"t": 1000.0}
        pages = [page(1)]
        seen = []

        def find(_timeout):
            seen.append(clock["t"])
            return FakeConnection(pages, state(1))

        computer = FakeComputer()
        queue = FakeQueue()
        relay = Relay(queue, find, computer, now=lambda: clock["t"])
        await relay.cycle()
        clock["t"] += 10  # the pendant flickers at the edge of reach
        await relay.cycle()
        assert len(seen) == 1, "synced again within the cool-down"
        assert relay.status["pendant"] == "away"
        clock["t"] += relay_mod.AGAIN_AFTER_S
        await relay.cycle()
        assert len(seen) == 2, "never synced again after the cool-down"
    asyncio.run(go())


def test_a_down_server_is_not_pounded_every_pass():
    async def go():
        clock = {"t": 0.0}
        computer = FakeComputer(up=False)
        queue = FakeQueue()
        queue.save([page(1)])
        relay = Relay(queue, lambda _t: None, computer, now=lambda: clock["t"],
                      pass_every_s=relay_mod.PASS_EVERY_S)
        try:
            relay.pass_on()
        except Unreachable:
            pass  # the first try happens, and fails, as it should
        assert computer.calls, "the Lifelog was never tried"
        calls_after_first = len(computer.calls)
        clock["t"] += 30  # well inside the retry wait
        try:
            relay.pass_on()
        except Unreachable:
            pytest.fail("tried the down server again too soon")
        assert len(computer.calls) == calls_after_first, "tried the down server again too soon"
        clock["t"] += relay_mod.RETRY_COMPUTER_S
        try:
            relay.pass_on()
        except Unreachable:
            pass
        assert len(computer.calls) > calls_after_first, "never tried again"
    asyncio.run(go())


def test_the_run_loop_waits_between_passes_and_stops():
    async def go():
        passes = []

        relay = Relay(FakeQueue(), lambda _t: None, FakeComputer(),
                      pass_every_s=0.02)

        async def cycle():
            passes.append(asyncio.get_running_loop().time())

        relay.cycle = cycle
        stop = asyncio.Event()

        async def later():
            await asyncio.sleep(0.15)
            stop.set()

        await asyncio.gather(relay.run(stop), later())
        gaps = [b - a for a, b in zip(passes, passes[1:])]
        assert len(passes) >= 2, f"only {len(passes)} pass(es) ran"
        assert all(gap >= 0.015 for gap in gaps), f"passes ran back to back: {gaps}"
        assert relay.stopping or stop.is_set()
    asyncio.run(go())


# --- encode_pages: the same wire format the server parses ----------------------


def test_encode_pages_round_trips_through_the_server_parser():
    pages = [page(1, seed=2), page(2, seed=3), FlashPage(index=3, session=0, seq=0,
                                                         data=flash_page(T0, [opus_frame(9)]))]
    parsed = parse_pendant_message(encode_pages(pages))
    assert [(p.index, p.session, p.seq, p.data) for p in parsed] == \
        [(p.index, p.session, p.seq, p.data) for p in pages]


# --- the real queue (SQLite) ----------------------------------------------------


def test_queue_keeps_pages_until_marked(tmp_path):
    queue = Queue(tmp_path / "queue.db")
    pages = [page(1), page(2)]
    queue.save(pages)
    queue.save(pages)  # saving twice is harmless
    assert [p.index for p in queue.pending()] == [1, 2]
    assert queue.waiting() == 2
    queue.mark_uploaded([page_id(pages[0])])
    assert [p.index for p in queue.pending()] == [2]
    # The audio is dropped once it has gone; the memory of it stays.
    row = queue.db.execute("SELECT data FROM pages WHERE id = ?", (page_id(pages[0]),)).fetchone()
    assert row[0] is None
    assert queue.uploaded([page_id(pages[0]), page_id(pages[1])]) == [True, False]
    queue.note("hello")
    assert queue.notes(5)[0][1] == "hello"
    queue.close()


def test_pending_stops_at_the_byte_limit(tmp_path):
    queue = Queue(tmp_path / "queue.db")
    pages = [page(i) for i in range(1, 6)]
    queue.save(pages)
    one = len(pages[0].data)
    got = queue.pending(one * 2 + 1)
    assert len(got) == 2
    assert len(queue.pending(one * 3 + 1)) == 3
    queue.close()


# --- Computer over HTTP ---------------------------------------------------------


class FakeReply:
    def __init__(self, body: dict | bytes, status: int = 200):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.status = status

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


TOKEN = "test-token-abc123"  # what the fake server hands out at /api/login


def test_computer_signs_in_then_uploads_and_finishes():
    calls = []

    def opener(request, timeout=None):
        url = request.full_url
        # "http://host:4747/api/pages" -> "/api/pages"
        path = "/" + url.split("://", 1)[-1].partition("/")[2]
        calls.append((url, dict(request.header_items()), request.data))
        if path == "/api/login":
            return FakeReply({"token": TOKEN})
        if path == "/api/pages/finish":
            return FakeReply({"recordings": 1})
        return FakeReply({"received": 2, "new": 2})

    computer = Computer("m4server.tail7d9695.ts.net:4747", "hunter2hunter2", opener=opener)
    assert computer.address == "http://m4server.tail7d9695.ts.net:4747"
    computer.upload([page(1), page(2)])
    computer.finish()
    assert calls[0][0].endswith("/api/login")
    assert json.loads(calls[0][2]) == {"passcode": "hunter2hunter2", "token": True}
    assert calls[1][0].endswith("/api/pages")
    assert calls[1][1]["Content-type"] == "application/octet-stream"
    assert calls[1][1]["Authorization"] == "Bearer " + TOKEN
    assert [p.index for p in parse_pendant_message(calls[1][2])] == [1, 2]
    assert calls[2][0].endswith("/api/pages/finish")


def test_computer_reports_what_happened():
    def opener(request, timeout=None):
        if request.full_url.endswith("/api/login"):
            return FakeReply({"token": TOKEN})
        return FakeReply({})

    computer = Computer("http://x:1", "pw", opener=opener)
    computer.report({"action": "reading", "battery": 50, "pages": 1, "free_pages": 2,
                     "total_pages": 3})

    def refused(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 401, "no", {}, None)

    bad = Computer("http://x:1", "pw", opener=refused)
    with pytest.raises(SignedOut):
        bad.sign_in()

    def down(request, timeout=None):
        raise urllib.error.URLError("no route")

    offline = Computer("http://x:1", "pw", opener=down)
    with pytest.raises(Unreachable):
        offline.sign_in()


def test_tidy_address():
    assert tidy_address("m4server.tail7d9695.ts.net:4747") == "http://m4server.tail7d9695.ts.net:4747"
    assert tidy_address("http://100.94.90.53:4747/") == "http://100.94.90.53:4747"
    assert tidy_address("https://x.example") == "https://x.example"
