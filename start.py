"""Build and run ChordMap locally on Windows, macOS or Linux."""

from pathlib import Path
from shutil import which
from subprocess import run
import os
import sys

root = Path(__file__).resolve().parent
for cmd in ("npm", "node", "uv", "ffmpeg", "ffprobe"):
    if not which(cmd):
        sys.exit(f"{cmd} is missing. See README.md for installation instructions.")

frontend = root / "frontend"
if not (frontend / "node_modules").is_dir() or "--install" in sys.argv:
    run([which("npm"), "ci"], cwd=frontend, check=True)
run([which("npm"), "run", "build"], cwd=frontend, check=True)
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
run(
    [
        which("uv"),
        "run",
        "--frozen",
        "uvicorn",
        "api.main:app",
        "--host",
        os.getenv("CHORDMAP_HOST", "127.0.0.1"),
        "--port",
        os.getenv("PORT", "3000"),
    ],
    cwd=root / "backend",
    check=True,
)
