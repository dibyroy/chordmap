"""Track a changing pulse from local repetition and timed audio attacks."""

from itertools import pairwise

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter, uniform_filter1d

from .audio import SR


def best_path(scores, penalty):
    """Maximize local evidence minus the cost of changing state."""
    values = scores[0]
    back = []
    for row in scores[1:]:
        options = values[:, None] - penalty
        back.append(options.argmax(axis=0))
        values = row + options.max(axis=0)
    states = [values.argmax()]
    for step in reversed(back):
        states.append(step[states[-1]])
    return np.array(states[::-1])


def profile(onset, hop, bpm):
    # Measure repetition over several beat spacings in overlapping windows.
    # No extrapolation from time zero, even late in a long performance.
    centers = np.arange(0, len(onset), round(2 / hop))
    width = round(8 / hop)
    bpms = np.arange(55, 196)
    lags = (60 / (bpms * hop))[:, None] * np.arange(1, 5)
    rows = []
    for i in centers:
        x = onset[max(0, i - width) : i + width].astype(float)
        x -= x.mean()
        corr = np.correlate(x, x, mode="full")[len(x) - 1 :]
        corr /= max(1e-8, corr[0])
        rows.append(
            np.interp(lags, np.arange(len(corr)), corr) @ [1, 0.85, 0.45, 0.7] / 3
        )
    scores = np.array(rows)
    # A mild tempo prior discourages half/double-time flips. Cap the
    # transition cost so a cut can switch tempos in one step.
    delta = np.abs(np.log(bpms[:, None] / bpms))
    penalty = np.minimum(0.60, delta * 7) + delta * 0.55
    states = best_path(scores - 0.36 * np.log(bpms / bpm) ** 2, penalty)
    tempi = bpms[states]
    support = scores[np.arange(len(states)), states]
    confident = tempi[support >= 0.15]
    if len(confident) < max(12, 0.45 * len(tempi)):
        return None
    # Reject transient fills and small fluctuations in the local estimate.
    lo, hi = np.percentile(confident, [10, 90], method="nearest")
    if hi < lo * 1.05:
        return None
    return centers * hop, tempi


def _normalize(x, hop):
    mean = uniform_filter1d(x, round(8 / hop))
    return np.minimum(6, x / np.maximum(mean, max(1e-7, mean.mean() * 0.12)))


def _attacks(onset, hop, drums, bass, chords):
    # Move the spectral flux peak back one analysis frame. Low-frequency
    # attacks and root changes can resolve a loud offbeat in the drums.
    signal = _normalize(np.r_[onset[1:], 0], hop)
    step = round(SR * hop)
    for track, weight in ((drums, 0.8), (bass, 0.35)):
        if track is None:
            continue
        frames = track[: len(track) // step * step].reshape(-1, step)
        energy = np.sqrt(np.mean(frames**2, axis=1))
        flux = np.maximum(0, np.diff(energy, prepend=0))
        signal[: len(flux)] += weight * _normalize(flux, hop)
    changes = np.zeros_like(signal)
    for a, b in pairwise(chords):
        if a["root"] and b["root"] and a["root"] != b["root"]:
            changes[min(round(b["start"] / hop), len(changes) - 1)] = 1
    width = 0.035 / hop
    signal += 8 * width * np.sqrt(2 * np.pi) * gaussian_filter1d(changes, width)
    return signal


def _curve(times, tempi, attacks, hop):
    # A sliding window straddles a splice. Locate the attack supported by
    # the old spacing on its left and the new spacing on its right. A linear
    # ramp across a hard cut can add a spurious beat just before the join.
    frames = np.arange(len(attacks))
    local = np.interp(frames * hop, times, tempi)
    changes = times.copy()

    def support(where, period):
        locations = where[:, None] + np.arange(1, 5) * period
        return np.interp(locations, frames, attacks, left=0, right=0).mean(axis=1)

    for i in np.flatnonzero(abs(np.diff(tempi)) >= 6) + 1:
        left, right = tempi[i - 1 : i + 1]
        middle = (times[i] + times[i - 1]) / (2 * hop)
        where = np.arange(
            max(0, round(middle - 5 / hop)), min(len(frames), round(middle + 5 / hop))
        )
        previous = 60 / (hop * left)
        following = 60 / (hop * right)
        score = (
            np.sqrt(support(where, -previous) * support(where, following))
            + 0.2 * attacks[where]
        )
        peak = where[(score / (1 + ((where - middle) * hop / 5) ** 2)).argmax()]
        # The interval ending at the splice still belongs to the old song.
        split = peak + min(previous, following) / 2
        local[where] = np.where(where < split, left, right)
        changes[i] = peak * hop
    return local, changes


def _sections(times, tempi, beats):
    # Keep the fine-grained curve for tracking, but group small fluctuations
    # in the player. Tie each seek target to an actual beat.
    smooth = median_filter(tempi, size=5, mode="nearest")
    indices = [0]
    for i, bpm in enumerate(smooth):
        if abs(bpm - smooth[indices[-1]]) >= 2.5:
            indices.append(i)
    result = []
    for i, j in pairwise([*indices, len(smooth)]):
        start = 0 if i == 0 else float(beats[np.abs(beats - times[i]).argmin()])
        bpm = int(np.median(smooth[i:j]))
        if result and (start <= result[-1]["start"] or bpm == result[-1]["bpm"]):
            continue
        result.append({"start": start, "bpm": bpm})
    return result


def follow(onset, hop, bpm, drums, bass, chords, duration):
    if duration < 36 or not bpm:
        return None
    curve = profile(onset, hop, bpm)
    if curve is None:
        return None
    import librosa

    times, tempi = curve
    attacks = _attacks(onset, hop, drums, bass, chords)
    local, changes = _curve(times, tempi, attacks, hop)
    _, frames = librosa.beat.beat_track(
        onset_envelope=attacks, sr=22050, bpm=local, tightness=250, trim=False
    )
    grid = frames * hop
    grid = grid[grid < duration - 2 * hop].round(4)
    if len(grid) < 24:
        return None
    sections = _sections(changes, tempi, grid)
    if len(sections) > 1:
        return grid.tolist(), sections
