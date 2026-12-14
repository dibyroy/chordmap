import { useCallback, useLayoutEffect, useState } from "react";
import { TriangleAlert, RefreshCw, X } from "lucide-react";
import { Album } from "./Art";
import { Practice } from "./Practice";
import { Signal, Registration } from "./Signal";
import { Song, clock } from "./score";

const phases = ["Audio", "Stems", "Lyrics", "Chords", "Sheet"];
function phaseFor(stage: string) {
  if (/separator|separating/i.test(stage)) return 1;
  if (/transcribing|aligning english/i.test(stage)) return 2;
  if (/detecting chords|beats/i.test(stage)) return 3;
  if (/chord sheet/i.test(stage)) return 4;
  return 0;
}

type Props = {
  song: Song;
  more: React.ReactNode;
  action: (s: Song, op: string) => void;
  report: (message: string) => void;
};

// Keep the live canvas mounted while the finished DOM is measured beneath it.
export function Session({ song, more, action, report }: Props) {
  const running = song.status === "running";
  const ready = song.status === "ready" && !!song.analysis;
  const [watching, setWatching] = useState(running);
  const finish = useCallback(() => setWatching(false), []);
  useLayoutEffect(() => {
    if (!ready) setWatching(running);
    if (song.stage === "Cancelled") setWatching(false);
  }, [running, ready, song.stage]);
  const forming = ready && watching && song.stage !== "Cancelled";
  const scanning = running || forming;
  const phase = phaseFor(song.stage);
  return (
    <div className={forming ? "session forming" : "session"}>
      {ready && (
        <Practice
          song={song}
          original={song.analysis!}
          more={more}
          report={report}
        />
      )}
      {(!ready || forming) && (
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
            <div className="process">
              <div className="scope">
                <Registration />
                <Signal
                  running
                  reveal={forming}
                  onComplete={finish}
                  phase={phase}
                />
              </div>
              <div className="stage">
                <h2 role="status">{song.stage}</h2>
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
                <p>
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
