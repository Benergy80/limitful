"""The relay's login item: its own plist, next to the app's, never touching it."""

import plistlib
import sys
import types

import pytest

from limitful import autostart
from limitful.relay import RelayError  # noqa: F401  (imports the module under test)


class Launchctl:
    def __init__(self, loaded=False, refuse=False):
        self.calls, self.loaded, self.refuse = [], loaded, refuse

    def __call__(self, *args):
        self.calls.append(args)
        code = 0
        if args[0] == "print":
            code = 0 if self.loaded else 113
        elif args[0] == "bootstrap":
            code = 5 if self.refuse else 0
            self.loaded = not self.refuse
        elif args[0] == "bootout":
            code = 0 if self.loaded else 3
            self.loaded = False
        return types.SimpleNamespace(returncode=code, stdout="", stderr="Bootstrap failed: 5: Input/output error")


@pytest.fixture(autouse=True)
def on_a_mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


def test_relay_enable_writes_its_own_job(tmp_path):
    run = Launchctl()
    state = autostart.relay_enable("m4server.tail7d9695.ts.net:4747", home=tmp_path, run=run)
    assert state == {"supported": True, "enabled": True, "running": True}
    with open(tmp_path / "Library" / "LaunchAgents" / f"{autostart.RELAY_LABEL}.plist", "rb") as f:
        job = plistlib.load(f)
    assert job["Label"] == autostart.RELAY_LABEL
    assert job["ProgramArguments"] == [sys.executable, "-m", "limitful", "relay", "run",
                                       "--address", "m4server.tail7d9695.ts.net:4747"]
    assert job["RunAtLoad"] is True and job["KeepAlive"] is True
    # The passcode is never in the login item.
    assert "passcode" not in str(job).lower()
    assert [c[0] for c in run.calls] == ["bootout", "bootstrap", "print"]


def test_relay_disable_removes_it(tmp_path):
    run = Launchctl()
    autostart.relay_enable("host:4747", home=tmp_path, run=run)
    assert autostart.relay_disable(home=tmp_path, run=run) == \
        {"supported": True, "enabled": False, "running": False}
    assert not autostart.plist_path(autostart.RELAY_LABEL, tmp_path).exists()
    autostart.relay_disable(home=tmp_path, run=run)  # twice is fine


def test_the_app_s_login_item_is_never_touched(tmp_path):
    run = Launchctl()
    autostart.relay_enable("host:4747", home=tmp_path, run=run)
    autostart.relay_disable(home=tmp_path, run=run)
    assert not autostart.plist_path(autostart.LABEL, tmp_path).exists()
    assert all(autostart.LABEL not in " ".join(c) for c in run.calls)
