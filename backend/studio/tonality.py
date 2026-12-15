"""Soft key and chord progression priors derived from one recording."""

import numpy as np
from scipy.special import softmax

from .arrangement import sequence

# Share the display's key profiles with the decoder. Rows 0..11 are major
# and 12..23 are minor, both starting with C.
_WEIGHTS = np.array(
    [
        [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
        [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    ]
)
_CENTERED = _WEIGHTS - _WEIGHTS.mean(1, keepdims=True)
_CENTERED /= np.linalg.norm(_CENTERED, axis=1, keepdims=True)
PROFILES = np.stack([np.roll(row, i) for row in _CENTERED for i in range(12)])

_MAJOR = {0: "", 2: "m", 4: "m", 5: "", 7: "", 9: "m", 11: "dim"}
_MINOR = {0: "m", 2: "dim", 3: "", 5: "m", 7: "", 8: "", 10: ""}


def key_weights(chroma, centers, dt):
    """Blend a centered 32-second neighborhood with the whole recording."""
    radius = round(16 / dt)
    sums = np.vstack([np.zeros(12), np.cumsum(chroma, axis=0, dtype=float)])
    left = np.maximum(0, centers - radius)
    right = np.minimum(len(chroma), centers + radius + 1)
    local = (sums[right] - sums[left]) / (right - left)[:, None]
    profile = 0.8 * local + 0.2 * chroma.mean(0)
    profile -= profile.mean(1, keepdims=True)
    # Don't amplify a nearly flat spectrum into a confident key.
    scale = np.maximum(np.linalg.norm(profile, axis=1, keepdims=True), 0.18)
    return softmax(9 * (profile @ PROFILES.T) / scale, axis=1)


def chord_prior(vocab):
    """Relative preferences, never exclusions. Allow V and v in minor."""
    weights = np.zeros((24, len(vocab)))
    for key in range(24):
        scale = _MAJOR if key < 12 else _MINOR
        for i, (root, quality) in enumerate(vocab):
            degree = (root - key) % 12
            if degree not in scale:
                continue
            kind = scale[degree]
            weight = {0: 1.0, 5: 0.8, 7: 0.85}.get(degree, 0.6)
            if kind == "dim":
                weight = 0.2
            if quality == kind or (
                degree == 7 and (quality == "7" or (key >= 12 and quality == "m"))
            ):
                weights[key, i] = weight
            elif (kind == "m" and quality == "m7") or (
                kind == "" and quality in ("maj7", "add9", "6", "7")
            ):
                weights[key, i] = 0.7 * weight
            else:
                weights[key, i] = 0.4 * weight
    return weights


def transition_costs(roots):
    """Score directed root moves, backing off to musical intervals.

    Repeated frames and changes of quality on one root count only once.
    The first occurrence earns no repetition bonus. A rest (index 12)
    breaks the progression and keeps the original silence cost.
    """
    steps = roots[np.r_[True, roots[1:] != roots[:-1]]]
    counts = np.zeros((13, 13))
    np.add.at(counts, (steps[:-1], steps[1:]), 1)
    repeated = np.clip((counts[:12, :12] - 1) / 4, 0, 1)
    # Indexed by ascending semitones. Favor a descending fifth (V to I)
    # and its reverse. All jumps remain available, even in a new key.
    intervals = np.array([0, 1, 0.5, 0.75, 0.75, -0.3, 1, 0.05, 0.75, 0.75, 0.5, 1])
    notes = np.arange(12)
    movement = intervals[(notes[None, :] - notes[:, None]) % 12]
    costs = np.zeros_like(counts)
    costs[:12, :12] = 0.325 * movement + 0.30 * (1 - repeated)
    np.fill_diagonal(costs, 0)
    return costs


def refine(path, scores, cost, chroma, vocab, dt):
    """Decode again with tonal context. Keep the acoustic scores for review."""
    roots = np.array([r for r, _ in vocab] + [12])[path]
    if len(path) * dt < 8 or len(np.unique(roots[roots != 12])) < 3:
        return path.copy()

    # Estimate keys twice a second, then combine all 24 hypotheses. The
    # strongest possible preference is 0.14 per frame, less when uncertain.
    step = max(1, round(0.5 / dt))
    keys = key_weights(chroma, np.arange(0, len(path), step), dt)
    strength = np.clip((keys.max(1, keepdims=True) - 0.1) / 0.75, 0, 1)
    bias = 0.14 * strength * (keys @ chord_prior(vocab))
    bias -= bias.max(1, keepdims=True)
    adjusted = scores.copy()
    for start, row in zip(range(0, len(path), step), bias):
        adjusted[start : start + step, :-1] += row
    return sequence(adjusted, cost, transitions=transition_costs(roots))
