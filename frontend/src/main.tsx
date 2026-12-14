import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Upload,
  HardDrive,
  Moon,
  Sun,
  Search,
  ArrowDownWideNarrow,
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
  Library,
  TriangleAlert,
} from "lucide-react";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/manrope";
import "./style.css";
import { Song, clock } from "./score";
import { HeroArt, Album } from "./Art";
import { Practice } from "./Practice";

export async function api(path = "", method = "GET", body?: FormData | object) {
  const response = await fetch("/api/songs" + path, {
    method,
    headers:
      body instanceof FormData ? {} : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Could not save. Check the values and try again.",
    );
  return result;
}
function App() {
  const [songs, list] = useState<Song[]>([]),
    [active, open] = useState<Song>(),
    [search, query] = useState(""),
    [sort, order] = useState("Recently added"),
    [menu, show] = useState(""),
    [dark, theme] = useState(localStorage.theme === "dark"),
    [error, report] = useState(""),
    [drag, drop] = useState(false),
    [busy, work] = useState(false),
    [help, info] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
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
    } catch {
      location.hash = "";
      report("Song unavailable.");
    }
  }
  useEffect(() => {
    navigate();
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
    localStorage.theme = dark ? "dark" : "light";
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
  async function upload(file?: File) {
    if (!file || busy) return;
    report("");
    work(true);
    const data = new FormData();
    data.append("file", file);
    try {
      const song = await api("", "POST", data);
      location.hash = song.id;
      refresh();
    } catch (e) {
      report((e as Error).message);
    } finally {
      work(false);
    }
  }
  async function action(s: Song, op: string) {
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
        op !== "retry" ||
        (!s.analysis && !s.edited) ||
        confirm("Replace the transcription and all edits with a new analysis?")
      ) {
        await api("/" + s.id + "/" + op, "POST");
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
                action(
                  { ...s, edited: true },
                  s.status === "running" ? "cancel" : "retry",
                )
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
            <span>
              <AudioLines strokeWidth={2.6} />
            </span>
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
            <HardDrive />
            Local storage
          </span>
          <button
            className="icon"
            aria-label="Switch theme"
            onClick={() => theme(!dark)}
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
          {error}
          <button aria-label="Dismiss" onClick={() => report("")}>
            <X />
          </button>
        </div>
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
            <HeroArt />
            <div className="intro">
              <h1>
                Turn songs into
                <br />
                chord sheets<span>.</span>
              </h1>
              <p>Get chords and lyrics synced to your recording.</p>
              <div className="choose">
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => picker.current?.click()}
                >
                  {busy ? <LoaderCircle className="spin" /> : <Upload />}
                  {busy ? "Uploading…" : "Upload song"}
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
              <small>MP3, WAV, M4A, FLAC</small>
            </div>
          </div>
          <div className="tools">
            <h2>Song library</h2>
            <span className="count">{songs.length}</span>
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
              <span>Song</span>
              <span>Key</span>
              <span>Tempo</span>
              <span>Duration</span>
              <span>Added</span>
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
                      {s.status === "running" ? s.stage : s.status}
                    </span>
                  )}
                  <span>{clock(s.duration)}</span>
                  <span>
                    {s.sample
                      ? "Sample"
                      : new Date(s.added * 1000).toLocaleDateString(undefined, {
                          month: "short",
                          day: "numeric",
                        })}
                  </span>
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
      ) : active.status === "ready" && active.analysis ? (
        <Practice
          key={active.id}
          song={active}
          original={active.analysis}
          more={options(active)}
          report={report}
        />
      ) : (
        <main className="wrap progress">
          <Album song={active} />
          <h2>{active.title}</h2>
          <p>{active.artist}</p>
          <h3>
            {active.status === "running" ? (
              <LoaderCircle className="spin" />
            ) : (
              <TriangleAlert />
            )}
            {active.stage}
          </h3>
          {active.status === "running" && (
            <p>You can browse your library while analysis runs.</p>
          )}
          <div className="tools">
            <a href="#" className="outline">
              <Library /> Library
            </a>
            <button
              className="outline"
              onClick={() =>
                action(active, active.status === "running" ? "cancel" : "retry")
              }
            >
              {active.status === "running" ? "Cancel" : "Try again"}
            </button>
            {options(active)}
          </div>
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
