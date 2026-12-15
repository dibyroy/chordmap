"""Audio with known pulse, bar boundaries and independent edit points."""

from itertools import pairwise

import numpy as np
import pytest

from studio import music, tempo
from studio.audio import SR


def performance(tempi, boundaries):
    beats = np.cumsum(np.r_[0, 60 / tempi[:-1]])
    bars = np.concatenate(
        [np.arange(i, j, 4) for i, j in pairwise([*boundaries, len(tempi)])]
    )
    drums = np.zeros(round((beats[-1] + 60 / tempi[-1]) * SR), dtype="f")
    bass = np.zeros_like(drums)
    t = np.arange(round(0.14 * SR)) / SR
    chords = []
    for i, at in enumerate(beats):
        n = np.searchsorted(bars, i, side="right") - 1
        beat = i - bars[n]
        start = round(at * SR)
        ix = slice(start, start + len(t))
        hz = (62, 880, 110, 880)[beat]
        drums[ix] = (
            (0.55 if beat == 0 else 0.3) * np.sin(2 * np.pi * hz * t) * np.exp(-24 * t)
        )
        bass[ix] = (
            0.2 * np.sin(2 * np.pi * (82, 110, 98, 74)[n % 4] * t) * np.exp(-9 * t)
        )
        if beat == 0:
            end = beats[bars[n + 1]] if n + 1 < len(bars) else len(drums) / SR
            chords.append({"root": "EAGD"[n % 4], "start": at, "end": end})
    return drums + bass, drums, bass, chords, beats, beats[bars]


def check(tempi, cuts):
    mix, drums, bass, chords, beats, down = performance(tempi, cuts)
    result = music.rhythm(mix, drums, bass=bass, chords=chords)
    assert result["meter"] == "4/4"
    np.testing.assert_allclose(result["beats"], beats, atol=0.07, rtol=0)
    np.testing.assert_allclose(result["downbeats"], down, atol=0.07, rtol=0)
    return result


@pytest.mark.parametrize(
    "tempi,lengths",
    [
        ([90, 136, 104], [78, 96, 80]),
        ([80, 151, 95], [80, 96, 80]),
    ],
)
def test_cuts_at_new_tempos(tempi, lengths):
    cuts = np.cumsum([0, *lengths[:-1]]).tolist()
    result = check(np.repeat(tempi, lengths), cuts)
    changes = result["tempoMap"]
    np.testing.assert_allclose([item["bpm"] for item in changes], tempi, atol=1)
    assert [item["start"] for item in changes] == [result["beats"][i] for i in cuts]


def test_gradual_acceleration_for_more_than_five_minutes():
    result = check(np.linspace(92, 134, 600), [0])
    changes = result["tempoMap"]
    assert changes[0]["bpm"] < 95 and changes[-1]["bpm"] > 130
    assert all(a["start"] < b["start"] for a, b in pairwise(changes))


def test_same_tempo_splice_after_a_two_beat_bar():
    result = check(np.full(318, 120.0), [0, 158])
    assert not result.get("tempoMap")


def test_no_tempo_map_for_noise_or_silence():
    rng = np.random.default_rng(411)
    for x in [np.zeros(8000), rng.random(8000)]:
        assert tempo.profile(x, 512 / 22050, 120) is None
