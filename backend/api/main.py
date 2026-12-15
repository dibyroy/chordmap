"""Single-user local library. Run with exactly one Uvicorn process."""

import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from studio import audio, languages
from studio.romanize import display_words
from studio.run import Cancelled, analyze
from studio.schema import Analysis, Update
from . import stems

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("CHORDMAP_DATA", BASE.parent / "data" / "library")).resolve()
ROOT.mkdir(exist_ok=True, parents=True)
pool = ThreadPoolExecutor(1)
mutex = threading.RLock()

@dataclass
class Job:
    mode: str
    stage: str = "Queued"
    started: float = field(default_factory=time.time)
    through: float | None = None
    draft: Analysis | None = None
    live: dict = field(default_factory=dict)
    revision: int = 0


jobs: dict[str, Job] = {}
app = FastAPI(title="ChordMap")


@contextmanager
def database():
    db = sqlite3.connect(ROOT / "catalog.db", timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with database() as db:
        fresh = not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='songs'"
        ).fetchone()
        db.execute("""CREATE TABLE IF NOT EXISTS songs(
            id TEXT PRIMARY KEY,title TEXT,artist TEXT,duration REAL,added REAL,ext TEXT,
            artwork INTEGER,sample TEXT,status TEXT,stage TEXT,original TEXT,edits TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS previous_sheet(
            id TEXT PRIMARY KEY, original TEXT NOT NULL, edits TEXT, lyric_mode TEXT)""")
        db.execute("""UPDATE songs SET
            status=CASE WHEN original IS NULL THEN 'failed' ELSE 'ready' END,
            stage=CASE WHEN original IS NULL THEN 'Interrupted. Retry analysis.'
              ELSE 'Interrupted. Kept your saved sheet.' END
            WHERE status='running'""")
        if "lyric_mode" not in {
            c["name"] for c in db.execute("PRAGMA table_info(songs)")
        }:
            db.execute(
                "ALTER TABLE songs ADD COLUMN lyric_mode TEXT NOT NULL DEFAULT 'auto'"
            )
        if fresh and os.getenv("CHORDMAP_SAMPLES", "1") == "1":
            for i, name in enumerate(["fishin", "cedar", "afterglow"]):
                file = BASE / "samples" / (name + ".mp3")
                if not file.exists() or not file.with_suffix(".json").exists():
                    continue
                key = hashlib.sha256(file.read_bytes()).hexdigest()
                folder = ROOT / key
                folder.mkdir(exist_ok=True)
                shutil.copy(file, folder / "audio.mp3")
                title, artist, _, _ = audio.probe(file)
                analysis = Analysis.model_validate_json(
                    file.with_suffix(".json").read_bytes()
                )
                db.execute(
                    "INSERT INTO songs VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL,'auto')",
                    (
                        key,
                        title,
                        artist,
                        analysis.duration,
                        time.time() - i,
                        ".mp3",
                        0,
                        name,
                        "ready",
                        "Ready",
                        analysis.model_dump_json(),
                    ),
                )


initialize()


@app.middleware("http")
async def same_site(request: Request, call_next):
    if request.headers.get("sec-fetch-site") == "cross-site":
        return PlainTextResponse("Local requests only", 403)
    return await call_next(request)


def get(key):
    with database() as db:
        row = db.execute("SELECT * FROM songs WHERE id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "Song not found")
        return dict(row)


def public(row, detail=False, feed=False):
    original = row.pop("original")
    edits = row.pop("edits")
    row["edited"] = bool(edits)
    if row["status"] == "running":
        with mutex:
            job = jobs.get(row["id"])
            if job:
                row.update(
                    stage=job.stage,
                    started=job.started,
                    through=job.through,
                    lyric_mode=job.mode,
                    draft=job.draft is not None,
                    ahead=list(jobs).index(row["id"]),
                    revision=job.revision,
                )
                if detail or feed:
                    row["live"] = job.live
                if detail and job.draft is not None:
                    row["analysis"] = job.draft.model_dump()
                    row["stems"] = (ROOT / row["id"] / "stems.wav").is_file()
        return row
    if detail:
        with database() as db:
            row["previous"] = db.execute(
                "SELECT 1 FROM previous_sheet WHERE id=?", (row["id"],)
            ).fetchone() is not None
    if original:
        analysis = json.loads(original)
        row.update(
            key=analysis["key"], tempo=analysis["tempo"], language=analysis["language"]
        )
        if analysis.get("tempoMap"):
            bpms = [s["bpm"] for s in analysis["tempoMap"]]
            row["tempoRange"] = [min(bpms), max(bpms)]
        # Use the same peaks as the practice player for library previews.
        peaks = analysis["waveform"]
        row["peaks"] = [max(peaks[i : i + 10]) for i in range(0, len(peaks), 10)]
        if detail:
            row["analysis"] = {**analysis, **json.loads(edits or "{}")}
            # Render older sheets and edits without rewriting stored originals.
            display_words(row["analysis"]["words"], analysis["language"])
            row["stems"] = (ROOT / row["id"] / "stems.wav").is_file()
    return row


def replace_sheet(db, key, analysis, mode):
    # Replace the previous snapshot only when the replacement is valid.
    db.execute(
        """INSERT OR REPLACE INTO previous_sheet
           SELECT id, original, edits, lyric_mode FROM songs
           WHERE id=? AND original IS NOT NULL""", (key,)
    )
    db.execute(
        """UPDATE songs SET original=?, edits=NULL, duration=?, lyric_mode=?,
           status='ready', stage='Ready' WHERE id=?""",
        (analysis.model_dump_json(), analysis.duration, mode, key),
    )


def worker(key, token):
    folder = ROOT / key

    def checkpoint(stage, through=None):
        # Progress is ephemeral, just like the live waveform. A polling
        # reader must never be able to abort transcription by locking a write.
        with mutex:
            if jobs.get(key) is not token:
                raise Cancelled()
            token.stage = stage
            token.through = through

    def live(update):
        # Replace snapshots instead of mutating values held by an SSE reader.
        with mutex:
            if jobs.get(key) is not token:
                raise Cancelled()
            token.live = {**token.live, **update}
            token.revision += 1

    def preview(data):
        draft = Analysis.model_validate(data)
        with mutex:
            if jobs.get(key) is not token:
                raise Cancelled()
            token.draft = draft

    try:
        checkpoint("Reading recording")
        row = get(key)
        result = analyze(
            folder / ("audio" + row["ext"]),
            folder,
            checkpoint,
            mode=token.mode,
            preview=preview,
            progress=checkpoint,
            live=live,
        )
        analysis = Analysis.model_validate(result)
        with mutex, database() as db:
            if jobs.get(key) is not token:
                raise Cancelled()
            if row["original"] and analysis.config.endswith(":fallback"):
                db.execute(
                    "UPDATE songs SET status='ready',stage=? WHERE id=?",
                    ("A model failed. Kept your saved sheet.", key),
                )
            else:
                replace_sheet(db, key, analysis, token.mode)
    except Cancelled:
        pass
    except Exception:
        traceback.print_exc()
        with mutex, database() as db:
            if jobs.get(key) is token:
                db.execute("""UPDATE songs SET
                    status=CASE WHEN original IS NULL THEN 'failed' ELSE 'ready' END,
                    stage=CASE WHEN original IS NULL THEN 'Analysis failed. Check the audio and retry.'
                    ELSE 'Analysis failed. Kept your saved sheet.' END WHERE id=?""", (key,))
    finally:
        with mutex:
            if jobs.get(key) is token:
                jobs.pop(key)


def enqueue(key, mode):
    with mutex, database() as db:
        jobs[key] = Job(mode)
        db.execute(
            """UPDATE songs SET status='running',stage='Queued',
               lyric_mode=CASE WHEN original IS NULL THEN ? ELSE lyric_mode END WHERE id=?""",
            (mode, key),
        )
        db.commit()
        pool.submit(worker, key, jobs[key])
    return public(get(key))


@app.get("/api/languages")
def language_options():
    return languages.CODES


def check_mode(mode):
    if mode not in languages.MODES:
        raise HTTPException(422, "Choose a supported lyric language.")


@app.get("/api/songs")
def library():
    with database() as db:
        rows = db.execute("SELECT * FROM songs ORDER BY added DESC").fetchall()
    # Release the read transaction before public() takes the job mutex.
    return [public(dict(r)) for r in rows]


@app.post("/api/songs")
def upload(file: UploadFile, mode: str = "auto"):
    check_mode(mode)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".mp3", ".wav", ".flac", ".m4a"}:
        raise HTTPException(415, "Use an MP3, WAV, FLAC or M4A file.")
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        src = Path(tmp) / ("audio" + ext)
        with src.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                if out.tell() + len(chunk) > 300 * 1024**2:
                    raise HTTPException(413, "File exceeds 300 MB.")
                digest.update(chunk)
                out.write(chunk)
        try:
            title, artist, duration, art = audio.probe(src)
        except ValueError as err:
            raise HTTPException(422, str(err))
        if art:
            try:
                audio.ffmpeg(
                    src,
                    "-an",
                    "-frames:v",
                    1,
                    "-vf",
                    "scale=384:384:force_original_aspect_ratio=decrease",
                    Path(tmp) / "cover.jpg",
                )
            except Exception:
                art = False
            art = art and (Path(tmp) / "cover.jpg").is_file()
        if ext != ".mp3":
            try:
                audio.ffmpeg(
                    src,
                    "-vn",
                    "-t",
                    audio.LIMIT,
                    "-b:a",
                    "192k",
                    Path(tmp) / "play.mp3",
                )
            except Exception:
                raise HTTPException(422, "Unable to decode this recording.")
        key = digest.hexdigest()
        with mutex, database() as db:
            existing = db.execute("SELECT * FROM songs WHERE id=?", (key,)).fetchone()
            if existing:
                if existing["lyric_mode"] != mode and (
                    existing["edits"] or existing["status"] == "running"
                ):
                    raise HTTPException(
                        409,
                        "Song already in the library. Use Reanalyze to change its lyric language.",
                    )
                if (
                    existing["status"] in ("failed", "cancelled")
                    and not existing["original"]
                ):
                    return enqueue(key, mode)
                if (
                    existing["status"] == "ready"
                    and not existing["edits"]
                    and json.loads(existing["original"])["config"] != audio.config(mode)
                ):
                    return enqueue(key, mode)
                return public(dict(existing))
            if (ROOT / key).exists():
                # Preserve any orphan from an interrupted catalog insertion.
                (ROOT / key).rename(ROOT / (key + ".orphan-" + str(time.time_ns())))
            shutil.move(tmp, str(ROOT / key))
            db.execute(
                "INSERT INTO songs VALUES(?,?,?,?,?,?,?,NULL,'running','Queued',NULL,NULL,?)",
                (
                    key,
                    (title or Path(file.filename).stem)[:200],
                    artist,
                    duration,
                    time.time(),
                    ext,
                    int(art),
                    mode,
                ),
            )
            db.commit()
            return enqueue(key, mode)


@app.get("/api/songs/{key}")
def song(key: str):
    return public(get(key), True)


@app.get("/api/songs/{key}/events")
async def events(key: str):
    async def stream():
        last = None
        while True:
            try:
                row = public(get(key), feed=True)
            except HTTPException:
                break
            if last != row:
                yield "data: " + json.dumps(row) + "\n\n"
                last = row
            if row["status"] != "running":
                break
            await asyncio.sleep(0.35)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@app.get("/api/songs/{key}/audio")
def playback(key: str):
    row = get(key)
    return FileResponse(
        ROOT / key / ("audio.mp3" if row["ext"] == ".mp3" else "play.mp3")
    )


@app.get("/api/songs/{key}/stem/{track}")
def solo(key: str, track: str, request: Request):
    get(key)
    return stems.stream(ROOT / key / "stems.wav", track, request.headers.get("range"))


@app.get("/api/songs/{key}/cover")
def artwork(key: str):
    if not get(key)["artwork"]:
        raise HTTPException(404)
    return FileResponse(ROOT / key / "cover.jpg")


@app.post("/api/songs/{key}/retry")
def retry(key: str, mode: str | None = None):
    with mutex:
        row = get(key)
        if row["status"] == "running":
            raise HTTPException(409, "Already running")
        if mode is None:
            mode = row["lyric_mode"]
        check_mode(mode)
        return enqueue(key, mode)


@app.post("/api/songs/{key}/cancel")
def cancel(key: str):
    with mutex, database() as db:
        row = get(key)
        if row["status"] != "running":
            return public(row)
        jobs.pop(key, None)
        db.execute(
            "UPDATE songs SET status=?,stage='Cancelled' WHERE id=?",
            ("ready" if row["original"] else "cancelled", key),
        )
    return public(get(key))


@app.post("/api/songs/{key}/keep-chords")
def keep_chords(key: str):
    with mutex, database() as db:
        job = jobs.get(key)
        if not job or not job.draft or get(key)["status"] != "running":
            raise HTTPException(409, "The chord preview is no longer active.")
        config = audio.config("instrumental")
        if job.draft.config.endswith(":fallback"):
            config += ":fallback"
        draft = job.draft.model_copy(update={"config": config})
        replace_sheet(db, key, draft, "instrumental")
        db.commit()
        jobs.pop(key)
    return song(key)


@app.post("/api/songs/{key}/previous")
def previous(key: str):
    with mutex, database() as db:
        current = get(key)
        old = db.execute("SELECT * FROM previous_sheet WHERE id=?", (key,)).fetchone()
        if not old or current["status"] != "ready":
            raise HTTPException(409, "No previous sheet is available right now.")
        replace_sheet(db, key, Analysis.model_validate_json(old["original"]), old["lyric_mode"])
        db.execute("UPDATE songs SET edits=? WHERE id=?", (old["edits"], key))
    return song(key)


@app.patch("/api/songs/{key}")
def update(key: str, data: Update):
    with mutex, database() as db:
        row = get(key)
        if data.title:
            db.execute("UPDATE songs SET title=? WHERE id=?", (data.title, key))
        if data.score or data.restore:
            if row["status"] != "ready":
                raise HTTPException(409, "Song not ready")
            if data.score and any(
                e.start > row["duration"]
                or getattr(e, "end", 0) > row["duration"] + 0.001
                for seq in (data.score.words, data.score.chords, data.score.sections)
                for e in seq
            ):
                raise HTTPException(422, "Stay within the recording.")
            db.execute(
                "UPDATE songs SET edits=? WHERE id=?",
                (None if data.restore else data.score.model_dump_json(), key),
            )
    return song(key)


def remove_song_files(folder: Path):
    try:
        shutil.rmtree(folder)
    except PermissionError:
        # OneDrive can mark the app-created directory as read-only on
        # Windows. Retry only the final rmdir after every file is gone.
        if (
            os.name != "nt"
            or folder.is_symlink()
            or folder.resolve() != folder
            or not (folder.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)
            or any(folder.iterdir())
        ):
            raise
        folder.chmod(stat.S_IWRITE)
        folder.rmdir()


@app.delete("/api/songs/{key}")
def delete(key: str):
    with mutex, database() as db:
        get(key)
        jobs.pop(key, None)
        remove_song_files(ROOT / key)
        db.execute("DELETE FROM previous_sheet WHERE id=?", (key,))
        db.execute("DELETE FROM songs WHERE id=?", (key,))
    return {"deleted": True}


frontend = Path(os.getenv("CHORDMAP_FRONTEND", BASE.parent / "frontend" / "dist"))
if frontend.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=frontend, html=True),
        name="app",
    )
