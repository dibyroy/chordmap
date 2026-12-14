"""Train offline on a fixed subset of GuitarSet. Never read library recordings."""

import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile

import mir_eval
import numpy as np
import soundfile as sf
import torch
from torch import nn

from . import music
from .recognizer import MODEL, QUALITIES, features

HISTORY = Path(__file__).resolve().parents[2] / "docs" / "guitarset.csv"


def split(track):
    if track in DEVELOPMENT:
        return "dev"
    if track.startswith("05_") or track.split("-")[0].endswith("3"):
        return "test"
    return "train"


with HISTORY.open() as stream:
    DEVELOPMENT = {r["track"] for r in csv.DictReader(stream)}


def cache_features(microphones, cache):
    """Cache unlabelled, deterministic signal features only."""
    cache.mkdir(parents=True, exist_ok=True)
    with ZipFile(microphones) as z:
        for item in z.namelist():
            if not item.endswith("_comp_mic.wav") or item.startswith("__"):
                continue
            name = Path(item).name.removesuffix("_comp_mic.wav")
            if split(name) != "train":
                continue
            path = cache / (name + ".npz")
            if path.exists():
                continue
            with z.open(item) as file:
                x, sr = sf.read(file, dtype="float32")
            if sr != music.SR:
                raise ValueError("Unexpected sample rate")
            _, _, presence, midi = music.evidence(x, include_notes=True)
            np.savez(
                path,
                presence=presence,
                midi=midi,
            )


def labels(jams, name):
    obj = json.loads(jams.read(name + "_comp.jams"))
    return [a["data"] for a in obj["annotations"] if a["namespace"] == "chord"][-1]


def supervision(value):
    root, q, extras, inv = mir_eval.chord.split(value)
    pc = mir_eval.chord.pitch_class_to_semitone(root)
    bass = (pc + mir_eval.chord.scale_degree_to_semitone(inv)) % 12
    quality = {
        "maj": "",
        "min": "m",
        "min7": "m7",
        "maj6": "6",
        "min6": "m6",
        "hdim7": "m7b5",
        "min9": "m9",
        "minmaj7": "m",
        "13": "7",
        "min13": "m7",
        "11": "7",
        "maj13": "maj7",
    }.get(q, q)
    if not q:
        quality = "5" if extras == {"1", "5"} else None
    if q == "maj" and extras in ({"2"}, {"9"}):
        quality = "add9"
    if quality not in QUALITIES:
        return -1, bass
    return pc * len(QUALITIES) + QUALITIES.index(quality), bass


def examples(cache, annotations):
    with ZipFile(annotations) as z:
        for file in sorted(cache.glob("*.npz")):
            if split(file.stem) != "train":
                continue
            with np.load(file) as spec:
                data = features(spec["midi"], spec["presence"])
            target = np.full((len(data), 2), -1, dtype=np.int64)
            for annotation in labels(z, file.stem):
                start = annotation["time"]
                # Omit uncertain transition frames when fitting the classifier.
                lo = round((start + 0.08) / music.DT)
                hi = round((start + annotation["duration"] - 0.08) / music.DT)
                if hi > lo:
                    target[lo:hi] = supervision(annotation["value"])
            keep = target[:, 0] >= 0
            yield data[keep], target[keep]


def synthetic(n, rng):
    """Randomized voicings protect chord types rare in the real training set."""
    midi = np.zeros((n, 72), np.float32)
    y = np.empty((n, 2), np.int64)
    bass = np.zeros((n, 12), np.float32)
    for i in range(n):
        pc = int(rng.integers(12))
        q = int(rng.integers(len(QUALITIES)))
        shape = music.SHAPES[QUALITIES[q]]
        bottom = pc if rng.random() < 0.8 else (pc + int(rng.choice(shape))) % 12
        y[i] = pc * len(QUALITIES) + q, bottom
        bass[i, bottom] = 1
        pitches = [bottom + 12] + [
            (pc + s) % 12 + 12 * int(rng.integers(2, 4)) for s in shape
        ]
        noise = rng.random() ** 2
        for pitch in pitches:
            gain = rng.uniform(0.4, 1.25)
            for harm in (0, 12, 19, 24, 28):
                if pitch + harm < 72:
                    midi[i, pitch + harm] += gain * (
                        1 if not harm else rng.uniform(0.04, 0.6) * noise
                    )
        midi[i, rng.integers(19, 55)] += 0.7 * noise
    # Synthetic examples are stationary tones, never pool two unrelated chords.
    x = features(midi, bass)
    x[:, 4:8] = x[:, 8:12] = x[:, :4]
    x[:, 12:] = x[:, :2]
    return x, y


def train(cache, annotations, out):
    torch.set_num_threads(2)
    torch.manual_seed(192)
    rng = np.random.default_rng(192)
    train_data = list(examples(cache, annotations))
    if len(train_data) != 76:
        raise ValueError("Expected 76 training recordings")
    train_data.append(synthetic(12000, rng))
    x, y = (torch.from_numpy(np.concatenate(a)) for a in zip(*train_data))
    net = nn.Sequential(
        nn.Linear(x.size(1) * 12, 96),
        nn.ReLU(),
        nn.Dropout(0.15),
        nn.Linear(96, 64),
        nn.ReLU(),
        nn.Linear(64, len(QUALITIES) + 1),
    )
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    rolls = (torch.arange(12)[None, :] + torch.arange(12)[:, None]) % 12
    for epoch in range(18):
        total = 0
        for idx in torch.randperm(len(x)).split(512):
            inputs = x[idx]
            inputs = inputs * (0.88 + 0.24 * torch.rand(len(idx), 1, 12))
            inputs = inputs + torch.rand_like(inputs) * 0.045
            xr = inputs[:, :, rolls].transpose(1, 2).flatten(2)
            logits = net(xr)
            loss = nn.functional.cross_entropy(logits[:, :, :-1].flatten(1), y[idx, 0])
            loss += 0.25 * nn.functional.cross_entropy(logits[:, :, -1], y[idx, 1])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        print(epoch, round(total / len(x), 3))
    params = {}
    for i, layer in enumerate([net[0], net[3], net[5]]):
        params[f"w{i}"] = layer.weight.detach().numpy().T.copy()
        params[f"b{i}"] = layer.bias.detach().numpy()
    np.savez_compressed(out, qualities=QUALITIES, **params)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--output", type=Path, default=MODEL)
    args = parser.parse_args()
    cache_features(args.audio, args.cache)
    train(args.cache, args.annotations, args.output)
