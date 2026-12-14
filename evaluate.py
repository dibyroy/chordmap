"""Run the private paired-song evaluator with the backend's pinned environment."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    uv = shutil.which("uv")
    if not uv:
        sys.exit("Install uv first. See README.md.")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    sys.exit(
        subprocess.call(
            [uv, "run", "--frozen", "python", "-m", "evals.paired", *sys.argv[1:]],
            cwd=Path(__file__).resolve().parent / "backend",
        )
    )
