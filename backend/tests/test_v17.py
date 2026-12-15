"""Tests for chord recovery, partial envelopes, lyric updates and stem streaming."""

import io
import os
import stat
import wave
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.stems import stream
from studio import audio, resolution, waves
from studio.music import VOCAB


@pytest.mark.parametrize("key", range(12))
@pytest.mark.parametrize("case", ["complete", "weak bass", "once", "pedal", "passing", "no fifth"])
def test_resolution_needs_repetition_and_both_stems(key, case):
    tonic = VOCAB.index((key, ""))
    fifth = (key + 7) % 12
    dominant = VOCAB.index((fifth, ""))
    minor = VOCAB.index(((key + 9) % 12, "m7"))
    times = 1 if case == "once" else 2
    path = np.repeat([dominant, tonic, minor] * times + [dominant, minor], 24)
    pedal = np.full_like(path, -1)
    scores = np.zeros((len(path), len(VOCAB) + 1))
    scores[np.arange(len(path)), path] = 1
    upper = np.zeros((len(path), 12))
    upper[:, fifth] = 1
    lower = upper.copy()
    start = len(path) - 24
    end = start + (3 if case == "passing" else 8)
    scores[start:end] = 0
    scores[start:end, tonic] = 1
    upper[start:end, key] = 1
    if case != "weak bass":
        lower[start:end, key] = 1
    if case == "no fifth":
        upper[start:end, fifth] = 0
    if case == "pedal":
        pedal[start:end] = fifth
    previous = path.copy()
    resolution.recover(path, pedal, scores, upper, upper, lower, VOCAB, 0.05)
    if case == "complete":
        previous[start:end] = tonic
    np.testing.assert_array_equal(path, previous)


@pytest.mark.parametrize("key", range(12))
@pytest.mark.parametrize("case", ["clear", "fleeting", "wrong low note", "unfamiliar"])
def test_mix_must_confirm_weak_bass_cadence(key, case):
    fifth = (key + 7) % 12
    lead = VOCAB.index(((key + 5) % 12, ""))
    minor = VOCAB.index((fifth, "m7"))
    sus = VOCAB.index((key, "sus4"))
    dominant = VOCAB.index((key, "7"))
    path = np.repeat([lead if case == "unfamiliar" else minor] + [lead, sus, dominant] * 2, 24)
    scores = np.zeros((len(path), len(VOCAB) + 1))
    scores[:, sus], scores[:, minor] = 0.85, 0.75
    high = np.zeros((len(path), 12))
    high[:, key], high[:, fifth] = 0.75, 0.25
    presence = np.zeros_like(high)
    presence[:, fifth] = 0.1 if case == "fleeting" else 0.5
    low = high.copy()
    if case == "wrong low note":
        low[:, fifth] = 0
    expected = path.copy()
    if case == "clear":
        expected[path == sus] = minor
    resolution.recover(
        path, np.full_like(path, -1), scores, high, high, low, VOCAB, 0.05,
        mix_presence=presence,
    )
    np.testing.assert_array_equal(path, expected)


def test_drum_break_needs_both_stems_to_fall_quiet():
    path = np.repeat([0, 18, 36, 54], 30)
    high = np.ones((len(path), 12))
    low = high.copy()
    low[30:90] = 1e-5
    high[60:90] = 1e-5
    scores = np.ones((len(path), len(VOCAB) + 1))
    resolution.recover(path, np.full_like(path, -1), scores, high, high, low, VOCAB, 0.05)
    np.testing.assert_array_equal(path, np.repeat([0, 18, len(VOCAB), 54], 30))


def test_envelopes_are_signed_and_do_not_read_unfinished_bins():
    mix = np.tile([-0.75, 0.5, -0.25, 0.25], waves.BINS)
    trace = waves.Envelopes(mix)
    channels = np.stack([mix, mix / 2, mix * 0, -mix])
    trace.extend(channels, 521)
    first = trace.tracks.copy()
    assert len(first["bass"]) == 260
    assert first["bass"][:2] == [-1536, 1024]
    assert first["vocals"][:2] == [-2048, 3072]
    assert first["mix"][:2] == [-3072, 2048]
    assert set(first["other"]) == {0}
    channels[:, 523] = 1
    trace.extend(channels, len(mix))
    assert len(first["bass"]) == 260
    assert trace.tracks["bass"][261] == 4096
    assert trace.tracks["drums"][-2:] == [-3072, 2048]
    assert all(len(values) == 2 * waves.BINS for values in trace.tracks.values())


def test_transcription_updates_only_for_accepted_segments(monkeypatch):
    def segment(start, text, score=0):
        return SimpleNamespace(start=start, end=start + 1, text=text, words=[],
                               avg_logprob=score, no_speech_prob=0)
    model = SimpleNamespace(supported_languages=["en"], transcribe=lambda *a, **k: (
        [segment(0, "one two"), segment(1, "skip", -3), segment(2, "three")],
        SimpleNamespace(language="en")))
    monkeypatch.setattr(audio, "whisper", lambda: model)
    samples = np.ones(audio.SR * 4, dtype="float32")
    chunks = []
    audio.transcribe(samples, samples, [], mode="en",
                     on_words=lambda tokens, n, lang: chunks.append([t["text"] for t in tokens[n:]]))
    assert chunks == [["one", "two"], ["three"]]


@pytest.mark.skipif(os.name != "nt", reason="Windows read-only directory attribute")
def test_windows_readonly_cache_folder(tmp_path):
    from api.main import remove_song_files

    folder = tmp_path.resolve() / "recording"
    folder.mkdir()
    (folder / "stems.wav").write_bytes(b"fixture")
    folder.chmod(stat.S_IREAD)
    remove_song_files(folder)
    assert not folder.exists()


def test_stem_audio_range_and_channel_order(tmp_path):
    path = tmp_path / "stems.wav"
    values = np.array([0.1, -0.2, 0.4, 0.8], dtype="float32")
    sf.write(path, np.tile(values, (70000, 1)), audio.SR, subtype="FLOAT")
    app = FastAPI()

    from fastapi import Request

    @app.get("/{name}")
    def read(name: str, request: Request):
        return stream(path, name, request.headers.get("range"))

    with TestClient(app) as client:
        for name, expected in zip((*waves.STEMS, "instrumental"), [*values, 0.3]):
            whole = client.get("/" + name)
            assert whole.status_code == 200
            with wave.open(io.BytesIO(whole.content)) as data:
                assert (data.getnchannels(), data.getframerate(), data.getnframes()) == (1, audio.SR, 70000)
                assert np.frombuffer(data.readframes(1), "<i2")[0] / 32767 == pytest.approx(expected, abs=0.0001)
            for header, interval in [("0-1", slice(0, 2)), ("40-70", slice(40, 71)),
                                     ("101-", slice(101, None)), ("-15", slice(-15, None))]:
                part = client.get("/" + name, headers={"Range": "bytes=" + header})
                assert part.status_code == 206
                assert part.content == whole.content[interval]
        assert client.get("/unknown").status_code == 404
        assert client.get("/drums", headers={"Range": "bytes=999999-"}).status_code == 416
