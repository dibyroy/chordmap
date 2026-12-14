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
