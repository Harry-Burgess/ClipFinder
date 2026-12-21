"""From a recording to a review page. Every step is skipped if its file is already there, so a stopped run carries on."""
import re
from datetime import datetime
from pathlib import Path

from . import ai, candidates, media, settings, transcribe


def slug(text):
    return re.sub(r"[^\w-]+", "-", text, flags=re.ASCII).strip("-")[:80] or "recording"


def folder_for(recording, name=None):
    """The recording's folder. Another recording with the same name gets -2, -3..."""
    base, n = slug(name or recording.stem), 1
    while True:
        folder = settings.DATA / (base if n == 1 else f"{base}-{n}")
        info = media.read_json(folder / "info.json")
        if info is None or info["recording"] == str(recording):
            return folder
        n += 1


def add(recording, name=None, title=None, repick=False):
    recording = Path(recording).expanduser().resolve()
    if not recording.is_file():
        raise SystemExit(f"No such file: {recording}")
    details = media.probe(recording)
    folder = folder_for(recording, name)
    folder.mkdir(parents=True, exist_ok=True)
    old = media.read_json(folder / "info.json", {})
    media.write_json(folder / "info.json", {**old, "title": title or old.get("title") or recording.stem,
                                            "recording": str(recording), **details})
    mic = media.track(settings.MIC_TRACK, details["audio_tracks"])
    mix = media.track(settings.MIX_TRACK, details["audio_tracks"])
    print(f"{folder.name}: {details['seconds'] / 60:.0f} minutes, {details['width']}x{details['height']}, "
          f"{details['audio_tracks']} audio track(s)", flush=True)

    if not (folder / "preview.mp4").exists():
        print("1/4 making the preview...", flush=True)
        media.preview(recording, folder / "preview.mp4", mix)
    if not (folder / "levels.json").exists():
        print("2/4 measuring loudness...", flush=True)
        mic_db = media.levels(recording, mic)
        mix_db = mic_db if mix == mic else media.levels(recording, mix)
        media.write_json(folder / "levels.json", {"step": media.STEP, "mic": mic_db.tolist(), "mix": mix_db.tolist()})
    if not (folder / "transcript.json").exists():
        print("3/4 transcribing...", flush=True)
        transcribe.transcribe(recording, folder / "transcript.json", mic)
    if repick or not (folder / "clips.json").exists():
        print("4/4 choosing clips...", flush=True)
        choose(folder, details["seconds"])
    clips = media.read_json(folder / "clips.json")
    print(f"{len(clips)} clips to review: http://localhost:{settings.PORT}/clips/{folder.name}/review.html", flush=True)
    return folder


def choose(folder, seconds):
    segments = media.read_json(folder / "transcript.json")["segments"]
    found = candidates.find(segments, media.np.array(media.read_json(folder / "levels.json")["mic"]), seconds,
                            settings.CANDIDATES)
    clips = found
    if settings.AI_COMMAND and segments:
        try:
            picks = ai.pick(segments, found, seconds)
            # The AI's picks first, then the measured moments it didn't cover.
            clips = picks + [c for c in found if not any(c["start"] < p["end"] and p["start"] < c["end"] for p in picks)]
            print(f"  the AI picked {len(picks)}", flush=True)
        except Exception as e:
            print(f"  the AI step didn't work, so these are the measured moments only ({e})", flush=True)
    old = folder / "clips.json"
    if old.exists():                       # votes belong to the old list: keep both, side by side
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for f in (old, folder / "votes.json"):
            if f.exists():
                f.rename(f.with_name(f"{f.stem}.before-{stamp}.json"))
    media.write_json(old, clips)
