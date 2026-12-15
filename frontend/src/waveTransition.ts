import type { Point } from "./formSheet";

export const morphMs = 1300;

export function ease(t: number) {
  const x = Math.max(0, Math.min(1, t));
  return x * x * (3 - 2 * x);
}

// Match nearby dots by height once, then reuse their indices as both waves
// move. Keeping the columns narrow preserves the song's time axis.
function columns(points: Point[]) {
  const bins: number[][] = [];
  points.forEach((p, i) => {
    if (p.color) return; // The signed edges fade in over the moving strands.
    (bins[Math.floor(p.x / 8)] ??= []).push(i);
  });
  for (const bin of bins) bin?.sort((a, b) => points[a].y - points[b].y);
  return bins;
}

export function matchWaves(from: Point[], to: Point[], width: number) {
  const source = columns(from);
  const target = columns(to);
  const pairs = [];
  for (let i = 0; i < Math.max(source.length, target.length); i++) {
    const a = source[i] ?? [];
    const b = target[i] ?? [];
    const n = Math.max(a.length, b.length);
    let previousA, previousB;
    for (let j = 0; j < n; j++) {
      // Give duplicates zero opacity at the sparser end. Every real dot
      // contributes exactly once, even across a silent part of a recording.
      const u = a[Math.floor((j * a.length) / n)];
      const v = b[Math.floor((j * b.length) / n)];
      pairs.push({
        a: u,
        b: v,
        fadeIn: u === previousA,
        fadeOut: v === previousB,
        delay: Math.min(1, (i * 8) / width) * 0.24,
      });
      previousA = u;
      previousB = v;
    }
  }
  return pairs;
}

export function morphWave(
  from: Point[],
  to: Point[],
  pairs: ReturnType<typeof matchWaves>,
  height: number,
  progress: number,
): Point[] {
  if (progress <= 0) return from;
  if (progress >= 1) return to;
  const dots: Point[] = [];
  for (const pair of pairs) {
    const a = from[pair.a];
    const b = to[pair.b];
    const t = ease((progress - pair.delay) / 0.76);
    const alpha =
      (pair.fadeIn ? 0 : a.alpha * (1 - t)) + (pair.fadeOut ? 0 : b.alpha * t);
    if (alpha <= 0) continue;
    dots.push({
      x: (a ?? b).x * (1 - t) + (b ?? a).x * t,
      y: (a?.y ?? height / 2) * (1 - t) + (b?.y ?? height / 2) * t,
      size: (a ?? b).size * (1 - t) + (b ?? a).size * t,
      alpha,
    });
  }
  const edges = ease((progress - 0.58) / 0.42);
  if (edges) {
    for (const p of to)
      if (p.color) dots.push({ ...p, alpha: p.alpha * edges });
  }
  return dots;
}
