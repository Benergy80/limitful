# Memory dump: Limitful, the pendant, the iPhone app, and Earl's setup

Written from one working session on 2026-12-13. Facts are what was observed on the machine or in the repo at that time. Anything marked UNVERIFIED was not checked on hardware.

## Who and what

- Earl Crane runs a fork of `andreibondarev/limitful` at `github.com/EarlCrane/limitful`. Upstream is MIT-licensed, copyright Andrei Bondarev.
- Limitful is an open-source replacement for the Limitless app. Limitless ended its service on 1 December 2026 and deleted the data it held. Limitful keeps the Limitless Pendant working with no Limitless account or server. It syncs recordings over Bluetooth, transcribes them locally with Whisper, and serves a Lifelog web page.
- Earl is new to Xcode and iOS development. Explain Xcode concepts plainly and step by step. He has been learning by doing.
- Earl prefers short, direct answers. He asks "what does this mean" when a term is unclear, so define terms the first time.

## Machines

- **This Mac ("M3Black", MacBook Pro M3 Pro, macOS, Tailscale 100.94.90.53).** Xcode 27.2 (build 27B52) is installed at `/Applications/Xcode.app`. Node v26.13.0 and npm 11.20.0 are installed. Homebrew is at `/opt/homebrew`.
- **"m4server" (Tailscale host `m4server.tail7d9695.ts.net`).** The real Lifelog server, which holds the pendant's data and transcripts. It answers HTTP 200 on port 4747, and its page includes Calendar and Reminders. It is a separate computer from this one. Its copy of the repo is not visible from here.
- **iPhone "Scout".** iOS 27.2.1. UDID `00008140-000915643492801C`. Developer Mode is on. The Apple Development profile is trusted. Earl is the only user.
- **iOS Simulator "SimulatedScout".** An iPhone 18 Pro simulator, booted, with the Limitful dev build installed. It shows the Expo development launcher.

## The repo

- Local worktree: `/Users/earl/Git/limitful/.claude/worktrees/youthful-mcclintock-9e1f9a`. Branch `claude/youthful-mcclintock-9e1f9a`. `main` is at `6fbd18b` (merge of PR #27, the WAV/MP3/Ogg audio export).
- Python package: `src/limitful/`. Key files: `client.py` (the bleak-based `Pendant` class with `scan`, `find`, `read_state`, `pair`, `unpair`, `sync`), `protocol.py` (command encoding, `Reassembler`, `parse_pendant_message`, `pair`/`unpair` helpers), `web.py` (the Lifelog server; has `add_pages` and `finish_pages`), `autostart.py` (macOS LaunchAgent `dev.limitful.app`), `cli.py` (entry point; commands include `pause`, `resume`, `pair`, `unpair`, `export`, `mcp`).
- Docs: `README.md`, `ROADMAP.md`, `docs/guide.md`, `docs/pendant.md`, `docs/development.md`, `docs/experiments.md`, `mobile/README.md`.
- Python deps include `bleak>=0.22`.
- Roadmap planned items: Linux/Windows login start, speaker labels from invited people, open firmware (research), importing Limitless export chats. Ideas: analytics, pruning/cleaning audio, sharing.
- Dropped: automatic speaker labels by default, Apple GPU transcription by default, a true pause or power-off command.

## The phone app (`mobile/`)

- Expo SDK ~58.1, React Native 0.88.2, React 19.3, TypeScript ~6, `react-native-ble-plx` ^3.5.1, vitest for tests.
- Earl ran `npm ci` in `mobile/`. Typecheck passes (`npm run typecheck`). Tests pass (`npm test`, 3 files, 27 tests).
- Source: `App.tsx` (connect screen, pendant bottom sheet, status strip, a WebView that shows the computer's Lifelog page), `src/ble.ts` (BLE connect, 15 s connect timeout, 30 s write timeout, 1 s settle delay), `src/engine.ts`, `src/queue.ts`, `src/server.ts` (computer address and HTTP calls), `src/service.ts` (sync scheduling), `src/settings.ts`, `src/alerts.ts`, `src/words.ts`, `src/pendant/bytes.ts`, `src/pendant/protocol.ts`, `src/pendant/sync.ts`.
- `pendant/sync.ts` is a port of `Pendant` in `client.py`. The difference: a phone is a stop on the way, so the caller decides when a page is safe to free (`canFree`). The default is only after the computer has the page. Pages are written to phone storage (`keep`) before anything is freed.
- Scheduling: the app syncs about every 60 s on screen and at most every 5 min in the background. iOS wakes it on pendant reconnect, disconnect, or battery change. A pendant at the edge of reach gets a 60 s cool-down.
- Phone settings: "Free up the pendant away from the computer" (off by default), "Tell me when syncing stops", and "Sync as you talk (experimental)".
- It has been run on one iPhone with one pendant on firmware 1.1.20. It has never run on Android.
- The phone app talks to the computer over HTTP at the address and passcode entered on the Connect screen. The default port is 4748. The real server here is on 4747. Traffic is not encrypted. Tailscale or a trusted network is recommended.
- Server endpoints used by the phone: `POST /api/login` (passcode, returns a bearer token), `POST /api/pages` (raw StorageBuffer bytes, `application/octet-stream`), `POST /api/pages/finish` (cuts audio and starts transcription), `POST /api/pendant` (battery and space readings). Code: `mobile/src/server.ts` and `src/limitful/web.py`.

## The iOS build (what was done, and what to know)

- The generated native project is `mobile/ios/` (created by `npx expo prebuild --platform ios --no-install`). It is git-ignored, so Expo regenerates it. Any hand edits there are lost on the next prebuild.
- Bundle ID in `app.json` is `ai.limitful.app`. Apple says it is not available to a free developer account; another team owns it. A local build uses `com.earlcrane.limitful` instead. This was set on the command line with `PRODUCT_BUNDLE_IDENTIFIER=com.earlcrane.limitful`, and in Xcode under the Limitful target's General and Signing & Capabilities tabs. The Signing team is "Earl Crane (Personal Team)", team ID `JKLZ3C86WF`. The Apple Development identity is `HSU4G49UNN`.
- The Expo `aps-environment` (Push Notifications) entitlement was removed from `ios/Limitful/Limitful.entitlements` by hand, because a free account can't use it. Regenerating `ios/` brings it back, and it will break signing again.
- CocoaPods: the system copy at `/usr/local/bin/pod` is 1.11.3 from Apple's system Ruby 2.6. It fails on `react-native-safe-area-context` (`s.visionos` is undefined). Fixed by installing CocoaPods 1.17.0 through Homebrew (`/opt/homebrew/bin/pod`). Builds need `export PATH=/opt/homebrew/bin:$PATH LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8`.
- A device build: `npx expo run:ios --device "Scout"` (run from `mobile/`). Calling `xcodebuild` directly also works: `xcodebuild -workspace ios/Limitful.xcworkspace -scheme Limitful -configuration Debug -destination id=00008140-000915643492801C -allowProvisioningUpdates -allowProvisioningDeviceRegistration DEVELOPMENT_TEAM=JKLZ3C86WF PRODUCT_BUNDLE_IDENTIFIER=com.earlcrane.limitful build`.
- Install and launch the device build with `xcrun devicectl device install app --device <UDID> <path to .app>` and `xcrun devicectl device process launch --device <UDID> com.earlcrane.limitful`.
- The debug build loads JavaScript from Metro on this Mac (`npx expo start --dev-client --port 8081`). The phone and the Mac must be on the same network, and Metro must keep running. Metro was running at the end of the session.
- Free-account limits: the signed app expires after seven days. Rebuild and reinstall with the cable to renew. A paid Apple Developer Program account removes the seven-day limit and allows Push Notifications. The repo does not plan App Store or TestFlight distribution (`docs/guide.md`: "it is not in the app stores: you build it yourself").
- Xcode layout (as Earl saw it): Navigator on the left, scheme and destination picker ("Limitful › Scout") and the ▶ run button in the toolbar, editor in the middle, targets and tabs (General, Signing & Capabilities, Build Settings, Build Phases). The Expo script warning on "Strip Local Network Keys for Release" is harmless.
- Xcode's built-in agent prompt ("install Claude") is not needed. Earl's coding agent can drive builds from the terminal.

## Simulator

- The simulator shows the Expo dev launcher first. Auto-discovery looks for the Metro server. Manual entry is "Enter URL manually". The app connects to the Lifelog server from its own Connect screen (address and passcode), not from the launcher.
- Metro's address for the simulator is `http://localhost:8081`. The simulator can reach the Mac at localhost.
- Changes to `mobile/App.tsx` reload on save without a rebuild.
- Places to change text and style in the phone app: wording in `App.tsx` (the Connect screen, the pendant sheet, the status strip), the `colours` block near the top, and the `styles` block at the bottom.
- The Lifelog page itself (calendar, timeline, notes) is served by the computer from `src/limitful/` (Python and web code). Changes there show on the phone after the server restarts. No phone rebuild is needed.

## The pendant (Limitless Pendant)

- Firmware 1.1.20 has been tested on one real pendant. The repo says it stores about 1,400 pages in one case, and the device reports 95,232 pages total, about 38 hours of audio.
- USB: appears as "Pendant" by "ZEPHYR" (vendor 0x2fe3, product 0x0110) with a serial port, which gives a shell. `ble unpair` runs in that shell.
- Bluetooth services: battery, the Limitless data service, and Zephyr's device management (SMP) service, normally used for firmware updates.
- Commands are refused with "Insufficient Encryption" until the computer is paired.
- The pendant pairs with one device at a time. It refuses a new device while it remembers an old one.
- Pairing mode (press and release, then immediately press again) is a factory reset. It erases the audio on the pendant. Avoid it unless the audio is already synced.
- To move the pendant without erasing: connect by USB, use Settings → Pendant → Pairing → "Pair without erasing", then "Forget the old computer". That sends `ble unpair` over USB. The pendant keeps its recordings and forgets every computer and phone. Then on the old computer, remove Pendant under Bluetooth in System Settings and turn Bluetooth off and on. Without this, the old computer keeps its old key and cannot connect. This was done on a real pendant.
- The wireless "Unpair" over Bluetooth is only tested against a simulated pendant (UNVERIFIED on hardware).
- Audio is mono Opus in 20 ms frames. A flash page is about 4 KB and holds about 1.45 s of audio.
- The pendant stops recording during silence, so audio arrives as short bursts.
- Pendant buttons and lights are described in `docs/pendant.md`. Hold the button for two seconds to switch it off.
- The Python code's Bluetooth path uses bleak, which runs on macOS through CoreBluetooth. The Mac needs Bluetooth permission for the app that runs the code. A LaunchAgent may need that permission granted separately (UNVERIFIED on this machine).

## Relay and remote sync (issue 31)

- Issue 31 on `EarlCrane/limitful` is "ability to sync the pendant, Bluetooth remotely". It is open, and it has one research comment from Earl dated 11 December. The upstream repo has no issue numbered 31.
- The research comment recommends trying the phone app first. If a second Mac is needed, build a small relay client that reuses the Python `Pendant` class and posts to the same hand-over endpoints.
- The server stops auto-syncing the pendant once another device hands pages over. Settings shows that another device has it.
- Keep-until-confirmed: acknowledge a page to the pendant only after the server's `/api/pages` call succeeds.
- Risks: one device at a time, no encryption on the passcode hand-over, and USB-over-IP does not carry audio. The USB port is a serial console only.
- Earl's question from the session: could a program on the M3 laptop run as a local service and do what the phone does? Answer given: a moderate job, a few days of careful work. The Python code already does the Bluetooth side, and `autostart.py` already installs a LaunchAgent. New work is a relay mode, a second LaunchAgent, and tests on a real pendant.

## Other facts

- Limitless ended its service on 1 December 2026.
- `docs/experiments.md`: search by meaning found the answer in the top 40 lines for 14 of 15 reworded questions, against 3 for word matching. Word matching is still better for names and exact phrases.
- MCP server: `limitful mcp` (stdio), with `--allow-changes` for write tools. Documented in issue #24.
- Export: `limitful export --format wav|mp3|ogg --out DIR`, CLI only (PR #27).

## Things Earl has not decided

- Whether to buy a paid Apple Developer account.
- Whether to ask the maintainer about `ai.limitful.app`.
- Whether to build the relay, and whether to start with the phone app alone.
- Whether to post a comment on issue 31 (a draft was offered; nothing was posted).
- The meaning of "beans" in Earl's request (not known; ask him).
