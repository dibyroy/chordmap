"""Language routing, vocal timebase and accompaniment controls."""

from types import SimpleNamespace as NS

import numpy as np
import pytest

from studio import audio, languages, music
from studio.evaluate import compare


def test_vocal_windows_skip_intro_and_keep_absolute_offsets():
    signal = np.repeat(
        np.r_[np.zeros(40), np.ones(30), np.zeros(7), np.ones(19)], 16000
    )
    windows = list(languages.excerpts(signal))
    assert len(windows) == 1 and windows[0].mean() == 1
    assert languages.phrase_windows(signal) == [39, 71, 76, 96]
    assert languages.phrase_windows(signal[: 8 * 16000]) == [0, 8]
    assert languages.phrase_windows(signal[: 75 * 16000]) == [39, 71]
    assert not list(languages.excerpts(signal[: 35 * 16000]))


def test_detect_disagreement_uses_distribution_and_warns():
    results = iter([("ur", 0.6), ("hi", 0.8), ("hi", 0.7)])

    def detect_language(audio):
        code, value = next(results)
        return code, value, [(code, value), ("hi" if code == "ur" else "ur", 1 - value)]

    warnings = []
    assert (
        languages.detect(
            NS(detect_language=detect_language), np.ones(90 * 16000), warnings
        )
        == "hi"
    )
    assert "uncertain" in warnings[0]


def test_vowel_marks_are_significant():
    assert languages.normalized("की।") != languages.normalized("कि")
    assert languages.normalized("हूँ!") == "हूँ"
    assert languages.normalized("क़लम") == languages.normalized("क़लम")


@pytest.mark.parametrize("mode", ["auto", "hi", "mixed", "ta"])
def test_routing_keeps_script_and_absolute_times(monkeypatch, mode):
    calls = []

    def load(name="small"):
        def transcribe(signal, **kwargs):
            calls.append((name, kwargs))
            token = NS(word=" मैं", start=13.1, end=13.7, probability=0.7)
            segment = NS(
                start=13.1,
                end=13.7,
                no_speech_prob=0.05,
                avg_logprob=-0.1,
                words=[token],
            )
            return [segment], NS(language=kwargs["language"] or "en")

        return NS(
            transcribe=transcribe,
            supported_languages=["en", "hi", "ta"],
            detect_language=lambda audio: ("hi", 0.94, [("hi", 0.94)]),
        )

    monkeypatch.setattr(audio, "whisper", load)
    monkeypatch.setattr(audio, "USE_HINDI", True)
    v = np.repeat(np.r_[np.zeros(13), np.ones(4)], audio.SR)
    words, lang = audio.transcribe(v, v.copy(), [], mode=mode)
    name, options = calls[0]
    assert lang == {"mixed": "mul", "ta": "ta"}.get(mode, "hi")
    assert (name == audio.HINDI_MODEL) == (lang == "hi")
    assert options["task"] == "transcribe" and options["word_timestamps"]
    assert options["multilingual"] == (mode == "mixed")
    assert options["clip_timestamps"] == [12, 17]
    assert words[0]["start"] == 13.1 and words[0]["text"] == "मैं"


def test_offline_hindi_fallback_is_visible(monkeypatch):
    def load(name=None):
        if name:
            raise OSError("offline")
        return NS(
            supported_languages=["hi", "en"],
            transcribe=lambda x, **kw: ([], NS(language=kw["language"])),
        )

    monkeypatch.setattr(audio, "whisper", load)
    monkeypatch.setattr(audio, "USE_HINDI", True)
    warnings = []
    v = np.ones(audio.SR)
    assert audio.transcribe(v, v, warnings, mode="hi") == ([], "hi")
    assert "unavailable" in warnings[0]
    assert len({audio.config(mode) for mode in languages.MODES}) == len(languages.MODES)


def test_stationary_pair_requires_moving_bass_and_keeps_higher_attacks():
    # Time in frames, MIDI 24 at column zero.
    notes = np.zeros((300, 72))
    notes[:, [26, 33]] = 1
    notes[120:150, 26] = 1.75
    pitch = np.repeat([12, 15, 17], 100)
    notes[np.arange(len(pitch)), pitch] = 0.7
    presence = np.eye(12)[pitch % 12]
    pair = music.sustained_pair(notes, presence)
    assert pair == (26, 33)
    raw = notes.reshape(300, 6, 12).sum(1)
    _, _, midi = music.attenuate_pair(raw, raw, notes, pair)
    assert midi[129, 26] == 0.75 and notes[129, 26] == 1.75
    assert not music.sustained_pair(notes, np.ones_like(presence) * presence[0])
    notes[:, 33] = 0
    assert not music.sustained_pair(notes, presence)


def test_low_accompaniment_prevents_unsupported_overrides(monkeypatch):
    t = np.arange(audio.SR * 4) / audio.SR
    mix = sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * t) for n in (48, 52, 55))
    quiet = mix / 100
    assert music.weak_accompaniment(mix, quiet)
    monkeypatch.setattr(
        music.arrangement, "track_pedals", lambda *args: pytest.fail("weak stem")
    )
    events, _ = music.detect(mix, quiet, mix)
    assert compare(events, [(0, "C")], 4)["root"] > 0.9
    assert all(c["review"] for c in events)
