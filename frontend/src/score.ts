import width from "string-width";

export interface Word {
  letters?: { glyph: string; start: number; score: number }[];
  text: string;
  start: number;
  end: number;
  line: boolean;
  alignment: "ctc" | "estimated" | "whisper" | "edited";
  confidence: number | null;
}
export interface Chord {
  symbol: string;
  start: number;
  end: number;
  root: string | null;
  quality: string | null;
  bass: string | null;
  fit: number | null;
  review: boolean;
  alternatives?: string[];
}
export interface Section {
  name: string;
  start: number;
}
export interface Score {
  version: 1;
  words: Word[];
  chords: Chord[];
  sections: Section[];
}
export interface Analysis extends Score {
  language: string | null;
  key: string | null;
  tempo: number | null;
  duration: number;
  meter: string | null;
  beats: number[];
  downbeats: number[];
  warnings: string[];
  waveform: number[];
}
export type Song = {
  id: string;
  title: string;
  artist: string | null;
  sample: string | null;
  peaks?: number[];
  duration: number;
  artwork: number;
  added: number;
  key?: string;
  tempo?: number;
  status: string;
  stage: string;
  edited: boolean;
  language?: string | null;
  lyric_mode?: string;
  analysis?: Analysis;
};
export type View = { shift: number; capo: number; simple: boolean };

const sharps = "C C# D D# E F F# G G# A A# B".split(" ");
const flats = "C Db D Eb E F Gb G Ab A Bb B".split(" ");
export function transpose(note: string, n: number) {
  if (!n) return note;
  const idx = Math.max(sharps.indexOf(note), flats.indexOf(note));
  return (
    (note.includes("b") ? flats : sharps)[(idx + (n % 12) + 12) % 12] || note
  );
}
export function parse(symbol: string) {
  const match = /^([A-G][#b]?)([a-zA-Z0-9#b+°()\-]*)(?:\/([A-G][#b]?))?$/.exec(
    symbol,
  );
  if (!match) return null;
  return { root: match[1], quality: match[2], bass: match[3] || null };
}
export function shape(symbol: string, view: View) {
  const p = parse(symbol);
  if (!p) return symbol;
  const d = view.shift - view.capo;
  let q = p.quality;
  if (view.simple) {
    if (/^(m7b5|dim7|ø7?)$/.test(q)) q = "dim";
    else if (/^m(?!aj)/.test(q)) q = "m";
    else if (/^(maj|add|6)/.test(q)) q = "";
    else if (/^(9|11|13)/.test(q)) q = "7";
  }
  return (
    transpose(p.root, d) +
    q +
    (p.bass && !view.simple ? "/" + transpose(p.bass, d) : "")
  );
}
export const clock = (t: number) =>
  Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0");
const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });
export const graphemes = (s: string) =>
  Array.from(segmenter.segment(s), (g) => g.segment);

export interface Cell {
  chord?: Chord;
  word?: Word;
  text: string;
  estimated?: boolean;
  forced?: boolean;
  leadMs?: number;
  bar?: boolean;
  span?: number;
}
export interface Row {
  cells: Cell[];
  words: Word[];
  instrumental: boolean;
}
export type Sheet = { section: Section; rows: Row[] }[];

// Map the acoustic model's letters to displayed graphemes. A CTC peak
// identifies a letter, not a syllable boundary. Ignore uncertain intervals.
function letterAnchor(w: Word, letters: string[], t: number) {
  const timings = w.letters;
  if (
    !timings?.length ||
    timings[0].start < w.start ||
    timings.at(-1)!.start >= w.end
  )
    return;
  const written = letters
    .map((s, i) => ({ s, i }))
    .filter(({ s }) => /^[a-z']$/i.test(s));
  if (
    written.length !== timings.length ||
    timings.some(
      (p, i) =>
        p.glyph !== written[i].s.toUpperCase() ||
        (i > 0 && p.start <= timings[i - 1].start),
    )
  )
    return;
  const n = timings.findLastIndex((p) => p.start <= t);
  if (
    n < 0 ||
    timings[n].score < 0.35 ||
    (n + 1 < timings.length && timings[n + 1].score < 0.35)
  )
    return;
  return written[n].i;
}

// Split only at grapheme boundaries. Multiple changes at one boundary receive
// separate cells, even if there is no printable text between them.
function lyricRow(words: Word[], changes: Chord[]): Row {
  const cells: Cell[] = [];
  let i = 0;
  for (const w of words) {
    while (i < changes.length && changes[i].start < w.start)
      cells.push({ text: "", chord: changes[i++] });
    const letters = graphemes(w.text);
    let from = 0,
      anchor: Chord | undefined,
      forced = false;
    const flush = (to: number) => {
      if (to > from || anchor)
        cells.push({
          word: w,
          text: letters.slice(from, to).join(""),
          chord: anchor,
          estimated: !!anchor && anchor.start > w.start && !forced,
          forced,
        });
      from = to;
    };
    while (
      i < changes.length &&
      (changes[i].start < w.end || changes[i].start === w.start)
    ) {
      const chord = changes[i++];
      const ratio = (chord.start - w.start) / Math.max(0.001, w.end - w.start);
      const pos =
        ratio === 0
          ? 0
          : Math.min(
              letters.length - 1,
              Math.max(
                letters.length > 1 ? 1 : 0,
                Math.round(letters.length * ratio),
              ),
            );
      const point = letterAnchor(w, letters, chord.start);
      const target = Math.max(from, point ?? pos);
      flush(target);
      anchor = chord;
      forced = point === target;
    }
    flush(letters.length);
    cells[cells.length - 1].text += " ";
  }
  while (i < changes.length) cells.push({ text: "", chord: changes[i++] });
  return { cells, words, instrumental: false };
}
function bars(chords: Chord[], a: Analysis, start: number, end: number): Row[] {
  const beat = 60 / (a.tempo || 100);
  const bars = a.downbeats.length
    ? a.downbeats
    : a.beats.filter((_, i) => i % 4 === 0);
  const boundaries = [
    start,
    ...bars.filter((t) => t > start + 0.45 * beat && t < end - 0.45 * beat),
    end,
  ];
  const rows: Row[] = [];
  let cells: Cell[] = [];
  for (let i = 0; i < boundaries.length - 1; i++) {
    const from = boundaries[i],
      to = boundaries[i + 1];
    const changes = chords.filter((c) => c.start >= from && c.start < to);
    const times = changes.map((c) => c.start);
    if (!times.length || times[0] - from > 0.4 * beat) times.unshift(from);
    for (const [n, t] of times.entries()) {
      const chord = changes.find((c) => c.start === t);
      cells.push({
        chord,
        text: chord ? "" : "—",
        bar: n === 0,
        span: Math.min(4, Math.max(1, ((times[n + 1] ?? to) - t) / beat)),
      });
    }
    if ((i + 1) % 4 === 0 || to === end) {
      rows.push({ cells, words: [], instrumental: true });
      cells = [];
    }
  }
  return rows;
}
export function layout(a: Analysis): Sheet {
  return a.sections.map((section, i) => {
    const start = section.start,
      end = a.sections[i + 1]?.start ?? a.duration;
    const within = ({ start: t }: { start: number }) => t >= start && t < end;
    const words = a.words.filter(within),
      changes = a.chords.filter(within);
    if (!words.length) return { section, rows: bars(changes, a, start, end) };
    const lines: Word[][] = [];
    for (const w of words) {
      if (w.line || !lines.length) lines.push([]);
      lines[lines.length - 1].push(w);
    }
    let left = start;
    const rows = lines.map((line, j) => {
      const right =
        j + 1 === lines.length
          ? end
          : Math.max(
              line.at(-1)!.end,
              Math.min(
                (line.at(-1)!.end + lines[j + 1][0].start) / 2,
                lines[j + 1][0].start - 0.26,
              ),
            );
      const row = lyricRow(
        line,
        changes.filter((c) => c.start >= left && c.start < right),
      );
      left = right;
      return row;
    });
    return { section, rows };
  });
}
// Keep the time-based layout intact for playback and evaluation. When a
// pickup lands just before the next word, print it over the leading edge
// of that word. Never move a mid-word change or combine two chord labels.
export function displayCells(row: Row): Cell[] {
  if (row.instrumental) return row.cells;
  const result: Cell[] = [];
  for (const cell of row.cells) {
    const previous = result.at(-1);
    if (
      cell.word &&
      !cell.chord &&
      previous?.chord &&
      !previous.word &&
      !previous.text
    ) {
      const lead = cell.word.start - previous.chord.start;
      // A line-opening pickup has no preceding lyric on the same row.
      const limit = cell.word === row.words[0] ? 0.26 : 0.15;
      if (lead > 0 && lead <= limit) {
        result[result.length - 1] = {
          ...cell,
          chord: previous.chord,
          leadMs: Math.round(lead * 1000),
        };
        continue;
      }
    }
    result.push(cell);
  }
  return result;
}

export function exportText(
  a: Analysis,
  title: string,
  artist: string,
  v: View,
  format: string,
) {
  const sheet = layout(a);
  const label = (c: Chord) => shape(c.symbol, v);
  if (format === "json")
    return JSON.stringify(
      {
        title,
        artist,
        analysis: a,
        view: v,
        displayChords: a.chords.map(label),
      },
      null,
      2,
    );
  if (format === "lrc")
    return sheet
      .flatMap((s) => s.rows)
      .filter((r) => r.words.length)
      .map((r) => {
        const tag = (t: number) =>
          [Math.floor(t / 60), Math.floor(t % 60)]
            .map((n) => String(n).padStart(2, "0"))
            .join(":") +
          "." +
          String(Math.floor(t * 100) % 100).padStart(2, "0");
        return (
          "[" +
          tag(r.words[0].start) +
          "]" +
          r.words.map((w) => "<" + tag(w.start) + ">" + w.text).join(" ")
        );
      })
      .join("\n");
  const pro = format === "cho";
  const result = pro
    ? [
        "{title: " + title + "}",
        "{artist: " + artist + "}",
        "{capo: " + v.capo + "}",
      ]
    : [
        title,
        artist,
        "Shapes: " + shape(a.key || "—", v) + "   Capo: " + v.capo,
      ];
  for (const { section, rows } of sheet) {
    result.push(
      "",
      pro ? "{comment: " + section.name + "}" : "[" + section.name + "]",
    );
    for (const row of rows) {
      let top = "",
        bottom = "";
      for (const cell of displayCells(row)) {
        const c = cell.chord ? label(cell.chord) : "";
        if (row.instrumental || pro) {
          bottom +=
            (cell.bar ? "| " : "") +
            (pro && c ? "[" + c + "]" : c) +
            cell.text +
            (row.instrumental ? "  " : "");
        } else {
          const n = Math.max(width(c) + (c ? 1 : 0), width(cell.text));
          top += c + " ".repeat(n - width(c));
          bottom += cell.text + " ".repeat(n - width(cell.text));
        }
      }
      if (top.trim()) result.push(top.trimEnd());
      result.push(bottom.trimEnd() + (row.instrumental ? " |" : ""));
    }
  }
  return result.join("\n");
}
