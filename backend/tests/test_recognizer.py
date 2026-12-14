"""Integration checks for the shipped acoustic model, vocabulary and evaluation."""

import numpy as np
import pytest

from studio import music, recognizer
from studio.benchmark import boundary_f1
from studio.train import DEVELOPMENT, split, supervision


def test_vocabulary_and_targets():
    assert tuple(music.SHAPES) == recognizer.QUALITIES
    for symbol, expected, bass in [
        ("D:maj/3", (2, ""), 6),
        ("G:hdim7", (7, "m7b5"), 7),
        ("Bb:min9", (10, "m9"), 10),
        ("A:13", (9, "7"), 9),
    ]:
        idx, note = supervision(symbol)
        assert music.VOCAB[idx] == expected and note == bass


def test_logits_across_batch_boundary_and_pitch_class_rotations():
    rng = np.random.default_rng(94)
    midi = rng.random((523, 72), dtype=np.float32)
    presence = np.eye(12)[rng.integers(0, 12, len(midi))]
    chords, bass = recognizer.predict(midi, presence)
    assert chords.shape == (523, len(music.VOCAB))
    assert bass.shape == (523, 12)
    assert np.all(np.isfinite(chords)) and np.all(np.isfinite(bass))
    assert np.std(chords) > 0 and np.std(bass) > 0
    features = recognizer.features(midi, presence)
    # Change key after octave pooling. Raw transposition can shift registers.
    np.testing.assert_allclose(
        recognizer.relative(np.roll(features, 7, axis=-1)),
        np.roll(recognizer.relative(features), 7, axis=1),
    )


@pytest.mark.parametrize("quality", ["m7b5", "dim7", "maj9", "m9", "9"])
def test_extended_shapes_from_audio(quality):
    t = np.arange(music.SR * 2) / music.SR
    notes = [36] + [48 + i for i in music.SHAPES[quality]]
    signal = sum(np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * t) for n in notes)
    events, _ = music.detect(signal)
    assert [c["symbol"] for c in events] == ["C" + quality]
    alternatives = events[0]["alternatives"]
    assert len(set(alternatives)) == 2
    assert events[0]["symbol"] not in alternatives


def test_reservations_take_precedence_over_training():
    assert len(DEVELOPMENT) == 42
    assert all(split(track) == "dev" for track in DEVELOPMENT)
    for player in range(6):
        for family in range(1, 4):
            group = split(f"0{player}_Rock{family}-test")
            assert group == ("test" if player == 5 or family == 3 else "train")


def test_boundary_f1_does_not_reward_duplicate_guesses():
    assert boundary_f1([0.8, 2.2], [1.0, 2.0]) == 1
    assert boundary_f1([0.9, 1, 1.1], [1.0]) == 0.5
    assert boundary_f1([1.1], [1, 1.2]) == 0.6667
    assert boundary_f1([], []) == 1
    assert boundary_f1([], [1]) == 0
