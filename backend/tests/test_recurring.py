"""Regression tests for changes masked by a sustained extended chord."""

import numpy as np
import pytest

from studio import music, recurring

DT, VOCAB = music.DT, music.VOCAB


def phrase(key=0, *, length=18, repeats=4):
    """A minor seventh and its relative major share three pitch classes."""

    def state(offset, quality=""):
        return VOCAB.index(((key + offset) % 12, quality))

    # Each 128-frame phrase has distinct neighbors. All labels are
    # instrumental, and both previously merged chords score well locally.
    held = state(0, "m7")
    hidden = state(3)
    truth = np.tile(
        np.repeat(
            [state(5, "m"), held, hidden, state(10)], [32, 64 - length, length, 32]
        ),
        repeats,
    )
    path = np.where(truth == hidden, held, truth)
    bass = np.zeros((len(path), 12))
    upper = np.zeros_like(bass)
    scores = np.zeros((len(path), len(VOCAB) + 1))
    for i, chord in enumerate(truth):
        root, quality = VOCAB[chord]
        upper[i, (root + np.array(music.SHAPES[quality])) % 12] = 1
        bass[i, root] = 1
        bass[i, (root + 7) % 12] = 0.55
        scores[i, chord] = 0.88
        if chord == hidden:
            scores[i, held] = 0.9
    return truth, path, np.full(len(path), -1), scores, upper, bass


def decode(path, pedal, scores, upper, bass):
    recurring.recover(
        path,
        pedal,
        scores,
        upper,
        bass,
        music.unit(upper + bass),
        VOCAB,
        music.SHAPES,
        DT,
    )
    return path


@pytest.mark.parametrize("key", range(12))
@pytest.mark.parametrize("length", [9, 18])
def test_recover_repeated_pickup_in_all_keys(key, length):
    truth, *inputs = phrase(key, length=length)
    np.testing.assert_array_equal(decode(*inputs), truth)


@pytest.mark.parametrize(
    "case", ["single", "twice", "passing", "bass", "upper", "pedal", "rest", "triad"]
)
def test_preserve_unsupported_or_protected_holds(case):
    truth, path, pedal, scores, upper, bass = phrase(
        length=5 if case == "passing" else 18,
        repeats={"single": 1, "twice": 2}.get(case, 4),
    )
    target = path != truth
    if case == "bass":
        bass[target] = 0
    elif case == "upper":
        upper[target] = 0
    elif case == "pedal":
        pedal[target] = 10
    elif case == "rest":
        path[target] = len(VOCAB)
    elif case == "triad":
        path[:] = VOCAB.index((0, "m"))
    before = path.copy()
    np.testing.assert_array_equal(decode(path, pedal, scores, upper, bass), before)


def test_repeats_cannot_force_a_change_over_different_local_playing():
    truth, path, pedal, scores, upper, bass = phrase(repeats=5)
    # In the middle repetition the musician actually holds the minor seventh.
    middle = slice(2 * 128 + 78, 2 * 128 + 96)
    for band in (scores, upper, bass):
        band[middle] = band[middle.start - 1]
    truth[middle] = path[middle]
    np.testing.assert_array_equal(decode(path, pedal, scores, upper, bass), truth)


def test_repeated_pattern_does_not_bridge_a_short_rest_or_bass_override():
    truth, path, pedal, scores, upper, bass = phrase()
    for offset in (128, 256):
        # The candidate would span this one frame in the middle of a chord.
        if offset == 128:
            path[offset + 86] = len(VOCAB)
        else:
            pedal[offset + 86] = 10
        truth[offset + 78 : offset + 96] = path[offset + 78 : offset + 96]
    np.testing.assert_array_equal(decode(path, pedal, scores, upper, bass), truth)


def test_short_audio_and_silence_do_not_create_matches():
    empty = np.zeros((40, 12))
    assert recurring.neighbors(empty, empty, empty, DT) is None
    quiet = np.zeros((500, 12))
    confidence, indices = recurring.neighbors(quiet, quiet, quiet, DT)
    assert not confidence.any()
    assert indices.min() >= 0 and indices.max() < len(quiet)
