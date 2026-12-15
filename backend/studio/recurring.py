"""Find short chords hidden inside extended labels in repeating passages."""

import numpy as np
from scipy.ndimage import uniform_filter1d

from .arrangement import runs, sequence, unit
from .changes import shares


def neighbors(upper, bass, chroma, dt):
    """Two other occurrences of the surrounding phrase, with a bounded lag search."""
    step = max(1, round(0.10 / dt))
    hop = step * dt
    features = np.hstack(
        [
            np.sqrt(weight) * unit(band[::step])
            for band, weight in ((upper, 0.35), (bass, 0.30), (chroma, 0.35))
        ]
    )
    # Compare a neighborhood around each frame, rather than pairing single
    # notes. Both matches may precede the last occurrence or follow the first.
    width = round(4.5 / hop)
    lags = np.arange(round(3 / hop), min(len(features), round(18 / hop)))
    if not len(lags):
        return None
    similarity = np.zeros((2 * len(lags), len(features)), np.float32)
    for i, lag in enumerate(lags):
        dot = (features[:-lag] * features[lag:]).sum(1)
        mean = uniform_filter1d(dot, width, mode="constant")
        similarity[i, lag:] = mean
        similarity[i + len(lags), :-lag] = mean

    offsets = np.r_[-lags, lags]
    first = offsets[similarity.argmax(0)]
    # Adjacent offsets of the same strum must not count as two repetitions.
    similarity[abs(offsets[:, None] - first) < round(2 / hop)] = 0
    second = offsets[similarity.argmax(0)]
    confidence = similarity.max(0).repeat(step)[: len(chroma)]
    delta = np.stack([first, second]).repeat(step, axis=1)[:, : len(chroma)]
    index = np.arange(len(chroma)) + delta * step
    confidence[((index < 0) | (index >= len(chroma))).any(0)] = 0
    return confidence, index.clip(0, len(chroma) - 1)


def root_scores(scores, upper, bass, chroma):
    # Quality changes are cheap ways to explain adjacent harmonies with a
    # single seventh. Decode roots first, retaining the best quality per root.
    acoustic = scores[:, :-1].reshape(len(scores), 12, -1).max(2)
    harmony = upper + 0.65 * np.roll(upper, -7, axis=1)
    fifth = np.roll(bass, -7, axis=1)
    bottom = bass + 0.65 * fifth + 2 * np.minimum(bass, fifth)
    return acoustic + 0.42 * harmony + 0.20 * bottom + 0.20 * chroma


def supported(note, old, shape, upper, bass, mix, seconds):
    fifth = (note + 7) % 12
    if (
        bass[note] + bass[fifth] < 0.30
        or mix[note] < 0.24
        or max(upper[note], upper[fifth]) < 0.14
    ):
        return False
    if seconds >= 0.5:
        return True
    # For a quick pickup, require both notes in the bass register and
    # the original shape. This excludes a single passing bass tone.
    return (
        (note - old) % 12 in shape
        and (fifth - old) % 12 in shape
        and min(bass[note], bass[fifth]) >= 0.15
        and mix[fifth] >= 0.32
    )


def recover(path, pedal, scores, high, low, chroma, vocab, shapes, dt):
    """Refine ambiguous holds in place. Never cross a rest or a bass override."""
    extended = np.array([len(shapes[q]) >= 4 for _, q in vocab] + [False])
    if not (extended[path] & (pedal < 0)).any():
        return
    upper, bass = shares(high), shares(low)
    matches = neighbors(upper, bass, chroma, dt)
    if matches is None:
        return
    confidence, index = matches
    local = root_scores(scores, upper, bass, chroma)
    peers = local[index].mean(0)
    pooled = 0.5 * (local + peers)
    proposal = sequence(pooled, np.full(len(path), 0.68))

    # Fix all intervals before editing so a repair cannot seed another.
    original = path.copy()
    boundary = (np.diff(original) != 0) | (np.diff(pedal) != 0)
    cuts = np.r_[0, np.flatnonzero(boundary) + 1, len(path)]
    roots = np.array([r for r, _ in vocab])
    for a, b in runs(proposal):
        seconds = (b - a) * dt
        if seconds < 0.32 or confidence[a:b].mean() < 0.72:
            continue
        state = original[a]
        if not extended[state] or pedal[a] >= 0:
            continue
        pos = np.searchsorted(cuts, a, side="right")
        left, right = cuts[pos - 1], cuts[pos]
        if b > right:
            continue
        old, quality = vocab[state]
        note = proposal[a]
        # Repetition can resolve ambiguity but cannot supply a missing
        # note by itself. Both the local recording and peers must agree.
        if (
            note == old
            or (local[a:b, note] - local[a:b, old]).mean() < 0.08
            or (peers[a:b, note] - peers[a:b, old]).mean() < 0.12
            or (pooled[a:b, note] - pooled[a:b, old]).mean() < 0.14
        ):
            continue
        if not supported(
            note,
            old,
            shapes[quality],
            upper[a:b].mean(0),
            bass[a:b].mean(0),
            chroma[a:b].mean(0),
            seconds,
        ):
            continue

        # Return to unpooled audio for the voicing. Prefer a simple triad
        # when the new span alone has little evidence for extra notes.
        evidence = scores[a:b, :-1].mean(0)
        new = np.where(roots == note, evidence, -np.inf).argmax()
        triads = [vocab.index((note, kind)) for kind in ("", "m")]
        triad = max(triads, key=evidence.__getitem__)
        if evidence[new] - evidence[triad] < 0.06:
            new = triad
        # Preserve existing boundaries near either edge of the phrase.
        tolerance = min(seconds, 0.48)
        start = left if (a - left) * dt < tolerance else a
        end = right if (right - b) * dt < tolerance else b
        if start == 0 and end == len(path):
            continue
        path[start:end] = new
