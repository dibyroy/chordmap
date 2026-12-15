import { useEffect, useState } from "react";
import { X, Play, Trash2, Check, CornerDownLeft, Merge } from "lucide-react";
import { Analysis, Chord, Word, Section, Row, parse } from "./score";
import type guitar from "@tombatossals/chords-db/lib/guitar.json";
import { nearestBeat } from "./practiceTools";
import { midiNotes, playNotes } from "./ear";
import { eleventhVoicings } from "./guitar";

function Hear({ symbol }: { symbol: string }) {
  const [failed, problem] = useState(false);
  const notes = midiNotes(symbol);
  if (!notes.length) return null;
  return (
    <>
      <button
        className="outline hear"
        title="Play a synthesized reference chord"
        onClick={() => {
          problem(false);
          void playNotes(notes).catch(() => problem(true));
        }}
      >
        <Play /> Hear {symbol}
      </button>
      {failed && (
        <small role="alert">Audio preview unavailable in this browser.</small>
      )}
    </>
  );
}

// Standard tuning. Each voicing plays root, fifth and octave, low to high.
function powerVoicings(key: string) {
  const pitch = "C Csharp D Eb E F Fsharp G Ab A Bb B".split(" ").indexOf(key);
  if (pitch === -1) return [];
  return [4, 9]
    .map((open, string) => {
      const fret = (pitch - open + 12) % 12;
      const frets = Array(6).fill(-1),
        fingers = Array(6).fill(0);
      frets.splice(string, 3, ...(fret ? [1, 3, 3] : [0, 2, 2]));
      fingers.splice(string, 3, ...(fret ? [1, 3, 4] : [0, 1, 2]));
      return {
        baseFret: Math.max(1, fret),
        frets: frets as number[],
        fingers: fingers as number[],
      };
    })
    .sort((a, b) => a.baseFret - b.baseFret);
}

export function Diagram({
  symbol,
  sounding,
  close,
}: {
  symbol: string;
  sounding: string;
  close: () => void;
}) {
  const p = parse(symbol);
  const [db, load] = useState<Record<string, typeof guitar.chords.C>>();
  useEffect(() => {
    let current = true;
    import("@tombatossals/chords-db/lib/guitar.json").then(
      (data) => {
        if (current) load(data.default.chords);
      },
      () => {
        if (current) load({});
      },
    );
    return () => {
      current = false;
    };
  }, []);
  const [n, choose] = useState(0);
  if (!p) return null;
  const alias: Record<string, string> = {
    Db: "Csharp",
    "C#": "Csharp",
    "D#": "Eb",
    Gb: "Fsharp",
    "F#": "Fsharp",
    "G#": "Ab",
    "A#": "Bb",
  };
  const shapes = db?.[alias[p.root] || p.root] || [];
  const suffix = p.quality === "m" ? "minor" : p.quality || "major";
  const exact =
    !p.quality && p.bass
      ? shapes.find((s) => s.suffix === "/" + p.bass)
      : undefined;
  const positions = (exact || shapes.find((s) => s.suffix === suffix))
    ?.positions;
  const opts =
      suffix === "5"
        ? powerVoicings(alias[p.root] || p.root)
        : /^(add|maj|m)?11$/.test(suffix)
          ? eleventhVoicings(p.root, suffix, positions ?? [])
          : positions,
    f = opts?.[n];
  return (
    <aside className="panel diagram">
      <button aria-label="Close diagram" className="right icon" onClick={close}>
        <X />
      </button>
      <h2>{symbol}</h2>
      <Hear symbol={sounding} />
      {f ? (
        <>
          {!exact && p.bass && (
            <small>Base shape · play {p.bass} in the bass</small>
          )}
          <svg
            viewBox="0 0 174 166"
            role="img"
            aria-label={"Frets, low to high: " + f.frets.join(" ")}
          >
            {f.baseFret > 1 && (
              <text x="5" y="47">
                {f.baseFret}fr
              </text>
            )}
            {[0, 1, 2, 3, 4].map((i) => (
              <path
                key={i}
                d={"M30 " + (30 + i * 29) + "h115"}
                stroke="currentColor"
                strokeWidth={i === 0 && f.baseFret === 1 ? 4 : 1}
              />
            ))}
            {f.frets.map((d, i) => (
              <g key={i} transform={"translate(" + (30 + i * 23) + ",0)"}>
                <path d="M0 30v116" stroke="currentColor" />
                {d <= 0 ? (
                  <text textAnchor="middle" y="20">
                    {d ? "×" : "○"}
                  </text>
                ) : (
                  <>
                    <circle cy={15 + d * 29} r="10" fill="var(--accent)" />
                    <text
                      textAnchor="middle"
                      style={{ fill: "var(--contrast)" }}
                      y={19 + d * 29}
                    >
                      {f.fingers[i] || ""}
                    </text>
                  </>
                )}
              </g>
            ))}
          </svg>
          <div className="tools">
            {opts?.map((_, i) => (
              <button
                key={i}
                className={"icon " + (i === n ? "on" : "")}
                onClick={() => choose(i)}
              >
                {i + 1}
              </button>
            ))}
          </div>
        </>
      ) : (
        <p>{db ? "No voicing available." : "Loading fingerings…"}</p>
      )}
    </aside>
  );
}
export type Selection = {
  word?: Word;
  chord?: Chord;
  section?: Section;
  row?: Row;
  at?: number;
  insert?: boolean;
};
export function Editor({
  a,
  selection,
  save,
  listen,
  close,
  now,
}: {
  a: Analysis;
  selection: Selection;
  save: (a: Analysis) => void;
  listen: (t: number) => void;
  close: () => void;
  now: number;
}) {
  const { word, chord, section, row, at, insert } = selection;
  const original = word || chord || section;
  const [start, time] = useState(String(original?.start ?? at ?? 0));
  const [end, until] = useState(
    String(word?.end ?? Math.min(a.duration, (at || 0) + 0.5)),
  );
  const [value, change] = useState(
    word?.text ?? chord?.symbol ?? section?.name ?? "",
  );
  const [line, rewrite] = useState(
    row?.words.map((w) => w.text).join(" ") || "",
  );
  const [error, warn] = useState("");
  const beat = nearestBeat(a.beats, +start, a.duration);
  const w = word ? a.words.indexOf(word) : -1,
    c = chord ? a.chords.indexOf(chord) : -1;
  function commit(op = "save") {
    const b = structuredClone(a),
      t = Number(start),
      text = value.trim();
    if (!start || t < 0 || t >= a.duration)
      return warn("Choose a time within the recording.");
    if (!text && op === "save") return warn("Enter a value.");
    if (insert) {
      if (
        !end ||
        t >= +end ||
        +end > a.duration ||
        a.words.some((x) => t < x.end && +end > x.start)
      )
        return warn("Select a gap between words.");
      const tokens = text.split(/\s+/),
        step = (+end - t) / tokens.length;
      b.words.push(
        ...tokens.map((text, i): Word => ({
          text,
          start: t + step * i,
          end: t + step * (i + 1),
          confidence: null,
          line: i === 0,
          alignment: tokens.length === 1 ? "edited" : "estimated",
        })),
      );
      b.words.sort((x, y) => x.start - y.start);
      const index = b.sections.findLastIndex((x) => x.start <= t);
      if (["Instrumental", "Intro", "Outro"].includes(b.sections[index].name))
        b.sections[index].name = "Section " + (index + 1);
    } else if (word && row) {
      const first = a.words.indexOf(row.words[0]);
      if (op === "split") b.words[w].line = true;
      else if (op === "merge") b.words[first].line = false;
      else if (op === "line") {
        const tokens = line.trim().split(/\s+/),
          left = row.words[0].start,
          right = row.words.at(-1)!.end;
        if (!line.trim()) return warn("Enter lyrics.");
        const step = (right - left) / tokens.length;
        b.words.splice(
          first,
          row.words.length,
          ...tokens.map((text, i): Word =>
            tokens.length === row.words.length
              ? row.words[i].text === text
                ? row.words[i]
                : {
                    ...row.words[i],
                    text,
                    letters: [],
                    confidence: null,
                    alignment: "edited",
                  }
              : {
                  text,
                  start: left + step * i,
                  end: left + step * (i + 1),
                  confidence: null,
                  line: i === 0,
                  alignment: "estimated",
                },
          ),
        );
      } else if (op === "delete") {
        b.words.splice(w, 1);
        if (word.line && b.words[w]) b.words[w].line = true;
      } else {
        if (
          !end ||
          t >= +end ||
          +end > (a.words[w + 1]?.start ?? a.duration) ||
          t < (a.words[w - 1]?.end ?? 0)
        )
          return warn(
            "Stay between neighboring words and set the end after the start.",
          );
        Object.assign(b.words[w], {
          text,
          start: t,
          end: +end,
          alignment: "edited",
          letters: [],
          confidence: null,
        });
      }
    } else if (section) b.sections[a.sections.indexOf(section)].name = text;
    else {
      if (c >= 0) b.chords.splice(c, 1);
      if (op !== "delete") {
        const parts = parse(text);
        if (!parts && text !== "N.C.")
          return warn("Use a chord like F#m7, G/B or N.C.");
        if (b.chords.some((x) => x.start === t))
          return warn("A chord already starts here.");
        b.chords.push({
          symbol: text,
          start: t,
          end: a.duration,
          review: false,
          fit: null,
          ...(parts || { root: null, quality: null, bass: null }),
        });
      }
      b.chords.sort((x, y) => x.start - y.start);
      b.chords.forEach((x, i) => {
        const end = b.chords[i + 1]?.start ?? a.duration;
        if (x.end !== end) {
          x.alternatives = [];
          x.reasons = [];
          x.review = false;
          x.fit = null;
        }
        x.end = end;
      });
    }
    save(b);
  }
  const label = section
    ? "Section"
    : insert
      ? "Lyrics"
      : word
        ? "Word"
        : "Chord";
  return (
    <aside className="panel editor">
      <button className="right icon" aria-label="Close editor" onClick={close}>
        <X />
      </button>
      <h3>
        {original ? "Edit" : "Add"} {label.toLowerCase()}
      </h3>
      {chord?.reasons?.length &&
      +start === chord.start &&
      value === chord.symbol ? (
        <small>{chord.reasons.join(" · ")}</small>
      ) : null}
      <label>
        {label}
        <input
          value={value}
          maxLength={section ? 120 : word ? 500 : 30}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      {!word && !insert && !section && <Hear symbol={value.trim()} />}
      {chord?.alternatives?.length && +start === chord.start ? (
        <div
          className="tools matches"
          role="group"
          aria-label="Other chord matches"
        >
          <small>Other matches</small>
          {chord.alternatives.map((symbol) => (
            <button
              key={symbol}
              className="outline"
              aria-pressed={symbol === value}
              onClick={() => change(symbol)}
            >
              {symbol}
            </button>
          ))}
        </div>
      ) : null}
      {!section && (
        <>
          <div className="tools">
            <label>
              Start (s)
              <input
                type="number"
                step=".01"
                value={start}
                onChange={(e) => time(e.target.value)}
              />
            </label>
            {(word || insert) && (
              <label>
                End (s)
                <input
                  type="number"
                  step=".01"
                  value={end}
                  onChange={(e) => until(e.target.value)}
                />
              </label>
            )}
          </div>
          <div className="tools">
            <button onClick={() => time(now.toFixed(3))}>Use playhead</button>
            <button onClick={() => listen(+start)}>
              <Play />
              Preview
            </button>
          </div>
          {!word && !insert && (
            <div className="tools nudge">
              <button
                disabled={!start || +start < 0.05}
                onClick={() => time((+start - 0.05).toFixed(3))}
              >
                −50 ms
              </button>
              <button
                disabled={!start || +start + 0.05 >= a.duration}
                onClick={() => time((+start + 0.05).toFixed(3))}
              >
                +50 ms
              </button>
              {beat !== undefined && (
                <button
                  title={"Move to " + beat.toFixed(3) + " s"}
                  onClick={() => time(String(beat))}
                >
                  Snap to beat
                </button>
              )}
            </div>
          )}
          {word && (
            <small>
              {word.alignment === "ctc" ? "Forced alignment" : word.alignment}
              {word.confidence != null
                ? " · ASR " + Math.round(100 * word.confidence) + "%"
                : ""}
            </small>
          )}
          {chord?.fit != null &&
            value === chord.symbol &&
            +start === chord.start && (
              <small>Template similarity {chord.fit.toFixed(2)}</small>
            )}
        </>
      )}
      {error && <p className="danger">{error}</p>}
      <div className="tools applyTools">
        <button className="primary" onClick={() => commit()}>
          <Check />
          Apply
        </button>
        {(word || chord) && (
          <button
            className="icon danger"
            aria-label="Remove"
            onClick={() => commit("delete")}
          >
            <Trash2 />
          </button>
        )}
      </div>
      {word && (
        <>
          <hr />
          <label>
            Lyric line
            <textarea
              rows={3}
              value={line}
              onChange={(e) => rewrite(e.target.value)}
            />
          </label>
          <button className="outline" onClick={() => commit("line")}>
            Update line
          </button>
          <div className="tools">
            <button disabled={word.line} onClick={() => commit("split")}>
              <CornerDownLeft />
              Split here
            </button>
            <button
              disabled={row?.words[0] === a.words[0]}
              onClick={() => commit("merge")}
            >
              <Merge />
              Merge up
            </button>
          </div>
        </>
      )}
    </aside>
  );
}
