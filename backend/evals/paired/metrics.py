"""Untimed chart agreement, and separate measurements for human-timed labels."""

import itertools
from collections import Counter
from functools import lru_cache
from math import isfinite
from operator import eq

from .sheet import REST, SYMBOL, canonical, root, tokens

TOLERANCE = 0.2
# These pairs are symmetric but intentionally not transitive. A plain
# triad leaves the seventh unspecified. A7 and Amaj7 disagree on it.
EXTENSIONS = {
    "": {"6", "7", "maj7", "add9", "9", "maj9"},
    "m": {"m6", "m7", "m9"},
    "7": {"9"},
    "maj7": {"maj9"},
    "m7": {"m9"},
}


@lru_cache(maxsize=4096)
def close_enough(left, right):
    """Allow compatible extensions only over the same root and bass."""
    a, b = canonical(left), canonical(right)
    if a == b:
        return True
    if REST in (a, b):
        return False
    r, q, bass = SYMBOL.fullmatch(a).groups()
    s, k, bottom = SYMBOL.fullmatch(b).groups()
    if r != s or (bass or r) != (bottom or s):
        return False
    return q == k or k in EXTENSIONS.get(q, ()) or q in EXTENSIONS.get(k, ())


def alignment(left, right, reward):
    """Monotone one-to-one pairing with gaps. Two score rows and byte traceback."""
    n, m = len(left), len(right)
    if (n + 1) * (m + 1) > 16_000_000:
        raise ValueError("Too many tokens for alignment. Check for a malformed chart")
    back = [bytearray(m + 1)]
    prev = [0] * (m + 1)
    for a in left:
        row = [0]
        way = bytearray(m + 1)
        for j, b in enumerate(right, 1):
            diagonal = prev[j - 1] + reward(a, b)
            best = max(diagonal, prev[j], row[-1])
            way[j] = 1 if diagonal == best else 2 if prev[j] == best else 3
            row.append(best)
        back.append(way)
        prev = row
    pairs = []
    i, j = n, m
    while i or j:
        code = back[i][j] if i and j else 2 if i else 3
        pairs.append((i - 1 if code != 3 else None, j - 1 if code != 2 else None))
        i -= code != 3
        j -= code != 2
    return pairs[::-1]


def edits(ref, pred, matches=eq):
    # Minimize edits first, then prefer exact matches among tied paths.
    k = 1 + min(len(ref), len(pred))
    pairs = alignment(ref, pred, lambda a, b: k * (1 + matches(a, b)) + (a == b))
    return [
        (
            i,
            j,
            "extra"
            if i is None
            else "missing"
            if j is None
            else "same"
            if ref[i] == pred[j]
            else "close"
            if matches(ref[i], pred[j])
            else "different",
        )
        for i, j in pairs
    ]


def groups(seq, roots=False):
    last = None
    for i, value in enumerate(seq):
        symbol = root(value) if roots else value
        if symbol != REST and symbol != last:
            yield i, symbol
        last = symbol


def sequence(positions, events, roots=False, *, matches=eq):
    ref = list(groups([p.symbol for p in positions], roots))
    pred = list(groups([e["symbol"] for e in events], roots))
    pairs = edits([x[1] for x in ref], [x[1] for x in pred], matches)
    counts = Counter(op for _, _, op in pairs)
    diff = sum(counts[k] for k in ("missing", "extra", "different"))
    details = []
    for i, j, op in pairs:
        if op in ("same", "close"):
            continue
        p = positions[ref[i][0]] if i is not None else None
        details.append(
            {
                "section": p.section if p else None,
                "row": p.row if p else None,
                "reference": ref[i][1] if p else None,
                "heard": pred[j][1] if j is not None else None,
                "time": events[pred[j][0]]["start"] if j is not None else None,
                "status": op,
            }
        )
    return {
        "similarity": 1 - diff / max(len(ref), len(pred)),
        "reference": len(ref),
        "predicted": len(pred),
        "counts": dict(counts),
        "errors": details,
    }


def lyrics(ref, words):
    hyp = [(token, w) for w in words for token, _, _ in tokens(w["text"])]
    pairs = edits(ref, [t for t, _ in hyp])
    matched = {i: hyp[j][1] for i, j, kind in pairs if kind == "same"}
    errors = [
        {
            "index": i,
            "reference": ref[i] if i is not None else None,
            "heard": hyp[j][0] if j is not None else None,
            "time": hyp[j][1]["start"] if j is not None else None,
            "status": kind,
        }
        for i, j, kind in pairs
        if kind != "same"
    ]
    return matched, errors


def placements(sheet, matched, events):
    # Printed chord changes anchored to actual letters. Don't attach gap or
    # instrumental changes to the nearest word. They still enter sequence scores.
    changes = [
        sheet.positions[i] for i, _ in groups([p.symbol for p in sheet.positions])
    ]
    positions = [p for p in changes if p.word is not None]
    candidates = [(e, root(e["symbol"])) for e in events if e["symbol"] != REST]
    size = 1 + min(len(positions), len(candidates))
    unit = 1_000_000 * size

    def reward(p, candidate):
        word = matched.get(p.word)
        event, name = candidate
        if not word or name != root(p.symbol):
            return -1
        distance = max(0, word["start"] - event["start"], event["start"] - word["end"])
        if distance > TOLERANCE + 1e-9:
            return -1
        # Maximize roots, then exact symbols, acceptable extensions and proximity.
        return (
            unit * size**2
            + unit * size * (p.symbol == event["symbol"])
            + unit * close_enough(p.symbol, event["symbol"])
            - round(distance * 1e6)
        )

    rows = []
    for i, j in alignment(positions, candidates, reward):
        if i is None:
            continue
        p = positions[i]
        w = matched.get(p.word)
        e = candidates[j][0] if j is not None else None
        status = (
            "word mismatch"
            if not w
            else "no close root"
            if not e
            else "exact"
            if e["symbol"] == p.symbol
            else "close enough"
            if close_enough(p.symbol, e["symbol"])
            else "bass mismatch"
            if e["symbol"].split("/")[0] == p.symbol.split("/")[0]
            else "quality mismatch"
        )
        during = [
            a["symbol"]
            for a in events
            if w and a["start"] < w["end"] and a["end"] > w["start"]
        ]
        rows.append(
            {
                "section": p.section,
                "row": p.row,
                "column": p.column,
                "reference": p.symbol,
                "word": sheet.words[p.word],
                "word_index": p.word,
                "time": w["start"] if w else None,
                "end": w["end"] if w else None,
                "onset": e["start"] if e else None,
                "heard": e["symbol"] if e else None,
                "during": during,
                "status": status,
            }
        )
    return rows


def read_lab(path):
    """Contiguous, independent [start, end) labels in sounding pitch."""
    labels = []
    for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            a, b, s = line.split()
            start, end = float(a), float(b)
            if not (isfinite(end) and 0 <= start < end) or (
                labels and abs(start - labels[-1][1]) > 1e-6
            ):
                raise ValueError()
            symbol = canonical(s)
        except ValueError:
            raise ValueError(
                f"Invalid .lab row {i}. Use contiguous start end chord rows"
            ) from None
        if labels and labels[-1][2] == symbol:
            labels[-1] = (labels[-1][0], end, symbol)
        else:
            labels.append((start, end, symbol))
    if not labels:
        raise ValueError("Empty .lab reference")
    return labels


def timed(labels, events, duration):
    from studio.benchmark import boundary_f1

    start, end = labels[0][0], labels[-1][1]
    if end > duration + 0.05 or labels[-1][0] >= duration:
        raise ValueError(".lab timestamps exceed the decoded recording")
    end = min(end, duration)
    exact = close = roots = 0.0
    for a, b, s in labels:
        for e in events:
            length = max(0, min(end, b, e["end"]) - max(a, e["start"]))
            if not length:
                continue
            close += length * close_enough(s, e["symbol"])
            exact += length * (s == e["symbol"])
            roots += length * (root(s) == root(e["symbol"]))
    expected = [a for a, _, _ in labels[1:]]
    predicted = [
        e["start"]
        for prev, e in itertools.pairwise(events)
        if start < e["start"] < end and e["symbol"] != prev["symbol"]
    ]
    return {
        "timed_close": close / (end - start),
        "timed_exact": exact / (end - start),
        "timed_root": roots / (end - start),
        "boundary_f1": boundary_f1(predicted, expected, TOLERANCE)
        if expected
        else None,
    }


def score(sheet, analysis, labels=None, score_lyrics=True):
    events = [dict(e, symbol=canonical(e["symbol"])) for e in analysis["chords"]]
    close = sequence(sheet.positions, events, matches=close_enough)
    full = sequence(sheet.positions, events)
    roots = sequence(sheet.positions, events, True)
    metrics = {
        "close_sequence": close["similarity"],
        "symbol_sequence": full["similarity"],
        "root_sequence": roots["similarity"],
    }
    counts = {
        "markings": len(sheet.positions),
        "words": len(sheet.words),
        "detected": len(events),
    }
    result = {
        "metrics": metrics,
        "counts": counts,
        "close": close,
        "symbols": full,
        "roots": roots,
    }
    if sheet.words and score_lyrics:
        matched, errors = lyrics(sheet.words, analysis["words"])
        metrics["wer"] = len(errors) / len(sheet.words)
        rows = placements(sheet, matched, events)
        result.update(placements=rows, lyric_errors=errors)
        counts.update(
            word_errors=len(errors),
            anchors=len(rows),
            matched=sum(row["time"] is not None for row in rows),
            near_root=sum(row["heard"] is not None for row in rows),
            near_close=sum(row["status"] in ("exact", "close enough") for row in rows),
            near_exact=sum(row["status"] == "exact" for row in rows),
        )
        if rows:
            metrics.update(
                anchor_coverage=counts["matched"] / len(rows),
                anchor_root=counts["near_root"] / len(rows),
                anchor_close=counts["near_close"] / len(rows),
                anchor_exact=counts["near_exact"] / len(rows),
            )
    if labels:
        metrics.update(timed(labels, events, analysis["duration"]))
        counts["timed_seconds"] = (
            min(labels[-1][1], analysis["duration"]) - labels[0][0]
        )
    return result
