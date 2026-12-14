"""A rotation-equivariant chord and bass classifier with local temporal context."""

from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d

# Keep the order stable. Output columns are root-relative chord types followed
# by the score for this pitch class being the sounding bass.
QUALITIES = (
    "",
    "m",
    "5",
    "7",
    "maj7",
    "m7",
    "dim",
    "aug",
    "sus4",
    "sus2",
    "6",
    "m6",
    "add9",
    "m7b5",
    "9",
    "m9",
    "maj9",
    "dim7",
)
MODEL = Path(__file__).with_name("harmony-v1.npz")


def unit(x):
    return x / np.maximum(1e-8, np.linalg.norm(x, axis=-1, keepdims=True))


def features(midi, presence):
    """Pool peaks in semitone bins at multiple scales without beat quantization."""
    notes = np.arange(24, 96)
    fold = np.eye(12, dtype=np.float32)[notes % 12]
    low = unit(midi @ (fold * np.clip((65 - notes[:, None]) / 20, 0, 1) ** 2))
    high = unit(midi @ (fold * np.clip((notes[:, None] - 48) / 24, 0, 1)))
    pitch = unit(midi @ fold)
    x = np.stack([pitch, low, high, presence], axis=1).astype(np.float32)
    return np.concatenate(
        [
            x,
            gaussian_filter1d(x, 4, axis=0),
            gaussian_filter1d(x, 13, axis=0),
            maximum_filter1d(x[:, :2], size=11, axis=0),
        ],
        axis=1,
    )


def relative(x):
    # Each candidate root sees the same intervals. There are no absolute-key,
    # track ID, artist, duration, position or progression features.
    return np.stack(
        [np.roll(x, -i, axis=-1).reshape(len(x), -1) for i in range(12)], axis=1
    )


@lru_cache(1)
def weights():
    with np.load(MODEL, allow_pickle=False) as data:
        if tuple(data["qualities"]) != QUALITIES:
            raise ValueError("Incorrect chord vocabulary")
        return [(data[f"w{i}"], data[f"b{i}"]) for i in range(3)]


def predict(midi, presence):
    layers = weights()
    data = features(midi, presence)
    batches = []
    for i in range(0, len(data), 512):
        x = relative(data[i : i + 512])
        for j, (w, b) in enumerate(layers):
            x = x @ w + b
            if j < 2:
                np.maximum(x, 0, out=x)
        batches.append(x)
    logits = np.concatenate(batches)
    return logits[:, :, :-1].reshape(len(data), -1), logits[:, :, -1]
