import numpy as np

from clipfinder import candidates


def segment(start, text, each=0.4):
    words = [{"text": t, "start": start + k * each, "end": start + (k + 1) * each} for k, t in enumerate(text.split())]
    return {"start": start, "end": words[-1]["end"], "text": text, "words": words}


def quiet(seconds):
    return np.full(seconds * 10, -30.0)


def test_shouting_is_found():
    db = quiet(300)
    db[1500:1520] = -5
    (c,) = candidates.find([], db, 300, 40)
    assert c["start"] < 150 < c["end"]
    assert c["signals"] == ["shouting (+25 dB over normal)"]


def test_reactions_and_laughter_are_found():
    (c,) = candidates.find([segment(100, "oh my god no way"), segment(103, "hahaha")], quiet(300), 300, 40)
    assert {"reaction words", "laughter"} <= set(c["signals"])
    assert "oh my god" in c["said"]


def test_reaction_words_only_count_as_whole_words():
    assert not any("reaction words" in c["signals"] for c in candidates.find([segment(100, "brother wholly")], quiet(300), 300, 40))


def test_your_own_reaction_words(monkeypatch):
    monkeypatch.setattr(candidates.settings, "EXTRA_WORDS", ["crikey"])
    (c,) = candidates.find([segment(100, "crikey")], quiet(300), 300, 40)
    assert "reaction words" in c["signals"]


def test_strongest_moments_win_and_come_out_in_time_order():
    db = quiet(1000)
    for at, loud in ((800, 0), (500, -20), (200, -5)):
        db[at * 10:at * 10 + 20] = loud
    got = candidates.find([], db, 1000, 2)
    assert [c["id"] for c in got] == ["C1", "C2"]
    assert got[0]["start"] < 200 < got[0]["end"] and got[1]["start"] < 800 < got[1]["end"]


def test_moments_close_together_are_one_candidate():
    db = quiet(300)
    db[1000:1010] = db[1200:1210] = -5
    assert len(candidates.find([], db, 300, 40)) == 1


def test_a_clip_starts_and_ends_on_whole_sentences():
    db = quiet(300)
    db[1500:1520] = -5
    (c,) = candidates.find([segment(122, "the start of it"), segment(160, "and the end")], db, 300, 1)
    assert c["start"] == 122
    assert c["end"] == round(160 + 3 * 0.4, 2)


def test_nothing_happening_gives_nothing():
    assert candidates.find([], quiet(60), 60, 40) == []
    assert candidates.find([], np.zeros(0), 0.5, 40) == []


def test_clips_stay_inside_the_recording():
    db = quiet(60)
    db[:10] = db[-10:] = 0
    got = candidates.find([], db, 60, 40)
    assert got and all(0 <= c["start"] < c["end"] <= 60 for c in got)
