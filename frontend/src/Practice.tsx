import { useEffect, useMemo, useRef, useState } from "react";
import {
  Play,
  Pause,
  SkipBack,
  Repeat2,
  Undo2,
  Redo2,
  Download,
  Minus,
  Plus,
  RotateCcw,
  ScanEye,
  Pencil,
  Check,
  ChevronDown,
  ChevronsDown,
  Type,
  Music2,
  TriangleAlert,
  Timer,
} from "lucide-react";
import { api } from "./main";
import { languageName } from "./Languages";
import {
  Song,
  Analysis,
  shape,
  layout,
  displayCells,
  clock,
  exportText,
  Word,
  Chord,
  Row,
} from "./score";
import { Album } from "./Art";
import { Editor, Diagram, Selection } from "./Editor";

type Props = {
  song: Song;
  original: Analysis;
  more: React.ReactNode;
  report: (msg: string) => void;
};
export function Practice({ song, original, more, report }: Props) {
  const [a, set] = useState(original),
    [past, back] = useState<Analysis[]>([]),
    [next, forward] = useState<Analysis[]>([]),
    [saving, wait] = useState(false);
  const [shift, transpose] = useState(0),
    [capo, fret] = useState(0),
    [simple, simplify] = useState(false),
    [size, font] = useState(() =>
      matchMedia("(max-width: 590px)").matches ? 17 : 19,
    );
  const [review, inspect] = useState(false),
    [edit, mode] = useState(false),
    [selection, select] = useState<Selection>(),
    [diagram, show] = useState<string>(),
    [exports, menu] = useState(false);
  const [now, tick] = useState(0),
    [playing, play] = useState(false),
    [auto, follow] = useState(true),
    [loop, repeat] = useState<number>();
  const media = useRef<HTMLAudioElement>(null),
    stop = useRef<number>(Infinity),
    sheet = useMemo(() => layout(a), [a]);
  const view = { shift, capo, simple },
    display = (s: string) => shape(s, view);
  const wave = useMemo(
    () =>
      a.waveform
        .map(
          (peak, i) =>
            "M" + i * 2 + " " + (50 - peak * 46) + "v" + Math.max(3, peak * 92),
        )
        .join(" "),
    [a.waveform],
  );
  const current = a.chords.find((c) => c.start <= now && now < c.end),
    word = a.words.find((w) => w.start <= now && now < w.end);
  const activeSection = a.sections.findLastIndex((s) => s.start <= now);
  const base = "/" + song.id;
  function seek(t: number) {
    const player = media.current!;
    stop.current = Infinity;
    tick((player.currentTime = Math.max(0, Math.min(t, a.duration))));
    if (
      loop !== undefined &&
      (t < a.sections[loop].start ||
        t >= (a.sections[loop + 1]?.start ?? a.duration))
    )
      repeat(undefined);
  }
  function listen(t: number) {
    seek(t - 0.6);
    stop.current = t + 2;
    void media.current!.play();
  }
  function toggle() {
    const p = media.current!;
    if (p.paused) {
      stop.current = Infinity;
      void p.play();
    } else p.pause();
  }
  useEffect(() => {
    const p = media.current!;
    let frame = 0;
    function update() {
      if (p.currentTime >= stop.current) {
        p.pause();
        stop.current = Infinity;
      }
      if (
        loop !== undefined &&
        p.currentTime >= (a.sections[loop + 1]?.start ?? a.duration) - 0.015
      )
        p.currentTime = a.sections[loop].start;
      tick(p.currentTime);
      frame = requestAnimationFrame(update);
    }
    if (playing) update();
    return () => cancelAnimationFrame(frame);
  }, [playing, loop, a]);
  useEffect(() => {
    if (!auto || !playing || selection) return;
    const node =
      document.querySelector(".lyric.active") ||
      document.querySelector(".chord.active");
    if (!node) return;
    const r = node.getBoundingClientRect();
    if (r.top < 98 || r.bottom > innerHeight - 155)
      node.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [current, word, auto, playing, selection]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        select(undefined);
        show(undefined);
        menu(false);
      }
      if (e.code === "Space" && e.target === document.body) {
        e.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  async function save(b: Analysis, op = "save") {
    if (saving) return;
    wait(true);
    try {
      const { version, chords, words, sections } = b;
      const result = await api(
        base,
        "PATCH",
        op === "restore"
          ? { restore: true }
          : { score: { version, chords, words, sections } },
      );
      set(result.analysis);
      back(op === "undo" ? past.slice(0, -1) : [...past.slice(-49), a]);
      forward(
        op === "undo" ? [...next, a] : op === "redo" ? next.slice(0, -1) : [],
      );
      select(undefined);
      show(undefined);
    } catch (e) {
      report((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function download(fmt: string) {
    menu(false);
    if (fmt === "pdf") {
      setTimeout(() => window.print(), 50);
      return;
    }
    const file = new Blob(
      [exportText(a, song.title, song.artist || "", view, fmt)],
      { type: "text/plain;charset=utf-8" },
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = song.title + "." + fmt;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  const weak = (w: Word) =>
    w.alignment === "estimated" || (w.confidence ?? 1) < 0.6;
  function choose(s: Selection) {
    seek((s.chord || s.word || s.section)?.start ?? s.at ?? 0);
    if (edit) select(s);
    else show(s.chord?.root ? s.chord.symbol : undefined);
  }
  function cycle(i: number) {
    if (loop === i) {
      repeat(undefined);
      return;
    }
    seek(a.sections[i].start);
    repeat(i);
    void media.current!.play();
  }
  const chordButton = (
    c: Chord,
    estimated = false,
    forced = false,
    leadMs?: number,
  ) => (
    <button
      className={
        "chord" +
        (c === current ? " active" : "") +
        (review && c.review ? " weak" : "")
      }
      data-start={c.start}
      title={
        clock(c.start) +
        (leadMs != null
          ? ` · ${leadMs} ms before word`
          : estimated
            ? " · estimated position"
            : forced
              ? " · CTC letter alignment"
              : "") +
        (c.review ? " · check chord" : "")
      }
      onClick={() => choose({ chord: c })}
    >
      {display(c.symbol)}
    </button>
  );
  function renderRow(row: Row, i: number) {
    // Keep split syllables and any immediately preceding pickups together
    // until the whole group is wider than the viewport.
    const groups: Row["cells"][] = [];
    for (const cell of displayCells(row)) {
      const previous = groups.at(-1)?.at(-1);
      if (
        !previous ||
        (row.instrumental
          ? cell.bar
          : previous.word && previous.word !== cell.word)
      )
        groups.push([]);
      groups.at(-1)!.push(cell);
    }
    return (
      <div
        key={i}
        className={"row " + (row.instrumental ? "instrumental" : "")}
      >
        {groups.map((cells, g) => (
          <div className="anchorGroup" key={g}>
            {cells.map(
              (
                { chord, word: w, text, bar, estimated, forced, leadMs, span },
                k,
              ) => (
                <div
                  key={k}
                  className={"cell" + (bar ? " bar" : "")}
                  style={span ? { minWidth: span * 1.7 + "em" } : {}}
                >
                  {chord && chordButton(chord, estimated, forced, leadMs)}
                  {w && text ? (
                    <button
                      className={
                        "lyric" +
                        (w === word ? " active" : "") +
                        (review && weak(w) ? " weak" : "")
                      }
                      lang={a.language || undefined}
                      dir="auto"
                      data-start={w.start}
                      onClick={() => choose({ word: w, row })}
                    >
                      {text}
                    </button>
                  ) : (
                    text
                  )}
                </div>
              ),
            )}
          </div>
        ))}
      </div>
    );
  }
  const speed = useRef<HTMLSelectElement>(null);
  return (
    <main className="wrap workspace">
      <div className="printmeta">
        Transpose {shift} · Capo {capo} · Shapes {display(a.key || "—")}
      </div>
      <div className="songhead">
        <Album song={song} />
        <div>
          <h1>{song.title}</h1>
          <div className="meta">
            {song.artist && <strong>{song.artist}</strong>}
            <span>
              <Music2 />
              <span className="keyLabel">Recording in</span> {a.key || "—"}
            </span>
            <span>
              <Timer />
              {a.tempo ? Math.round(a.tempo) + " BPM" : "Tempo unknown"}
            </span>
            {a.meter && <span>{a.meter}</span>}
            {a.language && a.words.length > 0 && (
              <span title="Lyric language · Change in Reanalyze">
                {languageName(a.language)}
              </span>
            )}
          </div>
        </div>
        <div className="grow" />
        <div className="relative">
          <button
            className="outline export"
            aria-label="Export"
            aria-expanded={exports}
            onClick={() => menu(!exports)}
          >
            <Download />
            <span>Export</span>
            <ChevronDown />
          </button>
          {exports && (
            <div className="menu">
              {Object.entries({
                txt: "Plain text",
                cho: "ChordPro",
                pdf: "Print / PDF",
                json: "JSON",
                lrc: "Enhanced LRC",
              }).map(([fmt, name]) => (
                <button key={fmt} onClick={() => download(fmt)}>
                  {name}
                </button>
              ))}
            </div>
          )}
        </div>
        {more}
      </div>
      <div className="toolbar">
        <div className="step">
          Transpose
          <button
            aria-label="Transpose down"
            disabled={shift <= -12}
            onClick={() => transpose(shift - 1)}
          >
            <Minus />
          </button>
          <b>
            {shift > 0 ? "+" : ""}
            {shift}
          </b>
          <button
            aria-label="Transpose up"
            disabled={shift >= 12}
            onClick={() => transpose(shift + 1)}
          >
            <Plus />
          </button>
        </div>
        <label>
          Capo
          <select value={capo} onChange={(e) => fret(+e.target.value)}>
            {Array.from({ length: 13 }, (_, n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <span className="shapes">
          Shapes <b>{display(a.key || "—")}</b>
        </span>
        <button aria-pressed={simple} onClick={() => simplify(!simple)}>
          Simplify
        </button>
        <div className="grow" />
        <label title="Text size">
          <Type />
          <select
            aria-label="Font size"
            value={size}
            onChange={(e) => font(+e.target.value)}
          >
            {[15, 17, 19, 21, 23, 26, 30].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <button
          className={a.warnings.length ? "warning" : undefined}
          title={a.warnings.length ? "See analysis warnings" : undefined}
          aria-pressed={review}
          onClick={() => inspect(!review)}
        >
          <ScanEye /> Review
        </button>
        <button
          aria-pressed={edit}
          onClick={() => {
            mode(!edit);
            select(undefined);
            show(undefined);
          }}
        >
          {edit ? <Check /> : <Pencil />}
          {edit ? "Done" : "Edit"}
        </button>
      </div>
      {edit && (
        <div className="editbar">
          <button className="outline" onClick={() => select({ at: now })}>
            <Plus />
            Add chord
          </button>
          <button
            className="outline"
            onClick={() => select({ at: now, insert: true })}
          >
            <Plus />
            Add lyrics
          </button>
          <button
            aria-label="Undo"
            disabled={!past.length || saving}
            onClick={() => save(past.at(-1)!, "undo")}
          >
            <Undo2 />
          </button>
          <button
            aria-label="Redo"
            disabled={!next.length || saving}
            onClick={() => save(next.at(-1)!, "redo")}
          >
            <Redo2 />
          </button>
          <button
            disabled={saving}
            onClick={() => {
              if (confirm("Restore the machine transcription?"))
                save(a, "restore");
            }}
          >
            <RotateCcw />
            Restore
          </button>
          <small>
            {saving
              ? "Saving…"
              : "Select a word, chord or section to edit. Changes save locally."}
          </small>
        </div>
      )}
      {review && (
        <p className="notice">
          Dotted underlines mark possible errors. Mid-word positions use aligned
          letters where available and estimated spacing elsewhere. Use Edit to
          inspect timing.
        </p>
      )}
      {(review || a.warnings.some((msg) => /failed|disabled/i.test(msg))) &&
        a.warnings.map((msg, i) => (
          <p key={i} className="notice">
            <TriangleAlert />
            {msg}
          </p>
        ))}
      <div className="reading">
        <div className="sheet" style={{ fontSize: size }}>
          {sheet.map(({ section, rows }, i) => (
            <section key={i}>
              <div className="sectionTitle">
                <button onClick={() => choose({ section })}>
                  {section.name}
                </button>
                <small>{clock(section.start)}</small>
                <button
                  title="Loop section"
                  aria-label={"Loop " + section.name}
                  aria-pressed={loop === i}
                  onClick={() => cycle(i)}
                >
                  <Repeat2 />
                </button>
              </div>
              <div className="lines">{rows.map(renderRow)}</div>
            </section>
          ))}
        </div>
        {selection ? (
          <Editor
            key={JSON.stringify([
              selection.word,
              selection.chord,
              selection.section,
              selection.at,
              selection.insert,
            ])}
            a={a}
            selection={selection}
            now={now}
            listen={listen}
            close={() => select(undefined)}
            save={save}
          />
        ) : (
          diagram && (
            <Diagram
              key={display(diagram)}
              symbol={display(diagram)}
              close={() => show(undefined)}
            />
          )
        )}
      </div>
      <footer>
        <div className="wrap player">
          <audio
            ref={media}
            src={"/api/songs" + base + "/audio"}
            preload="metadata"
            onPlay={() => play(true)}
            onPause={() => play(false)}
            onSeeked={(e) => tick(e.currentTarget.currentTime)}
            onEnded={() => {
              if (loop !== undefined) {
                seek(a.sections[loop].start);
                void media.current!.play();
              }
            }}
          />
          <button
            className="icon reset"
            aria-label="Restart"
            onClick={() => seek(0)}
          >
            <SkipBack />
          </button>
          <button
            className="play"
            aria-label={playing ? "Pause" : "Play"}
            onClick={toggle}
          >
            {playing ? (
              <Pause fill="currentColor" />
            ) : (
              <Play fill="currentColor" />
            )}
          </button>
          <b className="playingChord" title="Current shape">
            {current ? display(current.symbol) : "—"}
          </b>
          <span>{clock(now)}</span>
          <div className="timeline">
            <svg preserveAspectRatio="none" viewBox="0 0 1280 100" aria-hidden>
              <path d={wave} strokeWidth="1.4" stroke="var(--wave)" />
              <path
                d={wave}
                strokeWidth="1.4"
                stroke="var(--accent)"
                style={{
                  clipPath:
                    "inset(0 " + (100 - (now / a.duration) * 100) + "% 0 0)",
                }}
              />
            </svg>
            <i style={{ left: (now / a.duration) * 100 + "%" }} />
            <input
              aria-label="Seek"
              type="range"
              min="0"
              max={a.duration}
              step=".01"
              value={now}
              onChange={(e) => seek(+e.target.value)}
            />
          </div>
          <span>{clock(a.duration)}</span>
          <select
            ref={speed}
            aria-label="Playback speed"
            defaultValue="1"
            onChange={() =>
              (media.current!.playbackRate = +speed.current!.value)
            }
          >
            {[0.5, 0.65, 0.75, 0.85, 1, 1.15, 1.25, 1.5].map((n) => (
              <option key={n} value={n}>
                {n}×
              </option>
            ))}
          </select>
          <button
            aria-label="Loop current section"
            aria-pressed={loop !== undefined}
            onClick={() =>
              loop !== undefined ? repeat(undefined) : cycle(activeSection)
            }
          >
            <Repeat2 />
          </button>
          <button
            aria-label="Auto-scroll"
            aria-pressed={auto}
            onClick={() => follow(!auto)}
          >
            <ChevronsDown />
            <span>Auto-scroll</span>
          </button>
        </div>
      </footer>
    </main>
  );
}
