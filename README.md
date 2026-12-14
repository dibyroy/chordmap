# ChordMap

Upload a recording and practice from an editable, time-synced chord sheet. The app runs on your computer. No account, API key or paid model service is needed.

Version 11 adds an optional lyric language selector, a specialist Hindi speech model, mixed-language and instrumental modes, and more conservative chord detection with weak accompaniment. See [the Hindi song checks](docs/ACCURACY.md) for results and limitations.

Version 10 tracks changes above a sustained bass note and checks repeated passages against the recording. On one full-band development song, exact chord matches near the same printed words rose from 8 to 29 out of 61. Lyrics word error against that chart fell from 20.3% to 10.3%. Results on 62 reserved GuitarSet performances stayed at 38.47% exact with separation off. See [the evaluation](docs/ACCURACY.md) for methods, caveats and tests.

## Run

Install **Python 3.11 or 3.12**, [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 22.12+ with npm, and [FFmpeg](https://ffmpeg.org/download.html) with ffprobe and libmp3lame on PATH. From this checkout run

```sh
python start.py
```

Open [localhost:3000](http://127.0.0.1:3000). The launcher installs frontend dependencies on first run, builds Vite and starts FastAPI with the frozen uv environment. Run `python start.py --install` to refresh npm dependencies after a pull. Stop with Ctrl+C. On macOS use `python3` and on Windows `py` if needed. The CPU build was exercised on Linux x86-64. Windows x64 and Apple Silicon are intended targets, untested here. Use a modern browser with Intl.Segmenter.

Allow several GB of free disk and at least 8 GB of RAM for short CPU jobs. First inference downloads Hybrid Demucs, multilingual faster-whisper small and, for English, wav2vec2 weights (roughly 1.2 GB together). Downloads may take minutes. Audio and words stay on the machine **running the server**. A remote preview uses the remote machine. Do not expose this single-user server to an untrusted network.

## The workspace

ChordMap opens in dark mode. Use the sun or moon in the header to change themes. The new interface remembers explicit choices on this browser. The library and player use waveform peaks from the original audio. The animated field above the upload button is a visual motif.

During processing, the current stage follows the audio worker. When the analysis arrives, the points move into the positions of the detected chords and lyrics. Click, scroll or press a key to skip the transition. The system’s reduced-motion preference keeps the field still and opens the sheet immediately. Opening a saved result is always immediate.

The practice sheet uses Geist Mono, with system fallbacks for other scripts. On small screens, section labels move above the lines. An amber dot next to Review indicates that there are analysis warnings. Choose Review for details. Model failures also appear directly on the sheet.

## Lyrics and instrumentals

Leave Lyrics on **Auto-detect** for a new song. If you know the language, choose it before upload or use **Reanalyze** from the song menu later. Choosing Hindi can help when a song is mistaken for Urdu or English. **Mixed languages** checks the language separately in each passage. It may miss short switches within a line. **Instrumental** skips lyric recognition. The selector resets to Auto after upload. Reanalysis replaces existing corrections, so export them first.

With the default model, detected or selected Hindi downloads [Collabora’s Hindi checkpoint](https://huggingface.co/collabora/faster-whisper-small-hindi) on first use (about 485 MB). The host receives a model download request. Inference runs locally. If loading fails, the app warns and tries the multilingual model. Hindi word times come from Whisper and vocal onsets. Additional forced alignment is available only for English. Automatic language choice, spelling and chord quality can require correction, especially with overlapping voices or thin accompaniment.

## Practice

- Start with one of three bundled recordings or drop an authorized MP3, FLAC, WAV or M4A onto the upload area. Limits are 20 minutes and 300 MB. Large recordings use much more memory. Jobs run one at a time. The library remains available during analysis.
- Click words or chords to seek. A chord opens guitar shapes. Use Space with focus on the page, the waveform, speed control and loop buttons to practice. Section names seek to the section. A dash in an instrumental row means sustain. If meter is unclear, bars group four detected beats for readability.
- Transpose changes the chart. Capo subtracts semitones from those shapes. Neither changes the recording. Review marks ambiguous template matches, low ASR probabilities and estimated timings. A similarity of 0.9 is **not** a 90% correctness guarantee.
- Edit works on the original sounding chords. Select a detected chord to see two other local matches. Choose one to fill the chord field, listen to the original with Preview, then Apply. The suggestions keep the detected timestamp. Changing the timing invalidates those suggestions.
- Select a word, section or chord, or seek to a gap and add lyrics or a chord. Apply saves locally. Preview plays from just before the proposed time. Changing a line's word count evenly estimates new timings within that line. Undo/redo lasts for the current session. Restore reloads machine analysis.
- New uploads use the new model automatically. To update a saved song choose Reanalyze. Export any corrections first because a successful reanalysis replaces the previous analysis and edits.
- Export text, ChordPro, JSON, enhanced LRC or use Print / PDF and select Save as PDF. JSON contains the current canonical analysis and separate display settings. LRC players vary in support for word tags. Text alignment assumes a Unicode-aware monospace viewer.
- Use recordings you have permission to analyze. Keep copyrighted audio and lyrics for authorized use only.

## Configuration

Set environment variables before launch. Defaults are suitable for CPU.

| Variable | Purpose |
| --- | --- |
| CHORDMAP_MODEL | Multilingual `small` by default. Try `large-v3` with enough memory and disk, or supply a local faster-whisper directory. A model in `~/.cache/chordmap/<name>` takes precedence over a Hugging Face download. |
| CHORDMAP_HINDI | Set to `0` to use only the configured multilingual model. Enabled by default for `small`. Set to `1` to enable it for another model. The offline checkpoint directory is `~/.cache/chordmap/collabora/faster-whisper-small-hindi`. |
| CHORDMAP_DEVICE | `cpu` by default. `mps` tries Metal for separation only. `cuda` needs matching CUDA-enabled torch and torchaudio 2.8 plus CTranslate2-compatible cuBLAS and cuDNN. |
| CHORDMAP_STEMS | `0` disables separation for a mix-only comparison. |
| CHORDMAP_DATA | Library directory, default `data/library`. Back up this whole folder with the app stopped. |
| CHORDMAP_SAMPLES | Set to `0` before creating the library for an empty catalog. |
| PORT | Default 3000. CHORDMAP_HOST defaults to 127.0.0.1. |

For CUDA, build the frontend first. In backend, sync the CPU environment, then install a supported CUDA build into that environment, for example `uv pip install --reinstall torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128`. Set CHORDMAP_DEVICE=cuda and start with `uv run --no-sync uvicorn api.main:app --port 3000` to avoid reinstalling CPU wheels. CUDA and MPS are unverified. Revert with `uv sync --frozen`. If downloads fail, check the network and cache, then choose Reanalyze. Keep the model cache when moving offline.

## Evaluate your own recordings

Pair authorized MP3s with Ultimate Guitar printouts or plain text charts. Run from the repository root. PDF input needs Poppler's `pdftotext`.

```sh
python evaluate.py init
# Put one MP3 and one chart in each data/eval/dev/<song>/ folder.
python evaluate.py check
python evaluate.py run --name baseline
python evaluate.py view baseline
```

Open [the local report](http://127.0.0.1:3741/). Try `python evaluate.py demo --name cedar` with `python evaluate.py view cedar` to use the built-in timed example. See the [paired evaluation guide](docs/PAIRED_EVAL.md) for comparing runs, Hindi references, capo settings and a separate test set. Recordings, charts, predictions and reports under `data/eval/` stay out of Git.

## Development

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

Set `CHROMIUM` to an installed Chromium executable to override Playwright's browser. Set `AUDIO_E2E=1` for an additional real MP3 upload, cancellation, retry, inference, cache and delete test. Browser tests start an isolated API on port 3098. The visual baseline is Linux Chromium. Rebuild the frontend before running the browser tests. Development hot reload uses `npm run dev` with the backend on 3000.

See [architecture and limitations](docs/ARCHITECTURE.md), [measurements](docs/EVALUATION.md) and [third-party notices](docs/NOTICES.md). The earlier research notebook, pipeline and eval dashboard remain for historical reference. They are outside the app, require different optional dependencies and can call external services. Do not use those entry points with private material.
