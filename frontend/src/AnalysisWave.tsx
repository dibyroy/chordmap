import { useState, type CSSProperties } from "react";
import { Registration, Signal } from "./Signal";
import { lanes, names, Trace } from "./Tracks";
import { clock, type Song, type Track } from "./score";
import { colors } from "./waveField";
import "./analysisWave.css";

export function AnalysisWave({
  song,
  finish,
}: {
  song: Song;
  finish?: () => void;
}) {
  const [focus, highlight] = useState<Track>();
  const live = song.live;
  const tracks = live?.tracks ?? song.analysis?.tracks;
  const mix = tracks?.mix;
  const duration = live?.duration ?? song.duration;
  const separated = live?.separated ?? 0;
  const through =
    song.through ?? (separated > 0 && separated < duration ? separated : null);
  const selected = focus && tracks?.[focus]?.length ? focus : undefined;
  return (
    <div className="analysisWave">
      <div className="scope">
        <Registration />
        {mix?.length ? (
          <div className="mixShadow" aria-hidden>
            <Trace values={mix} bins={mix.length / 2} />
          </div>
        ) : null}
        <Signal
          running
          tracks={tracks}
          focus={selected}
          reveal={!!finish}
          onComplete={finish}
        />
        {through != null && duration > 0 && (
          <div
            className="scanCursor"
            style={{ left: Math.min(100, (100 * through) / duration) + "%" }}
            aria-hidden
          >
            <time
              style={{
                transform: "translateX(" + (-100 * through) / duration + "%)",
              }}
            >
              {clock(through)}
            </time>
          </div>
        )}
      </div>
      <div className="waveLegend" role="group" aria-label="Highlight waveform">
        {lanes
          .filter((t) => t === "mix" || !live?.mixOnly)
          .map((t) => (
            <button
              key={t}
              disabled={!tracks?.[t]?.length}
              aria-pressed={t === selected}
              title={"Highlight " + names[t] + " waveform"}
              onClick={() => highlight(t === selected ? undefined : t)}
              style={
                {
                  "--dark-tone": colors.dark[t],
                  "--light-tone": colors.light[t],
                } as CSSProperties
              }
            >
              <i />
              {names[t]}
            </button>
          ))}
      </div>
    </div>
  );
}
