# Setup and development

## Setup

Use the [quick start](../README.md#run-locally) from the repository root. The launcher installs the frontend dependencies on its first run, builds the interface with Vite, and starts FastAPI with the locked Python dependencies. Press **Ctrl+C** in the terminal to stop the server.

- Install Python 3.11 or 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). If `python` is unavailable, try `py` on Windows or `python3` on macOS.
- Use Node.js 22.12 or newer with npm. After pulling changes, run `python start.py --install` to refresh the frontend dependencies.
- Install [FFmpeg](https://ffmpeg.org/download.html) with `ffprobe` and the `libmp3lame` encoder. The commands `ffmpeg -version` and `ffprobe -version` should both work in the terminal where you start the app.
- Use a modern browser with `Intl.Segmenter` support. Plan for several GB of free storage and at least 8 GB of RAM for short CPU jobs.

### Model downloads and privacy

The bundled examples include prepared chord sheets. Analyzing a new song for the first time downloads the required models. Hybrid Demucs, multilingual faster-whisper small, and the English wav2vec2 model total roughly 1.2 GB. Downloads may take several minutes.

With the default settings, detected or selected Hindi also downloads [Collabora’s Hindi model](https://huggingface.co/collabora/faster-whisper-small-hindi) on first use, about 485 MB. If that fails, ChordMap displays a warning and tries multilingual Whisper. Only English uses the additional word alignment model.

The download hosts receive model requests. ChordMap processes recordings on the machine running the server and keeps audio and analysis there. If you connect to a remote instance, that machine receives the recording. Keep the single-user server on a trusted machine and leave the default loopback address in place for local use.

If model downloads fail, check your connection, then choose **Reanalyze** from the song menu. Keep the model caches for offline use. To back up recordings and edits, stop the app and copy the entire library directory.

## Configuration

Set environment variables before starting the app.

| Variable | Default | Purpose |
| --- | --- | --- |
| `CHORDMAP_MODEL` | `small` | Choose a multilingual faster-whisper model such as `large-v3` or a local directory. ChordMap checks `~/.cache/chordmap/<name>` first. Larger models require more memory and disk space. |
| `CHORDMAP_HINDI` | `1` for `small`, otherwise `0` | Set to `0` to use only the multilingual model. The offline Hindi checkpoint directory is `~/.cache/chordmap/collabora/faster-whisper-small-hindi`. |
| `CHORDMAP_DEVICE` | `cpu` | Choose `mps` for separation on supported Apple hardware or `cuda` with a compatible GPU environment. |
| `CHORDMAP_ASR_DEVICE` | Same as `CHORDMAP_DEVICE` | Override the device for Whisper only. Set to `cuda` with compatible cuBLAS and cuDNN to use the GPU for lyrics while keeping PyTorch on CPU. |
| `CHORDMAP_STEMS` | `1` | Set to `0` to analyze the full mix without separating instruments. |
| `CHORDMAP_ENGINE` | `v22` if the ChordFormer model directory exists, otherwise `v20` | Choose `v20` for the original detector, `v21` for the initial ChordFormer blend, or `v22` for elevenths, moving bass and short chord recovery. Whisper settings are independent. |
| `CHORDMAP_DATA` | `data/library` | Set an absolute path to use a different library directory. |
| `CHORDMAP_SAMPLES` | `1` | Set to `0` before creating a library to start with an empty catalog. |
| `CHORDMAP_HOST` | `127.0.0.1` | Address for the local server. |
| `PORT` | `3000` | Select a different port if the default is busy. |

### Optional ChordFormer setup

Versions 21 and 22 share the same five checkpoints. Put the `.best.sdict` files from the [pinned ChordFormer research release](https://github.com/mwaseemrandhawa/ChordFormer/tree/3da11c078c802b3f5a2ff0f6f8ec184a41537844/cache_data) directly under `data/models/chordformer/` at the repository root. Keep the original names, from `chordformer_head16(1.0,1.0)_s0.best.sdict` through `_s4.best.sdict`. The files total about 368 MB. See [model credits](NOTICES.md). The checkout ignores the weights and the app never fetches them automatically.

Restart the server after changing models. Reanalyze a song to hear it with the new sheet. Existing saved sheets and edits stay in the library. The ChordFormer stage uses the same PyTorch device as separation and runs on CPU with the locked dependencies. ChordMap verifies each SHA-256 before loading weights. If a fold is missing, corrupt or fails to load, the app warns you and uses the original detector. Evaluations reject these fallback results.

### Optional GPU setup

The standard installation uses CPU packages. For CUDA, build the frontend first. In `backend/`, sync the default environment, then install a matching CUDA build of PyTorch and torchaudio. Whisper also needs CTranslate2-compatible cuBLAS and cuDNN libraries.

For a system compatible with CUDA 12.8, one example is

```sh
uv sync --frozen
uv pip install --reinstall torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
```

Set `CHORDMAP_DEVICE` to `cuda` in your shell, then run `uv run --no-sync uvicorn api.main:app --port 3000` from `backend/` to keep those packages in place. Use `uv sync --frozen` to restore the default environment.

## Development

From the repository root, run the backend and frontend checks with

```sh
cd backend
uv sync --frozen --extra dev
uv run --frozen --extra dev pytest -q
cd ../frontend
npm ci
npm test
npm run build
npx playwright install chromium
npm run e2e
```

For frontend hot reload, run `npm run dev` in `frontend/` with the backend listening on port 3000.

Browser tests start an isolated API on port 3098. Build the frontend first. The checked-in screenshot baseline uses Linux Chromium. Set `CHROMIUM` to an installed Chromium executable to override the browser. Set `AUDIO_E2E=1` for additional tests that analyze audio and exercise uploads, caching, cancellation, and retries.

## Evaluate the recognizer

The [paired evaluation guide](PAIRED_EVAL.md) covers the built-in Cedar Trail example, preparing reference charts, comparing runs, and keeping a separate test set. Private recordings, charts, predictions, and reports under `data/eval/` are excluded from Git. The [recognition results](ACCURACY.md) explain what the measurements can establish.

The older experimental pipeline and evaluation dashboard use different dependencies and may call external services. Keep private material out of those entry points.

[Back to ChordMap](../README.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [Credits and licenses](NOTICES.md)
