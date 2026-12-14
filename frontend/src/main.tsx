import { useEffect, useRef, useState } from "react";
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
import { Song, clock } from "./score";
import { Album, Trace } from "./Art";
import { Signal, Registration } from "./Signal";
import { Session } from "./Session";
import { LyricLanguage, Reanalyze, languageName } from "./Languages";

import { api, RequestError, requestJson } from "./api";

type Notice = {
  message: string;
  upload?: { file: File; mode: string };
};

function App() {
  const [songs, list] = useState<Song[]>([]),
    [active, open] = useState<Song>(),
    [search, query] = useState(""),
    [sort, order] = useState("Recently added"),
    [menu, show] = useState(""),
    [dark, theme] = useState(
      document.documentElement.dataset.theme !== "light",
    ),
    [error, setError] = useState<Notice>(),
    [drag, drop] = useState(false),
    [busy, work] = useState(false),
    [languages, setLanguages] = useState<string[]>([]),
    [mode, chooseMode] = useState("auto"),
    [retry, setRetry] = useState<Song>(),
    [help, info] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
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
    try {
      open(id ? await api("/" + id) : undefined);
      refresh();
      window.scrollTo(0, 0);
    } catch (e) {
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
  const running = songs
    .filter((s) => s.status === "running")
    .map((s) => s.id)
    .join(",");
  useEffect(() => {
    if (!running) return;
    const feeds = running.split(",").map((id) => {
      const feed = new EventSource("/api/songs/" + id + "/events");
      feed.onmessage = (e) => {
        const next: Song = JSON.parse(e.data);
        list((old) => old.map((s) => (s.id === id ? next : s)));
        if (location.hash === "#" + id) {
          if (next.status === "running") open(next);
          else navigate();
        }
        if (next.status !== "running") feed.close();
      };
      feed.onerror = () => {
        feed.close();
        setTimeout(navigate, 1500);
      };
      return feed;
    });
    return () => feeds.forEach((f) => f.close());
  }, [running]);
  async function upload(file?: File, language = mode) {
    if (!file || busy) return;
    if (file.size > 300 * 1024 ** 2) {
      report("File exceeds 300 MB. Choose a smaller recording.");
      return;
    }
    report("");
    work(true);
    const data = new FormData();
    data.append("file", file);
    try {
      const song = await api("?mode=" + language, "POST", data);
      chooseMode("auto");
      location.hash = song.id;
      refresh();
    } catch (e) {
      setError({
        message:
          e instanceof Error ? e.message : "Could not upload the recording.",
        upload:
          e instanceof RequestError && e.retryable
            ? { file, mode: language }
            : undefined,
      });
    } finally {
      work(false);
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
      {error && (
        <div className="toast" role="alert">
          <span>{error.message}</span>
          {error.upload && (
            <button
              className="retryUpload"
              onClick={() => upload(error.upload?.file, error.upload?.mode)}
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
              ChordMap detects the lyric language automatically. Choose a
              specific language, Mixed languages for switching between passages,
              or Instrumental to skip vocals. Change this later from Reanalyze
              in the song menu.
            </p>
            <p>
              Click a chord or word to seek. Use Edit to correct timing and
              text. Chords and key are estimates. Changes inside a word use
              approximate letter positions. Review underlines uncertain matches.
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
              upload(e.dataTransfer.files[0]);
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
                  {busy ? "Uploading…" : "Upload audio"}
                </button>
                <span>or drag and drop</span>
              </div>
              <input
                hidden
                ref={picker}
                type="file"
                accept=".mp3,.wav,.flac,.m4a"
                onChange={(e) => {
                  upload(e.target.files?.[0]);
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
                        {s.tempo ? Math.round(s.tempo) + " BPM" : "—"}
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
                          <span className="statusStage">{s.stage}</span>
                          <span className="statusShort">Analyzing</span>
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
          key={active.id}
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
