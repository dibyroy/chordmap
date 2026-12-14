"""Check private pairs, run ChordMap, and compare fixed development or test sets."""

import argparse
import re
import shutil
import sys
from dataclasses import asdict
from datetime import UTC, datetime

from studio import audio

from .dataset import discover
from .runner import BACKEND, DATA, run, write_json


def run_id(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", name):
        raise argparse.ArgumentTypeError("Use letters, digits, dashes and underscores")
    return name


def demo(base):
    # Original score used to synthesize the bundled audio in studio.examples.
    folder = base / "demo"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BACKEND / "samples" / "cedar.mp3", folder / "cedar.mp3")
    symbols = ["D", "Bm", "G", "A"] * 3
    (folder / "cedar.txt").write_text(
        "[Instrumental]\n" + " | ".join(symbols) + "\n", encoding="utf-8"
    )
    (folder / "cedar.lab").write_text(
        "".join(
            f"{i * 240 / 88:.6f} {(i + 1) * 240 / 88:.6f} {s}\n"
            for i, s in enumerate(symbols)
        ),
        encoding="utf-8",
    )
    write_json(folder / "cedar.json", {"mode": "instrumental", "tags": ["synthetic"]})


def main(argv=None, base=DATA):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init", help="Create private dev and test folders")
    sub.add_parser(
        "check", help="Validate pairs and preview extracted chords and words"
    )
    view = sub.add_parser("view", help="Play one report on localhost")
    view.add_argument("name", type=run_id)
    view.add_argument("--port", type=int, default=3741)
    for action, help_text in (
        ("run", "Analyze the development set or explicit holdout"),
        ("demo", "Try the bundled Cedar Trail recording"),
    ):
        p = sub.add_parser(action, help=help_text)
        p.add_argument(
            "--name", type=run_id, default=datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        )
        p.add_argument("--compare", type=run_id, metavar="BASELINE")
        p.add_argument(
            "--fresh", action="store_true", help="Ignore predictions cached on disk"
        )
        p.add_argument(
            "--mix-only",
            action="store_true",
            help="Disable source separation for this experiment",
        )
        if action == "run":
            p.add_argument("--split", choices=("dev", "test"), default="dev")
    args = parser.parse_args(argv)
    if args.action == "view":
        import uvicorn

        from .view import viewer

        uvicorn.run(
            viewer(base, args.name), host="127.0.0.1", port=args.port, access_log=False
        )
        return 0
    if args.action == "init":
        for split in ("dev", "test"):
            (base / split).mkdir(parents=True, exist_ok=True)
        print(
            f"Put each audio/chart pair in its own folder under {base / 'dev'}. Reserve other songs in test."
        )
        return 0
    if args.action == "demo":
        demo(base)
        tracks = discover(base, ("demo",))["demo"]
        split = "demo"
    else:
        sets = discover(base)
        if args.action == "check":
            preview = {}
            for split, tracks in sets.items():
                for t in tracks:
                    s = t.sheet
                    print(
                        f"{split}/{t.name} — {len(s.positions)} chords, {len(s.words)} words, capo {s.capo}, shift {t.options.shift:+d}, {t.options.mode}"
                    )
                    for w in s.warnings:
                        print(" ", w)
                    record = asdict(s)
                    for position in record["positions"]:
                        index = position["word"]
                        position["lyric"] = (
                            s.words[index] if index is not None else None
                        )
                    preview[f"{split}/{t.name}"] = record
            if not preview:
                raise ValueError(
                    f"No pairs found. Add a recording and chart under {base / 'dev'}"
                )
            write_json(base / "check.json", preview)
            print("Inspect chart extraction in", base / "check.json")
            return 0
        split = args.split
        tracks = sets[split]
    if args.mix_only:
        audio.SEPARATE = False
    folder, output = run(base, tracks, split, args.name, args.compare, args.fresh)
    from .report import report

    report(folder, output)
    print("Report", folder / "report.html")
    if output["failures"]:
        print(
            "Incomplete run. Fix failed tracks and rerun with a new name. Completed predictions are cached."
        )
        return 1
    for k, v in output["summary"].items():
        change = f"  {100 * v['delta']:+.2f} pp" if "delta" in v else ""
        print(f"{k:18s} {v['mean']:7.2%}  n={v['songs']}{change}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
