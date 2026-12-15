"""Exercise voicing evidence and the local analysis lifecycle without model downloads."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from studio import voicing
from studio.music import VOCAB


@pytest.mark.parametrize("root", range(12))
@pytest.mark.parametrize(
    "quality,third,expected",
    [("sus2", 4, "add9"), ("sus4", 3, "m"), ("sus4", 4, ""), ("sus4", None, "sus4")],
)
def test_suspensions_need_a_sustained_third(root, quality, third, expected):
    frames = 80
    path = np.full(frames, VOCAB.index((root, quality)))
    scores = np.zeros((frames, len(VOCAB) + 1))
    upper = np.zeros((frames, 12))
    upper[:, [root, (root + 7) % 12]] = 0.3
    upper[:, (root + (2 if quality == "sus2" else 5)) % 12] = 0.2
    if third:
        upper[:, (root + third) % 12] = 0.2
    else:
        upper[:5, (root + 4) % 12] = 0.4
    voicing.refine(path, np.full(frames, -1), scores, upper, upper, upper, VOCAB, 0.05)
    assert np.all(path == VOCAB.index((root, expected)))


def test_dont_erase_borrowed_major_or_missing_tonic(monkeypatch):
    minor = VOCAB.index((0, "m"))
    major = VOCAB.index((0, ""))
    keys = np.zeros((4, 24))
    keys[:, 12] = 1
    monkeypatch.setattr(voicing, "key_weights", lambda *args: keys)
    scores = np.zeros((80, len(VOCAB) + 1))
    path = np.repeat([minor, major, minor, major], 20)
    upper = np.zeros((80, 12))
    upper[:, [0, 7]] = 0.4
    upper[20:40, 4] = 0.2
    pedal = np.full(80, -1)
    voicing.refine(path, pedal, scores, upper, upper, upper, VOCAB, 0.05)
    assert np.all(path[20:40] == major)
    assert np.all(path[60:] == minor)
    path[:] = major
    voicing.refine(path, pedal, scores, upper, upper, upper, VOCAB, 0.05)
    assert np.all(path == major)


@pytest.mark.parametrize("root", [0, 2, 7, 11])
@pytest.mark.parametrize("repeats,presence,change", [(1, 1, False), (2, 0, False), (2, 1, True)])
def test_bass_walk_requires_two_other_occurrences_and_audible_bass(root, repeats, presence, change):
    before = VOCAB.index((root, "m"))
    after = VOCAB.index(((root - 4) % 12, ""))
    relative = VOCAB.index(((root + 3) % 12, ""))
    note = (root - 2) % 12
    path = np.repeat([before, before, after] * repeats + [before, relative, after], 16)
    pedal = np.repeat([-1, note, -1] * repeats + [-1, -1, -1], 16)
    scores = np.zeros((len(path), len(VOCAB) + 1))
    band = np.zeros((len(path), 12))
    band[:, [root, note]] = 0.3
    voicing.walks(path, pedal, scores, band, band, np.full_like(band, presence), VOCAB, 0.05)
    assert path[-22] == (before if change else relative)
    assert pedal[-22] == (note if change else -1)


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setenv("CHORDMAP_DATA", str(tmp_path))
    from api import main

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "jobs", {})
    monkeypatch.setattr(main.pool, "submit", lambda *args: None)
    main.initialize()
    with TestClient(main.app) as client:
        key = client.get("/api/songs").json()[0]["id"]
        route = "/api/songs/" + key
        original = client.get(route).json()["analysis"]
        edited = {**original, "sections": [{"name": "My edits", "start": 0}]}
        assert client.patch(route, json={"score": edited}).is_success
        yield main, client, key, route, original


def test_playable_draft_queue_and_keep_chords(library, monkeypatch):
    api, client, key, route, original = library
    client.post(route + "/retry?mode=en")
    other = client.get("/api/songs").json()[1]["id"]
    assert client.post("/api/songs/" + other + "/retry").json()["ahead"] == 1
    assert client.post(route + "/keep-chords").status_code == 409
    states = []

    def analyze(file, folder, stage, *, mode, preview, progress, live):
        preview({**original, "words": [], "language": None})
        progress("Transcribing vocals", 8.5)
        row = client.get(route).json()
        assert row["stage"] == "Transcribing vocals"
        # Progress reads from the active job without writing the catalog.
        assert api.get(key)["stage"] == "Queued"
        states.append((mode, row["draft"], row["through"], row["analysis"]["words"]))
        assert "analysis" not in client.get("/api/songs").json()[0]
        assert client.patch(route, json={"restore": True}).status_code == 409
        assert client.post(route + "/keep-chords").is_success
        progress("Transcribing vocals", 12)
        states.append("cancel was ignored")

    monkeypatch.setattr(api, "analyze", analyze)
    api.worker(key, api.jobs[key])
    assert states == [("en", True, 8.5, [])]
    data = client.get(route).json()
    assert data["status"] == "ready" and data["previous"]
    assert not data["edited"] and data["lyric_mode"] == "instrumental"
    assert data["analysis"]["words"] == []
    assert client.get("/api/songs/" + other).json()["ahead"] == 0
    prior = client.post(route + "/previous").json()
    assert prior["edited"] and prior["lyric_mode"] == "auto"
    assert prior["analysis"]["sections"][0]["name"] == "My edits"
    assert client.post(route + "/previous").json()["analysis"] == data["analysis"]
    assert client.delete(route).is_success
    with api.database() as db:
        assert not db.execute("SELECT id FROM previous_sheet WHERE id=?", (key,)).fetchone()


@pytest.mark.parametrize("exit_kind", ["cancel", "error", "fallback", "restart", "success"])
def test_reanalysis_protects_edits(library, monkeypatch, exit_kind):
    api, client, key, route, original = library
    saved = client.get(route).json()
    assert client.post(route + "/retry?mode=hi").is_success
    assert client.post(route + "/retry").status_code == 409
    token = api.jobs[key]

    def analyze(*args, **kwargs):
        if exit_kind == "cancel":
            client.post(route + "/cancel")
        if exit_kind == "error":
            raise ValueError("Simulated transcription failure")
        if exit_kind == "fallback":
            return {**original, "config": "v16:fallback"}
        return original

    monkeypatch.setattr(api, "analyze", analyze)
    if exit_kind == "restart":
        api.jobs.clear()
        api.initialize()
    else:
        api.worker(key, token)
    result = client.get(route).json()
    assert result["status"] == "ready"
    if exit_kind == "success":
        assert not result["edited"] and result["previous"]
        assert result["lyric_mode"] == "hi"
        result = client.post(route + "/previous").json()
    else:
        assert not result["previous"]
    assert result["edited"] and result["lyric_mode"] == saved["lyric_mode"]
    assert result["analysis"] == saved["analysis"]
