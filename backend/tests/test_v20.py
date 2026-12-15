"""Pronunciation, language choice, and playback timing without model downloads."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from studio import audio, languages, run
from studio.romanize import display_words, romanize


@pytest.mark.parametrize(
    "code,source,expected",
    [
        ("hi", "नमस्ते!", "namaste!"),
        ("hi", "मैं हूँ", "main hoon"),
        ("hi", "आँखों में", "aankhon mein"),
        ("hi", "संगीत", "sangeet"),
        ("hi", "दुनिया।", "duniya."),
        ("hi", "प्यार", "pyaar"),
        ("hi", "दोस्त", "dost"),
        ("hi", "तुमसे", "tumse"),
        ("hi", "ख़ुशी", "khushi"),
        ("ta", "வணக்கம்", "vanakkam"),
        ("te", "నమస్కారం", "namaskaaram"),
        ("bn", "গান", "gaan"),
        ("pa", "ਪੰਜਾਬ", "panjaab"),
        ("ur", "محبت", "mohabbat"),
        ("ar", "سلام", "salaam"),
        ("ru", "Привет", "Privet"),
        ("ja", "春", "haru"),
        ("ja", "こんにちは", "konnichiwa"),
        ("zh", "春天", "chun tian"),
        ("ko", "안녕", "annyeong"),
        ("mul", "I'm-यहाँ!", "I'm-yahaan!"),
        ("en", "I’m OK…", "I’m OK…"),
        ("es", "corazón", "corazón"),
    ],
)
def test_spellings(code, source, expected):
    assert romanize(source, code) == expected
    assert romanize(expected, code) == expected


def test_keep_timed_word_boundaries_and_strip_stale_letter_alignment():
    words = [
        {
            "text": text,
            "line": i == 0,
            "start": i,
            "end": i + 0.5,
            "letters": [{"glyph": "X"}],
        }
        for i, text in enumerate(["你好", "X", "है"])
    ]
    display_words(words, "mul")
    assert [(w["text"], w["start"], w["end"], w["line"]) for w in words] == [
        ("ni hao", 0, 0.5, True),
        ("X", 1, 1.5, False),
        ("hai", 2, 2.5, False),
    ]
    assert "letters" not in words[0] and words[1]["letters"] == [{"glyph": "X"}]
    assert "ौ" not in romanize("ौ", "hi")


def test_dense_windows_keep_absolute_times_and_split_at_a_rest():
    signal = np.ones(43 * 16000)
    signal[14 * 16000 : 14 * 16000 + 1600] = 0
    windows = languages.phrase_windows(signal, max_seconds=16)
    assert windows[:2] == [0, 14.05] and windows[-1] == 43
    assert windows[1:-1:2] == windows[2::2]
    assert all(0 < b - a <= 16.05 for a, b in zip(windows[::2], windows[1::2]))


def test_collapsed_word_only_shares_its_local_span():
    words = [
        {"start": a, "end": b, "alignment": "whisper"}
        for a, b in [(2, 3), (3, 3), (3, 4), (4, 4.5), (4.5, 4.5)]
    ]
    languages.repair_collapsed(words, 0, 4.5)
    assert words[0] == {"start": 2, "end": 3, "alignment": "whisper"}
    assert [(w["start"], w["end"]) for w in words[1:]] == [
        (3, 3.5),
        (3.5, 4),
        (4, 4.25),
        (4.25, 4.5),
    ]
    assert all(w["alignment"] == "estimated" for w in words[1:])


def _segment(tokens):
    words = [
        NS(word=t, start=i * 0.25, end=(i + 1) * 0.25, probability=0.9)
        for i, t in enumerate(tokens)
    ]
    return NS(
        words=words, start=0, end=words[-1].end, avg_logprob=-0.2, no_speech_prob=0
    )


def test_ambiguous_vote_compares_vocals_and_respects_explicit_choice(monkeypatch):
    calls = []

    def transcribe(signal, **kw):
        code = kw["language"]
        assert kw["task"] == "transcribe"
        calls.append(code)
        tokens = ["na"] * 13 if code == "fr" else ["a", "b", "c", "d", "e", "f"]
        return [_segment(tokens)], NS(language=code)

    model = NS(
        detect_language=lambda audio: ("fr", 0.51, [("fr", 0.51), ("es", 0.49)]),
        supported_languages=["fr", "es"],
        transcribe=transcribe,
    )
    monkeypatch.setattr(audio, "whisper", lambda: model)
    signal = np.ones(audio.SR * 4)
    warnings = []
    words, lang = audio.transcribe(signal, signal, warnings)
    assert lang == "es" and len(words) == 6 and calls == ["fr", "es", "es"]
    assert "uncertain" in warnings[0]
    calls.clear()
    words, lang = audio.transcribe(signal, signal, [], mode="fr")
    assert lang == "fr" and len(words) == 13 and calls == ["fr"]


def test_hindi_urdu_tie_uses_vowel_evidence():
    def decode(signal, **kw):
        return [_segment(["a", "b", "c", "d", "e", "f"])], NS(language=kw["language"])

    model = NS(transcribe=decode)
    assert (
        languages.compare_languages(model, ["ur", "hi"], [np.ones(16000)], None) == "hi"
    )


def test_second_pass_rejects_loops_but_keeps_genuine_repeats(monkeypatch):
    calls = []

    def transcribe(signal, **kw):
        code = kw["language"]
        calls.append(code)
        tokens = ["a", "b", "c", "d", "e", "f"]
        if "clip_timestamps" in kw:
            tokens += ["na"] * 14 if code == "pa" else tokens * 2
        return [_segment(tokens)], NS(language=code)

    model = NS(
        detect_language=lambda audio: ("pa", 0.46, [("pa", 0.46), ("sd", 0.36)]),
        supported_languages=["pa", "sd", "hi"],
        transcribe=transcribe,
    )
    monkeypatch.setattr(audio, "whisper", lambda: model)
    signal = np.ones(audio.SR * 6)
    warnings = []
    words, lang = audio.transcribe(signal, signal, warnings)
    assert calls == ["pa", "sd", "pa", "hi"]
    assert lang == "hi" and len(words) == 18
    assert languages.repeated_fraction(words) == 0
    assert not languages.better_retry(words, words[:3])
    assert any("Retried" in w for w in warnings)


def test_live_and_final_preserve_language_and_show_roman_words(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "SEPARATE", False)
    monkeypatch.setattr(audio, "decode", lambda path: np.ones((audio.SR * 2, 2)))
    segment = _segment(["नमस्ते", "दोस्त", "वा" * 22, "!", "here"])
    model = NS(
        supported_languages=["en", "hi"],
        transcribe=lambda *a, **kw: ([segment], NS(language="hi")),
    )
    monkeypatch.setattr(audio, "whisper", lambda: model)
    monkeypatch.setattr(audio, "USE_HINDI", False)
    monkeypatch.setattr(run.music, "weak_accompaniment", lambda *a: False)
    providers = run.Providers(
        detect=lambda *a: ([], None),
        rhythm=lambda *a: {"beats": [], "tempo": None},
        structure=lambda *a: {},
    )
    updates = []
    result = run.analyze(
        None, tmp_path, providers=providers, mode="hi", live=updates.append
    )
    assert result["language"] == "hi"
    assert updates[-1]["lines"] == [{"start": 0, "text": "namaste dost here"}]
    assert [(w["text"], w["start"]) for w in result["words"]] == [
        ("namaste", 0),
        ("dost", 0.25),
        ("here", 1),
    ]
