import { particleInk } from "./particleInk";
import { useLayoutEffect, useRef } from "react";

import { formSheet, Point } from "./formSheet";
import type { Track, Tracks } from "./score";
import { bands, ribbon } from "./waveField";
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
function surface(
  width: number,
  height: number,
  phase: number,
  running: boolean,
) {
  const points: Point[] = [];
  const rows = running ? 66 : 52,
    columns = Math.ceil(width / 3.1);
  const sweep = phase * (running ? 0.66 : 0.23);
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
  useLayoutEffect(() => {
    const canvas = ref.current!;
    if (reveal && onComplete)
      return formSheet(canvas, lastPoints.current, onComplete, tracks?.mix);
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let raf = 0,
      last = -100;
    let field: ReturnType<typeof particleInk>;
    let layers: ReturnType<typeof bands>;
    const draw = (t: number) => {
      const { width: w, height: h } = field;
      const dots = layers.length
        ? ribbon(layers, w, h, t / 1000, focus)
        : surface(w, h, t / 1000, running);
      lastPoints.current = dots;
      const beam = 0.5 + 0.42 * Math.sin(t * 0.0012);
      if (running && !layers.length) {
        for (const p of dots) {
          const distance = Math.abs(beam - p.x / w);
          const pulse = Math.exp(-distance * 24);
          p.alpha *= 0.66 + 1.8 * pulse;
          p.y += h * 0.036 * Math.sin((28 * p.x) / w + t * 0.003) * pulse;
          p.size += 0.55 * pulse;
        }
      }
      field.draw(dots);
    };
    function frame(t: number) {
      if (t - last > (running ? 33 : 54)) {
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
      layers = bands(
        tracks ?? {},
        field.width,
        document.documentElement.dataset.theme === "light",
      );
      draw(reduced.matches ? 0 : performance.now());
      if (!reduced.matches && !document.hidden)
        raf = requestAnimationFrame(frame);
    };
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
      cancelAnimationFrame(raf);
      visibility.disconnect();
      resize.disconnect();
      theme.disconnect();
      reduced.removeEventListener("change", start);
      document.removeEventListener("visibilitychange", start);
    };
  }, [running, reveal, onComplete, tracks, focus]);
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
