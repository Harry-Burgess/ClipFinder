import json

import pytest

from clipfinder import media, settings

JSON = {"Content_Type": "application/json"}
VIDEO = bytes(range(256)) * 4


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA", tmp_path)
    f = tmp_path / "rec"
    f.mkdir()
    media.write_json(f / "info.json", {"title": "</script><script>alert(1)</script>", "recording": "rec.mp4"})
    media.write_json(f / "clips.json", [{"id": "C1", "start": 50.0, "end": 60.0, "title": "t", "signals": [], "said": ""}])
    words = [{"text": t, "start": s, "end": s + 1} for t, s in (("far", 5.0), ("near", 30.0), ("in", 55.0))]
    media.write_json(f / "transcript.json", {"segments": [{"words": words}]})
    media.write_json(f / "levels.json", {"step": 0.1, "mic": [], "mix": [-30.0] * 1000})
    (f / "preview.mp4").write_bytes(VIDEO)
    return f


def test_the_review_page_has_the_words_around_each_clip(folder):
    from clipfinder import server
    (c,) = server.page_clips(folder)
    assert [w[0] for w in c["words"]] == ["near", "in"]


def test_a_title_cannot_break_out_of_the_page(request_, folder):
    for path in ("/", "/clips/rec/review.html"):
        status, _, page = request_("GET", path)
        assert status == 200 and b"<script>alert(1)" not in page


def test_votes_are_saved(request_, folder):
    votes = {"votes": {"C1": {"vote": "yes"}}}
    assert request_("POST", "/api/votes?set=rec", json.dumps(votes), **JSON)[0] == 200
    assert json.loads(request_("GET", "/clips/rec/votes.json")[2]) == votes


@pytest.mark.parametrize("path, body, kind, status", [
    ("/api/votes?set=nope", '{"votes": {}}', "application/json", 404),
    ("/api/votes?set=../rec", '{"votes": {}}', "application/json", 404),
    ("/api/votes?set=rec", '{"votes": []}', "application/json", 400),
    ("/api/votes?set=rec", "{", "application/json", 400),
    ("/api/votes?set=rec", '{"votes": {}}', "text/plain", 400),
    ("/api/tags", '["ok", ""]', "application/json", 400)])
def test_bad_saves_are_refused(request_, folder, path, body, kind, status):
    assert request_("POST", path, body, Content_Type=kind)[0] == status
    assert not (folder / "votes.json").exists()


def test_other_sites_cannot_reach_it(request_, folder):
    assert request_("GET", "/", Host="evil.example")[0] == 403
    assert request_("POST", "/api/votes?set=rec", '{"votes": {}}', Host="evil.example", **JSON)[0] == 403


@pytest.mark.parametrize("path", ["/.env", "/clips/../.env", "/clips/rec/info.json", "/clips/rec/transcript.json"])
def test_other_files_are_not_served(request_, folder, path):
    assert request_("GET", path)[0] == 404


def test_video_ranges(request_, folder):
    path = "/clips/rec/preview.mp4"
    assert request_("GET", path)[2] == VIDEO
    status, headers, part = request_("GET", path, Range="bytes=10-19")
    assert (status, part, headers["Content-Range"]) == (206, VIDEO[10:20], "bytes 10-19/1024")
    assert request_("GET", path, Range="bytes=5000-")[0] == 416
