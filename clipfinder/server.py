"""The review pages, on this computer only.

Only the pages, previews and votes are served, never other files (so not .env, for example). Requests must be addressed
to localhost, which stops other websites open in the browser from reaching it.
"""
import html
import json
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import media, settings

WORD_PAD = 30               # seconds of words and loudness either side of a clip, for moving its start and end
SAVING = threading.Lock()


def recordings():
    """Every finished recording's folder, in name order (oldest first for date-named recordings)."""
    return [p.parent for p in sorted(settings.DATA.glob("*/clips.json")) if (p.parent / "info.json").exists()]


def votes_of(folder):
    return media.read_json(folder / "votes.json", {}).get("votes", {})


def page_clips(folder):
    clips = media.read_json(folder / "clips.json")
    words = [w for s in media.read_json(folder / "transcript.json")["segments"] for w in s["words"]]
    levels, votes = media.read_json(folder / "levels.json"), votes_of(folder)
    step, mix = levels["step"], levels["mix"]
    for c in clips:
        v = votes.get(c["id"], {})
        lo = max(0.0, min(c["start"], c["start"] + v.get("din", 0)) - WORD_PAD)
        hi = max(c["end"], c["end"] + v.get("dout", 0)) + WORD_PAD
        c["words"] = [[w["text"], round(w["start"], 2), round(w["end"], 2)] for w in words if lo < w["start"] < hi]
        first = int(lo / step)
        c["mix"] = {"t0": first * step, "step": step, "db": [round(x) for x in mix[first:int(hi / step) + 1]]}
    return clips


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def local(self):
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        if host in ("localhost", "127.0.0.1"):
            return True
        self.send_error(403)
        return False

    def reply(self, body, kind="application/json"):
        body = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def folder(self, name):
        folder = settings.DATA / name
        return folder if re.fullmatch(r"[\w-]+", name) and (folder / "clips.json").is_file() else None

    def do_GET(self):
        if not self.local():
            return
        path = urlparse(self.path).path
        if path == "/":
            return self.index()
        if path == "/api/recordings":
            return self.reply([{"name": f.name, "title": media.read_json(f / "info.json")["title"]} for f in recordings()])
        if path == "/api/tags":
            return self.reply(media.read_json(settings.DATA / "_tags.json", settings.TAGS))
        m = re.fullmatch(r"/clips/([\w-]+)/(review\.html|preview\.mp4|votes\.json)", path)
        folder = m and self.folder(m.group(1))
        if not folder:
            return self.send_error(404)
        if m.group(2) == "review.html":
            page = (settings.PACKAGE / "review.html").read_text(encoding="utf-8")
            title = html.escape(media.read_json(folder / "info.json")["title"])
            data = json.dumps(page_clips(folder)).replace("<", "\\u003c")
            return self.reply(page.replace("{{TITLE}}", title).replace("{{DATA}}", data), "text/html")
        if m.group(2) == "votes.json":
            return self.reply(media.read_json(folder / "votes.json", {}))
        self.video(folder / "preview.mp4")

    def video(self, path):
        size = path.stat().st_size
        asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(asked.group(1)) if asked else 0
        end = min(int(asked.group(2)), size - 1) if asked and asked.group(2) else size - 1
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if asked:
            end = min(end, start + 4 * 1024 * 1024 - 1)          # in pieces, so jumping about doesn't read it all
        self.send_response(206 if asked else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if asked:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                if asked:
                    self.wfile.write(f.read(end - start + 1))
                else:
                    shutil.copyfileobj(f, self.wfile)
        except ConnectionError:
            self.close_connection = True

    def do_POST(self):
        if not self.local():
            return
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if not self.headers.get("Content-Type", "").startswith("application/json") or length > 5_000_000:
            self.close_connection = True
            return self.send_error(400)
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError:
            return self.send_error(400, "bad json")
        if url.path == "/api/votes":
            folder = self.folder(parse_qs(url.query).get("set", [""])[0])
            if not folder:
                return self.send_error(404)
            if not isinstance(data, dict) or not isinstance(data.get("votes"), dict):
                return self.send_error(400, "bad votes")
            with SAVING:
                media.write_json(folder / "votes.json", data)
            return self.reply({"ok": True})
        if url.path == "/api/tags":
            if not isinstance(data, list) or len(data) > 200 or not all(isinstance(t, str) and 0 < len(t) < 60 for t in data):
                return self.send_error(400, "bad tags")
            with SAVING:
                media.write_json(settings.DATA / "_tags.json", data)
            return self.reply({"ok": True})
        self.send_error(404)

    def index(self):
        rows = []
        for f in reversed(recordings()):
            votes, clips = votes_of(f), media.read_json(f / "clips.json")
            count = lambda k: sum(votes.get(c["id"], {}).get("vote") == k for c in clips)
            left = sum(not votes.get(c["id"], {}).get("vote") for c in clips)
            rows.append(f'<a href="/clips/{f.name}/review.html"><b>{html.escape(media.read_json(f / "info.json")["title"])}</b>'
                        f'<span>{len(clips)} clips · {count("yes")} yes · {left} left</span></a>')
        empty = "<p>No recordings yet. Add one with <code>python -m clipfinder add &lt;recording&gt;</code></p>"
        self.reply(f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Clip Finder</title><style>
:root {{ color-scheme:light dark; }} body {{ font:14px/1.5 "Segoe UI",system-ui,sans-serif; max-width:720px; margin:48px auto; padding:0 16px;
background:light-dark(#e9ebee,#111214); color:light-dark(#18191c,#e4e4e7); }} h1 {{ font-size:18px; }}
a {{ display:flex; justify-content:space-between; gap:12px; padding:10px 12px; margin:6px 0; text-decoration:none; color:inherit;
background:light-dark(#f5f6f8,#18191c); border:1px solid light-dark(#d6d9de,#27292e); border-radius:4px; }}
a:hover {{ border-color:#ff8a2a; }} span {{ opacity:.65; white-space:nowrap; }}</style>
<h1>Clip Finder</h1>{"".join(rows) or empty}</html>""", "text/html")


def serve():
    settings.DATA.mkdir(parents=True, exist_ok=True)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", settings.PORT), Handler)
    except OSError as e:
        raise SystemExit(f"Can't use port {settings.PORT} ({e}). Is it already running? CLIPFINDER_PORT picks another.")
    print(f"Clip Finder is on http://localhost:{settings.PORT}/ (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
