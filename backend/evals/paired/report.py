"""Private, standalone report with local audio links and per-song CSV."""

import csv
from html import escape
from pathlib import Path
from urllib.parse import quote

NAMES = {
    "close_sequence": "Chord order · close",
    "symbol_sequence": "Chord order · exact",
    "root_sequence": "Root order",
    "anchor_close": "At word · close",
    "anchor_exact": "At word · exact",
    "anchor_root": "Root at word",
    "anchor_coverage": "Anchor coverage",
    "wer": "Word error ↓",
    "timed_close": "Timed · close",
    "timed_exact": "Timed · exact",
    "timed_root": "Timed root",
    "boundary_f1": "Boundary F1",
}


def cell(value):
    if value is None:
        return "—"
    return escape(str(value))


def change(key, value):
    if value is None:
        return ""
    style = (
        "neutral" if not value else "up" if (value > 0) != (key == "wer") else "down"
    )
    return f'<small class="{style}">{100 * value:+.1f} pp</small>'


def summary(output):
    stats = output.get("summary", {})
    items = []
    for k, label in NAMES.items():
        if k in stats:
            entry = stats[k]
            items.append(
                f"<div><span>{label}</span><strong>{entry['mean']:.1%}</strong>"
                f"{change(k, entry.get('delta'))}<small>n = {entry['songs']}</small></div>"
            )
    return '<div class="stats">' + "".join(items) + "</div>"


def table(headers, rows):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join(f"<th>{s}</th>" for s in headers)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows
        )
        + "</tbody></table></div>"
    )


def stamp(seconds):
    if seconds is None:
        return "—"
    minutes, s = divmod(round(seconds, 1), 60)
    return f'<button data-seek="{float(seconds)}">▶ {int(minutes)}:{s:04.1f}</button>'


def detail(title, headers, rows):
    if not rows:
        return ""
    return (
        f"<details><summary>{title} <span>{len(rows)}</span></summary>"
        + table(headers, rows)
        + "</details>"
    )


def song(t, index):
    counts = t["counts"]
    mode = t["options"]["mode"]
    src = quote("../../" + t["file"], safe="/")
    content = [
        f'<article id="s{index}"><a href="#top" class="back">↑ Summary</a><h2>{cell(t["name"])}</h2>',
        f"<p>{cell(t['config'])} · {t['duration']:.1f}s audio · {t['seconds']:.1f}s inference"
        + (" (cached)" if t["cached"] else "")
        + "</p>",
        f"<p>Capo {t['capo']} · shift {t['options']['shift']:+d} · {cell(mode)} · {counts['markings']} markings · {counts['words']} words</p>",
        f'<audio controls preload="none" src="{src}"></audio>',
    ]
    if counts.get("anchors"):
        content.append(
            f'<p class="score">Of {counts["anchors"]} printed changes over words, '
            f"{counts['matched']} words matched, {counts['near_root']} roots matched and "
            f"{counts['near_close']} chords passed, including {counts['near_exact']} exact matches.</p>"
        )
    content += [f'<p class="warn">{cell(w)}</p>' for w in t["warnings"]]
    rows = [
        [
            stamp(d["time"]),
            cell(d["section"]),
            cell(d["word"]),
            cell(d["reference"]),
            cell(d["heard"]),
            cell(" ".join(d["during"]) or None),
            cell(d["status"]),
        ]
        for d in t.get("placements", [])
    ]
    content.append(
        detail(
            "Changes over words",
            (
                "Listen",
                "Section",
                "Word",
                "Chart",
                "Nearby root match",
                "Sounding",
                "Status",
            ),
            rows,
        )
    )
    for title, errors in [
        ("Chord order errors · close", t["close"]["errors"]),
        ("Chord order errors · exact", t["symbols"]["errors"]),
        ("Root order errors", t["roots"]["errors"]),
        ("Lyric errors", t.get("lyric_errors", [])),
    ]:
        rows = [
            [
                stamp(d["time"]),
                cell(d.get("section", d.get("index"))),
                cell(d["reference"]),
                cell(d["heard"]),
                cell(d["status"]),
            ]
            for d in errors
        ]
        content.append(
            detail(
                title, ("Listen", "Section or index", "Chart", "Detected", "Edit"), rows
            )
        )
    return "".join(content) + "</article>"


def csv_text(value):
    # Prevent spreadsheet formulas in file names and tags.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def report(folder, output):
    tracks = output["tracks"]
    keys = [k for k in NAMES if any(t["metrics"].get(k) is not None for t in tracks)]
    with (folder / "songs.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["track", "tags", "config", "seconds", *keys, *["delta_" + k for k in keys]]
        )
        for t in tracks:
            writer.writerow(
                [
                    csv_text(t["name"]),
                    csv_text(", ".join(t["options"]["tags"])),
                    csv_text(t["config"]),
                    t["seconds"],
                    *[t["metrics"].get(k) for k in keys],
                    *[t.get("delta", {}).get(k) for k in keys],
                ]
            )
    title = cell(output["name"])
    compare = f" vs {cell(output['compare'])}" if output["compare"] else ""
    html = [
        f'<div class="eyebrow">{cell(output["split"])} · {len(tracks)} completed · {cell(output["created"][:10])}</div>',
        f"<h1>{title}{compare}</h1>",
    ]
    if output["failures"]:
        html.append('<h2 class="down">Incomplete run · averages withheld</h2>')
        for fail in output["failures"]:
            html.append(f"<p>{cell(fail['name'])} — {cell(fail['error'])}</p>")
    else:
        html.append(summary(output))
    if tracks:
        html.append(
            "<p>Each song counts equally. Close includes exact matches and compatible "
            "extensions such as A and A7 with the same root and bass. Missing and extra "
            "changes still count. Lower word error is better. A dash means no score.</p>"
        )
        rows = []
        for i, t in enumerate(tracks):
            row = [f'<a href="#s{i}">{cell(t["name"])} ↘</a>']
            for k in keys:
                value = t["metrics"].get(k)
                row.append(
                    "—"
                    if value is None
                    else f"{value:.1%}" + change(k, t.get("delta", {}).get(k))
                )
            rows.append(row)
        html.append(table(["Recording", *[NAMES[k] for k in keys]], rows))
        if output.get("tags"):
            rows = [
                [
                    cell(tag),
                    *[
                        f"{scores[k]['mean']:.1%} · {scores[k]['songs']}"
                        if k in scores
                        else "—"
                        for k in keys
                    ],
                ]
                for tag, scores in output["tags"].items()
            ]
            html.append(
                detail(
                    "By tag · mean and song count",
                    ["Tag", *[NAMES[k] for k in keys]],
                    rows,
                )
            )
        if counts := output.get("placement_counts"):
            html.append(
                detail(
                    "Changes over words across all songs",
                    ["Outcome", "Count", "Share"],
                    [
                        [cell(k), str(v), f"{v / sum(counts.values()):.1%}"]
                        for k, v in sorted(counts.items(), key=lambda p: -p[1])
                    ],
                )
            )
        html.append(
            "<aside>Printed charts measure agreement. Word scores use detected word intervals ±200 ms and count missed words as misses. Only timestamped labels measure recording time. Select a timestamp to listen from one second before it.</aside>"
        )
        html.extend(song(t, i) for i, t in enumerate(tracks))
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    (folder / "report.html").write_text(
        template.replace("<!-- report -->", "".join(html)), encoding="utf-8"
    )
