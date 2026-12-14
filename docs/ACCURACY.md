# Chord recognition results

The v9 recognizer improved the exact chord label on average, with the largest gains on rock. It still misses many chord qualities and changes. For a recording with unfamiliar voicings, listen through at reduced speed and use Edit to check the chord, including its bass note. Review marks are useful but miss errors.

## Real guitar performances

Comparison against the previous detector at `948397e`. Both ran on identical FFmpeg-decoded mono microphone recordings without separation to isolate the chord provider. Tests use [GuitarSet](https://doi.org/10.5281/zenodo.3371780) comping performances and the last chord annotation in each JAMS file. See the [104 per-recording results](accuracy.csv) and [data credits](NOTICES.md). The experimental archive contained the 180 required comping WAV entries, retrieved by range and read through ZIP with CRC checking. No solo tracks were used.

Of 180 recordings, 42 used in [earlier experiments](guitarset.csv) were development data. Among the rest, we reserved all takes by guitarist 05 or with progression number 3 in any style for testing. That left 76 training takes and 62 test takes. No training example came from guitarist 05 or progression family 3. Development included some such performances, so the guitarist and progression families were represented during tuning. No test performance was used to adjust chord predictions or timing. The model also saw 12,000 synthetic voicings.

| Measure | Previous, 62 test | Current, 62 test | Previous, 42 dev | Current, 42 dev |
| --- | ---: | ---: | ---: | ---: |
| Exact symbol | 34.08% | 38.47% | 42.09% | 46.54% |
| Root | 72.13% | 76.76% | 80.38% | 83.10% |
| Quality | 43.73% | 50.23% | 47.91% | 54.05% |
| Mean nearest change error | 198 ms | 188 ms | 227 ms | 196 ms |
| Boundary F1 within 200 ms | 58.88% | 60.90% | 52.13% | 53.33% |
| Changes per take | 17.26 | 16.82 | 15.26 | 14.76 |
| Annotated changes per take | 13.29 | 13.29 | 11.62 | 11.62 |

Exact, root and quality use interval intersections from the first annotation to the recording end, weighted by duration within a take, then averaged equally over takes. The previous scoring convention is unchanged. Exact requires the annotated symbol including inversion. The scorer normalizes common major, minor, minor seventh, major sixth and power labels and preserves explicit modifiers. Unsupported extensions and equivalent spellings such as hdim7 and m7b5 can count as errors. Root and quality are independent. Quality ignores bass. The nearest-change metric can reward extra guesses, so boundary F1 also matches changes one to one within 200 ms, excluding the first event. It measures timing independently of chord identity.

| Style on reserved takes | Takes | Previous exact | Current exact |
| --- | ---: | ---: | ---: |
| Bossa nova | 16 | 27.10% | 30.61% |
| Funk | 12 | 19.80% | 24.37% |
| Jazz | 13 | 29.01% | 30.87% |
| Rock | 11 | 43.63% | 53.03% |
| Singer-songwriter | 10 | 58.44% | 61.82% |

Exact accuracy increased on 35 takes, decreased on 16 and tied on 11 at the reported precision. For example, 04_Rock3-117-Bb rose from 41.52% to 82.65%, while 03_BN3-119-G fell from 44.23% to 31.11%. Several takes share a player or a progression. This small sample does not establish performance on independent full-band songs.

## Error review and correction

Two other locally ranked chords appear in Edit for pitched events. The annotation matched either the display or one of these suggestions for 45.38% of the reserved duration averaged by take. This measures candidate coverage only. The automatic exact score remains 38.47%.

We investigated review flags after the first evaluation revealed a loss of error coverage. Using development takes, we added a flag for strong disagreement with the acoustic classifier. Chord symbols and event times stayed unchanged across reruns on all 104 tracks. These review results are exploratory. Pooling seconds on the 62 reserved takes, the new flags cover 51.6% of erroneous time versus 44.5% previously. More listening is required. The flagged share of playback rose from 34.1% to 38.7% and the error rate among flagged seconds fell from 83.7% to 79.6%. Some 47.1% of unflagged time still mismatched the strict annotation. Neither fit nor model score is presented as a probability of correctness.

## Actual MP3 processing

Linux CPU, two cores available, cached model weights. FFmpeg, four-stem separation, vocal gating, ASR where applicable, chord analysis, beats and sections ran on encoded 14.25-second controls. Both recovered all nine changes including two 375 ms chords.

| Exercise | Exact | Nearest change error | Processing |
| --- | ---: | ---: | ---: |
| Instrumental | 96.49% | 57.5 ms | 18.14 s |
| With nine recorded spoken digits | 95.97% | 66.0 ms | 24.85 s |

The spoken control had 0/9 word errors, 105.6 ms mean absolute word start error and 5/5 within-word changes inside the correct word within 200 ms of the reference. The previous published control reached 4/5. The instrumental triggered a low vocal energy warning. The timing figures depend on local load. **Singing accuracy remains unmeasured.** This iteration changed chord recognition and review, leaving the transcription model unchanged.

The packaged Karissa Hobbs recording, rerun with cached stems, produced 122 words, 73 with letter timings, 48 chord events and two vocal warnings. There is no independent annotation for it. Cedar Trail and Afterglow retained the respective 12 and 16 expected chords, with no recognized words. See [earlier measurements](EVALUATION.md) for their charts.

On generated mix-only stress controls, exact scores changed from 74.13% to 86.92% with clipping, 48.83% to 49.50% with a drone, 95.25% to 94.67% for piano-like partials and 98.38% to 97.49% for unequal phrase lengths. These controls were used in development. Real piano, metal, progressive arrangements, Indian music and multilingual singing still need licensed, annotated evaluations.

## Reproduce

Start from the source checkout in `backend`. Download `audio_mono-mic.zip` and `annotation.zip` from the GuitarSet record linked above. The benchmark works with the complete official archives. Keep the development ID list in `docs/guitarset.csv` unchanged. Run the following in a POSIX shell.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
uv run --frozen python -m studio.benchmark audio_mono-mic.zip annotation.zip scores.csv
uv run --frozen python -m studio.evaluate
uv run --frozen python -m studio.evaluate --digits
uv run --frozen python -m studio.evaluate --stress
```

The digits command downloads short FSDD clips. The first two MP3 runs may download local model weights. For the paired comparison, use the Git history provided in the bundle and a clean checkout with no studio/baseline.py.

```sh
git show 948397e:backend/studio/music.py > studio/baseline.py
uv run --frozen python -m studio.benchmark audio_mono-mic.zip annotation.zip paired.csv --baseline
rm studio/baseline.py
```

To retrain offline, use a fresh cache directory. This writes a separate file for comparison and leaves the packaged model intact.

```sh
uv run --frozen python -m studio.train audio_mono-mic.zip annotation.zip /tmp/chordmap-train --output /tmp/harmony-check.npz
sha256sum studio/harmony-v1.npz /tmp/harmony-check.npz
```

The fixed seed is 192. Training omits 80 ms near annotated boundaries. A clean second training run produced identical model bytes here, SHA-256 `18b83494c1367052ed5195d45ab2d5b436d7289ac5f5b40296a6f2bff546f28b`. Floating-point results may differ on another system. No retraining or dataset download is required to run the app.
