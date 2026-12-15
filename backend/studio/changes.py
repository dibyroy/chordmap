"""Local checks for bass motion and attacks after progression decoding."""

import numpy as np
from scipy.ndimage import gaussian_filter1d

from .arrangement import runs


def shares(band):
    # Don't amplify silent stretches into votes.
    level = band.sum(1, keepdims=True)
    floor = max(1e-6, 0.04 * np.percentile(level, 85))
    return band / np.maximum(level, floor)


def recover(path, pedal, scores, upper, bass, vocab, dt):
    """Reopen a held chord only for a sustained, independently supported root."""
    roots = np.array([r for r, _ in vocab])
    # Intersect stable bass runs with the original chord boundaries. Don't
    # borrow frames across rests, pedal overrides or existing changes.
    pitch = gaussian_filter1d(bass, 1.5, axis=0).argmax(1)
    for left, right in runs(path * 16 + pedal):
        old = path[left]
        if old == len(vocab) or pedal[left] >= 0 or (right - left) * dt < 0.85:
            continue
        for i, j in runs(pitch[left:right]):
            a, b = left + i, left + j
            note = pitch[a]
            if note == roots[old] or (b - a) * dt < 0.40:
                continue
            if bass[a:b, note].mean() < 2 / 3:
                continue
            band = upper[a:b].mean(0)
            if band[note] < 0.16:
                continue
            local = scores[a:b, :-1].mean(0)
            new = np.where(roots == note, local, -np.inf).argmax()
            if local[new] - local[old] < 0.08 or local[new] < local.max() - 0.06:
                continue
            # A sustained flat seventh resolving down a fifth can distinguish
            # a dominant from the suspended chord suggested by the bass alone.
            seventh = vocab.index((note, "7"))
            if (
                (roots[old] - note) % 12 == 5
                and (right - b) * dt >= 0.4
                and band[(note + 10) % 12] > 0.12
                and local[seventh] >= local[new] - 0.06
                and local[seventh] > local[old] + 0.03
            ):
                new = seventh
            elif max(band[(note + k) % 12] for k in (3, 4, 7)) < 0.08:
                continue
            # Absorb uncertain edges without leaving a tiny sliver behind.
            start = left if i * dt < 0.35 else a
            end = right if (right - b) * dt < 0.35 else b
            path[start:end] = new


def bass_line(bass, band, root, shape, dt):
    """Require continuous support before splitting a held chord into inversions."""
    if len(bass) * dt < 1.1 or band[root] < 0.12:
        return None
    pitch = gaussian_filter1d(bass, 1.5, axis=0).argmax(1)
    if np.all(pitch == pitch[0]):
        return None
    for i, j in runs(pitch):
        note = pitch[i]
        if (
            (j - i) * dt < 0.55
            or (note - root) % 12 not in shape
            or bass[i:j, note].mean() < 0.72
        ):
            return None
    return pitch


def inversions(path, pedal, upper, bass, vocab, shapes, dt):
    """Preserve a held upper chord over a bass step or stable chord tone."""
    for a, b in runs(path * 16 + pedal):
        if path[a] == len(vocab) or pedal[a] >= 0 or (b - a) * dt < 0.42:
            continue
        root, quality = vocab[path[a]]
        band = upper[a:b].mean(0)
        line = bass_line(bass[a:b], band, root, shapes[quality], dt)
        if line is not None:
            pedal[a:b] = line
            continue
        bottom = bass[a:b].mean(0)
        note = int(bottom.argmax())
        if bottom[note] < 0.58:
            continue
        # In a descending line, a moving bass can be the only source of
        # a seventh. Keep the preceding triad when its notes still ring.
        if (
            a > 0
            and b < len(path)
            and (b - a) * dt <= 1.35
            and path[a - 1] < len(vocab)
            and path[b] < len(vocab)
        ):
            prev, q = vocab[path[a - 1]]
            following = vocab[path[b]][0]
            if (
                q in ("", "m")
                and (prev - note) % 12 in (1, 2)
                and (note - following) % 12 in (1, 2)
                and band[note] > 0.12
                and (root == prev or band[prev] > 0.06)
                # A clear new triad in root position takes precedence.
                and (root != note or max(band[(root + k) % 12] for k in (3, 4)) < 0.10)
                and sum(band[(prev + k) % 12] for k in shapes[q]) > 0.16
            ):
                path[a:b] = path[a - 1]
                pedal[a:b] = note
                continue
        if (
            note != root
            and (note - root) % 12 in shapes[quality]
            and bottom[note] >= 0.74
            and band[root] > 0.12
            and (b - a) * dt >= 0.60
        ):
            pedal[a:b] = note


def refine(path, pedal, scores, high, low, presence, vocab, shapes, dt):
    upper = shares(high)
    # Some arrangements have no separate bass instrument. Fall back to
    # the lowest salient note in the mix when the separator returns leakage.
    bass = presence if low is None else 0.60 * shares(low) + 0.40 * presence
    recover(path, pedal, scores, upper, bass, vocab, dt)
    inversions(path, pedal, upper, bass, vocab, shapes, dt)


def snap(events, harmony, bass, rate):
    """Find nearby attacks with short-window spectral flux, off the chord grid."""
    hop = round(0.005 * rate)
    width = 6 * hop
    window = np.hanning(width)
    for before, after in zip(events, events[1:]):
        if before["root"] is None or after["root"] is None:
            continue
        edge = before["end"]
        radius = min(0.14, (edge - before["start"]) / 3, (after["end"] - edge) / 3)
        steps = int(radius * rate / hop)
        center = round(edge * rate)
        start = center - (steps + 4) * hop
        end = center + (steps + 4) * hop
        if steps < 2 or start < 0 or end > len(harmony):
            continue
        strength = np.zeros(2 * steps + 1)
        for signal in (harmony, bass):
            if signal is None:
                continue
            frames = np.lib.stride_tricks.sliding_window_view(signal[start:end], width)
            mag = abs(np.fft.rfft(frames[::hop] * window))[:, 1:61]
            # Compare spectra 10 ms apart. Suppress near-silent windows
            # and steady tones, including small changes from beating.
            flux = np.maximum(mag[2:] - mag[:-2], 0).sum(1)
            level = mag.sum(1).max()
            if level > 1e-4:
                strength += flux / level
        offsets = np.arange(-steps, steps + 1) * hop / rate
        best = (strength * (1 - 0.5 * abs(offsets) / radius)).argmax()
        if strength[best] >= max(0.16, 3 * np.median(strength)):
            before["end"] = after["start"] = round(float(edge + offsets[best]), 4)
