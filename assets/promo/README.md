# The promo video

`limitful-promo.mp4` is a walk through the app of about 80 seconds, with captions and music:
the setup guide, a day in the Lifelog with a conversation's notes, calendar event and transcript,
search, reminders, People, Settings and Ask.
`poster.jpg` is a still from it. The main README plays the video from a copy uploaded to GitHub (a `user-attachments` link); after re-recording, drop the new file into any GitHub comment box and put the link it gives on its own line in the README.

`limitful-launch.mp4` is a 48-second cut for social media: a few big lines, the
pendant being checked and the app's best moments, with no setup guide, over the
same music. A short exchange between two people is played aloud in it. Make it again with
`node assets/promo/make_promo.mjs --short`.

`limitful-news.mp4` is a 40-second cut about what one contributor added: sync progress, a sync
that carries on after the pendant drops off, clearing suggested reminders, and Ollama in Settings
and Ask. Make it again with `node assets/promo/make_promo.mjs --news`; for another round of
changes, rewrite its cards and scenes.

`limitful-phone.mp4` is a half-minute cut about the phone: switching on phone
access and its code, the Lifelog at a phone's width with the player,
and the experimental phone app syncing the pendant. Make it again with
`node assets/promo/make_promo.mjs --phone`. The phone is drawn; the page inside it is the real
one, running at a phone's width. The app's own bar and pendant sheet are native and cannot be
filmed this way, so they are drawn to match `mobile/App.tsx`: change both together. The
addresses shown are made up, and switching phone access on in it opens nothing to the network.

Everything in it is made up. The conversations are the ones `limitful demo`
writes, two days at a trade show spent meeting possible customers, and `pretend_server.py` stands in for the pendant, the speech model
download and Ask, and gives one conversation notes and a calendar event, so making the video touches no real pendant, sends nothing to
a hosted model and never opens your own data folder.

What is played back comes from `featured-talk.ogg`: the opening of one
made-up conversation, read by synthetic voices from ElevenLabs over generated
hall noise. `featured-talk.json` says when each line is spoken in it and which lines the launch cut plays. Nobody
real is heard. Only the launch cut lets it be heard; in the tour it plays silently.

Both open on Limitless's own mark and a photo of the pendant, so it
is plain what the video is about. `limitless-mark.svg` and
`limitless-pendant.webp` are Limitless's, taken from limitless.ai, and are not
covered by this project's licence.

The music is the start of "One Cool Minute" by Loyalty Freak Music, which the
artist released into the public domain (CC0). `launch-music.ogg` is its first
82 seconds, from
[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Loyalty_Freak_Music_-_02_-_One_Cool_Minute.ogg).

## Making it again

When the app's look changes, record it again:

```sh
node assets/promo/make_promo.mjs
```

It needs node 22 or newer, `uv`, `ffmpeg` and Google Chrome, takes about two
minutes, and overwrites the video and the poster. It starts the pretend server
on port 4811 and a headless Chrome, drives the page with real clicks and
typing, films it, and assembles the frames with ffmpeg.

Settings, from the environment: `PROMO_WORK` (folder for frames and the
scratch data; a temporary folder by default), `PROMO_PORT`,
`PROMO_CHROME_PORT`, `CHROME` (path to the browser), `PROMO_SPEED` (playback
speed against filming speed, 1.12 by default) and `PROMO_CRF` (ffmpeg quality,
25 by default; lower is better and bigger) and `PROMO_SILENT` (set it to leave
the music out).

The scenes are the lines after `scene("…")` in `make_promo.mjs`: each is a
caption, some clicks and a pause. If a button is renamed in the app, the script
stops and names what it was waiting for.
