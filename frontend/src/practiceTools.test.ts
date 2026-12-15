import { expect, test, vi } from "vitest";
import { easyCapo, loopRange, nearestBeat, preferences } from "./practiceTools";
import { checkFirst, rhythmChords } from "./rhythm";
import { midiNotes } from "./ear";
import { eleventhVoicings } from "./guitar";
import { chords } from "@tombatossals/chords-db/lib/guitar.json";
import { Chord, parse } from "./score";
import { wavePath } from "./Tracks";

test("waveforms preserve asymmetric peaks, bin positions and true silence", () => {
  expect(wavePath([-8, 4, 0, 0, 2, 4])).toBe(
    "M0.5 27.0V96.0M1.5 50.0V50.0M2.5 27.0V38.5",
  );
  expect(wavePath([0, 0])).toBe("M0.5 50.0V50.0");
  expect(wavePath([])).toBe("");
});

test("partial traces leave unheard bins empty", () => {
  const first = wavePath([-12, 5, 0, 1]);
  expect(wavePath([-12, 5, 0, 1, -8, 5])).toBe(first + "M2.5 30.8V80.7");
});

const c = (symbol: string, start: number, end: number): Chord => ({
  ...parse(symbol)!,
  symbol,
  start,
  end,
  review: true,
  fit: 0.82,
});

test("rhythm leans on sustained chords in the song and merges adjacent shapes", () => {
  const raw = [
    c("Dm7", 0, 4),
    c("Dsus4", 4, 5),
    c("D5", 5, 6),
    c("A7", 6, 8),
    c("Dm7/C", 8, 9),
  ];
  const saved = structuredClone(raw);
  const result = rhythmChords(raw);
  expect(result.map((c) => c.symbol)).toEqual(["Dm", "A7", "Dm/C"]);
  expect(result[0].end).toBe(6);
  expect(raw).toEqual(saved);
  expect(checkFirst(raw[2])).toBe(true);
  expect(checkFirst(raw[0])).toBe(false);
});

test("preserves short, mixed, inverted and unknown harmonies and gaps", () => {
  const raw = [
    c("E", 0, 4),
    c("Em", 4, 6),
    c("E5", 6, 8),
    c("D", 9, 10),
    c("Dsus2", 10, 11),
    c("B", 11, 15),
    c("Bsus4/A", 15, 16),
    c("B", 17, 18),
    c("B", 19, 20),
  ];
  expect(rhythmChords(raw).map((c) => c.symbol)).toEqual(
    raw.map((c) => c.symbol),
  );
  expect(rhythmChords([])).toEqual([]);
});

test("capo maximizes playing time on open chords and uses the lowest tied fret", () => {
  const cs = [c("F#", 0, 7), c("C#", 7, 10), c("B", 10, 14), c("C", 14, 14.2)];
  const hint = easyCapo(cs, 0, false);
  expect(hint.best).toBe(4); // D, A, G. Fret 2 would require B major.
  expect(hint.covered[4]).toBe(14);
  expect(easyCapo(cs, -4, false).best).toBe(0);
  expect(easyCapo([c("F#", 0, 8)], 0, false).best).toBe(2);
});

test("A alone is silent, B completes a range, last section uses the recording end", () => {
  const sections = [{ start: 0 }, { start: 4 }];
  expect(loopRange({ start: 2 }, undefined, sections, 10)).toBeUndefined();
  expect(loopRange({ start: 2, end: 3 }, 1, sections, 10)).toEqual({
    start: 2,
    end: 3,
  });
  expect(loopRange(undefined, 1, sections, 10)).toEqual({ start: 4, end: 10 });
  expect(loopRange(undefined, 8, sections, 10)).toBeUndefined();
});

test("snap ignores invalid and end-of-recording beats", () => {
  expect(nearestBeat([-1, 0, 1, 2], 1.98, 2)).toBe(1);
  expect(nearestBeat([], 2, 4)).toBeUndefined();
  expect(nearestBeat([0.3, 0.6], 0.31, 1)).toBe(0.3);
});

test("synth uses sounding bass, ninths and enharmonic equivalents", () => {
  expect(midiNotes("Cmaj9/E")).toEqual([40, 48, 52, 55, 59, 62]);
  expect(midiNotes("Bb7")).toEqual(midiNotes("A#7"));
  expect(midiNotes("Abm")).toEqual([44, 56, 59, 63]);
  expect(midiNotes("N.C.")).toEqual([]);
  expect(midiNotes("Amadeup")).toEqual([]);
});

test("eleventh previews and rhythm shapes keep the specified bass", () => {
  expect(midiNotes("Badd11")).toEqual([47, 59, 63, 66, 76]);
  expect(midiNotes("Cm11/Eb")).toEqual([39, 48, 51, 55, 58, 62, 65]);
  expect(midiNotes("C11")).toEqual([36, 48, 52, 55, 58, 62, 65]);
  expect(midiNotes("Cmaj11")).toEqual([36, 48, 52, 55, 59, 62, 65]);
  const raw = ["Badd11", "F#m11/E", "G11", "Cmaj11"].map((s, i) =>
    c(s, i, i + 1),
  );
  expect(rhythmChords(raw).map((ch) => ch.symbol)).toEqual([
    "B",
    "F#m/E",
    "G7",
    "C",
  ]);
  expect(raw[1].symbol).toBe("F#m11/E");
});

test("all eleventh fingerings sound the required notes in standard tuning", () => {
  const roots = "C C# D Eb E F F# G Ab A Bb B".split(" ");
  for (const [pc, root] of roots.entries()) {
    const key = root.replace("#", "sharp") as keyof typeof chords;
    for (const quality of ["add11", "11", "m11", "maj11"]) {
      const db = chords[key].find((s) => s.suffix === quality);
      const shapes = eleventhVoicings(root, quality, db?.positions ?? []);
      expect(shapes.length).toBeGreaterThan(0);
      const required = [0, quality === "m11" ? 3 : 4, 5];
      if (quality !== "add11") required.push(quality === "maj11" ? 11 : 10);
      for (const { frets, baseFret } of shapes) {
        const intervals = frets.flatMap((f, i) =>
          f < 0
            ? []
            : [
                ([40, 45, 50, 55, 59, 64][i] + (f && f + baseFret - 1) - pc) %
                  12,
              ],
        );
        expect(intervals).toEqual(expect.arrayContaining(required));
        expect([...required, 2, 7]).toEqual(expect.arrayContaining(intervals));
      }
    }
  }
});

test("preferences validate data and survive blocked storage", () => {
  try {
    vi.stubGlobal("localStorage", {
      getItem: () =>
        JSON.stringify({ rate: 9, size: -1, capo: 20, grid: false, shift: -2 }),
    });
    expect(preferences("x", false)).toMatchObject({
      shift: -2,
      capo: 0,
      rate: 1,
      size: 19,
      grid: false,
    });
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("disabled");
      },
    });
    expect(preferences("x", true)).toMatchObject({
      size: 17,
      rate: 1,
      auto: true,
    });
  } finally {
    vi.unstubAllGlobals();
  }
});
