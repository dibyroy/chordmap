"""Recover a steady bar pulse when the beat tracker locks to a subdivision."""

import itertools

import numpy as np
from scipy.signal import correlate, find_peaks

from .audio import SR


def _correlation(onset):
    centered = onset.astype(float) - onset.mean()
    corr = correlate(centered, centered, method="fft")[len(onset) - 1 :]
    corr /= max(corr[0], 1e-8)
    return corr


def _loop(onset, hop, bass):
    # Seek a repeated pattern, not just the loudest interval between hits.
    corr = _correlation(onset)
    peaks = find_peaks(corr, height=0.32)[0]
    peaks = peaks[(peaks * hop >= 1.2) & (peaks * hop <= 4) & (peaks * 12 < len(onset))]
    if not len(peaks):
        return None
    lag = peaks[corr[peaks].argmax()]
    # Resolve fractional frame lengths over four repetitions. Rounding to
    # one frame here can shift the grid by a full beat later in a song.
    i = lag * 4
    i += np.argmax(corr[i - 2 : i + 3]) - 2
    a, b, c = corr[i - 1 : i + 2]
    if b < 0.22 or b <= max(a, c):
        return None
    length = (i + 0.5 * (a - c) / (a - 2 * b + c)) / 4
    # A whole bar must also have evidence for its internal subdivisions.
    # Bass attacks can keep quarter notes even under syncopated drums.
    sources = [corr]
    if bass is not None:
        step = round(SR * hop)
        frames = bass[: len(bass) // step * step].reshape(-1, step)
        if len(frames) > length:
            envelope = np.mean(np.abs(frames), axis=1)
            sources.append(_correlation(np.maximum(0, np.diff(envelope))))

    def support(n):
        positions = length * np.arange(1, n) / n
        return max(np.mean(np.interp(positions, np.arange(len(x)), x)) for x in sources)

    triple, common = support(3), support(4)
    if max(triple, common) < 0.13 or abs(triple - common) < 0.12:
        return None
    count = 3 if triple > common else 4
    if 60 <= 60 * count / (length * hop) <= 190:
        return length, count


def _lock(bars):
    # Circular mean of chord arrivals. The magnitude is near zero for
    # scattered changes and near one for changes on the same beat of a bar.
    return np.exp(2j * np.pi * bars).mean()


def recover(onset, hop, beats, chords, duration, bass, meter):
    if len(beats) < 36:
        return None
    changes = np.array(
        [
            b["start"]
            for a, b in itertools.pairwise(chords)
            if a["root"] and b["root"] and a["root"] != b["root"]
        ]
    )
    if len(changes) < 10 or np.ptp(changes) < duration / 2:
        return None
    loop = _loop(onset, hop, bass)
    if loop is None:
        return None
    length, count = loop
    period = length / count
    if abs(period * hop / np.median(np.diff(beats)) - 1) < 0.15:
        return None
    old = np.interp(changes, beats, np.arange(len(beats)))
    phase = _lock(changes / (length * hop))
    baseline = max(abs(_lock(old / n)) for n in (3, 4))
    # Overrule a detected meter only with a much stronger harmonic lock.
    minimum = 0.75 if meter else 0.35
    if abs(phase) < max(minimum, baseline + 0.2):
        return None

    # Chord attacks may anticipate the bar. Use their phase to locate the
    # repeating percussion accent, then follow its local timing in blocks.
    anchor = np.angle(phase) / (2 * np.pi) * length
    bars = anchor + np.arange(-1, len(onset) / length + 1) * length
    offsets = np.arange(-0.25 * period, 0.35 * period, 0.25)
    energy = np.interp(
        bars[:, None] + offsets, np.arange(len(onset)), onset, left=0, right=0
    )
    center = offsets[energy.mean(axis=0).argmax()]
    near = np.abs(offsets - center) <= 0.16 * period
    blocks = np.array_split(np.arange(len(bars)), max(1, len(bars) // 8))
    times, shifts = [], []
    for block in blocks:
        profile = energy[block].mean(axis=0)[near]
        if profile.max() > 1.5 * onset.mean():
            times.append(bars[block].mean())
            shifts.append(offsets[near][profile.argmax()])
    if len(times) < 0.75 * len(blocks):
        return None
    grid = anchor + np.arange(-count, len(onset) / period + count) * period
    # Compensate for one frame of spectral flux latency.
    grid = (grid + np.interp(grid, times, shifts) - 1) * hop
    # At sample zero allow the latency correction plus half a search step.
    grid = np.maximum(0, grid[(grid >= -1.125 * hop) & (grid < duration - 2 * hop)])
    return grid.round(4).tolist(), count, 60 / (period * hop)
