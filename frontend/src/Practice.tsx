import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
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
  ChevronLeft,
  ChevronRight,
  X,
} from "lucide-react";
import { api } from "./api";
import { TrackDesk, wavePath, names } from "./Tracks";
import { Bar, Counter, SheetCursor } from "./Playback";
import { alignChords, meterPlan, meters } from "./meter";
import type { Source } from "./score";
import { rhythmChords, checkFirst } from "./rhythm";
import { languageName } from "./Languages";
import {
  Song,
  Analysis,
  shape,
  layout,
  practiceSheet,
  type Cell,
  displayCells,
  clock,
  exportText,
  Word,
  Chord,
  Row,
} from "./score";
import { Album } from "./Art";
import { Editor, Diagram, Selection } from "./Editor";
import {
  easyCapo,
  loopRange,
  Passage,
  preferences,
  rates,
  sizes,
} from "./practiceTools";

function markerTime(seconds: number) {
  return clock(seconds) + "." + (Math.floor(seconds * 10) % 10);
}

type Props = {
  song: Song;
  original: Analysis;
  more: React.ReactNode;
  report: (msg: string) => void;
};
export function Practice({ song, original, more, report }: Props) {
  const draft = song.status === "running";
  const wasDraft = useRef(draft);
  const preferenceKey = "chordmap.practice." + song.id;
  const [prefs] = useState(() =>
    preferences(preferenceKey, matchMedia("(max-width: 590px)").matches),
  );
  const [a, set] = useState(original),
    [past, back] = useState<Analysis[]>([]),
    [next, forward] = useState<Analysis[]>([]),
    [saving, wait] = useState(false);
  const [shift, transpose] = useState(prefs.shift),
    [capo, fret] = useState(prefs.capo),
    [arrangement, arrange] = useState(
      prefs.rhythm ? "rhythm" : prefs.simple ? "simple" : "full",
    ),
    [gridChoice, gridMode] = useState(prefs.grid),
    [meter, setMeter] = useState(prefs.meter),
    [subdivision, setSubdivision] = useState(prefs.subdivision),
    [downbeat, setDownbeat] = useState(prefs.downbeat),
    [sectionAnchors, setSectionAnchors] = useState(prefs.sectionAnchors),
    [priority, prioritize] = useState(true),
    [size, font] = useState(prefs.size),
    [rate, speed] = useState(prefs.rate);
  const [review, inspect] = useState(false),
    [edit, mode] = useState(false),
    [selection, select] = useState<Selection>(),
    [diagram, show] = useState<string>(),
    [exports, menu] = useState(false);
  const [now, tick] = useState(0),
    [source, setSource] = useState<Source>("mix"),
    [playing, play] = useState(false),
    [auto, follow] = useState(prefs.auto),
    [passage, mark] = useState<Passage>(),
    [loop, repeat] = useState<number>();
  const simple = !edit && !review && arrangement === "simple";
  const rhythm = !edit && !review && arrangement === "rhythm";
  const unreliable = useMemo(
    () =>
      a.warnings.some((w) => /unreliable repeated/i.test(w)) &&
      a.words.some((w) => w.text.length > 60),
    [a],
  );
  const grid = !edit && (gridChoice ?? !a.words.length);
  const changes = a.tempoMap;
  const part = changes?.findLast((p) => p.start <= now);
  const localTempo = part?.bpm;
  const localCount = !meter && changes && changes.length > 1;
  const manual = localCount && part ? sectionAnchors[part.start] : downbeat;
  function alignBeat() {
    if (!localCount || !part) {
      setDownbeat(downbeat === undefined ? now : undefined);
      return;
    }
    const anchors = { ...sectionAnchors };
    if (manual === undefined) anchors[part.start] = now;
    else delete anchors[part.start];
    setSectionAnchors(anchors);
  }
  const plan = useMemo(
    () =>
      meterPlan(
        a,
        meter,
        localCount ? undefined : downbeat,
        subdivision,
        sectionAnchors,
      ),
    [a, meter, localCount, downbeat, subdivision, sectionAnchors],
  );
  const bar = plan.measures.findLast((m) => m.start <= now) ?? plan.measures[0];
  const ticks = useMemo(() => plan.measures.flatMap((m) => m.beats), [plan]);
  const arrangementChords = useMemo(
    () => (rhythm ? rhythmChords(a.chords) : a.chords),
    [a.chords, rhythm],
  );
  const visible = useMemo(
    () => ({
      ...a,
      chords:
        edit || !plan.tracked
          ? arrangementChords
          : alignChords(arrangementChords, ticks),
      words: grid ? [] : a.words,
    }),
    [a, arrangementChords, grid, edit, plan, ticks],
  );
  const { chords } = visible;
  const media = useRef<HTMLAudioElement>(null),
    stop = useRef<number>(Infinity),
    sheet = useMemo(
      () =>
        edit
          ? layout(visible, plan.measures)
          : practiceSheet(visible, plan.measures, ticks),
      [visible, plan, ticks, edit],
    );
  const instrumental = useMemo(
    () =>
      sheet.flatMap((s) =>
        s.rows.flatMap((r) =>
          r.cells.flatMap((c) => (c.measure ? [c.measure] : [])),
        ),
      ),
    [sheet],
  );
  const currentBar = instrumental.findLast(
    (m) => m.start <= now && m.end > now,
  );
  const view = { shift, capo, simple },
    display = (s: string) => shape(s, view);
  const mapChords = useMemo(
    () =>
      chords.map((c) => ({
        ...c,
        symbol: shape(c.symbol, { shift, capo, simple }),
      })),
    [chords, shift, capo, simple],
  );
  const suggestion = useMemo(
    () => easyCapo(chords, shift, simple),
    [chords, shift, simple],
  );
  const checks = useMemo(
    () => chords.filter((c) => c.review || checkFirst(c)),
    [chords],
  );
  const highlights = useMemo(() => checks.filter(checkFirst), [checks]);
  const flagged = priority && highlights.length ? highlights : checks;
  const range = loopRange(passage, loop, a.sections, a.duration);
  const [focus, focusOn] = useState<number>();
  const selected = flagged.find((c) => c.start === focus);
  useEffect(() => {
    if (wasDraft.current && !draft) {
      set(original);
      repeat(undefined);
      focusOn(undefined);
      show(undefined);
    }
    wasDraft.current = draft;
  }, [draft, original]);
  useEffect(() => {
    const p = media.current!;
    if (wasDraft.current)
      void p.play().catch(() => report("Press Play to hear the chords."));
  }, []);
  useEffect(() => {
    media.current!.defaultPlaybackRate = rate;
    media.current!.playbackRate = rate;
    try {
      localStorage.setItem(
        preferenceKey,
        JSON.stringify({
          shift,
          capo,
          simple: arrangement === "simple",
          rhythm: arrangement === "rhythm",
          grid: gridChoice,
          meter,
          subdivision,
          downbeat,
          sectionAnchors,
          size,
          rate,
          auto,
        }),
      );
    } catch {
      // The settings still apply for this visit.
    }
  }, [
    preferenceKey,
    shift,
    capo,
    arrangement,
    gridChoice,
    size,
    rate,
    auto,
    meter,
    subdivision,
    downbeat,
    sectionAnchors,
  ]);
  const trace = source === "instrumental" ? undefined : a.tracks?.[source];
  const wave = useMemo(
    () =>
      trace?.length
        ? wavePath(trace)
        : a.waveform
            .map(
              (peak, i) =>
                "M" +
                i * 2 +
                " " +
                (50 - peak * 46) +
                "v" +
                Math.max(3, peak * 92),
            )
            .join(" "),
    [a.waveform, trace],
  );
  const current = chords.find((c) => c.start <= now && now < c.end),
    word = visible.words.find((w) => w.start <= now && now < w.end);
  const activeSection = a.sections.findLastIndex((s) => s.start <= now);
  const upcoming = chords.findIndex((c) => c.start > now + 0.001);
  const upcomingChords =
    upcoming < 0 ? [] : chords.slice(upcoming, upcoming + 4);
  const base = "/" + song.id;
  const pending = useRef<{ time: number; resume: boolean } | null>(null);
  function switchSource(next: Source) {
    if (source === next) return;
    const player = media.current!;
    pending.current ??= { time: player.currentTime, resume: !player.paused };
    player.pause();
    setSource(next);
  }
  function restoreAudio() {
    const player = media.current!;
    player.playbackRate = rate;
    const prior = pending.current;
    if (!prior) return;
    pending.current = null;
    player.currentTime = prior.time;
    tick(prior.time);
    if (prior.resume)
      void player.play().catch(() => report("Press Play to resume."));
  }
  function seek(t: number) {
    const player = media.current!;
    if (pending.current) pending.current.time = t;
    stop.current = Infinity;
    tick((player.currentTime = Math.max(0, Math.min(t, a.duration))));
    if (range && (t < range.start || t >= range.end)) clearLoop();
  }
  function clearLoop() {
    repeat(undefined);
    mark(undefined);
  }
  function markA() {
    if (now > a.duration - 0.25) return;
    repeat(undefined);
    mark({ start: now });
  }
  function markB() {
    if (!passage || now < passage.start + 0.25) return;
    mark({ start: passage.start, end: now });
    seek(passage.start);
  }
  function jump(c?: Chord) {
    if (!c) return;
    seek(c.start);
    document
      .querySelector('.chord[data-start="' + c.start + '"]')
      ?.scrollIntoView({ block: "center" });
  }
  function reviewStep(direction: number) {
    const index = selected
      ? flagged.indexOf(selected) + direction
      : direction === 1
        ? flagged.findIndex((c) => c.start >= now)
        : flagged.findLastIndex((c) => c.start < now);
    const c =
      flagged[
        (index === -1 && direction === 1 ? 0 : index + flagged.length) %
          flagged.length
      ];
    focusOn(c.start);
    jump(c);
    if (edit) select({ chord: c });
  }
  function listen(t: number) {
    clearLoop();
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
      if (range && p.currentTime >= range.end - 0.015)
        p.currentTime = range.start;
      tick(p.currentTime);
      frame = requestAnimationFrame(update);
    }
    if (playing) update();
    return () => cancelAnimationFrame(frame);
  }, [playing, range?.start, range?.end]);
  useEffect(() => {
    if (!auto || !playing || selection) return;
    const node =
      document.querySelector(".playingBar") ||
      document.querySelector(".lyric.active") ||
      document.querySelector(".chord.active");
    if (!node) return;
    const r = node.getBoundingClientRect();
    const toolbar = document.querySelector(".toolbar");
    if (
      r.top < (toolbar?.clientHeight ?? 100) + 15 ||
      r.bottom > innerHeight - 175
    )
      node.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [current, currentBar, word, auto, playing, selection]);
  useLayoutEffect(() => {
    if (!selection || !matchMedia("(min-width: 761px)").matches) return;
    const panel = document.querySelector(".panel.editor");
    if (panel && panel.getBoundingClientRect().bottom > innerHeight - 146)
      panel.scrollIntoView({ block: "start" });
  }, [selection]);
  useLayoutEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (!selection && !diagram && !exports) clearLoop();
        select(undefined);
        show(undefined);
        menu(false);
      }
      if (
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        document.querySelector("dialog[open],.overlay")
      )
        return;
      if (
        e.target instanceof Element &&
        e.target.closest("input,textarea,select,[contenteditable]")
      )
        return;
      if (e.code === "Space" && e.target === document.body) toggle();
      else if (e.key === "ArrowRight") jump(upcomingChords[0]);
      else if (e.key === "ArrowLeft") {
        const previous = chords.findLast(
          (c) => c.start < (current?.start ?? now),
        );
        if (previous) jump(previous);
        else seek(0);
      } else if (e.key === "[") markA();
      else if (e.key === "]") markB();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [a, chords, now, loop, passage, selection, diagram, exports]);
  async function save(b: Analysis, op = "save") {
    if (saving || draft) return;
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
      [
        exportText(
          fmt === "json" || fmt === "lrc"
            ? a
            : {
                ...visible,
                chords: arrangementChords,
                meter: plan.meter,
                beats: plan.measures.flatMap((m) => m.beats),
                downbeats: plan.measures
                  .filter((m) => !m.pickup)
                  .map((m) => m.beats[0]),
              },
          song.title,
          song.artist || "",
          view,
          fmt,
        ),
      ],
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
    if (review && s.chord && flagged.includes(s.chord)) focusOn(s.chord.start);
    seek((s.chord || s.word || s.section)?.start ?? s.at ?? 0);
    if (edit) select(s);
    else show(s.chord?.root ? s.chord.symbol : undefined);
  }
  function cycle(i: number) {
    mark(undefined);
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
        (review && flagged.includes(c) ? " weak" : "")
      }
      data-start={c.start}
      data-end={c.end}
      title={
        clock(c.start) +
        (leadMs != null
          ? ` · ${leadMs} ms before word`
          : estimated
            ? " · estimated position"
            : forced
              ? " · CTC letter alignment"
              : "") +
        (c.review ? " · " + (c.reasons?.join(" · ") || "check chord") : "")
      }
      onClick={() => choose({ chord: c })}
    >
      {display(c.symbol)}
    </button>
  );
  function lyricButton(
    { word: w, text, points, from, until }: Cell,
    row?: Row,
  ) {
    if (!w || !text) return text;
    return (
      <button
        className={
          "lyric" +
          (w === word ? " active" : "") +
          (review && weak(w) ? " weak" : "")
        }
        lang={
          !a.language
            ? undefined
            : a.language === "en"
              ? "en"
              : a.language + "-Latn"
        }
        dir="ltr"
        data-start={w.start}
        data-from={from ?? w.start}
        data-letters={points?.length ? JSON.stringify(points) : undefined}
        data-until={until ?? w.end}
        onClick={() => choose({ word: w, row })}
      >
        {row ? text : text.trimEnd()}
      </button>
    );
  }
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
        className={
          "row " +
          (row.instrumental ? "instrumental" : "") +
          (row.cells[0]?.vocals ? " sung" : "") +
          (row.dense ? " dense" : "")
        }
      >
        {groups.map((cells, g) =>
          cells[0].measure ? (
            <Bar
              key={g}
              cells={cells}
              active={cells[0].measure === currentBar}
              plan={plan}
              seek={seek}
              chordButton={chordButton}
              lyricButton={lyricButton}
              display={display}
            />
          ) : (
            <div className="anchorGroup" key={g}>
              {cells.map((cell, k) => (
                <div key={k} className="cell">
                  {cell.chord &&
                    chordButton(
                      cell.chord,
                      cell.estimated,
                      cell.forced,
                      cell.leadMs,
                    )}
                  {lyricButton(cell, row)}
                </div>
              ))}
            </div>
          ),
        )}
      </div>
    );
  }
  // Keep all rows stable between note/word changes. Only the player needs to
  // redraw while the playhead moves through a sustained chord.
  const rendered = useMemo(
    () => sheet.map(({ rows }) => rows.map(renderRow)),
    [
      sheet,
      plan,
      currentBar,
      current,
      word,
      shift,
      capo,
      simple,
      review,
      flagged,
      edit,
      range?.start,
      range?.end,
    ],
  );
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
              {changes && changes.length > 1 ? (
                <select
                  className="tempoMap"
                  title="Tempo follows the recording. Jump to a tempo change."
                  aria-label="Jump to tempo change"
                  value=""
                  onChange={(e) => seek(Number(e.target.value))}
                >
                  <option value="" disabled hidden>
                    {localTempo} BPM
                  </option>
                  {changes.map(({ start, bpm }) => (
                    <option key={start} value={start}>
                      {clock(start)} · {bpm} BPM
                    </option>
                  ))}
                </select>
              ) : a.tempo ? (
                Math.round(a.tempo) + " BPM"
              ) : (
                "Tempo unknown"
              )}
            </span>
            <span
              title={
                plan.estimated ? "Meter unknown · default" : "Time signature"
              }
            >
              {plan.meter}
              {plan.estimated ? "?" : ""}
            </span>
            {a.language && a.words.length > 0 && (
              <span title="Lyrics in Roman letters · Change the sung language in Reanalyze">
                {languageName(a.language)}
                {a.warnings.some((w) => /language is uncertain/i.test(w))
                  ? "?"
                  : ""}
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
      <TrackDesk
        tracks={a.tracks}
        duration={a.duration}
        chords={mapChords}
        now={now}
        active={source}
        onSource={song.stems ? switchSource : undefined}
        seek={seek}
      />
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
        <select
          aria-label="Chord arrangement"
          disabled={edit || review}
          value={edit || review ? "full" : arrangement}
          onChange={(e) => {
            arrange(e.target.value);
            show(undefined);
          }}
        >
          <option value="full">Full chords</option>
          <option value="rhythm">Rhythm</option>
          <option value="simple">Simplify</option>
        </select>
        {!!a.words.length && (
          <button
            disabled={edit}
            aria-pressed={grid}
            title="Show bars without lyrics"
            onClick={() => gridMode(!grid)}
          >
            Grid
          </button>
        )}
        <label
          className="meterPicker"
          title="Set the time signature for this recording"
        >
          Meter
          <select
            aria-label="Time signature"
            value={meter}
            onChange={(e) => {
              setMeter(e.target.value);
              setSubdivision(0);
            }}
          >
            <option value="">
              Auto{a.meter ? " · " + a.meter : plan.estimated ? " · 4/4?" : ""}
            </option>
            {meters.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        {plan.compound && (
          <label title="Choose the note represented by one detected pulse">
            Pulse
            <select
              aria-label="Detected pulse unit"
              value={subdivision}
              onChange={(e) => setSubdivision(+e.target.value)}
            >
              <option value="0">
                Auto · {plan.pulse === 3 ? "dotted quarter" : "eighth"}
              </option>
              <option value="3">Dotted quarter</option>
              <option value="1">Eighth note</option>
            </select>
          </label>
        )}
        <button
          className="alignBeat"
          aria-pressed={manual !== undefined}
          title={
            (manual === undefined
              ? "Set the nearest beat as beat one"
              : "Restore the original downbeat") +
            (localCount ? " in this tempo section" : "")
          }
          onClick={alignBeat}
        >
          {manual === undefined ? "Set beat 1" : "Reset beat 1"}
        </button>
        <div className="grow" />
        <label title="Text size">
          <Type />
          <select
            aria-label="Font size"
            value={size}
            onChange={(e) => font(+e.target.value)}
          >
            {sizes.map((s) => (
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
        {!draft && (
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
        )}
      </div>
      {rhythm && (
        <p className="notice">
          Rhythm guitar · Common shapes replace some suspensions and extensions.
          Review or edit the full sheet to check them.
        </p>
      )}
      {unreliable && (
        <p className="notice">
          Some lyrics repeat unreliably.{" "}
          {grid
            ? "Turn Grid off to see the transcription."
            : "Turn Grid on to follow the chords by bar."}
        </p>
      )}
      {suggestion.total > 0 &&
        suggestion.covered[suggestion.best] >
          (suggestion.covered[capo] ?? 0) + 0.01 * suggestion.total && (
          <div className="capoHint">
            <button onClick={() => fret(suggestion.best)}>
              {suggestion.best
                ? "Try capo " + suggestion.best
                : "Try without capo"}{" "}
              <ChevronRight />
            </button>
            <span>
              Common open shapes for{" "}
              {Math.round(
                (100 * suggestion.covered[suggestion.best]) / suggestion.total,
              )}
              % of playing time
            </span>
          </div>
        )}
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
        <div className="reviewBlock">
          <p className="notice">
            Dotted underlines mark chords to check and uncertain lyrics.
          </p>
          {!!flagged.length && (
            <div className="reviewTools">
              {!!highlights.length && (
                <select
                  aria-label="Review filter"
                  value={priority ? "priority" : "all"}
                  onChange={(e) => {
                    prioritize(e.target.value === "priority");
                    focusOn(undefined);
                  }}
                >
                  <option value="priority">Short, sus &amp; power</option>
                  <option value="all">All flags</option>
                </select>
              )}
              <strong>
                {selected ? flagged.indexOf(selected) + 1 + " of " : ""}
                {flagged.length} to check
              </strong>
              <button
                aria-label="Previous flagged chord"
                onClick={() => reviewStep(-1)}
              >
                <ChevronLeft />
              </button>
              <button
                aria-label="Next flagged chord"
                onClick={() => reviewStep(1)}
              >
                Next <ChevronRight />
              </button>
              {selected && (
                <>
                  <span>
                    {display(selected.symbol)} · {clock(selected.start)}
                  </span>
                  <span>
                    {selected.reasons?.join(" · ") ||
                      (checkFirst(selected)
                        ? "Check the third by ear"
                        : "Check by ear")}
                  </span>
                  <button onClick={() => listen(selected.start)}>
                    <Play /> Listen
                  </button>
                  {!draft && (
                    <button
                      onClick={() => {
                        mode(true);
                        select({ chord: a.chords[chords.indexOf(selected)] });
                        jump(selected);
                      }}
                    >
                      <Pencil /> Correct
                    </button>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      )}
      {!!a.warnings.length &&
        (review || a.warnings.some((msg) => /failed|disabled/i.test(msg))) && (
          <details
            className="warnings"
            open={
              a.warnings.length === 1 ||
              a.warnings.some((msg) => /failed|disabled/i.test(msg))
            }
          >
            <summary>
              {a.warnings.length} analysis{" "}
              {a.warnings.length === 1 ? "note" : "notes"}
            </summary>
            {a.warnings.map((msg, i) => (
              <p key={i} className="notice">
                <TriangleAlert />
                {msg}
              </p>
            ))}
          </details>
        )}
      <div className="reading">
        <div
          className={grid ? "sheet gridSheet" : "sheet"}
          style={{ fontSize: size }}
        >
          <SheetCursor now={now} bar={currentBar ?? bar} layout={sheet} />
          {sheet.map(({ section }, i) => (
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
              <div className="lines">{rendered[i]}</div>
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
              sounding={shape(diagram, { ...view, capo: 0 })}
              close={() => show(undefined)}
            />
          )
        )}
      </div>
      <footer>
        <div className="wrap cues">
          <Counter bar={bar} plan={plan} now={now} />
          {localTempo && <span className="localTempo">{localTempo} BPM</span>}
          {source !== "mix" && (
            <button
              className="cueSource"
              title="Return to the full mix"
              onClick={() => switchSource("mix")}
            >
              {names[source]} <X />
            </button>
          )}
          <div className="upcoming" aria-label="Upcoming chords">
            <span>{upcomingChords.length ? "Next" : "End"}</span>
            {upcomingChords.map((c) => (
              <button
                key={c.start}
                title={"Jump to " + clock(c.start)}
                onClick={() => jump(c)}
              >
                <b>{display(c.symbol)}</b>
                <small>{clock(c.start)}</small>
              </button>
            ))}
          </div>
          <div className="markers" role="group" aria-label="Passage loop">
            <button
              title="Start loop here ["
              aria-label="Set loop start"
              aria-pressed={!!passage}
              disabled={now > a.duration - 0.25}
              onClick={markA}
            >
              A{passage && " " + markerTime(passage.start)}
            </button>
            <button
              title="Loop back to A ]"
              aria-label="Set loop end"
              aria-pressed={!!passage?.end}
              disabled={!passage || now < passage.start + 0.25}
              onClick={markB}
            >
              B{passage?.end && " " + markerTime(passage.end)}
            </button>
            {passage && (
              <button
                title="Clear loop"
                aria-label="Clear loop"
                onClick={clearLoop}
              >
                <X />
              </button>
            )}
          </div>
        </div>
        <div className="wrap player">
          <audio
            ref={media}
            onError={() => {
              if (source !== "mix") {
                switchSource("mix");
                report("That stem is unavailable. Returning to the full mix.");
              } else
                report(
                  "This recording could not be loaded. Check the local server and audio file.",
                );
            }}
            onLoadedMetadata={restoreAudio}
            src={
              "/api/songs" +
              base +
              (source === "mix" ? "/audio" : "/stem/" + source)
            }
            preload="metadata"
            onPlay={() => play(true)}
            onPause={() => play(false)}
            onSeeked={(e) => tick(e.currentTarget.currentTime)}
            onEnded={() => {
              if (range) {
                seek(range.start);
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
            <svg
              preserveAspectRatio="none"
              viewBox={
                "0 0 " + (trace?.length ? trace.length / 2 : 1280) + " 100"
              }
              aria-hidden
            >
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
            {range && (
              <div
                className="loopWindow"
                style={{
                  left: (range.start / a.duration) * 100 + "%",
                  width: ((range.end - range.start) / a.duration) * 100 + "%",
                }}
              />
            )}
            {changes?.slice(1).map(({ start }) => (
              <span
                key={start}
                className="tempoMark"
                aria-hidden
                style={{ left: (start / a.duration) * 100 + "%" }}
              />
            ))}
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
            aria-label="Playback speed"
            value={rate}
            onChange={(e) => speed(+e.target.value)}
          >
            {rates.map((n) => (
              <option key={n} value={n}>
                {n}×
              </option>
            ))}
          </select>
          <button
            aria-label="Loop current section"
            disabled={activeSection < 0}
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
