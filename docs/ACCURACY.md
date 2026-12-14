# Chord recognition results

## Version 11 · Hindi vocals and instrumental layers

Three real Hindi songs went through FFmpeg, four-stem separation, transcription, harmonic analysis and sheet alignment. We used the first 72 seconds of each recording, transcoded to 192 kbps MP3 with metadata removed. These are development checks of language, script and timeline handling. None is a Bollywood film soundtrack. No independent timed lyrics or annotated chords were available. Counts describe outputs and cannot establish accuracy.

| Recording | v10 auto language | v11 auto language | v11 mode evaluated | Words | Chord events including rests, v10 → v11 |
| --- | --- | --- | --- | ---: | ---: |
| [Honge Kaamyab](https://commons.wikimedia.org/wiki/File:Honge_Kaamyab_Hindi_-_Aao_Milkar_Gaayein.opus) | Hindi | Hindi | Auto | 58 | 21 → 21 |
| [Dilli Mein Ude Re](https://commons.wikimedia.org/wiki/File:Dilli_Mein_Ude_Re.ogg) | English | Urdu | Hindi selected | 62 | 66 → 28 |
| [Jan Satyagraha Pyaaro Re](https://commons.wikimedia.org/wiki/File:Jan_Satyagraha_Pyaaro_Re.ogg) | Hindi | Hindi | Auto | 52 | 48 → 30 |

The automatic detector marked the first two language choices uncertain. The Hindi model captured a contrasting phrase that v10 replaced with a repeating refrain on the first song. The final truncated phrase still contains errors. The other two songs had very weak separated accompaniment. Every pitched event on those songs was flagged for review. The number of zero-duration words across the three runs fell from 13 to zero. Positive durations alone cannot validate onset timing. Mixed-language decoding and other regional languages still need human references.

A second run uploaded the first clip with title and artist tags through Chromium, using Auto and uncached stems. It took 59.35 seconds on a two-core Linux CPU with downloaded weights. Seeking a Devanagari word activated the word and its chord. The 21 chord events had no label collisions or horizontal page overflow at 320, 393, 820 and 1200 px.

To repeat, follow the links above and save each original audio file locally. Run `ffmpeg -i INPUT -map_metadata -1 -t 72 -b:a 192k clip.mp3` with the appropriate filename for INPUT. Upload each clip in Auto. Use the song menu to reanalyze the second clip with Hindi selected. Export JSON to inspect timestamps. See [credits and licenses](NOTICES.md).

On the synthetic mix-only exercise with a sustained D/A pair over moving bass, exact time-weighted chord agreement improved from 49.50% to 98.60%. Root accuracy changed from 99.22% to 98.60% and nearest-onset error rose from 17.9 to 32.0 ms. The piano, clipped and uneven-length controls were unchanged. Use `uv run --frozen python -m studio.evaluate --stress` inside backend. A repeat of all 104 GuitarSet takes produced the same per-track scores as v10. These controls cannot predict performance on unfamiliar arrangements.

## Version 10 · Full-band development case

The recording was Jonathan Coulton’s [Code Monkey](https://www.jonathancoulton.com/2006/04/14/thing-a-week-29-code-monkey/) from *JoCo Looks Back*, [MP3 source](https://archive.org/details/jonathan-coulton-code-monkey), [artist terms](https://www.jonathancoulton.com/faq/). The 190.56-second decode has SHA-256 input hash `0235a640168081a248437fdc6d9333ad18d2fa16d88173baccbc3212259a8ab6`. Version 9 was commit `265a0a4`. Version 10 used the same CPU, small Whisper model, separation and English CTC aligner. A fresh upload took 211 seconds under concurrent test load. A second run with cached stems took 136 seconds. The words, events, timestamps and flags agreed. No chart, artist, title, edits or lyrics went into inference.

We compared both results with a user-provided three-page Ultimate Guitar PDF. This song informed the design, so these are development results. The PDF is an untimed guitar arrangement. The data cannot establish absolute timing error or duration-weighted chord accuracy. No recording, reference chart or transcript is included in the repository.

| Measure on the same 61 printed positions | v9 | v10 |
| --- | ---: | ---: |
| Right root sounding during word | 44 | 52 |
| Right root onset strictly inside word | 12 | 16 |
| Right root onset within 200 ms of word interval | 33 | 43 |
| Full symbol at that nearby onset | 8 | 29 |
| Full symbol sounding during word | 15 | 37 |

We merged adjacent equal printed roots, treating a restart after N.C. as a new position. Of 94 positions, 22 have no lyric letter directly under the first chord character. We matched the remaining words using case-insensitive minimum word edit distance with internal apostrophes retained. Both outputs matched the same 61 anchors. Version 10 matched five more. Across all 66, 46 had a nearby same-root onset and 31 matched the full chord there. One match treats E* as E because the star indicates palm muting. Each chart position uses the closest same-root event to its word interval. No nearby onset was reused. G# and Ab are equivalent in this comparison. Word times come from the respective app run. These counts exclude same-root changes of quality. The strict test measures original times before visual pickup placement.

Word error was 59/290 (20.3%) in v9 and 30/290 (10.3%) in v10, including 14 substitutions, 7 omissions and 9 insertions in v10. Spelling differences and audible repeats omitted by the printout count as edits. V10 found the four first-verse B/E and A/E pairs, gave Emaj7/D# at all three descending chorus bass changes and found both major-to-minor turns in the second fill. It still missed the subsequent minor sixth and seventh, and it misheard part of the refrain.

There were 137 events including rests, up from 99. 115 carried review flags. Aligning 94 written root groups with 127 detected groups gives 87 matches, 37 insertions, 4 deletions and 3 substitutions under minimum edit distance with matches preferred on ties. Some insertions reflect details omitted by the chart, others may be spurious. Review the sheet against the recording before relying on it.

## Additional checks

- A targeted development control stacks quiet major triads over a louder fixed bass in every key, with seven 750 ms chords per exercise. Each uses isolated synthetic stems directly. Across the 12 transpositions, duration-weighted exact agreement went from 0% (the previous decoder held a power chord) to 97.3%, with 23.6 ms mean nearest-change error. [Results](pedals.csv). Run `uv run --frozen --extra dev pytest tests/test_arrangement.py` from backend. This is one repeated pattern, with no stem separation error.
- The same 104 mix-only GuitarSet takes as below reproduced the v9 metrics. The new chord path needs separated stems. The two MP3 controls retained 96.49% and 95.97% exact scores, with 0/9 spoken-digit errors. These controls give limited evidence about other genres and languages.

## Version 9 baseline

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

The spoken control had 0/9 word errors, 105.6 ms mean absolute word start error and 5/5 within-word changes inside the correct word within 200 ms of the reference. The previous published control reached 4/5. The instrumental triggered a low vocal energy warning. The timing figures depend on local load. At that point no sung-word comparison had been run. This iteration changed chord recognition and review, leaving the transcription model unchanged.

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
