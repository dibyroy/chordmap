import json
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

from studio import audio, music
from studio.evaluate import compare, progression
from studio.schema import Analysis


def test_controls_and_short_changes():
    signal, truth = progression()
    events, _ = music.detect(signal)
    assert [e["symbol"] for e in events] == [s for _, s in truth]
    assert compare(events, truth, len(signal) / audio.SR)["exact"] > 0.94
    assert all(a["end"] == b["start"] for a, b in zip(events, events[1:]))


def test_silence():
    events, profile = music.detect(np.zeros(audio.SR))
    assert len(events) == 1 and events[0]["symbol"] == "N.C."
    assert music.key(profile.mean(0)) is None


def test_probe_and_decode(tmp_path):
    file = tmp_path / "count.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=0.5",
            "-af",
            "adelay=1000",
            "-metadata",
            "title=धुन",
            str(file),
        ],
        check=True,
    )
    assert audio.probe(file)[0] == "धुन"
    mix = audio.decode(file)
    assert len(mix) == round(1.5 * audio.SR)
    assert abs(mix[:42000]).max() < 0.001
    assert abs(mix[45000:]).max() > 0.01
    file.write_bytes(b"no")
    with pytest.raises(ValueError):
        audio.probe(file)


def test_library(tmp_path, monkeypatch):
    monkeypatch.setenv("CHORDMAP_DATA", str(tmp_path))
    from api import main

    with TestClient(main.app) as c:
        assert {"hi", "bn", "ta", "te", "ur"}.issubset(c.get("/api/languages").json())
        items = c.get("/api/songs").json()
        assert len(items) == 3
        route = "/api/songs/" + items[0]["id"]
        assert items[0]["lyric_mode"] == "auto"
        assert c.post(route + "/retry?mode=bogus").status_code == 422
        original = c.get(route).json()["analysis"]
        score = Analysis.model_validate(original)
        assert score.words and score.chords and score.beats
        assert items[0]["peaks"] == [
            max(score.waveform[i : i + 10]) for i in range(0, len(score.waveform), 10)
        ]
        assert "analysis" not in items[0]
        score.words[0].text = "नमस्ते"
        response = c.patch(
            route, json={"score": score.model_dump(), "title": "New title"}
        )
        assert response.json()["analysis"]["words"][0]["text"] == "namaste"
        # Displaying a saved sheet does not migrate the user's stored text.
        assert json.loads(main.get(items[0]["id"])["edits"])["words"][0]["text"] == "नमस्ते"
        file = tmp_path / items[0]["id"] / "audio.mp3"
        assert (
            c.post(
                "/api/songs?mode=hi", files={"file": ("test.mp3", file.read_bytes())}
            ).status_code
            == 409
        )
        assert c.get(route).json()["analysis"]["words"][0]["text"] == "namaste"
        assert c.patch(route, json={"restore": True}).json()["analysis"] == original
        assert (
            c.get(route + "/audio", headers={"Range": "bytes=0-255"}).status_code == 206
        )
        assert (
            c.post("/api/songs", files={"file": ("bad.mp3", b"garbage")}).status_code
            == 422
        )
        assert c.delete(route).status_code == 200
        assert not (tmp_path / items[0]["id"]).exists()
        assert c.get(route).status_code == 404


def test_regional_and_repeated_lines():
    words = [
        dict(text=w, start=t + i * 0.4, end=t + i * 0.4 + 0.35)
        for t in (4, 12)
        for i, w in enumerate("एक दो तीन चार पाँच".split())
    ]
    result = music.structure(np.ones((420, 12)), words, 19, [], None)
    assert result["sections"][0]["name"] == "Intro"
    assert any("repeat" in item["name"] for item in result["sections"])
    assert words[0]["line"] and words[5]["line"]


def test_moving_bass_over_a_sustained_triad():
    def play(bass, duration):
        t = np.arange(round(duration * audio.SR)) / audio.SR
        return sum(
            np.sin(440 * 2 ** ((note - 69) / 12) * 2 * np.pi * t)
            for note in (bass, 50, 54, 57)
        )

    sustained = np.concatenate([play(n, 2) for n in [38, 42, 45, 38]])
    events, _ = music.detect(sustained)
    assert [c["symbol"] for c in events] == ["D", "D/F#", "D/A", "D"]
    assert [c["start"] for c in events] == pytest.approx([0, 2, 4, 6], abs=0.08)
    passing = np.concatenate([play(38, 2), play(42, 0.25), play(38, 2)])
    assert [c["symbol"] for c in music.detect(passing)[0]] == ["D"]


def test_power_chord_is_not_forced_to_major():
    t = np.arange(audio.SR * 2) / audio.SR
    mix = sum(np.sin(440 * 2 ** ((n - 69) / 12) * 2 * np.pi * t) for n in [40, 47, 52])
    chords, _ = music.detect(mix)
    assert [c["symbol"] for c in chords] == ["E5"]
