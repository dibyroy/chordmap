"""ChordFormer inference, alignment, blending and offline fallback."""

import numpy as np
import pytest

from studio import audio, music, run
from studio import chordformer as cf
from studio.evaluate import progression


@pytest.mark.parametrize("size", [1, 999, 1000, 1001, 1800, 1801, 51000])
def test_window_crossfades(size):
    total = np.zeros(size)
    for region, weight in cf.windows(size):
        total[region] += weight
        assert 0 < len(weight) <= cf.FRAME_LIMIT
    np.testing.assert_allclose(total, 1, atol=1e-7)


def evidence(count, triad=1, bass=1, seventh=0, ninth=0, thirteenth=0):
    classes = (triad, bass, seventh, ninth, 0, thirteenth)
    return tuple(
        np.repeat(np.eye(width, dtype=np.float32)[[index]], count, axis=0)
        for index, width in zip(classes, cf.HEADS, strict=True)
    )


@pytest.mark.parametrize("root", range(12))
@pytest.mark.parametrize(
    "block,seventh,ninth,thirteenth,quality",
    [
        (0, 1, 0, 0, "maj7"),
        (0, 2, 0, 0, "7"),
        (1, 2, 1, 0, "m9"),
        (1, 0, 0, 1, "m6"),
        (2, 0, 0, 0, "sus4"),
        (3, 0, 0, 0, "sus2"),
        (4, 2, 0, 0, "m7b5"),
        (4, 3, 0, 0, "dim7"),
        (5, 0, 0, 0, "aug"),
    ],
)
def test_structural_votes(root, block, seventh, ninth, thirteenth, quality):
    heads = evidence(3, 1 + root + 12 * block, root + 1, seventh, ninth, thirteenth)
    scores = cf.votes(heads, music.VOCAB, np.zeros(3))
    assert np.all(scores.argmax(1) == music.VOCAB.index((root, quality)))
    assert np.all(scores >= 0) and scores.max() <= 0.306


def test_abstain_on_ambiguity_rests_and_strong_templates():
    heads = evidence(3)
    assert not cf.votes(heads, music.VOCAB, np.ones(3)).any()
    assert not cf.votes(evidence(3, triad=0), music.VOCAB, np.zeros(3)).any()
    heads[0][:] = 1 / 73
    assert not cf.votes(heads, music.VOCAB, np.zeros(3)).any()


def test_silence_and_no_vote_leave_detector_unchanged():
    silence = np.zeros(audio.SR, np.float32)
    frames = len(music.evidence(silence)[0])
    events, _ = music.detect(silence, heads=evidence(frames))
    assert [e["symbol"] for e in events] == ["N.C."]
    mix, _ = progression()
    events, profile = music.detect(mix)
    assert music.detect(mix, heads=evidence(len(profile), triad=0))[0] == events


def test_engine_and_cache_identity(tmp_path, monkeypatch):
    monkeypatch.delenv("CHORDMAP_ENGINE", raising=False)
    monkeypatch.setattr(cf, "DIRECTORY", tmp_path / "models")
    baseline = audio.config()
    assert baseline.startswith("v20:")
    cf.DIRECTORY.mkdir()
    assert audio.config().startswith("v22:")
    monkeypatch.setenv("CHORDMAP_ENGINE", "v21")
    assert audio.config().startswith("v21:")
    monkeypatch.setenv("CHORDMAP_ENGINE", "v20")
    assert audio.config() == baseline
    monkeypatch.setenv("CHORDMAP_ENGINE", "unknown")
    with pytest.raises(ValueError, match="ENGINE"):
        audio.config()


def test_corrupt_checkpoint_rejected_before_loading(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "DIRECTORY", tmp_path)
    cf.checkpoint(0).write_bytes(b"bad checkpoint")
    with pytest.raises(ValueError, match="Invalid ChordFormer fold 0"):
        cf.models.__wrapped__("cpu")


@pytest.mark.parametrize(
    "problem", [None, FileNotFoundError, RuntimeError, run.Cancelled]
)
@pytest.mark.parametrize("engine", ["v21", "v22"])
def test_production_path_and_fallback(tmp_path, monkeypatch, problem, engine):
    monkeypatch.setenv("CHORDMAP_ENGINE", engine)
    monkeypatch.setattr(audio, "SEPARATE", False)
    x = np.zeros((audio.SR, 2), np.float32)
    monkeypatch.setattr(audio, "decode", lambda file: x)
    calls = []

    def predict(mix, device):
        calls.append(device)
        if problem:
            raise problem()
        return evidence(len(music.evidence(mix)[0]))

    monkeypatch.setattr(cf, "predict", predict)
    providers = run.Providers(
        rhythm=lambda *args: {"beats": [], "tempo": None},
        structure=lambda *args: {},
    )
    stages = []
    if problem is run.Cancelled:
        with pytest.raises(run.Cancelled):
            run.analyze(None, tmp_path, stages.append, providers, lyrics=False)
        return
    result = run.analyze(None, tmp_path, stages.append, providers, lyrics=False)
    assert result["config"].startswith(engine + ":")
    assert "Analyzing harmony with ChordFormer" in stages
    assert result["config"].endswith(":fallback") == bool(problem)
    assert any("ChordFormer failed" in w for w in result["warnings"]) == bool(problem)
    monkeypatch.setenv("CHORDMAP_ENGINE", "v20")
    baseline = run.analyze(None, tmp_path, stages.append, providers, lyrics=False)
    assert calls == [audio.DEVICE]
    assert baseline["chords"] == result["chords"]


@pytest.mark.skipif(
    not all(cf.checkpoint(i).is_file() for i in range(5)),
    reason="Optional local weights",
)
def test_real_folds_and_fractional_last_hop():
    mix, _ = progression()
    mix = mix[: 2048 * 200 - 1].astype(np.float32)
    heads = cf.predict(mix, "cpu")
    n = len(music.evidence(mix)[0])
    for head, width in zip(heads, cf.HEADS, strict=True):
        assert head.shape == (n, width)
        np.testing.assert_allclose(head.sum(1), 1, atol=1e-5)
    assert np.argmax(heads[0][:30].mean(0)) == 1  # Opening C major.
    assert np.argmax(heads[0][50:72].mean(0)) == 22  # A minor.
