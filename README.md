# Clip Finder

Finds the moments worth posting in a long stream recording, lets you vote on them and trim them in your browser, then
makes the finished clips.

1. **Add a recording.** It makes a small preview, transcribes your voice with a time for every word, and lists the moments
   with shouting, reactions, laughter or fast talking. If you want, an AI also reads the transcript and picks clips.
2. **Review.** Vote yes, maybe or no with one key. Cut by dragging on the timeline or clicking words, fix caption words,
   add tags and a title. Everything saves as you go.
3. **Export.** Vertical 1080x1920 clips with captions and your title, or plain cuts of the original.

![The review page: the clip playing, its cuts on the timeline, and the words being said](docs/review.png)

Finished vertical clips, with the camera on top, and the title and captions added by the export:

![Three exported vertical clips](docs/exports.png)

*The game, streamer and footage in these screenshots were made up for this README.*

It runs on your own computer. Nothing is uploaded unless you turn on the AI step, which sends the transcript (not the
video) to the AI you choose.

## Install

Made and tested on Windows 11. Nothing in it is Windows-only, but macOS and Linux haven't been tested yet.

You need [Python](https://www.python.org/downloads/) 3.10 or newer and ffmpeg:

- Windows: `winget install Gyan.FFmpeg`
- macOS: `brew install ffmpeg-full`, then set `CLIPFINDER_FFMPEG` to its `bin` folder (the captions need a version with libass)
- Linux: `sudo apt install ffmpeg`

Then, in this folder:

```
python -m venv .venv
.venv\Scripts\activate            (macOS and Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m clipfinder check
```

`check` tells you what's missing. The first transcript downloads the speech model (about 3 GB on an NVIDIA GPU, 500 MB on
a CPU).

## Use

```
python -m clipfinder add "D:\Recordings\2026-01-31 20-00-00.mp4"
python -m clipfinder serve
```

Open http://localhost:8765, vote, then stop the server or open a second terminal:

```
python -m clipfinder export 2026-01-31-20-00-00
```

| Command | What it does |
| --- | --- |
| `add <recording>` | Prepares a recording. If it's stopped halfway, run it again and it carries on. `--title "..."` names it, `--repick` chooses the clips again and keeps the old list and votes as copies. |
| `serve` | Runs the review pages. |
| `export <name>` | Makes every clip voted yes. `--only C3 C7`, `--tag "Compilation"`, `--wide` (original shape, no captions or title), `--no-captions`. Earlier exports are never overwritten. |
| `watch` | Adds each new recording that lands in `CLIPFINDER_WATCH`. Waits while any recording is still growing, so it doesn't start during a stream. |
| `check` | Shows what's set up. |

Keys on the review page: **Y** / **M** / **N** vote, **R** replay, **Space** pause, **left** / **right** change clip. Hover
over anything for help.

## Settings

Copy `.env.example` to `.env` and change what you need, or set environment variables with the same names. Everything is
optional. The ones worth setting first:

- **`CLIPFINDER_MIC_TRACK`**: if OBS records your microphone on its own audio track, give its number. This helps more
  than anything else, because game sound confuses the transcript and hides the shouting. In OBS, turn on more than one
  track under Settings > Output > Recording, then choose tracks in Advanced Audio Properties. The number counts the tracks
  that are in the file.
- **`CLIPFINDER_CAM_CROP`**: where your webcam is in the recording, as `x:y:w:h` in pixels. Vertical clips then have the
  camera on top and the game below. Without it, they show the whole picture over a blurred background.
- **`CLIPFINDER_AI_COMMAND`**: a command that reads a prompt on standard input and prints the answer, such as
  `claude -p --tools ""` or `ollama run llama3.1`. The AI's picks go first in the list, followed by the measured moments.
- **`CLIPFINDER_NAMES`**: names and words the transcript keeps getting wrong.

In a clip's title, put `*stars*` round words to make them orange.

## NVIDIA GPU

A GPU makes transcripts many times faster. Install NVIDIA's libraries with:

```
pip install -r requirements-gpu.txt
```

If the GPU can't be used, Clip Finder says why and uses the CPU.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

They use temporary folders and ignore your `.env`.

## Good to know

- The built-in reaction words are English. For another language set `CLIPFINDER_LANGUAGE` and add your own
  `CLIPFINDER_REACTION_WORDS`.
- Clips are found from sound. A great moment nobody reacts to out loud won't be listed.
- Keep the original recording where it is until you've exported: clips are cut from it, not from the preview.
- The review pages only answer on your own computer.

The bundled font is Big Shoulders Display, under the SIL Open Font License (`clipfinder/fonts/OFL.txt`).
