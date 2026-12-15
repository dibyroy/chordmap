"""Optional, local ChordFormer ensemble. Never download or import upstream code."""

import hashlib
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

# Akram et al., ChordFormer, research release 3da11c078c802b3f5a2ff0f6f8ec184a41537844.
# Pin all five folds. Never load an arbitrary pickle or silently use a subset.
DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "models" / "chordformer"
HASHES = (
    "2c496ad69036bd58e59a78ec1f42f60c23840c20553f08c8dd8f93b0711f5c57",
    "c6072f4237bc64472bb0efc5e6ced5a8e76b15fd5a171d6b250fe88029d6647d",
    "239a96e76da24c0d654739d2657e1f8341dd649cb052ce90437b4b22a8ff6e51",
    "0e04b933293ad7cb6895c91a63aa6940832adb46a1b895e77afd3d837a24af1b",
    "e46e18ff3f2b3f8bef8446b744f4b544d4e6d98cf937ae2b98d42bb22b3da906",
)
HEADS = (73, 13, 4, 4, 3, 3)
FRAME_LIMIT = 1000  # Training window, ~23 seconds. Bound quadratic attention memory.
OVERLAP = 200


def engine():
    value = os.getenv("CHORDMAP_ENGINE", "v22" if DIRECTORY.is_dir() else "v20")
    if value not in ("v20", "v21", "v22"):
        raise ValueError("CHORDMAP_ENGINE must be v20, v21 or v22")
    return value


def checkpoint(fold):
    return DIRECTORY / f"chordformer_head16(1.0,1.0)_s{fold}.best.sdict"


@lru_cache(maxsize=1)
def models(device):
    import torch
    from torchaudio.models import Conformer

    result = []
    for fold, expected in enumerate(HASHES):
        with checkpoint(fold).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                raise ValueError(f"Invalid ChordFormer fold {fold}")
            file.seek(0)
            weights = torch.load(file, map_location="cpu", weights_only=True)["net"]
        encoder = Conformer(
            input_dim=256,
            num_heads=16,
            ffn_dim=1024,
            num_layers=4,
            depthwise_conv_kernel_size=31,
            use_group_norm=True,
            convolution_first=True,
        )
        projection = torch.nn.Linear(256, sum(HEADS))
        # Only chordfor is on the inference path. final_fc1 is unused.
        encoder.conformer_layers.load_state_dict(
            {
                k.removeprefix("chordfor.conformer_layers."): v
                for k, v in weights.items()
                if k.startswith("chordfor.conformer_layers.")
            }
        )
        projection.load_state_dict(
            {
                k.removeprefix("chordfor.output_layer."): v
                for k, v in weights.items()
                if k.startswith("chordfor.output_layer.")
            }
        )
        result.append((encoder.eval().to(device), projection.eval().to(device)))
    return result


def features(mix):
    import librosa

    # The release uses a 288-bin hybrid CQT, converted to dB relative to the
    # whole song before cropping 18 bins at each edge (C1 through B7).
    x = librosa.resample(mix, orig_sr=44100, target_sr=22050)
    spectrum = librosa.hybrid_cqt(
        x,
        sr=22050,
        hop_length=512,
        fmin=librosa.note_to_hz("F#0"),
        bins_per_octave=36,
        n_bins=288,
        tuning=None,
    )
    db = librosa.amplitude_to_db(np.abs(spectrum), ref=np.max)
    return np.ascontiguousarray(db[18:270].T, dtype=np.float32)


def windows(size):
    """Crossfade posteriors so no internal attention-window edge is exposed."""
    start = 0
    while start < size:
        end = min(start + FRAME_LIMIT, size)
        weight = np.ones(end - start, np.float32)
        ramp = np.arange(1, OVERLAP + 1) / (OVERLAP + 1)
        if start:
            weight[:OVERLAP] = ramp
        if end < size:
            weight[-OVERLAP:] = 1 - ramp
        yield slice(start, end), weight
        if end == size:
            break
        start = end - OVERLAP


def predict(mix, device):
    """Return averaged structural probabilities at the decoder's 11,025/512 Hz."""
    import torch

    ensemble = models(device)
    data = features(mix)
    out = np.zeros((len(data), sum(HEADS)), np.float32)
    with torch.inference_mode():
        for region, weight in windows(len(data)):
            x = torch.from_numpy(data[region]).to(device)
            x = torch.nn.functional.pad(x, (0, 4))[None]
            lengths = torch.tensor([x.shape[1]], device=device)
            total = torch.zeros((x.shape[1], sum(HEADS)), device=device)
            for encoder, projection in ensemble:
                encoded, _ = encoder(x, lengths)
                heads = projection(encoded[0]).split(HEADS, dim=1)
                total += torch.cat([h.softmax(1) for h in heads], dim=1)
            out[region] += weight[:, None] * (total / len(ensemble)).cpu().numpy()
    if not np.isfinite(out).all():
        raise ValueError("Non-finite ChordFormer output")
    # CQT is centered at sample zero with twice the native frame rate.
    count = (len(mix) + 3) // 4 // 512 + 1
    index = np.minimum(2 * np.arange(count), len(out) - 1)
    return tuple(np.split(out[index], np.cumsum(HEADS)[:-1], axis=1))


# Quality -> (triad block, seventh, ninth, thirteenth). The model's
# seventh classes are absent, major, minor, diminished, in that order.
COMPONENTS = {
    "": (0, 0, 0, 0),
    "7": (0, 2, 0, 0),
    "maj7": (0, 1, 0, 0),
    "m": (1, 0, 0, 0),
    "m7": (1, 2, 0, 0),
    "sus4": (2, 0, 0, 0),
    "sus2": (3, 0, 0, 0),
    "dim": (4, 0, 0, 0),
    "dim7": (4, 3, 0, 0),
    "m7b5": (4, 2, 0, 0),
    "aug": (5, 0, 0, 0),
    "add9": (0, 0, 1, 0),
    "9": (0, 2, 1, 0),
    "m9": (1, 2, 1, 0),
    "maj9": (0, 1, 1, 0),
    "6": (0, 0, 0, 1),
    "m6": (1, 0, 0, 1),
}


def votes(heads, vocab, template_fit):
    """Prefer ChordFormer where it is decisive and local note evidence is weak."""
    triads, bass, seventh, ninth, _, thirteenth = heads
    # Strong local template matches and ambiguous neural frames get little
    # or no adjustment. Ignore the no-chord class for this confidence gate.
    certainty = np.clip((triads[:, 1:].max(1) - 0.45) / 0.35, 0, 1)
    fit = gaussian_filter1d(template_fit, 6)
    weight = certainty * np.clip((0.98 - fit) / 0.10, 0, 1)
    out = np.empty((len(triads), len(vocab)), np.float32)
    for i, (root, quality) in enumerate(vocab):
        if quality == "5":
            # A power chord is deliberately ambiguous about the third.
            p = triads[:, 1 + root] + triads[:, 13 + root]
            s = n = t = 0
        else:
            kind, s, n, t = COMPONENTS[quality]
            p = triads[:, 1 + 12 * kind + root]
        color = 0.06 * seventh[:, s] + 0.03 * (ninth[:, n] + thirteenth[:, t])
        out[:, i] = p * (0.16 + color) + 0.025 * bass[:, root + 1]
    return out * weight[:, None]
