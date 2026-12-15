// Batch the whole field into a single bitmap. Issuing one composited
// gradient draw per dot can otherwise compete with CPU audio inference.
import type { Point } from "./formSheet";

export function particleInk(
  canvas: HTMLCanvasElement,
  ctx: CanvasRenderingContext2D,
) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const dpr = Math.min(2, window.devicePixelRatio);
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const dark = document.documentElement.dataset.theme !== "light";
  const gradient = ctx.createLinearGradient(0, 0, canvas.width, 0);
  const shades = dark
    ? ["#5c96b8", "#85e4dc", "#c3fff2", "#76f4c6", "#5191a5"]
    : ["#266894", "#0c726c", "#086651", "#137b74", "#265e84"];
  shades.forEach((color, i) => gradient.addColorStop(i / 4, color));
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, canvas.width, 1);
  const ramp = ctx.getImageData(0, 0, canvas.width, 1).data;
  const image = ctx.createImageData(canvas.width, canvas.height);
  const buffer = image.data;

  function draw(dots: Point[]) {
    buffer.fill(0);
    // Fractional pixel coverage keeps slow-moving dots smooth on 1x screens.
    for (const p of dots) {
      const left = p.x * dpr,
        top = p.y * dpr,
        right = left + p.size * dpr,
        bottom = top + p.size * dpr;
      const col = 4 * Math.floor(left);
      const red = p.color?.r ?? ramp[col],
        green = p.color?.g ?? ramp[col + 1],
        blue = p.color?.b ?? ramp[col + 2];
      const alpha = Math.min(1, p.alpha);
      for (
        let y = Math.max(0, Math.floor(top));
        y < bottom && y < image.height;
        y++
      ) {
        const dy = Math.min(bottom - y, 1, y + 1 - top);
        for (let x = Math.floor(left); x < right && x < image.width; x++) {
          const i = 4 * (y * image.width + x);
          const amount = dy * Math.min(right - x, 1, x + 1 - left) * alpha;
          const opacity = buffer[i + 3] / 255;
          const sum = opacity + amount;
          if (dark && sum > 1) {
            buffer[i] = buffer[i] * opacity + red * amount;
            buffer[i + 1] = buffer[i + 1] * opacity + green * amount;
            buffer[i + 2] = buffer[i + 2] * opacity + blue * amount;
          } else {
            buffer[i] = red;
            buffer[i + 1] = green;
            buffer[i + 2] = blue;
          }
          buffer[i + 3] = 255 * (dark ? sum : opacity + (1 - opacity) * amount);
        }
      }
    }
    ctx.putImageData(image, 0, 0);
  }
  return { width, height, draw };
}
