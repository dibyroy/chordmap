"""Synthetic bar references, independent of the development recordings."""

import numpy as np
import pytest

from studio import downbeat, music
from studio.audio import SR


def recording(count, pickup, silence=0, period=0.5):
    first = pickup + silence
    beats = [i * period for i in range(first + 12 * count)]
    length = int((beats[-1] + period) * SR)
    drum = np.zeros(length, dtype=np.float32)
    bass = np.zeros_like(drum)
    chords = []
    t = np.arange(int(0.28 * SR)) / SR
    for i, start in enumerate(beats):
        if i < silence:
            continue
        pos = int(start * SR)
        sl = slice(pos, pos + len(t))
        if i < first:
            drum[sl] = 0.04 * np.sin(2 * np.pi * 880 * t) * np.exp(-12 * t)
            continue
        n, tick = divmod(i - first, count)
        # Strong, bright backbeat. In 4/4 the kicks on 1 and 3 are equal.
        if tick == 0 or (count == 4 and tick == 2):
            drum[sl] = 0.2 * np.sin(2 * np.pi * 57 * t) * np.exp(-18 * t)
        else:
            drum[sl] = 0.85 * np.sin(2 * np.pi * 1020 * t) * np.exp(-14 * t)
        note = (82.41, 110, 98)[n % 3]
        bass[sl] = 0.22 * np.sin(2 * np.pi * note * t) * np.exp(-5 * t)
        if not tick:
            chords.append(dict(start=start, end=start + period * count, root="EAG"[n % 3]))
    return drum + bass, drum, bass, None, chords, beats


@pytest.mark.parametrize("count,pickup", [(n, i) for n in (3, 4) for i in range(n)])
@pytest.mark.parametrize("silence", [0, 8])
def test_pickup_and_quiet_intro(count, pickup, silence):
    data = recording(count, pickup, silence)
    meter, down = downbeat.estimate(*data)
    assert meter == f"{count}/4"
    assert down == data[-1][silence + pickup :: count]


@pytest.mark.parametrize("count,pickup", [(n, i) for n in (3, 4) for i in range(n)])
@pytest.mark.parametrize("bpm", [74, 86, 107, 129, 148, 168, 180])
def test_full_tracker_with_backbeats(count, pickup, bpm):
    mix, drum, bass, _, chords, beats = recording(count, pickup, period=60 / bpm)
    found = music.rhythm(mix, drum, bass=bass, chords=chords)
    assert found["meter"] == f"{count}/4"
    np.testing.assert_allclose(found["downbeats"], beats[pickup::count], atol=0.09)


def test_separation_unavailable_and_anticipated_changes():
    mix, _, _, _, chords, beats = recording(4, 3)
    for chord in chords:
        chord["start"] -= 0.12
    assert downbeat.estimate(mix, None, None, None, chords, beats) == ("4/4", beats[3::4])


def test_bass_note_motion_can_break_kick_tie_without_chord_labels():
    mix, drums, bass, _, _, beats = recording(4, 1)
    assert downbeat.estimate(mix, drums, bass, None, [], beats) == ("4/4", beats[1::4])


def test_alternating_beats_alone_are_ambiguous():
    _, drum, _, _, _, beats = recording(4, 0)
    assert downbeat.estimate(drum, drum, None, None, [], beats) == (None, [])


def test_no_evidence_or_short_intro():
    silence = np.zeros(SR * 8)
    for n in [5, 16]:
        beats = [i * 0.5 for i in range(n)]
        assert downbeat.estimate(silence, None, None, None, [], beats) == (None, [])
