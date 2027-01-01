import shutil

import pytest

from clipfinder import export, media, settings

WORDS = [{"text": t, "start": s, "end": e} for t, s, e in
         [("one", 10.0, 10.5), ("two", 11.0, 11.5), ("three", 12.0, 12.5), ("four.", 13.0, 13.5)]]
CLIP = {"id": "C1", "start": 10.0, "end": 14.0}
FLAT = [-30.0] * 300


def cut(**vote):
    return export.segments(CLIP, vote, WORDS, FLAT, 0.1)


def near(segs):
    return [[pytest.approx(x, abs=0.04) for x in s] for s in segs]


def test_no_cuts():
    assert cut() == [[10, 14]]


def test_moved_start_and_end():
    assert cut(din=-2, dout=1) == [[8, 15]]
    assert cut(din=-50)[0][0] == 0


def test_a_cut_word_is_gone_and_its_neighbours_are_whole():
    (_, a), (b, _) = cut(cuts=[[11.0, 11.5]])
    assert 10.5 <= a <= 11.0 and 11.5 <= b <= 12.0


def test_a_cut_lands_on_the_quietest_moment():
    db = list(FLAT)
    db[107] = -60
    (_, a), _ = export.segments(CLIP, {"cuts": [[11.0, 11.5]]}, WORDS, db, 0.1)
    assert a == pytest.approx(10.7, abs=0.02)


def test_a_dragged_cut_moves_only_a_little():
    (_, a), (b, _) = cut(cuts=[[11.2, 12.8]])
    assert abs(a - 11.2) <= export.SNAP + 0.02 and abs(b - 12.8) <= export.SNAP + 0.02


def test_overlapping_cuts_and_cuts_outside_the_clip():
    segs = cut(cuts=[[11.2, 12.2], [12.0, 12.8], [50, 60], [1, 2]])
    assert len(segs) == 2


def test_everything_cut():
    assert cut(cuts=[[9, 15]]) == []


def test_cuts_land_on_whole_frames():
    for s in cut(cuts=[[11.03, 11.77]]):
        assert all(abs(x * 30 - round(x * 30)) < 1e-6 for x in s)


def test_corrected_and_hidden_caption_words():
    got = export.caption_words(WORDS, {"10.00": "won it", "11.00": ""}, [[10, 14]])
    assert [w["text"] for w in got] == ["won", "it", "three", "four."]
    assert (got[0]["start"], got[1]["start"], got[1]["end"]) == (10.0, 10.25, 10.5)


def test_censoring(monkeypatch):
    words = [{"text": "Fucking", "start": 1, "end": 2}]
    assert export.caption_words(words, {}, [[0, 3]])[0]["text"] == "Fucking"
    monkeypatch.setattr(settings, "CENSOR", True)
    assert export.caption_words(words, {}, [[0, 3]])[0]["text"] == "F***ing"


def dialogue(text):
    return [line.split(",", 9) for line in text.splitlines() if line.startswith("Dialogue")]


def test_captions_follow_the_cuts():
    got = dialogue(export.captions(WORDS, [[10, 10.8], [12, 14]], "Font", 440))
    assert [d[9] for d in got] == ["ONE", "THREE", "FOUR."]
    assert got[1][1] == "0:00:00.80"                     # "three" starts where the second piece does


def test_captions_are_short_and_never_overlap():
    words = [{"text": "w", "start": k * 0.3, "end": k * 0.3 + 0.3} for k in range(20)]
    got = dialogue(export.captions(words, [[0, 6]], "Font", 440))
    assert all(len(d[9].split()) <= export.MAX_WORDS for d in got)
    assert all(a[2] <= b[1] for a, b in zip(got, got[1:]))


def test_caption_text_cannot_hold_subtitle_codes():
    (line,) = dialogue(export.captions([{"text": "{\\b1}hi", "start": 0, "end": 1}], [[0, 1]], "Font", 440))
    assert line[9] == "(/B1)HI"


def test_exports_are_never_overwritten(tmp_path):
    (tmp_path / "C1.mp4").touch()
    (tmp_path / "C1 (2).mp4").touch()
    assert export.free_name(tmp_path, "C1").name == "C1 (3).mp4"


@pytest.mark.skipif(not (shutil.which("ffmpeg") or settings.path("FFMPEG")), reason="needs ffmpeg")
@pytest.mark.parametrize("wide, size", [(False, (1080, 1920)), (True, (320, 180))])
def test_a_real_export(tmp_path, monkeypatch, wide, size):
    """A made-up recording all the way to a finished video."""
    monkeypatch.setattr(settings, "DATA", tmp_path / "clips")
    monkeypatch.setattr(settings, "EXPORTS", tmp_path / "exports")
    recording, folder = tmp_path / "rec.mp4", tmp_path / "clips" / "rec"
    media.ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=6", "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", recording)
    folder.mkdir(parents=True)
    words = [{"text": "hello", "start": 1.0, "end": 1.5}, {"text": "there", "start": 4.0, "end": 4.5}]
    for name, data in {"info": {"title": "rec", "recording": str(recording), **media.probe(recording)},
                       "clips": [{"id": "C1", "start": 1.0, "end": 5.0, "title": "a"}, {"id": "C2", "start": 0, "end": 2, "title": "b"}],
                       "transcript": {"segments": [{"start": 1, "end": 4.5, "text": "hello there", "words": words}]},
                       "levels": {"step": 0.1, "mic": media.levels(recording, 0).tolist(), "mix": []},
                       "votes": {"votes": {"C1": {"vote": "yes", "hook": "A *big* title", "cuts": [[2, 3.5]]}, "C2": {"vote": "no"}}}}.items():
        media.write_json(folder / f"{name}.json", data)

    (made,) = export.export("rec", wide=wide)
    got = media.probe(made)
    assert made.name.startswith("C1 A big title")
    assert (got["width"], got["height"]) == size
    assert got["seconds"] == pytest.approx(2.5, abs=0.35)
    assert not list(made.parent.glob("*.part.mp4"))
