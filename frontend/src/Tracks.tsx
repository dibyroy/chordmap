import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  AudioLines,
  ChevronDown,
  Headphones,
  MicVocal,
  Music2,
  Drum,
  Guitar,
} from "lucide-react";
import { Chord, Live, Source, Track, Tracks, clock } from "./score";
import "./tracks.css";

export const lanes: Track[] = ["mix", "vocals", "bass", "drums", "other"];
const icons = {
  mix: AudioLines,
  vocals: MicVocal,
  bass: Guitar,
  drums: Drum,
  other: Music2,
};
export const names = {
  mix: "Full mix",
  vocals: "Vocals",
  bass: "Bass",
  drums: "Drums",
  other: "Other",
  instrumental: "Instrumental",
};

// Thousands of samples can occupy one horizontal pixel. Render both extrema,
// keeping bins aligned even when only part of the recording is available.
export function wavePath(values: number[]) {
  const scale = 46 / Math.max(1, ...values.map(Math.abs));
  const path: string[] = [];
  for (let i = 0; i + 1 < values.length; i += 2) {
    path.push(
      "M" +
        (i / 2 + 0.5) +
        " " +
        (50 - values[i + 1] * scale).toFixed(1) +
        "V" +
        (50 - values[i] * scale).toFixed(1),
    );
  }
  return path.join("");
}

export const Trace = memo(function Trace({
  values,
  bins,
}: {
  values: number[];
  bins: number;
}) {
  const path = useMemo(() => wavePath(values), [values]);
  return (
    <svg
      viewBox={"0 0 " + bins + " 100"}
      preserveAspectRatio="none"
      aria-hidden
    >
      <path d={path} stroke="currentColor" strokeWidth="1.05" />
    </svg>
  );
});

export function LiveWords({ live }: { live?: Live }) {
  if (!live?.lines?.length) return null;
  return (
    <div className="liveWords">
      <div className="liveHeading">
        <MicVocal /> Draft lyrics <span>{live.wordCount} words</span>
      </div>
      <div aria-live="polite" aria-relevant="additions text">
        {live.lines.map(({ start, text }, i) => (
          <div className="liveLine" key={start + "-" + i}>
            <time>{clock(start)}</time>
            <span dir="auto">{text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ChordMap({
  chords,
  duration,
  seek,
}: {
  chords: Chord[];
  duration: number;
  seek?: (n: number) => void;
}) {
  // Label only changes with space for a name. Every onset keeps its tick.
  const row = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(row.current!);
    return () => observer.disconnect();
  }, []);
  const shown = useMemo(() => {
    let free = 0;
    return chords.map((c) => {
      const x = (width * c.start) / duration;
      const end = x + 8 * c.symbol.length + 4;
      const label = x >= free && !!c.root && end < width;
      if (label) free = Math.max(end + 16, x + 56);
      return { c, label };
    });
  }, [chords, duration, width]);
  return (
    <div className="deskRow mapRow">
      <span>
        <Music2 />
        Chords
      </span>
      <div className="mapTicks" ref={row}>
        {shown.map(({ c, label }, i) => (
          <i
            key={i}
            style={{ left: (c.start / duration) * 100 + "%" }}
            title={c.symbol + " · " + clock(c.start)}
          >
            {label &&
              (seek ? (
                <button onClick={() => seek(c.start)}>{c.symbol}</button>
              ) : (
                <b>{c.symbol}</b>
              ))}
          </i>
        ))}
      </div>
    </div>
  );
}

type DeskProps = {
  tracks?: Tracks;
  duration: number;
  chords?: Chord[];
  now: number;
  active?: Source;
  onSource?: (t: Source) => void;
  seek?: (position: number) => void;
};

export function TrackDesk({
  tracks,
  duration,
  chords,
  now,
  active = "mix",
  onSource,
  seek,
}: DeskProps) {
  const [expanded, expand] = useState(false);
  const [hover, setHover] = useState<number>();
  const multi = !!tracks?.bass;
  const full = expanded;
  const bins = (tracks?.mix?.length ?? 0) / 2;
  const position = now;
  const progress = Math.min(1, position / duration);
  const visible = multi && full ? lanes : ["mix" as Track];
  if (!bins) return null;
  return (
    <div
      className={"trackDesk" + (full ? " expanded" : " compact")}
      aria-label="Audio waveforms"
    >
      <div className="deskTitle">
        {multi && (
          <button
            className="expandTracks"
            aria-expanded={expanded}
            onClick={() => expand(!expanded)}
          >
            <AudioLines /> Stems <ChevronDown />
          </button>
        )}
        {onSource && multi && (
          <button
            className="backing"
            aria-pressed={active === "instrumental"}
            title="Drums, bass and other instruments"
            onClick={() =>
              onSource(active === "instrumental" ? "mix" : "instrumental")
            }
          >
            Instrumental
          </button>
        )}
        {active !== "mix" && onSource && (
          <button className="resetMix" onClick={() => onSource("mix")}>
            <Headphones /> {names[active]} · Reset
          </button>
        )}
        <div className="grow" />
        <small>
          {full
            ? onSource
              ? "Select a track to solo"
              : "Waveforms only"
            : "Click to seek"}
        </small>
      </div>
      <div className="deskBody">
        {full && (
          <div className="deskRow ruler">
            <span />
            <div>
              {[0, 0.25, 0.5, 0.75, 1].map((f) => (
                <time key={f}>{clock(f * duration)}</time>
              ))}
            </div>
          </div>
        )}
        {visible.map((track) => {
          const Icon = icons[track];
          const values = tracks?.[track];
          const solo = onSource && multi;
          return (
            <div
              className={
                "deskRow lane lane-" +
                track +
                (active === track ? " selected" : "")
              }
              key={track}
            >
              {solo ? (
                <button
                  className="laneName"
                  aria-label={
                    track === "mix" ? "Play full mix" : "Solo " + names[track]
                  }
                  aria-pressed={active === track}
                  onClick={() => onSource(active === track ? "mix" : track)}
                >
                  <Icon />
                  {names[track]}
                </button>
              ) : (
                <span className="laneName">
                  <Icon />
                  {names[track]}
                </span>
              )}
              <div
                className="audioTrace"
                onPointerLeave={() => setHover(undefined)}
                onPointerMove={(e) => {
                  if (!seek) return;
                  const rect = e.currentTarget.getBoundingClientRect();
                  setHover(
                    Math.max(
                      0,
                      Math.min(1, (e.clientX - rect.left) / rect.width),
                    ),
                  );
                }}
              >
                {values?.length && bins ? (
                  <Trace values={values} bins={bins} />
                ) : (
                  <span className="pendingTrace">
                    {track === "mix" ? "Decoding…" : "Waiting"}
                  </span>
                )}
                {seek && (
                  <i
                    className="deskCursor"
                    style={{ left: progress * 100 + "%" }}
                  />
                )}
                {seek && (
                  <>
                    <input
                      type="range"
                      aria-label={"Seek in " + names[track]}
                      min="0"
                      max={duration}
                      step="0.01"
                      value={position}
                      onChange={(e) => seek(+e.target.value)}
                    />
                    {hover !== undefined && (
                      <i
                        className="crosshair"
                        style={{ left: hover * 100 + "%" }}
                      >
                        {track === "mix" && (
                          <time>{clock(hover * duration)}</time>
                        )}
                      </i>
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
        {full && !!chords?.length && (
          <ChordMap chords={chords} duration={duration} seek={seek} />
        )}
      </div>
      {full && (
        <div className="deskFoot">
          <small>Each waveform is scaled to its own peak.</small>
          {!!chords?.length && <small>{chords.length} chord events</small>}
        </div>
      )}
    </div>
  );
}
