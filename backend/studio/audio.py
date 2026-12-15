"""Local decoding, stem cache and word providers. Times start at decoded sample zero."""

import json
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from . import chordformer, languages

SR = 44100
LIMIT = 1200
MODEL = os.getenv("CHORDMAP_MODEL", "small")
HINDI_MODEL = "collabora/faster-whisper-small-hindi"
HINDI_REVISION = "92e09a8982af971cf2033ed592d4ef8b249baad2"
USE_HINDI = os.getenv("CHORDMAP_HINDI", "1" if MODEL == "small" else "0") == "1"
DEVICE = os.getenv("CHORDMAP_DEVICE", "cpu")
ASR_DEVICE = os.getenv("CHORDMAP_ASR_DEVICE", DEVICE)
SEPARATE = os.getenv("CHORDMAP_STEMS", "1") == "1"


def config(mode="auto"):
    extra = f":hi-{HINDI_REVISION[:8]}" if USE_HINDI and mode in ("auto", "hi") else ""
    return f"{chordformer.engine()}:pulse3:{Path(MODEL).name}:{DEVICE}:{ASR_DEVICE}:{SEPARATE}:{mode}{extra}"


def ffmpeg(file, *args):
    return subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-format_whitelist",
            "mp3,wav,flac,mov",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(file),
            *map(str, args),
        ],
        stderr=subprocess.PIPE,
        timeout=180,
    )


def probe(file: Path):
    try:
        data = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-format_whitelist",
                    "mp3,wav,flac,mov",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-show_format",
                    "-show_streams",
                    "-of",
                    "json",
                    str(file),
                ],
                stderr=subprocess.PIPE,
                timeout=15,
            )
        )
        fmt = data["format"]
        stream = next(s for s in data["streams"] if s["codec_type"] == "audio")
        duration = float(fmt.get("duration", stream.get("duration", 0)))
        if (
            fmt["format_name"].split(",")[0] not in ("mp3", "mov", "wav", "flac")
            or not 0.2 < duration <= LIMIT
        ):
            raise ValueError()
        tags = {k.lower(): v for k, v in fmt.get("tags", {}).items()}
        return (
            tags.get("title"),
            tags.get("artist"),
            duration,
            any(s.get("disposition", {}).get("attached_pic") for s in data["streams"]),
        )
    except (subprocess.SubprocessError, ValueError, KeyError, StopIteration):
        raise ValueError(
            "Choose a readable MP3, WAV, M4A or FLAC up to 20 minutes."
        ) from None


def decode(file):
    raw = ffmpeg(
        file, "-map", "0:a:0", "-t", LIMIT, "-ac", 2, "-ar", SR, "-f", "f32le", "pipe:1"
    )
    x = np.frombuffer(raw, dtype="<f4").reshape(-1, 2)
    if len(x) < SR // 5 or not np.isfinite(x).all():
        raise ValueError("Audio could not be decoded.")
    return x


@lru_cache(1)
def demucs():
    import torchaudio as ta

    return ta.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.get_model().to(DEVICE).eval()


def separate(x, folder, stage, *, on_chunk=None):
    """Overlap and crossfade chunks on the input sample grid, retain four mono stems."""
    import torch

    cached = folder / "stems.wav"
    if cached.exists():
        info = sf.info(cached)
        if (info.frames, info.channels, info.samplerate) == (len(x), 4, SR):
            stage("Reading saved stems")
            return sf.read(cached, dtype="float32")[0].T
    net = demucs()
    step, overlap = SR * 9, SR
    out = np.zeros((4, len(x)), np.float32)
    with torch.inference_mode():
        for i in range(0, len(x), step):
            stage(
                f"Separating vocals and instruments · {i // step + 1} of {(len(x) + step - 1) // step}"
            )
            chunk = torch.tensor(x[i : i + step + overlap].T, device=DEVICE)
            scale = chunk.mean(0).std().clamp(min=1e-5)
            padded = torch.nn.functional.pad(
                chunk / scale, (0, step + overlap - chunk.shape[1])
            )
            pred = (
                (net(padded[None])[0].mean(1) * scale)
                .cpu()
                .numpy()[:, : chunk.shape[1]]
            )
            if i:
                n = min(overlap, pred.shape[1])
                fade = np.linspace(0, 1, n)
                pred[:, :n] *= fade
                out[:, i : i + n] *= 1 - fade
            out[:, i : i + pred.shape[1]] += pred
            if on_chunk:
                on_chunk(out, min(i + step, len(x)))
    sf.write(folder / "partial.wav", out.T, SR, subtype="FLOAT")
    (folder / "partial.wav").replace(cached)
    return out


@lru_cache(2)
def whisper(name=MODEL):
    from faster_whisper import WhisperModel

    cuda = ASR_DEVICE == "cuda"
    local = Path.home() / ".cache" / "chordmap" / name
    return WhisperModel(
        str(local) if local.is_dir() else name,
        revision=HINDI_REVISION if name == HINDI_MODEL else None,
        device="cuda" if cuda else "cpu",
        compute_type="float16" if cuda else "int8",
        cpu_threads=min(os.cpu_count() or 2, 2),
    )


def transcribe(vocals, mix, warnings, mode="auto", *, progress=None, on_words=None):
    def rms(y):
        return np.sqrt(np.mean(y * y) + 1.0e-12)

    if rms(vocals) < max(1e-5, 0.012 * rms(mix)):
        warnings.append("Very little vocal energy. Check the mix for missed lyrics.")
        return [], None
    signal = resample_poly(vocals, 160, 441)
    signal /= max(0.001, np.max(abs(signal)))
    mixed = mode == "mixed"
    language = None if mode in ("auto", "mixed") else mode
    model = None
    alternate = None

    def compare(codes, clips):
        nonlocal alternate
        try:
            chosen = languages.compare_languages(model, codes, clips, progress)
        except (RuntimeError, ValueError):
            # A failed optional probe must not discard the main transcription.
            return codes[0]
        alternate = next(code for code in codes if code != chosen)
        # Some regional languages have no Whisper token. Keep Hindi as a
        # fallback only for ambiguous choices with extensive looping.
        if set(codes) <= {"pa", "sd", "ur"} and "hi" in model.supported_languages:
            alternate = "hi"
        return chosen

    if mode == "auto":
        model = whisper()
        if len(model.supported_languages) > 1:
            language = languages.detect(model, signal, warnings, compare=compare)
    hindi = USE_HINDI and language == "hi"
    if hindi:
        try:
            model = whisper(HINDI_MODEL)
        except Exception:  # noqa: BLE001 - download and model backends raise different errors
            hindi = False
            warnings.append(
                "Hindi model unavailable. Used multilingual Whisper. Check model downloads and retry."
            )
    if model is None:
        model = whisper()
    if (language and language not in model.supported_languages) or (
        mixed and len(model.supported_languages) == 1
    ):
        raise ValueError("Choose a multilingual Whisper model.")
    # With token-heavy scripts a repeating chorus can fill the decoder's
    # context. Decode across rests independently. English retains the long
    # context validated with the separate English CTC provider.
    independent = mixed or (language is not None and language != "en")
    clips = (
        languages.phrase_windows(signal, max_seconds=16)
        if independent and vocals is not mix
        else "0"
    )
    before = len(warnings)
    words, detected = _decode_vocals(
        signal,
        vocals,
        mix,
        model,
        language,
        clips,
        warnings,
        progress,
        on_words,
        independent=independent,
        mixed=mixed,
        hindi=hindi,
    )
    if mixed:
        return words, "mul"
    # Retry at most once, only after an ambiguous automatic choice produces
    # extensive loops. Never replay rejected candidates in the live preview.
    if independent and alternate and languages.repeated_fraction(words) >= 0.12:
        if progress:
            progress("Transcribing vocals · checking repeated syllables", None)
        retry_warnings = []
        try:
            other = whisper()
            retry, candidate = _decode_vocals(
                signal,
                vocals,
                mix,
                other,
                alternate,
                clips,
                retry_warnings,
                progress,
                None,
                independent=True,
                mixed=False,
                hindi=False,
            )
            if languages.better_retry(words, retry):
                warnings[before:] = retry_warnings
                warnings.append(
                    "Retried unclear vocals in another language. Check the spelling and sung language."
                )
                words, detected, model = retry, candidate, other
        except (RuntimeError, ValueError):
            warnings.append("Could not recheck repeated vocals. Kept the first pass.")
    try:
        if progress:
            progress("Checking vocal gaps", None)
        words = recover_repeats(words, signal, vocals, mix, detected, model=model)
    except (RuntimeError, ValueError):
        warnings.append(
            "Could not check gaps for repeated vocals. Kept the first transcription."
        )
    return words, detected


def _decode_vocals(
    signal,
    vocals,
    mix,
    model,
    language,
    clips,
    warnings,
    progress,
    on_words,
    *,
    independent,
    mixed,
    hindi,
):
    def rms(y):
        return np.sqrt(np.mean(y * y) + 1.0e-12)

    segments, info = model.transcribe(
        signal,
        task="transcribe",
        language=language,
        multilingual=mixed,
        clip_timestamps=clips,
        beam_size=3 if hindi else 5,
        word_timestamps=True,
        condition_on_previous_text=not independent,
        temperature=0,
        vad_filter=False,
        hallucination_silence_threshold=2.0,
    )
    if not mixed and language is None and info.language_probability < 0.55:
        warnings.append("Language is uncertain. Reanalyze with a lyric language.")
    words = []
    reported = 0
    for s in segments:
        previous = len(words)
        if progress and s.end >= reported + 2:
            reported = min(s.end, len(mix) / SR)
            progress("Transcribing vocals", reported)
        a, b = int(s.start * SR), int(s.end * SR)
        if (
            b <= a
            or a >= len(mix)
            or (s.no_speech_prob > 0.85 and s.avg_logprob < -1)
            or s.avg_logprob < -1.25
            or rms(vocals[a:b]) < 0.035 * rms(mix[a:b])
        ):
            warnings.append(
                f"Skipped possible silence or unclear vocals at {int(s.start)}s."
            )
            continue
        tokens = s.words or []
        if not tokens and s.text.strip():
            # Preserve observed text if the provider returned only segment times.
            pieces = [
                t
                for t in s.text.split()
                if len(t) <= 500
                and (
                    not independent
                    or (
                        "\ufffd" not in t
                        and not languages.looped(t)
                        and any(c.isalnum() for c in t)
                    )
                )
            ]
            if not pieces:
                continue
            end = min(s.end, len(mix) / SR)
            step = (end - s.start) / len(pieces)
            words.extend(
                dict(
                    text=t,
                    start=s.start + i * step,
                    end=s.start + (i + 1) * step,
                    confidence=None,
                    alignment="estimated",
                )
                for i, t in enumerate(pieces)
            )
            if on_words and len(words) > previous:
                on_words(words, previous, "mul" if mixed else info.language)
            continue
        if (
            len(tokens) > 12
            and sum(w.end <= w.start for w in tokens) > 0.3 * len(tokens)
            and len({w.word.strip().casefold() for w in tokens}) < len(tokens) * 0.25
        ):
            warnings.append(
                f"Unreliable repeated syllables at {int(s.start)}s. Review this passage."
            )
            continue
        for i, w in enumerate(tokens):
            if independent:
                # Collapsed loops can carry near-perfect probability. Keep
                # distinct words and real, timed repeats around the glitch.
                text = w.word.strip()
                if (
                    "\ufffd" in text
                    or not any(c.isalnum() for c in text)
                    or languages.looped(text)
                ):
                    continue
                if w.end <= w.start and any(
                    languages.normalized(tokens[j].word) == languages.normalized(text)
                    for j in (i - 1, i + 1)
                    if 0 <= j < len(tokens)
                ):
                    continue
            if (
                not w.word.strip()
                or w.start >= len(mix) / SR
                or len(w.word.strip()) > 500
                or re.search(r"(.)\1{19}", w.word)
            ):
                continue
            words.append(
                dict(
                    text=w.word.strip(),
                    start=float(w.start),
                    end=min(len(mix) / SR, float(w.end)),
                    confidence=float(w.probability),
                    alignment="whisper" if w.end > w.start else "estimated",
                )
            )
        if independent and len(words) > previous:
            languages.repair_collapsed(words, previous, min(s.end, len(mix) / SR))
        if on_words and len(words) > previous:
            on_words(words, previous, "mul" if mixed else info.language)
    return words, info.language


def recover_repeats(words, signal, vocals, mix, language, *, model=None):
    """Retry voiced holes with both neighbors audible. Never copy lyrics.

    A second decode must independently hear a repeated phrase. Avoid
    decoding backing noise, long held vowels and entire instrumental breaks.
    """
    if vocals is mix or len(words) < 6:
        return words

    def rms(x):
        return np.sqrt(np.mean(x * x) + 1e-12)

    normalize = languages.normalized
    reference = [normalize(w["text"]) for w in words]
    phrases = set(zip(reference, reference[1:], reference[2:]))
    typical = rms(vocals)
    result = []
    for i, w in enumerate(words[:-1]):
        result.append(w)
        a, b = w["end"], words[i + 1]["start"]
        if not 3.5 < b - a < 18:
            continue
        region = slice(round((a + 0.4) * SR), round((b - 0.4) * SR))
        level = rms(vocals[region])
        if level < max(0.0001, typical * 0.26, rms(mix[region]) * 0.09):
            continue
        left = max(0, a - 5)
        clip = signal[round(left * 16000) : round((b + 5) * 16000)]
        prompt = " ".join(
            t["text"] for t in words[max(0, i - 65) : i] if t["end"] <= left
        )[-200:]
        segments, _ = (model or whisper()).transcribe(
            clip,
            language=language,
            initial_prompt=prompt or None,
            beam_size=5,
            word_timestamps=True,
            condition_on_previous_text=False,
            temperature=0,
            hallucination_silence_threshold=2.0,
        )
        candidate = []
        for s in segments:
            if s.avg_logprob < -1.0 or s.no_speech_prob > 0.7:
                continue
            for t in s.words or []:
                start, end = round(t.start + left, 3), round(t.end + left, 3)
                if not a + 0.15 <= start < end <= b - 0.15 or end - start > 1.8:
                    continue
                text = t.word.strip()
                if not text or len(text) > 100:
                    continue
                candidate.append(
                    dict(
                        text=text,
                        start=start,
                        end=end,
                        confidence=float(t.probability),
                        alignment="whisper",
                    )
                )
        if len(candidate) < 3 or np.mean([t["confidence"] for t in candidate]) < 0.55:
            continue
        tokens = [normalize(t["text"]) for t in candidate]
        # Each recovered word must belong to a corroborated span.
        supported = set()
        for k, triple in enumerate(zip(tokens, tokens[1:], tokens[2:])):
            if (
                all(triple)
                and len(set(triple)) > 1
                and triple in phrases
                and candidate[k + 2]["end"] - candidate[k]["start"] < 3.5
            ):
                supported.update((k, k + 1, k + 2))
        if len(supported) == len(candidate):
            result.extend(candidate)
    result.append(words[-1])
    return result


@lru_cache(1)
def aligner():
    from torchaudio.pipelines import WAV2VEC2_ASR_BASE_960H as bundle

    return bundle.get_model().eval(), bundle.get_labels()


def force_align(words, vocals, language):
    """Constrained CTC path per short phrase. Keep Whisper times on weak matches."""
    if language != "en" or not words:
        return
    import torch
    import torchaudio.functional as F

    model, labels = aligner()
    signal = torch.from_numpy(resample_poly(vocals, 160, 441))
    i = 0
    with torch.inference_mode():
        while i < len(words):
            j = i + 1
            while (
                j < len(words)
                and words[j]["end"] - words[i]["start"] < 16
                and words[j]["start"] - words[j - 1]["end"] < 1.2
            ):
                j += 1
            group = words[i:j]
            left = max(0, group[0]["start"] - 0.65, words[i - 1]["end"] if i else 0)
            right = min(
                group[-1]["end"] + 0.65,
                words[j]["start"] if j < len(words) else len(signal) / 16000,
            )
            i = j
            names = "ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE".split()
            tokens = []
            for w in group:
                token = re.sub("[^A-Z0-9']", "", w["text"].upper())
                tokens.append(
                    names[int(token)] if len(token) == 1 and token.isdigit() else token
                )
            clip = signal[round(left * 16000) : round(right * 16000)]
            if any(not t or not set(t).issubset(labels) for t in tokens) or len(
                clip
            ) < max(3200, 650 * sum(map(len, tokens))):
                continue
            emissions = model(torch.nn.functional.layer_norm(clip, clip.shape)[None])[
                0
            ].log_softmax(-1)
            ids = torch.tensor(
                [[labels.index(c) for c in "".join(tokens)]], dtype=torch.int32
            )
            paths, scores = F.forced_align(emissions, ids)
            spans = F.merge_tokens(paths[0], scores[0].exp())
            if len(spans) != ids.numel():
                continue
            proposals = []
            k = 0
            for token, w in zip(tokens, group):
                part = spans[k : k + len(token)]
                k += len(token)
                start = left + part[0].start * 0.02
                end = left + part[-1].end * 0.02
                score = float(np.mean([t.score for t in part]))
                # Retain CTC letter evidence only when the token maps one-to-one
                # to the printed ASCII letters. Never map expanded digits back.
                letters = []
                printed = re.sub("[^A-Za-z']", "", w["text"]).upper()
                if (
                    score >= 0.45
                    and token == printed
                    and w["text"].isascii()
                    and len(token) > 1
                ):
                    for glyph, span in zip(token, part):
                        letters.append(
                            dict(
                                glyph=glyph,
                                start=round(left + 0.02 * span.start, 3),
                                score=round(float(span.score), 4),
                            )
                        )
                proposals.append((start, end, score, letters))
            if np.median([p[2] for p in proposals]) > 0.22:
                for w, (start, end, score, letters) in zip(group, proposals):
                    w.update(
                        start=round(start, 3),
                        end=round(end, 3),
                        alignment="ctc" if score >= 0.2 else "estimated",
                        letters=letters,
                    )


def refine_attacks(words, vocals):
    """CTC spikes often mark the vowel. Search back to a clear vocal onset.
    Only adjust around a real pause, never cross the neighboring word.
    """
    hop = SR // 50
    frames = vocals[: len(vocals) // hop * hop].reshape(-1, hop)
    level = np.sqrt(np.mean(frames * frames, axis=1))
    for i, w in enumerate(words):
        start, end = w["start"], w["end"]
        left = max(0, start - 0.32, words[i - 1]["end"] if i else 0)
        a, b, c = round(left * 50), round(start * 50), round(end * 50)
        if c - b < 2:
            continue
        threshold = max(0.0001, 0.055 * np.max(level[b:c]))
        audible = level > threshold
        # A spurious early consonant can precede a long silent region.
        pauses = np.flatnonzero(~audible[a:c]) + a
        groups = np.split(pauses, np.where(np.diff(pauses) > 1)[0] + 1)
        for gap in reversed(groups):
            if len(gap) < 5:
                continue
            attack = int(gap[-1]) + 1
            if attack >= c - 1 or (
                attack > b + 3 and (len(gap) < 12 or gap[0] > b + 3)
            ):
                continue
            if not audible[attack : attack + 2].all():
                continue
            if abs(attack / 50 - start) > 0.035:
                w["start"] = attack / 50
                w["alignment"] = "estimated"
                if w.get("letters") and w["letters"][0]["start"] < w["start"]:
                    w.pop("letters")
            break
