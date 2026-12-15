# Chord recognition results

## Beat and bar timing

For recordings of at least 36 seconds, ChordMap also checks local tempo in overlapping 16-second windows. A search across candidate tempos rewards consistent pulse spacing and allows sustained changes. When the evidence is strong enough and the estimated tempos span at least 5% between the 10th and 90th percentiles, the beat tracker follows a time-varying tempo. At abrupt changes it checks the spacing on both sides of a candidate cut. The player groups small fluctuations into a shorter list of seek targets. It uses individual beat timestamps for the moving counter.

The bar detector can reset beat one after sustained evidence for a new alignment, even if the tempo stays constant. It estimates one meter for the recording. A tempo boundary does not necessarily indicate a new song, and a meter change can still require manual review.

Run `uv run --frozen --extra dev pytest tests/test_tempo.py` from the backend directory to check a 600-beat acceleration from 92 to 134 BPM, two abrupt tempo sequences, a same-tempo edit after a short bar, and unstructured audio. The synthetic recordings supply bass, drums and chord times. Every beat and bar start in these controls matched its reference within 70 ms. This checks timing in controlled conditions. Agreement with automatically detected chord changes on an unlabeled medley cannot establish accuracy because those changes also guide the tracker.

A repeating drum accent can fall between quarter notes. When the initial beat grid conflicts with the placement of chord changes, ChordMap looks for a repeating bar in the onset envelope. It compares divisions into three and four pulses using the percussion and available bass track, then checks whether chord changes cluster more clearly at the same position in each bar. An existing meter raises the threshold for changing the count. The candidate must also pass the bar accent check. Sparse changes, weak repetition and ambiguous subdivisions leave the initial grid in place.

We checked two encoded instrumentals against the schedules in [the original renderer](../backend/studio/examples.py). Both the full mix and the separated tracks reproduced every beat and bar start within 70 ms. The table reports the mean absolute error of the beat timestamps. The displayed tempo comes from the tracker and can differ slightly from the tempo used to render the audio.

| Recording | Reference BPM | Displayed BPM | Beats | Bar starts | Mix only | With stems |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cedar Trail | 88 | 89.1 | 48/48 | 12/12 | 33.9 ms | 33.9 ms |
| Afterglow | 104 | 103.4 | 64/64 | 16/16 | 31.4 ms | 23.6 ms |

Run `uv run --frozen --extra dev pytest tests/test_downbeat.py tests/test_pulse.py` from the backend directory. The tests check the encoded mixes, 21 syncopated arrangements with known counts and pickups, triple and common time, and cases with too little evidence to change the grid. The syncopation tests supply chord timings and isolated tracks. They measure the beat tracker under controlled conditions. The five development recordings retained their original beat and bar timestamps, but their chord sheets cannot establish beat accuracy.

## Version 22 · Elevenths, inversions and missed changes

Version 22 uses the same [ChordFormer checkpoints](DEVELOPMENT.md#optional-chordformer-setup) and the same [scoring rules](PAIRED_EVAL.md#reading-the-scores) as v21. Three changes affect the chart.

- **Elevenths.** After decoding the base chord, check for a sustained upper fourth sounding alongside the third. Check the seventh to distinguish `add11`, `11`, `m11` and `maj11`. ChordFormer’s eleventh estimate can relax the sustain threshold. A passing fourth or a suspension that resolves to a third should leave the original quality intact. The trained classifier retains its original 18 classes per root.
- **Bass.** Compare the isolated bass with the lowest strong notes in the mix and the model’s bass probabilities. Keep stable changes under a held chord and reject brief runs when the model holds the root. Gaps longer than half a second between accepted bass notes defer to the existing tracker. When the bass stem is nearly silent, the decoder checks the low notes of the mix for previously observed descending patterns.
- **Missing chords.** Compare the fused sequence with a second decode that omits the ChordFormer vote. Reopen a held chord only with corroborating instrumental evidence. At a direct transition, check whether a short intermediate chord repeatedly occurs between the same roots elsewhere in the recording. Restoring it requires local pitch and bass evidence too.

| Recording | Close v21 → v22 | Exact v21 → v22 | Root v21 → v22 | Missed | Extra | Substituted |
| --- | --- | --- | --- | --- | --- | --- |
| Chaudhary | 61.25% → 63.64% | 48.12% → 50.30% | 69.74% → 72.37% | 19 → 17 | 20 → 23 | 23 → 20 |
| Yesterday | 82.76% → 90.00% | 64.37% → 72.22% | 89.74% → 94.74% | 3 → 0 | 6 → 6 | 6 → 3 |
| Rocket Man | 69.39% → 85.86% | 57.14% → 71.72% | 92.05% → 92.05% | 10 → 3 | 13 → 7 | 7 → 4 |
| Slow Dancing in a Burning Room | 74.76% → 83.50% | 33.98% → 42.72% | 92.08% → 92.08% | 0 → 0 | 9 → 9 | 17 → 8 |
| Sweet Child O’ Mine | 70.71% → 71.43% | 58.57% → 59.29% | 83.57% → 84.29% | 14 → 14 | 8 → 8 | 19 → 18 |
| Mean scores and total counts | 71.77% → 78.88% | 52.44% → 59.25% | 85.44% → 87.10% | 46 → 34 | 56 → 53 | 72 → 53 |

Each recording has equal weight in the score columns. The last three columns count edits in the close alignment. Mean close agreement increased by **7.11 percentage points**, with 140 edits across the five songs, down from 174. Looking at roots alone, missing changes fell from 42 to 38. The remaining gains include corrections to bass notes and chord qualities.

- The charts contain 31 slash chords after consecutive identical symbols collapse. Matched slash chords rose from 14 to 29. Of the 44 predicted by v22, 15 had no close chart match. On Rocket Man, v22 recovered the F/A → F/C motion in three passages where v21 held F. On Yesterday, it recovered two F/E steps and an Em7.
- All 12 reference elevenths occur in Slow Dancing in a Burning Room. Version 22 matched nine, including all five F♯m11 chords. Three B11 predictions differed from the chart’s Badd11. The extra A♭m11 in Chaudhary also counted as a mismatch.
- Chaudhary had two fewer misses and three more extra changes. Sweet Child O’ Mine still has 14 missing symbols. These two recordings account for 31 of the remaining 34 misses.

We rescored both engines against the same local recordings, charts, capo settings and repeats. The final comparison reused saved stems and recomputed chord estimates. All five songs informed development, including songs in the test directory. Treat these results as a regression check. Independent estimates need new songs and human-timed chord boundaries.

The five charts measure chord order. In a separate timed control, both engines found all 11 Cedar Trail boundaries within 200 ms and reached 99.68% exact duration agreement. Both found all nine changes in the synthetic mix-only progression. See the [rerun commands](PAIRED_EVAL.md#compare-a-change).

## Version 21 · Adding ChordFormer

The [optional v21 engine](DEVELOPMENT.md#optional-chordformer-setup) averages five pretrained ChordFormer folds on the full mix. It uses overlapping 1,000-frame windows with 200 frames of crossfade and aligns the result to the original decoder's frame grid. Root, triad, bass, seventh, ninth and thirteenth predictions adjust the existing chord scores before sequence decoding. ChordMap retains its own silence detection, progression model, inversion checks and timing rules.

The first blend made too many changes to Yesterday, dropping close agreement to 76.14%. We compared weighting rules on Yesterday and Chaudhary. The selected rule reduces ChordFormer's influence when the best triad has low probability or the local note template already fits well. The neural vote reaches full strength at a triad probability of 0.80 with a smoothed template fit of 0.88 or lower. It contributes nothing at a probability of 0.45 or lower or a fit of 0.98 or higher.

| Recording | Close v20 → v21 | Exact v20 → v21 | Root v20 → v21 | Missed | Extra | Substituted |
| --- | --- | --- | --- | --- | --- | --- |
| Chaudhary | 54.44% → 61.25% | 43.33% → 48.12% | 58.49% → 69.74% | 6 → 19 | 27 → 20 | 49 → 23 |
| Yesterday | 82.76% → 82.76% | 60.92% → 64.37% | 88.46% → 89.74% | 3 → 3 | 6 → 6 | 6 → 6 |
| Sweet Child O’ Mine | 74.29% → 70.71% | 62.14% → 58.57% | 85.00% → 83.57% | 12 → 14 | 7 → 8 | 17 → 19 |
| Mean scores and total counts | 70.50% → 71.57% | 55.47% → 57.02% | 77.32% → 81.02% | 21 → 36 | 40 → 34 | 72 → 48 |

The mean close score rose 1.08 percentage points using unrounded values. Missed changes increased by 15 in the [close alignment](PAIRED_EVAL.md#reading-the-scores), including 13 on Chaudhary. On Sweet Child O’ Mine, v21 selected E♭ major near 3:14 and 3:22 where v20 selected E♭ minor and E♭m7. The solo chart indicates minor. These are listening cues from the two predictions. The three charts have no independent timestamps.

All six runs used fresh inference, CPU separation, large-v3 on CUDA and identical chart settings. Independent rescoring reproduced the results. Beat arrays and word outputs matched within every pair. Sweet Child O’ Mine was excluded from v21 tuning but informed earlier versions. With only three recordings, the result supports keeping both engines available for comparison.

On the separate timed Cedar Trail exercise both versions matched 11 of 11 boundaries within 200 ms. Exact duration agreement was 99.64% for v20 and 99.68% for v21. Both recovered all nine changes of a synthetic mix-only progression, including two 375 ms chords. See the [rerun commands](PAIRED_EVAL.md#compare-a-change).

## Version 20 · Phonetic lyrics

The recognizer compares two plausible languages on up to two vocal excerpts when the initial language vote is uncertain. It splits long passages of separated vocals near quiet points, keeps absolute song times, and checks for repeated syllables with collapsed timing. If long runs of one token dominate an ambiguous result, it tries one alternate language. It accepts the retry only with fewer loops and sufficient word count, vocabulary and confidence. Selecting a language explicitly skips these comparisons.

| Local recording | Earlier sheet | v20 check |
| --- | --- | --- |
| HumenTumsePyaar | A database lock interrupted transcription and left no words | Auto chose Hindi and produced 125 timed words. No reference transcript was available. |
| Chaudhary | 0 exact word matches against a 406-word Roman-letter chart | The first automatic pass matched 4. The Hindi retry matched 36 and produced 287 timed words. |

These development checks used the same saved vocal stems. The earlier sheets used small Whisper on CPU. The new checks used large-v3 on CUDA, so the comparison includes a model change. No recording name or reference text entered recognition. The paired scorer counted 372 word errors on Chaudhary, or 91.6%. Differences in spelling and word boundaries count as errors. The result still needs substantial correction. An increase in output length alone does not establish recognition accuracy.

The two updated sheets had no zero-length words or non-Latin lyric letters. Neither recording has independent timing labels. Reading a saved sheet changes the displayed spelling without redoing recognition. Run `uv run --frozen --extra dev pytest tests/test_v20.py` in the backend to check spellings, live updates, language routing and timestamps with synthetic examples.

## Version 18 · Recovering changes across repeated choruses

When a repeated progression approaches the tonic from the fourth degree, the decoder checks for a dominant chord hidden inside a long tonic or suspended chord. It looks for the same surrounding progression, independent examples of motion between the two major chords, sustained dominant bass and a local resolution in the bass or upper instruments. Rests and explicit pedal notes are protected. The decoder also treats an open fifth as one continuous chord when it lacks a clear third and the power chord fits at least as well.

| Recording | Close v17 → v18 | Exact v17 → v18 | Missed | Extra |
| --- | --- | --- | --- | --- |
| Chaudhary | 51.69% → 54.44% | 41.01% → 43.33% | 8 → 6 | 27 → 27 |
| Yesterday | 82.76% → 82.76% | 60.92% → 60.92% | 3 → 3 | 6 → 6 |
| Sweet Child O’ Mine | 74.29% → 74.29% | 62.14% → 62.14% | 12 → 12 | 7 → 7 |
| Mean scores and total counts | 69.58% → 70.50% | 54.69% → 55.47% | 23 → 21 | 40 → 40 |

On Chaudhary, the two C♯ misses on chart rows 59 and 185 are now matched. The decoder split passages near 1:40, 5:40 and 6:38 into C♯ followed by F♯. Only two of these splits correspond to previously missing chart chords. The chorus still misses B on row 88 and E on rows 92 and 100. The total number of substitutions on this song fell from 51 to 49. All three lyric outputs were unchanged. The romanized chart for Chaudhary still has no reliable word anchors.

All recordings ran through fresh inference. Re-scoring verified identical settings, files, chart parsing and scoring rules. All three songs informed development. These untimed charts measure order and cannot establish the true onset time. On the timed Cedar Trail control, all 11 changes were within 200 ms, with 10.57 ms mean absolute error and 99.64% exact duration agreement. The generated exercise retained all nine changes and 97.22% exact duration agreement.

For transposition, negative cases and open-fifth checks, run `uv run --frozen --extra dev pytest tests/test_v18.py` in the backend. The meter and lyric playhead are separate display features and do not affect scoring.

## Version 17 · Short changes and ambiguous resolutions

The decoder checks whether a progression occurs in full at least twice elsewhere in the recording. At a boundary where the middle chord appears to be missing, it tests short windows on both sides. A resolution must fit the acoustic scores and show sustained evidence in both bass and accompaniment. Pedal notes, suspensions, brief attacks and changes inferred by this pass cannot supply evidence for another insertion.

For ambiguous seventh and suspended chords, the decoder checks the third, recurring movements and which pitches the instruments sustain. If the separated bass has very little energy, a repeated minor seventh to dominant cadence can still draw on the original mix's low register and pitch presence. The decoder disables short insertions in that case. When the bass and harmonic accompaniment both fall nearly silent relative to the recording, it can mark a passage as having no chord.

### Fresh comparison with v16

The [paired protocol](PAIRED_EVAL.md) used unchanged recordings, charts, settings and scoring rules. Each song contributes equally to the mean. Counts are totals from the close alignment. The two versions produced identical lyric tokens and word timings on all three songs.

| Song | Close v16 → v17 | Exact v16 → v17 | Missed | Extra | Different |
| --- | --- | --- | --- | --- | --- |
| Chaudhary | 49.44% → 51.69% | 39.44% → 41.01% | 8 → 8 | 29 → 27 | 54 → 51 |
| Yesterday | 78.16% → 82.76% | 56.32% → 60.92% | 3 → 3 | 6 → 6 | 10 → 6 |
| Sweet Child O’ Mine | 71.43% → 74.29% | 60.00% → 62.14% | 14 → 12 | 7 → 7 | 19 → 17 |
| Mean scores and total counts | 66.34% → 69.58% | 51.92% → 54.69% | 25 → 23 | 42 → 40 | 83 → 74 |

Chaudhary improved through fewer false chords around the percussion break at 4:13–4:33 and fewer incorrect labels. Five of its eight misses are in choruses. Automatic language detection remained uncertain and no lyric anchors matched the romanized chart. Yesterday gained four matches by resolving ambiguous suspensions to minor sevenths. Sweet Child O’ Mine gained two short F♯ changes near 4:14.47 and 4:21.99. These times come from the decoder. All three recordings informed development, and their charts lack independent change times.

Root order increased from 74.74% to 77.26%. Cedar Trail retained all 11 changes within 200 ms, with 10.57 ms mean absolute onset error and 99.64% exact duration agreement. The separate generated exercise retained 9 of 9 changes and 97.22% exact duration agreement. The four mix-only stress controls matched the v16 figures below. Run `uv run --frozen --extra dev pytest tests/test_v17.py` in the backend to check passing notes, transposition, weak bass, waveform alignment, lyric updates and stem playback.

## Version 16 · Chord quality and descending bass

After the repeated-passage check, the decoder looks for a sustained major or minor third in the separated accompaniment. It trims the edges of a chord and checks the acoustic score, the competing third and support for the root and fifth. A clear major third with a prominent second can support an added ninth. It preserves suspensions when those tests fail.

In a local minor key, an ambiguous tonic can borrow evidence from a nearby minor shape on the same root. A clear major third protects a major chord borrowed from another key. To reinterpret a relative major over a descending bass line, the decoder requires two matching walks elsewhere, a sustained bass pitch and continued evidence for the previous root. Rests and existing bass overrides stay intact. These checks use the recording alone.

The [paired protocol](PAIRED_EVAL.md) compares the original full chords. The same scorer, charts and settings were used before and after. Across three development recordings, mean close chord order rose from 63.82% to 66.34%, exact symbol order from 49.87% to 51.92% and root order from 74.38% to 74.74%. The number of substitutions fell by ten. Counts of missing and extra changes stayed at 25 and 42. These untimed charts cannot verify onset accuracy or performance on other songs.

On the timed Cedar Trail control v16 retained 12 of 12 labels, all 11 changes within 200 ms, 10.57 ms mean absolute onset error and 99.64% exact duration agreement. The generated exercise recovered 9 of 9 changes and scored 97.22% exact duration agreement. Mix-only stress controls scored 94.67% for piano-like partials, 86.92% for clipping, 98.60% for the drone and 97.49% for uneven phrase lengths. Run `uv run --frozen python -m studio.evaluate` and repeat with `--stress` to check them.

### Optional rhythm arrangement

The player measures major and minor chord duration separately for each root. If one family accounts for over 80% of the evidence and at least two seconds, it can replace an unvoiced third in a power or suspended chord. The player also reduces common extensions and joins adjacent identical shapes. It preserves explicit bass notes. These are accompaniment choices, so the original detection and editing sequence remains available.

The actual shapes displayed at original pitch scored 70.11% close and 62.99% exact against the same charts. The arrangement merged some real changes, increasing the missing count from 25 to 44. Full chords remains the default. Treat these three recordings as development material, including the one in the test folder. Run `uv run --frozen --extra dev pytest tests/test_v16.py` in the backend and `npm test` in the frontend to exercise the guards and display rules.

## Version 15 · Missed changes in repeating passages

A single extended chord can fit the combined notes of several shorter chords. For instance, Am7 contains all the notes of C major. When the bass and upper instruments move to C together, a sustained Am7 label can hide that change.

With usable separated accompaniment and bass, the decoder checks four-note and larger chords after the v14 pass. It compares the pitch patterns in a 4.5-second neighborhood with two other passages 3 to 18 seconds away. Matches must be at least two seconds apart, which keeps nearby offsets of one attack from voting twice.

The decoder combines the local root scores with those of the matching passages and proposes a sequence of roots. Each candidate must beat the existing root both locally and in the other passages. It also needs local support from the bass, accompaniment and mix. Changes shorter than 320 ms are ignored. Below 500 ms the new root and fifth must both belong to the existing chord and be audible in the bass register. The decoder chooses the new quality using the local audio. Existing rests and bass overrides are protected.

The comparison uses no chart, song identifier or fixed progression during inference. The model weights, lyric recognizer and [paired scorer](PAIRED_EVAL.md#reading-the-scores) are unchanged. The method can miss one-off changes or repeated arrangements with different instrumentation. Repeated riffs can also suggest changes that a player would treat as embellishments. Treat a song used to guide the decoder as development material even if its folder still says `test`.

Run `uv run --frozen --extra dev pytest tests/test_recurring.py` from the backend directory for the synthetic controls. They include short changes in all 12 keys, a deliberately different repetition, passing notes, rests and bass overrides. The Cedar Trail timing control retained all 12 chords in order, 99.64% exact duration agreement and all 11 boundaries within 200 ms.

## Version 14 · Chord changes, bass and timing

For recordings at least three seconds long with usable separated accompaniment and a nonempty bass stem, the decoder checks the v13 chord sequence against the audio again.

- **Missed changes.** A new bass pitch must persist for at least 400 ms inside a held chord and have support from both the upper instruments and the local chord scores. A flat seventh followed by a resolution down a fifth can favor a dominant seventh. The check leaves rests and existing pedal overrides alone.
- **Bass motion.** The decoder combines the bass stem with the lowest salient pitch in the mix. When the bass stem has very little energy relative to the accompaniment, it skips pedal tracking and uses the mix for the new checks. A steady chord tone can identify an inversion. A descending bass between two chords can retain the preceding triad as a slash chord. A continuous line of chord tones can split a held chord when each note lasts at least 550 ms.
- **Timing.** For adjacent pitched chords, the decoder measures spectral changes every 5 ms and looks for a clear attack within 140 ms of the estimated boundary. The search is also limited to a third of either neighboring interval. Moving the shared boundary keeps the intervals contiguous. It leaves rests and the recording endpoints in place.

The model weights and lyric recognizer are unchanged. With separation off, the v13 decoder still runs. Bass runs and repeated strums can suggest extra changes, and soft attacks or very brief chords may still be missed. The [paired evaluation guide](PAIRED_EVAL.md#reading-the-scores) explains the new close score. An untimed chart can measure chord order but cannot establish boundary error.

On the bundled Cedar Trail recording, both versions matched all 12 chord symbols in order and all 11 boundaries within 200 ms. Mean absolute boundary error fell from 73.8 ms to 10.6 ms and exact duration agreement rose from 97.52% to 99.64%. These measurements use the original synthesizer score for one instrumental arrangement. They do not estimate timing accuracy on other recordings.

Run `uv run --frozen --extra dev pytest tests/test_changes.py tests/test_paired.py` from the backend directory. Use `python evaluate.py demo --name timing-check` from the repository root for the timed Cedar Trail example.

## Version 13 · Local keys and chord progressions

The first pass finds chords from the audio. When a track lasts at least eight seconds and that pass finds at least three distinct roots, a second Viterbi pass uses two more sources of evidence.

- **Local key.** About twice a second, the decoder scores 12 major and 12 minor keys. It combines a 32-second neighborhood with the whole recording, giving the neighborhood four times the weight. The preference for chords in the key weakens when the key is ambiguous. Strong notes can still support a borrowed chord or a modulation.
- **Root movement.** The decoder favors common moves such as a dominant resolving to the tonic. It also gives more weight to directed root changes that recur in this recording. Holding a chord or changing only its quality does not count as a new root change. A rest breaks the sequence.

The second pass can remove brief false changes but can also suppress genuine passing chords. Review flagged passages, especially around key changes. The model weights and lyric recognizer are unchanged. See [paired evaluation](PAIRED_EVAL.md) for how chart agreement differs from time-based accuracy.

Run `uv run --frozen --extra dev pytest tests/test_tonality.py tests/test_studio.py` from the backend directory. The tests compare the optimized decoder with a full search over predecessor states, transpose an ambiguous progression through all 12 keys, and check a major-to-minor change, a borrowed chord and rests. The bundled Cedar Trail control retained all 12 chords in order, 97.52% timed agreement and all 11 boundaries within 200 ms. The synthetic key-change exercise retained the two 375 ms chords and 96.83% timed agreement. These controls do not establish accuracy on unseen songs.

## Version 12 · Distinguishing triads from extended chords

The decoder now compares a major triad with a proposed major seventh or added ninth using the separated accompaniment. It checks how long the third and the added note persist, discounting the edges of the chord. Strong support from the original decoder or a prominent added note in the bass can preserve an extension.

When the next root is a fourth higher, the decoder also checks for a dominant seventh. That chord must rank among the top three candidates and be close to the major triad in score. The accompaniment must contain the major third and a sustained minor seventh. Two clear resolutions on the same root can support a quieter seventh elsewhere, provided the note is present there too.

This pass keeps the root fixed and skips pedal overrides, rests and intervals shorter than 450 ms. It runs only with usable separated stems. The model weights, mix-only decoder and lyric recognizer are unchanged. A sustained melody can still sound like an extension, and a simplified chart can omit a note heard on the recording.

The regression tests cover major, dominant seventh, minor seventh, major seventh and added-ninth chords in all 12 keys with synthesized accompaniment and bass. They also check passing notes and repeated resolutions. Run `uv run --frozen --extra dev pytest tests/test_arrangement.py` from the backend directory. The bundled Cedar Trail demo retained all 12 chords in order, 97.52% timed agreement and all 11 boundaries within 200 ms. These controls cover specific voicings and one short arrangement. For a comparison on your recordings, follow the [paired evaluation guide](PAIRED_EVAL.md).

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
