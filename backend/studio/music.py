"""Pitch-class evidence, sequence decoding and conservative structural estimates."""

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import resample_poly

from . import (
    arrangement,
    cadence,
    changes,
    chordformer,
    downbeat,
    phrasing,
    pulse,
    recognizer,
    recurring,
    refinement,
    resolution,
    tempo as tempo_tracker,
    tonality,
    voicing,
)
from .audio import SR

NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
SHAPES = {
    "": [0, 4, 7],
    "m": [0, 3, 7],
    "5": [0, 7],
    "7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],
    "dim": [0, 3, 6],
    "aug": [0, 4, 8],
    "sus4": [0, 5, 7],
    "sus2": [0, 2, 7],
    "6": [0, 4, 7, 9],
    "m6": [0, 3, 7, 9],
    "add9": [0, 2, 4, 7],
    "m7b5": [0, 3, 6, 10],
    "9": [0, 2, 4, 7, 10],
    "m9": [0, 2, 3, 7, 10],
    "maj9": [0, 2, 4, 7, 11],
    "dim7": [0, 3, 6, 9],
}
VOCAB = [(i, q) for i in range(12) for q in SHAPES]
RATE, HOP = 11025, 512
DT = HOP / RATE


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1.0e-8)


def evidence(signal, *, include_notes=False):
    """Sub-bin parabolic peak interpolation, global detuning and low register profile."""
    x = resample_poly(signal, 1, 4)
    win = np.hanning(3200).astype(np.float32)
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, 1600), 3200)[::HOP]
    peaks = []
    for i in range(0, len(windows), 512):
        spectrum = abs(np.fft.rfft(windows[i : i + 512] * win, 8192))[:, :930]
        frame, bin_ = np.where(
            (spectrum[:, 1:-1] > spectrum[:, :-2])
            & (spectrum[:, 1:-1] > spectrum[:, 2:])
            & (spectrum[:, 1:-1] > 0.04 * spectrum.max(1, keepdims=True))
        )
        bin_ += 1
        a, b, c = [spectrum[frame, bin_ + k] for k in (-1, 0, 1)]
        freq = (bin_ + 0.5 * (a - c) / (a - 2 * b + c)) * RATE / 8192
        keep = freq > 35
        peaks.append(((frame + i)[keep], 69 + 12 * np.log2(freq[keep] / 440), b[keep]))
    index, note, power = map(np.concatenate, zip(*peaks))
    offset = np.angle(np.sum(power * np.exp(2j * np.pi * note))) / (2 * np.pi)
    pc = np.round(note - offset).astype(int) % 12
    w = power**0.56 * np.exp(-3 * (note - offset - np.round(note - offset)) ** 2)

    def pool(weights):
        mat = np.zeros((len(windows), 12))
        np.add.at(mat, (index, pc), weights)
        return gaussian_filter1d(mat, 1.1, axis=0)

    result = pool(w), pool(w * np.clip((65 - note) / 16, 0, 1) ** 2)
    if not include_notes:
        return result
    # Track the lowest salient spectral peak independently from pitch-class
    # energy, which includes upper octaves of the same pitch.
    peak = np.zeros(len(windows))
    np.maximum.at(peak, index, power)
    strong = (
        (power >= 0.22 * peak[index])
        & (note < 60)
        & (np.abs(note - offset - np.round(note - offset)) < 0.38)
    )
    lowest = np.full(len(windows), 127)
    np.minimum.at(lowest, index[strong], np.round(note[strong] - offset).astype(int))
    presence = np.eye(12)[lowest % 12] * (lowest < 127)[:, None]
    midi = np.zeros((len(windows), 72), np.float32)
    np.add.at(
        midi, (index, np.clip(np.round(note - offset).astype(int) - 24, 0, 71)), w
    )
    return *result, presence, gaussian_filter1d(midi, 1.1, axis=0)


def bass_path(path, presence):
    """Persist inversions only when the lowest note holds across multiple frames."""
    out = np.full(len(path), -1)
    edges = np.r_[0, np.flatnonzero(np.diff(path)) + 1, len(path)]
    stable = gaussian_filter1d(presence, 2, axis=0)
    for a, b in zip(edges, edges[1:]):
        if path[a] >= len(VOCAB):
            continue
        root, quality = VOCAB[path[a]]
        x = stable[a:b]
        pitch = x.argmax(1)
        valid = (x.max(1) > 0.67) & np.isin((pitch - root) % 12, SHAPES[quality])
        runs = np.r_[0, np.flatnonzero(np.diff(pitch)) + 1, len(pitch)]
        accepted = []
        for i, j in zip(runs, runs[1:]):
            if j - i >= 20 and valid[i:j].mean() > 0.87:
                accepted.append((a + i, a + j, int(pitch[i])))
        if len(accepted) < 2 or sum(j - i for i, j, _ in accepted) < 0.9 * (b - a):
            continue
        for i, (left, right, note) in enumerate(accepted):
            start = a if not i else (accepted[i - 1][1] + left) // 2
            end = b if i == len(accepted) - 1 else (right + accepted[i + 1][0]) // 2
            out[start:end] = note
    return out


def key(profile):
    if not profile.any():
        return None
    i = int((tonality.PROFILES @ profile).argmax())
    return NOTES[i % 12] + ("m" if i >= 12 else "")


def weak_accompaniment(mix, harmony):
    # A separator can put nearly all pitched content into vocals or bass.
    # Boosting the residual then mistakes vocal leakage for an upper chord.
    return harmony is not None and 0 < np.std(harmony) < 0.055 * np.std(mix)


def detect(mix, harmony=None, bass=None, *, heads=None, enhance=False):
    raw, low, presence, midi = evidence(mix, include_notes=True)
    return decode_chords(
        raw,
        low,
        presence,
        midi,
        len(mix) / SR,
        harmony,
        bass,
        weak=weak_accompaniment(mix, harmony),
        heads=heads,
        enhance=enhance,
    )


def sustained_pair(midi, presence):
    """Find two fixed pitches above an independently moving bass.

    Work in separate octaves so the drone's tonic cannot mask a new bass
    note an octave below. Leave a lone pedal, a held chord and stationary
    bass alone. A sustained pair by itself need not imply changing harmony.
    """
    if len(midi) * DT < 8 or np.sum(presence.mean(0) > 0.08) < 3:
        return ()
    floor, peak = np.percentile(midi[:, :48], [12, 85], axis=0)
    strong = floor > max(1e-6, 0.32 * np.percentile(midi.max(1), 70))
    idx = np.flatnonzero(strong & (floor >= 0.48 * peak))
    if len(idx) != 2 or idx[1] - idx[0] not in (5, 7):
        return ()
    # There must be moving notes below the pair, independent of both pitches.
    below = midi[:, : idx[0]]
    if np.sum((below > 0.25 * floor[idx].min()).mean(0) > 0.08) < 3:
        return ()
    return tuple(idx)


def attenuate_pair(raw, low, midi, pair):
    """Subtract only the sustained part. Preserve onsets at the same pitch."""
    raw, low, midi = raw.copy(), low.copy(), midi.copy()
    for i in pair:
        floor = np.percentile(midi[:, i], 12)
        midi[:, i] = np.maximum(0, midi[:, i] - floor)
        pc = i % 12
        raw[:, pc] = np.maximum(0, raw[:, pc] - floor)
        weight = np.clip((65 - (i + 24)) / 16, 0, 1) ** 2
        low[:, pc] = np.maximum(0, low[:, pc] - weight * floor)
    return raw, low, midi


def decode_chords(
    raw, low, presence, midi, duration, harmony=None, bass=None, *, weak=False,
    heads=None, enhance=False,
):
    # Silence or a missing stem cannot corroborate the mix. In particular
    # an empty bass track must not create false disagreement review flags.
    if harmony is None or bass is None or not np.any(harmony) or not np.any(bass):
        harmony = bass = None
    pair = sustained_pair(midi, presence)
    if pair:
        raw, low, midi = attenuate_pair(raw, low, midi, pair)
    chroma = unit(raw)
    bass_pc = unit(low)
    disagreement = np.zeros(len(raw), bool)
    if harmony is not None and bass is not None:

        def stem_profiles(signal):
            if not pair:
                return evidence(signal)
            raw, low, _, notes = evidence(signal, include_notes=True)
            return attenuate_pair(raw, low, notes, pair)[:2]

        other, _ = stem_profiles(harmony)
        stem, bottom = stem_profiles(bass)
        blend = unit(other + 0.65 * stem)
        disagreement = (blend * chroma).sum(1) < 0.55
        weight = np.where(disagreement, 0.28, 0.72)[:, None]
        chroma = unit((1 - weight) * chroma + weight * blend)
        bass_pc = unit(0.35 * bass_pc + 0.65 * unit(bottom))
    # Suppress the broadband floor of saturated recordings and stationary
    # pitches that persist despite harmonic motion (pedal tones or drones).
    chroma = unit(
        np.maximum(0, chroma - 0.85 * np.percentile(chroma, 15, axis=1, keepdims=True))
    )
    floor = np.percentile(chroma, 10, axis=0)
    drone = floor > 0.22
    if (
        len(chroma) * DT > 6
        and 0 < drone.sum() <= 2
        and np.max(chroma.std(axis=0)) > 0.15
    ):
        chroma = unit(np.maximum(0, chroma - 0.9 * floor * drone))
    # Pool a little surrounding context for thin arpeggios. Preserve attacks.
    chroma = unit(0.65 * chroma + 0.35 * gaussian_filter1d(chroma, 5, axis=0))
    templates = np.zeros((len(VOCAB), 12))
    penalty = []
    for row, (r, q) in zip(templates, VOCAB):
        row[(np.array(SHAPES[q]) + r) % 12] = 1
        row[r] = 1.13
        penalty.append(
            (0.026 if q in ("maj7", "7", "m7") else 0.062)
            if len(SHAPES[q]) == 4
            else 0.05
            if q
            else 0
        )
        if len(SHAPES[q]) > 4:
            penalty[-1] = 0.091
        if q == "5":
            penalty[-1] = 0.062
        if q == "maj7":
            penalty[-1] = 0.032
        if q == "m":
            penalty[-1] = 0
    cosine = chroma @ unit(templates).T
    roots = np.array([r for r, q in VOCAB])
    context = gaussian_filter1d(chroma, 70, axis=0)
    scores = (
        cosine
        - penalty
        + 0.055 * bass_pc[:, roots]
        + 0.018 * (unit(context) @ unit(templates).T)
    )
    logits, bass_logits = recognizer.predict(midi, presence)
    acoustic = logits - logits.max(axis=1, keepdims=True)
    constraint = np.clip((0.985 - cosine.max(1, keepdims=True)) / 0.065, 0, 1)
    # Avoid splicing a learned context across a fast change. Both sides of
    # the candidate must have similar pitch content for the net to dominate.
    local = unit(raw)
    edges = np.pad(local, ((5, 5), (0, 0)), mode="edge")
    stable = (edges[10:] * edges[:-10]).sum(1)
    constraint *= np.clip((stable[:, None] - 0.5) * 2, 0, 1)
    density = (unit(raw) > 0.14).sum(1)
    constraint *= np.clip((9 - gaussian_filter1d(density.astype(float), 6)) / 3, 0, 1)[
        :, None
    ]
    scores = (
        scores
        - scores.max(axis=1, keepdims=True)
        + 0.036 * constraint * np.maximum(acoustic, -8)
    )
    use_stems = harmony is not None and bass is not None and duration >= 3 and not weak
    if enhance and use_stems and heads is not None:
        local_path_scores = scores.copy()
    if heads is not None:
        votes = chordformer.votes(heads, VOCAB, cosine.max(1))
        scores += votes - votes.max(axis=1, keepdims=True)
    scores += 0.9
    energy = raw.max(1)
    silent = (energy < max(0.0005, np.percentile(energy, 90) * 0.025)) | (
        cosine.max(1) < 0.59
    )
    scores = np.column_stack([scores, np.where(silent, 1.3, 0.28)])
    # Viterbi transition cost is lower for clear templates. Strong short events can outweigh it.
    scores[silent, :-1] = 0
    cost = 1.28 * np.where(cosine.max(1) < 0.95, 1.48, 1.1)
    original = arrangement.sequence(scores, cost)
    path = tonality.refine(original, scores, cost, chroma, VOCAB, DT)
    pedal = np.full(len(path), -1)
    if use_stems:
        upper = arrangement.register(harmony, 43, 72, RATE, HOP, extend=True)
        lower = arrangement.register(bass, 28, 54, RATE, HOP)
        for i in pair:
            pc = i % 12
            upper[:, pc] = np.maximum(0, upper[:, pc] - np.percentile(upper[:, pc], 12))
        # A nearly empty bass stem can contain a persistent low-level
        # artifact that the normalized pedal tracker treats as a drone.
        has_bass = np.percentile(lower.sum(1), 85) > 0.01 * np.percentile(
            upper.sum(1), 85
        )
        if has_bass:
            pedal = arrangement.track_pedals(path, lower, upper, VOCAB, DT)
        arrangement.color_changes(path, pedal, lower, upper, VOCAB, DT)
        arrangement.rank_extensions(path, pedal, scores, upper, lower, VOCAB, DT)
        changes.refine(
            path,
            pedal,
            scores,
            upper,
            lower if has_bass else None,
            presence,
            VOCAB,
            SHAPES,
            DT,
        )
        if has_bass:
            recurring.recover(
                path, pedal, scores, upper, lower, chroma, VOCAB, SHAPES, DT
            )
        voicing.refine(path, pedal, scores, chroma, upper, presence, VOCAB, DT)
        resolution.recover(
            path, pedal, scores, chroma, upper, lower if has_bass else low,
            VOCAB, DT, mix_presence=None if has_bass else presence,
        )
        if has_bass:
            cadence.recover(path, pedal, scores, chroma, upper, lower, VOCAB, DT)
    if enhance:
        high = changes.shares(upper) if use_stems else changes.shares(raw)
        bass_share = changes.shares(lower) if use_stems and has_bass else None
        if bass_share is not None and heads is not None:
            local_path_scores += 0.9
            local_path_scores[silent] = 0
            refinement.recover(
                path,
                pedal,
                np.column_stack([local_path_scores, scores[:, -1]]),
                cost,
                high,
                bass_share,
                presence,
                heads,
                VOCAB,
                SHAPES,
                DT,
                original,
            )
        if use_stems and heads is not None:
            # With little isolated bass, use the low mix register only for
            # patterns already observed elsewhere in the same arrangement.
            observed = bass_share if has_bass else changes.shares(low)
            if not has_bass:
                refinement.walking_bass(
                    path, pedal, high, observed, presence, heads[1][:, 1:], VOCAB, DT
                )
            refinement.restore_links(
                path, pedal, observed, presence, heads, VOCAB, DT
            )
    inversions = bass_path(path, presence)
    if np.any(pedal >= 0):
        roots_by_state = np.array([r for r, q in VOCAB] + [-1])
        inversion = np.where(pedal == roots_by_state[path], -1, pedal)
        inversions[pedal >= 0] = inversion[pedal >= 0]
    cuts = np.r_[
        0,
        np.flatnonzero((np.diff(path) != 0) | (np.diff(inversions) != 0)) + 1,
        len(path),
    ]
    events = []
    for a, b in zip(cuts, cuts[1:]):
        n = path[a]
        root = quality = bottom = fit = None
        name = "N.C."
        alternatives = []
        review = False
        reasons = []
        if n < len(VOCAB):
            r, quality = VOCAB[n]
            root = NOTES[r]
            base = bass_pc[a:b].mean(0)
            pooled = bass_logits[a:b].mean(0)
            pred = int(pooled.argmax())
            idx = int(base.argmax())
            if inversions[a] >= 0:
                if inversions[a] != r:
                    bottom = NOTES[inversions[a]]
            elif np.any(pedal[a:b] == r):
                bottom = None
            elif (
                pred != r
                and (pred - r) % 12 in SHAPES[quality]
                and pooled[pred] - pooled[r] > 1.2
                and base[pred] > 0.25
            ):
                bottom = NOTES[pred]
            elif (
                pred == idx
                and idx != r
                and base[idx] > 0.68
                and base[idx] > base[r] * 1.5
                and (idx - r) % 12 in SHAPES[quality]
                and low[a:b, idx].mean() > low[a:b, r].mean()
            ):
                bottom = NOTES[idx]
            if bottom and quality == "maj7" and (NOTES.index(bottom) - r) % 12 == 11:
                bottom = "C C# D D# E F F# G G# A A# B".split()[(r - 1) % 12]
            if enhance and not weak:
                quality = refinement.eleventh(
                    a, b, r, quality, high, chroma, midi, heads, DT, bass_share
                )
            name = root + quality + ("/" + bottom if bottom else "")
            fit = round(float(cosine[a:b, n].mean()), 3)
            # Offer the next two local interpretations for manual correction.
            # This never changes the chosen sequence or any event time.
            local_scores = scores[a:b].mean(0)
            for candidate in np.argsort(-local_scores[:-1])[:3]:
                note, kind = VOCAB[candidate]
                symbol = NOTES[note] + kind
                if symbol != name:
                    alternatives.append(symbol)
                    if len(alternatives) == 2:
                        break
            margins = np.partition(local_scores, -2)[-2:]
            # Template and network scales differ. Also flag a clear acoustic
            # disagreement, even if the combined margin looks decisive.
            model_scores = logits[a:b].mean(0)
            if weak or disagreement[a:b].mean() > 0.45:
                reasons.append("Weak or conflicting instrumental evidence")
            if fit < 0.78:
                reasons.append("Loose match to the notes")
            if (pedal[a:b] >= 0).any() and bottom is not None:
                reasons.append("Check the moving bass")
            if margins[1] - margins[0] < 0.018:
                reasons.append("Several close matches")
            if model_scores.max() - model_scores[n] > 0.5:
                reasons.append("Chord models disagree")
            if (original[a:b] != n).any():
                reasons.append("Changed by musical context")
            review = bool(reasons)
        events.append(
            dict(
                symbol=name,
                alternatives=alternatives,
                root=root,
                quality=quality,
                bass=bottom,
                start=round(max(0, (a - 0.5) * DT), 4),
                end=round((b - 0.5) * DT, 4) if b < len(raw) else duration,
                fit=fit,
                review=review,
                reasons=reasons,
            )
        )
    if use_stems:
        changes.snap(events, harmony, bass if has_bass else None, SR)
    return events, chroma


def rhythm(mix, drums, *, bass=None, other=None, chords=()):
    import librosa

    track = (
        mix
        if drums is None or np.std(drums) < np.std(mix) * 0.05
        else drums + 0.25 * mix
    )
    onset = librosa.onset.onset_strength(y=resample_poly(track, 1, 2), sr=22050)
    tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=22050, trim=False)
    bpm = float(np.asarray(tempo).item())
    hop = 512 / 22050
    frames, factor = downbeat.subdivide(
        frames, chords, hop, bpm,
        lambda: librosa.onset.onset_strength(y=resample_poly(mix, 1, 2), sr=22050),
    )
    frames = downbeat.repair_tail(frames, onset, factor)
    # An extrapolated pulse in the last two analysis frames leaves no
    # room for another attack. Keep the final beat open to the audio end.
    beats = frames * hop
    beats = beats[beats < len(mix) / SR - 2 * hop].round(4).tolist()
    # Some trackers start on the *second* beat when the first attack
    # coincides with sample zero and has no preceding spectral frame.
    if len(beats) >= 12:
        period = np.median(np.diff(beats[:9]))
        missing = beats[0] - period
        if abs(missing) < 0.2 * period and np.max(np.abs(mix[: SR // 8])) > 0.01:
            beats.insert(0, round(max(0.0, float(missing)), 4))
    meter, down = downbeat.estimate(mix, drums, bass, other, chords, beats)
    alternative = pulse.recover(onset, hop, beats, chords, len(mix) / SR, bass, meter)
    if alternative is not None:
        grid, count, tempo = alternative
        # Recheck the candidate with the bar accent model before switching.
        signature, bars = downbeat.estimate(mix, drums, bass, other, chords, grid)
        if signature == f"{count}/4":
            beats, meter, down = grid, signature, bars
            bpm, factor = tempo, 1
    adaptive = tempo_tracker.follow(
        onset, hop, bpm * factor, drums, bass, chords, len(mix) / SR
    )
    if adaptive is not None:
        grid, sections = adaptive
        signature, bars = downbeat.estimate(mix, drums, bass, other, chords, grid)
        return {
            "tempo": round(60 * (len(grid) - 1) / (grid[-1] - grid[0]), 1),
            "tempoMap": sections,
            "beats": grid,
            "downbeats": bars,
            "meter": signature,
        }
    return dict(
        tempo=round(bpm * factor, 1) or None,
        beats=beats,
        downbeats=down,
        meter=meter,
    )


def structure(chroma, words, duration, beats, tempo):
    local = []
    for n in range(0, int(duration) - 14, 16):
        k = key(chroma[int(n / DT) : int((n + 16) / DT)].mean(0))
        if k and (not local or k != local[-1]["key"]):
            local.append(dict(start=n, key=k))
    # Keep instrumental breaks, repeated phrases and chronological order.
    starts = {
        0: "Instrumental"
        if not words
        else "Intro"
        if words[0]["start"] > 3
        else "Section 1"
    }
    count = 0 if starts[0] == "Intro" else 1
    phrasing.lines(words, beats, tempo)
    repeats = phrasing.refrains(words, chroma, DT)
    prev = 0
    for i, w in enumerate(words):
        gap = w["start"] - prev
        if gap > 3 and i:
            starts[prev + 0.35] = "Instrumental"
        if i in repeats:
            at = max(0, w["start"] - 0.25)
            starts[at if i or gap > 3 else 0] = repeats[i]
        elif gap > 3 or (w["line"] and w["start"] - max(starts) > 23):
            count += 1
            starts[max(0, w["start"] - 0.25)] = f"Section {count}"
        prev = w["end"]
    if words and duration - prev > 3:
        starts[prev + 0.35] = "Outro"
    sections = [dict(start=t, name=name) for t, name in sorted(starts.items())]
    # A repeat needs both shared wording and similar harmony. No verse/chorus
    # inference from repetition alone.
    from difflib import SequenceMatcher

    earlier = []
    for i, section in enumerate(sections):
        if not section["name"].startswith("Section"):
            continue
        left = section["start"]
        right = sections[i + 1]["start"] if i + 1 < len(sections) else duration
        tokens = [
            w["text"].casefold().strip(".,!?")
            for w in words
            if left <= w["start"] < right
        ]
        window = chroma[int(left / DT) : int(right / DT)]
        if len(tokens) < 5 or len(window) < 5:
            continue
        profile = unit(np.stack([x.mean(0) for x in np.array_split(window, 4)]))
        for prev_tokens, prev_profile, name in earlier:
            if (
                SequenceMatcher(None, tokens, prev_tokens).ratio() > 0.7
                and (prev_profile * profile).sum(1).mean() > 0.82
            ):
                section["name"] = name + " · repeat"
                break
        else:
            earlier.append((tokens, profile, section["name"]))
    return dict(key=key(chroma.mean(0)), keyEstimates=local, sections=sections)
