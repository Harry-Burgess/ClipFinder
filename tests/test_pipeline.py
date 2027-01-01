import json
import sys

import pytest

from clipfinder import ai, media, pipeline, settings

SEGMENTS = [{"start": 100.0, "end": 101.0, "text": "no way", "words": [{"text": "no", "start": 100.0, "end": 100.5},
                                                                   {"text": "way", "start": 100.5, "end": 101.0}]}]


@pytest.fixture
def folder(tmp_path):
    media.write_json(tmp_path / "transcript.json", {"segments": SEGMENTS})
    media.write_json(tmp_path / "levels.json", {"step": 0.1, "mic": [-30.0] * 3000, "mix": []})
    return tmp_path


def chosen(folder):
    return [c["id"] for c in media.read_json(folder / "clips.json")]


def test_parse_finds_the_list_and_drops_bad_picks():
    answer = 'Here you go:\n[{"start": 5, "end": 20, "title": "a"}, {"start": 9}, {"start": 30, "end": 30.2}, {"start": 90, "end": 500}]\nEnjoy!'
    assert [(p["start"], p["end"]) for p in ai.parse(answer, 100)] == [(5, 20), (90, 100)]


@pytest.mark.parametrize("answer", ["", "no clips today", "] backwards ["])
def test_parse_without_a_list(answer):
    with pytest.raises(RuntimeError, match="no list"):
        ai.parse(answer, 100)


def test_ask_runs_the_command_with_the_prompt(monkeypatch):
    monkeypatch.setattr(settings, "AI_COMMAND", f'"{sys.executable}" -c "print(input()[::-1])"')
    assert ai.ask("abc").strip() == "cba"


def test_ask_reports_a_missing_command(monkeypatch):
    monkeypatch.setattr(settings, "AI_COMMAND", "surely-not-a-real-command")
    with pytest.raises(RuntimeError, match="wasn't found"):
        ai.ask("hi")


def test_without_an_ai_the_measured_moments_are_used(folder):
    pipeline.choose(folder, 300)
    assert chosen(folder) == ["C1"]


@pytest.mark.parametrize("pick, expected", [((95, 110), ["A1"]), ((200, 220), ["A1", "C1"])])
def test_ai_picks_come_first_and_replace_what_they_cover(folder, monkeypatch, pick, expected):
    monkeypatch.setattr(settings, "AI_COMMAND", "some-ai")
    monkeypatch.setattr(ai, "ask", lambda prompt: json.dumps([{"start": pick[0], "end": pick[1]}]))
    pipeline.choose(folder, 300)
    assert chosen(folder) == expected


def test_if_the_ai_fails_the_measured_moments_are_used(folder, monkeypatch):
    monkeypatch.setattr(settings, "AI_COMMAND", "some-ai")
    monkeypatch.setattr(ai, "ask", lambda prompt: "sorry")
    pipeline.choose(folder, 300)
    assert chosen(folder) == ["C1"]


def test_choosing_again_keeps_the_old_votes(folder):
    pipeline.choose(folder, 300)
    media.write_json(folder / "votes.json", {"votes": {"C1": {"vote": "yes"}}})
    pipeline.choose(folder, 300)
    (kept,) = folder.glob("votes.before-*.json")
    assert media.read_json(kept)["votes"]["C1"]["vote"] == "yes"
    assert not (folder / "votes.json").exists()


def test_two_recordings_with_one_name_get_a_folder_each(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA", tmp_path)
    first, second = tmp_path / "a" / "My stream.mp4", tmp_path / "b" / "My stream.mp4"
    folder = pipeline.folder_for(first)
    folder.mkdir()
    media.write_json(folder / "info.json", {"recording": str(first)})
    assert folder.name == "My-stream"
    assert pipeline.folder_for(first) == folder
    assert pipeline.folder_for(second).name == "My-stream-2"


def test_a_missing_audio_track_falls_back_to_the_first():
    assert [media.track(2, 3), media.track(5, 2), media.track(0, 2)] == [1, 0, 0]
