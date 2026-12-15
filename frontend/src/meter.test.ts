import { test, expect } from "vitest";
import { alignChords, beatAnchor, meterPlan, progressAt } from "./meter";
import { lyricFraction } from "./Playback";
import { layout, practiceSheet, type Analysis, type Chord } from "./score";

test("the cursor interpolates reliable letter times and respects both ends", () => {
  const fragment = {
    from: 2,
    until: 4,
    points: [[2.4, 0.5]] as [number, number][],
  };
  expect(lyricFraction(fragment, 2.4)).toBe(0.5);
  expect(lyricFraction(fragment, 3.2)).toBeCloseTo(0.75);
  expect(lyricFraction(fragment, 5)).toBe(1);
  expect(lyricFraction({ ...fragment, points: [] }, 2.4)).toBeCloseTo(0.2);
});

test("compound meter can use the eighth or dotted quarter as the tracked pulse", () => {
  const a = song("6/8");
  expect(meterPlan(a, "", undefined, 3).measures[0].end).toBe(1);
  expect(meterPlan(a, "", undefined, 1).measures[0].end).toBe(3);
});
function song(meter: string | null = "4/4"): Analysis {
  return {
    duration: 8,
    tempo: 120,
    beats: Array.from({ length: 16 }, (_, i) => i / 2),
    downbeats: [],
    meter,
    words: [],
    sections: [
      { name: "Intro", start: 0 },
      { name: "Verse", start: 3.5 },
    ],
    chords: [0, 0.15, 1, 3.75, 4, 6].map((start) => ({ start, symbol: "C" })),
  } as unknown as Analysis;
}
test("keeps four tracked beats per bar across section changes", () => {
  const a = song(),
    rows = layout(a).flatMap((s) => s.rows);
  const cells = rows.flatMap((r) => r.cells);
  expect(cells.flatMap((c) => (c.measure ? [c.measure.start] : []))).toEqual([
    0, 2, 4, 6,
  ]);
  expect(cells.flatMap((c) => (c.chord ? [c.chord.start] : []))).toEqual(
    a.chords.map((c) => c.start),
  );
  expect(
    cells.filter((c) => c.measure).every((c) => c.measure!.beats.length === 4),
  ).toBe(true);
});
test("keeps a pickup separate from the first full measure and follows tempo changes", () => {
  const a = song();
  a.beats = [0, 0.4, 1, 1.5, 2.2, 2.8, 3.4, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5];
  a.downbeats = [1, 3.4, 5.5];
  const { measures: m } = meterPlan(a);
  expect(m[0].pickup).toBe(true);
  expect(m[1].beats).toEqual([1, 1.5, 2.2, 2.8]);
  expect(m[1].number).toBe(1);
  expect(progressAt(m[1], 2.5)).toEqual({ beat: 2, fraction: 0.625 });
  expect(m.at(-1)?.partial).toBe(true);
});
test.each(["2/4", "3/4", "5/4", "7/4", "5/8", "6/8", "7/8", "9/8", "12/8"])(
  "honors %s and keeps a partial last bar",
  (meter) => {
    const a = song(meter);
    const m = meterPlan(a);
    expect(m.measures[0].beats.length).toEqual(Number(meter.split("/")[0]));
    expect(m.measures.at(-1)?.end).toBe(a.duration);
    expect(m.measures.flatMap((b) => b.beats)).toEqual(a.beats);
  },
);
test("uses dotted pulses in a compound meter with two tracked pulses per bar", () => {
  const a = song("6/8");
  a.downbeats = [0, 1, 2, 3];
  const m = meterPlan(a);
  expect(m.measures[1].beats).toHaveLength(6);
  expect(m.measures[1].beats[3]).toBe(1.5);
  expect(m.measures[1].end).toBe(2);
});
test("allows an explicit new beat one and an override", () => {
  const a = song();
  a.downbeats = [0, 2, 4];
  const m = meterPlan(a, "3/4", 0.94);
  expect(m.measures[1].beats).toEqual([1, 1.5, 2]);
  expect(m.measures[2].beats).toEqual([2.5, 3, 3.5]);
  expect(a.downbeats).toEqual([0, 2, 4]);
});
test("a splice can shorten a bar and reset the count throughout the sheet", () => {
  const a = song();
  a.downbeats = [0, 2, 3, 5, 7];
  const { measures } = meterPlan(a);
  expect(measures.map((m) => m.start)).toEqual(a.downbeats);
  expect(measures.map((m) => m.number)).toEqual([1, 2, 3, 4, 5]);
  expect(measures[1].beats).toEqual([2, 2.5]);
  expect(measures[1].partial).toBe(true);
  expect(measures.flatMap((m) => m.beats)).toEqual(a.beats);
  expect(progressAt(measures[2], 3.25)).toEqual({ beat: 0, fraction: 0.125 });
  expect(meterPlan(a, "3/4").measures[1].beats).toEqual([1.5, 2, 2.5]);
  expect(meterPlan(a, "", 0).measures.map((m) => m.start)).toEqual([
    0, 2, 4, 6,
  ]);
  a.words = [
    {
      start: 3.01,
      end: 3.24,
      text: "one",
      line: true,
      alignment: "estimated",
      confidence: null,
    },
  ];
  const sheet = practiceSheet(a, measures, a.beats);
  const cells = sheet.flatMap((s) => s.rows.flatMap((r) => r.cells));
  expect(
    cells.find((c) => c.measure?.start === 3)?.vocals?.[0][0].text.trim(),
  ).toBe("one");
});

test("manual corrections are independent across tempo sections", () => {
  const a = song();
  a.tempoMap = [
    { start: 0, bpm: 120 },
    { start: 2, bpm: 96 },
    { start: 6, bpm: 117 },
  ];
  a.downbeats = [0, 2, 4, 6];
  const starts = (anchors: Record<number, number>) =>
    meterPlan(a, "", undefined, 0, anchors)
      .measures.filter((m) => !m.pickup)
      .map((m) => m.start);
  expect(starts({ 2: 4.56 })).toEqual([0, 2, 2.5, 4.5, 6]);
  expect(starts({ 2: 4.56, 6: 6.57 })).toEqual([0, 2, 2.5, 4.5, 6.5]);
  expect(starts({ 6: 6.57 })).toEqual([0, 2, 4, 6, 6.5]);
  expect(starts({})).toEqual(a.downbeats);
});

test("uses the opening pulse for a count-in before a long faster passage", () => {
  const a = song();
  a.beats = [
    1.6,
    2.4,
    3.2,
    4,
    4.8,
    5.6,
    6.4,
    7.2,
    8,
    ...Array.from({ length: 32 }, (_, i) => 8.4 + i * 0.4),
  ];
  a.duration = 21.2;
  a.downbeats = [1.6, 4.8, 8, 9.6];
  const { measures } = meterPlan(a);
  expect(measures[0].beats).toHaveLength(2);
  expect(measures[1].number).toBe(1);
});
test("falls back to tempo when beat tracking fails", () => {
  const a = song(null);
  a.beats = [];
  const m = meterPlan(a);
  expect(m.estimated).toBe(true);
  expect(m.measures.map((b) => b.start)).toEqual([0, 2, 4, 6]);
});
test("does not extrapolate a new bar for a few milliseconds of tail audio", () => {
  const a = song();
  a.duration = 8.016;
  const { measures } = meterPlan(a);
  expect(measures).toHaveLength(4);
  expect(measures[3].end).toBe(8.016);
});
test("leaves the count-in outside bar one and honors a manual correction later", () => {
  const a = song();
  a.downbeats = [3, 5, 7];
  const { measures } = meterPlan(a);
  expect(measures.map((m) => m.number)).toEqual([0, 0, 1, 2, 3]);
  expect(measures[1].leadIn).toBe(true);
  expect(measures[2].beats).toEqual([3, 3.5, 4, 4.5]);
  expect(meterPlan(a, "", 6.5).measures[1].start).toBe(0.5);
  expect(meterPlan(a, "", 6.5).measures[1].number).toBe(1);
});
test("backfilled silence does not consume bar numbers", () => {
  const a = song();
  a.beats = a.beats.slice(8);
  a.downbeats = [4, 6];
  const { measures } = meterPlan(a);
  expect(measures.map((m) => m.number)).toEqual([0, 0, 1, 2]);
  expect(measures[2].beats[0]).toEqual(4);
});
test("retains fragment start times for a chord inside a word", () => {
  const a = song();
  a.words = [
    {
      start: 0.6,
      end: 1.6,
      text: "morning",
      line: true,
      alignment: "estimated",
      confidence: null,
    },
  ];
  const text = layout(a)[0].rows[0].cells.filter((c) => c.word);
  expect(text.map((c) => [c.from, c.until])).toEqual([
    [0.6, 1],
    [1, 1.6],
  ]);
});

function events(starts: number[], end: number) {
  return starts.map(
    (start, i) =>
      ({
        start,
        end: starts[i + 1] ?? end,
        root: ["C#", "A", "E", "C#"][i],
        symbol: ["C#m", "A", "E", "C#m"][i],
      }) as Chord,
  );
}
test("a short anticipation lands on the following bar and keeps the source recording intact", () => {
  const a = song();
  a.duration = 9;
  a.beats = [
    0, 0.743, 1.5325, 2.4381, 3.3437, 4.226, 5.1084, 6.014, 6.9195, 7.8019,
    8.6843,
  ];
  a.downbeats = [1.5325, 5.1084, 8.6843];
  a.chords = events([0.3947, 5.0656, 6.0174, 8.0327], 9);
  const { measures } = meterPlan(a);
  const ticks = measures.flatMap((m) => m.beats);
  const chords = alignChords(a.chords, ticks);
  expect(chords.map((c) => c.start)).toEqual([0.3947, 5.1084, 6.014, 8.0327]);
  expect(chords[0].end).toBe(chords[1].start);
  expect(chords[1].end).toBe(chords[2].start);
  expect(a.chords[0].end).toBe(5.0656);
  expect(a.chords[1].start).toBe(5.0656);
  const cells = practiceSheet({ ...a, chords }, measures, ticks).flatMap((s) =>
    s.rows.flatMap((r) => r.cells),
  );
  expect(cells.find((c) => c.measure?.number === 2)?.chord?.symbol).toBe("A");
  expect(cells.find((c) => c.measure?.number === 1)?.held?.symbol).toBe("C#m");
});
test("beat tolerance follows the local interval and protects syncopation and fast changes", () => {
  const ticks = [0, 0.5, 1, 1.25, 1.5, 2.5];
  expect(beatAnchor(ticks, 0.94)).toBe(1);
  expect(beatAnchor(ticks, 1.19)).toBe(1.19);
  expect(beatAnchor(ticks, 1.22)).toBe(1.25);
  expect(beatAnchor(ticks, 2.37)).toBe(2.37);
  expect(beatAnchor(ticks, 1.52)).toBe(1.5);
  expect(beatAnchor(ticks, 1.625)).toBe(1.625);
  const quick = events([0, 0.95, 1.02, 1.42], 2);
  expect(alignChords(quick, ticks)).toEqual(quick);
  const gap = events([0, 1.02], 2);
  gap[0].end = 0.82;
  expect(alignChords(gap, ticks)[0].end).toBe(0.82);
});
test("the lyric view and grid cover every beat exactly once across mid-bar section breaks", () => {
  const a = song();
  a.words = [
    { start: 3.55, end: 4.6, text: "morning", line: true },
    { start: 4.8, end: 5.2, text: "light", line: false },
  ] as Analysis["words"];
  for (const meter of ["4/4", "3/4", "6/8", "7/8"]) {
    const { measures } = meterPlan(a, meter, 0.5, 3);
    const ticks = measures.flatMap((m) => m.beats);
    const cells = practiceSheet(a, measures, ticks).flatMap((s) =>
      s.rows.flatMap((r) => r.cells),
    );
    expect(cells.flatMap((c) => c.measure?.beats ?? [])).toEqual(ticks);
    expect(cells.flatMap((c) => c.chord ?? [])).toEqual(a.chords);
    const vocals = cells.flatMap((c) => c.vocals?.flat() ?? []);
    expect(vocals.map((c) => c.text).join("")).toBe("morning light ");
    expect(vocals[0].from).toBe(3.55);
    expect(vocals.at(-1)?.until).toBe(5.2);
  }
});
