"""Local pronunciation spellings for practice. Never translate or retime a word."""

import re
import unicodedata
from functools import lru_cache

import regex
from anyascii import anyascii

# Run by script, including inside mixed-language tokens. Keep Latin words,
# apostrophes and punctuation intact. Uroman expects ISO 639-3 language codes.
_CODES = {
    "ar": "ara",
    "as": "asm",
    "bn": "ben",
    "fa": "fas",
    "gu": "guj",
    "he": "heb",
    "hi": "hin",
    "kn": "kan",
    "ko": "kor",
    "ml": "mal",
    "mr": "mar",
    "ne": "nep",
    "pa": "pan",
    "ru": "rus",
    "sa": "san",
    "sd": "snd",
    "si": "sin",
    "ta": "tam",
    "te": "tel",
    "ur": "urd",
}
_RUN = regex.compile(
    r"\p{Latin}[\p{Latin}\p{Inherited}]*|[\p{Han}\p{Hiragana}\p{Katakana}ー々]+|"
    r"[\p{Devanagari}]+|[\p{Gurmukhi}]+|[\p{Bengali}]+|"
    r"[\p{Arabic}\p{M}]+|[[\p{L}\p{M}\p{N}]--\p{Latin}]+|.",
    regex.V1 | regex.DOTALL,
)


@lru_cache(1)
def _universal():
    from uroman import Uroman

    return Uroman()


@lru_cache(1)
def _japanese():
    from pykakasi import kakasi

    return kakasi()


# Consonants carry a short 'a' unless a vowel sign or virama replaces it.
# Treat aspirates as one consonant when deciding which schwas are silent.
def _alphabet(symbols, sounds):
    return dict(zip(symbols, sounds.split(), strict=True))


_CONSONANTS = _alphabet(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
    "k kh g gh ng ch chh j jh ny t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l",
)
_NUKTA = _alphabet("कखगजडढफय", "q kh gh z r rh f y")
_VOWELS = _alphabet("अआइईउऊऋएऐओऔऑ", "a aa i ee u oo ri e ai o au aw")
_SIGNS = _alphabet("ािीुूृेैोौॉ", "aa i ee u oo ri e ai o au aw")
_COMMON = {
    "मैं": "main",
    "में": "mein",
    "हैं": "hain",
    "हूँ": "hoon",
    "हूं": "hoon",
    "नहीं": "nahin",
    "हमें": "humein",
    "तुम्हें": "tumhein",
    "है": "hai",
    "यह": "yeh",
    "वह": "woh",
    "एक": "ek",
    "लिए": "liye",
    "क्यों": "kyun",
    "और": "aur",
    "अच्छा": "achha",
    "बहुत": "bahut",
    "मैंने": "maine",
    "हम": "hum",
    "हमसे": "humse",
    "क्या": "kya",
    "ज़िंदगी": "zindagi",
    "ज़िन्दगी": "zindagi",
    "ख़्वाब": "khwaab",
    "दुनिया": "duniya",
}
# Short vowels are usually unwritten in Urdu and Arabic. Supply readings only
# for common unambiguous forms, leaving the rest to the script rules.
_PERSO_ARABIC = {
    "میں": "mein",
    "ہے": "hai",
    "ہیں": "hain",
    "ہوں": "hoon",
    "ہم": "hum",
    "سے": "se",
    "تم": "tum",
    "کو": "ko",
    "کیا": "kya",
    "نہیں": "nahin",
    "دل": "dil",
    "محبت": "mohabbat",
    "پیار": "pyaar",
    "دنیا": "duniya",
    "سلام": "salaam",
    "مرحبا": "marhaba",
    "العالم": "al-alam",
}


def _hindi(text):
    if text in _COMMON:
        return _COMMON[text]
    units = []
    i = 0
    while i < len(text):
        char = text[i]
        i += 1
        if char in _CONSONANTS:
            onset = _CONSONANTS[char]
            if text[i : i + 1] == "़":
                onset = _NUKTA.get(char, onset)
                i += 1
            sign = text[i : i + 1]
            if sign in _SIGNS or sign == "्":
                units.append([onset, _SIGNS.get(sign, "")])
                i += 1
            else:
                units.append([onset, "a"])
        elif char in _VOWELS:
            units.append(["", _VOWELS[char]])
        elif char in "ंँ" and units:
            units[-1][1] += "m" if text[i : i + 1] and text[i] in "पफबभम" else "n"
        else:
            return _universal().romanize_string(text, lcode="hin")

    if len(units) > 1 and units[-1][1] == "a" and units[-1][0]:
        units[-1][1] = ""
    # Work backwards. Suppress an inherent vowel between two pronounced
    # syllables, never an explicit vowel or a vowel in a consonant cluster.
    for j in range(len(units) - 2, 0, -1):
        if (
            units[j][0]
            and units[j][1] == "a"
            and units[j - 1][1]
            and units[j + 1][0]
            and units[j + 1][1]
        ):
            units[j][1] = ""
    if units and units[-1][1] == "ee" and len(units) > 1:
        units[-1][1] = "i"
    return "".join(c + v for c, v in units)


def _spell(run, language):
    if run.isascii() or regex.match(r"\p{Latin}", run):
        return run
    if run in ("।", "॥", "。"):
        return "."
    if run == "こんにちは":
        return "konnichiwa"
    if run == "こんばんは":
        return "konbanwa"
    if regex.search(r"[\p{Han}\p{Hiragana}\p{Katakana}]", run):
        if language == "ja" or regex.search(r"[\p{Hiragana}\p{Katakana}]", run):
            return "".join(part["hepburn"] for part in _japanese().convert(run))
        from pypinyin import lazy_pinyin

        return " ".join(lazy_pinyin(run))
    if regex.match(r"\p{Devanagari}", run) and language not in ("sa", "ne", "mr"):
        return _hindi(run)
    if run in _PERSO_ARABIC:
        return _PERSO_ARABIC[run]
    code = _CODES.get(language)
    if regex.match(r"\p{Gurmukhi}", run):
        code = "pan"
    elif regex.match(r"\p{Bengali}", run) and language != "as":
        code = "ben"
    if not any(c.isalpha() for c in run):
        return anyascii(run) if run.isnumeric() or run in "，！？،؟" else run
    result = _universal().romanize_string(run, lcode=code)
    if code in ("pan", "guj"):
        if any(c in run for c in "ંઁਂੰ"):
            result = re.sub(r"m(?=[gjdt]|$)", "n", result)
        result = result.replace("ii", "ee").replace("uu", "oo")
    return result


@lru_cache(8192)
def romanize(text: str, language: str | None = None) -> str:
    """Spell a single timed token, keeping already romanized material as-is."""
    if text.isascii():
        return text
    clean = unicodedata.normalize("NFC", text)
    clean = re.sub("[\u200b-\u200f\ufeff\ufffd]", "", clean)
    parts = []
    for match in _RUN.finditer(clean):
        run = match.group()
        value = _spell(run, language)
        # Even specialist dictionaries can leave unknown letters untouched.
        if regex.search(
            r"[[\p{L}\p{M}\p{N}]--[\p{Latin}\p{Common}\p{Inherited}]]", value, regex.V1
        ):
            value = anyascii(value)
        parts.append(value)
    return "".join(parts).strip()[:500] or "…"


def display_words(words, language):
    for word in words:
        spelling = romanize(word["text"], language)
        if spelling != word["text"]:
            word["text"] = spelling
            # CTC letter positions refer to the original spelling only.
            word.pop("letters", None)
