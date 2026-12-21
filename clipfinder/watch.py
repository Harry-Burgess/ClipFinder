"""Keep an eye on a folder and make a review page for every new recording in it."""
import time

from . import media, pipeline, settings

KINDS = {".mp4", ".mkv", ".mov", ".flv", ".ts"}


def watch():
    if not settings.WATCH or not settings.WATCH.is_dir():
        raise SystemExit("Set CLIPFINDER_WATCH to the folder your recordings go in.")
    state_path = settings.DATA / "_watch.json"
    settings.DATA.mkdir(parents=True, exist_ok=True)
    ours = [settings.DATA.resolve(), settings.EXPORTS.resolve()]

    def files():
        found = {}
        for f in settings.WATCH.resolve().rglob("*"):
            if f.suffix.lower() in KINDS and not any(o in f.parents for o in ours):
                try:
                    found[str(f)] = f.stat().st_size
                except OSError:
                    pass                      # moved or deleted this second
        return found

    state = media.read_json(state_path)
    if state is None:                         # first run: what's already there is left alone
        state = {f: "already there" for f in files()}
        media.write_json(state_path, state)
        print(f"{len(state)} recording(s) already there: left alone (use 'add' for any you want)")
    print(f"Watching {settings.WATCH} (Ctrl+C stops it)", flush=True)
    sizes, since = {}, {}
    try:
        while True:
            now, seen = time.monotonic(), files()
            for f, size in seen.items():
                if sizes.get(f) != size:
                    sizes[f], since[f] = size, now
            # Nothing starts while any file is still growing: that's probably a live stream.
            growing = any(now - since[f] < settings.SETTLE_MINUTES * 60 for f in seen if f not in state)
            for f in sorted(f for f in seen if f not in state) if not growing else []:
                try:
                    pipeline.add(f)
                    state[f] = "done"
                except (Exception, SystemExit) as e:
                    state[f] = f"failed: {e}"
                    print(f"{f} failed: {e}\n  Try it again with: python -m clipfinder add \"{f}\"", flush=True)
                media.write_json(state_path, state)
            time.sleep(min(30, max(1, settings.SETTLE_MINUTES * 20)))
    except KeyboardInterrupt:
        pass
