"""Refine the fused path using independent pitch and bass observations."""

from collections import Counter
from itertools import pairwise

import numpy as np
from scipy.ndimage import gaussian_filter1d

from .arrangement import runs, sequence

MAJOR = ("", "7", "maj7", "add9", "9", "maj9")
MINOR = ("m", "m7", "m9")


def eleventh(a, b, root, quality, high, chroma, midi, heads, dt, low=None):
    """Name the colour after decoding so the trained class indices stay fixed."""
    if (b - a) * dt < 0.55 or quality not in MAJOR + MINOR + ("sus4",):
        return quality
    minor = quality in MINOR
    third = (root + (3 if minor else 4)) % 12
    fourth = (root + 5) % 12
    band = high[a:b]
    notes = chroma[a:b]
    # Keep a sus4 resolution or a passing melody note out of the chart.
    # Require the third and fourth together, with a persistent upper voice
    # in one octave (MIDI columns start at C1, column 24 is C3).
    together = (notes[:, third] > 0.1) & (band[:, fourth] > 0.045)
    if (
        together.mean() < 0.55
        or band[:, third].mean() < 0.055
        or band[:, fourth].mean() < 0.07
        or notes[:, fourth].mean() < 0.22
    ):
        return quality
    peaks = midi[a:b]
    level = np.maximum(peaks.max(1, keepdims=True), 1e-6)
    held = (peaks[:, 24 + fourth :: 12] > 0.24 * level).mean(0).max()
    # A clean sustained voicing can be more informative than a model trained
    # on full arrangements. Require all four voices at once for this override.
    core = notes[:, [root, third, fourth, (root + 7) % 12]]
    outside = (root + np.array([1, 4 if minor else 3, 6, 8, 9])) % 12
    clear = (
        (core.min(1) > 0.23).mean() > 0.85
        and held > 0.90
        and notes[:, outside].max(1).mean() < 0.1
    )
    supported = False
    if heads is not None and not clear:
        triads, bass, _, _, extension, _ = heads
        block = 12 if minor else 0
        prob = triads[a:b, 1 + block + root]
        if quality == "sus4":
            prob = prob + triads[a:b, 25 + root]
        if prob.mean() < 0.6:
            return quality
        supported = extension[a:b, 1].mean() > 0.25
        if not supported and bass[a:b, 1 + root].mean() < 0.7:
            return quality
    if not (supported or clear) and low is not None and low[a:b, root].mean() < 0.5:
        return quality
    if not (supported or clear) and band[:, third].mean() < 0.09 and not minor:
        return quality
    if held < (0.65 if supported else 0.9):
        return quality

    # A strong seventh can be lost when the base decoder picks a triad.
    # Require it to ring alongside the fourth before inferring it here.
    def sustained(interval):
        pc = (root + interval) % 12
        return ((band[:, pc] > 0.09) & (notes[:, pc] > 0.25) & together).mean() > 0.75

    if minor:
        return "m11" if quality != "m" or sustained(10) else quality
    if quality in ("maj7", "maj9") or sustained(11):
        return "maj11"
    if quality in ("7", "9") or sustained(10):
        return "11"
    return "add11"


def restore_roots(path, pedal, scores, cost, high, low, root_vote, bass, vocab, dt):
    """Revisit a fused hold if the independent acoustic path finds a change."""
    roots = np.array([r for r, _ in vocab] + [-1])
    local = sequence(scores, cost)
    old = roots[path]
    known = Counter(path[a] for a, _ in runs(path))
    for a, b in runs(local):
        state = local[a]
        r = roots[state]
        if r < 0 or (b - a) * dt < 0.48 or (pedal[a:b] >= 0).any():
            continue
        # Trim small boundary offsets between the two decodes.
        original = path[(a + b) // 2]
        ix = np.flatnonzero(path[a:b] == original)
        left, right = ix[0], b - a - 1 - ix[-1]
        if (left + right) * dt > 0.2 or (b - a - left - right) * dt < 0.48:
            continue
        a, b = a + left, b - right
        if roots[original] < 0 or np.any(path[a:b] != original):
            continue
        # Reject timing disagreements around an already decoded change.
        if r in old[max(0, a - 6) : b + 6]:
            continue
        if high[a:b, r].mean() < 0.12 or low[a:b, r].mean() < 0.30:
            continue
        if (scores[a:b, state] - scores[a:b, original]).mean() < 0.09:
            continue
        vote = root_vote[a:b, r]
        # Replacing most of an existing short event needs independent
        # support in the bass. An interior split needs a stronger root vote.
        margin = round(0.2 / dt)
        isolated = (
            a >= margin
            and b + margin <= len(path)
            and path[a - margin] != original
            and path[b + margin - 1] != original
        )
        if vote.mean() < 0.35 and not (
            isolated and vote.mean() >= 0.2 and bass[a:b, r].mean() > 0.75
        ):
            continue
        if isolated:
            while a and path[a - 1] == original and pedal[a - 1] < 0:
                a -= 1
            while b < len(path) and path[b] == original and pedal[b] < 0:
                b += 1
        # A held fourth sometimes spans the resolution. Locate the turn
        # with the triad head and keep the harmonically stable tail.
        if vocab[state][1] == "sus4":
            vote = root_vote[a:b, r]
            plain = vocab.index((r, ""))
            if known[plain] < 2 or vote[0] < 0.5:
                continue
            turn = np.flatnonzero(vote < root_vote[a:b, roots[original]])
            if not len(turn) or min(turn[0], b - a - turn[0]) * dt < 0.5:
                continue
            b = a + turn[0]
            state = plain
        elif not isolated and (b - a) * dt < 0.8:
            continue
        path[a:b] = state
        pedal[a:b] = r


def walking_bass(path, pedal, high, low, presence, bass, vocab, dt):
    """Recover repeated descending walks that a root-only decode can miss."""
    # Learn walking-bass patterns from unambiguous appearances in this take.
    examples = Counter()
    for a, b in runs(path * 16 + pedal):
        if path[a] == len(vocab) or b == len(path) or path[b] == len(vocab):
            continue
        root, quality = vocab[path[a]]
        if pedal[a] >= 0 and pedal[a] != root:
            examples[root, pedal[a], vocab[path[b]][0]] += 1

    for a, b in runs(path):
        state = path[a]
        if state == len(vocab) or (b - a) * dt < 0.45 or (pedal[a:b] >= 0).any():
            continue
        root, quality = vocab[state]

        # Short descending steps may be labelled as a new major chord.
        # Require the same inversion leading to the same destination twice
        # elsewhere and no clear third of the putative new chord.
        if a and b < len(path) and path[a - 1] < len(vocab) and path[b] < len(vocab):
            prev = vocab[path[a - 1]][0]
            nxt = vocab[path[b]][0]
            if (
                quality == ""
                and (b - a) * dt < 1
                and examples[prev, root, nxt] >= 2
                and (prev - root) % 12 in (1, 2)
                and (root - nxt) % 12 in (1, 2)
                and high[a:b, (root + 4) % 12].mean() < 0.08
                and bass[a:b, root].mean() > 0.45
            ):
                path[a:b] = path[a - 1]
                pedal[a:b] = root
                continue

        if b < len(path) and path[b] < len(vocab) and (b - a) * dt > 1.3:
            nxt = vocab[path[b]][0]
            # A walk down into the next chord can include a non-triad bass.
            # Demand a repeated example plus evidence at the end of this hold.
            for step in (1, 2):
                passing = (root - step) % 12
                if (passing - nxt) % 12 not in (1, 2) or examples[
                    root, passing, nxt
                ] < 2:
                    continue
                # Locate the attack within the last second. Keep a minimum
                # duration so a single passing note cannot create an event.
                start = b - round(1 / dt)
                strength = (
                    bass[start:b, passing]
                    + presence[start:b, passing]
                    + low[start:b, passing]
                )
                active = np.flatnonzero(gaussian_filter1d(strength, 1.5) > 0.8)
                if not len(active) or (b - start - active[0]) * dt < 0.35:
                    continue
                tail = slice(start + active[0], b)
                if high[tail, passing].mean() < 0.10:
                    continue
                if bass[tail, passing].mean() > 0.55 or (
                    presence[tail, passing].mean() > 0.35
                    and low[tail, passing].mean() > 0.25
                ):
                    pedal[tail] = passing
                    break


def bass_motion(path, pedal, high, low, presence, bass, root_vote, vocab, shapes, dt):
    """Track sustained chord tones, rejecting quick arpeggios and weak tails."""
    evidence = gaussian_filter1d(0.45 * low + 0.35 * bass + 0.2 * presence, 1.5, axis=0)
    for a, b in runs(path):
        state = path[a]
        if state == len(vocab) or (b - a) * dt < 0.45:
            continue
        root, quality = vocab[state]
        if (pedal[a:b] >= 0).any():
            # The stem can faithfully trace a fast root-third-fifth riff.
            # Keep one symbol if both model heads hold the root throughout.
            if (
                pedal[a] == root
                and (pedal[a:b] >= 0).all()
                and root_vote[a:b, root].mean() > 0.85
                and bass[a:b, root].mean() > 0.8
            ):
                pedal[a:b] = root
            continue
        tones = (np.array(shapes[quality]) + root) % 12
        # Use the separated stem where it exists, and allow a strong first
        # inversion from the full mix model during a bass-free introduction.
        p = bass[a:b].mean(0)
        note = int(p.argmax())
        if (
            note != root
            and note in tones
            and root_vote[a:b, root].mean() > 0.65
            and (
                (p[note] > 0.48 and low[a:b, note].mean() > 0.5)
                or (
                    p[note] > 0.73
                    and high[a:b, note].mean() > 0.08
                    and low[a:b].sum(1).mean() < 0.1
                )
            )
        ):
            pedal[a:b] = note
            continue
        if (b - a) * dt < 1.2:
            continue
        pitch = evidence[a:b].argmax(1)
        accepted = []
        for i, j in runs(pitch):
            n = pitch[i]
            u, v = a + i, a + j
            if n not in tones or (v - u) * dt < 0.75:
                continue
            if low[u:v, n].mean() < 0.50:
                continue
            if bass[u:v, n].mean() < 0.45 and not (
                accepted and accepted[0][2] != root and presence[u:v, n].mean() > 0.8
            ):
                continue
            accepted.append((u, v, n))
        if (
            len(accepted) >= 2
            and len({n for _, _, n in accepted}) >= 2
            # Bridge short fills only. A longer hole can hide a genuine
            # inversion above the stem tracker's upper frequency limit.
            and all(
                (right[0] - left[1]) * dt <= 0.5 for left, right in pairwise(accepted)
            )
            and sum(v - u for u, v, _ in accepted) > 0.68 * (b - a)
            and (accepted[0][0] - a) * dt < 0.35
            and (b - accepted[-1][1]) * dt < 0.8
            and (accepted[0][2] != root or accepted[-1][2] != root)
            and root_vote[a:b, root].mean() > 0.55
        ):
            start = a
            for k, (_, v, n) in enumerate(accepted):
                end = (v + accepted[k + 1][0]) // 2 if k + 1 < len(accepted) else b
                pedal[start:end] = n
                start = end


def restore_links(path, pedal, low, presence, heads, vocab, dt):
    """Look for a short, recurring middle chord at an apparent direct change."""
    roots = np.array([r for r, _ in vocab] + [-1])[path]
    vote = heads[0][:, 1:].reshape(len(path), 6, 12).sum(1)
    bass = heads[1][:, 1:]
    examples = {}
    for a, b in runs(roots):
        if not a or b == len(path) or (b - a) * dt > 1.25:
            continue
        left, mid, right = roots[a - 1], roots[a], roots[b]
        if (
            min(left, mid, right) < 0
            or len({left, mid, right}) < 3
            or (pedal[a:b] >= 0).any()
        ):
            continue
        examples.setdefault((left, right), []).append((path[(a + b) // 2], b - a))

    margin = round(0.35 / dt)
    for a, b in runs(roots):
        if not a or roots[a] < 0 or roots[a - 1] < 0:
            continue
        prior = examples.get((roots[a - 1], roots[a]), [])
        if len(prior) < 2:
            continue
        state, count = Counter(n for n, _ in prior).most_common(1)[0]
        if count <= len(prior) / 2:
            continue
        r = vocab[state][0]
        # Limit the search to a short interval straddling the boundary.
        # Check both mix estimates and the lowest observed pitches.
        size = min(round(0.8 / dt), int(np.median([d for _, d in prior])))
        if size * dt < 0.35:
            continue
        best = 0
        winner = None
        for u in range(max(margin, a - size), min(a, b - size - margin) + 1):
            v = u + size
            if (
                (pedal[u:v] >= 0).any()
                or np.any(path[u - margin : a] != path[a - 1])
                or np.any(path[a : v + margin] != path[a])
            ):
                continue
            support = [
                vote[u:v, r].mean(),
                bass[u:v, r].mean(),
                low[u:v, r].mean(),
                presence[u:v, r].mean(),
            ]
            if min(support[:2]) < 0.25 or min(support[2:]) < 0.15:
                continue
            score = sum(support)
            if score > best:
                winner, best = (u, v), score
        if winner:
            u, v = winner
            path[u:v] = state
            pedal[u:v] = r
            # Avoid a sliver of seventh or added colour before the same
            # triad continues. Preserve a change between major and minor.
            end = v
            while end < b and (end - v) * dt < 0.6 and path[end] == path[v]:
                end += 1
            if end < b and (end - v) * dt < 0.6 and (pedal[v:end] < 0).all():
                before, after = vocab[path[v]][1], vocab[path[end]][1]
                if any(
                    before in family and after in family for family in (MAJOR, MINOR)
                ):
                    path[v:end] = path[end]


def recover(
    path, pedal, scores, cost, high, low, presence, heads, vocab, shapes, dt, original
):
    roots = heads[0][:, 1:].reshape(len(path), 6, 12).sum(1)
    bass = heads[1][:, 1:]
    # The upper notes of a ninth can form a convincing triad on the fifth.
    # Retain the initial ninth if it explains that triad AND the bass.
    for a, b in runs(path):
        state = original[(a + b) // 2]
        if state == len(vocab) or path[a] == len(vocab) or (pedal[a:b] >= 0).any():
            continue
        root, quality = vocab[state]
        upper, kind = vocab[path[a]]
        if quality not in ("9", "m9", "maj9") or (upper - root) % 12 != 7:
            continue
        if (
            all((i + 7) % 12 in shapes[quality] for i in shapes[kind])
            and (original[a:b] == state).mean() > 0.8
            and roots[a:b, root].mean() > 0.65
            and bass[a:b, root].mean() > 0.65
            and low[a:b, root].mean() > 0.4
        ):
            path[a:b] = state
            pedal[a:b] = root
    restore_roots(path, pedal, scores, cost, high, low, roots, bass, vocab, dt)
    walking_bass(path, pedal, high, low, presence, bass, vocab, dt)
    bass_motion(path, pedal, high, low, presence, bass, roots, vocab, shapes, dt)
