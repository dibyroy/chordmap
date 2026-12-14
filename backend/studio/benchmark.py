"""Evaluate a frozen chord provider on development and reserved GuitarSet tracks."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from . import music
from .audio import SR, decode
from .evaluate import compare, reference
from .train import labels, split


def boundary_f1(predicted, expected, tolerance=0.2):
    """Maximum one-to-one matches in ordered lists within a fixed tolerance."""
    i = j = hits = 0
    total = len(predicted) + len(expected)
    while i < len(predicted) and j < len(expected):
        delta = predicted[i] - expected[j]
        if abs(delta) <= tolerance + 1e-9:
            hits += 1
            i += 1
            j += 1
        elif delta < 0:
            i += 1
        else:
            j += 1
    return round(2 * hits / total, 4) if total else 1.0


def measure(mix, truth, detector):
    events, _ = detector(mix)
    metrics = compare(events, truth, len(mix) / SR)
    metrics["boundary_f1"] = boundary_f1(
        [e["start"] for e in events[1:]], [t for t, _ in truth[1:]]
    )
    # Count covered seconds, including missed and unsupported labels. These are
    # diagnostic measures separate from the single prediction used for scoring.
    covered = flagged = errors = flagged_errors = 0
    for i, (start, symbol) in enumerate(truth):
        end = truth[i + 1][0] if i + 1 < len(truth) else len(mix) / SR
        for event in events:
            overlap = min(event["end"], end) - max(event["start"], start)
            if overlap <= 0:
                continue
            wrong = event["symbol"] != symbol
            errors += overlap * wrong
            flagged += overlap * event["review"]
            flagged_errors += overlap * event["review"] * wrong
            if not wrong or symbol in event.get("alternatives", []):
                covered += overlap
    duration = len(mix) / SR - truth[0][0]
    if "alternatives" in events[0]:
        metrics["candidate_coverage"] = round(covered / duration, 4)
    metrics.update(
        scored_seconds=round(duration, 4),
        error_seconds=round(errors, 4),
        review_seconds=round(flagged, 4),
        review_error_seconds=round(flagged_errors, 4),
    )
    return metrics


def evaluate(audio_file, annotations, detectors):
    with (
        ZipFile(audio_file) as audio,
        ZipFile(annotations) as jams,
        TemporaryDirectory() as tmp,
    ):
        clip = Path(tmp) / "audio.wav"
        for name in sorted(audio.namelist()):
            if not name.endswith("_comp_mic.wav") or name.startswith("__"):
                continue
            track = Path(name).name.removesuffix("_comp_mic.wav")
            group = split(track)
            if group == "train":
                continue
            truth = reference({"data": labels(jams, track)})
            clip.write_bytes(audio.read(name))
            mix = decode(clip).mean(axis=1)
            row = {"track": track, "split": group}
            for label, detector in detectors.items():
                row.update(
                    {
                        f"{label}_{key}": val
                        for key, val in measure(mix, truth, detector).items()
                    }
                )
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Also run studio.baseline from the historical checkout",
    )
    args = parser.parse_args()
    detectors = {}
    if args.baseline:
        from . import baseline

        detectors["old"] = baseline.detect
    detectors["new"] = music.detect
    rows = list(evaluate(args.audio, args.annotations, detectors))
    for group, count in (("dev", 42), ("test", 62)):
        tracks = [row for row in rows if row["split"] == group]
        if len({row["track"] for row in tracks}) != count or len(tracks) != count:
            raise ValueError(f"Expected {count} distinct {group} recordings")
        print(group, count)
        for k in tracks[0]:
            if k not in ("track", "split"):
                vals = [row[k] for row in tracks if row[k] is not None]
                print(k, round(float(np.mean(vals)), 5) if vals else None)
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
