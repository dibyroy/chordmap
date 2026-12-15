import type { Analysis, Chord } from "./score";

export const meters = [
  "2/4",
  "3/4",
  "4/4",
  "5/4",
  "7/4",
  "3/8",
  "5/8",
  "6/8",
  "7/8",
  "9/8",
  "12/8",
  "2/2",
];
export type Measure = {
  number: number;
  start: number;
  end: number;
  beats: number[];
  pickup: boolean;
  leadIn: boolean;
  partial: boolean;
};

function median(xs: number[]) {
  const sorted = xs.slice().sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

// The tracker can mark either dotted pulses or individual eighths. Use
// successive downbeats to distinguish these clocks whenever possible.
export function meterPlan(
  a: Analysis,
  override = "",
  anchor?: number,
  subdivision = 0,
  sectionAnchors: Record<number, number> = {},
) {
  const stamps = a.beats.filter(
    (t, i, arr) =>
      Number.isFinite(t) && t >= 0 && t < a.duration && (!i || t > arr[i - 1]),
  );
  const deltas = stamps.slice(1).map((t, i) => t - stamps[i]);
  const period = Math.max(0.1, median(deltas) || 60 / (a.tempo || 100));
  let marked = a.downbeats.filter((t) => t >= 0 && t < a.duration);
  const count = median(
    marked.slice(1).map((t, i) => Math.round((t - marked[i]) / period)),
  );
  const inferred =
    count >= 2 && count <= 12 ? count + (count > 5 ? "/8" : "/4") : "";
  const known = meters.includes(a.meter ?? "") ? a.meter : inferred;
  const meter = meters.includes(override) ? override : known || "4/4";
  const [units, denominator] = meter.split("/").map(Number);
  // In automatic meter, changing beat one in a medley is local. Preserve
  // the detector's bar starts in every other tempo section, including a
  // new downbeat after a partial bar.
  const changes = a.tempoMap;
  if (
    !override &&
    anchor == null &&
    changes &&
    changes.length > 1 &&
    Object.keys(sectionAnchors).length
  ) {
    const original = marked.length
      ? marked
      : stamps.filter((_, i) => i % units === 0);
    marked = changes.flatMap(({ start }, index) => {
      const end = changes[index + 1]?.start ?? a.duration;
      const inside = (t: number) => t >= start && t < end;
      const correction = sectionAnchors[start];
      if (!inside(correction)) return original.filter(inside);
      const local = stamps.filter(inside);
      const nearest = local.reduce(
        (best, t, i) =>
          Math.abs(t - correction) < Math.abs(local[best] - correction)
            ? i
            : best,
        0,
      );
      return local.filter((_, i) => (i - nearest) % units === 0);
    });
  }
  const compound = denominator === 8 && units >= 6 && units % 3 === 0;
  const dotted = count === units / 3 || (!count && (a.tempo ?? 100) < 120);
  const pulse =
    compound && (subdivision === 3 || (!subdivision && dotted)) ? 3 : 1;
  const accents = compound
    ? [0, 3, 6, 9]
    : meter === "7/8"
      ? [0, 2, 4]
      : meter === "5/8"
        ? [0, 3]
        : [0];

  // Follow tracked beats, including rubato. Continue the clock across
  // leading/trailing silence instead of making a single oversized bar.
  const times = stamps.length ? stamps : [marked[0] ?? 0];
  const start = times[0];
  const initial = median(deltas.slice(0, 8)) || period;
  const leading = Math.floor((start + 0.001) / initial);
  const beats = Array.from({ length: leading }, (_, i) =>
    Math.max(0, start - (leading - i) * initial),
  );
  beats.push(...times);
  const tail = median(deltas.slice(-8)) || period;
  while (beats.at(-1)! < a.duration - 0.001)
    beats.push(beats.at(-1)! + Math.max(0.1, tail));
  if (beats.length === 1) beats.push(a.duration);
  const first = anchor ?? marked[0] ?? start;
  const origin = beats.reduce(
    (best, t, i) =>
      Math.abs(t - first) < Math.abs(beats[best] - first) ? i : best,
    0,
  );
  const ticks: number[] = [];
  for (let i = 0; i < beats.length - 1; i++) {
    for (let j = 0; j < pulse; j++) {
      const t = beats[i] + ((beats[i + 1] - beats[i]) * j) / pulse;
      // Do not extrapolate a one-frame bar at the very end of a file.
      if (t < a.duration - Math.min(0.047, (period * 0.15) / pulse))
        ticks.push(t);
    }
  }
  if (!ticks.length) ticks.push(0);
  const offset = (origin * pulse) % units;
  // A detected first bar can follow several silent measures. A manual
  // correction later in the song sets the phase, not a new song start.
  const firstBar = anchor == null && marked.length ? origin * pulse : offset;
  // An edit can leave a short measure before the next song's beat one.
  // Only split at detected downbeats, never at arbitrary lyric sections.
  const starts = new Set(!override && anchor == null ? marked : []);
  const measures: Measure[] = [];
  let number = 0;
  for (let i = 0; i < ticks.length;) {
    const pickup = i < firstBar;
    let next = i + (i === 0 && offset ? offset : units);
    for (let j = i + 1; j < next && j < ticks.length; j++) {
      if (starts.has(ticks[j])) {
        next = j;
        break;
      }
    }
    const end = ticks[next] ?? a.duration;
    const points = ticks.slice(i, next);
    measures.push({
      number: pickup ? 0 : ++number,
      start: i === 0 ? 0 : ticks[i],
      end,
      beats: points,
      pickup,
      leadIn: pickup && next - i === units,
      partial:
        pickup ||
        points.length < units ||
        (next >= ticks.length && end - points.at(-1)! < (0.65 * tail) / pulse),
    });
    i = next;
  }
  return {
    measures,
    meter,
    units,
    accents,
    pulse,
    compound,
    estimated: !known && !override,
    tracked: stamps.length > 1,
  };
}

export function progressAt(bar: Measure, now: number) {
  const i = Math.max(
    0,
    bar.beats.findLastIndex((t) => t <= now),
  );
  const to = bar.beats[i + 1] ?? bar.end;
  const frac = Math.max(
    0,
    Math.min(1, (now - bar.beats[i]) / (to - bar.beats[i] || 1)),
  );
  return { beat: i, fraction: (i + frac) / bar.beats.length };
}

// The window scales with local tempo, including compound subdivisions.
// A small anticipation is more common than an equally late attack.
export function beatAnchor(ticks: number[], time: number) {
  let lo = 0,
    hi = ticks.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (ticks[mid] < time) lo = mid + 1;
    else hi = mid;
  }
  const next = ticks[lo],
    prev = ticks[lo - 1];
  if (next === time || prev == null) return time;
  const interval = next == null ? prev - (ticks[lo - 2] ?? prev) : next - prev;
  if (next != null && next - time <= Math.min(0.11, interval * 0.15))
    return next;
  if (time - prev <= Math.min(0.06, interval * 0.08)) return prev;
  return time;
}

// Only the practice timeline is quantized. Keep contiguous events joined,
// preserve gaps and never coalesce two attacks around the same beat.
export function alignChords(chords: Chord[], ticks: number[]) {
  const starts = chords.map((chord, i) => {
    const { start, end } = chord;
    const prev = chords[i - 1],
      next = chords[i + 1];
    if (start === 0 || chord.symbol === "N.C." || end - start < 0.12)
      return start;
    const at = beatAnchor(ticks, start);
    if (
      at === start ||
      at >= end ||
      (next && at >= next.start) ||
      (prev && at <= prev.start)
    )
      return start;
    if (at < start && prev && prev.end !== start && at < prev.end) return start;
    if (at > start && next && beatAnchor(ticks, next.start) === at)
      return start;
    if (at < start && prev && beatAnchor(ticks, prev.start) === at)
      return start;
    return at;
  });
  return chords.map((c, i) => {
    const end = c.end === chords[i + 1]?.start ? starts[i + 1] : c.end;
    return c.start === starts[i] && c.end === end
      ? c
      : { ...c, start: starts[i], end };
  });
}
