import { useLayoutEffect, useRef, type ReactNode } from "react";
import width from "string-width";
import type { Chord, Cell, Sheet } from "./score";
import { clock } from "./score";
import { progressAt, type Measure, type meterPlan } from "./meter";
import "./playback.css";

type Plan = ReturnType<typeof meterPlan>;

function label(bar: Measure) {
  return bar.leadIn
    ? "Lead-in"
    : bar.pickup
      ? "Pickup"
      : "Bar " + bar.number + (bar.partial ? " · part" : "");
}

export function Counter({
  bar,
  plan,
  now,
}: {
  bar: Measure;
  plan: Plan;
  now: number;
}) {
  const { beat } = progressAt(bar, now);
  const offset = bar.pickup ? plan.units - bar.beats.length : 0;
  return (
    <div
      className="beatCount"
      title={
        label(bar) + " · " + plan.meter + (plan.estimated ? " (assumed)" : "")
      }
    >
      <span>{bar.pickup ? label(bar) : "Bar " + bar.number}</span>
      <div
        className="countTicks"
        aria-label={"Beat " + (beat + 1 + offset) + " of " + plan.units}
      >
        {bar.beats.map((t, i) => (
          <i
            key={t}
            className={plan.accents.includes(i + offset) ? "accentBeat" : ""}
            aria-current={i === beat ? "step" : undefined}
          >
            {i + offset + 1}
          </i>
        ))}
      </div>
    </div>
  );
}

export function Bar({
  cells,
  active,
  plan,
  seek,
  chordButton,
  lyricButton,
  display,
}: {
  cells: Cell[];
  active: boolean;
  plan: Plan;
  seek: (t: number) => void;
  chordButton: (c: Chord) => ReactNode;
  lyricButton: (cell: Cell) => ReactNode;
  display: (symbol: string) => string;
}) {
  const bar = cells[0].measure!;
  const held = cells[0].held && display(cells[0].held.symbol);
  const vocals = cells[0].vocals;
  const offset = bar.pickup ? plan.units - bar.beats.length : 0;
  // Give busy beats space for their words. Shared proportions keep the
  // chord lane, the sung text, the beat buttons and the cursor aligned.
  const weights = bar.beats.map(() => 1);
  const phrases = vocals?.map((parts, i) => {
    if (!parts.length) return null;
    let end = i + 1;
    while (end < vocals.length && !vocals[end].length) end++;
    const text = parts
      .map((p) => p.text)
      .join("")
      .trim();
    const chars = width(text);
    const longest = Math.max(...text.split(/\s+/).map((w) => width(w)));
    weights.fill(
      Math.min(
        3,
        Math.max(
          1,
          Math.max(longest + 2, Math.min(chars + 1, 9)) / (4 * (end - i)),
        ),
      ),
      i,
      end,
    );
    return (
      <div
        className="vocalWords"
        key={i}
        style={{ gridColumn: i + 1 + " / " + (end + 1) }}
      >
        {parts.map((p, k) => (
          <span key={k}>
            {lyricButton(p)}
            {p.text.endsWith(" ") ? " " : null}
          </span>
        ))}
      </div>
    );
  });
  const total = weights.reduce((a, b) => a + b, 0);
  const columns = weights.map((w) => "minmax(0," + w + "fr)").join(" ");
  // Keep chord onsets proportional to the tracked beats. Stagger crowded
  // names vertically instead of shifting them to a later beat.
  const lanes: number[] = [];
  const changes = cells.map(({ chord }, i) => {
    const { beat, fraction } = progressAt(bar, chord?.start ?? bar.start);
    const anchor =
      (weights.slice(0, beat).reduce((a, b) => a + b, 0) +
        weights[beat] * (fraction * weights.length - beat)) /
      total;
    const length = chord ? display(chord.symbol).length : 1;
    const space = Math.min(
      1,
      vocals
        ? Math.max(0.09, length * 0.026 + 0.043)
        : Math.max(0.18, length * 0.065 + 0.06),
    );
    const left = Math.min(anchor, 1 - space);
    let level = lanes.findIndex((end) => end <= left);
    if (level < 0) level = lanes.length;
    lanes[level] = left + space;
    return (
      <div
        className="cell barChange"
        key={i}
        style={{
          // Leave enough room for the actual transposed label even in
          // a narrow pickup or a late beat on a phone.
          left:
            "clamp(0px, " +
            anchor * 100 +
            "%, 100% - " +
            (0.54 * length + 0.68) +
            "em)",
          top: level * 1.55 + "em",
          maxWidth: "100%",
        }}
      >
        {chord ? (
          chordButton(chord)
        ) : (
          <button
            className="sustain"
            title={"Sustain " + (held ?? "") + " · " + clock(bar.start)}
            aria-label={"Jump to bar at " + clock(bar.start)}
            onClick={() => seek(bar.start)}
          >
            {held ? held + " —" : "—"}
          </button>
        )}
      </div>
    );
  });
  return (
    <div
      className={"meterBar anchorGroup" + (active ? " playingBar" : "")}
      data-start={bar.start}
      data-end={bar.end}
      data-count={bar.beats.length}
      data-bar={bar.number}
      aria-label={label(bar)}
    >
      <div className="measureName">{label(bar)}</div>
      <div
        className="measureNotes"
        style={{ height: Math.max(1, lanes.length) * 1.55 + "em" }}
      >
        {changes}
      </div>
      {vocals && (
        <div className="measureLyrics" style={{ gridTemplateColumns: columns }}>
          {phrases}
        </div>
      )}
      <div className="measureBeats" style={{ gridTemplateColumns: columns }}>
        {bar.beats.map((t, i) => (
          <button
            key={t}
            data-time={t}
            title={"Beat " + (offset + i + 1) + " · " + clock(t)}
            aria-label={label(bar) + ", beat " + (offset + i + 1)}
            className={plan.accents.includes(i + offset) ? "accentBeat" : ""}
            onClick={() => seek(t)}
          >
            {offset + i + 1}
          </button>
        ))}
      </div>
    </div>
  );
}

type Anchor = {
  el: HTMLElement;
  from: number;
  until: number;
  points: [number, number][];
};

export function lyricFraction(a: Omit<Anchor, "el">, time: number) {
  let left = a.from,
    start = 0;
  for (const [t, x] of a.points) {
    if (time < t)
      return start + (x - start) * Math.max(0, (time - left) / (t - left));
    left = t;
    start = x;
  }
  return (
    start +
    (1 - start) *
      Math.min(1, Math.max(0, (time - left) / Math.max(0.001, a.until - left)))
  );
}
function textPoint(el: HTMLElement, f: number) {
  // A long word can wrap to multiple visual lines. Follow the actual
  // rendered glyph boxes, including right-to-left text.
  const range = document.createRange();
  range.selectNodeContents(el);
  const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0);
  if (!rects.length) rects.push(el.getBoundingClientRect());
  let x = f * rects.reduce((s, r) => s + r.width, 0);
  let r = rects[0];
  for (const rect of rects) {
    r = rect;
    if (x <= rect.width) break;
    x -= rect.width;
  }
  return {
    x: getComputedStyle(el).direction === "rtl" ? r.right - x : r.left + x,
    top: r.top,
    height: r.height,
  };
}

export function SheetCursor({
  now,
  bar,
  layout,
}: {
  now: number;
  bar: Measure;
  layout: Sheet;
}) {
  const line = useRef<HTMLDivElement>(null);
  const words = useRef<Anchor[]>([]);
  useLayoutEffect(() => {
    const sheet = line.current!.parentElement!;
    words.current = Array.from(
      sheet.querySelectorAll<HTMLElement>(".lyric"),
    ).map((el) => ({
      el,
      from: Number(el.dataset.from),
      until: Number(el.dataset.until),
      points: el.dataset.letters ? JSON.parse(el.dataset.letters) : [],
    }));
  }, [layout]);
  const paint = useRef<() => void>(() => {});
  const lastBeat = useRef<Element | null>(null);
  useLayoutEffect(() => {
    const node = line.current!,
      sheet = node.parentElement!;
    function position() {
      const area = sheet.getBoundingClientRect();
      const draw = (x: number, y: number, h: number) => {
        node.hidden = false;
        node.style.transform =
          "translate3d(" +
          (x - area.left) +
          "px," +
          (y - area.top - 4) +
          "px,0)";
        node.style.height = h + 8 + "px";
      };
      const measure = sheet.querySelector<HTMLElement>(".meterBar.playingBar");
      const progress = progressAt(bar, now);
      const beat =
        measure?.querySelector(".measureBeats")?.children[progress.beat] ??
        null;
      if (lastBeat.current !== beat) {
        lastBeat.current?.classList.remove("beatNow");
        lastBeat.current?.removeAttribute("aria-current");
        beat?.classList.add("beatNow");
        beat?.setAttribute("aria-current", "step");
        lastBeat.current = beat;
      }
      const index = words.current.findLastIndex((w) => w.from <= now);
      const a = words.current[index],
        next = words.current[index + 1];
      const active = sheet.querySelector<HTMLElement>(".chord.active");
      if (
        a &&
        (now <= a.until ||
          (next &&
            next.from - a.until < (measure ? 0.55 : 1.5) &&
            (!measure || measure.contains(a.el))))
      ) {
        const f = lyricFraction(a, now);
        const current = textPoint(a.el, f);
        if (next && now > a.until) {
          const to = textPoint(next.el, 0);
          if (Math.abs(current.top - to.top) < 4)
            current.x +=
              ((to.x - current.x) * (now - a.until)) / (next.from - a.until);
        }
        draw(current.x, current.top, current.height);
      } else if (measure && beat) {
        const rect = measure.getBoundingClientRect();
        const block = beat.getBoundingClientRect();
        const f = progress.fraction * bar.beats.length - progress.beat;
        draw(block.left + f * block.width, rect.top + 5, rect.height - 10);
      } else if (active) {
        const r = active.getBoundingClientRect();
        const start = Number(active.dataset.start),
          end = Number(active.dataset.end);
        draw(
          r.left +
            r.width *
              Math.max(0, Math.min(1, (now - start) / (end - start || 1))),
          r.top,
          r.height,
        );
      } else node.hidden = true;
    }
    paint.current = position;
    position();
  });
  useLayoutEffect(() => {
    const observer = new ResizeObserver(() => paint.current());
    observer.observe(line.current!.parentElement!);
    return () => observer.disconnect();
  }, []);
  return <div ref={line} className="sheetCursor" aria-hidden="true" />;
}
