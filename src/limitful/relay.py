"""Relay: sync the pendant with this computer's Bluetooth and hand the pages to a Lifelog.

The phone app does the same job (`mobile/`); this is its twin in Python, for a Mac that is
often away from the computer holding the Lifelog. Either device can sync the pendant. Pages
are kept here (in SQLite) until the Lifelog has them, and the pendant is only told it may
delete a page once the Lifelog confirmed it got that page.

Bluetooth and the HTTP calls are handed in, so every rule here runs in tests.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

from . import config
from .protocol import PAGE_SECONDS, FlashPage

# Timing, the same values the phone app uses (mobile/src/service.ts and engine.ts).
PASS_EVERY_S = 60.0        # how often to run a pass
AGAIN_AFTER_S = 60.0       # a pendant at the edge of reach comes and goes; do not sync every time
RETRY_COMPUTER_S = 60.0    # once the Lifelog is unreachable, wait this long before trying again
COMPUTER_TIMEOUT_S = 20.0
UPLOAD_BYTES = 2 << 20     # at most this much audio in one upload
KEEP_SENT_DAYS = 60        # how long a page is remembered as passed on, so it is never sent twice
SCAN_S = 8.0
NOTE_LIMIT = 200
SETTLE_S = 6.0             # the newest page the pendant counts is often still being written


class RelayError(Exception):
    pass


class SignedOut(RelayError):
    """The Lifelog refused the passcode or ended the session."""


class Unreachable(RelayError):
    """The Lifelog could not be reached, or answered with an error."""


def page_id(page: FlashPage) -> str:
    """The page's name on the Lifelog: the SHA-256 of its bytes, hex."""
    return hashlib.sha256(page.data).hexdigest()


def encode_pages(pages: Iterable[FlashPage]) -> bytes:
    """Pages as the pendant sends them: one StorageBuffer after another.

    The same wire format `parse_pendant_message` reads, and the body of POST /api/pages.
    """
    def varint(value: int) -> bytes:
        out = bytearray()
        while value >= 0x80:
            out.append(0x80 | (value & 0x7F))
            value >>= 7
        out.append(value)
        return bytes(out)

    def int_field(tag: int, value: int) -> bytes:
        return bytes([tag]) + varint(value)

    def bytes_field(tag: int, value: bytes) -> bytes:
        return bytes([tag]) + varint(len(value)) + value

    def storage_buffer(page: FlashPage) -> bytes:
        # Like the pendant, leave out fields whose value is zero. Wire tags are
        # field << 3 | wire type: the integers are varints (type 0), the page bytes
        # are length-delimited (type 2). This is what parse_pendant_message reads.
        body = (int_field(0x10, page.session) if page.session else b"") \
            + (int_field(0x20, page.seq) if page.seq else b"") \
            + (int_field(0x28, page.index) if page.index else b"") \
            + bytes_field(0x32, page.data)
        return bytes_field(0x12, body)

    return b"".join(storage_buffer(page) for page in pages)


# --- the queue ---------------------------------------------------------------


class Queue:
    """Pages kept on this computer, in SQLite, until the Lifelog has them.

    Every page is written here before the pendant is told it may delete anything.
    """

    def __init__(self, path: str | os.PathLike) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS pages (
              id TEXT PRIMARY KEY,           -- SHA-256 of the page, as the Lifelog names it
              session INTEGER NOT NULL,
              idx INTEGER NOT NULL,
              seq INTEGER NOT NULL,
              data BLOB,                     -- dropped once the Lifelog has the page
              saved REAL NOT NULL,
              uploaded REAL
            );
            CREATE INDEX IF NOT EXISTS pages_waiting ON pages (uploaded) WHERE uploaded IS NULL;
            CREATE TABLE IF NOT EXISTS notes (at REAL NOT NULL, what TEXT NOT NULL);
        """)
        self.db.execute("DELETE FROM pages WHERE uploaded < ?", (time.time() - KEEP_SENT_DAYS * 86400,))
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def save(self, pages: list[FlashPage]) -> None:
        """Keep pages for good. One already held is left as it is."""
        now = time.time()
        self.db.executemany(
            "INSERT OR IGNORE INTO pages (id, session, idx, seq, data, saved) VALUES (?, ?, ?, ?, ?, ?)",
            [(page_id(page), page.session, page.index, page.seq, page.data, now)
             for page in pages])
        self.db.commit()

    def pending(self, max_bytes: int = UPLOAD_BYTES) -> list[FlashPage]:
        """The oldest pages not yet passed on, up to about `max_bytes` of them."""
        rows = self.db.execute(
            "SELECT session, idx, seq, data FROM pages WHERE uploaded IS NULL ORDER BY rowid").fetchall()
        out: list[FlashPage] = []
        size = 0
        for session, idx, seq, data in rows:
            if out and size + len(data) > max_bytes:
                break
            out.append(FlashPage(index=idx, session=session, seq=seq, data=bytes(data)))
            size += len(data)
        return out

    def mark_uploaded(self, ids: list[str]) -> None:
        """The Lifelog has these: drop their audio, remember that they went."""
        now = time.time()
        for start in range(0, len(ids), 500):
            some = ids[start:start + 500]
            self.db.execute(
                f"UPDATE pages SET uploaded = ?, data = NULL WHERE id IN ({','.join('?' * len(some))})",
                [now, *some])
        self.db.commit()

    def uploaded(self, ids: list[str]) -> list[bool]:
        """Which of these the Lifelog has."""
        have = {row[0] for row in self.db.execute(
            "SELECT id FROM pages WHERE uploaded IS NOT NULL")}
        return [pid in have for pid in ids]

    def stored_order(self) -> list[tuple[int, str]]:
        """(index, id) of every stored page, oldest first."""
        return self.db.execute("SELECT idx, id FROM pages ORDER BY rowid").fetchall()

    def waiting(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM pages WHERE uploaded IS NULL").fetchone()[0]

    def note(self, what: str) -> None:
        self.db.execute("INSERT INTO notes (at, what) VALUES (?, ?)", (time.time(), what))
        self.db.execute(
            "DELETE FROM notes WHERE rowid <= (SELECT MAX(rowid) FROM notes) - ?", (NOTE_LIMIT,))
        self.db.commit()

    def notes(self, limit: int = 30) -> list[tuple[float, str]]:
        return self.db.execute(
            "SELECT at, what FROM notes ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()


# --- the Lifelog -------------------------------------------------------------


def tidy_address(typed: str) -> str:
    """What was typed, as an address: "host:4747" becomes "http://host:4747"."""
    text = typed.strip().rstrip("/")
    return text if text.startswith(("http://", "https://")) else f"http://{text}"


class Computer:
    """The Lifelog over HTTP: signing in with the passcode, and handing it pages.

    The connection is plain HTTP, like the phone app's: use Tailscale or a trusted network.
    The token stays in memory; only the passcode is saved, in the settings file.
    """

    def __init__(self, address: str, passcode: str, *, opener=urllib.request.urlopen,
                 timeout: float = COMPUTER_TIMEOUT_S) -> None:
        self.address = tidy_address(address)
        self.passcode = passcode
        self._opener = opener
        self._timeout = timeout
        self._token: str | None = None

    def _call(self, path: str, content_type: str, body: bytes, *, signed_in: bool = False) -> dict:
        headers = {"Content-Type": content_type}
        if signed_in:
            if not self._token:
                self.sign_in()
            headers["Authorization"] = f"Bearer {self._token}"
        request = urllib.request.Request(self.address + path, data=body, headers=headers)
        try:
            with self._opener(request, timeout=self._timeout) as reply:
                return json.loads(reply.read() or b"{}")
        except urllib.error.HTTPError as err:
            if err.code == 401 and signed_in:
                self._token = None  # the session ended; sign in again next time
                raise SignedOut("the Lifelog ended this session") from None
            if err.code == 401:
                raise SignedOut("that is not the passcode, or phone access is off") from None
            if err.code == 429:
                raise SignedOut("too many wrong passcodes; waiting five minutes") from None
            raise Unreachable(f"the Lifelog answered {err.code}") from None
        except (OSError, urllib.error.URLError, TimeoutError, ValueError) as err:
            raise Unreachable(str(err) or type(err).__name__) from None

    def sign_in(self) -> str:
        """A session token for the passcode."""
        body = json.dumps({"passcode": self.passcode, "token": True}).encode()
        token = self._call("/api/login", "application/json", body).get("token")
        if not isinstance(token, str) or not token:
            raise SignedOut("that address answered, but not like a Lifelog")
        self._token = token
        return token

    def upload(self, pages: list[FlashPage]) -> dict:
        if not pages:
            return {}
        return self._call("/api/pages", "application/octet-stream", encode_pages(pages),
                          signed_in=True)

    def finish(self) -> dict:
        return self._call("/api/pages/finish", "application/json", b"{}", signed_in=True)

    def report(self, reading: dict) -> dict:
        return self._call("/api/pendant", "application/json", json.dumps(reading).encode(),
                          signed_in=True)


# --- the relay ----------------------------------------------------------------


def relay_dir() -> Path:
    """Where the relay keeps its queue, and its login item logs."""
    from .autostart import relay_log_dir

    return relay_log_dir()


def saved() -> dict:
    """The relay's settings: the Lifelog's address and passcode."""
    return config.relay()


def configure(address: str | None = None, passcode: str | None = None) -> dict:
    """Save the relay settings, the way every other secret is saved."""
    return config.set_relay(address, passcode)


def relay_dir() -> Path:
    """Where the relay keeps its queue, and where its login item logs."""
    from .autostart import relay_log_dir

    return relay_log_dir()


def saved() -> dict:
    """The relay's settings: the Lifelog's address and passcode."""
    return config.relay()


def configure(address: str | None = None, passcode: str | None = None) -> dict:
    """Save the relay settings, the way every other secret is saved."""
    return config.set_relay(address, passcode)


def reading_body(reading: dict) -> dict:
    """A pendant reading as POST /api/pendant {"action": "reading", ...} wants it."""
    body = dict(reading)
    body["action"] = "reading"
    body["minutes_waiting"] = round(body["pages"] * PAGE_SECONDS / 60, 1)
    body["hours_free"] = round(body["free_pages"] * PAGE_SECONDS / 3600, 1)
    return body


class Relay:
    """One job, over and over: copy the pendant's pages here, give them to the Lifelog,
    and only then let the pendant delete them.

    `find` looks for the pendant and returns an open `Connection`, or None if none is
    advertising. `computer` is the Lifelog. `now` and `sleep` exist for tests.
    """

    def __init__(self, queue: Queue, find: Callable[[float], "Connection | None"], computer: Computer,
                 *, now: Callable[[], float] = time.time, sleep: Callable[[float], object] | None = None,
                 scan_s: float = SCAN_S, pass_every_s: float = PASS_EVERY_S,
                 again_after_s: float = AGAIN_AFTER_S, retry_computer_s: float = RETRY_COMPUTER_S,
                 upload_bytes: int = UPLOAD_BYTES, on_status: Callable[[dict], None] | None = None) -> None:
        self.queue = queue
        self._find = find
        self.computer = computer
        self._now = now
        self._sleep = sleep or asyncio.sleep
        self.scan_s = scan_s
        self.pass_every_s = pass_every_s
        self.again_after_s = again_after_s  # a pendant at the edge of reach: how soon to try it again
        self.retry_computer_s = retry_computer_s
        self.upload_bytes = upload_bytes
        self.on_status = on_status
        self.passing: asyncio.Task | None = None
        self.stopping = False
        self.computer_failed_at = float("-inf")
        self.last_pass_at = float("-inf")
        self.last_sync_at = float("-inf")  # when the pendant was last in range, synced or not
        self._open = None     # the pendant connection of the current pass, while it lasts
        self._freed_to = 0    # the last index the pendant was told it may delete
        self.sent_since_finish = False
        self.reading: dict | None = None  # not yet told to the Lifelog
        self.status = {"pendant": "idle", "problem": None, "received": 0, "total": 0,
                       "ended": None, "left": 0, "waiting": 0, "computer": "unknown"}

    # --- the run loop ---

    async def run(self, stop: asyncio.Event | None = None) -> None:
        """Sync, hand over, wait. Until stopped."""
        self.stopping = False
        while not self.stopping and not (stop and stop.is_set()):
            try:
                await self.cycle()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # one bad pass must not end the service
                self.queue.note(f"pass failed: {err or type(err).__name__}")
                self._set(pendant="error", problem=str(err) or type(err).__name__)
            try:
                await self._rest(stop)
            except asyncio.CancelledError:
                raise
        self.queue.note("stopped")

    async def _rest(self, stop: asyncio.Event | None) -> None:
        waited = 0.0
        while waited < self.pass_every_s:
            if self.stopping or (stop and stop.is_set()):
                return
            step = min(1.0, self.pass_every_s - waited)
            try:
                await asyncio.wait_for(asyncio.shield(stop.wait()), timeout=step)
                return  # the stop was asked for
            except asyncio.TimeoutError:
                waited += step

    async def cycle(self) -> dict:
        """One pass: copy the pendant's pages, hand what is waiting to the Lifelog,
        and free on the pendant what it confirmed, while the connection is still open."""
        self.last_pass_at = self._now()
        self._set(pendant="looking", problem=None, received=0, total=0, ended=None)
        await self.pendant_step()
        try:
            self.computer_failed_at = float("-inf")  # the end of a pass always tries the Lifelog
            try:
                await asyncio.to_thread(self.pass_on)
            finally:
                # Freeing happens with the connection still open, whether the upload
                # went through or the Lifelog is down: what is confirmed is confirmed.
                await self.free_run()
            if self.sent_since_finish:
                await asyncio.to_thread(self.computer.finish)
                self.sent_since_finish = False
            self._adjust_reading_for_freed()
            if self.reading:
                await asyncio.to_thread(self.computer.report, reading_body(self.reading))
                self.reading = None
        except SignedOut as err:
            self.computer_failed_at = self._now()
            self._set(computer="signed_out", problem=str(err))
        except Unreachable as err:
            self.computer_failed_at = self._now()
            self._set(computer="unreachable", problem=str(err))
        self._set(waiting=self.queue.waiting())
        return dict(self.status)

    def _set(self, **change) -> None:
        self.status.update(change)
        if self.on_status:
            self.on_status(dict(self.status))

    # --- the pendant ---

    async def pendant_step(self) -> None:
        # A pendant at the edge of reach comes and goes; do not sync every time it appears.
        # The clock starts at the first try, however it ended, and the Lifelog being
        # unreachable is no reason to skip: the pages wait here.
        if self._now() - self.last_sync_at < self.again_after_s:
            self._set(pendant="away")
            return
        self.last_sync_at = self._now()
        connection = await asyncio.to_thread(self._find, self.scan_s)
        if connection is None:
            self._set(pendant="away")
            return
        try:
            battery = await connection.battery()
            # Every page the download saw is kept in the queue. Freeing waits until the
            # Lifelog has them (see free_after_upload): the connection stays open until
            # then, and free_run closes it.
            self._open = connection
            try:
                result = await connection.sync(self.queue, on_progress=self._progress)
            except BaseException:
                self._open = None  # a failed download frees nothing
                raise
            left = result.state.page_count - result.pages_received
            self._set(pendant="idle", ended=result.reason,
                      left=0 if result.reason == "caught_up" else max(0, left))
            if result.pages_received:
                self.queue.note(f"copied {result.pages_received} page(s) from the pendant ({result.reason}); "
                                f"{left} still on it, {self.queue.waiting()} waiting here")
            if result.reason != "dropped":
                self._reading(battery, result.state)
        finally:
            if self._open is None:
                await connection.close()

    async def free_run(self) -> None:
        """Free on the pendant what the Lifelog confirmed, then close the connection."""
        connection = self._open
        if connection is None:
            return
        try:
            self.free_after_upload()
        finally:
            self._open = None
            await connection.close()

    def _progress(self, received: int, total: int) -> None:
        self._set(received=received, total=total)

    def _reading(self, battery, state) -> None:
        """What the pendant was like at the sync, for the Lifelog to show."""
        self.reading = {"battery": battery, "pages": state.page_count,
                        "free_pages": state.free_capture_pages,
                        "total_pages": state.total_capture_pages}

    def _adjust_reading_for_freed(self) -> None:
        """Pages just freed are space again, though the pendant has not said so yet."""
        if not self.reading or not self._freed_to:
            return
        freed = min(self.reading["pages"], self._freed_to)
        self.reading["pages"] -= freed
        self.reading["free_pages"] = min(self.reading["total_pages"],
                                         self.reading["free_pages"] + freed)
        self._freed_to = 0

    def free_after_upload(self) -> int | None:
        """Let the pendant delete pages the Lifelog has confirmed. Called right after an
        upload, while the pendant connection is still open.

        Pages are checked in the order they arrived. The first page the Lifelog has not
        confirmed stops the freeing: `acknowledge(n)` deletes everything before n, so a page
        missing in the middle would erase a page the Lifelog never got.
        """
        connection = self._open
        if connection is None:
            return None
        # If anything is still waiting for the Lifelog, this would free past a page it has
        # not confirmed. Stop; the next pass, after that upload, tries again.
        if self.queue.waiting():
            return None
        up_to = 0
        for idx, pid in self.queue.stored_order():  # oldest first
            if not self.queue.uploaded([pid])[0]:
                break
            up_to = idx
        if up_to:
            try:
                connection.write_acknowledge(up_to)
            except Exception as err:
                # The link may be gone. Nothing is lost: the pages are here, the pendant
                # still holds them, and the next pass tries again.
                self.queue.note(f"could not tell the pendant to free pages: {err}")
            else:
                self._freed_to = up_to
                self.queue.note(f"the pendant may delete pages up to {up_to}")
        return up_to or None

    # --- the Lifelog ---

    def pass_on(self) -> None:
        """Send the Lifelog what is waiting, oldest first, until there is none or it cannot be reached.

        A failed upload stops the send and is remembered, so the next pass does not pound
        a server that is down. The pages stay in the queue until they go through.
        """
        if self._now() - self.computer_failed_at < self.retry_computer_s:
            return
        try:
            while True:
                pages = self.queue.pending(self.upload_bytes)
                if not pages:
                    break
                self.computer.upload(pages)
                self.queue.mark_uploaded([page_id(page) for page in pages])
                self.sent_since_finish = True
                self._set(waiting=self.queue.waiting())
        except (SignedOut, Unreachable):
            self.computer_failed_at = self._now()
            raise
        self._set(computer="ok")


# --- running it on a Mac -------------------------------------------------------


class _LiveConnection:
    """One open pendant, as a Relay connection: a `client.Pendant` plus the Bluetooth loop
    it lives on. `client.Pendant.sync` with ack=False commits pages into the queue as they
    arrive and never frees anything; freeing waits for the Lifelog, in Relay.free_after_upload.
    """

    def __init__(self, loop, pendant) -> None:
        self._loop = loop
        self._pendant = pendant

    async def battery(self) -> int | None:
        return await self._pendant.battery()

    async def sync(self, queue, *, on_progress=None):
        return await self._pendant.sync(queue, ack=False, on_progress=on_progress)

    def write_acknowledge(self, up_to: int) -> None:
        from .protocol import CommandEncoder

        self._loop.run_until_complete(self._pendant._write(CommandEncoder().acknowledge(up_to)))

    async def close(self) -> None:
        try:
            await self._pendant.__aexit__(None, None, None)
        finally:
            self._loop.close()


class _LiveRelay(Relay):
    """The Relay with real Bluetooth. `find` runs in a thread, so bleak gets its own event
    loop there and the Relay's loop is left alone."""

    def __init__(self, queue: Queue, computer: Computer, scan_s: float, **kwargs) -> None:
        super().__init__(queue, self._find, computer, scan_s=scan_s, **kwargs)

    def _find(self, timeout: float):
        import asyncio as _asyncio

        from .client import Pendant, find as client_find, last_listen

        loop = _asyncio.new_event_loop()
        try:
            device = loop.run_until_complete(client_find(timeout))
            if device is None:
                print(f"relay: no pendant in range "
                      f"(listened {last_listen.get('seconds', 0)} s)", flush=True)
                return None
            pendant = Pendant(device)
            loop.run_until_complete(pendant.__aenter__())
            return _LiveConnection(loop, pendant)
        except BaseException:
            loop.close()
            raise


async def run_relay(address: str, passcode: str, data_dir: Path, *,
                    scan_s: float = SCAN_S, pass_every_s: float = PASS_EVERY_S,
                    stop: asyncio.Event | None = None) -> None:
    """The real thing: bleak Bluetooth, a SQLite queue, HTTP to the Lifelog."""
    computer = Computer(address, passcode)
    data_dir = Path(data_dir)
    queue = Queue(data_dir / "relay" / "queue.db")

    def seen_status(status: dict) -> None:
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  relay: {json.dumps(status)}", flush=True)

    relay = _LiveRelay(queue, computer, scan_s, pass_every_s=pass_every_s, on_status=seen_status)
    queue.note("relay started")
    seen_status(relay.status)
    try:
        await relay.run(stop)
    finally:
        queue.close()
