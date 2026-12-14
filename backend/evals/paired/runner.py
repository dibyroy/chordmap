"""Immutable local runs. Reference data never enters the inference call."""

import json
import shutil
import subprocess
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from studio import audio
from studio.run import analyze
from studio.schema import Analysis

from .dataset import digest
from .metrics import score

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1]
DATA = BACKEND.parent / "data" / "eval"


def fingerprint(value):
    return sha256(
        json.dumps(value, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def sources(files):
    return fingerprint({f.name: digest(f) for f in files})


def pipeline():
    studio = BACKEND / "studio"
    files = [*studio.glob("*.py"), *studio.glob("*.npz"), BACKEND / "uv.lock"]
    return sources(files)


def revision():
    if shutil.which("git"):
        rev = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=BACKEND,
            check=False,
            capture_output=True,
            text=True,
        )
        if not rev.returncode:
            return rev.stdout.strip()
    return None


def write_json(file, value):
    tmp = file.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(file)


def prediction(file, audio_hash, mode, cache, code, fresh):
    key = fingerprint([audio_hash, code, audio.config(mode), audio.MODEL])
    path = cache / f"{key}.json"
    if not fresh and path.is_file():
        return Analysis.model_validate_json(path.read_bytes()).model_dump(), True
    # Isolated scratch space prevents accidentally picking up user corrections
    # or another track's stems. Keep only validated machine predictions.
    with TemporaryDirectory() as tmp:
        result = Analysis.model_validate(
            analyze(file, Path(tmp), mode=mode)
        ).model_dump()
    if result["config"].endswith(":fallback"):
        raise ValueError("Model fallback. " + " ".join(result["warnings"]))
    cache.mkdir(parents=True, exist_ok=True)
    write_json(path, result)
    return result, False


def aggregate(tracks):
    keys = sorted({k for t in tracks for k in t["metrics"]})
    result = {}
    for k in keys:
        values = [t["metrics"][k] for t in tracks if t["metrics"].get(k) is not None]
        if values:
            result[k] = {"mean": mean(values), "songs": len(values)}
    return result


def delta(current, baseline):
    return {
        k: v - baseline[k]
        for k, v in current.items()
        if v is not None and baseline.get(k) is not None
    }


def run(base, tracks, split, name, compare=None, fresh=False):
    if not tracks:
        raise ValueError(f"Add an audio file and chart under {base / split} first")
    folder = base / "runs" / name
    if folder.exists():
        raise ValueError(f"Run {name} already exists. Choose another --name")
    # Fingerprint parser output too. Different PDF extraction or changed
    # scoring rules invalidate an otherwise identical chart comparison.
    corpus = fingerprint([(t.identity(), asdict(t.sheet), t.labels) for t in tracks])
    scorer = sources(
        [HERE / "metrics.py", HERE / "sheet.py", BACKEND / "studio" / "benchmark.py"]
    )
    ref = None
    if compare:
        ref = json.loads(
            (base / "runs" / compare / "results.json").read_text(encoding="utf-8")
        )
        if (ref["split"], ref["corpus"], ref["scorer"]) != (split, corpus, scorer):
            raise ValueError(
                "Comparison requires identical split, songs, charts, metadata and scoring rules"
            )
        if ref["failures"]:
            raise ValueError("Cannot compare against an incomplete run")
    code = pipeline()
    output = {
        "version": 1,
        "name": name,
        "created": datetime.now(UTC).isoformat(),
        "split": split,
        "corpus": corpus,
        "scorer": scorer,
        "pipeline": code,
        "commit": revision(),
        "compare": compare,
        "tracks": [],
        "failures": [],
    }
    folder.mkdir(parents=True)
    for i, t in enumerate(tracks):
        print(f"[{i + 1}/{len(tracks)}] {t.name}", flush=True)
        try:
            a, cached = prediction(
                t.file, t.audio_hash, t.options.mode, base / "cache", code, fresh
            )
            row = score(t.sheet, a, t.labels, t.options.score_lyrics)
            row.update(
                t.identity(),
                file=t.file.relative_to(base).as_posix(),
                capo=t.sheet.capo,
                config=a["config"],
                seconds=a["seconds"],
                duration=a["duration"],
                language=a["language"],
                cached=cached,
                warnings=t.sheet.warnings + a["warnings"],
            )
            if ref:
                row["delta"] = delta(row["metrics"], ref["tracks"][i]["metrics"])
            output["tracks"].append(row)
            print(
                "  ",
                "cached" if cached else f"{a['seconds']:.2f}s",
                " ".join(
                    f"{k}={v:.1%}" for k, v in row["metrics"].items() if v is not None
                ),
                flush=True,
            )
            for warning in row["warnings"]:
                print("  ", warning)
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
            # Keep a long batch usable after a bad file, but never publish a
            # silently reduced denominator or let it serve as a baseline.
            output["failures"].append({"name": t.name, "error": str(exc)})
            print(f"  FAILED — {exc}", flush=True)
    if not output["failures"]:
        rows = output["tracks"]
        output["summary"] = aggregate(rows)
        output["placement_counts"] = dict(
            Counter(d["status"] for r in rows for d in r.get("placements", []))
        )
        tags = sorted({tag for r in rows for tag in r["options"]["tags"]})
        output["tags"] = {
            tag: aggregate([r for r in rows if tag in r["options"]["tags"]])
            for tag in tags
        }
        if ref:
            for k, item in output["summary"].items():
                item["delta"] = item["mean"] - ref["summary"][k]["mean"]
    write_json(folder / "results.json", output)
    return folder, output
