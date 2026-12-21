"""Clip candidates from what can be measured: shouting, reaction words, laughter and bursts of fast talking."""
import re

import numpy as np

from . import settings

REACTIONS = [r"no way", r"let'?s go+", r"oh my god", r"omg", r"what the", r"wait what", r"holy", r"come on", r"no no", r"oh no",
             r"get in", r"fuck\w*", r"shit\w*", r"bro", r"dude", r"insane", r"crazy", r"unbelievable",
             r"are you (?:kidding|serious)", r"how did", r"i can'?t believe", r"clip (?:it|that)", r"noo+", r"yess+"]
LAUGH = re.compile(r"\b(?:ha(?:ha)+|ah(?:ah)+|he(?:he)+|lol|lmao)\b", re.I)
APART = 45                  # seconds between one candidate's peak and the next


def find(segments, db, seconds, count):
    """segments: the transcript. db: the mic's loudness every 0.1 s. Returns the strongest moments, in time order."""
    words = [w for s in segments for w in s["words"]]
    pattern = re.compile(r"\b(?:" + "|".join(REACTIONS + [re.escape(w) for w in settings.EXTRA_WORDS]) + r")\b", re.I)
    secs = max(1, int(np.ceil(seconds)))
    per_sec = np.full(secs, -100.0)
    for t in range(min(secs, len(db) // 10 + 1)):
        chunk = db[t * 10:(t + 1) * 10]
        if len(chunk):
            per_sec[t] = chunk.max()
    speaking = per_sec[per_sec > -48]
    normal = float(np.median(speaking)) if len(speaking) else -30.0

    loud = np.clip(per_sec - (normal + 6), 0, None)
    react, laugh, rate = np.zeros(secs), np.zeros(secs), np.zeros(secs)
    for w in words:
        rate[min(secs - 1, int(w["start"]))] += 1
    for s in segments:
        t = min(secs - 1, int(s["start"]))
        react[t] += len(pattern.findall(s["text"]))
        laugh[t] += len(LAUGH.findall(s["text"]))
    fast = np.clip((rate - rate.mean()) / (rate.std() + 1e-6), 0, None)
    score = loud / 3 + 2 * np.minimum(react, 3) + 2 * np.minimum(laugh, 2) + 0.4 * fast
    smooth = np.convolve(score, np.ones(8) / 8, mode="full")[4:4 + secs]

    peaks = []
    for t in np.argsort(-smooth):
        if smooth[t] <= 0 or len(peaks) >= count:
            break
        if all(abs(t - p) >= APART for p in peaks):
            peaks.append(int(t))

    out = []
    for n, peak in enumerate(sorted(peaks)):
        want_start, want_end = max(0, peak - 20), min(seconds, peak + 10)
        # Start and end on whole sentences, unless the nearest one is far away.
        start = max([s["start"] for s in segments if want_start - 15 <= s["start"] <= want_start], default=want_start)
        end = min([s["end"] for s in segments if want_end <= s["end"] <= want_end + 15], default=want_end)
        near = slice(max(0, peak - 5), peak + 6)
        why = []
        if loud[near].max() > 0:
            why.append(f"shouting (+{loud[near].max() + 6:.0f} dB over normal)")
        if react[near].any():
            why.append("reaction words")
        if laugh[near].any():
            why.append("laughter")
        if fast[near].max() > 1.5:
            why.append("fast talking")
        said = " ".join(w["text"] for w in words if start <= w["start"] < end)
        near_said = " ".join(w["text"] for w in words if peak - 4 <= w["start"] < peak + 6)
        out.append({"id": f"C{n + 1}", "start": round(float(start), 2), "end": round(float(end), 2),
                    "title": (near_said or said)[:70], "signals": why, "said": said, "score": round(float(smooth[peak]), 2)})
    return out
