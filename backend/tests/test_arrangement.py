"""Regression controls for independent bass motion, lyrics and phrasing."""

from types import SimpleNamespace as NS

import numpy as np
import pytest

from studio import arrangement, audio, music, phrasing
from studio.audio import SR
from studio.evaluate import compare


def tone(note, t):
    phase = 2 * np.pi * t * 440 * 2 ** ((note - 69) / 12)
    return np.sin(phase) + 0.29 * np.sin(phase * 2) + 0.14 * np.sin(phase * 3)


def exercise(n, sec=0.75):
    upper = []
    bass = []
    truth = []
    p = music.NOTES[n]
    for step in (0, 7, 5, 0, 5, 7, 0):
        t = np.arange(round(sec * SR)) / SR
        fade = np.minimum(t * 100, 1) * np.minimum((sec - t) * 100, 1)
        root = n + 48 + step
        notes = [root, root + 4, root + 7]
        upper.append(0.036 * sum(tone(m, t) for m in notes) * fade)
        bass.append(0.22 * tone(36 + n, t))
        truth.append(
            (sec * len(truth), music.NOTES[root % 12] + ("/" + p if step else ""))
        )
    return np.concatenate(upper), np.concatenate(bass), truth


@pytest.mark.parametrize("n", range(12))
def test_major_triads_over_independent_pedal(n):
    h, b, truth = exercise(n)
    events, _ = music.detect(h + b, h, b)
    assert [e["symbol"] for e in events] == [s for _, s in truth]
    assert compare(events, truth, len(b) / SR)["exact"] > 0.9
    assert all(x["end"] == y["start"] for x, y in zip(events, events[1:]))
    assert all(
        e["bass"] == music.NOTES[n] and e["review"]
        for e in events
        if "/" in e["symbol"]
    )


def test_ignore_silent_stems_and_unsupported_melody_notes():
    upper, _, _ = exercise(0)
    zeros = np.zeros_like(upper)
    assert music.detect(upper, zeros, zeros)[0] == music.detect(upper)[0]
    high = np.eye(12)[np.repeat([0, 2, 9, 0, 2, 9], 20)]
    low = np.eye(12)[np.zeros(len(high), int)]
    chord = music.VOCAB.index((0, ""))
    path = np.full(len(high), chord)
    assert (arrangement.track_pedals(path, low, high, music.VOCAB, music.DT) < 0).all()
    assert (path == chord).all()


def test_resolve_sustained_minor_third_but_ignore_short_passing_note():
    root = 7
    bass = np.zeros((80, 12))
    bass[:, root] = 1
    chord = music.VOCAB.index((root, ""))
    for length in [3, 40]:
        upper = np.zeros_like(bass)
        upper[:, [root, 2, 11]] = 1
        upper[40 : 40 + length, 11] = 0
        upper[40 : 40 + length, 10] = 1
        path = np.full(len(bass), chord)
        arrangement.color_changes(
            path, np.full(len(path), -1), bass, upper, music.VOCAB, music.DT
        )
        assert path[0] == chord
        assert music.VOCAB[path[-1]] == (root, "" if length == 3 else "m")


@pytest.mark.parametrize("quality", ["", "7", "m7", "maj7", "add9"])
def test_supported_shapes_survive_stem_ranking(quality):
    t = np.arange(3 * SR) / SR
    for root, name in enumerate(music.NOTES):
        upper = 0.15 * sum(tone(48 + root + i, t) for i in music.SHAPES[quality])
        bass = 0.20 * tone(36 + root, t)
        events, _ = music.detect(upper + bass, upper, bass)
        assert [e["symbol"] for e in events] == [name + quality]


@pytest.mark.parametrize("note,extended", [(59, "Cmaj7"), (62, "Cadd9")])
def test_same_mix_distinguishes_melody_from_accompaniment(note, extended):
    t = np.arange(3 * SR) / SR
    triad = 0.10 * sum(tone(m, t) for m in (48, 52, 55))
    bass = 0.15 * tone(36, t)
    melody = 0.125 * tone(note, t)
    mix = triad + bass + melody
    plain, _ = music.detect(mix, triad, bass)
    full, _ = music.detect(mix, triad + melody, bass)
    assert [e["symbol"] for e in plain] == ["C"]
    assert plain[0]["review"] and extended in plain[0]["alternatives"]
    assert [e["symbol"] for e in full] == [extended]


@pytest.mark.parametrize("quality,interval", [("maj7", 11), ("add9", 2)])
def test_extension_needs_sustained_support_unless_bass_or_scores_confirm_it(
    quality, interval
):
    triad = music.VOCAB.index((0, ""))
    extended = music.VOCAB.index((0, quality))
    frames = 24
    high = np.zeros((frames, 12))
    high[:, [0, 4, 7]] = 1
    high[10:12, interval] = 1  # brief passing note
    low = np.zeros_like(high)
    low[:, 0] = 1
    scores = np.zeros((frames, len(music.VOCAB) + 1))
    scores[:, extended] = 0.9
    scores[:, triad] = 0.85

    def rank(pedal=-1):
        path = np.full(frames, extended)
        arrangement.rank_extensions(
            path, np.full(frames, pedal), scores, high, low, music.VOCAB, music.DT
        )
        return path

    assert (rank() == triad).all()
    assert (rank(pedal=7) == extended).all()
    low[:, interval] = 2
    assert (rank() == extended).all()
    low[:, interval] = 0
    scores[:, triad] = 0.5
    assert (rank() == extended).all()
    scores[:, triad] = 0.85
    high[:] = 0
    assert (rank() == extended).all()


def test_dominant_requires_resolution_score_and_local_evidence():
    # A quieter seventh can borrow support from two clear G7 -> C passages.
    major = music.VOCAB.index((7, ""))
    seventh = music.VOCAB.index((7, "7"))
    tonic = music.VOCAB.index((0, ""))
    rest = len(music.VOCAB)
    states = [major, tonic, major, tonic, major, tonic, major, tonic, major, rest]
    path = np.repeat(states, 20)
    high = np.zeros((len(path), 12))
    high[:, [7, 11, 2]] = 1
    high[:20, 5] = 0.16  # weak but sustained
    high[40:60, 5] = 1
    high[80:100, 5] = 1
    high[160:180, 5] = 1  # followed by silence
    scores = np.zeros((len(path), len(music.VOCAB) + 1))
    scores[:, major] = 0.9
    scores[:, seventh] = 0.85

    def rank():
        result = path.copy()
        arrangement.rank_extensions(
            result,
            np.full_like(path, -1),
            scores,
            high,
            np.zeros_like(high),
            music.VOCAB,
            music.DT,
        )
        return result

    expected = path.copy()
    for start in (0, 40, 80):
        expected[start : start + 20] = seventh
    np.testing.assert_array_equal(rank(), expected)
    scores[80:100, seventh] = 0.1
    expected[:20] = expected[80:100] = major
    np.testing.assert_array_equal(rank(), expected)
    scores[40:60, :3] = 0.88  # seventh outside the top three
    np.testing.assert_array_equal(rank(), path)


def test_gap_recovery_requires_vocal_energy_and_an_independent_matching_decode(
    monkeypatch,
):
    words = [
        dict(text=t, start=i, end=i + 0.45)
        for i, t in zip([0, 1, 2, 8, 9, 10], "watch us go watch us go".split())
    ]
    vocals = np.ones(11 * SR)
    mix = vocals.copy()
    signal = np.ones(11 * 16000)
    passes = []

    def transcribe(x, **kwargs):
        passes.append(1)
        tokens = [
            NS(word=t, start=4 + i * 0.4, end=4.35 + i * 0.4, probability=0.91)
            for i, t in enumerate(phrase)
        ]
        return [NS(words=tokens, no_speech_prob=0.1, avg_logprob=-0.3)], None

    monkeypatch.setattr(audio, "whisper", lambda: NS(transcribe=transcribe))
    phrase = ["Watch", "us", "go!"]
    assert audio.recover_repeats(words, signal, 0 * vocals, mix, "en") == words
    assert not passes
    recovered = audio.recover_repeats(words, signal, vocals, mix, "en")
    assert [w["text"] for w in recovered[3:6]] == phrase
    assert recovered[3]["start"] == 4 and recovered[3]["confidence"] == 0.91
    phrase = ["Watch", "me", "go!"]
    assert audio.recover_repeats(words, signal, vocals, mix, "en") == words


def test_refrain_needs_both_lyrics_and_harmonic_agreement():
    tokens = "bring the sun back through the window as we walk along together".split()
    words = [
        dict(start=t + i * 0.4, end=t + i * 0.4 + 0.3, text=token, line=i == 0)
        for t in (1, 21)
        for i, token in enumerate(tokens)
    ]
    features = np.tile(np.eye(12)[0], (300, 1))
    assert phrasing.refrains(words, features, 0.1) == {0: "Refrain", 12: "Refrain"}
    features[200:] = np.eye(12)[1]
    assert not phrasing.refrains(words, features, 0.1)
    before = [w["start"] for w in words]
    phrasing.lines(words, [], 120)
    assert [w["start"] for w in words] == before
    assert words[12]["line"]
