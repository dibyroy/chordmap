"""Discover private recording/chart pairs and reject ambiguous or leaking splits."""

from dataclasses import dataclass
from hashlib import file_digest, sha256
from itertools import groupby
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from studio import audio, languages

from .metrics import read_lab
from .sheet import Sheet, parse

AUDIO = {".mp3", ".wav", ".flac", ".m4a"}
CHART = {".pdf", ".txt"}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    group: str | None = Field(default=None, min_length=1)
    tags: list[str] = Field(default_factory=list)
    capo: int | None = Field(default=None, ge=0, le=12)
    shift: int = Field(default=0, ge=-12, le=12)
    mode: str = "auto"
    score_lyrics: bool = True


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


@dataclass
class Track:
    name: str
    file: Path
    audio_hash: str
    reference_hash: str
    options: Options
    sheet: Sheet
    labels: list | None

    def identity(self):
        return {
            "name": self.name,
            "audio": self.audio_hash,
            "chart": self.reference_hash,
            "options": self.options.model_dump(),
        }


def track(name, files):
    def one(extensions, optional=False):
        paths = [p for p in files if p.suffix.lower() in extensions]
        if len(paths) == 1:
            return paths[0]
        if optional and not paths:
            return None
        raise ValueError(
            f"Expected one {' or '.join(sorted(extensions))} file, found {len(paths)}"
        )

    file, chart = one(AUDIO), one(CHART)
    config, lab = one({".json"}, True), one({".lab"}, True)
    opts = Options.model_validate_json(config.read_bytes()) if config else Options()
    if opts.mode not in languages.MODES:
        raise ValueError(f"Invalid lyric mode {opts.mode!r}")
    if file.stat().st_size > 300 * 1024**2:
        raise ValueError("Recording exceeds 300 MB")
    _, _, duration, _ = audio.probe(file)
    sheet = parse(chart, opts.capo, opts.shift)
    labels = read_lab(lab) if lab else None
    if labels and labels[-1][1] > duration + 0.1:
        raise ValueError(".lab timestamps exceed the recording")
    ref = sha256((digest(chart) + (digest(lab) if lab else "")).encode()).hexdigest()
    return Track(name, file, digest(file), ref, opts, sheet, labels)


def discover(base, splits=("dev", "test")):
    data, errors = {}, []
    groups, audio_ids = {}, {}
    for split in splits:
        folder = base / split
        folder.mkdir(parents=True, exist_ok=True)
        data[split] = []

        # Flat collections require matching stems. In a song subfolder the
        # original download filenames can be kept, including long PDF titles.
        def key(p, folder=folder):
            return (
                p.stem
                if p.parent == folder
                else p.parent.relative_to(folder).as_posix()
            )

        files = [
            p
            for p in folder.rglob("*")
            if p.is_file()
            and p.suffix.lower() in AUDIO | CHART | {".lab", ".json"}
            and not any(v.startswith(".") for v in p.relative_to(folder).parts)
        ]
        for name, collection in groupby(sorted(files, key=key), key=key):
            label = f"{split}/{name}"
            try:
                t = track(name, list(collection))
                if t.audio_hash in audio_ids:
                    raise ValueError(
                        f"Duplicate recording of {audio_ids[t.audio_hash]}"
                    )
                group = (t.options.group or Path(t.name).name).strip().casefold()
                if not group:
                    raise ValueError("Empty song group")
                if group in groups and groups[group] != split:
                    raise ValueError(f"Group {group!r} occurs in both dev and test")
                groups[group] = split
                audio_ids[t.audio_hash] = label
                data[split].append(t)
            except (OSError, ValueError) as exc:
                errors.append(f"{label} — {exc}")
    if errors:
        raise ValueError("\n".join(errors))
    return data
