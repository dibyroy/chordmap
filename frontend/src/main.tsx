import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Upload,
  Moon,
  Sun,
  Search,
  ArrowDownWideNarrow,
  ChevronDown,
  Ellipsis,
  Play,
  Music2,
  X,
  CircleHelp,
  LoaderCircle,
  FilePenLine,
  Trash2,
  RefreshCw,
  Check,
  ChevronLeft,
  TriangleAlert,
} from "lucide-react";
import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./style.css";
import "./studio.css";
import { Song, clock } from "./score";
import { Album, Trace } from "./Art";
import { Signal, Registration } from "./Signal";
import { Session } from "./Session";
import { LyricLanguage, Reanalyze, languageName } from "./Languages";

import { api, RequestError, requestJson } from "./api";

type Notice = {
  message: string;
  upload?: { files: File[]; mode: string };
};

function App() {
  const [songs, list] = useState<Song[]>([]),
    [active, open] = useState<Song>(),
    [revision, revise] = useState(0),
    [search, query] = useState(""),
    [sort, order] = useState("Recently added"),
    [menu, show] = useState(""),
    [dark, theme] = useState(
      document.documentElement.dataset.theme !== "light",
    ),
    [error, setError] = useState<Notice>(),
    [drag, drop] = useState(false),
    [uploading, work] = useState(""),
    [offline, connectionLost] = useState(false),
    [languages, setLanguages] = useState<string[]>([]),
    [mode, chooseMode] = useState("auto"),
    [retry, setRetry] = useState<Song>(),
    [help, info] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const busy = !!uploading;
  const route = useRef(0);
  const waveOrigin = useRef<DOMRect | undefined>(undefined);
  useLayoutEffect(() => {
    const from = waveOrigin.current;
    waveOrigin.current = undefined;
    if (!from || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const wave = document.querySelector(".analysisWave .signal");
    if (!wave) return;
    const to = wave.getBoundingClientRect();
    if (!to.width || !to.height) return;
    // Let the wave move clear of the title before the header appears.
    document
      .querySelector(".progress .songhead")
      ?.animate([{ opacity: 0 }, { opacity: 1 }], {
        delay: 130,
        duration: 360,
        fill: "backwards",
      });
    wave.animate(
      [
        {
          transform: `translate(${from.x - to.x}px, ${from.y - to.y}px) scale(${from.width / to.width}, ${from.height / to.height})`,
          transformOrigin: "0 0",
        },
        { transform: "none", transformOrigin: "0 0" },
      ],
      { duration: 680, easing: "cubic-bezier(.25,.7,.25,1)" },
    );
  }, [active?.id]);
  function report(message: string) {
    setError(message ? { message } : undefined);
  }
  function refresh() {
    api()
      .then(list)
      .catch((e) => report(e.message));
  }
  async function navigate() {
    const id = location.hash.slice(1);
    const ticket = ++route.current;
    try {
      const song = id ? await api("/" + id) : undefined;
      if (ticket !== route.current || location.hash.slice(1) !== id) return;
      if (song?.status === "running")
        waveOrigin.current = document
          .querySelector(".hero .signal")
          ?.getBoundingClientRect();
      open(song);
      refresh();
      window.scrollTo(0, 0);
    } catch (e) {
      if (ticket !== route.current) return;
      location.hash = "";
      report(e instanceof RequestError ? e.message : "Song unavailable.");
    }
  }
  useEffect(() => {
    navigate();
    requestJson("/api/languages")
      .then((codes: string[]) =>
        setLanguages(
          codes.sort((a, b) => languageName(a).localeCompare(languageName(b))),
        ),
      )
      .catch(() =>
        report(
          "Could not load lyric languages. Automatic detection is available.",
        ),
      );
    const close = () => show(""),
      escape = (e: KeyboardEvent) => {
        if (e.key === "Escape") {
          show("");
          info(false);
          report("");
        }
      };
    window.addEventListener("hashchange", navigate);
    window.addEventListener("click", close);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("hashchange", navigate);
      window.removeEventListener("click", close);
      window.removeEventListener("keydown", escape);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.style.removeProperty("background-color");
  }, [dark]);
  useEffect(() => {
    document.title = (active?.title || "Song library") + " · ChordMap";
  }, [active?.title]);
  const running = songs.some((s) => s.status === "running");
  const tracking = active?.status === "running" ? active.id : "";
  // Keep the detail request alive when the last queue item changes to
  // Ready. The list can finish updating before the full sheet arrives.
  const monitor = running || !!tracking;
  const playable = !!active?.analysis;
  const seen = useRef(-1);
  useEffect(() => {
    if (!monitor) {
      connectionLost(false);
      return;
    }
    let disposed = false,
      loading = false,
      polling = false;
    const current = () => !disposed && location.hash === "#" + tracking;
    async function receive(next: Song) {
      if (!current()) return;
      if (next.live) seen.current = next.revision ?? -1;
      const missingFrame =
        !next.live &&
        next.revision !== undefined &&
        next.revision > seen.current;
      if (
        next.status === "running" &&
        (!next.draft || playable) &&
        !missingFrame
      ) {
        open((old) =>
          old?.id === tracking && old.status === "running"
            ? {
                ...old,
                ...next,
                analysis: next.draft ? old.analysis : undefined,
              }
            : old,
        );
      } else if (!loading) {
        loading = true;
        try {
          const detail = await api("/" + tracking);
          if (current()) {
            seen.current = detail.revision ?? -1;
            open((old) =>
              old?.id === tracking &&
              old.status === "running" &&
              (detail.status !== "running" ||
                (detail.revision ?? 0) >= (old.revision ?? 0))
                ? detail
                : old,
            );
          }
        } catch {
          // Retry on the next poll, keeping any playable draft mounted.
        } finally {
          loading = false;
        }
      }
    }
    // Use one stream for the open song. Polling also covers a broken stream,
    // a suspended browser tab and jobs running elsewhere in the queue.
    seen.current = -1;
    const feed = tracking
      ? new EventSource("/api/songs/" + tracking + "/events")
      : null;
    if (feed)
      feed.onmessage = (e) => {
        const next: Song = JSON.parse(e.data);
        if (disposed) return;
        connectionLost(false);
        const { live: _frame, ...summary } = next;
        list((old) => old.map((s) => (s.id === tracking ? summary : s)));
        void receive(next);
        if (next.status !== "running") feed.close();
      };
    async function poll() {
      if (polling) return;
      polling = true;
      try {
        const items: Song[] = await api();
        if (disposed) return;
        connectionLost(false);
        list(items);
        const next = items.find((s) => s.id === tracking);
        if (next) void receive(next);
        else if (tracking && current()) location.hash = "";
      } catch {
        if (!disposed) connectionLost(true);
      } finally {
        polling = false;
      }
    }
    const timer = window.setInterval(poll, 4000);
    window.addEventListener("focus", poll);
    return () => {
      disposed = true;
      feed?.close();
      clearInterval(timer);
      window.removeEventListener("focus", poll);
    };
  }, [monitor, tracking, playable]);
  async function upload(files: File[] = [], language = mode) {
    if (!files.length || busy) return;
    report("");
    const retryable: File[] = [],
      failed: string[] = [];
    // Send files in order so the server can bound the memory used by decoding.
    for (const [i, file] of files.entries()) {
      work(
        files.length > 1
          ? `Uploading ${i + 1} of ${files.length}`
          : "Uploading…",
      );
      try {
        if (file.size > 300 * 1024 ** 2)
          throw new RequestError(
            "File exceeds 300 MB. Choose a smaller recording.",
          );
        const data = new FormData();
        data.append("file", file);
        const song = await api("?mode=" + language, "POST", data);
        if (files.length === 1 && !location.hash) location.hash = song.id;
        refresh();
      } catch (e) {
        const message =
          e instanceof Error ? e.message : "Could not upload the recording.";
        failed.push(files.length === 1 ? message : file.name + " · " + message);
        if (e instanceof RequestError && e.retryable) retryable.push(file);
      }
    }
    work("");
    if (failed.length < files.length) chooseMode("auto");
    if (failed.length) {
      setError({
        message:
          failed.slice(0, 3).join(" · ") +
          (failed.length > 3
            ? " · " + (failed.length - 3) + " more failed"
            : ""),
        upload: retryable.length
          ? { files: retryable, mode: language }
          : undefined,
      });
    }
  }
  async function action(s: Song, op: string, choice?: string) {
    try {
      if (op === "rename") {
        const title = prompt("Song title", s.title)?.trim();
        if (title) await api("/" + s.id, "PATCH", { title });
      } else if (op === "delete") {
        if (
          confirm(
            "Delete “" +
              s.title +
              "” and its audio, analysis and edits from this library?",
          )
        ) {
          await api("/" + s.id, "DELETE");
          location.hash = "";
        }
      } else if (
        op === "retry" &&
        !choice &&
        (s.status === "ready" || s.edited)
      ) {
        setRetry(s);
        return;
      } else if (op === "previous") {
        if (
          !confirm(
            "Switch to the previous sheet and its edits? You can switch back.",
          )
        )
          return;
        const result = await api("/" + s.id + "/previous", "POST");
        if (location.hash === "#" + s.id) {
          open(result);
          revise((value) => value + 1);
        }
        refresh();
        return;
      } else {
        const query = choice ? "?mode=" + choice : "";
        await api("/" + s.id + "/" + op + query, "POST");
      }
      navigate();
    } catch (e) {
      report((e as Error).message);
    }
  }
  function toggle(e: React.MouseEvent, key: string) {
    e.stopPropagation();
    show(menu === key ? "" : key);
  }
  function options(s: Song) {
    return (
      <div className="relative">
        <button
          className="icon"
          aria-label={"Options for " + s.title}
          onClick={(e) => toggle(e, s.id)}
        >
          <Ellipsis />
        </button>
        {menu === s.id && (
          <div className="menu">
            <button onClick={() => action(s, "rename")}>
              <FilePenLine />
              Rename
            </button>
            <button
              onClick={() =>
                action(s, s.status === "running" ? "cancel" : "retry")
              }
            >
              <RefreshCw />
              {s.status === "running" ? "Cancel analysis" : "Reanalyze"}
            </button>
            {s.previous && (
              <button onClick={() => action(s, "previous")}>
                <RefreshCw /> Previous sheet
              </button>
            )}
            <button className="danger" onClick={() => action(s, "delete")}>
              <Trash2 />
              Delete
            </button>
          </div>
        )}
      </div>
    );
  }
  const visible = songs
    .filter((s) =>
      (s.title + " " + (s.artist || ""))
        .toLowerCase()
        .includes(search.toLowerCase()),
    )
    .sort((a, b) =>
      sort === "Title"
        ? a.title.localeCompare(b.title)
        : sort === "Duration"
          ? b.duration - a.duration
          : b.added - a.added,
    );
  return (
    <>
      <header>
        <div className="wrap head">
          <a className="brand" href="#">
            <img width="32" height="32" src="/mark.svg" alt="" />
            ChordMap
          </a>
          {active && (
            <a className="back" href="#">
              <ChevronLeft />
              Library
            </a>
          )}
          <div className="grow" />
          <span className="local">
            <i /> Local mode
          </span>
          <button
            className="icon"
            aria-label="Switch theme"
            title={dark ? "Use light theme" : "Use dark theme"}
            onClick={() => {
              theme(!dark);
              try {
                localStorage.setItem("chordmap.theme", dark ? "light" : "dark");
              } catch {
                // Still switch for this visit if preferences cannot be saved.
              }
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button className="icon" aria-label="Help" onClick={() => info(true)}>
            <CircleHelp />
          </button>
        </div>
      </header>
      {offline && (
        <div className="wrap lost" role="status">
          Reconnecting to ChordMap. Analysis may still be running.
        </div>
      )}
      {error && (
        <div className="toast" role="alert">
          <span>{error.message}</span>
          {error.upload && (
            <button
              className="retryUpload"
              onClick={() => upload(error.upload?.files, error.upload?.mode)}
              disabled={busy}
            >
              Retry upload
            </button>
          )}
          <button aria-label="Dismiss" onClick={() => report("")}>
            <X />
          </button>
        </div>
      )}
      {retry && (
        <Reanalyze
          song={retry}
          options={languages}
          onClose={() => setRetry(undefined)}
          onConfirm={(next) => {
            setRetry(undefined);
            action(retry, "retry", next);
          }}
        />
      )}
      {help && (
        <div className="overlay" onClick={() => info(false)}>
          <article
            className="dialog"
            role="dialog"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              className="icon right"
              aria-label="Close"
              onClick={() => info(false)}
            >
              <X />
            </button>
            <h2>Using ChordMap</h2>
            <p>
              Choose an authorized recording up to 20 minutes or 300 MB. Audio,
              analysis and edits stay on the machine running ChordMap. The first
              run downloads model weights.
            </p>
            <p>
              ChordMap detects the language and spells the original words in
              Roman letters so you can sing along. If the words sound wrong,
              choose Reanalyze and select the language being sung. Use Mixed
              languages for switches between passages or Instrumental to skip
              vocals.
            </p>
            <p>
              Click a chord or word to seek. Use Edit to correct timing and
              text. Chords and key are estimates. Changes inside a word use
              approximate letter positions. Review underlines uncertain matches.
              Use Hear to play a synthesized chord and Preview to hear the
              recording.
            </p>
            <p>
              Grid hides lyrics. Rhythm simplifies the progression for
              accompaniment. Simplify removes bass notes and reduces extensions.
              Review and Edit use the full chord sequence. Play a draft during
              vocal transcription or keep just the chords and add lyrics later
              with Reanalyze.
            </p>
            <p>
              Space plays or pauses. Left and right jump between chords. Press [
              and ] to loop a passage and Escape to clear it. Choose Review to
              step through uncertain chords.
            </p>
            <p>
              Transpose and capo change the sheet only. Export a PDF by choosing
              Save as PDF in the print dialog.
            </p>
            <p>
              Sample recording ·{" "}
              <a
                href="https://freemusicarchive.org/music/Karissa_Hobbs/Age_of_Flowers/09_Lets_Go_Fishin"
                target="_blank"
                rel="noreferrer"
              >
                Let’s Go Fishin’ by Karissa Hobbs
              </a>
              ,{" "}
              <a href="https://creativecommons.org/licenses/by/3.0/">
                CC BY 3.0
              </a>
              , converted to MP3 and automatically transcribed. Instrumentals by
              ChordMap Sessions.
            </p>
          </article>
        </div>
      )}
      {!active ? (
        <main className="wrap library">
          <div
            className={"hero " + (drag ? "drag" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              drop(true);
            }}
            onDragLeave={() => drop(false)}
            onDrop={(e) => {
              e.preventDefault();
              drop(false);
              upload(Array.from(e.dataTransfer.files));
            }}
          >
            <Registration />
            <div className="scope">
              <Signal />
            </div>
            <div className="intro">
              <h1>
                {drag ? "Drop to transcribe" : "Turn audio into a chord sheet"}
              </h1>
              <div className="choose">
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => picker.current?.click()}
                >
                  {busy ? <LoaderCircle className="spin" /> : <Upload />}
                  {uploading || "Upload audio"}
                </button>
                <span>or drop one or more files</span>
              </div>
              <input
                hidden
                ref={picker}
                type="file"
                multiple
                accept=".mp3,.wav,.flac,.m4a"
                onChange={(e) => {
                  upload(Array.from(e.target.files ?? []));
                  e.target.value = "";
                }}
              />
              <div className="uploadOptions">
                <small>MP3 · WAV · FLAC · M4A</small>
                <LyricLanguage
                  options={languages}
                  value={mode}
                  onChange={chooseMode}
                />
              </div>
            </div>
          </div>
          <div className="tools">
            <h2>Library</h2>
            <span className="count">
              {String(songs.length).padStart(2, "0")}
            </span>
            <div className="grow" />
            <label className="search">
              <Search />
              <input
                placeholder="Search songs"
                aria-label="Search songs"
                value={search}
                onChange={(e) => query(e.target.value)}
              />
            </label>
            <div className="relative">
              <button
                className="outline sort"
                aria-label="Sort library"
                onClick={(e) => toggle(e, "sort")}
              >
                <ArrowDownWideNarrow />
                <span>{sort}</span>
                <ChevronDown />
              </button>
              {menu === "sort" && (
                <div className="menu">
                  {["Recently added", "Title", "Duration"].map((s) => (
                    <button key={s} onClick={() => order(s)}>
                      {s}
                      {sort === s && <Check />}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
          <div className="table">
            <div className="grid labels">
              <span>Track</span>
              <span className="preview" />
              <span>Key</span>
              <span>Tempo</span>
              <span>Duration</span>
              <span />
            </div>
            {visible.map((s) => (
              <div className="entry" key={s.id}>
                <a className="grid" href={"#" + s.id}>
                  <div className="track">
                    <div className="relative">
                      <Album song={s} />
                      <span className="hoverplay">
                        <Play fill="white" />
                      </span>
                    </div>
                    <div>
                      <strong>{s.title}</strong>
                      <small>{s.artist || "Unknown artist"}</small>
                    </div>
                  </div>
                  <span className="preview">
                    {s.peaks && <Trace peaks={s.peaks} />}
                  </span>
                  {s.status === "ready" ? (
                    <>
                      <span>
                        <b className="key">{s.key || "—"}</b>
                      </span>
                      <span>
                        {s.tempoRange
                          ? s.tempoRange.join("–") + " BPM"
                          : s.tempo
                            ? Math.round(s.tempo) + " BPM"
                            : "—"}
                      </span>
                    </>
                  ) : (
                    <span className="status">
                      {s.status === "running" ? (
                        <LoaderCircle className="spin" />
                      ) : (
                        <TriangleAlert />
                      )}
                      {s.status === "running" ? (
                        <>
                          <span className="statusStage">
                            {s.draft ? "Play chords · " : ""}
                            {s.stage}
                            {s.through != null
                              ? " · " + clock(s.through)
                              : s.ahead
                                ? " · " + s.ahead + " ahead"
                                : ""}
                          </span>
                          <span className="statusShort">
                            {s.draft ? "Play chords" : "Analyzing"}
                          </span>
                        </>
                      ) : (
                        s.status
                      )}
                    </span>
                  )}
                  <span>{clock(s.duration)}</span>
                </a>
                {options(s)}
              </div>
            ))}
            {!visible.length && (
              <div className="empty">
                <Music2 />
                {search
                  ? "No matching songs"
                  : "Your songs will appear here after upload."}
              </div>
            )}
          </div>
        </main>
      ) : (
        <Session
          key={active.id + revision}
          song={active}
          action={action}
          more={options(active)}
          report={report}
        />
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
