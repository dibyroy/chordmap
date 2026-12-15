from dataclasses import dataclass
from time import perf_counter

import numpy as np

from . import audio, chordformer, languages, music
from .romanize import display_words, romanize
from .waves import Envelopes


@dataclass
class Providers:
    separate: object = audio.separate
    transcribe: object = audio.transcribe
    align: object = audio.force_align
    detect: object = music.detect
    rhythm: object = music.rhythm
    structure: object = music.structure


class Cancelled(Exception):
    """Cooperative cancellation at a stage or transcription checkpoint."""


def analyze(
    file, folder, stage=print, providers=None, lyrics=True, mode="auto",
    *, preview=None, progress=None, live=None,
):
    import torch

    torch.set_num_threads(min(2, torch.get_num_threads()))
    providers = providers or Providers()
    start = perf_counter()
    stage("Decoding audio")
    x = audio.decode(file)
    mix = x.mean(1)
    duration = len(x) / audio.SR
    waves = Envelopes(mix)
    if live:
        live({"tracks": waves.tracks.copy(), "separated": 0, "duration": duration})

    def on_chunk(channels, through):
        waves.extend(channels, through)
        if live:
            live({"tracks": waves.tracks.copy(), "separated": through / audio.SR})

    def on_words(tokens, previous, detected):
        # Send the last few observed segments, never invented filler.
        lines.append(dict(
            start=tokens[previous]["start"],
            text=" ".join(romanize(w["text"], detected) for w in tokens[previous:])[:220],
        ))
        live({"lines": lines[-3:], "wordCount": len(tokens)})

    lines = []
    warnings = []
    vocals = mix
    drums = bass = other = None
    if audio.SEPARATE:
        stage("Loading source separator")
        try:
            options = {"on_chunk": on_chunk} if live and providers.separate is audio.separate else {}
            drums, bass, other, vocals = providers.separate(x, folder, stage, **options)
            on_chunk((drums, bass, other, vocals), len(x))
        except Cancelled:
            raise
        except Exception as e:
            waves = Envelopes(mix)
            drums = bass = other = None
            vocals = mix
            if live:
                live({"tracks": waves.tracks.copy(), "separated": 0, "mixOnly": True})
            warnings.append(
                f"Separation failed ({type(e).__name__}). Used the mix. Check chords and lyrics."
            )
    else:
        if live:
            live({"mixOnly": True})
        warnings.append("Separation disabled. Analyzing the full mix.")
    del x
    words = []
    language = None
    if not lyrics:
        mode = "instrumental"
    chord_options = {}
    engine = chordformer.engine()
    if providers.detect is music.detect and engine in ("v21", "v22"):
        stage("Analyzing harmony with ChordFormer")
        try:
            chord_options["heads"] = chordformer.predict(mix, audio.DEVICE)
            chord_options["enhance"] = engine == "v22"
        except Cancelled:
            raise
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            warnings.append(
                f"ChordFormer failed ({type(exc).__name__}). Used the v20 chord engine. "
                "Check the five model files and device settings."
            )
    stage("Detecting chords and bass")
    chords, chroma = providers.detect(mix, other, bass, **chord_options)
    if music.weak_accompaniment(mix, other):
        warnings.append(
            "Little harmony was isolated from the vocals and bass. Treat chord labels as tentative."
        )
    stage("Finding beats and sections")
    cues = dict(bass=bass, other=other, chords=chords) if providers.rhythm is music.rhythm else {}
    rhythm = providers.rhythm(mix, drums, **cues)
    peaks = np.array([abs(z).max(initial=0) for z in np.array_split(mix, 640)])
    waveform = (peaks / max(0.001, peaks.max())).round(3).tolist()
    def sheet():
        config = audio.config(mode)
        if any("model unavailable" in w or "failed (" in w for w in warnings):
            config += ":fallback"
        return dict(
            version=1,
            config=config,
            duration=duration,
            language=language,
            words=words,
            chords=chords,
            warnings=warnings.copy(),
            waveform=waveform,
            tracks=waves.tracks.copy(),
            seconds=round(perf_counter() - start, 2),
            **rhythm,
            **providers.structure(chroma, words, duration, rhythm["beats"], rhythm["tempo"]),
        )

    if mode != "instrumental":
        if preview:
            preview(sheet())
        stage("Transcribing vocals")
        try:
            options = {} if mode == "auto" else {"mode": mode}
            if progress:
                options["progress"] = progress
            if live and providers.transcribe is audio.transcribe:
                options["on_words"] = on_words
            words, language = providers.transcribe(vocals, mix, warnings, **options)
            if words and language == "en":
                stage("Aligning English words")
                providers.align(words, vocals, language)
            if words and vocals is not mix:
                audio.refine_attacks(words, vocals)
        except Cancelled:
            raise
        except Exception as e:
            import traceback

            traceback.print_exc()
            warnings.append(
                f"{'Alignment' if words else 'Transcription'} failed ({type(e).__name__}). Check model availability and retry."
            )
    # The English aligner can also leave a stack of unplayable zero-length
    # words on repeated vocals. Only estimate times after it has finished.
    if any(word["end"] <= word["start"] for word in words):
        languages.repair_collapsed(words, 0, duration)
    # Keep the recognizer's own script for gap recovery and alignment.
    # Wrap lines using the spelling the player will actually show.
    display_words(words, language)
    stage("Aligning chord sheet")
    return sheet()
