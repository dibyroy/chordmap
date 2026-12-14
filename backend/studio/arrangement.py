"""Rescore harmony against independent instrumental stems.

The upper-register vote intentionally excludes most bass fundamentals and the
bright partials of distorted guitars. A pedal can support an unrelated chord.
All computations operate on the same frame grid as the primary decoder.
"""

from itertools import pairwise

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import resample_poly


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def runs(path):
    cuts = np.r_[0, np.flatnonzero(path[1:] != path[:-1]) + 1, len(path)]
    return pairwise(cuts)


def register(signal, low, high, rate, hop, *, extend=False):
    """Fold prominent, tuned peaks only. Keep one peak per note and frame."""
    x = resample_poly(signal, 1, 4)
    window = np.hanning(3072).astype("f")
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, 1536), 3072)[::hop]
    data = []
    for i in range(0, len(frames), 400):
        mag = abs(np.fft.rfft(frames[i : i + 400] * window, 8192))[:, :550]
        t, j = np.where(
            (mag[:, 1:-1] > mag[:, :-2])
            & (mag[:, 1:-1] > mag[:, 2:])
            & (mag[:, 1:-1] > mag.max(1)[:, None] * 0.09)
        )
        j += 1
        a, b, c = [mag[t, j + k] for k in (-1, 0, 1)]
        p = 69 + 12 * np.log2((j + 0.5 * (a - c) / (a - 2 * b + c)) * rate / 8192 / 440)
        data.append((t + i, p, b))
    t, p, b = map(np.concatenate, zip(*data))
    tune = np.angle(np.sum(b * np.exp(2j * np.pi * p))) / (2 * np.pi)
    p -= tune
    pitches = np.rint(p).astype(int)
    # High guitar voicings can straddle the top of the normal register.
    # Retain a little over an octave above the typical leading note.
    if extend:
        ix = (pitches >= low) & (pitches < high + 6)
        peaks = np.zeros(len(frames))
        np.maximum.at(peaks, t[ix], b[ix])
        leading = ix & (b == peaks[t])
        if leading.any():
            high = int(np.clip(np.median(pitches[leading]) + 15, high, high + 6))
    valid = (pitches >= low) & (pitches < high)
    w = b**1.3 * np.exp(-6 * (p - pitches) ** 2)
    mat = np.zeros((len(frames), high - low))
    np.maximum.at(mat, (t[valid], pitches[valid] - low), w[valid])
    return gaussian_filter1d(mat @ np.eye(12)[np.arange(low, high) % 12], 1.1, axis=0)


def sequence(scores, cost):
    """Max-sum path with one transition cost per frame, including silence."""
    back = np.empty_like(scores, dtype=np.int32)
    cur = scores[0].copy()
    states = np.arange(cur.size)
    for i in range(1, len(scores)):
        best = cur.argmax()
        change = cur[best] - cost[i]
        back[i] = np.where(cur >= change, states, best)
        cur = np.maximum(cur, change) + scores[i]
    out = np.empty(len(scores), int)
    out[-1] = cur.argmax()
    for i in range(len(out) - 1, 0, -1):
        out[i - 1] = back[i, out[i]]
    return out


def upper_path(band, pedal, floor):
    # A lone strong fifth of the pedal often belongs to the pedal chord.
    # Require the fifth's own supporting fifth to favor that alternative.
    x = unit(np.maximum(band - np.median(band, axis=1, keepdims=True), 0))
    fifth = np.roll(x, -7, axis=1)
    third = np.maximum(np.roll(x, -3, axis=1), np.roll(x, -4, axis=1))
    support = np.minimum(x, fifth)
    score = 0.38 * x + 0.66 * support + 0.18 * np.minimum(x, third)
    score[:, pedal] += 0.135 + 0.43 * fifth[:, pedal]
    score[:, (pedal + 5) % 12] += 0.35 * x[:, (pedal + 5) % 12]
    score[:, (pedal + 7) % 12] += support[:, (pedal + 7) % 12]
    level = band.sum(1)
    score *= np.clip(level[:, None] / floor - 0.5, 0, 1)
    # In the absence of new evidence, hold the prior chord until the attack.
    return sequence(score, 1.04 + np.clip(1 - level / floor, 0, 1))


def third_quality(weights, root, bass, prior):
    minor, major = weights[(root + 3) % 12], weights[(root + 4) % 12]
    if max(minor, major) > 0.08 and abs(minor - major) > 0.04:
        return "m" if minor > major else ""
    if (bass - root) % 12 in (3, 4):
        return "m" if (bass - root) % 12 == 3 else ""
    # Prefer a third heard elsewhere in this song over inventing a new one.
    if prior[root].max() >= 0.9 and abs(np.diff(prior[root])[0]) > 0.4:
        return ("", "m")[prior[root].argmax()]
    return "5"


def track_pedals(path, low, high, vocab, dt):
    """Require a stable bass and three distinct supported chord roots."""
    pedal = np.full(len(path), -1)
    smooth = gaussian_filter1d(np.sqrt(low), 6, axis=0)
    low_note = smooth.argmax(1)
    strength = unit(smooth).max(1)
    bass_floor = max(1e-6, 0.03 * np.percentile(smooth.sum(1), 85))
    floor = max(1e-6, 0.025 * np.percentile(high.sum(1), 90))
    attacks = high.sum(1)
    high = gaussian_filter1d(high, 2, axis=0)
    prior = np.zeros((12, 2))
    for l, r in runs(path):
        if path[l] == len(vocab):
            continue
        root, q = vocab[path[l]]
        if q in ("", "m", "7", "maj7", "m7", "add9", "6", "m6", "9", "m9", "maj9"):
            prior[root, int(q.startswith("m") and not q.startswith("maj"))] += (
                r - l
            ) * dt
    for l, r in runs(low_note):
        if (
            (r - l) * dt < 3
            or strength[l:r].mean() < 0.72
            or np.mean(smooth[l:r].sum(1) > bass_floor) < 0.78
        ):
            continue
        p = low_note[l]
        band = high[l:r]
        seq = upper_path(band, p, floor)
        candidates = []
        for i, j in runs(seq):
            root = seq[i]
            weights = band[i:j].mean(0)
            if weights.sum() < floor * 0.7 or (j - i) * dt < 0.25:
                continue
            weights /= weights.sum()
            if root != p and (
                weights[root] < 0.135
                or (
                    weights[(root + 7) % 12] < 0.08
                    and (p - root) % 12 != 7
                    and max(weights[(root + 3) % 12], weights[(root + 4) % 12]) < 0.11
                )
            ):
                continue
            quality = third_quality(weights, root, p, prior)
            candidates.append((i, j, root, quality))
        if len(candidates) < 3 or len({c[2] for c in candidates}) < 3:
            continue
        # A windowed spectrum starts to move before the actual attack.
        # If there is a dip between strums, use the rise of the new strum.
        edges = {}
        for i, j, root, q in candidates:
            pos = l + i
            level = attacks[pos : min(pos + 6, l + j)]
            if (
                len(level) >= 3
                and level[0] < 0.18 * level.max()
                and level.max() >= floor
            ):
                edges[i] = i + int(np.argmax(level >= 0.20 * level.max()))
        for i, j, root, q in candidates:
            idx = slice(l + edges.get(i, i), l + edges.get(j, j))
            if idx.stop - idx.start < 1:
                continue
            if root == p:
                # Retain extensions already present on the pedal itself.
                old = path[idx]
                keep = [vocab[n][1] for n in old if n < len(vocab) and vocab[n][0] == p]
                if (
                    keep
                    and len(keep) > 0.7 * len(old)
                    and (
                        len(old) * dt > 1.1
                        or any(k in ("7", "maj7", "m7") for k in keep)
                    )
                ):
                    q = max(dict.fromkeys(keep), key=keep.count)
            active = path[idx] != len(vocab)
            path[idx][active] = vocab.index((root, q))
            pedal[idx][active] = p
    return pedal


def repeated_profiles(intervals, low, high, dt):
    """Combine matching passages only when both stems and their neighbors agree."""
    fingerprints = []
    windows = []
    for a, b in intervals:
        half = (a + b) // 2
        # Around 650 ms of context on either side plus both halves.
        pad = round(0.65 / dt)
        spans = (
            (max(0, a - pad), max(a, 1)),
            (a, half),
            (half, b),
            (min(b, len(low) - 1), b + pad),
        )
        fingerprints.append(
            np.concatenate(
                [unit(x[l:r].mean(0)) for x in (high, low) for l, r in spans]
            )
        )
        windows.append(high[a:b].mean(0))
    if not intervals:
        return
    features = unit(np.stack(fingerprints))
    lengths = np.array([b - a for a, b in intervals])
    starts = np.array([a for a, b in intervals])
    for i, window in enumerate(windows):
        corr = features @ features[i]
        matches = np.flatnonzero(
            (corr > 0.95)
            & (abs(starts - starts[i]) * dt > 4)
            & (abs(lengths - lengths[i]) < lengths[i] * 0.25)
        )
        if len(matches) >= 2:
            neighbors = matches[np.argsort(-corr[matches])[:6]]
            yield 0.45 * window + 0.55 * np.mean(
                [windows[k] for k in neighbors], axis=0
            )
        else:
            yield window


def color_changes(path, override, low, high, vocab, dt):
    """Test the third and seventh against the accompaniment, independently of bass harmonics."""
    # Use sustained note shares. An isolated melodic spike is insufficient.
    upper = high / np.maximum(1e-6, high.sum(1, keepdims=True))
    bottom = low / np.maximum(1e-6, low.sum(1, keepdims=True))
    floor = 0.035 * np.percentile(high.sum(1), 85)
    intervals = [
        (a, b)
        for a, b in runs(path * 16 + override)
        if path[a] != len(vocab) and (b - a) * dt >= 0.65 and override[a] < 0
    ]
    for (a, b), p in zip(intervals, repeated_profiles(intervals, bottom, upper, dt)):
        root, q = vocab[path[a]]
        local = upper[a:b]
        if high[a:b].sum(1).mean() <= max(floor, 1e-7):
            continue
        bass = bottom[a:b].mean(0)
        bass_note = int(bass.argmax())
        # A step down underneath a ringing major chord can mimic an
        # unrelated maj7, especially when the bass's third harmonic leaks.
        if a > 0 and path[a - 1] < len(vocab):
            prev, quality = vocab[path[a - 1]]
            if (
                quality in ("", "maj7", "add9")
                and (bass_note - prev) % 12 == 11
                and bass[bass_note] > 0.48
                and p[prev] > 0.12
                and p[(prev + 4) % 12] > 0.075
                and p[(prev + 7) % 12] > 0.14
                and p[prev] + p[(prev + 4) % 12] + p[(prev + 7) % 12] > 0.44
            ):
                path[a:b] = vocab.index((prev, "maj7"))
                override[a:b] = bass_note
                continue
        if bass_note != root or bass[root] < 0.44:
            continue
        # A sustained upper triad over its fifth. Avoid mistaking sus4
        # for an inversion when the upper third is weak.
        above = (root + 5) % 12
        if (
            q in ("", "m", "sus4")
            and p[above] > 0.21
            and p[root] > 0.18
            and p[(above + 4) % 12] > 0.10
            and p[(root + 4) % 12] + p[(root + 3) % 12] < 0.08
            and p[(root + 7) % 12] < 0.15
        ):
            path[a:b] = vocab.index((above, ""))
            override[a:b] = root
            continue
        if q in ("", "m") and p[root] > 0.17 and p[(root + 7) % 12] > 0.11:
            seventh = local[:, (root + 10) % 12]
            if (
                seventh.mean() > 0.07
                and np.sum(seventh > 0.12) * dt > 0.35
                and p[(root + 11) % 12] < 0.055
            ):
                path[a:b] = vocab.index((root, q + "7"))
                continue
        if q not in ("", "m") or (b - a) * dt < 1.5:
            continue
        # Compare the amounts of sustained support for the two thirds.
        major, minor = local[:, (root + 4) % 12], local[:, (root + 3) % 12]
        first, second = (major, minor) if q == "" else (minor, major)
        evidence = gaussian_filter1d(first - second, 3)
        strong = np.flatnonzero(evidence > 0.08)
        weak = np.flatnonzero(evidence < -0.055)
        if not len(strong) or not len(weak):
            continue
        pivot = weak[0]
        if (
            pivot * dt < 0.52
            or (b - a - pivot) * dt < 0.62
            or (strong < pivot).sum() * dt < 0.35
            or len(weak) * dt < 0.36
            or second[pivot:].mean() < 0.035
            or second[pivot:].mean() < 2 * first[pivot:].mean()
        ):
            continue
        path[a + pivot : b] = vocab.index((root, "m" if q == "" else ""))
