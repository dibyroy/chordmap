// The browser already laid the sheet out. Rasterize those exact text runs to
// get particle destinations, including wrapping, punctuation and script shaping.
export type Point = {
  x: number;
  y: number;
  alpha: number;
  size: number;
  color?: { hex: string; r: number; g: number; b: number };
};
type Pixel = { x: number; y: number; chord: boolean };
function letters(
  sheet: HTMLElement,
  width: number,
  height: number,
  mix?: number[],
) {
  const mask = document.createElement("canvas");
  mask.width = width;
  mask.height = height;
  const pen = mask.getContext("2d", { willReadFrequently: true });
  if (!pen) return [];
  const bottom =
    document.querySelector("footer")?.getBoundingClientRect().top ?? height;
  // The compact mix can be the only part of the player above the fold.
  const wave = sheet
    .querySelector(".workspace .lane-mix .audioTrace svg")
    ?.getBoundingClientRect();
  if (wave && mix?.length) {
    const scale = (0.46 * wave.height) / Math.max(1, ...mix.map(Math.abs));
    pen.fillStyle = "#f00";
    for (let i = 0; i < mix.length; i += 2) {
      const x = wave.left + (wave.width * (i + 1)) / mix.length;
      const y = wave.top + wave.height / 2;
      pen.fillRect(x, y - mix[i] * scale, 1.3, 1.3);
      pen.fillRect(x, y - mix[i + 1] * scale, 1.3, 1.3);
    }
  }
  for (const el of sheet.querySelectorAll<HTMLElement>(
    ".workspace .chord,.workspace .lyric",
  )) {
    const box = el.getBoundingClientRect();
    if (box.top > bottom) break;
    if (!el.firstChild || box.bottom < 0) continue;
    const style = getComputedStyle(el);
    pen.font = style.fontWeight + " " + style.fontSize + " " + style.fontFamily;
    pen.letterSpacing =
      style.letterSpacing === "normal" ? "0px" : style.letterSpacing;
    pen.fillStyle = el.classList.contains("chord") ? "#f00" : "#0f0";
    const range = document.createRange();
    range.selectNodeContents(el);
    const stats = pen.measureText("Mg");
    const above =
      stats.fontBoundingBoxAscent || parseFloat(style.fontSize) * 0.9;
    for (const rect of range.getClientRects()) {
      if (rect.y >= bottom) continue;
      const text = el.textContent ?? "";
      // The normal case is one unbroken lyric or chord fragment. If a
      // long token wrapped, draw only its graphemes on the current line.
      let run = text;
      if (box.height > parseFloat(style.lineHeight) * 1.5) {
        run = "";
        const chars = new Intl.Segmenter(undefined, {
          granularity: "grapheme",
        });
        for (const { index, segment } of chars.segment(text)) {
          range.setStart(el.firstChild, index);
          range.setEnd(el.firstChild, index + segment.length);
          if (Math.abs(range.getBoundingClientRect().y - rect.y) < 1)
            run += segment;
        }
      }
      pen.fillText(run, rect.left, rect.top + above);
    }
  }
  const data = pen.getImageData(0, 0, width, height).data;
  const pixels: Pixel[] = [];
  for (let y = 0; y < Math.min(height, bottom); y++) {
    for (let x = 0; x < width; x++) {
      const n = 4 * (y * width + x);
      if (data[n + 3] > 90) pixels.push({ x, y, chord: data[n] > data[n + 1] });
    }
  }
  return pixels;
}

const smooth = (v: number) => {
  const n = Math.min(1, Math.max(v, 0));
  return n * n * (3 - 2 * n);
};

export function formSheet(
  canvas: HTMLCanvasElement,
  points: Point[],
  finish: () => void,
  mix?: number[],
) {
  const host = canvas.closest<HTMLElement>(".session");
  const ctx = canvas.getContext("2d");
  if (
    !ctx ||
    !host ||
    !points.length ||
    document.hidden ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    finish();
    return;
  }
  const box = canvas.getBoundingClientRect();
  const width = document.documentElement.clientWidth,
    height = window.innerHeight;
  const pixels = letters(host, width, height, mix);
  if (!pixels.length) {
    finish();
    return;
  }
  // Pair columns of the wave with columns of ink so the fabric folds
  // into the sheet instead of exploding into an unrelated cloud.
  const byX = (a: Pixel | Point, b: Pixel | Point) => a.x - b.x || a.y - b.y;
  points.sort(byX);
  pixels.sort(byX);
  const trajectories = points.map((p, i) => {
    const target = pixels[Math.floor((i * pixels.length) / points.length)];
    const rank = i / points.length;
    return {
      x: box.left + p.x,
      y: box.top + p.y,
      a: p.alpha,
      color: p.color?.hex,
      size: p.size,
      target,
      lag: 0.28 * rank + 0.085 * (p.y / box.height),
      bend:
        Math.sin(7 * rank + (4 * p.y) / box.height) *
        Math.min(height * 0.15, 130),
    };
  });
  const dpr = Math.min(2, devicePixelRatio);
  canvas.style.cssText =
    "position:fixed;inset:0;width:100%;height:100%;z-index:15;pointer-events:none";
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const colors = getComputedStyle(host);
  const accent = colors.getPropertyValue("--accentText"),
    ink = colors.getPropertyValue("--ink");
  const began = performance.now();
  let frame = 0;
  function animate(t: number) {
    const elapsed = (t - began) / 1850;
    if (elapsed >= 1) {
      finish();
      return;
    }
    ctx!.clearRect(0, 0, width, height);
    for (const p of trajectories) {
      const u = smooth((elapsed - p.lag) / 0.5);
      const arc = 4 * u * (1 - u);
      const x = p.x + (p.target.x - p.x) * u;
      const y = p.y + (p.target.y - p.y) * u + arc * p.bend;
      ctx!.fillStyle =
        u < 0.68 ? (p.color ?? accent) : p.target.chord ? accent : ink;
      ctx!.globalAlpha = Math.min(1, (1 - u) * p.a + 0.88 * u * u + 0.05 * arc);
      const size = p.size + (1 - p.size) * u;
      ctx!.fillRect(x, y, size, size);
    }
    host!.style.setProperty(
      "--chrome",
      String(smooth((elapsed - 0.25) / 0.48)),
    );
    const blend = smooth((elapsed - 0.82) / 0.18);
    host!.style.setProperty("--text", String(blend));
    canvas.style.opacity = String(1 - blend);
    frame = requestAnimationFrame(animate);
  }
  animate(began);
  const controller = new AbortController();
  for (const event of [
    "resize",
    "pointerdown",
    "keydown",
    "wheel",
    "visibilitychange",
  ]) {
    window.addEventListener(event, finish, {
      passive: true,
      signal: controller.signal,
    });
  }
  return () => {
    cancelAnimationFrame(frame);
    controller.abort();
    canvas.removeAttribute("style");
    host.style.removeProperty("--chrome");
    host.style.removeProperty("--text");
  };
}
