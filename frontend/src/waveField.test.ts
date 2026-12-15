import { expect, test } from "vitest";
import { bands, colors, ribbon } from "./waveField";
import { matchWaves, morphWave } from "./waveTransition";

test("upload keeps moving particles local and lands on the exact audio peaks", () => {
  const source = [10, 30, 50].map((y) => ({ x: 2, y, size: 1, alpha: 1 }));
  const target = [{ x: 5, y: 80, size: 2, alpha: 1 }];
  const pairs = matchWaves(source, target, 100);
  const frame = (t: number) => morphWave(source, target, pairs, 100, t);
  expect(frame(0)).toBe(source);
  expect(frame(1)).toBe(target);
  const halfway = frame(0.38);
  expect(halfway.map((p) => p.y)).toEqual([45, 55, 65]);
  expect(halfway.map((p) => p.alpha)).toEqual([1, 0.5, 0.5]);
  target[0].y = 90;
  expect(frame(0.38)[0].y).toBe(50);
  expect(frame(0.99)).toEqual(target);
});

test("silent columns fade away while new peaks grow without a flash", () => {
  const from = [{ x: 4, y: 10, alpha: 1, size: 2 }];
  const to = [{ x: 80, y: 70, alpha: 1, size: 2 }];
  const pairs = matchWaves(from, to, 100);
  const frame = (t: number) => morphWave(from, to, pairs, 100, t);
  expect(frame(0.01)).toHaveLength(1);
  expect(frame(0.5).map((p) => p.x)).toEqual([4, 80]);
  expect(frame(0.5).every((p) => p.alpha > 0 && p.alpha < 1)).toBe(true);
  expect(frame(0.99)).toEqual(to);
});

test("receiving stems leaves the mix intact until the stems fade in", () => {
  const mix = [-6, 4, -2, 1];
  const solo = ribbon(bands({ mix }, 100, false), 100, 100, 0);
  const layers = bands({ mix, bass: mix }, 100, false);
  const fade = (t: number) => ribbon(layers, 100, 100, 0, undefined, t);
  expect(fade(0)).toEqual(solo);
  expect(fade(0.5)[0].alpha).toBeCloseTo(
    (solo[0].alpha + fade(1)[0].alpha) / 2,
  );
  expect(fade(0.5).at(-1)!.alpha).toBeCloseTo(fade(1).at(-1)!.alpha / 2);
});

test("the stem ends at the processed bin and silence stays empty", () => {
  const layers = bands(
    { mix: [-6, 2, 0, 0, -2, 3, -3, 1], drums: [-2, 4, 0, 0] },
    100,
    false,
  );
  expect(layers[0].samples.map((s) => s.x)).toEqual([0.125, 0.625, 0.875]);
  expect(layers[1].samples).toHaveLength(1);
  const drum = layers[1].samples[0];
  expect(drum).toMatchObject({ x: 0.125, lo: -0.5, hi: 1 });
  const dots = ribbon(layers, 100, 100, 1).filter(
    (p) => p.color?.hex === colors.dark.drums,
  );
  expect(dots.length).toBeGreaterThan(0);
  expect(dots.every((p) => p.x === 12.5 && p.y >= 3 && p.y <= 73.5)).toBe(true);
  expect(ribbon(bands({ mix: [0, 0] }, 100, false), 100, 100, 2)).toEqual([]);
});
test("the moving strands keep their sample times across animation, focus and theme", () => {
  const values = [-1, 1, -1, 1, -1, 1, -1, 1];
  const layers = bands({ mix: values, bass: values }, 100, true);
  const first = ribbon(layers, 100, 100, 0);
  const next = ribbon(layers, 100, 100, 3, "bass");
  expect(next.map((p) => p.x)).toEqual(first.map((p) => p.x));
  expect(next.map((p) => p.y)).not.toEqual(first.map((p) => p.y));
  expect(next[0].alpha).toBeLessThan(first[0].alpha);
  expect(next.at(-1)?.color?.hex).toEqual(colors.light.bass);
});
test("compact screens preserve isolated transients and incomplete stem bins", () => {
  const mix = Array(2048).fill(0);
  mix[1] = 6;
  mix[2046] = -9;
  const [song, vocal] = bands({ mix, vocals: mix.slice(0, 2) }, 320, false);
  expect(song.samples).toHaveLength(2);
  expect(song.samples[1].lo).toBe(-1);
  expect(song.samples[0].hi).toBeCloseTo(2 / 3);
  expect(vocal.samples[0].x).toBe(1 / 2048);
});
