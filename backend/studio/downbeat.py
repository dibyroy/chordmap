"""Infer the bar boundary independently of the first tracked pulse."""

import numpy as np
from scipy.signal import resample_poly

from .audio import SR
from .tempo import best_path


def _spectrum(signal, times, period):
    # Work at 4.41 kHz. Keep the short attack and the pitched part of a
    # note, stopping before the next pulse even on a fast count.
    rate = SR // 10
    length = int(rate * min(0.26, period * 0.74))
    before = int(0.055 * rate)
    samples = np.pad(resample_poly(signal, 1, 10), (before, length))
    starts = np.minimum((times * rate).astype(int), len(samples) - length)
    window = np.hanning(length).astype(np.float32)
    spectra = []
    for group in np.array_split(starts, 1 + len(starts) // 512):
        frames = samples[group[:, None] + np.arange(length)]
        spectra.append(np.abs(np.fft.rfft(frames * window, axis=1)))
    return np.concatenate(spectra)


def _novelty(spectrum):
    # Ignore level changes on a held note and near-silent stem leakage.
    energy = np.linalg.norm(spectrum, axis=1)
    unit = spectrum / np.maximum(energy[:, None], 1e-7)
    distance = 1 - (unit[:-1] * unit[1:]).sum(axis=1)
    gate = np.clip(energy / max(np.percentile(energy, 85) * 0.2, 1e-5), 0, 1)
    return np.r_[0, np.maximum(0, distance)] * gate


def _changes(chords, times, period):
    votes = np.zeros(len(times))
    previous = None
    for chord in chords:
        root = chord["root"]
        if root and previous and root != previous:
            start = chord["start"]
            i = np.searchsorted(times, start)
            # Allow for anticipated changes and a little detection latency.
            choices = range(max(0, i - 1), min(len(times), i + 1))
            beat = min(choices, key=lambda j: abs(times[j] - start))
            error = abs(times[beat] - start) / period
            weight = min(1, (chord["end"] - start) / period)
            votes[beat] = max(votes[beat], weight * np.clip(2 - 4 * error, 0, 1))
        previous = root
    return votes


def subdivide(frames, chords, hop, bpm, mix_onset):
    """Check half-speed backbeats and waltzes tracked one pulse per bar."""
    if len(frames) < 6 or bpm > 95:
        return frames, 1

    onset = None
    for factor in (2, 3):
        if bpm * factor > 195:
            continue
        # Interpolate locally to retain tempo changes.
        inner = frames[:-1, None] + np.diff(frames)[:, None] * np.arange(1, factor) / factor
        indices = np.rint(inner).astype(int)
        grid = np.sort(np.r_[frames, indices.ravel()])
        times = grid * hop
        votes = _changes(chords, times, np.median(np.diff(times)))
        # Doubling needs actual harmonic arrivals between existing pulses.
        # Tripling needs frequent changes, as in one chord per waltz bar.
        if factor == 2:
            between = votes[1::2].sum()
            plausible = between >= 4 and between >= 0.4 * votes.sum()
        else:
            plausible = votes.sum() >= max(5, len(frames) * 0.5)
        counts = (3, 4) if factor == 2 else (3,)
        locked = plausible and any(
            votes[i::n].sum() >= 0.7 * votes.sum()
            for n in counts for i in range(n)
        )
        if not locked and not (factor == 2 and bpm < 68):
            continue
        if onset is None:
            onset = mix_onset()
        mean = onset.mean()
        # Retain support for very slow instrumental recordings without labels.
        if factor == 2 and bpm < 68 and onset[indices].mean() > 1.6 * mean:
            return grid, factor
        attacks = np.maximum.reduce([onset.take(indices + d, mode="clip") for d in (-1, 0, 1)])
        if locked and np.all(np.median(attacks, axis=0) > 1.25 * mean):
            return grid, factor
    return frames, 1


def repair_tail(frames, onset, factor):
    # trim=False can force a pulse onto the very last sample and squeeze
    # the two preceding intervals. Only extend the prior tempo if the
    # displaced pulse is unsupported and the predicted one has an attack.
    if len(frames) < 9 * factor or frames[-1] != len(onset) - 1:
        return frames
    pulses = frames[::factor]
    period = np.median(np.diff(pulses[-9:-2]))
    if np.max(np.diff(pulses[-3:])) >= 0.9 * period:
        return frames
    candidate = int(round(pulses[-3] + period))
    if candidate >= len(onset) or onset[pulses[-2]] > onset.mean():
        return frames
    if onset[candidate - 1 : candidate + 2].max() < 1.5 * onset.mean():
        return frames
    tail = pulses[-3] + np.arange(1, 2 * factor + 1) * period / factor
    tail = np.rint(tail).astype(int)
    return np.r_[frames[: -2 * factor], tail[tail < len(onset)]]


def _vote(evidence, count):
    # Each window contains whole bars for both candidate meters. A loud
    # opening, solo or fill gets at most one window's influence.
    windows = []
    for start in range(0, len(evidence), 24):
        part = evidence[start : start + 24]
        if len(part) < 12:
            continue
        bars = part[: len(part) // count * count].reshape(-1, count, part.shape[1])
        mean = bars.mean(axis=1, keepdims=True)
        # A floor keeps sparse changes from overwhelming continuous cues.
        relative = (bars - mean) / (0.4 + mean)
        windows.append(np.clip(relative, -1, 1.5).mean(axis=0))
    return np.mean(windows, axis=0)


def _phases(evidence, weights, count):
    """Permit a persistent new bar alignment after a splice or a lost beat."""
    size = len(evidence) // count
    if size < 16:
        return None
    bars = evidence[: size * count].reshape(size, count, -1)
    mean = bars.mean(axis=1, keepdims=True)
    scores = np.clip((bars - mean) / (0.4 + mean), -1, 1.5) @ weights
    # A fill or a single loud chord cannot pay the cost of a reset.
    path = best_path(scores, 12.0 * (1 - np.eye(count)))
    if np.all(path == path[0]):
        return None
    return np.repeat(np.r_[path, path[-1]], count)[: len(evidence)]


def estimate(mix, drums, bass, other, chords, beats):
    if len(beats) < 12:
        return None, []
    times = np.asarray(beats)
    period = np.median(np.diff(times))
    harmony = _spectrum(mix if other is None else other, times, period)
    kick = _spectrum(drums, times, period) if drums is not None else (
        harmony if other is None else _spectrum(mix, times, period)
    )
    # Low-end emphasis avoids rewarding a sharp snare on two and four.
    low = np.linalg.norm(kick[:, : round(155 * kick.shape[1] / (SR / 20))], axis=1)
    features = [
        _changes(chords, times, period),
        _novelty(harmony),
        low,
    ]
    weights = [1.5, 0.85, 0.8]
    if bass is not None:
        features.append(_novelty(_spectrum(bass, times, period)))
        weights.append(1.1)
    evidence = np.column_stack(features)
    # Robust per-channel scaling. Do not amplify a single anomalous hit.
    scale = np.percentile(evidence, 90, axis=0)
    scale[0] = 1
    scale[1:] = np.maximum(scale[1:], 0.05)
    evidence = np.clip(evidence / scale, 0, 1.5)
    options = []
    for count in (3, 4):
        phases = _phases(evidence, weights, count)
        aligned = evidence
        if phases is not None:
            # Score each complete bar relative to its local beat one.
            aligned = evidence.copy()
            n = len(times) // count * count
            i = np.arange(n)
            aligned[:n] = evidence[i - i % count + (i + phases[:n]) % count]
        scores = _vote(aligned, count) @ weights
        best, second = np.sort(scores)[-2:][::-1]
        phase = int(scores.argmax())
        positions = (np.arange(len(times)) - phase) % count
        indices = np.flatnonzero(positions == (0 if phases is None else phases))
        options.append((best, best - second, count, indices))
    (strength, margin, count, indices), runner = sorted(options, reverse=True)
    if strength < 0.16 or margin < 0.065 or strength < 1.15 * runner[0]:
        return None, []

    # trim=False keeps time through silence. Do not call a silent count-in
    # bar one. Retain its pulses so the player can show the entire pickup.
    energy = np.array([
        np.max(np.abs(mix[max(0, int((t - 0.06) * SR)) : int((t + 0.18) * SR)]), initial=0)
        for t in times
    ])
    audible = np.flatnonzero(energy > max(1e-5, np.percentile(energy, 90) * 0.05))
    if not len(audible):
        return None, []
    # A cut can put two bar starts inside one count-sized window. Resolve
    # the short measure on the side with the stronger unused accent.
    extras = []
    for i in np.flatnonzero(np.diff(indices) > count):
        candidates = np.array([indices[i] + count, indices[i + 1] - count])
        extras.append(candidates[(evidence[candidates] @ weights).argmax()])
    if extras:
        indices = np.sort(np.r_[indices, extras])
    return f"{count}/4", [beats[i] for i in indices if i >= audible[0]]
