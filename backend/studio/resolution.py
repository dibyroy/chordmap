"""Recover short resolutions and verify ambiguous voicings against the recording."""

from collections import Counter

import numpy as np

from .arrangement import runs
from .changes import shares


def recover(path, pedal, scores, chroma, high, low, vocab, dt, *, mix_presence=None):
    """Only use unmodified spans as evidence. No inferred chord gets to vote."""
    if len(path) * dt < 3:
        return
    original = path.copy()
    roots = np.array([r for r, _ in vocab] + [-1])
    notes = roots[original]
    index = {chord: i for i, chord in enumerate(vocab)}
    upper, lower = shares(high), shares(low)
    energy = np.stack((high.sum(1), low.sum(1)), axis=1)
    floor = np.percentile(energy, 85, axis=0) * 0.002
    spans = list(runs(original * 16 + pedal))
    registers = Counter()
    transitions = Counter()
    for a, b in spans:
        if notes[a] < 0 or (b - a) * dt < 0.45:
            continue
        registers[vocab[original[a]]] += 1
        if a and b < len(path):
            transitions[notes[a - 1], notes[a], notes[b]] += 1

    for a, b in spans:
        seconds = (b - a) * dt
        if notes[a] < 0 or seconds < 0.45:
            continue
        # Percussion and vocal-only passages can still produce a confident
        # normalized chroma vector. Check absolute stem energy before using it.
        if mix_presence is None and seconds >= 0.55 and (energy[a:b].mean(0) < floor).all():
            path[a:b] = len(vocab)
            pedal[a:b] = -1
            continue
        root, kind = vocab[original[a]]
        if kind not in ("sus2", "sus4", "7"):
            continue
        u = np.roll(upper[a:b].mean(0), -root)
        bass = np.roll(lower[a:b].mean(0), -root)
        fit = scores[a:b].mean(0)
        before = notes[a - 1] if a else -1
        after = notes[b] if b < len(path) else -1
        repeats = transitions[before, root, after]
        fifth, fourth = (root + 7) % 12, (root + 5) % 12
        chosen = None
        # A quiet bass stem has unreliable normalized pitches. The original
        # mix can still corroborate ii–V motion with a sustained low fifth.
        supports_fifth = (
            bass[7] > 0.35 if mix_presence is None
            else bass[7] > 0.18 and mix_presence[a:b, fifth].mean() > 0.28
        )
        if (
            kind == "sus4"
            and after == root
            and before >= 0
            and repeats >= 2
            and registers[fifth, "m7"]
            and supports_fifth
            and u[7] > 0.13
            and max(u[3], u[4]) < 0.07
            and seconds > 0.5
            and pedal[a] in (-1, fifth)
        ):
            # The ii of a ii–V can sound like V-sus over the bass of ii.
            chosen = (fifth, "m7")
        elif mix_presence is not None or pedal[a] >= 0:
            continue
        elif (
            kind == "sus4"
            and repeats >= 2
            and before != fourth
            and registers[fourth, ""] >= 3
            and bass[5] > 0.15
            and u[5] > 0.12
            and seconds >= 1.3
        ):
            # V-sus and I-sus2 contain the same notes. Check for an
            # established tonic recurring over alternating root and fifth.
            chosen = (fourth, "")
        elif (
            kind == "7"
            and repeats >= 2
            and before == fifth
            and vocab[original[a - 1]][1] in ("m", "m7")
            and after == (root + 10) % 12
            and u[4] < 0.10
            and u[10] > 0.10
            and fit[index[root, "m7"]] >= fit[original[a]] - 0.10
        ):
            # Repeated minor motion to the flat seventh, without a strong
            # major third or the expected dominant resolution.
            chosen = (root, "m7")
        elif (
            kind == "sus2"
            and u[4] > 0.08
            and u[4] >= u[3] + 0.02
            and u[0] > 0.10
            and u[4] + u[7] > 0.10
            and registers[root, ""] >= 2
        ):
            chosen = (root, "add9" if u[2] > 0.12 else "")
        if chosen and fit[index[chosen]] >= fit[original[a]] - 0.24:
            path[a:b] = index[chosen]

    if mix_presence is not None:
        return

    # Look for a missing resolution between two retained chords. Only
    # consider transitions that recur in full at least twice elsewhere.
    intervals = list(runs(notes))
    triples = Counter(
        (notes[a - 1], notes[a], notes[b])
        for a, b in intervals[1:-1]
        if (b - a) * dt >= 0.30
    )
    guard = max(1, round(0.32 / dt))
    for (left, cut), (_, right) in zip(intervals, intervals[1:]):
        before, after = notes[cut - 1], notes[cut]
        note = (before + 5) % 12
        if min(before, after) < 0 or triples[before, note, after] < 2:
            continue
        candidates = []
        for direction in (-1, 1):
            for frames in range(guard, round(1.2 / dt)):
                a, b = sorted((cut, cut + direction * frames))
                if a - left < guard or right - b < guard:
                    break
                if (pedal[a:b] >= 0).any() or (original[a:b] != path[a:b]).any():
                    break
                u, bass = upper[a:b].mean(0), lower[a:b].mean(0)
                mix = chroma[a:b, note].mean()
                if (
                    bass[note] < 0.12
                    or bass[note] + bass[before] < 0.46
                    or u[note] < 0.105
                    or u[before] < 0.09
                    or mix < 0.21
                ):
                    continue
                fit = scores[a:b, :-1].mean(0)
                best = np.where(roots[:-1] == note, fit, -np.inf).argmax()
                margin = fit[best] - fit.max()
                if margin < -0.06:
                    continue
                strength = margin + 0.15 * (u[note] + u[before]) + 0.13 * mix + 0.1 * bass[note]
                candidates.append((strength, a, b, best))
        if not candidates:
            continue
        _, a, b, best = max(candidates)
        # Reject the whole proposal if its strongest window is a passing
        # tone or a suspension. Do not trim it until a weaker window passes.
        u, bass = upper[a:b].mean(0), lower[a:b].mean(0)
        # An instantaneous attack can dominate the average. Require
        # concurrent evidence through most of the proposed chord.
        sustained = (upper[a:b, note] > 0.09) & (lower[a:b, note] > 0.1)
        if (
            sustained.mean() < 0.65
            or bass[note] + bass[before] < 0.70
            or min(bass[note], bass[before]) < 0.15
            or min(u[note], u[before]) < 0.14
            or vocab[best][1].startswith("sus")
        ):
            continue
        triads = (index[note, ""], index[note, "m"])
        path[a:b] = max(triads, key=lambda state: scores[a:b, state].mean())
