"""Resolve uncertain chord qualities and bass motion within a recording."""

import numpy as np

from .arrangement import runs
from .changes import shares
from .tonality import key_weights


def refine(path, pedal, scores, chroma, upper, presence, vocab, dt):
    """Check thirds, then revisit relative triads over recurring bass lines."""
    band = shares(upper)
    if len(path) * dt < 3:
        return
    spans = list(runs(path * 16 + pedal))
    centers = np.array([(a + b) // 2 for a, b in spans])
    keys = key_weights(chroma, centers, dt)
    minor = np.zeros((len(spans), 12), bool)
    for i, (a, b) in enumerate(spans):
        if path[a] < len(vocab) and pedal[a] < 0 and (b - a) * dt >= 0.55:
            r, q = vocab[path[a]]
            minor[i, r] = q in ("m", "m7", "m9", "m6")

    for i, (a, b) in enumerate(spans):
        if path[a] == len(vocab) or pedal[a] >= 0 or (b - a) * dt < 0.45:
            continue
        root, kind = vocab[path[a]]
        if kind not in ("sus2", "sus4", "", "7"):
            continue
        trim = min((b - a) // 6, round(0.10 / dt))
        part = band[a + trim : b - trim]
        weights = np.roll(part.mean(0), -root)
        local = scores[a:b, :-1].mean(0)
        if kind.startswith("sus"):
            # A suspension omits the third. A sustained third in the
            # accompaniment can distinguish an added note from a suspension.
            third = 4 if weights[4] > weights[3] else 3
            quality = "" if third == 4 else "m"
            candidate = vocab.index((root, quality))
            if (
                weights[third] >= 0.095
                and weights[third] > 2 * weights[7 - third]
                and (part[:, (root + third) % 12] > 0.065).mean() >= 0.45
                and local[candidate] >= local[path[a]] - 0.10
                and weights[0] + weights[7] >= 0.23
            ):
                if kind == "sus2" and not quality and weights[2] >= 0.12:
                    candidate = vocab.index((root, "add9"))
                path[a:b] = candidate
            continue

        # In a minor passage, a strong fifth and very little third can
        # leave a default major label. Insist on independent evidence
        # of this minor chord nearby and protect clear major thirds.
        candidate = vocab.index((root, "m" + kind))
        nearby = abs(centers - centers[i]) * dt <= 24
        if (
            keys[i].argmax() == root + 12
            and keys[i, root + 12] > 0.40
            and minor[nearby, root].any()
            and weights[0] + weights[7] > 0.35
            and weights[4] < 0.08
            and local[candidate] >= local[path[a]] - 0.135
        ):
            path[a:b] = candidate

    walks(path, pedal, scores, chroma, band, presence, vocab, dt)


def walks(path, pedal, scores, chroma, upper, presence, vocab, dt):
    """Use repeated descending bass lines to distinguish relative triads."""
    intervals = list(runs(path * 16 + pedal))
    known = {}
    pending = []
    for i in range(1, len(intervals) - 1):
        a, b = intervals[i]
        if (b - a) * dt > 1.25 or (b - a) * dt < 0.4:
            continue
        if len(vocab) in (path[a - 1], path[a], path[b]):
            continue
        prev, q = vocab[path[a - 1]]
        root, kind = vocab[path[a]]
        after = vocab[path[b]][0]
        note = (prev - 2) % 12
        if q != "m" or (note - after) % 12 not in (1, 2):
            continue
        context = (prev, note, after)
        if root == prev and kind == q and pedal[a] == note:
            known[context] = known.get(context, 0) + 1
        elif pedal[a] < 0 and root == (prev + 3) % 12 and kind in ("", "6", "maj7"):
            pending.append((a, b, context))
    for a, b, context in pending:
        if known.get(context, 0) < 2:
            continue
        prev, note, _ = context
        seventh = vocab.index((prev, "m7"))
        # The relative major shares the third and fifth. Require the
        # previous root to remain audible under the moving bass.
        if (
            presence[a:b, note].mean() >= 0.65
            and chroma[a:b, prev].mean() > 0.16
            and upper[a:b, note].mean() > 0.2
            and scores[a:b, seventh].mean() > scores[a:b, path[a]].mean() - 0.08
        ):
            path[a:b] = vocab.index((prev, "m"))
            pedal[a:b] = note
