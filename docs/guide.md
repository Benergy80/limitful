# Using Limitful

Everything the app and the commands do. The short version is in the [README](../README.md).

## Where things are kept

Transcripts are written to `transcripts/<date>.md`, one timestamped line
per utterance, with each summarised conversation's title and summary above
its lines. Transcription uses Whisper (`large-v3-turbo`) locally; the model
is about 1.6 GB and downloads on first use. No audio leaves your computer,
unless you choose a hosted service (see [Experiments](experiments.md#speaker-labels-from-a-hosted-service-opt-in-measured-not-better)).

Recordings, transcripts and the database are stored in `~/Limitful` (change
it with `--data-dir` or the `LIMITFUL_DATA` environment variable). Settings
are kept apart, in `~/.config/limitful/config.json`, and downloaded models in
`~/.cache/limitful` and the Hugging Face cache. Audio lands in
`audio/<date>/<time>_<page>.ogg` (Ogg Opus, plays in VLC, ffmpeg and most browsers).
The raw pages from the pendant are kept in `pendant.db`, so audio can be
re-exported later with `uv run limitful export`.

To take the recordings to another transcript system, ask for copies in a
format it accepts. The app's own audio is not changed:

```sh
uv run limitful export --format wav                   # every recording, into ~/Limitful/export
uv run limitful export --format mp3 --out ~/Desktop/talks
uv run limitful export --since 2026-11-01 --until 2026-11-30 --format wav
```

Any of `--format`, `--out`, `--since` or `--until` asks for these copies
instead of the usual export. WAV is what nearly every system takes, MP3 keeps
the folder small, and OGG copies the files as they are. The copies keep the
`<date>/<time>_<page>` naming, so a file can be traced back to its day in
the Lifelog.

On macOS the first run asks for Bluetooth permission for your terminal app.

## Reading and listening

```sh
uv run limitful serve
```

Serves the Lifelog at http://localhost:4747 (another port with `--port` or
the `PORT` environment variable); open that address in a browser. The page
only answers on your own machine.

**A day.** Each day is a list of its conversations, with time, title and a bar
for how long each ran, under headings for night, morning, afternoon and evening.
Stray words with no conversation around them fold into one quiet row. On a
wide screen the day's recap, its open reminders and the named people heard
that day sit beside the list.

**The strip.** Above the list, a strip shows when speech happened, with a pin
where each open reminder came up. Pointing at a conversation lights up its
stretch of the strip, and pointing at the strip names the conversation there.
Click the strip to jump to that moment; click a pin to go to the line.

**A conversation.** Open one and it shows its **Notes**: what it came to, and
an outline of what it covered, each topic opening the transcript where it
begins. Switch to **Transcript** to read it all, under its section headings,
each speaker's turn set as a paragraph in that speaker's colour; the side you
choose is where the next conversation opens. A conversation with no notes
opens on its transcript. Notes proper are a few sentences on what a
conversation came to, the most important first, each with the moment it was
said, and what is still to be done is suggested as reminders. For now they
are written a day at a time with `limitful notes 2026-11-09`, which sends
those conversations to the summary provider you chose. While you read the transcript its summary takes the
recap's place beside it, above the day's reminders, which are kept, dismissed
or ticked off right there. Click a
speaker's name to say who it is; people you have already named are suggested
as you type. The pencil beside the title renames the conversation. Click any sentence to hear it; playback
carries on through the conversation, with a timeline to jump around in. The
title stays in view as you scroll, and the whole thing can be copied as
Markdown.

**Getting around.** The places are listed down the left: Lifelog, Ask, People
and Reminders, with Settings at the foot. On a narrow screen they are tabs
along the top. On a day, the arrows beside its date step
through the days with recordings, and Calendar between them opens a calendar, each day shaded
by how much was said, with its recap shown as you point at it. The search box
opens quick find (below); its "Search everything" row lists every hit across
all days, each with the words marked, the line before and
after, and the conversation it is from.

**Deleting.** "Delete…" on an open conversation, or on a short moment, asks
once and then removes it for good: the lines, the title, notes and reminders,
its entries in search, and the audio. A recording that runs past the
conversation has that part replaced with silence, so the rest keeps its
timing. What is deleted stays deleted: syncing the pendant again does not
bring it back. There is no undo, and it is refused while something else is
running. To delete several at once, click **Select** above the day's
conversations, tick the ones to go (the box on a row of short moments ticks
all of them), then **Delete…**. It asks once for the lot. Choosing is for one
day at a time and ends when you leave the day or click **Done**.

**People.** The People button lists everyone you have named, most recently
heard first, with how many conversations and days each was heard in and how
long they spoke. Open a person for those conversations, or to search what
they said. Only lines that carry the name are counted, and a name given in
one recording does not yet carry to that voice elsewhere, so the figures are
floors.

**Quick find.** Click the search box, or press ⌘K (Ctrl+K on Linux and Windows) or `/` anywhere, for one box
that goes places. Type a date ("yesterday", "12 nov", "thursday", "march
2025") to open that day, the start of "reminders", "ask" or "settings" to go
there, or any words to see the first lines that contain them, with lines
close in meaning underneath if that index is built. Arrow keys move, Enter
opens, and the last row hands what you typed to Ask as a question, unsent.

**What one person said.** Start a search with `from:` and the name of someone
you have named, as in `from:elena pilot` or `from:"Elena Ruiz" pilot`, to see
only their lines; `from:elena` alone lists everything they said. Typing a
name in quick find offers the same. The "Said by" chip above the results
takes the filter off. It finds only lines tagged with that name, and a name
given in one recording does not yet carry to that voice elsewhere.

**Appearance.** Light or dark follows your computer, or choose one under
Settings, Appearance. The layout adapts to a phone-sized window.

Recordings are Ogg Opus, which Chrome and Firefox play; older versions of
Safari do not.

## Transcription

Recordings from the pendant are turned into text by one of three engines.
Choose under Settings, Transcription; conversations imported from Limitless
keep the transcript they came with.

- **On this computer** (the default): Whisper, running here with
  [faster-whisper](https://github.com/SYSTRAN/faster-whisper). No audio leaves
  the computer. The speech model (about 1.6 GB) downloads the first time it is
  used. It cannot tell speakers apart.
- **Deepgram**: a hosted service that adds Speaker 1, Speaker 2 to each
  conversation. The audio of every new recording is sent to Deepgram and billed
  to your Deepgram account. In our measurements its speaker labels were no
  better than guessing; see [Experiments](experiments.md).
- **Whisper server**: a Whisper server of your own, such as a GPU machine on
  your network, so a laptop does not have to do the work. Any server that
  speaks the OpenAI audio API will do (faster-whisper-server,
  Speaches, whisper.cpp's server, or OpenAI itself). Enter three things:
  - **Server address**, ending in `/v1`, for example `http://colossus:8000/v1`.
    Limitful adds `/audio/transcriptions` to it.
  - **Model**, `whisper-1` unless the server names its model differently, such
    as `large-v3`. A server answers to `whisper-1` whatever model it runs.
  - **Key**, only if the server asks for one. It is kept in
    `~/.config/limitful/config.json` like the other keys, readable only by you;
    Settings shows only its last four characters, and it is sent only to that
    server. An `http://` address is not encrypted, so use one only on a network
    you trust, such as your own or [Tailscale](https://tailscale.com).

  Each recording is sent as a file and comes back with the time each sentence
  begins, so playing from a sentence, search and speaker labels work as they do
  with local Whisper. Like local Whisper it cannot tell speakers apart. When
  you save, Limitful asks the server which models it has and shows a plain
  message if it cannot be reached, does not accept the key, or lacks the model;
  nothing is saved until that passes.

  **If the server is out of reach** (it is switched off, the network is down, it
  is overloaded or it answers too slowly), the recording is transcribed on this
  computer with local Whisper, provided its speech model is already downloaded.
  A fallback never starts a 1.6 GB download. Without that model the recording
  stays on the list of audio waiting to be transcribed and is tried again at the
  next sync, with the reason shown. Audio is never dropped. The server is asked
  again every few minutes, and used as soon as it answers. The log says which
  engine did the work, and the engine is kept with each recording. A server
  that refuses the request, with a wrong key or a model it does not have, is
  not treated as an outage: the error is shown so that the setting can be fixed.

The command line follows the saved choice. `uv run limitful transcribe --engine
external` (or `LIMITFUL_TRANSCRIBER=external`) uses the Whisper server for one
run, and `--language en` is passed on to it.

## Summaries and reminders

Recordings are grouped into conversations (five minutes of silence ends one).
A language model can then give each a title and a short summary, and suggest
reminders for things someone said they would do. This is off until you choose
what writes them, under Settings, Summaries:

- **Claude**: paste an Anthropic API key, or leave the field empty to use the
  `ANTHROPIC_API_KEY` environment variable or an `ant auth login` sign-in.
  The text of each conversation is sent to Anthropic; audio is not. Settings
  lets you pick which of the latest Claude models writes them and answers Ask; smaller models
  cost less.
- **Ollama**: a model served by Ollama (`llama3.1` at
  `http://localhost:11434` by default). Settings lets you pick from the models
  that server has and enter another server URL; it checks that the server is running and has the model before
  saving the choice. Conversation text is sent to that server, so a remote
  Ollama server receives it. Run `ollama pull <model>` first. Tried on the
  made-up demo conversations, it took about seven seconds each and wrote
  usable titles and summaries, but suggested three times as many reminders as
  Claude and got some details wrong.

New conversations are summarised after each sync. `uv run limitful digest`
does it by hand, and `--redo` writes them again for conversations recorded
from the pendant. Imported conversations keep Limitless's titles and are not
summarised.

Each day also gets a recap at the top of its page: one sentence on what the
day was about, then its main threads. It is written from the titles and
summaries of that day's conversations, not from the transcripts, once the day
is over and it has at least two summarised conversations. For today, or for
days imported from Limitless, click "Write a recap of this day"; imported days
are not sent anywhere until you do. `uv run limitful digest --days` writes a
recap for every finished day that lacks one, imported history included.

The Reminders page shows suggestions grouped by day, each with a link that
plays the moment it came up. Keep one and it moves to your to-do list; tick it
off when it is done.

## Ask

| Ask, with links to the lines behind the answer | Reminders, found in what was said |
|---|---|
| <img src="../assets/screenshots/ask.png" alt="A question answered with citations"> | <img src="../assets/screenshots/reminders.png" alt="Suggested reminders beside a to-do list"> |

The conversations in these pictures are made up.

The Ask page answers questions such as "what did the dentist say about the
crown?" by searching and reading your transcripts. It also looks through your
reminders, with what you did with each, for questions such as "what did I
promise Elena?" or "what is still on my to-do list?". Answers cite the lines they
rest on, and each citation opens that line. Chats are saved. From the command
line: `uv run limitful ask "..."`.

Ask uses the model chosen under Settings, Summaries, Claude or Ollama. Your
questions, the earlier messages of that chat and whatever the model reads to
answer (search hits, conversation titles, whole conversations, reminders) go to that
model: to Anthropic for Claude, or to the Ollama server named in Settings,
which may be this computer or another machine on your network. With Ollama,
pick a model that supports tool calling (such as gpt-oss, qwen3 or llama3.1);
a model that cannot call tools is given the best search hits up front and
answers once. A model with a long context length set in its Modelfile
(num_ctx) reads more before it answers.

## Bringing your Limitless history

Limitless shut down on December 1, 2026 and deleted its copy of your history.
If you requested a data export before then, import the zip from Settings,
Import, or with:

```sh
uv run limitful import data-export.zip
```

Transcripts, section headings, audio and reminders are imported, and
importing the same export twice adds nothing. Speakers keep Limitless's
"Speaker 1", "Speaker 2" within each conversation. Chats in the export are not
imported yet.

## Adding other recordings

Audio recorded somewhere else, such as a Voice Memo from your phone, can join
the Lifelog. Drop the files anywhere on the page, choose them in Settings
under Import, or run:

```sh
uv run limitful add "New Recording.m4a"
uv run limitful transcribe
```

To get a Voice Memo onto the computer, share it from the phone by AirDrop, or
drag it out of the Voice Memos app on a Mac. `.m4a`, `.mp3`, `.wav` and most
other kinds of audio are read. Each recording is kept as Ogg Opus beside the
pendant's audio and transcribed the same way, by whichever engine
you chose under [Transcription](#transcription). Adding the same file twice adds nothing.

A recording is filed at the moment it began. That is read from a date and time
in the file's name (`20261114 093012.m4a`), then from the date written inside
the file, then from when the file was last changed. A file that has been
edited or copied by another app can carry the wrong date. Settings, Import
lists every recording you added: **Change time** moves one, with its lines and
summary, and **Remove** deletes its audio and lines from Limitful (never the
original).

### Voice Memos on a Mac

On a Mac signed in to the same Apple account as your iPhone, the Voice Memos
app keeps a copy of every memo. Limitful can read that copy, so a memo
recorded on the phone appears in the Lifelog at the next sync, with its title
and exact time. Turn it on in Settings, Import, **Bring in Voice Memos**, or
run it once with:

```sh
uv run limitful voice-memos --since 2026-11-01
uv run limitful transcribe
```

- Only memos recorded after you turn it on are brought in, unless you choose
  to bring in older ones too.
- Nothing is fetched from Apple, and the Voice Memos library is only read.
  Memos in Recently Deleted are skipped, and one you remove in Limitful does
  not come back.
- macOS guards that folder. Limitful needs **Full Disk Access**: System
  Settings, Privacy & Security, Full Disk Access, then add the program that
  Settings names (the Python that runs Limitful) and reopen Limitful. That
  lets the program read any file you can, so it is your call.
- Voice Memos must be turned on under System Settings, your name, iCloud, on
  both devices. Apple does not document this folder and has moved it before;
  if a macOS update breaks it, dropping files still works.

Lines in a Limitless transcript usually sit about a second away from where
they are heard. `uv run limitful retime` listens to the imported audio with Whisper
and moves each line to where its words are; `--minutes 60` does it in
stages and `--undo` puts everything back. It takes roughly a fifth of the
audio's length on a laptop CPU, and nearer a third when the laptop is busy.

The same job runs from Settings, under **Timing of imported lines**, which
shows how many recordings and hours are left. Progress shows at the top of the
page, the page stays usable, and nothing else (a sync, an import) can start
until it finishes. **Stop** lets the recording in hand finish, then stops;
starting again carries on with the rest.

## Calendar

Connect a calendar and each conversation shows the event it overlaps: its
name, the time it was booked for, who was invited and where. There are two
ways in, under Settings, Integrations, and both can be on at once.

### Google Calendar

You sign in on Google's own page and allow Limitful to read your calendars.
It covers your main calendar and the others ticked in Google Calendar, and
leaves out invitations you declined. Google asks every app for a client ID;
you make your own, once, so nothing passes through anyone else's servers:

1. Create a project at <https://console.cloud.google.com/projectcreate>.
2. Enable the Google Calendar API for it:
   <https://console.cloud.google.com/apis/library/calendar-json.googleapis.com>.
3. Open Google Auth Platform, <https://console.cloud.google.com/auth/overview>,
   and press Get started. App name: Limitful. Audience: External.
4. Under Audience, press **Publish app**. Left in "Testing", Google ends the
   sign-in after seven days.
5. Under Clients, create a client of the type **Desktop app**, and copy its
   client ID and client secret into Settings.
6. Press **Connect Google Calendar**. Google warns that it has not verified
   the app, because it is your own: choose Advanced, then "Go to Limitful",
   and tick both calendar boxes.

Limitful asks for two read-only permissions: the list of your calendars, and
their events. The sign-in, client ID and secret are kept in the settings file
and never shown on the page. **Disconnect** tells Google to end the access
and forgets all of it.

### Any calendar, by its link

Paste the calendar's private `.ics` link:

- **Google Calendar**: Settings, the calendar under "Settings for my
  calendars", Integrate calendar, "Secret address in iCal format".
- **iCloud**: share the calendar as a Public Calendar and copy its link.
- **Outlook**: Settings, Calendar, Shared calendars, Publish a calendar, then
  copy the ICS link.

### What the calendar is used for

- Each conversation shows the event it overlaps.
- **Transcription** is told the names of the people invited and the event's
  title, so they come out spelled right. This applies to recordings
  transcribed from then on.
- **Summaries and notes** are told which event was booked, to recognise the
  meeting and spell names. They are told to go by the transcript when the two
  disagree.
- **Ask and the MCP server** see the event beside each conversation, so "the
  budget review" finds the right one.

With local Whisper and Ollama none of this leaves your computer. If you chose
Deepgram or Claude, the event's name and the names invited are sent to that
service with the conversation. Email addresses are not used as name hints.

### How it behaves

- Anyone holding a calendar link can read the calendar, so it is kept like an API
  key: in the settings file, sent only to the calendar's own address, and
  never shown on the page again.
- Calendars are only read. Events since your first recording are copied
  into the data folder and replaced at each sync (at most every half hour) or
  when you press **Check now**. Disconnecting deletes the copy.
- A conversation takes the event it shares the most time with, as long as
  that is at least a minute and half of the shorter of the two. All-day and
  cancelled events are left out.
- The Mac's own Calendar app is not read: macOS only lets a packaged app ask
  for that, and Limitful runs as a plain program.

## Search by meaning

The search box and Ask match words exactly. Search by meaning also finds lines
that say the same thing in other words: asking about a "massage for the lymph
system" finds the talk about lymphatic drainage. It is off until you set it
up, in Settings under **Search by meaning** or with:

```sh
uv run limitful index                       # build it, or add what is new
uv run limitful index --find "heat cabin"   # try it from the terminal
uv run limitful index --remove              # delete it; transcripts are untouched
```

It runs on this computer. A small model (34 MB, downloaded once and checked
against a pinned checksum) turns each line, together with the two lines either
side of it, into a list of numbers; these are kept in `search.db` next to
`pendant.db`, 26 MB for 31,750 lines. Building it for those lines took 9
minutes on one run and 23 on another, on a laptop busy with other work both
times; a search then takes about a fiftieth of a second. It can be stopped and carries
on where it left off, and once it exists new lines are added as they are
transcribed or imported. A big import takes a few minutes to add; in the app
it shows as a job at the top of the page and can be stopped.

Once the index exists:

- **Ask** gets a second way to look things up and is told when to use it.
- **A full search** lists exact matches first, exactly as before, and under
  them up to eight moments that are close in meaning.

How well it works was measured: see [Experiments](experiments.md#search-by-meaning).

## On your phone

The Lifelog page works on a phone screen, and a phone on your network can open
it once you allow that. The computer keeps doing the work: it syncs the
pendant, transcribes and stores everything, and has to be on and running
Limitful. The phone only reads and plays.

1. On the computer, open Settings, Phone. Choose a passcode of at least eight
   characters and save it.
2. Switch on **Let other devices open the Lifelog**. The page shows an address
   such as `http://192.168.1.20:4748`.
3. On the phone, on the same Wi-Fi, point the camera at the QR code on that
   page, or type the address, and enter the passcode.
4. To keep it like an app, use Add to Home Screen in the browser's share menu
   (Safari) or main menu (Chrome).

What to know before switching it on:

- **It is off by default.** Until you switch it on, nothing outside the
  computer can reach the Lifelog. Switching it off closes the door again at
  once.
- **A signed-in device can do what you can do at the computer**: read, search,
  play, ask, rename, delete. It cannot change phone access, start-at-login or
  the Google sign-in; those stay on the computer.
- **The connection is not encrypted.** On your home Wi-Fi that means other
  devices on it could, with effort, read what passes, the passcode included.
  Do not switch it on while on shared or public Wi-Fi.
- A device stays signed in for 30 days. Changing the passcode, or **Sign out
  every device**, ends every session. Five wrong passcodes in five minutes
  stop all sign-ins for five minutes.
- The address uses the port one above the Lifelog's own (4748 for the usual
  4747). If your computer's address on the network changes, so does the
  address to open.

If the phone shows nothing, or keeps loading:

- The phone must be on the same Wi-Fi as the computer, not on mobile data.
  Guest networks, and some routers' "client isolation", keep devices apart.
- The computer's firewall must let Python accept incoming connections. On
  macOS, System Settings, Network, Firewall, Options: allow the `python` entry,
  or answer Allow when macOS asks as you switch phone access on.
- A VPN on the computer can make Settings show an address the phone cannot
  reach. Turn it off, or use the computer's Wi-Fi address from its network
  settings with the same port.
- From the computer itself, `http://localhost:4748` should show the sign-in
  page. If it does not, phone access is not running.

Away from home, a private network such as Tailscale reaches the computer
without opening anything to the internet, and encrypts the connection. With
Tailscale on the computer, the QR code in Settings, Phone is for its Tailscale
address, which works at home too; the Wi-Fi address is written under it. Do not forward the port on your router.

### The phone app (experimental)

`mobile/` holds an app for iPhone and Android that does one thing the page
cannot: it copies recordings off the pendant over Bluetooth while you are away
from the computer, and passes them on when the computer is in reach. The
computer still transcribes and keeps everything, and the app shows the same
Lifelog page. **It has been run on one iPhone with one real pendant, and not
on Android**, and it is not in the app stores: you build it yourself (see
[mobile/README.md](../mobile/README.md)).

- **The pendant talks to one device.** While it remembers the computer it
  refuses the phone. Make it forget first, with the USB cable: Settings,
  Pendant, Pairing, **Forget the old computer** (see
  [Moving a pendant](pendant.md#moving-a-pendant-to-another-computer-without-erasing-it)).
  Then open the app near the pendant and accept the pairing request. From then
  on the phone does the syncing and the computer cannot.
  Once the phone has handed recordings over, the computer stops trying by
  itself until it reaches the pendant again.
- **Sign in** with the address and passcode from Settings, Phone, as above.
- **When the pendant deletes a recording.** By default only once the computer
  has it, so away from the computer the audio is on the pendant and the phone
  both. The app's **Free up the pendant away from the computer** switch
  deletes it from the pendant as soon as the phone has it; until you are back,
  the phone then holds the only copy.
- The bar at the bottom says what the pendant is doing and how much audio is
  waiting on the phone. Tap it for battery, space left and **Sync now**.
- **Tell me when syncing stops** sends a notification if nothing has come from
  the pendant for four hours, or it has under four hours of room left. One
  that would come between 10 at night and 8 in the morning waits until 8:30.
- **Syncing with the app off screen (iPhone).** The app keeps its connection
  to the pendant and asks the phone to wake it when the pendant comes back in
  reach or its battery level moves; it then syncs, at most every five
  minutes. The phone has been seen to start the app this way, but how often
  it syncs over a day with the phone locked has not been measured. Swiping
  the app away in the app switcher stops it until you open it again. Tap the
  bar and read **Lately** to see when it last synced and why.
- **Sync as you talk (experimental)** adds a third reason to wake: the pendant
  tells the phone whenever it hears something. It still records to its own
  storage. What this costs the pendant's battery has not been measured.
- A newly installed app starts signed out, even if an earlier install was
  signed in.

## Using it from other apps (MCP)

Limitful can serve the Lifelog to an assistant over the Model Context
Protocol, so that Claude Desktop, Claude Code, Cursor or any other MCP client
can answer from what was said. Print the settings for your Lifelog:

```
uv run limitful mcp --config
```

and paste the result into the app's MCP settings (in Claude Desktop:
Settings, Developer, Edit Config). In Claude Code, the same thing is:

```
claude mcp add limitful -- /path/to/limitful/.venv/bin/python3 -m limitful mcp
```

with the path that `--config` printed. The app starts the server itself when
it needs it; the Lifelog page does not have to be open.

The assistant gets eight tools, and every one only reads:

| Tool | What it answers |
|---|---|
| `limitful_overview` | What the Lifelog holds, and the most recent days |
| `limitful_get_day` | A day's recap, conversations with their notes, and open reminders |
| `limitful_list_conversations` | The conversations in a range of dates |
| `limitful_read_conversation` | A conversation's transcript, 250 lines at a time |
| `limitful_search_lines` | Lines containing given words or names |
| `limitful_search_meaning` | Moments about a subject, once that index is built |
| `limitful_list_reminders` | Reminders, open or otherwise |
| `limitful_list_people` | The people you have named |

Whatever a tool returns goes to the app that asked and
on to the model that app uses, so connect only apps you would hand your
transcripts to. A hosted assistant sees every line it reads.

**Letting it act.** As set up above, nothing is changed through it. To let
the assistant keep, finish or dismiss a reminder and rename a conversation,
add `--allow-changes`:

```
uv run limitful mcp --config --allow-changes
```

That adds two tools, `limitful_set_reminder` and
`limitful_rename_conversation`. Each change can be put back, from the
assistant or on the Lifelog page, and nothing can be deleted this way. The
assistant is told to change things only when you ask. A transcript is still
text a model reads, so keep the app's own confirmation for these two tools
switched on if it has one.

## The pendant, from the app

The Lifelog's Settings page has a Pendant section:

- **Check pendant** reads its battery level, how much audio is waiting and how
  much room is left.
- **Sync now** does what `watch` does, once: downloads new audio, frees it on
  the pendant, then transcribes and summarises it, with progress shown.
- **Light** sets the brightness of the pendant's light, from off to 100%. The
  pendant does not report its brightness, so the slider shows the last value
  set from here.

From the command line, `uv run limitful status` shows the same readings and
`--brightness 40` sets the light.

With the pendant plugged in by USB cable, the section also shows its firmware
version, battery voltage and temperature, and the light slider shows the
pendant's real brightness. These are read over the pendant's USB shell, using
three read-only commands. The only other thing Limitful ever types there is
`ble unpair`, and only when you click Forget the old computer (see
[Moving a pendant without erasing it](pendant.md#moving-a-pendant-to-another-computer-without-erasing-it)).

- **Pause** stops the app keeping audio. The pendant itself cannot be told to
  stop recording (no such command is known, and its live-stream mode keeps
  writing to storage, which was measured). So a pause is kept by the app: the
  pendant goes on recording, and anything from the paused period is deleted
  when it syncs, without being stored or transcribed. A Paused marker shows on
  every page until you resume. To stop the pendant recording at all, hold its
  button for two seconds to switch it off.
- **Pairing** has three buttons. Start pairing waits three minutes while
  you put the pendant in pairing mode. Unpair makes the pendant forget this
  computer so another can pair with it, keeping its recordings. Pair without
  erasing opens the USB route described in
  [Moving a pendant without erasing it](pendant.md#moving-a-pendant-to-another-computer-without-erasing-it).

On the command line: `uv run limitful pause`, `resume`, `pair` and `unpair`.

The Bluetooth unpair command has only been tested against a simulated
pendant. Unpairing over USB has been done on a real one.

## Running in the background

On macOS, Limitful can start when you log in and keep the pendant synced with
no terminal open. Switch it on under Settings, Pendant, or:

```sh
uv run limitful autostart on      # off, or status
```

This adds a login item (`~/Library/LaunchAgents/dev.limitful.app.plist`) that
runs the Lifelog with `--sync-every 120`: every two minutes it looks for the
pendant and, when it is in reach, downloads new audio, frees it on the pendant,
and transcribes and summarises it. A pendant that is away is not an error. Its
log is `limitful.log` in the data folder. Switched on from the app, it takes
effect at your next login, and the app you have open starts syncing by itself
straight away. The first time, macOS may ask whether Python can use Bluetooth.

On other systems, or to do the same by hand:

```sh
uv run limitful watch
```

`watch` checks for the pendant every two minutes. When it is in range it
downloads new audio, frees that audio on the pendant, transcribes it and, if
a summary writer is chosen, summarises it. Leave
it running in a terminal. Use `--keep` to leave audio on the pendant and
`--no-transcribe` to download only. `uv run limitful serve --sync-every 120` does the
same from inside the Lifelog.

## Freeing space on the pendant

By default `sync` is read-only: the pendant keeps its copy and will send the
same pages again next time (they are skipped locally).

```sh
uv run limitful sync --ack
```

`--ack` tells the pendant to delete pages once they are safely on disk. After
that your computer holds the only copy, so back up the data folder.

## Options and environment variables

`uv run limitful --help` lists the commands, and `uv run limitful <command>
--help` lists every option. The ones not mentioned above:

| Option | On | What it does |
|---|---|---|
| `--address` | `status`, `sync` | Name the pendant, from `scan`, when more than one is near |
| `--timeout` | `scan`, `status`, `sync`, `pair`, `unpair` | Wait longer for the pendant |
| `--no-export` | `sync` | Download pages without writing audio files |
| `--model`, `--language` | `transcribe`, `watch`, `retime` | Another Whisper model, or a fixed language such as `en` |
| `--engine` | `transcribe` | `local`, `deepgram` or `external` (a Whisper server) for this run |
| `--redo` | `transcribe` | Transcribe the pendant's recordings again |
| `--reset`, `--unlink-imported` | `speakers` | Start speaker grouping over, or undo `--link-imported` |
| `--provider`, `--llm-model` | `digest`, `notes`, `watch`, `ask` | Use another summary writer or model for this run |
| `--redo` | `notes` | Write notes again for conversations that have them |
| `--data-dir` | `mcp` | Serve another Lifelog than the default |
| `--allow-changes` | `mcp` | Let the app set reminders and rename conversations too |
| `--interval`, `--no-transcribe` | `watch` | Seconds between attempts; download only |
| `--port` | `serve`, `autostart` | Port for the Lifelog |

| Environment variable | What it sets |
|---|---|
| `LIMITFUL_DATA` | The data folder (default `~/Limitful`) |
| `LIMITFUL_CONFIG` | The settings file (default `~/.config/limitful/config.json`) |
| `LIMITFUL_CACHE` | Where the voice and search models are kept (default `~/.cache/limitful`) |
| `LIMITFUL_LLM` | `claude` or `ollama`, overriding the Summaries choice in Settings |
| `LIMITFUL_TRANSCRIBER` | `local`, `deepgram` or `external`, overriding the Transcription choice |
| `PORT` | The Lifelog's port (default 4747) |
| `ANTHROPIC_API_KEY` | Used for Claude when no key is saved in Settings |

Settings shows the saved choices, not these overrides. The login item passes
on only `LIMITFUL_CONFIG`, so at login the saved settings apply. A data folder
named `~/PendantSync`, from before the project had a name, is used if it
exists and `~/Limitful` does not.
