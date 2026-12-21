"""Cut the clips voted yes out of the full-quality recording: 9:16 with captions and a title, or as recorded (--wide)."""
import re
import tempfile
from pathlib import Path

from . import media, server, settings

W, H = 1080, 1920
CAM_H = 760                  # height of the camera panel when CLIPFINDER_CAM_CROP is set
GRID = 30                    # cuts land on 1/30 s, a whole number of frames at 30 and 60 fps
SNAP = 0.15                  # how far a dragged cut may move to find a quiet instant
MAX_WORDS, MAX_SPAN = 3, 1.2           # words and seconds per caption
SWEARS = re.compile(r"(?i)(f)uck|(s)hit|\b(c)unt|(b)itch")


def segments(clip, vote, words, db, step):
    """The kept [start, end] stretches in recording time. A cut made by clicking words has its edges put at the quietest
    moment between the words; a cut dragged on the timeline moves at most SNAP."""
    s, e = max(0.0, clip["start"] + vote.get("din", 0)), clip["end"] + vote.get("dout", 0)

    def quietest(a, b):
        if b - a < step:
            return (a + b) / 2 if b > a else a
        mid = (a + b) / 2
        level = lambda i: db[i] if 0 <= i < len(db) else -100
        times = range(int(a / step) + 1, int(b / step) + 1)
        return min(times, key=lambda i: (level(i), abs(i * step - mid)), default=mid / step) * step

    kept, at = [], s
    for cs, ce in sorted(vote.get("cuts", [])):
        if ce <= at or cs >= e:
            continue
        by_words = any(abs(w["start"] - cs) < 0.011 for w in words) and any(abs(w["end"] - ce) < 0.011 for w in words)
        if by_words:
            before = max([w["end"] for w in words if w["end"] <= cs + 0.01] + [at])
            after = min([w["start"] for w in words if w["start"] >= ce - 0.01] + [e])
            a, b = quietest(max(before, at), cs), quietest(ce, after)
        else:
            a, b = quietest(max(cs - SNAP, at), cs + SNAP), quietest(ce - SNAP, min(ce + SNAP, e))
        if a - at >= 0.2:
            kept.append([at, a])
        at = max(at, b)
    if e - at >= 0.2:
        kept.append([at, e])
    return [[round(a * GRID) / GRID, round(b * GRID) / GRID] for a, b in kept]


def caption_words(words, edits, segs):
    """The words with the corrections typed on the review page (an empty one hides the word)."""
    out = []
    for w in words:
        if w["end"] < segs[0][0] - 1 or w["start"] > segs[-1][1] + 1:
            continue
        new = edits.get(f"{w['start']:.2f}")
        texts = [w["text"]] if new is None else new.split()
        each = (w["end"] - w["start"]) / max(1, len(texts))
        out += [{"text": t, "start": w["start"] + k * each, "end": w["start"] + (k + 1) * each} for k, t in enumerate(texts)]
    if settings.CENSOR:
        for w in out:
            w["text"] = SWEARS.sub(lambda m: next(g for g in m.groups() if g) + "***", w["text"])
    return out


def captions(words, segs, font, from_bottom):
    """The captions as an .ass subtitle file: a few capitals at a time, on the cut timeline."""
    ws, shift = [], 0.0
    for a, b in segs:
        part = [{**w, "start": max(w["start"], a) - a + shift, "end": min(w["end"], b) - a + shift}
                for w in words if w["end"] > a + 0.05 and w["start"] < b - 0.05]
        if part:
            part[0]["new"] = True              # a caption never runs across a cut
        ws += part
        shift += b - a
    chunks, cur = [], []
    for w in ws:
        if cur and (w.get("new") or len(cur) >= MAX_WORDS or w["end"] - cur[0]["start"] > MAX_SPAN):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.?!,]$", w["text"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    clock = lambda t: f"{int(t // 3600)}:{int(t % 3600 // 60):02}:{t % 60:05.2f}"
    lines = []
    for i, ch in enumerate(chunks):
        end = min(ch[-1]["end"] + 0.3, shift, chunks[i + 1][0]["start"] if i + 1 < len(chunks) else shift)
        text = " ".join(w["text"] for w in ch).upper().replace("\\", "/").replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 0,{clock(ch[0]['start'])},{clock(end)},Cap,,0,0,0,,{text}")
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},112,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,8,3,2,150,150,{from_bottom},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(lines) + "\n"


def title_card(text, out):
    """The title as a rounded dark card; *starred* words are orange. Returns its height."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(settings.FONT), 72)
    words = []
    for part in re.split(r"(\*[^*]+\*)", text.strip()):
        starred = len(part) > 2 and part[0] == part[-1] == "*"
        words += [(w, starred) for w in (part[1:-1] if starred else part).split()]
    space = font.getlength(" ")
    width = lambda line: sum(font.getlength(w) for w, _ in line) + space * (len(line) - 1)

    def wrap(limit):
        lines = [[]]
        for w in words:
            if lines[-1] and width(lines[-1] + [w]) > limit:
                lines.append([])
            lines[-1].append(w)
        return lines

    limit = 860
    while limit > 200 and len(wrap(limit - 10)) == len(wrap(860)):       # even lines, no lone word on the last one
        limit -= 10
    lines = wrap(limit)
    ascent, descent = font.getmetrics()
    line_h, pad_x, pad_y, border = round((ascent + descent) * 1.06), 34, 20, 4
    w, h = round(max(map(width, lines))) + 2 * (pad_x + border), line_h * len(lines) + 2 * (pad_y + border)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 28, fill="#FF6A1F")
    d.rounded_rectangle([border, border, w - border - 1, h - border - 1], 25, fill="#0E0E0E")
    for n, line in enumerate(lines):
        x = (w - width(line)) / 2
        for word, starred in line:
            d.text((x, border + pad_y + n * line_h), word, font=font, fill="#FF6A1F" if starred else "#F4F1EC")
            x += font.getlength(word) + space
    img.save(out)
    return h


def font_name():
    from PIL import ImageFont
    family, style = ImageFont.truetype(str(settings.FONT), 20).getname()
    return family if style in ("Regular", "", None) or family.endswith(style) else f"{family} {style}"


def free_name(folder, stem):
    """A name nothing has yet: an earlier export is never overwritten."""
    out, n = folder / f"{stem}.mp4", 2
    while out.exists():
        out, n = folder / f"{stem} ({n}).mp4", n + 1
    return out


def render(info, segs, words, vote, out, wide):
    start, end = segs[0][0], segs[-1][1]
    length = sum(b - a for a, b in segs)
    fps = 60 if info["fps"] > 40 else 30
    mix = media.track(settings.MIX_TRACK, info["audio_tracks"])
    keep = "+".join(f"gte(t\\,{a - start - 0.004:.3f})*lt(t\\,{b - start - 0.004:.3f})" for a, b in segs)
    n = len(segs)
    graph = [f"[0:v:0]fps={fps},select='{keep}',setpts=N/({fps}*TB)[cut]",
             f"[0:a:{mix}]aresample=48000,asplit={n}" + "".join(f"[i{k}]" for k in range(n)),
             *[f"[i{k}]atrim=start={a - start:.4f}:end={b - start:.4f},asetpts=PTS-STARTPTS[o{k}]" for k, (a, b) in enumerate(segs)],
             "".join(f"[o{k}]" for k in range(n)) + f"concat=n={n}:v=0:a=1,aformat=channel_layouts=stereo[a]"]
    inputs = ["-ss", f"{start:.3f}", "-t", f"{end - start + 0.1:.3f}", "-i", info["recording"]]
    picture, sound, extra = "cut", "a", 1

    with tempfile.TemporaryDirectory(prefix="clipfinder_") as tmp:
        tmp = Path(tmp)
        if not wide:
            fill = lambda w, h: f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
            cut_out = lambda c: "crop={2}:{3}:{0}:{1},".format(*c) if c else ""
            if settings.CAM_CROP:
                graph += ["[cut]split[c][g]", f"[c]{cut_out(settings.CAM_CROP)}{fill(W, CAM_H)}[cam]",
                          f"[g]{cut_out(settings.GAME_CROP)}{fill(W, H - CAM_H)}[game]", "[cam][game]vstack[base]"]
            else:                              # no camera area given: the whole picture over a blurred copy of itself
                graph += [f"[cut]{cut_out(settings.GAME_CROP)}split[b][f]", f"[b]{fill(270, 480)},boxblur=10:2,scale={W}:{H},setsar=1[back]",
                          f"[f]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[front]", "[back][front]overlay=(W-w)/2:(H-h)/2[base]"]
            picture = "base"
            hook = vote.get("hook", "").strip()
            if hook:
                height = title_card(hook, tmp / "title.png")
                y = CAM_H - height // 2 if settings.CAM_CROP else 300
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{length:.3f}", "-i", str(tmp / "title.png")]
                graph.append(f"[{picture}][{extra}:v]overlay=(W-w)/2:{y}[titled]")
                picture, extra = "titled", extra + 1
            if words:
                (tmp / settings.FONT.name).write_bytes(settings.FONT.read_bytes())
                (tmp / "captions.ass").write_text(captions(words, segs, font_name(), 560 if settings.CAM_CROP else 440), encoding="utf-8")
                graph.append(f"[{picture}]ass=captions.ass:fontsdir=.[captioned]")
                picture = "captioned"
            if settings.END_CARD:
                secs = settings.END_CARD_SECONDS
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{secs}", "-i", str(settings.END_CARD)]
                graph += [f"[{picture}]fps={fps},format=yuv420p,setsar=1[v1]", f"[{extra}:v]{fill(W, H)},fps={fps},format=yuv420p[v2]",
                          f"anullsrc=r=48000:cl=stereo,atrim=duration={secs}[a2]", f"[v1][{sound}][v2][a2]concat=n=2:v=1:a=1[v][sound]"]
                picture, sound = "v", "sound"
        graph.append(f"[{picture}]format=yuv420p[out]")
        part = out.with_name(out.stem + ".part.mp4")
        try:
            media.ffmpeg(*inputs, "-filter_complex", ";".join(graph), "-map", "[out]", "-map", f"[{sound}]", "-r", fps,
                         *media.final_encoder(), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", part, cwd=tmp)
            part.replace(out)
        finally:
            part.unlink(missing_ok=True)


def export(name, only=(), tag=None, wide=False, no_captions=False):
    folder = settings.DATA / name
    if folder not in server.recordings():
        raise SystemExit(f"No recording called {name}. There are: {', '.join(f.name for f in server.recordings()) or 'none yet'}")
    info, votes = media.read_json(folder / "info.json"), server.votes_of(folder)
    if not Path(info["recording"]).is_file():
        raise SystemExit(f"The recording has moved: {info['recording']}\nPut it back, or change the path in {folder / 'info.json'}")
    clips = [c for c in media.read_json(folder / "clips.json")
             if (c["id"] in only if only else votes.get(c["id"], {}).get("vote") == "yes")
             and (not tag or tag in votes.get(c["id"], {}).get("tags", []))]
    if not clips:
        raise SystemExit("Nothing to export: vote Yes on some clips first (or name them with --only).")
    words = [w for s in media.read_json(folder / "transcript.json")["segments"] for w in s["words"]]
    levels = media.read_json(folder / "levels.json")
    target = settings.EXPORTS / name
    target.mkdir(parents=True, exist_ok=True)
    made = []
    for c in clips:
        v = votes.get(c["id"], {})
        segs = segments(c, v, words, levels["mic"], levels["step"])
        if not segs:
            print(f"{c['id']}: everything is cut out, skipped")
            continue
        label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", v.get("hook", "").replace("*", "") or c.get("title", "")).strip(" .")[:60].strip(" .")
        out = free_name(target, f"{c['id']} {label}".strip() + (" wide" if wide else ""))
        ws = [] if wide or no_captions else caption_words(words, v.get("captions", {}), segs)
        print(f"{c['id']}: {sum(b - a for a, b in segs):.1f} s...", flush=True)
        render(info, segs, ws, v, out, wide)
        print(f"  {out}", flush=True)
        made.append(out)
    return made
