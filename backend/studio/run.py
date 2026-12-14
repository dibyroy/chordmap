from dataclasses import dataclass
from time import perf_counter

import numpy as np

from . import audio, music


@dataclass
class Providers:
    separate: object = audio.separate
    transcribe: object = audio.transcribe
    align: object = audio.force_align
    detect: object = music.detect
    rhythm: object = music.rhythm
    structure: object = music.structure


def analyze(file, folder, stage=print, providers=None, lyrics=True, mode="auto"):
    import torch

    torch.set_num_threads(min(2, torch.get_num_threads()))
    providers = providers or Providers()
    start = perf_counter()
    stage("Decoding audio")
    x = audio.decode(file)
    mix = x.mean(1)
    duration = len(x) / audio.SR
    warnings = []
    vocals = mix
    drums = bass = other = None
    if audio.SEPARATE:
        stage("Loading source separator")
        try:
            drums, bass, other, vocals = providers.separate(x, folder, stage)
        except Exception as e:
            warnings.append(
                f"Separation failed ({type(e).__name__}). Used the mix. Check chords and lyrics."
            )
    else:
        warnings.append("Separation disabled. Analyzing the full mix.")
    del x
    words = []
    language = None
    if not lyrics:
        mode = "instrumental"
    if mode != "instrumental":
        stage("Transcribing vocals")
        try:
            options = {} if mode == "auto" else {"mode": mode}
            words, language = providers.transcribe(vocals, mix, warnings, **options)
            if words and language == "en":
                stage("Aligning English words")
                providers.align(words, vocals, language)
            if words and vocals is not mix:
                audio.refine_attacks(words, vocals)
        except Exception as e:
            import traceback

            traceback.print_exc()
            warnings.append(
                f"{'Alignment' if words else 'Transcription'} failed ({type(e).__name__}). Check model availability and retry."
            )
    stage("Detecting chords and bass")
    chords, chroma = providers.detect(mix, other, bass)
    if music.weak_accompaniment(mix, other):
        warnings.append(
            "Little harmony was isolated from the vocals and bass. Treat chord labels as tentative."
        )
    stage("Finding beats and sections")
    rhythm = providers.rhythm(mix, drums)
    structure = providers.structure(
        chroma, words, duration, rhythm["beats"], rhythm["tempo"]
    )
    stage("Aligning chord sheet")
    peaks = np.array([abs(z).max(initial=0) for z in np.array_split(mix, 640)])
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
        warnings=warnings,
        waveform=(peaks / max(0.001, peaks.max())).round(3).tolist(),
        seconds=round(perf_counter() - start, 2),
        **rhythm,
        **structure,
    )
