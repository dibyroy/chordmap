"""Phrase boundaries from local pauses, repeated words and the beat grid."""

from collections import Counter, defaultdict
from difflib import SequenceMatcher

import numpy as np


def token(word):
    return word["text"].casefold().strip(".,!?;:।。，！？")


def lines(words, beats, tempo):
    """Minimize awkward breaks across the phrase instead of greedily wrapping."""
    if not words:
        return
    tokens = list(map(token, words))
    pairs = Counter(zip(tokens, tokens[1:]))
    times = np.array([w["start"] for w in words])
    beat = 60 / tempo if tempo else 0.5
    period = beat * (8 if beat < 0.53 else 4)
    grid = np.asarray(beats)
    if len(grid) > 8:
        # Prefer the beat spacing actually observed over a rounded BPM.
        period = float(np.median(np.diff(grid))) * (8 if beat < 0.53 else 4)
    costs = [0.0]
    previous = [0]
    for j, w in enumerate(words):
        w["line"] = False
        width = 0
        best = float("inf")
        cut = j
        for i in range(j, max(-1, j - 20), -1):
            width += len(words[i]["text"]) + 1
            if i < j and (width > 51 or times[i + 1] - words[i]["end"] > 1.3):
                break
            right = times[j + 1] if j + 1 < len(times) else w["end"]
            span = min(right, w["end"] + 0.65) - times[i]
            cost = (
                costs[i]
                + 1.8
                + 1.6 * (span / period - 1) ** 2
                + 0.002 * (width - 30) ** 2
            )
            if i == j:
                cost += 2
            if i:
                gap = times[i] - words[i - 1]["end"]
                cost -= min(0.9, max(0, gap)) * 2.35
                if words[i - 1]["text"][-1] in ".?!।。！？":
                    cost -= 1
                if tokens[i] and words[i]["text"][0].isupper():
                    cost -= 0.45
                # Favor a repeated opening, avoid cutting between its words.
                if i < j and pairs[tokens[i], tokens[i + 1]] >= 3:
                    cost -= min(1.65, 0.4 + 0.11 * pairs[tokens[i], tokens[i + 1]])
                if pairs[tokens[i - 1], tokens[i]] >= 3:
                    cost += 0.65
            if cost < best:
                best = float(cost)
                cut = i
        costs.append(best)
        previous.append(cut)
    end = len(words)
    while end:
        end = previous[end]
        words[end]["line"] = True


def refrains(words, chroma, dt):
    """Find long, separated runs of the same lyrics and accompaniment."""
    tokens = list(map(token, words))
    starts = [i for i, w in enumerate(words) if w["line"]]
    windows = defaultdict(list)
    result = {}
    for i in starts:
        if i + 12 > len(words):
            break
        t = words[i]["start"]
        phrase = tokens[i : i + 12]
        if len(set(phrase)) < 6 or words[i + 11]["end"] - t > 12:
            continue
        # Average the accompaniment over the first few seconds in four bins.
        x = chroma[round(t / dt) : round((t + 5) / dt)]
        if len(x) < 8:
            continue
        profile = np.stack([part.mean(0) for part in np.array_split(x, 4)])
        profile /= np.maximum(1e-7, np.linalg.norm(profile, axis=1, keepdims=True))
        history = windows[tuple(phrase[:2])]
        for prev, p in history[-20:]:
            if t - words[prev]["start"] < 14:
                continue
            if (p * profile).sum(1).mean() < 0.86:
                continue
            if SequenceMatcher(None, tokens[prev : prev + 12], phrase).ratio() < 0.83:
                continue
            if any(
                0 < abs(words[k]["start"] - words[prev]["start"]) < 12
                or abs(t - words[k]["start"]) < 12
                for k in result
            ):
                continue
            result[prev] = result[i] = "Refrain"
            break
        history.append((i, profile))
    return result
