import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { TriangleAlert, RefreshCw, Play, X } from "lucide-react";
import { Album } from "./Art";
import { Practice } from "./Practice";
import { LiveWords } from "./Tracks";
import { AnalysisWave } from "./AnalysisWave";
import { Song, clock } from "./score";

const phases = ["Audio", "Stems", "Chords", "Lyrics", "Sheet"];
function phaseFor(stage: string) {
  if (/separator|separating|saved stems/i.test(stage)) return 1;
  if (/transcribing|aligning english|vocal gaps/i.test(stage)) return 3;
  if (/detecting chords|chordformer|beats/i.test(stage)) return 2;
  if (/chord sheet/i.test(stage)) return 4;
  return 0;
}

function Progress({ song }: { song: Song }) {
  const [time, update] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => update(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const position =
    song.through == null ? null : Math.min(song.through, song.duration);
  return (
    <div className="jobProgress">
      {song.started && (
        <span>{clock(Math.max(0, time / 1000 - song.started))} elapsed</span>
      )}
      {!!song.ahead && <span>{song.ahead} ahead in queue</span>}
      {position == null &&
        !!song.live?.separated &&
        song.live.separated < song.duration && (
          <span>
            Stems through {clock(song.live.separated)} of {clock(song.duration)}
          </span>
        )}
      {position !== null && (
        <>
          <span>
            Vocals through {clock(position)} of {clock(song.duration)}
          </span>
          <progress
            aria-label="Vocal position"
            value={position}
            max={song.duration}
          />
        </>
      )}
    </div>
  );
}

type Props = {
  song: Song;
  more: React.ReactNode;
  action: (s: Song, op: string) => void;
  report: (message: string) => void;
};

// Keep the mix waveform mounted until its transition to the sheet finishes.
export function Session({ song, more, action, report }: Props) {
  const running = song.status === "running";
  const ready = song.status === "ready" && !!song.analysis;
  const [watching, setWatching] = useState(running);
  const [previewing, preview] = useState(false);
  const draft = running && !!song.analysis;
  const listening = draft && previewing;
  const finish = useCallback(() => setWatching(false), []);
  const lastFrame = useRef(song);
  useLayoutEffect(() => {
    if (running) lastFrame.current = song;
  }, [song, running]);
  useLayoutEffect(() => {
    if (!ready) setWatching(running);
    if (!draft) preview(false);
    if (ready && (previewing || song.stage !== "Ready")) setWatching(false);
  }, [running, ready, song.stage, draft, previewing]);
  const forming = ready && watching && !previewing && song.stage === "Ready";
  const scanning = running || forming;
  // Hold the last real progress frame while it dissolves. Otherwise the
  // legend, draft text and elapsed time disappear before the first frame.
  const frame = forming ? lastFrame.current : song;
  const phase = phaseFor(frame.stage);
  const keep = (
    <button
      className="outline"
      title="Finish this sheet without lyrics"
      onClick={() => action(song, "keep-chords")}
    >
      Keep chords only
    </button>
  );
  return (
    <div className={forming ? "session forming" : "session"}>
      {listening && (
        <div className="wrap draftBar">
          <strong role="status">{song.stage}</strong>
          <Progress song={song} />
          <div className="grow" />
          {keep}
          <LiveWords live={song.live} />
        </div>
      )}
      {ready && song.stage.includes("Kept your saved sheet") && (
        <div className="wrap notice" role="status">
          {song.stage}
        </div>
      )}
      {(ready || listening) && (
        <Practice
          song={song}
          original={song.analysis!}
          more={more}
          report={report}
        />
      )}
      {((!ready && !listening) || forming) && (
        <main className="wrap progress" aria-hidden={forming} inert={forming}>
          <div className="songhead">
            <Album song={song} />
            <div>
              <h1>{song.title}</h1>
              <div className="meta">
                {song.artist && <strong>{song.artist}</strong>}
                <span>{clock(song.duration)}</span>
              </div>
            </div>
            <div className="grow" />
            {scanning && (
              <button
                className="outline"
                onClick={() => action(song, "cancel")}
              >
                <X /> Cancel
              </button>
            )}
            {more}
          </div>
          {scanning ? (
            <div className="process listeningRoom">
              <AnalysisWave
                song={frame}
                finish={forming ? finish : undefined}
              />
              <div className="stage">
                <h2 role="status">{frame.stage}</h2>
                <ol className="phases" aria-label="Analysis stages">
                  {phases.map((name, i) => (
                    <li
                      key={name}
                      aria-current={phase === i ? "step" : undefined}
                    >
                      {name}
                    </li>
                  ))}
                </ol>
                <Progress song={frame} />
              </div>
              {frame.analysis && (
                <div className="draftActions">
                  <button className="primary" onClick={() => preview(true)}>
                    <Play /> Play chords now
                  </button>
                  {keep}
                </div>
              )}
              <LiveWords live={frame.live} />
              <div className="processFoot">
                <p>
                  {frame.analysis
                    ? "Draft lyrics may change during alignment. "
                    : ""}
                  You can return to the <a href="#">library</a> while analysis
                  runs.
                </p>
              </div>
            </div>
          ) : (
            <div className="failure">
              <TriangleAlert />
              <h2>
                {song.status === "cancelled"
                  ? "Analysis cancelled"
                  : "Analysis stopped"}
              </h2>
              {song.status !== "cancelled" && <p>{song.stage}</p>}
              <button className="primary" onClick={() => action(song, "retry")}>
                <RefreshCw />
                Try again
              </button>
            </div>
          )}
        </main>
      )}
    </div>
  );
}
