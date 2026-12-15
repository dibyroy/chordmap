import argparse
import json
import shutil
from pathlib import Path

import pytest
from evals.paired import runner
from evals.paired.__main__ import main, run_id
from evals.paired.dataset import discover
from evals.paired.metrics import close_enough, edits, read_lab, score, timed
from evals.paired.sheet import canonical, parse, tokens

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def chart(tmp_path, text):
    path = tmp_path / "reference.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_columns_metadata_instrumentals_and_aliases(tmp_path):
    path = chart(
        tmp_path,
        "Title\nCapo: 2nd fret\nCHORDS\nA B C\n[Intro]\n| C G/B |\n[Verse]\nC*   Em7    Gsus\nWait forever\n[Verse]\nN.C.  Dbmaj7\n",
    )
    s = parse(path)
    assert [p.symbol for p in s.positions] == [
        "D",
        "A/C#",
        "D",
        "F#m7",
        "Asus4",
        "N.C.",
        "Ebmaj7",
    ]
    assert [p.word for p in s.positions] == [None, None, 0, 1, None, None, None]
    assert parse(path, capo=0, shift=-1).positions[1].symbol == "F#/Bb"
    assert canonical("B♭min7/D♭") == canonical("A#m7/C#")
    assert canonical("Cmaj7sus2") != "Cmaj7"
    assert canonical("A7") != "A"
    assert canonical("D/F#", 2) == "E/Ab"
    assert canonical("N.C.", 4) == "N.C."


@pytest.mark.parametrize(
    "bad",
    [
        "[Chorus]\nAm F C G x2",
        "[Intro]\nTAB only",
        "Capo: fifth\nAm G",
        "[Verse]\nA B Hm",
    ],
)
def test_fail_closed_for_unusable_chart(tmp_path, bad):
    with pytest.raises(ValueError):
        parse(chart(tmp_path, bad))


def test_unicode_and_repeated_lyric_alignment(tmp_path):
    assert [w for w, _, _ in tokens("I’m, तेरी आँखें, ÉTÉ")] == ["i'm", "तेरी", "आँखें", "été"]
    s = parse(chart(tmp_path, "[मुखड़ा]\nD     E\nतेरी  आँखें\n[मुखड़ा]\nD     E\nतेरी  आँखें"))
    assert [p.word for p in s.positions] == [0, 1, 2, 3]
    a = {
        "words": [
            {"text": w, "start": i, "end": i + 0.5} for i, w in enumerate(s.words)
        ],
        "chords": [
            {"symbol": "D" if i % 2 == 0 else "E", "start": i, "end": i + 1}
            for i in range(4)
        ],
    }
    result = score(s, a)
    assert result["metrics"]["wer"] == 0
    assert result["metrics"]["anchor_exact"] == 1
    assert [row["onset"] for row in result["placements"]] == [0, 1, 2, 3]
    a["words"].pop(1)
    result = score(s, a)
    assert result["metrics"]["anchor_coverage"] == 0.75
    assert result["metrics"]["anchor_exact"] == 0.75
    assert result["metrics"]["wer"] == 0.25
    assert "timed_exact" not in result["metrics"]
    assert "wer" not in score(s, a, score_lyrics=False)["metrics"]


def test_single_onset_cannot_be_used_twice_and_extra_events_count(tmp_path):
    s = parse(chart(tmp_path, "[Chorus]\nC  Cmaj7  G\nSoaring   higher"))
    a = {
        "words": [{"start": 1, "end": 3, "text": "Soaring"}],
        "chords": [
            {"symbol": "Cmaj7", "start": 0.8, "end": 3},
            {"symbol": "E", "start": 3, "end": 5},
        ],
    }
    r = score(s, a)
    assert r["counts"]["anchors"] == 3
    assert r["counts"]["matched"] == 2
    assert r["counts"]["near_root"] == r["counts"]["near_exact"] == 1
    assert r["counts"]["near_close"] == 1
    assert r["placements"][1]["status"] == "exact"
    assert r["metrics"]["anchor_exact"] == pytest.approx(1 / 3)
    a["words"] = []
    assert score(s, a)["metrics"]["anchor_exact"] == 0
    assert score(s, a)["metrics"]["wer"] == 1
    assert edits([], ["a"]) == [(None, 0, "extra")]
    assert edits(["a"], []) == [(0, None, "missing")]


def test_instrumental_does_not_award_free_lyric_points(tmp_path):
    s = parse(chart(tmp_path, "| C C | G | N.C. G |"))
    chords = [
        {"symbol": c, "start": i, "end": i + 1}
        for i, c in enumerate(["C", "Am", "G", "N.C.", "G"])
    ]
    r = score(s, {"words": [], "chords": chords})
    assert r["metrics"] == {
        "root_sequence": 0.75,
        "symbol_sequence": 0.75,
        "close_sequence": 0.75,
    }
    assert r["symbols"]["counts"] == {"same": 3, "extra": 1}
    assert score(s, {"words": [], "chords": []})["metrics"]["root_sequence"] == 0


def test_timed_excerpt_and_spurious_changes(tmp_path):
    lab = tmp_path / "clip.lab"
    lab.write_text("1 2 C\n2 3 C\n3 5 G\n")
    labels = read_lab(lab)
    events = [
        {"start": a, "end": b, "symbol": s}
        for a, b, s in [
            (0, 3, "C"),
            (3, 3.1, "G7"),
            (3.1, 3.2, "A"),
            (3.2, 6, "G"),
            (6, 7, "D"),
        ]
    ]
    result = timed(labels, events, 7)
    assert result["timed_exact"] == pytest.approx(0.95)
    assert result["timed_close"] == pytest.approx(0.975)
    assert result["timed_root"] == pytest.approx(0.975)
    assert result["boundary_f1"] == 0.5
    with pytest.raises(ValueError):
        timed(labels, events, 4)
    for invalid in ("0 1 A\n2 3 B", "0 0 Am", "0 inf B", "", "1 2 H"):
        lab.write_text(invalid)
        with pytest.raises(ValueError):
            read_lab(lab)


def pair(folder, source="cedar", name="one"):
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SAMPLES / (source + ".mp3"), folder / (name + ".mp3"))
    (folder / (name + ".txt")).write_text("[Intro]\nD Bm G A\n")


def test_discovery_and_leakage(tmp_path):
    pair(tmp_path / "dev")
    pair(tmp_path / "dev", "afterglow", "two")
    assert len(discover(tmp_path)["dev"]) == 2
    pair(tmp_path / "test" / "other")
    with pytest.raises(ValueError, match="Duplicate recording"):
        discover(tmp_path)
    (tmp_path / "test" / "other" / "one.mp3").unlink()
    shutil.copyfile(SAMPLES / "fishin.mp3", tmp_path / "test" / "other" / "new.mp3")
    options = tmp_path / "test" / "other" / "song.json"
    options.write_text('{"group":"ONE"}')
    with pytest.raises(ValueError, match="both dev and test"):
        discover(tmp_path)
    options.write_text('{"mode":"hi","tags":["Bollywood"]}')
    assert discover(tmp_path)["test"][0].options.mode == "hi"
    options.write_text('{"capo":"3"}')
    with pytest.raises(ValueError, match="capo"):
        discover(tmp_path)
    options.unlink()
    (tmp_path / "dev" / "two.txt").unlink()
    with pytest.raises(ValueError, match="dev/two"):
        discover(tmp_path)


def test_private_run_compare_cache_and_html(tmp_path, monkeypatch):
    assert main(["init"], tmp_path) == 0
    pair(tmp_path / "dev" / "one & two")
    config = tmp_path / "dev" / "one & two" / "song.json"
    config.write_text('{"mode":"instrumental","tags":["<img src=x>"]}')
    assert main(["check"], tmp_path) == 0
    assert not (tmp_path / "cache").exists()
    calls = []

    def stub(file, scratch, mode):
        assert not list(scratch.iterdir())
        calls.append((file, mode))
        result = json.loads((SAMPLES / "cedar.json").read_text())
        result["config"] = "test"
        if len(calls) > 1:
            result["chords"] = result["chords"][:4]
        return result

    monkeypatch.setattr(runner, "analyze", stub)
    assert main(["run", "--name", "base"], tmp_path) == 0
    assert main(["run", "--name", "reuse", "--compare", "base"], tmp_path) == 0
    assert len(calls) == 1 and calls[0][1] == "instrumental"
    with pytest.raises(ValueError, match="exists"):
        main(["run", "--name", "base"], tmp_path)
    assert (
        main(["run", "--name", "trial", "--compare", "base", "--fresh"], tmp_path) == 0
    )
    path = tmp_path / "runs" / "trial"
    result = json.loads((path / "results.json").read_text())
    assert result["summary"]["symbol_sequence"]["delta"] > 0
    assert result["summary"]["close_sequence"]["delta"] > 0
    assert result["tracks"][0]["delta"]["symbol_sequence"] > 0
    html = (path / "report.html").read_text(encoding="utf-8")
    assert "<img src=x>" not in html and "&lt;img src=x&gt;" in html
    assert "one%20%26%20two" in html
    assert "symbol_sequence" in (path / "songs.csv").read_text()
    assert "close_sequence" in (path / "songs.csv").read_text()
    assert "Chord order · close" in html
    config.write_text('{"capo":2}')
    with pytest.raises(ValueError, match="identical"):
        main(["run", "--name", "unfair", "--compare", "base"], tmp_path)
    assert len(calls) == 2
    with pytest.raises(argparse.ArgumentTypeError, match="letters"):
        run_id("../other")


def test_failures_cannot_become_baselines(tmp_path, monkeypatch):
    pair(tmp_path / "dev")

    def fallback(*args, **kwargs):
        result = json.loads((SAMPLES / "cedar.json").read_text())
        result["config"] = "test:fallback"
        return result

    monkeypatch.setattr(runner, "analyze", fallback)
    assert main(["run", "--name", "failed"], tmp_path) == 1
    result = json.loads((tmp_path / "runs/failed/results.json").read_text())
    assert "summary" not in result and "fallback" in result["failures"][0]["error"]
    assert not (tmp_path / "cache").exists()
    with pytest.raises(ValueError, match="incomplete"):
        main(["run", "--name", "bad", "--compare", "failed"], tmp_path)


def test_pdf_grid_and_page_footer(tmp_path, monkeypatch):
    import subprocess

    from evals.paired import sheet

    # Different cell widths on the two pages. A chord line crosses a page break.
    def page(rows, unit):
        words = []
        for y, row in enumerate(rows):
            for x, text in row:
                words.append(
                    f'<word xMin="{50 + x * unit}" xMax="{50 + (x + len(text)) * unit}" yMin="{y * 16}">{text}</word>'
                )
        return "<page>" + "".join(words) + "</page>"

    source = (
        "<doc>"
        + page([[(0, "[Verse]")], [(0, "D"), (5, "G")], [(55, "Page1/2")]], 6)
        + page(
            [
                [(0, "Blue"), (5, "sky")],
                [(0, "D"), (4, "C")],
                [(0, "The"), (4, "moon")],
            ],
            8,
        )
        + "</doc>"
    )
    monkeypatch.setattr(sheet.shutil, "which", lambda name: "pdftotext")
    monkeypatch.setattr(
        sheet.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess([], 0, source.encode()),
    )
    parsed = parse(tmp_path / "chart.pdf")
    assert parsed.words == ["blue", "sky", "the", "moon"]
    assert [p.word for p in parsed.positions] == [0, 1, 2, 3]


def test_viewer_only_serves_report_and_selected_audio(tmp_path):
    from evals.paired.view import viewer
    from fastapi.testclient import TestClient

    pair(tmp_path / "dev")
    pair(tmp_path / "test", source="afterglow")
    folder = tmp_path / "runs" / "one"
    folder.mkdir(parents=True)
    (folder / "report.html").write_text("hello")
    (folder / "results.json").write_text('{"tracks":[{"file":"dev/one.mp3"}]}')
    with TestClient(viewer(tmp_path, "one"), base_url="http://127.0.0.1") as c:
        assert c.get("/").text == "hello"
        piece = c.get("/dev/one.mp3", headers={"range": "bytes=0-9"})
        assert piece.status_code == 206 and len(piece.content) == 10
        assert c.get("/dev/one.txt").status_code == 404
        assert c.get("/test/one.mp3").status_code == 404
        assert c.get("/runs/one/results.json").status_code == 404
        assert c.get("/", headers={"host": "untrusted.example"}).status_code == 400


def test_wrong_qualities_and_bass_are_distinguished(tmp_path):
    s = parse(chart(tmp_path, "C/G  Am\nBlue sky"))
    a = {
        "words": [
            {"text": "Blue", "start": 0, "end": 0.35},
            {"text": "sky", "start": 1, "end": 1.4},
        ],
        "chords": [
            {"symbol": "C", "start": 0, "end": 1},
            {"symbol": "A", "start": 1, "end": 2},
        ],
    }
    r = score(s, a)
    assert [d["status"] for d in r["placements"]] == [
        "bass mismatch",
        "quality mismatch",
    ]
    assert r["metrics"]["anchor_exact"] == 0
    assert r["metrics"]["anchor_root"] == 1
    assert r["metrics"]["anchor_close"] == 0


def test_close_enough_rules_are_symmetric_but_do_not_chain():
    for a, b in [
        ("A", "A7"), ("A", "Amaj7"), ("A9", "A7"), ("C", "Cadd9"),
        ("Bbm", "A#m7"), ("Dm6", "Dmin"), ("Dbmaj9/F", "C#M7/F"),
        ("F", "F/F"), ("Am9", "Am7"), ("F5", "F5"), ("N", "N.C."),
    ]:
        assert close_enough(a, b) and close_enough(b, a)
    for a, b in [
        ("A7", "Amaj7"), ("D", "Dm"), ("D", "D5"), ("C", "Csus4"),
        ("F", "Faug"), ("Gdim", "Gm"), ("C", "D7"), ("G/B", "G7"),
        ("C7/E", "C/G"), ("Am7", "Am7b5"), ("N", "C"),
    ]:
        assert not close_enough(a, b) and not close_enough(b, a)


def test_compatible_substitutions_pass_but_changes_still_count(tmp_path):
    s = parse(chart(tmp_path, "A  Dm  G\nGo now home"))
    a = {
        "words": [
            {"text": word, "start": i, "end": i + 0.5}
            for i, word in enumerate(s.words)
        ],
        "chords": [
            {"symbol": chord, "start": i, "end": i + 1}
            for i, chord in enumerate(["A7", "Dm7", "G"])
        ],
    }
    r = score(s, a)
    assert r["metrics"]["anchor_close"] == r["metrics"]["close_sequence"] == 1
    assert r["metrics"]["symbol_sequence"] == pytest.approx(1 / 3)
    assert r["close"]["counts"] == {"close": 2, "same": 1}
    assert r["placements"][0]["status"] == "close enough"
    a["chords"].insert(0, {"symbol": "A", "start": 0, "end": 0.1})
    assert score(s, a)["close"]["counts"] == {"extra": 1, "same": 2, "close": 1}
    del a["chords"][:2]
    assert score(s, a)["close"]["counts"] == {"missing": 1, "same": 1, "close": 1}
