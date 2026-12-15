"""Transposed, synthetic regressions for changes inside repeated phrases."""

import numpy as np
import pytest

from studio import cadence
from studio.music import VOCAB


def state(root, quality=""):
    return VOCAB.index((root % 12, quality))


def phrase(tonic=0, *, case="bass", dt=0.05):
    # The reference phrases and test phrase can end on any other chord.
    # Include both I–V and V–I motion elsewhere in the recording.
    home, away = state(tonic), state(tonic + 7)
    sub, end = state(tonic + 5), state(tonic + 2, "m")
    prefix = [home, away, home, away, home] + [sub, home, end] * 2
    if case == "unfamiliar":
        prefix = prefix[:3] + prefix[5:]
    if case == "one occurrence":
        prefix = prefix[:-6] + [away]
    if case == "different ending":
        end = state(tonic + 9, "m")
    if case == "rest":
        sub = len(VOCAB)
    target = state(tonic + 7, "sus4") if case == "upper" else home
    if case == "preserve minor":
        target = state(tonic, "m")
    n = round(2.0 / dt)
    path = np.repeat(prefix + [sub, target, end], n)
    pedal = np.full_like(path, -1)
    scores = np.zeros((len(path), len(VOCAB) + 1))
    scores[np.arange(len(path)), path] = 1
    high = np.zeros((len(path), 12))
    low = np.zeros_like(high)
    mix = np.zeros_like(high)
    t, d, fifth = tonic, (tonic + 7) % 12, (tonic + 2) % 12
    start = len(path) - 2 * n
    cut = len(path) - n - round(0.5 / dt)
    head, tail = slice(start, cut), slice(cut, -n)
    low[head, d] = 1
    high[head, d] = 0.7
    high[head, fifth] = 0.3
    mix[:] = high
    high[tail, t] = mix[tail, t] = 1
    low[tail, t] = 1
    scores[head] = 0
    scores[head, away] = 1
    scores[tail] = 0
    scores[tail, home] = 1
    if case == "upper":
        low[tail, t] = 0
        low[tail, d] = 1
    elif case == "pedal":
        pedal[start : -n] = t
    elif case == "brief attack":
        low[start + 2 : cut, d] = 0
    elif case == "no fifth":
        mix[head, fifth] = 0
    elif case == "no accompaniment":
        high[head] = 0
    elif case == "no return":
        high[tail] = low[tail] = mix[tail] = 0
    elif case == "weak fit":
        scores[head, home] = 2
    elif case == "uncertain landing":
        scores[tail, away] = 2
    elif case == "late return":
        low[tail, t] = high[tail, t] = 0
        low[-n - 2 : -n, t] = 1

    before = path.copy()
    saved_bass = pedal.copy()
    cadence.recover(path, pedal, scores, mix, high, low, VOCAB, dt)
    np.testing.assert_array_equal(pedal, saved_bass)
    if case in ("bass", "upper"):
        before[head] = away
        before[tail] = home
    np.testing.assert_array_equal(path, before)


@pytest.mark.parametrize("tonic", range(12))
@pytest.mark.parametrize("arrival", ["bass", "upper"])
@pytest.mark.parametrize("dt", [0.05, 0.025])
def test_recover_dominant_then_tonic(tonic, arrival, dt):
    phrase(tonic, case=arrival, dt=dt)


@pytest.mark.parametrize(
    "case",
    [
        "one occurrence", "unfamiliar", "different ending", "rest",
        "pedal", "preserve minor", "brief attack", "no fifth", "no accompaniment",
        "no return", "late return", "weak fit", "uncertain landing",
    ],
)
def test_preserve_unsupported_holds(case):
    phrase(case=case)


@pytest.mark.parametrize("case", ["open", "third", "weak fit", "pedal", "silent"])
def test_open_fifth_continuity(case):
    major, power = state(10), state(10, "5")
    path = np.repeat([major, power, state(3)], 50)
    pedal = np.full_like(path, -1)
    high = np.zeros((len(path), 12))
    high[:, [10, 5]] = 0.5
    scores = np.zeros((len(path), len(VOCAB) + 1))
    scores[:, power] = 0.9
    scores[:, major] = 0.8
    if case == "weak fit":
        scores[:, major] = 1
    elif case == "third":
        high[:, 2] = 0.1
    elif case == "pedal":
        pedal[:50] = 5
    elif case == "silent":
        high[:] = 0
    expected = path.copy()
    if case == "open":
        expected[:50] = power
    cadence.recover(path, pedal, scores, high, high, high, VOCAB, 0.05)
    np.testing.assert_array_equal(path, expected)
