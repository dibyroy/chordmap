"""Check for a dominant and its resolution inside a repeated held chord."""

from collections import Counter

import numpy as np

from .arrangement import runs
from .changes import shares


def recover(path, pedal, scores, chroma, high, low, vocab, dt):
    """Split only original spans. A new label cannot confirm another edit."""
    if len(path) * dt < 5:
        return
    original = path.copy()
    roots = np.array([r for r, _ in vocab] + [-1])[original]
    index = {pair: i for i, pair in enumerate(vocab)}
    spans = list(runs(original * 16 + pedal))
    upper, bass, mix = map(shares, (high, low, chroma))
    landings = Counter()
    phrases = Counter()
    for a, b in spans:
        if not a or (b - a) * dt < 0.45 or min(roots[a - 1], roots[a]) < 0:
            continue
        if pedal[a] >= 0 or pedal[a - 1] >= 0:
            continue
        before, root = roots[a - 1], roots[a]
        landings[before, original[a]] += 1
        if b < len(path) and roots[b] >= 0 and pedal[b] < 0:
            phrases[before, root, roots[b]] += 1

    for a, b in spans:
        if b == len(path) or pedal[a] >= 0 or pedal[b] >= 0 or roots[a] < 0:
            continue
        root, quality = vocab[original[a]]
        seconds = (b - a) * dt
        # Avoid counting a new change when the opening fifth continues
        # unchanged. Keep any evidence for a major or minor third.
        power = index[root, "5"]
        if quality == "" and original[b] == power and seconds >= 0.6:
            band = upper[a:b].mean(0)
            fifth = (root + 7) % 12
            if (
                min(band[root], band[fifth]) > 0.20
                and band[root] + band[fifth] > 0.80
                and max(band[(root + 3) % 12], band[(root + 4) % 12]) < 0.07
                and scores[a:b, power].mean() >= scores[a:b, original[a]].mean()
            ):
                path[a:b] = power
            continue
        if not a or pedal[a - 1] >= 0 or not 1.3 <= seconds <= 4.5:
            continue
        before, after = roots[a - 1], roots[b]
        if min(before, after) < 0:
            continue
        # I and a suspended V share two notes. Infer the local tonic from
        # the IV approach and check for both major chords elsewhere.
        tonic = (before + 7) % 12
        dominant = (tonic + 7) % 12
        home = index[tonic, ""]
        away = index[dominant, ""]
        if (
            original[a] not in (home, index[dominant, "sus4"])
            or after in (tonic, dominant)
            or phrases[before, tonic, after] < 2
            or landings[dominant, home] < 2
            or not landings[tonic, away]
        ):
            continue
        cut = _arrival(
            upper[a:b], bass[a:b], mix[a:b], scores[a:b], tonic, dominant, home, away, dt
        )
        if cut is not None:
            path[a : a + cut] = away
            path[a + cut : b] = home


def _arrival(upper, bass, mix, scores, tonic, dominant, home, away, dt):
    """Require a sustained dominant followed by a locally supported tonic."""
    size = min(round(0.70 / dt), len(bass) // 3)
    if size < 2:
        return None
    head, tail = slice(None, -size), slice(-size, None)
    fifth = (dominant + 7) % 12
    lead = bass[head, dominant]
    initial = scores[head].mean(0)
    if (
        lead.mean() < 0.40
        or (lead > 0.30).mean() < 0.45
        or lead.mean() < bass[head, tonic].mean() + 0.20
        or upper[head, dominant].mean() < 0.15
        or mix[head, dominant].mean() < 0.20
        or mix[head, fifth].mean() < 0.09
        or initial[away] < initial.max() - 0.19
    ):
        return None
    landing = scores[tail].mean(0)
    if landing[home] < landing.max() - 0.17:
        return None

    # With alternating bass the upper voice can resolve first. Require
    # sustained tonic support and a shift in the fit of the two triads.
    low = bass[tail, tonic]
    high = upper[tail, tonic]
    strong_bass = low.mean() > 0.46 and mix[tail, tonic].mean() > 0.15
    strong_upper = (
        high.mean() >= 0.20
        and (high > 0.15).mean() > 0.60
        and landing[home] > landing[away] + 0.035
        and landing[home] - landing[away] > initial[home] - initial[away] + 0.04
        and upper[tail, fifth].mean() < 0.10
        and mix[tail, tonic].mean() > 0.10
    )
    if not (strong_bass or strong_upper):
        return None
    edges = np.flatnonzero(low > 0.45 if low.mean() >= 0.25 else high > 0.25)
    if not len(edges) or (size - edges[0]) * dt < 0.32:
        return None
    return len(bass) - size + edges[0]
