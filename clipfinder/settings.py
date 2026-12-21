"""Settings: environment variables, or the same names in a .env file next to README.md (real variables win)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent


def _load_env_file(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (x.strip() for x in line.split("=", 1))
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file(ROOT / ".env")


def text(name, default=""):
    return os.environ.get(f"CLIPFINDER_{name}", "").strip() or default


def number(name, default):
    value = text(name)
    try:
        return type(default)(value) if value else default
    except ValueError:
        raise SystemExit(f"CLIPFINDER_{name} should be a number, not {value!r}")


def flag(name):
    return text(name).lower() in ("1", "true", "yes", "on")


def path(name, default=None):
    value = text(name)
    if not value:
        return default
    p = Path(value).expanduser()
    return p if p.is_absolute() else ROOT / p


def crop(name):
    """A rectangle written x:y:w:h in the recording's pixels, or None."""
    value = text(name)
    if not value:
        return None
    try:
        x, y, w, h = (int(v) for v in value.split(":"))
        assert x >= 0 and y >= 0 and w > 0 and h > 0
    except (ValueError, AssertionError):
        raise SystemExit(f"CLIPFINDER_{name} should look like x:y:w:h (for example 0:600:480:480), not {value!r}")
    return x, y, w, h


DATA = path("DATA", ROOT / "clips")
EXPORTS = path("EXPORTS", ROOT / "exports")
PORT = number("PORT", 8765)
MIC_TRACK = number("MIC_TRACK", 1)            # counted from 1, like OBS
MIX_TRACK = number("MIX_TRACK", 1)
LANGUAGE = text("LANGUAGE", "en")
MODEL = text("WHISPER_MODEL")                 # empty: large-v3 on an NVIDIA GPU, small on a CPU
DEVICE = text("DEVICE", "auto").lower()       # auto, cuda or cpu
NAMES = text("NAMES")                         # names and words Whisper should know
EXTRA_WORDS = [w.strip() for w in text("REACTION_WORDS").split(",") if w.strip()]
CANDIDATES = number("CANDIDATES", 40)
AI_COMMAND = text("AI_COMMAND")
ABOUT = text("ABOUT")
TAGS = [t.strip() for t in text("TAGS", "TikTok / Shorts, YouTube video, Compilation").split(",") if t.strip()]
WATCH = path("WATCH")
SETTLE_MINUTES = number("SETTLE_MINUTES", 10.0)
CAM_CROP = crop("CAM_CROP")
GAME_CROP = crop("GAME_CROP")
FONT = path("FONT", PACKAGE / "fonts" / "BigShouldersDisplay-Black.ttf")
CENSOR = flag("CENSOR")
END_CARD = path("END_CARD")
END_CARD_SECONDS = number("END_CARD_SECONDS", 3.0)
