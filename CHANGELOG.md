# Changelog

What changed in Limitful that you would notice, newest first. There are no
numbered releases yet, so changes are listed by the day they reached `main`.
To get them, pull and run `uv sync`. What is planned is in the
[roadmap](ROADMAP.md). Each change names who wrote it.

## 2026-12-13

- Transcription can go to a Whisper server of your own, such as a GPU machine
  on your network. Settings, Transcription has a new **Whisper server** choice
  with its address, model and an optional key; any server that speaks the
  OpenAI audio API works. Saving checks that the server is reachable, accepts
  the key and has the model. If the server cannot be reached, the recording is
  transcribed on this computer when its speech model is already downloaded, and
  otherwise stays queued for the next sync; audio is never dropped. See
  [Transcription](docs/guide.md#transcription). Closes #32. ([@EarlCrane])

## 2026-12-11

- The player has a close button, which stops the audio and puts the player
  away until you play something again. ([@andreibondarev])
- With the phone app syncing the pendant, Settings, Pendant shows the battery,
  audio waiting and room left as the app last found them, instead of dashes.
  Needs the app rebuilt. ([@andreibondarev])
- On a phone, the player is a rounded card over the page in the page's own
  shade, with a slim bar to scrub, a larger play button, and back and forward
  as icons. ([@andreibondarev])
- An assistant connected over MCP can act, if you allow it: start the server
  with `--allow-changes` and it can keep, finish or dismiss a reminder and
  rename a conversation. Without the switch it still only reads.
  ([@andreibondarev])
- A new layout. The places (Lifelog, Ask, People, Reminders and Settings) are
  listed down the left, or as tabs on a narrow screen, and the top of the page
  holds the day, its calendar and search. Once you scroll, the top shrinks to
  leave more room for reading. ([@andreibondarev])
- The player's play and pause are icons, and the line it shows opens that line
  in its conversation. ([@andreibondarev])
- Open the Lifelog on your phone. Settings has a **Phone** section: choose a
  passcode, switch it on, and open the address it shows from a phone on the
  same Wi-Fi. Use Add to Home Screen to keep it like an app. It is off until
  you switch it on, and the computer still does the syncing and transcribing.
  ([@andreibondarev])
- The connection to the phone is not encrypted, so use it on a network you
  trust. See [On your phone](docs/guide.md#on-your-phone). ([@andreibondarev])
- On touch screens, small buttons are larger and the keyboard hint in the
  search box is gone. ([@andreibondarev])
- Settings, Phone shows a QR code for the address, so the phone's camera can
  open it without typing. ([@andreibondarev])
- While a conversation plays, the phone's lock screen and Control Centre show
  its title, date and the Limitful icon, and their play, pause, skip and
  scrub controls work on the whole conversation. ([@andreibondarev])
- Once the phone app hands recordings over, the computer stops trying to sync
  the pendant by itself. Settings says the phone has it and puts away Sync
  now, Check pendant and the light, which only work from a paired computer.
  Pair the pendant with the computer again to get them back.
  ([@andreibondarev])
- The computer also stops trying by itself once the pendant refuses it, as it
  does after being unpaired, so it no longer keeps asking to pair.
  ([@andreibondarev])
- If the computer is on Tailscale, the QR code in Settings, Phone is for its
  Tailscale address, which reaches the Lifelog from anywhere, home included.
  The Wi-Fi address is written under it.
  ([@andreibondarev])
- A sync that fails says so in one line, with what to try folded under it.
  ([@andreibondarev])
- The phone app no longer stops a download partway. The pendant says other
  things while it sends audio, and the app took the first of them for the
  end, so a long backlog came across a few seconds at a time.
  ([@andreibondarev])
- The phone app syncs while it is off screen, on an iPhone: it keeps its
  connection to the pendant and the phone wakes it when the pendant comes
  back in reach or its battery level moves. Its pendant sheet lists what it
  did lately, and the bar says how much audio is still on the pendant.
  ([@andreibondarev])
- The phone app sends a notification when nothing has come from the pendant
  for four hours, or the pendant is nearly full. Never at night, and it can
  be switched off. ([@andreibondarev])
- The phone app has an experimental **Sync as you talk** switch: the pendant
  tells the phone whenever it hears something, so recordings arrive within
  minutes with the app off screen. Its cost in battery is not yet measured.
  ([@andreibondarev])
- A newly installed phone app starts signed out, a sync no longer waits half
  a minute for the page the pendant is still writing, and a phone whose
  Bluetooth is not ready yet is no longer told it is off. ([@andreibondarev])
- Experimental: a phone app, in `mobile/`, that copies recordings off the
  pendant over Bluetooth while you are away from the computer and passes them
  on when it is in reach. You build it yourself, and it has been run on one
  iPhone with one pendant so far. See
  [The phone app](docs/guide.md#the-phone-app-experimental). ([@andreibondarev])
- `limitful export` can write copies of every recording for another transcript
  system: `--format wav` (or `mp3`, `ogg`), `--out DIR`, and `--since`/`--until`
  to pick the days. The app's own audio is left as it is. ([@EarlCrane])

## 2026-12-10

- Ask knows about your reminders. Ask "what did I promise Elena?" or "what is
  still on my to-do list?" and it looks through them, with what you did with
  each (kept, done or dismissed), as well as the transcripts.
  ([@andreibondarev])
- With that, Ask sends the reminders it looks at to the model you chose,
  Claude or Ollama, along with the lines it already read. ([@andreibondarev])

## 2026-12-09

- Choose the Claude model in Settings, from the latest ones your Anthropic
  account offers. It writes summaries, notes and recaps, and answers Ask.
  ([@andreibondarev])
- Set the Ollama server's address and model in Settings. Ask works with
  Ollama too. ([@EarlCrane])
- Choose the Ollama model from a list of what the server has.
  ([@andreibondarev])
- The app, guide and website say that Limitless has shut down.
  ([@andreibondarev])

## 2026-12-08

- Reminders has a **Clear all suggestions** button. It says how many will go
  and asks first. Cleared suggestions are not suggested again, and your to-do
  list is not touched. ([@EarlCrane])

## 2026-12-07

- Syncing shows how the download is going: pages and megabytes so far, the
  rate, and about how long is left, on the page and in `limitful sync`.
  ([@EarlCrane])

## 2026-12-06

- The calendar is put to use. Transcription is told the names of the people
  invited to the event that was on, so they come out spelled right. Summaries
  and notes are told which event was booked. Ask and the MCP server see the
  event beside each conversation. ([@andreibondarev])
- If you chose Deepgram or Claude, the event's name and the names invited now
  go to that service with the conversation. See
  [What leaves your computer](README.md#what-leaves-your-computer).
  ([@andreibondarev])

## 2026-12-05

- Settings has an **Integrations** section. Connect Google Calendar through
  Google's own sign-in, or any calendar by its private `.ics` link, and each
  conversation shows the event it overlaps, with who was invited.
  ([@andreibondarev])
- Google Calendar needs a client ID of your own for now; the guide has the
  steps. ([@andreibondarev])

## 2026-11-22

- Delete a conversation for good, or several at once: the audio, lines, notes
  and reminders go together. ([@andreibondarev])
- A **People** page: everyone you have named, and where each was heard.
  ([@andreibondarev])
- An MCP server (`limitful mcp`), so an assistant such as Claude can search and
  read your Lifelog. ([@andreibondarev])

## 2026-11-19

- Notes are one plain list, and what is still to do becomes reminders.
  ([@andreibondarev])
- The playback controls no longer run off the screen on a phone.
  ([@andreibondarev])

## 2026-11-18

- An open conversation shows its **Notes** or its **Transcript**.
  ([@andreibondarev])
- Search what one named person said. ([@andreibondarev])
- Rename a conversation from the day page. ([@andreibondarev])

## 2026-11-16

- The search box opens quick find, as ⌘K and `/` do. ([@andreibondarev])
- An open conversation's summary shows beside the day, and a day's reminders
  are acted on in the list beside it. ([@andreibondarev])
- Naming a speaker suggests people already named. ([@andreibondarev])
- Python 3.11 or newer is now required. ([@andreibondarev])

## 2026-11-15

- Add recordings made elsewhere: drop any audio file on the page, or let
  Limitful bring in the Voice Memos your Mac syncs from your iPhone.
  ([@andreibondarev])
- Quick find: ⌘K goes to a day or a page, finds lines by words and by meaning,
  or hands the question to Ask. ([@andreibondarev])
- A progress bar while recordings are added and transcribed. ([@andreibondarev])
- An import adds its lines to search by meaning by itself. ([@andreibondarev])
- The website, [limitful.ai](https://limitful.ai). ([@andreibondarev])

## 2026-11-14

- A calendar: a month at a time, days shaded by how much was said.
  ([@andreibondarev])
- Open conversations read as paragraphs, one per turn, with playable sentences.
  ([@andreibondarev])
- Search results show the matched words and the lines around them.
  ([@andreibondarev])
- Pair a plugged-in pendant without erasing it. ([@andreibondarev])
- Light and dark themes, and a layout that works on a phone. ([@andreibondarev])
- Ollama is checked when you choose it: that it is running and has the model.
  ([@andreibondarev])

## 2026-11-13

The first day, from an empty repository to the app:

- Sync the pendant over Bluetooth and transcribe locally with Whisper.
  ([@andreibondarev])
- The Lifelog web app: each day as conversations, with the audio behind every
  line. ([@andreibondarev])
- Summaries, reminders and a recap of each day, written by Claude or Ollama.
  ([@andreibondarev])
- **Ask**: questions answered from the transcripts, with links to the lines.
  ([@andreibondarev])
- Import a Limitless data export: conversations, transcripts, audio and
  reminders. Re-time imported lines against their audio. ([@andreibondarev])
- Search by meaning, running on your computer. ([@andreibondarev])
- Pendant controls: battery, storage, light, pause, pair and unpair.
  ([@andreibondarev])
- Opt-in transcription by Deepgram. ([@andreibondarev])
- A setup guide for the first run, a demo folder of made-up conversations, and
  starting at login on macOS. ([@andreibondarev])
- Automatic speaker labels were measured and turned off by default; the
  numbers are in [Experiments](docs/experiments.md). ([@andreibondarev])

[@andreibondarev]: https://github.com/andreibondarev
[@EarlCrane]: https://github.com/EarlCrane
