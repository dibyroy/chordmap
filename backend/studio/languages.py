"""Language selection from vocal-rich excerpts. Never splice the ASR timeline."""

import re
import unicodedata
from collections import Counter
from itertools import groupby

import numpy as np

# The common multilingual Whisper vocabulary (Cantonese needs a newer
# tokenizer). Keep discovery available offline without importing any models.
# fmt: off
CODES = [
    "af", "am", "ar", "as", "az", "ba", "be", "bg", "bn", "bo", "br",
    "bs", "ca", "cs", "cy", "da", "de", "el", "en", "es", "et", "eu",
    "fa", "fi", "fo", "fr", "gl", "gu", "ha", "haw", "he", "hi", "hr",
    "ht", "hu", "hy", "id", "is", "it", "ja", "jw", "ka", "kk", "km",
    "kn", "ko", "la", "lb", "ln", "lo", "lt", "lv", "mg", "mi", "mk",
    "ml", "mn", "mr", "ms", "mt", "my", "ne", "nl", "nn", "no", "oc",
    "pa", "pl", "ps", "pt", "ro", "ru", "sa", "sd", "si", "sk", "sl",
    "sn", "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "th",
    "tk", "tl", "tr", "tt", "uk", "ur", "uz", "vi", "yi", "yo", "zh",
]
# fmt: on
MODES = {"auto", "mixed", "instrumental", *CODES}


def normalized(text):
    # Python's \w discards vowel signs, viramas and other combining marks.
    # Keep them when comparing independently recognized words.
    return "".join(
        c
        for c in unicodedata.normalize("NFC", text.casefold())
        if unicodedata.category(c)[0] in "LMN" or c == "_"
    )


def excerpts(signal):
    """Rank 30 s windows by active time. Cap loud peaks, ignore long intros."""
    sr = 16000
    n = len(signal) // sr
    if n <= 30:
        if n > 0:
            yield signal
        return
    level = np.sqrt((signal[: n * sr].reshape(n, sr) ** 2).mean(axis=1))
    cap = max(float(np.percentile(level, 75)), 0.15 * level.max(), 1e-5)
    activity = np.clip(level / cap - 0.09, 0, 1)
    weight = np.convolve(activity, np.ones(30), mode="valid")
    minimum = max(2.0, 0.5 * weight.max())
    for _ in range(3):
        i = int(weight.argmax())
        if weight[i] < minimum:
            return
        yield signal[i * sr : (i + 30) * sr]
        weight[max(0, i - 29) : i + 30] = 0


def detect(model, signal, warnings, *, compare=None):
    """Check more than one passage before accepting an uncertain first vote."""
    scores = Counter()
    picks = []
    samples = []
    for clip in excerpts(signal):
        code, probability, probs = model.detect_language(audio=clip)
        picks.append(code)
        samples.append(clip)
        scores.update(dict(probs))
        if (len(picks) == 1 and probability > 0.9) or (
            len(picks) == 2 and picks[0] == picks[1] and scores[code] >= 1.3
        ):
            break
    if not picks:
        return None  # Whisper can handle short recordings in its first window.
    best, total = scores.most_common(1)[0]
    if total / len(picks) < 0.55 or len(set(picks)) > 1:
        if compare and len(scores) > 1:
            # Limit the second pass to plausible alternatives. A weak vote
            # between related languages can produce a whole song of loops.
            candidates = [
                code for code, p in scores.most_common(2) if p >= total * 0.35
            ]
            if len(candidates) > 1:
                best = compare(candidates, samples[:2])
        warnings.append(
            "Language is uncertain. Reanalyze with a lyric language or Mixed languages."
        )
    return best


def looped(text):
    """Degenerate subword loops, not a real chorus repeated across bars."""
    return bool(re.search(r"(.{1,6})\1{7,}", text))


def repeated_fraction(words):
    """Long single-token runs, ignoring ordinary repeated lyrics."""
    runs = groupby(normalized(w["text"]) for w in words)
    counts = [sum(1 for _ in group) for token, group in runs if token]
    return sum(count for count in counts if count >= 9) / max(1, len(words))


def better_retry(original, retry):
    """A shorter or more varied hallucination is not sufficient evidence."""
    lexical = {normalized(w["text"]) for w in retry}
    return (
        len(retry) >= 0.65 * len(original)
        and len(lexical) >= len({normalized(w["text"]) for w in original}) * 0.85
        and repeated_fraction(retry) < repeated_fraction(original) / 2
        and np.mean([w["confidence"] or 0 for w in retry]) >= 0.55
    )


def repair_collapsed(words, first, end):
    """Share a local interval when Whisper stacked words at the same instant."""
    i = first
    while i < len(words):
        if words[i]["end"] > words[i]["start"]:
            i += 1
            continue
        start = words[i]["start"]
        j = i + 1
        while j < len(words) and words[j]["start"] <= start:
            j += 1
        right = words[j - 1]["end"]
        if right <= start:
            right = min(start + 0.35, words[j]["start"] if j < len(words) else end)
        if right <= start and i > first:
            i -= 1
            start = words[i]["start"]
        if right <= start:
            del words[i:j]
            continue
        step = (right - start) / (j - i)
        for k in range(i, j):
            words[k].update(
                start=start + (k - i) * step,
                end=start + (k + 1 - i) * step,
                alignment="estimated",
            )
            words[k].pop("letters", None)
        i = j


def _quality(segments):
    """Require distinct, timed lexical evidence. Confidence alone rewards loops."""
    total = 0
    valid = []
    for segment in segments:
        tokens = segment.words or []
        total += len(tokens)
        if segment.avg_logprob < -1.25 or segment.no_speech_prob > 0.85:
            continue
        for word in tokens:
            text = normalized(word.word)
            if (
                word.end > word.start
                and any(c.isalpha() for c in text)
                and not looped(text)
                and "\ufffd" not in word.word
            ):
                valid.append((text, word.probability))
    if not valid:
        return 0.0
    distinct = len({text for text, _ in valid})
    evidence = min(1.0, distinct / 6, distinct * 3 / len(valid))
    return evidence * sum(p for _, p in valid) / total


def compare_languages(model, candidates, clips, progress):
    """Use the same vocal excerpts and decoding settings for both languages."""
    scores = {}
    for code in candidates:
        values = []
        for clip in clips:
            if progress:
                progress("Transcribing vocals · checking language", None)
            segments, _ = model.transcribe(
                clip,
                task="transcribe",
                language=code,
                beam_size=2,
                temperature=0,
                condition_on_previous_text=False,
                word_timestamps=True,
            )
            values.append(_quality(segments))
        scores[code] = float(np.mean(values))
    first, second = candidates
    # When both decodes are comparable, Devanagari retains short vowels
    # that are usually unwritten in Urdu. Explicit language choices bypass us.
    if set(scores) == {"hi", "ur"} and scores["hi"] >= max(0.45, scores["ur"] - 0.10):
        return "hi"
    return second if scores[second] > scores[first] + 0.08 else first


def phrase_windows(signal, *, max_seconds=None):
    """Split on rests in a separated 16 kHz vocal. Keep absolute seconds.

    Group brief pauses inside a phrase. Give long interludes up to one
    second of context on each side without decoding the empty middle.
    """
    n = len(signal) // 1600
    duration = len(signal) / 16000
    if n < 120:
        return [0.0, duration]
    rms = np.sqrt((signal[: n * 1600].reshape(n, 1600) ** 2).mean(1))
    quiet = rms < max(0.001, 0.04 * np.percentile(rms, 90))
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    out = []
    start = 0.0
    for a, b in edges.reshape(-1, 2):
        if b - a < 12 or (b - a < 35 and a / 10 - start < 12):
            continue
        pad = min(1, (b - a) / 20)
        if a / 10 > start:
            out.extend((start, round(a / 10 + pad, 2)))
        start = round(b / 10 - pad, 2)
    if duration > start and not quiet[int(start * 10) :].all():
        out.extend((start, duration))
    out = out or [0.0, duration]
    if not max_seconds:
        return out
    # Dense scripts can exhaust the decoder before its 30-second audio
    # window ends. Prefer a local energy minimum to cutting through a note.
    bounded = []
    for a, b in zip(out[::2], out[1::2]):
        while b - a > max_seconds:
            left = round((a + 0.55 * max_seconds) * 10)
            right = round((a + max_seconds) * 10)
            cut = (left + int(rms[left:right].argmin()) + 0.5) / 10
            bounded.extend((a, cut))
            a = cut
        bounded.extend((a, b))
    return bounded
