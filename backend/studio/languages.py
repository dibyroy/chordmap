"""Language selection from vocal-rich excerpts. Never splice the ASR timeline."""

import unicodedata
from collections import Counter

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


def detect(model, signal, warnings):
    """Vote using Whisper's language distribution. Stop early on agreement."""
    scores = Counter()
    picks = []
    for clip in excerpts(signal):
        code, probability, probs = model.detect_language(audio=clip)
        picks.append(code)
        scores.update(dict(probs))
        if probability > 0.9 or (len(picks) == 2 and picks[0] == picks[1]):
            break
    if not picks:
        return None  # Whisper can handle short recordings in its first window.
    best, total = scores.most_common(1)[0]
    if total / len(picks) < 0.55 or len(set(picks)) > 1:
        warnings.append(
            "Language is uncertain. Reanalyze with a lyric language or Mixed languages."
        )
    return best


def phrase_windows(signal):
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
    return out or [0.0, duration]
