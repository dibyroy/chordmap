"""Loopback-only playback for browsers that block file URLs."""

import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .dataset import AUDIO


def viewer(base, name):
    folder = base / "runs" / name
    report = folder / "report.html"
    if not report.is_file():
        raise ValueError(f"Cannot find a report for {name}")
    run = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    audio = {t["file"] for t in run["tracks"]}
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/")
    def index():
        return FileResponse(report)

    @app.get("/{path:path}")
    def recording(path: str):
        file = (base / path).resolve()
        if (
            path not in audio
            or file.suffix.lower() not in AUDIO
            or not file.is_relative_to(base.resolve())
            or not file.is_file()
        ):
            raise HTTPException(status_code=404)
        return FileResponse(file)

    return app
