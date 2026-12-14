# Evaluation

Measurements from this checkout on a Linux CPU container (2 CPU quota, 8 GiB, cached models, no GPU). Analysis seconds exclude model downloads and include inference, with some concurrent test workloads. Timings will vary. This is a small engineering evaluation.

## Full MP3 pipeline

Run from backend with the frozen environment and default models.

```sh
uv run --frozen python -m studio.evaluate
uv run --frozen python -m studio.evaluate --digits
uv run --frozen python -m studio.evaluate --stress
```

The first two synthesize a 14.25 s exercise, encode an actual MP3 and run FFmpeg, four-stem separation, transcription gating, chord recognition and structure. The chart contains C, Am, Fmaj7, G7, D/F#, Bm7, two 375 ms changes, D and silence. The nominal beat period changes from 500 to 375 ms. The second overlays nine independently timed, trimmed [FSDD](https://github.com/Jakobovski/free-spoken-digit-dataset) recordings of spoken digits. No recording or reference is sent to a model service.

| Input | Exact | Root | Quality | Change MAE | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Instrumental | 96.96% | 96.96% | 96.96% | 49.9 ms | 25.97 |
| With spoken words | 95.51% | 95.51% | 95.51% | 73.6 ms | 50.23 |

Both returned nine changes for nine reference changes. The instrumental returned zero words. With speech, normalized WER was 0/9 and mean absolute matched-word start error was 105.6 ms against clip placement. Four of five within-word changes fell within the matching recognized word and 200 ms of the reference change. This is a small **speech** control. The onset refinement reduced start error from 141.1 ms on this control. It cannot establish accuracy on sung lyrics.

The packaged, unedited result for Karissa Hobbs's 132.99 s recording took 129.8 s and yielded 45 chord events and 117 word tokens, 91 with forced alignment, 21 estimated and five with Whisper timing. No independent singing annotation was available, so no WER or chord accuracy is claimed. Expect omissions, including possible ad-libs in instrumental sections. The other two recordings are generated compositions. Cedar Trail produced D Bm G A three times at 89.1 BPM (reference 88). Afterglow produced Am F C G four times at 103.4 BPM (reference 104). Both returned no words. Reanalyze any of them from the library. Regenerate the originals with `uv run --frozen python -m studio.examples`.

## Real guitar recordings

[Music and Audio Research Lab GuitarSet](https://zenodo.org/records/3371780), original mono microphone comping performances, evaluated without stems to isolate the chord provider. The first five were development tracks. The next five were held back when adjusting the templates and smoothing. The evaluation read the required entries from the beginning of the microphone ZIP and the complete annotation ZIP. IDs are fixed in the script. Use the files from the dataset record.

```sh
uv run --frozen python -m studio.evaluate --guitar audio_mono-mic.zip annotation.zip
uv run --frozen python -m studio.evaluate --guitar audio_mono-mic.zip annotation.zip --holdout
```

The reference is the manually verified chord layer, including omissions, extensions and inversions. Pitch-class spellings are normalized. Exact, root and quality are percentages of time from interval intersections. Exact includes bass, quality excludes root and bass. Unavailable extensions count as errors. Change error is mean distance from each reference change to its nearest detected change. It does not penalize extra detections, so counts are included.

| Track | Exact | Root | Quality | MAE ms | Detected / reference changes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 03_BN1-129-Eb | 94.01 | 94.01 | 96.45 | 267 | 5 / 5 |
| 03_Rock2-142-D | 50.46 | 87.56 | 71.03 | 184 | 14 / 13 |
| 05_Funk2-119-G | 4.32 | 31.82 | 6.77 | 432 | 30 / 13 |
| 05_Jazz3-150-C | 34.67 | 84.58 | 35.71 | 230 | 15 / 15 |
| 00_SS3-84-Bb | 56.21 | 85.77 | 64.72 | 172 | 20 / 15 |
| **Held out** | | | | | |
| 04_BN2-131-B | 34.26 | 82.16 | 34.26 | 309 | 13 / 13 |
| 05_Rock3-117-Bb | 85.30 | 91.36 | 90.61 | 134 | 18 / 15 |
| 03_Funk3-98-A | 0 | 70.12 | 14.85 | 234 | 22 / 15 |
| 03_Jazz1-200-B | 0 | 0 | 0 | 813 | 7 / 5 |
| 03_SS3-98-C | 45.55 | 93.43 | 71.09 | 146 | 17 / 15 |

The two zero-exact tracks expose serious limitations on rootless voicings and extensions. Pooling local evidence and reducing seventh penalties improved development bossa nova exact matching from 38.34% to 94.01%. A separate attempt to move boundaries toward peaks in spectral change worsened four of the five development tracks' timing and was discarded.

## Synthetic stress tests and unmeasured areas

`--stress` tests the mix-only provider on decaying inharmonic partials (piano-like, 95.25% exact), nonlinear clipping (74.13%), a persistent D/A drone (48.83%) and unequal phrase lengths (98.38%). These controls do not measure performance on real piano, metal, Indian or progressive recordings. No representative annotated vocal pop, multilingual singing, genre-wide, key-change or downbeat evaluation was completed. Use authorized references before relying on automatic results. The app estimates global tempo, not a tempo map.

## Browser and API

The Playwright suite compares a full-sheet Linux screenshot and verifies word and chord highlights, diagrams, edit propagation, undo/redo, JSON persistence, slash transposition, paired cells and overlap at 320, 390, 768 and 1360 px. A separate opt-in test crops a new 18-second MP3 from the licensed song, uploads it via the browser, cancels and retries, verifies real words and chords, checks cache reuse and deletes it. Unit tests exercise timing edges, Indic graphemes, exports, silence, metadata, validation, range requests and restore. Historical integration tests for old providers remain skipped.
