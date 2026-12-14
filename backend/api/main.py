"""Single-user local library. Run with exactly one Uvicorn process."""

import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from studio import audio, languages
from studio.run import analyze
from studio.schema import Analysis, Update

BASE = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("CHORDMAP_DATA", BASE.parent / "data" / "library")).resolve()
ROOT.mkdir(exist_ok=True, parents=True)
pool = ThreadPoolExecutor(1)
mutex = threading.RLock()
jobs = {}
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
        db.execute(
            "UPDATE songs SET status='failed',stage='Interrupted. Retry analysis.' WHERE status='running'"
        )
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


def public(row, detail=False):
    original = row.pop("original")
    edits = row.pop("edits")
    row["edited"] = bool(edits)
    if original:
        analysis = json.loads(original)
        row.update(
            key=analysis["key"], tempo=analysis["tempo"], language=analysis["language"]
        )
        # Use the same peaks as the practice player for library previews.
        peaks = analysis["waveform"]
        row["peaks"] = [max(peaks[i : i + 10]) for i in range(0, len(peaks), 10)]
        if detail:
            row["analysis"] = {**analysis, **json.loads(edits or "{}")}
    return row


class Cancelled(Exception):
    pass


def worker(key, token):
    folder = ROOT / key

    def save(status, stage, analysis=None):
        with mutex, database() as db:
            if jobs.get(key) is not token:
                raise Cancelled()
            if analysis:
                db.execute(
                    "UPDATE songs SET original=?,edits=NULL,duration=? WHERE id=?",
                    (analysis.model_dump_json(), analysis.duration, key),
                )
            db.execute(
                "UPDATE songs SET status=?,stage=? WHERE id=?", (status, stage, key)
            )

    try:
        save("running", "Reading recording")
        row = get(key)
        result = analyze(
            folder / ("audio" + row["ext"]),
            folder,
            lambda s: save("running", s),
            mode=row["lyric_mode"],
        )
        save("ready", "Ready", Analysis.model_validate(result))
    except Cancelled:
        pass
    except Exception:
        traceback.print_exc()
        if jobs.get(key) is token:
            save(
                "failed",
                "Analysis failed. Check the audio, FFmpeg and model files, then retry.",
            )
    finally:
        with mutex:
            if jobs.get(key) is token:
                jobs.pop(key)


def enqueue(key, mode):
    with mutex, database() as db:
        jobs[key] = object()
        db.execute(
            "UPDATE songs SET status='running',stage='Queued',lyric_mode=? WHERE id=?",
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
        return [
            public(dict(r))
            for r in db.execute("SELECT * FROM songs ORDER BY added DESC")
        ]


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
                row = public(get(key))
            except HTTPException:
                break
            if last != row:
                yield "data: " + json.dumps(row) + "\n\n"
                last = row
            if row["status"] != "running":
                break
            await asyncio.sleep(0.6)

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
        jobs.pop(key, None)
        db.execute(
            "UPDATE songs SET status=?,stage='Cancelled' WHERE id=?",
            ("ready" if row["original"] else "cancelled", key),
        )
    return public(get(key))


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


@app.delete("/api/songs/{key}")
def delete(key: str):
    with mutex, database() as db:
        get(key)
        jobs.pop(key, None)
        shutil.rmtree(ROOT / key)
        db.execute("DELETE FROM songs WHERE id=?", (key,))
    return {"deleted": True}


if (BASE.parent / "frontend" / "dist").exists():
    app.mount(
        "/",
        StaticFiles(directory=BASE.parent / "frontend" / "dist", html=True),
        name="app",
    )
