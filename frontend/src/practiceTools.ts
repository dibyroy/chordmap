import { Chord, shape } from "./score";
import { meters } from "./meter";

export const sizes = [15, 17, 19, 21, 23, 26, 30];
export const rates = [0.5, 0.65, 0.75, 0.85, 1, 1.15, 1.25, 1.5];

export function preferences(key: string, small: boolean) {
  let data: Record<string, unknown> = {};
  try {
    data = JSON.parse(localStorage.getItem(key) || "{}") || {};
  } catch {
    // Private browsing and malformed settings can both disable persistence.
  }
  const integer = (n: unknown, min: number, max: number) =>
    typeof n === "number" && Number.isInteger(n) && n >= min && n <= max
      ? n
      : 0;
  const choice = (n: unknown, options: number[], fallback: number) =>
    typeof n === "number" && options.includes(n) ? n : fallback;
  const sectionAnchors: Record<number, number> = {};
  for (const [start, time] of Object.entries(data.sectionAnchors ?? {})) {
    if (
      Number.isFinite(+start) &&
      typeof time === "number" &&
      Number.isFinite(time) &&
      time >= +start
    )
      sectionAnchors[+start] = time;
  }
  return {
    sectionAnchors,
    shift: integer(data.shift, -12, 12),
    capo: integer(data.capo, 0, 12),
    size: choice(data.size, sizes, small ? 17 : 19),
    rate: choice(data.rate, rates, 1),
    meter:
      typeof data.meter === "string" && meters.includes(data.meter)
        ? data.meter
        : "",
    subdivision: choice(data.subdivision, [0, 1, 3], 0),
    downbeat:
      typeof data.downbeat === "number" &&
      Number.isFinite(data.downbeat) &&
      data.downbeat >= 0
        ? data.downbeat
        : undefined,
    auto: data.auto !== false,
    simple: data.simple === true,
    rhythm: data.rhythm === true,
    grid: typeof data.grid === "boolean" ? data.grid : undefined,
  };
}

// Estimate time spent on common open shapes, favoring a low fret on ties.
export function easyCapo(chords: Chord[], shift: number, simple: boolean) {
  let best = 0,
    most = 0,
    total = 0;
  const covered = Array(8).fill(0) as number[];
  for (const c of chords) {
    if (!c.root) continue;
    const length = c.end - c.start;
    total += length;
    for (let capo = 0; capo < covered.length; capo++) {
      const symbol = shape(c.symbol, { capo, shift, simple });
      if (/^(?:[ACDEG](?:7|maj7|sus2|sus4|add9)?|[ADE]m7?|B7)$/.test(symbol))
        covered[capo] += length;
    }
  }
  covered.forEach((duration, i) => {
    if (duration > most) {
      best = i;
      most = duration;
    }
  });
  return { best, covered, total };
}

export function nearestBeat(beats: number[], t: number, duration: number) {
  let best: number | undefined;
  for (const beat of beats)
    if (
      beat >= 0 &&
      beat < duration &&
      (best === undefined || Math.abs(t - beat) < Math.abs(t - best))
    )
      best = beat;
  return best;
}

export type Passage = { start: number; end?: number };
export function loopRange(
  passage: Passage | undefined,
  loop: number | undefined,
  sections: { start: number }[],
  duration: number,
) {
  if (passage?.end !== undefined)
    return { start: passage.start, end: passage.end };
  if (loop !== undefined && sections[loop])
    return {
      start: sections[loop].start,
      end: sections[loop + 1]?.start ?? duration,
    };
}
