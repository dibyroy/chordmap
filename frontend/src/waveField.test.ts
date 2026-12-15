import { expect, test } from "vitest";
import { bands, colors, ribbon } from "./waveField";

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
