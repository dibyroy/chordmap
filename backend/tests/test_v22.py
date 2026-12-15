"""Signal-level checks and transposition tests for the v22 decoder."""

import numpy as np
import pytest

from studio import chordformer, music, refinement

VOICINGS = {
    "add11": [0, 4, 7, 17],
    "11": [0, 4, 7, 10, 14, 17],
    "m11": [0, 3, 7, 10, 14, 17],
    "maj11": [0, 4, 7, 11, 14, 17],
    "sus4": [0, 5, 7],
    "9": [0, 4, 7, 10, 14],
}


def signal(root, quality):
    time = np.arange(music.SR * 2) / music.SR
    notes = [36] + [48 + i for i in VOICINGS[quality]]
    return sum(
        np.sin(2 * np.pi * 440 * 2 ** ((n + root - 69) / 12) * time) for n in notes
    ).astype(np.float32)


@pytest.mark.parametrize("root", [0, 2, 6, 11])
@pytest.mark.parametrize("quality", VOICINGS)
def test_voicing_from_audio(root, quality):
    events, _ = music.detect(signal(root, quality), enhance=True)
    assert [e["symbol"] for e in events] == [music.NOTES[root] + quality]
    assert events[0]["quality"] == quality
    assert events[0]["symbol"] not in events[0]["alternatives"]


@pytest.mark.skipif(
    not all(chordformer.checkpoint(i).is_file() for i in range(5)),
    reason="Optional local weights",
)
@pytest.mark.filterwarnings("ignore:n_fft=.*:UserWarning")
def test_clean_chords_with_chordformer():
    for quality in VOICINGS:
        mix = signal(0, quality)
        heads = chordformer.predict(mix, "cpu")
        events, _ = music.detect(mix, heads=heads, enhance=True)
        assert [e["symbol"] for e in events] == ["C" + quality]


def test_fourth_must_ring_with_the_third_in_one_register():
    high = np.zeros((40, 12))
    high[:, [0, 4, 5, 7]] = 0.25
    midi = np.zeros((40, 72))
    midi[:, 24 + 4] = 1
    midi[:20, 24 + 5] = 1
    midi[20:, 36 + 5] = 1

    def decode():
        return refinement.eleventh(
            0, 40, 0, "", high, music.unit(high), midi, None, 0.05
        )

    assert decode() == ""
    midi[:, 36 + 5] = 1
    assert decode() == "add11"
    high[:25, 4] = 0
    high[25:, 5] = 0
    assert decode() == ""


def one_hot(pitches):
    return np.eye(12)[np.asarray(pitches) % 12]


def state(root, quality=""):
    return music.VOCAB.index((root % 12, quality))


@pytest.mark.parametrize("root", range(12))
def test_distinguish_bass_walk_from_fast_fills(root):
    path = np.full(100, state(root))
    pedal = np.full(100, -1)
    roots = one_hot([root] * 100)
    pitches = np.repeat([root + 4, root + 7, root], [25, 25, 50])
    observed = one_hot(pitches)
    refinement.bass_motion(
        path,
        pedal,
        roots,
        observed,
        observed,
        observed,
        roots,
        music.VOCAB,
        music.SHAPES,
        0.05,
    )
    np.testing.assert_array_equal(pedal, pitches % 12)
    pedal.fill(-1)
    flicker = one_hot(np.repeat([root, root + 4, root + 7, root], [60, 5, 5, 30]))
    refinement.bass_motion(
        path,
        pedal,
        roots,
        flicker,
        flicker,
        flicker,
        roots,
        music.VOCAB,
        music.SHAPES,
        0.05,
    )
    assert (pedal == -1).all()


def test_gap_above_bass_register_preserves_the_mix_inversion():
    # A B chord walks over D sharp, F sharp and B. Only the outer notes
    # land inside the register selected for the isolated bass stem.
    path = np.full(130, state(11))
    pedal = np.full(130, -1)
    roots = one_hot([11] * 130)
    presence = one_hot(np.repeat([3, 6, 11], [44, 42, 44]))
    low = presence.copy()
    low[44:86] = 0
    bass = one_hot(np.repeat([3, 11], [65, 65]))
    bass[49:82] *= 0.35
    refinement.bass_motion(
        path,
        pedal,
        roots,
        low,
        presence,
        bass,
        roots,
        music.VOCAB,
        music.SHAPES,
        music.DT,
    )
    assert (pedal == -1).all()
    assert music.bass_path(path, presence)[65] == 6


@pytest.mark.parametrize("root", [0, 5, 10])
def test_chordformer_confirms_inversion_with_sparse_bass(root):
    path = np.full(30, state(root))
    pedal = np.full(30, -1)
    roots = one_hot([root] * 30)
    empty = np.zeros_like(roots)
    bass = one_hot([root + 4] * 30)
    refinement.bass_motion(
        path,
        pedal,
        0.6 * roots + 0.4 * bass,
        empty,
        empty,
        bass,
        roots,
        music.VOCAB,
        music.SHAPES,
        0.05,
    )
    assert (pedal == (root + 4) % 12).all()
    pedal.fill(-1)
    refinement.bass_motion(
        path, pedal, roots, empty, empty, bass, roots, music.VOCAB, music.SHAPES, 0.05
    )
    assert (pedal == -1).all()


@pytest.mark.parametrize("root", [0, 5, 11])
@pytest.mark.parametrize(
    "block", ["none", "rest", "pedal", "no_bass", "no_upper", "no_vote"]
)
def test_recover_interior_change_requires_independent_support(root, block):
    candidate = root + 5
    path = np.full(80, state(root))
    pedal = np.full(80, -1)
    expected = np.repeat([state(root), state(candidate), state(root)], [30, 20, 30])
    scores = np.eye(len(music.VOCAB) + 1)[expected]
    pitches = one_hot(np.repeat([root, candidate, root], [30, 20, 30]))
    empty = np.zeros_like(pitches)
    if block == "rest":
        path[40] = len(music.VOCAB)
    if block == "pedal":
        pedal[40] = root
    before = path.copy()
    refinement.restore_roots(
        path,
        pedal,
        scores,
        np.ones(80),
        empty if block == "no_upper" else pitches,
        empty if block == "no_bass" else pitches,
        empty if block == "no_vote" else pitches,
        pitches,
        music.VOCAB,
        0.05,
    )
    np.testing.assert_array_equal(path, expected if block == "none" else before)


@pytest.mark.parametrize("examples", [1, 2])
def test_descending_step_needs_repeated_evidence(examples):
    # A minor, A minor over G, F. Later G lacks a clear third.
    path = np.repeat(
        [state(9, "m"), state(9, "m"), state(5)] * examples
        + [state(9, "m"), state(7), state(5)],
        12,
    )
    pedal = np.repeat([-1, 7, -1] * examples + [-1, -1, -1], 12)
    band = one_hot(np.repeat([9, 7, 5] * (examples + 1), 12))
    refinement.walking_bass(path, pedal, band, band, band, band, music.VOCAB, 0.05)
    if examples == 2:
        assert path[-20] == state(9, "m")
        assert pedal[-20] == 7
    else:
        assert path[-20] == state(7)
        assert pedal[-20] == -1


@pytest.mark.parametrize("key", [0, 4, 9])
@pytest.mark.parametrize(
    "condition", ["supported", "silent", "once", "pedal", "ambiguous"]
)
def test_short_link_needs_a_repeated_progression_and_local_attack(key, condition):
    # I -> ii -> V recurs twice. The last occurrence skips ii in the base path.
    left, mid, right = state(key), state(key + 2, "m"), state(key + 7)
    first = [left, mid, right] * 2
    if condition == "once":
        first = first[:3]
    if condition == "ambiguous":
        first[1] = state(key + 5)
    path = np.concatenate((np.repeat(first, 12), np.repeat([left, right], 16)))
    pedal = np.full(len(path), -1)
    if condition == "pedal":
        pedal[-30:-2] = key
    old = path.copy()
    root = np.array([music.VOCAB[k][0] for k in path])
    if condition != "silent":
        root[-22:-10] = (key + 2) % 12
    band = one_hot(root)
    triads = np.zeros((len(path), 73))
    triads[:, 13:25] = band
    heads = (triads, np.column_stack((np.zeros(len(path)), band)))
    refinement.restore_links(path, pedal, band, band, heads, music.VOCAB, 0.05)
    if condition == "supported":
        old[-22:-10] = mid
        assert (pedal[-22:-10] == (key + 2) % 12).all()
    np.testing.assert_array_equal(path, old)


def test_weak_bass_uses_mix_for_repeated_steps_only(monkeypatch):
    mix = signal(0, "9")
    # A functioning accompaniment, with tiny leakage in the bass stem.
    full = np.tile(mix, 2)
    frames = len(music.evidence(full)[0])
    heads = tuple(np.tile(np.eye(w)[0], (frames, 1)) for w in chordformer.HEADS)
    seen = []

    def walk(path, pedal, high, low, *_):
        seen.append(low)

    def no_recovery(*_):
        pytest.fail("The bass stem is too quiet for general recovery")

    monkeypatch.setattr(refinement, "walking_bass", walk)
    monkeypatch.setattr(refinement, "recover", no_recovery)
    music.detect(full, full, full * 1e-6, heads=heads, enhance=True)
    assert len(seen) == 1
    assert seen[0].sum(1).mean() > 0.9
    music.detect(full, full, full * 1e-6, heads=heads)
    assert len(seen) == 1


@pytest.mark.parametrize("quality,upper", [("maj9", ""), ("m9", "m"), ("9", "m")])
def test_ninth_extension_anchored_by_bass(quality, upper):
    # An upper G or Gm can be part of a C-rooted ninth.
    path = np.full(40, state(7, upper))
    initial = np.full(40, state(0, quality))
    pedal = np.full(40, -1)
    roots = one_hot([0] * 40)
    scores = np.eye(len(music.VOCAB) + 1)[path]
    heads = (np.pad(roots, ((0, 0), (1, 60))), np.pad(roots, ((0, 0), (1, 0))))
    refinement.recover(
        path,
        pedal,
        scores,
        np.ones(40),
        one_hot([7] * 40),
        roots,
        roots,
        heads,
        music.VOCAB,
        music.SHAPES,
        0.05,
        initial,
    )
    np.testing.assert_array_equal(path, initial)
