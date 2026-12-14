import { it, expect } from "vitest";
import { Analysis, Chord, layout, shape, graphemes, exportText } from "./score";
const changes = [0, 0.3, 1, 1.3, 1.33, 1.9, 2.2, 2.8, 4.2, 6, 6.1];
const chords = changes.map(
  (start, i) =>
    ({
      start,
      end: changes[i + 1] ?? 8,
      symbol: i === 3 ? "F#m7/C#" : "G",
    }) as Chord,
);
const a = {
  chords,
  words: [
    { start: 1, end: 2, text: "underneath", line: true },
    { start: 2.5, end: 3, text: "शाम", line: false },
    { start: 4, end: 4, text: "आओ", line: true },
  ],
  duration: 8,
  beats: [0, 1, 2, 3, 4, 5, 6, 7],
  downbeats: [],
  sections: [
    { start: 0, name: "Verse" },
    { start: 5, name: "Outro" },
  ],
} as unknown as Analysis;
const cells = layout(a).flatMap((s) => s.rows.flatMap((r) => r.cells));
it("preserves every event through pre-roll, sustain, rapid changes, gaps and post-roll", () => {
  expect(cells.flatMap((c) => (c.chord ? [c.chord.start] : []))).toEqual(
    changes,
  );
  expect(
    cells
      .filter((c) => c.word === a.words[0])
      .map((c) => c.text)
      .join(""),
  ).toBe("underneath ");
  expect(cells.find((c) => c.chord?.start === 1.3)?.estimated).toBe(true);
  expect(cells.find((c) => c.chord?.start === 2.2)?.word).toBeUndefined();
  expect(graphemes("शाम")).toEqual(["शा", "म"]);
  expect(layout(a)[1].rows[0].instrumental).toBe(true);
});
it("keeps slash bass and extensions reversible", () => {
  expect(shape("F#m7/C#", { shift: 3, capo: 1, simple: false })).toEqual(
    "G#m7/D#",
  );
  expect(shape("Bm7b5/F", { shift: 1, capo: 0, simple: false })).toBe(
    "Cm7b5/F#",
  );
  expect(shape("Bm7b5/F", { shift: 1, capo: 0, simple: true })).toBe("Cdim");
  expect(shape("Gdim7", { shift: 0, capo: 0, simple: true })).toBe("Gdim");
  expect(shape("Am9", { shift: 0, capo: 0, simple: true })).toBe("Am");
  expect(shape("N.C.", { shift: 3, capo: 2, simple: false })).toBe("N.C.");
});
it("exports anchored chordpro, aligned text and timed lyrics", () => {
  const out = (fmt: string) =>
    exportText(a, "test", "artist", { shift: 0, capo: 0, simple: false }, fmt);
  expect(out("cho")).toContain("und[F#m7/C#][G]erneat[G]h");
  expect(out("txt")).toContain("F#m7/C#");
  expect(out("lrc")).toContain("<00:02.50>शाम");
  expect(JSON.parse(out("json")).analysis.chords).toEqual(chords);
});

it("uses acoustic timing inside a held vowel and preserves the source events", () => {
  const word = {
    ...a.words[0],
    text: "rain!",
    letters: ["R", "A", "I", "N"].map((glyph, i) => ({
      glyph,
      start: [1, 1.08, 1.83, 1.95][i],
      score: 0.92,
    })),
  };
  const chord = { ...a.chords[3], start: 1.77 };
  const data = { ...a, words: [word], chords: [chord] };
  const anchored = layout(data)[0].rows[0].cells;
  expect(anchored[1].text).toBe("ain! ");
  expect(anchored[1].forced).toBe(true);
  expect(anchored[1].chord!.start).toBe(1.77);
  expect(
    exportText(data, "", "", { shift: 0, capo: 0, simple: false }, "cho"),
  ).toContain("r[F#m7/C#]ain!");
  word.letters[1].score = 0.01;
  expect(layout(data)[0].rows[0].cells[1].estimated).toBe(true);
});
