# Prompt for the coding agent

Read `handoff/memory-dump.md` first. It has the facts about the repo, the pendant, the iOS app, the machines and what was tried. Treat it as the starting context, and check anything important against the code before you rely on it.

## Goal

Build a relay: a small macOS background service that runs on the M3 laptop (the machine this worktree is on, "M3Black"). It uses this Mac's Bluetooth to sync the Limitless Pendant, and hands the pages to the Limitful Lifelog server on `m4server` (`m4server.tail7d9695.ts.net:4747`) whenever that server is reachable. This is the same job the iPhone app does (`mobile/`), but running on a Mac, so the pendant can be synced when the laptop is away from the server Mac.

This is the work described in issue 31 on `EarlCrane/limitful` ("ability to sync the pendant, Bluetooth remotely"). Read that issue and its research comment first.

## What already exists, so reuse it

- `src/limitful/client.py`: the `Pendant` class (bleak, which runs on macOS through CoreBluetooth), with `find`, `read_state`, `status`, `sync`, `pair`, `unpair`, `set_led_brightness`.
- `src/limitful/protocol.py`: command encoding, the packet reassembler, and message parsing.
- `src/limitful/autostart.py`: installs a macOS LaunchAgent (`dev.limitful.app`). Use it as the model for the relay's LaunchAgent. Do not replace or change the existing one.
- `src/limitful/web.py`: the server's hand-over handlers, `add_pages` and `finish_pages`. Read these to see what the server expects.
- `mobile/src/pendant/sync.ts` and `mobile/src/server.ts`: the phone app's version of the same logic and HTTP calls. Use them as the reference for the behaviour to match, not as code to copy. The TypeScript and Python must keep the same wire format. The phone's tests use test vectors written by the Python code.

## Behaviour to match

1. **Keep before free.** A page is written to local storage on the relay before the pendant is told it may delete it.
2. **Free only after the server has it.** Acknowledge a page to the pendant only after `POST /api/pages` for that page returns success. Never free past a page that went missing in transfer.
3. **Finish the batch.** After uploading, call `POST /api/pages/finish` so the server cuts the audio and starts transcription.
4. **Report status.** Send battery and storage readings with `POST /api/pendant`.
5. **Reach is a network check.** "Computer in reach" means the relay can make an HTTP request to the server (over Tailscale or the LAN). It does not mean Bluetooth. If the server is unreachable, keep the pages locally and try again later.
6. **Back off.** A pendant at the edge of Bluetooth range comes and goes. Do not sync every time it appears. The phone app uses a 60-second cool-down and a 5-minute minimum between background syncs. Use similar values unless the code shows a reason not to.
7. **Start at login.** Install it as a LaunchAgent, like `autostart.py` does for the main app.

## Constraints

- Only one device can hold the pendant's pairing at a time. The relay must not unpair, forget, or pair the pendant unless the user asks for it. Do not run `unpair`, `pair`, or the pairing buttons, and do not reset the pendant (pairing mode is a factory reset that erases its audio).
- Never delete audio on the pendant unless the server has confirmed receipt, as above.
- Do not change the pendant wire format or the server's endpoints. If you think they need to change, stop and ask.
- Do not touch `main`. Work on a new branch off `claude/youthful-mcclintock-9e1f9a`, and name it clearly, for example `relay-mac`. Do not push, open a pull request, or comment on GitHub without asking.
- Do not commit secrets: the Lifelog passcode, bearer tokens, or anything from `.env` or local settings files. Store the passcode the way the existing settings code does.
- Do not run `sudo`, `brew install`, or `pod` commands, and do not edit the generated `mobile/ios/` folder. Ask first if you think one of these is needed.
- The Mac's Bluetooth permission may need to be granted to the process that runs the relay. Say so in the summary if that is the case, and do not try to get around it.
- Use `uv` to run Python, as the repo does. Run the existing test suite before and after your change.

## Deliverables

1. A relay mode for the existing Python package, with a CLI entry point, for example `limitful relay`. Keep it in the existing structure: a new module under `src/limitful/`, plus wiring in `cli.py`.
2. A LaunchAgent install and remove command, modelled on `autostart.py`, so the relay starts at login.
3. Tests that use a fake pendant and a fake server. Cover: a page is not freed before the server confirms it; a failed upload keeps pages locally; a server that is down does not lose pages; the finish call happens after the upload; and the back-off timing.
4. A short `docs/relay.md` that explains what it does, how to set it up, and the known risks: one device at a time, no encryption on the passcode hand-over, and the Bluetooth permission.
5. A summary for Earl that lists every choice you made, and anything you could not verify.

## Verify on hardware (Earl will do this part)

You cannot test the Bluetooth side without the real pendant. When the code is ready, say so and give Earl these steps to run:

1. Start the relay on the M3 laptop with the Lifelog server running on `m4server` and the pendant in range.
2. Confirm that new recordings appear on the server, and that the pendant still shows its recordings after a sync.
3. Turn the server off and confirm that the relay keeps the pages, and that nothing is freed on the pendant.
4. Turn the server back on and confirm the pages are handed over.

Do not mark the work finished until Earl has run these, or until you have said plainly that they are still to do.

## Before you start

Look at the current state of the repo and report back before large changes. The phone app's `mobile/` folder and the Python `src/limitful/` package are the two places to read first.
