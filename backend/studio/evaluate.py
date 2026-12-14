"""Repeatable audio benchmarks. No expected labels enter the analysis."""

import argparse
import io
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from .audio import SR, decode
from .music import detect, NOTES
from .run import analyze


def compare(events, truth, duration):
    """Exact interval intersections. Report nearest onset errors separately."""
    hit = np.zeros(3)
    errors = []
    for i, (start, symbol) in enumerate(truth):
        end = truth[i + 1][0] if i + 1 < len(truth) else duration
        if start > 0 and len(events) > 1:
            errors.append(min(abs(e["start"] - start) for e in events[1:]))
        for e in events:
            overlap = min(e["end"], end) - max(e["start"], start)
            if overlap <= 0:
                continue
            root = re.match("[A-G][#b]?", symbol)
            q = symbol[len(root[0]) :].split("/")[0] if root else None
            hit += overlap * np.array(
                [
                    symbol == e["symbol"],
                    (root[0] if root else None) == e["root"],
                    q == e["quality"],
                ]
            )
    return dict(
        zip(
            ["exact", "root", "quality"],
            (hit / (duration - truth[0][0])).round(4).tolist(),
        ),
        onset_mae_ms=round(1000 * np.mean(errors), 1) if errors else None,
        changes=len(events) - 1,
        reference_changes=len(truth) - 1,
    )


def progression():
    # Two tempo regions, key shift, fast ii-V, exposed bass and final rest.
    chart = [
        ("C", [48, 52, 55], 2),
        ("Am", [45, 48, 52], 2),
        ("Fmaj7", [41, 45, 48, 52], 2),
        ("G7", [43, 47, 50, 53], 2),
        ("D/F#", [42, 50, 54, 57], 1.5),
        ("Bm7", [47, 50, 54, 57], 1.5),
        ("Em", [40, 43, 47], 0.375),
        ("A7", [45, 49, 52, 55], 0.375),
        ("D", [50, 54, 57], 1.5),
        ("N.C.", [], 1.5),
    ]
    changes = []
    result = []
    start = 0
    for symbol, notes, length in chart:
        changes.append((start, symbol))
        t = np.arange(round(length * SR)) / SR
        part = np.zeros_like(t)
        for note in notes:
            phase = 2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t
            part += 0.08 * (
                np.sin(phase) + 0.2 * np.sin(2 * phase) + 0.08 * np.sin(3 * phase)
            )
        result.append(part * np.minimum(1, 100 * t) * np.minimum(1, 100 * (length - t)))
        start += length
    return np.concatenate(result), changes


def digits(x):
    reference = []
    for i, n in enumerate([1, 3, 5, 7, 2, 4, 6, 8, 9]):
        url = f"https://raw.githubusercontent.com/Jakobovski/free-spoken-digit-dataset/master/recordings/{n}_jackson_0.wav"
        y, sr = sf.read(io.BytesIO(urlopen(url, timeout=30).read()))
        clip = resample_poly(y, SR, sr)
        t = [1, 1.94, 3.12, 3.9, 5.12, 5.95, 7, 7.95, 9.43][i]
        start = round(t * SR)
        x[start : start + len(clip)] += 0.64 * clip / max(abs(clip))
        reference.append((str(n), t, t + len(clip) / SR))
    return reference


def voice_metrics(words, ref, chords, truth):
    number = "zero one two three four five six seven eight nine".split()
    hyp = []
    for w in words:
        token = re.sub(r"[^\w]", "", w["text"].lower())
        if token in number:
            token = str(number.index(token))
        hyp.append((token, w["start"], w["end"]))
    # Levenshtein path provides matched words for time errors.
    costs = {(0, 0): (0, [])}
    for i in range(len(ref) + 1):
        for j in range(len(hyp) + 1):
            if not i + j:
                continue
            choices = []
            for k in [(i - 1, j), (i, j - 1), (i - 1, j - 1)]:
                if k not in costs:
                    continue
                cost, path = costs[k]
                match = k == (i - 1, j - 1) and ref[i - 1][0] == hyp[j - 1][0]
                choices.append(
                    (cost + (not match), path + ([(i - 1, j - 1)] if match else []))
                )
            costs[i, j] = min(choices, key=lambda c: (c[0], -len(c[1])))
    edits, path = costs[len(ref), len(hyp)]
    errors = [abs(ref[i][1] - hyp[j][1]) for i, j in path]
    # Change must land inside the same correctly transcribed token.
    expected = [
        (i, t) for i, (_, a, b) in enumerate(ref) for t, _ in truth if a <= t < b
    ]
    hits = sum(
        any(
            k == i and hyp[j][1] <= c["start"] < hyp[j][2] and abs(c["start"] - t) < 0.2
            for k, j in path
            for c in chords
        )
        for i, t in expected
    )
    return dict(
        wer=edits / len(ref),
        matched=len(path),
        word_mae_ms=round(1000 * np.mean(errors), 1) if errors else None,
        aligned=hits,
        within_word_changes=len(expected),
        tokens=[w[0] for w in hyp],
    )


def guitar(mic, annotations, holdout, extra=False):
    with (
        ZipFile(mic) as audio,
        ZipFile(annotations) as jams,
        TemporaryDirectory() as folder,
    ):
        # Fixed IDs make results independent of zip repacking and ordering.
        pairs = [
            ("03_BN1-129-Eb", "04_BN2-131-B"),
            ("03_Rock2-142-D", "05_Rock3-117-Bb"),
            ("05_Funk2-119-G", "03_Funk3-98-A"),
            ("05_Jazz3-150-C", "03_Jazz1-200-B"),
            ("00_SS3-84-Bb", "03_SS3-98-C"),
        ]
        if extra:
            import csv

            fixture = Path(__file__).resolve().parents[2] / "docs" / "guitarset.csv"
            with fixture.open() as f:
                targets = [row["track"] + "_comp_mic.wav" for row in csv.DictReader(f)][
                    10:
                ]
        else:
            targets = [pair[int(holdout)] + "_comp_mic.wav" for pair in pairs]
        for target in targets:
            name = next(n for n in audio.namelist() if Path(n).name == target)
            stem = Path(name).name.replace("_mic.wav", "")
            path = Path(folder) / "clip.wav"
            path.write_bytes(audio.read(name))
            data = json.loads(
                jams.read(
                    next(k for k in jams.namelist() if k.endswith(stem + ".jams"))
                )
            )
            annotations = [a for a in data["annotations"] if a["namespace"] == "chord"][
                -1
            ]
            truth = []
            for d in annotations["data"]:
                import mir_eval

                root, quality, extras, inversion = mir_eval.chord.split(d["value"])
                pc = mir_eval.chord.pitch_class_to_semitone(root)
                quality = {"maj": "", "min": "m", "min7": "m7", "maj6": "6"}.get(
                    quality, quality
                )
                value = NOTES[pc] + quality
                if value == NOTES[pc] and extras == {"1", "5"}:
                    value += "5"
                    extras = set()
                if extras:
                    value += "(" + ",".join(sorted(extras)) + ")"
                if inversion != "1":
                    value += (
                        "/"
                        + NOTES[
                            (pc + mir_eval.chord.scale_degree_to_semitone(inversion))
                            % 12
                        ]
                    )
                if not truth or value != truth[-1][1]:
                    truth.append((d["time"], value))
            mix = decode(path).mean(1)
            events, _ = detect(mix)
            print(stem, truth[:3], compare(events, truth, len(mix) / SR))


def stress():
    """Controlled timbre and accompaniment stressors, not genre accuracy."""
    for name in ["piano", "clipped guitar", "drone", "odd meter"]:
        clock = 0
        truth = []
        chunks = []
        for k, (label, notes) in enumerate(
            [
                ("Dm", [38, 50, 53, 57]),
                ("Bb", [34, 46, 50, 53]),
                ("F", [41, 48, 53, 57]),
                ("C", [36, 48, 52, 55]),
            ]
            * 2
        ):
            length = [1.75, 1.25, 0.75, 1.5][k % 4] if name == "odd meter" else 2
            t = np.arange(round(length * SR)) / SR
            chord = np.zeros_like(t)
            for j, note in enumerate(notes):
                u = np.maximum(0, t - 0.018 * j)
                phase = 2 * np.pi * u * 440 * 2 ** ((note - 69) / 12)
                chord += sum(
                    np.sin(phase * i * (1 + 0.0001 * i * i)) / i**1.5
                    for i in range(1, 9)
                ) * np.exp(-u * (2 if name == "piano" else 0.4))
            if name == "clipped guitar":
                chord = np.tanh(chord * 3)
            if name == "drone":
                chord += 1.2 * np.sin(2 * np.pi * 146.83 * t) + 0.9 * np.sin(
                    2 * np.pi * 220 * t
                )
            chunks.append(chord)
            truth.append((clock, label))
            clock += length
        events, _ = detect(np.concatenate(chunks) / 10)
        print(name, compare(events, truth, clock))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--digits", action="store_true")
    parser.add_argument("--guitar", nargs=2)
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--extra", action="store_true")
    args = parser.parse_args()
    if args.stress:
        stress()
        raise SystemExit
    if args.guitar:
        guitar(*args.guitar, args.holdout, args.extra)
    else:
        x, truth = progression()
        ref = digits(x) if args.digits else []
        with TemporaryDirectory() as tmp:
            mp3 = Path(tmp) / "exercise.mp3"
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-f",
                    "f32le",
                    "-ar",
                    str(SR),
                    "-i",
                    "-",
                    str(mp3),
                ],
                input=x.astype("f").tobytes(),
                check=True,
            )
            a = analyze(mp3, Path(tmp))
            print(
                a["seconds"],
                a["warnings"],
                [(c["start"], c["symbol"]) for c in a["chords"]],
            )
            print(compare(a["chords"], truth, a["duration"]))
            if ref:
                print(voice_metrics(a["words"], ref, a["chords"], truth))
