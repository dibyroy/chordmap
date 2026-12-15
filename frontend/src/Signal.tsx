import { particleInk } from "./particleInk";
import { useLayoutEffect, useRef } from "react";

import { formSheet, Point } from "./formSheet";
import type { Track, Tracks } from "./score";
import { bands, ribbon } from "./waveField";
import { ease, matchWaves, morphMs, morphWave } from "./waveTransition";
export function Registration() {
  return (
    <div className="register" aria-hidden="true">
      <i />
      <i />
      <i />
      <i />
    </div>
  );
}
const tau = Math.PI * 2;
// A sampled, folded surface. The same point indices persist between frames.
function surface(width: number, height: number, phase: number) {
  const points: Point[] = [];
  const rows = 52,
    columns = Math.ceil(width / 3.1);
  const sweep = phase * 0.23;
  for (let j = 0; j < rows; j++) {
    const z = j / (rows - 1);
    const turn = z * tau;
    const depth = Math.sin(z * 3.14);
    for (let i = 0; i <= columns; i++) {
      const u = (i + z * 0.6) / columns;
      const env = Math.pow(Math.max(0, Math.sin(u * Math.PI)), 0.68);
      const peak = (a: number, w: number) => Math.exp(-(((u - a) / w) ** 2));
      const sway = Math.sin(sweep + turn * 0.48);
      const l = peak(0.29 + 0.055 * Math.cos(turn * 0.69 + sweep * 0.4), 0.102);
      const r = peak(0.69 + 0.065 * Math.sin(turn * 0.8 + sweep * 0.35), 0.105);
      const y =
        0.51 +
        env *
          (0.065 * Math.sin(tau * (u * 3.3 + z * 0.55) + sway) +
            0.17 * (z - 0.5) +
            l *
              (0.38 * Math.sin(turn * 0.83 - 1.86 + 0.43 * Math.sin(sweep)) -
                0.085) +
            r *
              (0.43 * Math.cos(turn * 0.76 + 1.9 + 0.48 * Math.sin(sweep)) -
                0.04) +
            0.054 * Math.sin(u * 34 + turn * 0.55 - sweep));
      const sparkle = 0.5 + 0.5 * Math.sin(129 * j + 127.347 * i);
      const alpha =
        env *
        (0.36 + 0.44 * depth + 0.2 * Math.cos(turn * 2 + u * 10 + sweep)) *
        (0.5 + 0.5 * sparkle);
      points.push({
        x: u * width,
        y: (0.5 + (y - 0.5) * 0.9) * height,
        alpha,
        size: 1.3 + 0.55 * sparkle,
      });
    }
  }
  return points;
}

type Props = {
  running?: boolean;
  reveal?: boolean;
  onComplete?: () => void;
  tracks?: Tracks;
  focus?: Track;
};
export function Signal({
  running = false,
  reveal,
  onComplete,
  tracks,
  focus,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const lastPoints = useRef<Point[]>([]);
  const live = useRef({ tracks, focus });
  const redraw = useRef<(() => void) | undefined>(undefined);
  // Streaming updates should never reset the canvas or its animation clock.
  useLayoutEffect(() => {
    live.current = { tracks, focus };
    redraw.current?.();
  }, [tracks, focus]);
  useLayoutEffect(() => {
    const canvas = ref.current!;
    if (reveal && onComplete)
      return formSheet(
        canvas,
        lastPoints.current,
        onComplete,
        live.current.tracks?.mix,
      );
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let raf = 0,
      last = -100;
    let field: ReturnType<typeof particleInk>;
    let layers: ReturnType<typeof bands> = [];
    let pairs: ReturnType<typeof matchWaves> | undefined;
    let sampled: Tracks | undefined;
    const mounted = performance.now();
    let mixed: number | undefined, separated: number | undefined;
    const draw = (t: number) => {
      const { width: w, height: h } = field;
      const { tracks, focus } = live.current;
      if (sampled !== tracks) {
        // The mix is complete on first receipt. Stem frames only extend
        // the other layers, so keep the same particle destinations.
        if (sampled?.mix?.length !== tracks?.mix?.length) pairs = undefined;
        sampled = tracks;
        const light = document.documentElement.dataset.theme === "light";
        layers = bands(tracks ?? {}, w, light);
        if (layers.length) mixed ??= reduced.matches ? t - morphMs - 650 : t;
        if (layers.length > 1) separated ??= reduced.matches ? t - 650 : t;
      }
      const progress = !layers.length
        ? 0
        : reduced.matches
          ? 1
          : (t - mixed!) / morphMs;
      const stems =
        separated == null
          ? 0
          : reduced.matches
            ? 1
            : ease((t - Math.max(separated, mixed! + morphMs * 0.78)) / 650);
      const time = reduced.matches ? 0 : t / 1000;
      let dots = ribbon(layers, w, h, time, focus, stems);
      if (progress < 1) {
        const wave = surface(w, h, time);
        if (running && !reduced.matches) {
          const beam = 0.5 + 0.42 * Math.sin(t * 0.0012);
          const strength = ease((t - mounted) / 650);
          for (const p of wave) {
            const pulse = Math.exp(-Math.abs(beam - p.x / w) * 24) * strength;
            p.alpha *= 1 - 0.34 * strength + 1.8 * pulse;
            p.y += h * 0.036 * Math.sin((28 * p.x) / w + t * 0.003) * pulse;
            p.size += 0.55 * pulse;
          }
        }
        if (layers.length) {
          pairs ??= matchWaves(wave, dots, w);
          dots = morphWave(wave, dots, pairs, h, progress);
        } else dots = wave;
      } else {
        pairs = undefined;
      }
      lastPoints.current = dots;
      field.draw(dots);
    };
    function frame(t: number) {
      if (t - last >= (running ? 32 : 54)) {
        draw(t);
        last = t;
      }
      raf = requestAnimationFrame(frame);
    }
    let inView = true;
    const start = () => {
      cancelAnimationFrame(raf);
      if (!inView || !canvas.clientWidth || !canvas.clientHeight) return;
      field = particleInk(canvas, ctx);
      layers = [];
      pairs = undefined;
      sampled = undefined;
      draw(performance.now());
      if (!reduced.matches && !document.hidden)
        raf = requestAnimationFrame(frame);
    };
    redraw.current = () => {
      if (reduced.matches && inView && field) draw(performance.now());
    };
    start();
    const visibility = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting !== inView) {
        inView = entry.isIntersecting;
        start();
      }
    });
    visibility.observe(canvas);
    const resize = new ResizeObserver(start);
    resize.observe(canvas);
    const theme = new MutationObserver(start);
    theme.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    reduced.addEventListener("change", start);
    document.addEventListener("visibilitychange", start);
    return () => {
      redraw.current = undefined;
      cancelAnimationFrame(raf);
      visibility.disconnect();
      resize.disconnect();
      theme.disconnect();
      reduced.removeEventListener("change", start);
      document.removeEventListener("visibilitychange", start);
    };
  }, [running, reveal, onComplete]);
  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className="signal"
      data-bins={(tracks?.mix?.length ?? 0) / 2}
      data-stem-bins={(tracks?.bass?.length ?? 0) / 2}
    />
  );
}
