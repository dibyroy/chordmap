"""Reference grooves with known beat times, with and without syncopation."""

import json
from pathlib import Path

import numpy as np
import pytest

from studio import audio, music, pulse
from studio.audio import SR


@pytest.mark.parametrize("name,bpm,count", [("cedar", 88, 48), ("afterglow", 104, 64)])
def test_encoded_instrumental_timing(name, bpm, count):
    # Reference times come from the renderer in studio/examples.py. Only
    # the chord labels are taken from the saved analysis.
    path = Path(__file__).resolve().parents[1] / "samples" / name
    mix = audio.decode(path.with_suffix(".mp3")).mean(axis=1)
    chords = json.loads(path.with_suffix(".json").read_text("utf8"))["chords"]
    result = music.rhythm(mix, None, chords=chords)
    expected = np.arange(count) * 60 / bpm
    assert result["meter"] == "4/4"
    np.testing.assert_allclose(result["beats"], expected, atol=0.075)
    np.testing.assert_allclose(result["downbeats"], expected[::4], atol=0.075)


def test_repeated_triple_meter_is_not_forced_into_four():
    onset = np.zeros(90 * 32)
    onset[::30] = 1
    onset[::90] = 4
    duration = len(onset) * 0.02
    chords = [{"start": 1.8 * i, "root": "DG"[i % 2]} for i in range(32)]
    grid, count, tempo = pulse.recover(
        onset, 0.02, np.arange(0, duration, 0.4), chords, duration, None, None
    )
    assert count == 3
    assert tempo == pytest.approx(100)
    np.testing.assert_allclose(grid, np.arange(96) * 0.6, atol=0.025)


def groove(bpm, pickup, bars=32):
    period = 60 / bpm
    start = period * pickup
    beats = start + np.arange(4 * bars) * period
    drums = np.zeros(round((start + 4 * bars * period) * SR), dtype=np.float32)
    bass = np.zeros_like(drums)
    chords = []
    time = np.arange(round(0.13 * SR)) / SR
    for i, bar in enumerate(beats[::4]):
        chords.append({"start": bar, "end": bar + 4 * period, "root": "EAGD"[i % 4]})
        for beat in (0, 0.75, 1.5, 2.5, 3.25):
            pos = round((bar + period * beat) * SR)
            drums[pos : pos + len(time)] += np.sin(2 * np.pi * 70 * time) * np.exp(
                -24 * time
            )
        for beat in range(4):
            pos = round((bar + period * beat) * SR)
            note = (82, 110, 98, 73)[i % 4]
            bass[pos : pos + len(time)] += (
                0.27 * np.sin(2 * np.pi * note * time) * np.exp(-9 * time)
            )
    return drums + bass, drums, bass, chords, beats


@pytest.mark.parametrize("bpm", [74, 86, 97, 108, 120, 138, 156])
@pytest.mark.parametrize("pickup", [0, 1.5, 3.25])
def test_syncopation_does_not_change_the_count(bpm, pickup):
    mix, drums, bass, chords, beats = groove(bpm, pickup)
    result = music.rhythm(mix, drums, bass=bass, chords=chords)
    assert result["meter"] == "4/4"
    assert result["tempo"] == pytest.approx(bpm, abs=0.2)
    assert len(result["beats"]) == len(beats) + int(pickup)
    np.testing.assert_allclose(result["beats"][int(pickup) :], beats, atol=0.04)
    np.testing.assert_allclose(result["downbeats"], beats[::4], atol=0.04)


def test_require_both_a_steady_loop_and_harmonic_agreement():
    hop = 0.02
    beats = np.arange(0, 64, 0.38)
    chords = [{"start": 2 * i, "root": "AE"[i % 2]} for i in range(32)]
    loop = np.zeros(3200)
    loop[::25] = 1
    loop[::100] = 4
    assert pulse.recover(loop, hop, beats, chords, 64, None, None)
    scattered = [dict(c, start=c["start"] + i % 4 / 2) for i, c in enumerate(chords)]
    assert pulse.recover(loop, hop, beats, scattered, 64, None, None) is None
    assert pulse.recover(loop, hop, beats, chords[:6], 64, None, None) is None
    noise = np.random.default_rng(1).random(len(loop))
    assert pulse.recover(noise, hop, beats, chords, 64, None, None) is None
    # Half the recording leaves the groove. Do not impose a fixed clock.
    loop[1600:] = 0
    assert pulse.recover(loop, hop, beats, chords, 64, None, None) is None
