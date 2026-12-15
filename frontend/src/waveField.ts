import type { Point } from "./formSheet";
import type { Track, Tracks } from "./score";

export const colors = {
  dark: {
    mix: "#7fedcf",
    vocals: "#ff8fbf",
    bass: "#b19aff",
    drums: "#ffc273",
    other: "#69bfff",
  },
  light: {
    mix: "#07644d",
    vocals: "#b62367",
    bass: "#6736b3",
    drums: "#aa5300",
    other: "#1269ac",
  },
};

const layers: Track[] = ["mix", "other", "bass", "drums", "vocals"];

// Sample all five envelopes on the mix clock. Each stem may be a prefix.
// Keep the individual peaks and a local mean for the folded strands.
export function bands(tracks: Tracks, width: number, light: boolean) {
  const bins = (tracks.mix?.length ?? 0) / 2;
  if (!bins) return [];
  const palette = light ? colors.light : colors.dark;
  return layers.flatMap((name, index) => {
    const values = tracks[name];
    if (!values?.length) return [];
    const hex = palette[name];
    const color = {
      hex,
      r: parseInt(hex.slice(1, 3), 16),
      g: parseInt(hex.slice(3, 5), 16),
      b: parseInt(hex.slice(5), 16),
    };
    const scale = 1 / Math.max(1, ...values.map(Math.abs));
    const columns = Math.min(bins, Math.ceil(width / (index ? 2.3 : 1.65)));
    const samples = [];
    for (let i = 0; i < columns; i++) {
      const start = Math.floor((i * bins) / columns);
      const end = Math.min(
        Math.floor(((i + 1) * bins) / columns),
        values.length / 2,
      );
      if (end <= start) break;
      let hi = 0,
        lo = 0;
      for (let j = start; j < end; j++) {
        hi = Math.max(hi, values[j * 2 + 1] * scale);
        lo = Math.min(lo, values[j * 2] * scale);
      }
      if (hi === lo) continue;
      let sum = 0;
      const a = Math.max(0, start - 8),
        b = Math.min(end + 8, values.length / 2);
      for (let j = a; j < b; j++) sum += values[2 * j + 1] - values[2 * j];
      samples.push({
        x: (start + end) / (2 * bins),
        hi,
        lo,
        mean: (sum * scale) / (2 * (b - a)),
      });
    }
    return [{ name, index, color, samples }];
  });
}

export function ribbon(
  layers: ReturnType<typeof bands>,
  width: number,
  height: number,
  seconds: number,
  focus?: Track,
  stems = 1,
) {
  const dots: Point[] = [];
  for (const { name, index, color, samples } of layers) {
    const mix = name === "mix";
    const solo = name === focus;
    if (!mix && !stems) continue;
    const opacity =
      (focus
        ? solo
          ? 1
          : 0.085
        : mix && layers.length > 1
          ? 1 - 0.46 * stems
          : 1) * (mix ? 1 : stems);
    const rows = mix ? 27 : 9;
    const time = seconds * (0.79 + index * 0.07);
    // Traverse the recorded peaks from bottom to top. Only the density
    // inside the envelope moves. The x coordinate always means song time.
    for (const { x, hi, lo, mean } of samples) {
      const sweep = time - x * 8.5 + index * 1.57;
      const bend = Math.sin(x * 17 - time * 0.65 + index * 1.8);
      const arc = Math.sin(sweep + 0.7 * bend);
      const peak = Math.min(1, mean + 0.15);
      for (let j = 0; j < rows; j++) {
        const z = j / (rows - 1);
        const shimmer = Math.sin(x * 157 + j * 59 + time * 2);
        const weave = Math.sin(sweep + z * 3.7 + bend);
        const shape = mix
          ? (2 * z - 1) * 0.62 + 0.36 * weave
          : arc * 0.63 + (z - 0.5) * (0.28 + 0.34 * bend) + 0.12 * weave;
        const limit = shape > 0 ? hi : -lo;
        const amplitude = Math.min(limit, 0.22 * limit + 0.9 * mean);
        const y = Math.max(-1, Math.min(1, shape)) * amplitude;
        const spark = (shimmer + 1) / 2;
        dots.push({
          x: x * width,
          y: height * (0.5 - 0.47 * y),
          size: (mix ? 1.13 : 1.32) + 0.58 * spark,
          alpha:
            opacity *
            (0.32 + peak * 0.68) *
            (0.5 + 0.4 * spark) *
            (mix ? 0.82 : 1),
          color: mix ? undefined : color,
        });
      }
      // Keep even a single isolated transient visible at its signed extent.
      for (const edge of [lo, hi]) {
        dots.push({
          x: x * width,
          y: height * (0.5 - 0.46 * edge),
          size: mix ? 1.25 : 1.45,
          alpha: opacity * (mix ? 0.85 : 0.54),
          color,
        });
      }
    }
  }
  return dots;
}
