"""Controls for local key evidence and root-dependent transition costs."""

import numpy as np
import pytest

from studio import arrangement, music, tonality


def test_root_decoder_matches_dense_viterbi():
    # Two qualities for each root, plus a rest. Compare to explicit costs
    # on every pair of states, including same-root quality changes.
    rng = np.random.default_rng(310)
    scores = rng.normal(size=(200, 25))
    cost = rng.uniform(0.3, 1.6, size=len(scores))
    transitions = tonality.transition_costs(np.tile([0, 5, 7, 0, 12], 6))
    roots = np.arange(25) // 2
    jumps = transitions[roots[:, None], roots[None, :]]
    total = scores[0]
    back = []
    for frame, penalty in zip(scores[1:], cost[1:]):
        prices = penalty + jumps
        np.fill_diagonal(prices, 0)
        paths = total[:, None] - prices
        back.append(paths.argmax(0))
        total = paths.max(0) + frame
    expected = [total.argmax()]
    for row in reversed(back):
        expected.append(row[expected[-1]])
    actual = arrangement.sequence(scores, cost, transitions=transitions)
    np.testing.assert_array_equal(actual, expected[::-1])
    np.testing.assert_array_equal(
        arrangement.sequence(scores, cost, transitions=np.zeros((13, 13))),
        arrangement.sequence(scores, cost),
    )


def test_transition_counts_are_directional_and_stop_at_rests():
    # Compare moves of the same size. Lengthening a chord adds no evidence.
    pattern = np.tile([0, 2, 12, 4, 12], 6)
    costs = tonality.transition_costs(pattern)
    assert costs[0, 2] < costs[2, 0] == costs[2, 4]
    assert costs[0, 5] < costs[0, 1]
    assert not costs[12].any() and not costs[:, 12].any()
    assert not costs.diagonal().any()
    np.testing.assert_array_equal(costs, tonality.transition_costs(pattern.repeat(20)))


@pytest.mark.parametrize("shift", range(12))
def test_progression_breaks_a_tie_without_a_key(shift):
    # The same ambiguous chord is heard between two tonics. Moving by
    # fourths is preferred over two tritone jumps in every transposition.
    vocab = music.VOCAB
    home, fourth, tritone = [
        vocab.index(((shift + step) % 12, "")) for step in (0, 5, 6)
    ]
    path = np.repeat([home, tritone, home, fourth], 24)
    scores = np.zeros((len(path), len(vocab) + 1))
    scores[np.arange(len(path)), path] = 1
    scores[24:48, fourth] = 0.99
    chroma = np.ones((len(path), 12))
    chosen = tonality.refine(path, scores, np.ones(len(path)), chroma, vocab, 0.1)
    np.testing.assert_array_equal(chosen, np.repeat([home, fourth, home, fourth], 24))
    assert (path[24:48] == tritone).all()


def test_key_changes_reinterpret_only_ambiguous_chords():
    vocab = music.VOCAB
    major, minor, g, borrowed, f = [
        vocab.index(pair) for pair in [(0, ""), (0, "m"), (7, ""), (6, ""), (5, "")]
    ]
    rest = len(vocab)
    phrase = [g, minor, f, borrowed, rest]
    path = np.repeat(phrase * 2, 80)
    scores = np.zeros((len(path), rest + 1))
    scores[np.arange(len(path)), path] = 1
    scores[path == minor, major] = 0.99
    # Two 40-second regions with the same tonic, moving from major to minor.
    chroma = np.zeros((len(path), 12))
    chroma[:400, [0, 4, 5, 7, 9]] = [1, 0.65, 0.5, 0.8, 0.4]
    chroma[400:, [0, 3, 5, 7, 8]] = [1, 0.8, 0.5, 0.7, 0.4]
    weights = tonality.key_weights(chroma, np.array([120, 520]), 0.1)
    assert weights.argmax(1).tolist() == [0, 12]
    previous = scores.copy()
    chosen = tonality.refine(path, scores, np.ones(len(path)), chroma, vocab, 0.1)
    expected = np.repeat([g, major, f, borrowed, rest] + phrase, 80)
    np.testing.assert_array_equal(chosen, expected)
    np.testing.assert_array_equal(scores, previous)


def test_short_or_harmonically_static_audio_keeps_independent_path():
    for states, length in (([0, 18, 36], 10), ([0, 18], 100)):
        path = np.repeat(states, length)
        scores = np.zeros((len(path), len(music.VOCAB) + 1))
        result = tonality.refine(
            path, scores, np.ones(len(path)), np.zeros((len(path), 12)), music.VOCAB, 0.1
        )
        np.testing.assert_array_equal(result, path)
        assert not np.shares_memory(result, path)
