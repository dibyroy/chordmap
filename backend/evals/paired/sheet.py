"""Parse printed chord charts without using predictions to choose the key or layout."""

import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from statistics import median

from studio.music import NOTES

NOTE = r"[A-G][#b]?"
QUALITY = r"(?:maj|min|dim|aug|sus|add|omit|no|alt|M|m|ø|°|Δ|[-+]|[#b]?\d|[(),])*"
SYMBOL = re.compile(rf"({NOTE})({QUALITY})(?:/({NOTE}))?")
ALIASES = {
    "maj": "",
    "M": "",
    "sus": "sus4",
    "+": "aug",
    "°": "dim",
    "°7": "dim7",
    "ø": "m7b5",
    "ø7": "m7b5",
    "Δ": "maj7",
}
REST = "N.C."


def pitch(note, shift=0):
    pc = NOTES.index(note[0]) + {"#": 1, "b": -1, "": 0}[note[1:]]
    return NOTES[(pc + shift) % 12]


def canonical(value, shift=0):
    value = value.rstrip("*").replace("♯", "#").replace("♭", "b")
    if value in ("N", "NC", "N.C", REST):
        return REST
    match = SYMBOL.fullmatch(value)
    if not match:
        raise ValueError(f"Unsupported chord {value!r}")
    name, quality, bass = match.groups()
    quality = ALIASES.get(quality, quality)
    quality = re.sub(r"^(?:min|-)", "m", quality)
    quality = re.sub(r"^(?:M|Δ)", "maj", quality)
    return pitch(name, shift) + quality + ("/" + pitch(bass, shift) if bass else "")


def root(value):
    return re.match(NOTE, value)[0] if value != REST else REST


def tokens(line):
    """Return normalized token and original character span, preserving vowel signs."""
    line = line.replace("’", "'")
    start = None
    for i, char in enumerate(line + " "):
        if unicodedata.category(char)[0] in "LMN" or (
            char == "'"
            and start is not None
            and i + 1 < len(line)
            and line[i + 1].isalnum()
        ):
            if start is None:
                start = i
        elif start is not None:
            yield unicodedata.normalize("NFC", line[start:i].casefold()), start, i
            start = None


def pdf_lines(path):
    # Poppler's default layout mode reflows whitespace between words. Recover
    # the original text grid per page from bounding boxes of monospaced glyphs.
    if not shutil.which("pdftotext"):
        raise ValueError("Install Poppler (pdftotext) or provide a UTF-8 .txt chart")
    try:
        data = subprocess.run(
            ["pdftotext", "-bbox", str(path.resolve()), "-"],
            capture_output=True,
            check=True,
            timeout=45,
        ).stdout
        document = ET.fromstring(data)
    except (subprocess.SubprocessError, ET.ParseError) as exc:
        raise ValueError("Cannot extract PDF text. Try a UTF-8 .txt chart") from exc
    lines = []
    for page in document.iterfind(".//{*}page"):
        rows = []
        cells = []
        for word in sorted(
            page.iterfind("{*}word"), key=lambda w: float(w.get("yMin"))
        ):
            text = word.text
            if not text:
                continue
            x, y, end = (float(word.get(k)) for k in ("xMin", "yMin", "xMax"))
            if not rows or abs(y - rows[-1][0]) > 2:
                rows.append((y, []))
            rows[-1][1].append((x, text))
            if end > x:
                cells.append((end - x) / len(text))
        if not cells:
            continue
        unit = median(cells)
        left = min(x for _, row in rows for x, _ in row)
        for _, row in rows:
            line = ""
            for x, text in sorted(row):
                col = round((x - left) / unit)
                line = line.ljust(col) + text
            lines.append(line)
    if not lines:
        raise ValueError("No selectable text in PDF. Supply a text chart")
    return lines


@dataclass
class Position:
    section: str
    row: int
    column: int
    symbol: str
    word: int | None = None


@dataclass
class Sheet:
    capo: int
    words: list[str] = field(default_factory=list)
    positions: list[Position] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


SECTION = re.compile(r"^\[([^\[\]]+)\]$")
CAPO = re.compile(
    r"^\{?capo\s*:?\s*(?:on\s+)?(?:fret\s*)?(\d+|none|no capo)(?:st|nd|rd|th)?\b",
    re.IGNORECASE,
)
PAGE = re.compile(r"^(?:Page\s*)?\d+\s*(?:/|of)\s*\d+$", re.IGNORECASE)
REPEAT = re.compile(
    r"(?:\bx\s*\d+\b|\b\d+\s*x\b|^repeat\b|:\||\|:|^\{chorus\})", re.IGNORECASE
)


def chord_row(line):
    matches = list(re.finditer(r"[^\s|:]+", line))
    values = []
    other = []
    for item in matches:
        if item[0] in ("-", "/", "%"):
            continue
        try:
            values.append((item.start(), canonical(item[0])))
        except ValueError:
            other.append(item[0])
    if values and other and len(values) >= 2 and len(other) <= 1:
        raise ValueError(
            f"Check mixed chord row {line.strip()!r}. Expand repeats or correct notation"
        )
    return values if not other else []


def parse(path, capo=None, shift=0):
    lines = (
        pdf_lines(path)
        if path.suffix.lower() == ".pdf"
        else path.read_text(encoding="utf-8-sig").splitlines()
    )
    lines = [line.expandtabs(8).rstrip() for line in lines]
    detected = set()
    for line in lines:
        m = CAPO.match(line.strip())
        if m:
            detected.add(int(m[1]) if m[1].isdigit() else 0)
        elif re.match(r"^\{?capo\b", line.strip(), re.IGNORECASE) and capo is None:
            raise ValueError("Unclear capo. Set capo explicitly in JSON")
    if capo is None:
        if len(detected) > 1 or any(n > 12 for n in detected):
            raise ValueError("Check capo changes and supply a chart in a single tuning")
        capo = next(iter(detected), 0)
    sheet = Sheet(capo)
    if detected and detected != {capo}:
        sheet.warnings.append("Explicit capo overrides the printed capo")
    if any(
        re.match(r"^tuning\s*:", s.strip(), re.IGNORECASE)
        and not re.fullmatch(
            r"tuning\s*:\s*(?:standard|E\s*A\s*D\s*G\s*B\s*E)", s.strip(), re.IGNORECASE
        )
        for s in lines
    ):
        sheet.warnings.append("Check nonstandard tuning and shift")
    first = next(
        (i for i, line in enumerate(lines) if SECTION.fullmatch(line.strip())), 0
    )
    pending = []
    section = "Song"
    started = False
    for i, line in enumerate(lines[first:], first + 1):
        text = line.strip()
        if (
            not text
            or PAGE.fullmatch(text)
            or text.startswith(("http://", "https://", "#"))
            or CAPO.match(text)
        ):
            continue
        if REPEAT.search(text):
            raise ValueError(
                f"Expand repeated sections in a text copy of row {i} ({text!r})"
            )
        heading = SECTION.fullmatch(text)
        if heading:
            section = heading[1]
            pending = []
            started = True
            continue
        if text.startswith("{") and text.endswith("}"):
            continue
        if not started and re.match(
            r"^(?:tuning|difficulty|key|artist|title|tempo)\s*:", text, re.IGNORECASE
        ):
            continue
        items = chord_row(line)
        if items:
            pending = [
                Position(section, i, col, canonical(s, capo + shift))
                for col, s in items
            ]
            sheet.positions.extend(pending)
            started = True
            continue
        if not started:
            continue
        for token, a, b in tokens(line):
            for p in pending:
                if a <= p.column < b:
                    p.word = len(sheet.words)
            sheet.words.append(token)
        pending = []
    if not sheet.positions or not any(p.symbol != REST for p in sheet.positions):
        raise ValueError(
            "No playable chord rows found. Use chord lines above lyrics or instrumental bars"
        )
    if sheet.words and not any(p.word is not None for p in sheet.positions):
        sheet.warnings.append("No chord columns overlap words. Check chart layout")
    if path.suffix.lower() == ".pdf":
        sheet.warnings.append("Verify the extracted PDF columns before tuning")
    return sheet
