"""Controls for recovery, slash bass and sub-frame timing."""

import numpy as np
import pytest

from studio import changes, music
from studio.audio import SR

DT, VOCAB = music.DT, music.VOCAB


def state(note, quality=""):
    return VOCAB.index((note % 12, quality))


@pytest.mark.parametrize("key", range(12))
def test_recover_supported_change_inside_a_hold(key):
    # I -> IV -> I, with plausible acoustic evidence but one smoothed chord.
    old, new = state(key), state(key + 5)
    path = np.full(60, old)
    pedal = np.full(60, -1)
    scores = np.zeros((60, len(VOCAB) + 1))
    scores[:, old] = 0.7
    scores[22:36, new] = 0.9
    bass = np.eye(12)[np.full(60, key)]
    bass[22:36] = np.eye(12)[(key + 5) % 12]
    upper = np.zeros_like(bass)
    upper[22:36, (np.array([5, 9, 0]) + key) % 12] = 1
    changes.refine(
        path, pedal, scores, upper, bass, bass, VOCAB, music.SHAPES, DT
    )
    assert path.tolist() == [old] * 22 + [new] * 14 + [old] * 24
    assert (pedal == -1).all()


@pytest.mark.parametrize("case", ["rest", "pedal", "brief", "bass only", "weak score"])
def test_recovery_needs_multiple_sources_of_evidence(case):
    old, new = state(0), state(7)
    path = np.full(60, len(VOCAB) if case == "rest" else old)
    pedal = np.full(60, 0 if case == "pedal" else -1)
    scores = np.zeros((60, len(VOCAB) + 1))
    scores[:, old] = 0.7
    scores[:, new] = 0.72 if case == "weak score" else 0.9
    bass = np.eye(12)[np.zeros(60, int)]
    bass[22 : 26 if case == "brief" else 36] = np.eye(12)[7]
    upper = np.zeros_like(bass)
    if case != "bass only":
        upper[:, [7, 11, 2]] = 1 / 3
    original = path.copy()
    changes.recover(path, pedal, scores, upper, bass, VOCAB, DT)
    np.testing.assert_array_equal(path, original)


def test_dominant_recovery_needs_the_seventh_and_a_resolution():
    old, suspended, seventh = state(2, "m"), state(9, "sus4"), state(9, "7")
    scores = np.zeros((50, len(VOCAB) + 1))
    scores[:, [old, suspended, seventh]] = [0.70, 0.86, 0.82]
    for flat, resolves in [(True, True), (True, False), (False, True)]:
        path = np.full(50, old)
        bass = np.eye(12)[np.full(50, 2)]
        start = 0 if resolves else 30
        bass[start : start + 20] = np.eye(12)[9]
        upper = np.zeros_like(bass)
        upper[:, [9, 4, 7 if flat else 2]] = 1 / 3
        changes.recover(path, np.full(50, -1), scores, upper, bass, VOCAB, DT)
        expected = seventh if flat and resolves else suspended
        assert (path[start : start + 20] == expected).all()
        assert (path == old).sum() == 30


def test_moving_bass_under_a_sustained_triad():
    def tone(note, t):
        phase = 2 * np.pi * t * 440 * 2 ** ((note - 69) / 12)
        return np.sin(phase) + 0.29 * np.sin(2 * phase) + 0.14 * np.sin(3 * phase)

    t = np.arange(round(SR * 3.75)) / SR
    upper = 0.085 * sum(tone(note, t) for note in (48, 52, 55))
    bass = 0.17 * np.concatenate(
        [tone(n, part) for n, part in zip([36, 40, 43, 40, 36], np.split(t, 5))]
    )
    events, _ = music.detect(upper + bass, upper, bass)
    assert [e["symbol"] for e in events] == ["C", "C/E", "C/G", "C/E", "C"]
    assert [e["start"] for e in events] == pytest.approx(np.arange(5) * 0.75, abs=0.06)
    assert all(e["review"] for e in events if e["bass"])
    assert events[0]["start"] == 0 and events[-1]["end"] == len(t) / SR
    assert all(a["end"] == b["start"] for a, b in zip(events, events[1:]))


def test_ignore_passing_tone_and_nonchord_bass():
    band = np.eye(12)[0]
    bass = np.eye(12)[np.repeat([0, 4, 0], [32, 4, 28])]
    assert changes.bass_line(bass, band, 0, [0, 4, 7], DT) is None
    bass = np.eye(12)[np.repeat([0, 2, 0], [16, 32, 16])]
    assert changes.bass_line(bass, band, 0, [0, 4, 7], DT) is None


def test_walk_down_preserves_triad_without_overwriting_a_new_root():
    bass = np.eye(12)[np.repeat([2, 0, 10], [30, 15, 30])]
    for middle in (state(2, "m7"), state(0)):
        path = np.repeat([state(2, "m"), middle, state(10)], [30, 15, 30])
        pedal = np.full(len(path), -1)
        high = np.zeros_like(bass)
        tones = [0, 2, 5, 9] if middle == state(2, "m7") else [0, 2, 4, 7]
        high[30:45, tones] = 1
        changes.inversions(
            path, pedal, changes.shares(high), bass, VOCAB, music.SHAPES, DT
        )
        if middle == state(2, "m7"):
            assert (path[30:45] == state(2, "m")).all()
            assert (pedal[30:45] == 0).all()
        else:
            assert (path[30:45] == state(0)).all()
            assert (pedal == -1).all()


@pytest.mark.parametrize("edge", [0.91, 1.08])
def test_snap_moves_to_attack_and_preserves_rest_and_endpoints(edge):
    tone = np.sin(2 * np.pi * 220 * np.arange(SR) / SR)
    signal = np.r_[np.zeros(SR), tone, np.zeros(SR)]
    events = [
        dict(start=0, end=edge, root="G"),
        dict(start=edge, end=1.92, root="C"),
        dict(start=1.92, end=3, root=None),
    ]
    changes.snap(events, np.zeros_like(signal), None, SR)
    assert events[1]["start"] == edge
    changes.snap(events, signal, None, SR)
    assert events[1]["start"] == pytest.approx(1, abs=0.015)
    assert events[0]["end"] == events[1]["start"]
    assert events[1]["end"] == events[2]["start"] == 1.92
    assert events[0]["start"] == 0 and events[-1]["end"] == 3
