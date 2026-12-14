"""Render original instrumental practice tracks and analyze the encoded audio."""

from pathlib import Path
import json
import subprocess
import tempfile

import numpy as np
from .run import analyze
from .audio import SR


def render(name, title, bpm, changes, pick):
    beat = 60 / bpm
    song = np.zeros(round(4 * beat * SR * len(changes)))
    random = np.random.default_rng(9)

    def put(at, note, length, amp):
        a = round(at * SR)
        part = song[a : a + round(length * SR)]
        t = np.arange(len(part)) / SR
        phase = 2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t
        tone = sum(
            k ** (-1.6) * np.sin(k * phase + 0.003 * k * phase**0.5)
            for k in range(1, 7)
        )
        part += (
            amp
            * tone
            * (1 - np.exp(-t * 150))
            * np.exp(-t * (3 if pick else 1.5))
            * np.minimum(1, (len(t) / SR - t) * 18)
        )

    for bar, notes in enumerate(changes):
        for j in range(4):
            at = (bar * 4 + j) * beat
            if j % 2 == 0:
                put(at, notes[0] - 12, 2 * beat, 0.12)
            for k, n in enumerate(notes):
                if j == 0 or (not pick and j == 2):
                    put(at + k * 0.019, n, beat * 4, 0.095)
            for i in range(2):
                put(
                    at + i * beat / 2,
                    notes[[0, 2, 1, 2, 0, 1, 2, 1][j * 2 + i]] + 12,
                    beat * 1.7,
                    0.09,
                )
            if not pick:
                seg = song[round(at * SR) : round(at * SR) + 10000]
                t = np.arange(len(seg)) / SR
                seg += (
                    0.19 * np.sin(320 * t + 6 * (1 - np.exp(-t * 80))) * np.exp(-20 * t)
                    if j % 2 == 0
                    else 0.06 * random.normal(size=len(t)) * np.exp(-32 * t)
                )
    for ms in [71, 113, 173]:
        d = int(ms * SR / 1000)
        song[d:] += 0.13 * song[:-d]
    dest = Path("samples") / name
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "f32le",
            "-ar",
            str(SR),
            "-i",
            "-",
            "-metadata",
            "title=" + title,
            "-metadata",
            "artist=ChordMap Sessions",
            "-b:a",
            "96k",
            str(dest) + ".mp3",
        ],
        input=song.astype("f").tobytes(),
        check=True,
    )
    with tempfile.TemporaryDirectory() as tmp:
        result = analyze(dest.with_suffix(".mp3"), Path(tmp))
        print(
            title,
            result["tempo"],
            [c["symbol"] for c in result["chords"]],
            len(result["words"]),
        )
        dest.with_suffix(".json").write_text(json.dumps(result))


if __name__ == "__main__":
    render(
        "cedar",
        "Cedar Trail",
        88,
        [[50, 54, 57], [47, 50, 54], [43, 47, 50], [45, 49, 52]] * 3,
        True,
    )
    render(
        "afterglow",
        "Afterglow",
        104,
        [[45, 48, 52], [41, 45, 48], [48, 52, 55], [43, 47, 50]] * 4,
        False,
    )
