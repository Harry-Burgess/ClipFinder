"""Every test runs on default settings and temporary folders, whatever is in your .env."""
import os
import re
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Settings are read on import, so this has to happen first. An empty variable beats .env and means "use the default".
_source = (ROOT / "clipfinder" / "settings.py").read_text(encoding="utf-8")
for _name in re.findall(r'\b(?:text|number|flag|path|crop)\("([A-Z_]+)"', _source):
    if _name != "FFMPEG":
        os.environ["CLIPFINDER_" + _name] = ""
_scratch = tempfile.TemporaryDirectory(prefix="clipfinder_tests_", ignore_cleanup_errors=True)
os.environ["CLIPFINDER_DATA"] = str(Path(_scratch.name) / "data")

from clipfinder import server, settings  # noqa: E402


@pytest.fixture
def address():
    """The real server on a free port."""
    s = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address
    s.shutdown()
    s.server_close()


@pytest.fixture
def request_(address):
    """request_(method, path, body, **headers) -> (status, headers, body)"""
    import http.client

    def send(method, path, body=None, **headers):
        c = http.client.HTTPConnection(*address, timeout=10)
        try:
            c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()
    return send
