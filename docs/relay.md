# The relay: sync the pendant away from the Lifelog

The relay is a small background service for a Mac that is often away from the computer
holding the Lifelog. It does the job the phone app does (`mobile/`), in Python: it syncs
the Limitless Pendant over this Mac's Bluetooth, keeps the pages here, and hands them to
the Lifelog over the network whenever that server can be reached.

Issue 31 on `EarlCrane/limitful` ("ability to sync the pendant, Bluetooth remotely")
describes why. The phone app is the reference for the behaviour; this is its twin.

## What it does, and what it never does

- **Keep before free.** Every page is written to a local queue (SQLite) before the pendant
  is told it may delete anything.
- **Free only after the server has it.** A page is acknowledged to the pendant only after
  `POST /api/pages` for that page succeeded. A page missing in transfer stops the freeing:
  the pendant's "free up to N" deletes everything before N, so one missing page in the
  middle would erase a page the server never got.
- **Finish the batch.** After uploading, `POST /api/pages/finish` cuts the audio and starts
  transcription on the server.
- **Report status.** Battery and storage go to `POST /api/pendant` as a reading, so the
  Lifelog shows what the pendant looked like, even though the server cannot ask it.
- **Reach is a network check.** "In reach" means the relay can reach the Lifelog over HTTP
  (Tailscale or the LAN). If the server is down, the pages wait here and nothing is freed.
- **Back off.** A pendant at the edge of Bluetooth range comes and goes. The relay waits
  60 seconds between syncs of the same pendant (the phone app's cool-down) and waits 60
  seconds before trying a server that was unreachable.
- **Never pair, never unpair, never reset.** The relay uses the pairing this Mac already
  has. It does not touch the pairing buttons, and pairing mode is a factory reset that
  erases the pendant's audio.

## Setting it up

On the Mac that will run the relay (the one with Bluetooth and the pendant in range):

1. Turn on phone access on the Lifelog you will hand pages to: Settings, Phone, on the
   Lifelog's own computer. Choose a passcode (at least 8 characters).
2. Tell the relay where the Lifelog is, and give it the passcode:

   ```
   limitful relay configure --address m4server.tail7d9695.ts.net:4747 --passcode YOURPASSCODE
   ```

   The passcode is saved in `~/.config/limitful/config.json`, like every other secret, and
   never appears in the login item or the logs. The connection itself is plain HTTP: use
   Tailscale or a trusted network.
3. Run it in the foreground to watch it work:

   ```
   limitful relay run
   ```

   It prints a line each pass: what it copied, what is waiting, and how the server answered.
4. When you trust it, start it at login:

   ```
   limitful relay on      # install the login item and start it
   limitful relay status  # is it enabled, and running?
   limitful relay off     # remove the login item
   ```

   The login item is `dev.limitful.relay`, next to the app's own `dev.limitful.app`; it
   never touches the app's. Its log is in `~/.local/share/limitful/relay/`, and the queue
   of pages waiting for the server is `queue.db` in the same folder.

## Bluetooth permission

The relay talks to the pendant through CoreBluetooth, like the rest of Limitful. macOS asks
for Bluetooth permission the first time a process uses it. When the relay runs as a login
item, the process that needs the permission is Python (or whatever `sys.executable` is in
the login item). Grant Bluetooth to that app in System Settings, Privacy & Security, if
macOS asks. Until it is granted, the relay cannot see the pendant; it logs that and keeps
waiting. This has not been verified on hardware.

## Known risks

- **One device at a time.** The pendant pairs with one device. The relay does not take the
  pairing from another device, and will not sync while another holds it. Moving the pendant
  between computers is the "Pair without erasing" dance in the guide and `docs/pendant.md`.
- **No encryption on the hand-over.** The passcode and the pages travel as plain HTTP, like
  the phone app's. Tailscale or a trusted network is the answer.
- **The queue grows while the server is down.** Pages wait in `queue.db` until they go
  through. A pendant that fills up stops recording; the Lifelog's own page count shows it.
- **The reading may lag.** The pendant's battery and storage reading is sent after each
  sync; between syncs the Lifelog shows the last one.

## What is tested, and what is not

`tests/test_relay.py` covers the rules with a fake pendant and a fake server: nothing is
freed before confirmation, a failed upload keeps the pages, a down server loses nothing,
the finish call follows the upload, and the back-off timing. `tests/test_relay_autostart.py`
covers the login item. The Bluetooth side (bleak, CoreBluetooth, the permission prompt) has
only been run against the simulated pendant in `tests/test_client.py`; the real pendant
check is on the hardware list in the hand-off notes.
