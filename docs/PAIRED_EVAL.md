# Evaluate recordings against chord sheets

Pair one authorized recording with one chart of the **same arrangement**. A studio single, a live recording and a guitar tutorial can have different keys, repeats and endings. Listen through any disagreement before deciding to change ChordMap. Published charts can simplify the harmony, omit sections or contain mistakes.

The evaluator calls the production `studio.run.analyze` with the recording and the chosen lyric mode. The chart, song metadata, tags and any timed labels stay out of inference. The program uses a separate cache and leaves the practice library untouched. It does not update model weights.

## Try it

From the repository root, use Python 3.11 or 3.12, uv, FFmpeg and ffprobe. The command uses the locked backend environment. First inference can download [model weights](DEVELOPMENT.md#model-downloads-and-privacy). For PDFs install Poppler's `pdftotext` on PATH. On macOS use `brew install poppler`, on Debian or Ubuntu use `sudo apt install poppler-utils`. On Windows put the Poppler bin directory on PATH. A UTF-8 text chart works without Poppler.

```sh
python evaluate.py demo --name cedar
python evaluate.py view cedar
```

Open [127.0.0.1:3741](http://127.0.0.1:3741/) and stop with Ctrl+C. The demo runs on the bundled Cedar Trail MP3 with a separate chart and timed labels from the original synthesizer score. It never enters your development or test averages. Use a different run name on subsequent attempts.

## Add your pairs

Run `python evaluate.py init` to create the private folders. Put each pair in its own song folder. The two filenames can differ.

```text
data/eval/
  dev/
    Song A/
      studio.mp3
      printout.pdf
    Song B/
      recording.mp3
      chords.txt
      song.json
      changes.lab
  test/
    Song C/
      audio.mp3
      chart.pdf
```

Only the audio and chart are required. You can also use matching filenames directly in each split, such as `dev/Track 01.mp3`, `dev/Track 01.pdf` and optionally `dev/Track 01.json` or `dev/Track 01.lab`. Audio may also be WAV, M4A or FLAC, up to 20 minutes and 300 MB.

- Start with 10–20 varied pairs. Include Hindi film songs, dense mixes, sparse piano, bass inversions, fast changes and instrumental breaks. Save roughly one in five songs for a final check, including some of each type as the collection grows.
- Keep all performances of a composition together. Use the same `group` for remasters, covers, excerpts and live versions. The checker rejects byte-identical recordings and groups shared between splits. It cannot recognize all re-encodes or alternate titles.
- Prefer original-key, unsimplified, single-column PDF printouts with selectable text. Keep the capo, tuning and section labels visible. The parser estimates a character grid from PDF word coordinates. Scans, proportional lettering, split pages, tabs and shaped scripts may need manual correction.
- For text use a monospaced chord line above its lyric line, preserving spaces. Use sections like `[Verse 1]` and bars like `| D Bm | G A |`. Start with the first section header if present. The importer skips material before that header, including diagram legends. Expand repeats in full, remove commentary and omit inline ChordPro tags. Replace the PDF with the corrected text file to avoid ambiguous input.

```sh
python evaluate.py check
python evaluate.py run --name baseline
python evaluate.py view baseline
```

**Check** validates both splits without running inference. Inspect `data/eval/check.json` for incorrect key, counts, misplaced lyric anchors, missing pages and unexpanded repeats. Each position has a one-based extracted row, zero-based column and word index, normalized lyric and sounding chord. Null means no word underneath. Verify a few examples against the printed sheet before tuning. Only the selected split runs through the models. The default is dev.

### Optional song metadata

```json
{
  "group": "composition-01",
  "tags": ["Bollywood", "Hindi", "orchestral"],
  "mode": "auto",
  "capo": 2,
  "shift": -1,
  "score_lyrics": true
}
```

All fields are optional. The folder or stem supplies the default group. Tags allow overlapping comparisons. Use `auto`, `mixed`, `instrumental` or a supported language code like `hi`. Use the same mode across runs. Keep auto for a test of the upload defaults.

The scorer converts shapes to sounding pitch by adding the printed capo and a signed semitone shift to the root and slash bass. The example gives +1 for a guitar tuned down a semitone with capo 2. Explicit capo overrides a detected header. A chart already in sounding pitch uses capo 0. Verify nonstandard tunings and site transposition manually. The scorer never chooses a pitch offset to maximize agreement.

For a Hindi song with Romanized lyrics and Devanagari predictions, use a checked reference in the same script or set `score_lyrics` to false. This omits word and placement scores while keeping chord sequences. Token comparison preserves Unicode letters and marks, folds case and normalizes internal apostrophes. It does not transliterate or translate. Languages without whitespace word boundaries need independent review.

### Optional timing reference

To measure change timing by ear, mark a continuous passage against the **same MP3**, even just 20–30 seconds of a verse and chorus. Write one `.lab` row per sounding chord with start, end in seconds and the chord, including slash bass if known.

```text
12.50 14.25 D/F#
14.25 16.00 G
16.00 16.50 N.C.
16.50 18.00 A7
```

These labels are already at concert pitch. Use adjacent intervals with no overlaps or gaps, in playback order. The excerpt can start after zero. Only this span contributes to the timed measures. Use the complete chart for order and word measures. Do not copy ChordMap's own timestamps into the reference.

## Compare a change

For the [optional ChordFormer engine](DEVELOPMENT.md#optional-chordformer-setup), install the five checkpoints first. In PowerShell, use the following commands from the project root. They leave the lyric, stem and scoring settings unchanged. Use new run names if these already exist.

```powershell
$env:CHORDMAP_ENGINE = 'v21'
python evaluate.py run --fresh --name baseline21
python evaluate.py run --fresh --name baseline21-test --split test
$env:CHORDMAP_ENGINE = 'v22'
python evaluate.py run --fresh --name candidate22 --compare baseline21
python evaluate.py run --fresh --name candidate22-test --split test --compare baseline21-test
```

Check the engine prefix in each report. Compare missing, extra and different chords in the close alignment as well as the similarity score. More correct labels can coexist with fewer detected changes. The same commands work for the earlier comparison by substituting `v20` and `v21` and choosing fresh run names.

For the v22 comparison, the scoring rules stay fixed. An eleventh requires the same quality and bass in the chart and prediction. For example, B11 and Badd11 disagree about the seventh. F/A → F/C → F counts as three symbols and one root. Use the root alignment to separate root changes from bass motion.

Make one change at a time on dev. This example isolates the effect of disabling separation.

```sh
python evaluate.py run --name mix --mix-only --compare baseline
python evaluate.py view mix
```

For your own model changes, run `python evaluate.py run --name candidate --compare baseline` after changing code, weights or [configuration](DEVELOPMENT.md#configuration). Check per-song losses and gains alongside tag averages. Listen to missed changes, late attacks, bass mismatches and the most frequent quality substitutions. After selecting a configuration, use `python evaluate.py run --split test --name heldout`. Keep test songs out of tuning. If their errors guide further changes, reserve new songs for the next independent test.

- Run names are unique. Comparisons require the same split, recording hashes, parsed references, metadata and scoring code. After adding songs or correcting a chart, create a new baseline on the revised collection.
- Predictions in `data/eval/cache` are keyed by the input SHA-256, studio source and bundled chord weights, backend lockfile, model identifier, device, separation and lyric mode. Re-scoring changed charts can reuse inference. Use `--fresh` if external model files, runtime libraries or hardware change under the same identifier. Cached durations are original processing times.
- Missing models that trigger a fallback or failed files produce a nonzero exit and an incomplete report without averages. Resolve the issue and retry under a new name. Completed predictions are reusable. Warnings such as low vocal energy remain visible.
- Each run produces `report.html`, `songs.csv` and `results.json` in `data/eval/runs/NAME`. The report links to the original files. Keep the folder structure intact. The optional viewer serves only that report and its audio on loopback. Select a timestamp to play from one second before the event. A missing word or chord may have no detected time.
- This entire directory, including extracts and diagnostics containing lyrics, is Git-ignored. Keep it private. Only use media and references you have permission to analyze. Check rights separately before any training or distribution. There is no chart scraping, cloud scoring or API key. Local inference runs on the computer executing the commands.

## Reading the scores

Use **Chord order · close** (`close_sequence`) for the main comparison against printed charts. It accepts exact matches and the following pairs in either direction. Both symbols must have the same sounding root and bass. An omitted bass means the root. For example, A and A7 pass, as do Dm/C and Dm7/C. Dm and Dm/C disagree.

| Chord | Also accepted |
| --- | --- |
| Major triad | 6, 7, maj7, add9, 9, maj9 |
| Minor triad | m6, m7, m9 |
| 7 | 9 |
| maj7 | maj9 |
| m7 | m9 |

Each comparison uses one rule. A7 and Amaj7 disagree even though both pass against A. Major and minor stay distinct. Power chords, suspensions, diminished and augmented chords, altered qualities and rests require the same normalized quality. This convention measures agreement with a simplified chart. Listen before substituting one voicing for another.

The scorer aligns the close and exact sequences independently. It collapses only adjacent identical symbols before applying the close rules, so A followed by A7 still represents two changes. A missing or extra change costs one edit. JSON keeps `close.counts.close` for accepted substitutions and `close.counts.same` for exact pairs in that alignment. The existing `symbol_sequence` and `root_sequence` scores remain available. Compare runs scored with the same rules. To update an old baseline, use the current evaluator with the original decoder and unchanged cache, saving the results under a new name.

Each song contributes equally to the mean for a metric. Missing metrics are excluded with the song count shown. Tag means use the same weighting. The placement breakdown pools individual changes. JSON and CSV scores and deltas are fractions. The report shows percentages and percentage point differences.

| Measure | Meaning |
| --- | --- |
| Chord order, root order | One minus the minimum number of insertions, deletions and substitutions divided by the longer sequence length. Adjacent equal labels collapse. Rests reset repetition. Instrumental changes count. Enharmonic spellings and common aliases normalize. Exact symbols include quality and slash bass. |
| Word error | Word edits divided by reference words. Lower is better. Repeated phrases stay in order. Extra words can push this above 100%. An incomplete chart biases this measure. |
| Anchor coverage | Fraction of printed chord changes over a word for which that word matches the automatic transcript. A chord in a gap or instrumental bar has no word target. |
| At word · close, exact, root | Fraction of **all** changes over words with a matching onset inside the corresponding detected word interval or within 200 ms. Missing words count as misses. One-to-one ordered matching prioritizes root matches, then exact symbols, then compatible extensions, then proximity. Multiple changes may target one sustained word. These are placement proxies because the model supplies the word times. |
| Timed · close, exact, root | Fraction of annotated duration with the corresponding chord or root, measured by exact interval intersection. Requires a .lab file. |
| Boundary F1 | One-to-one matches within 200 ms of annotated changes. Counts extra and missed changes independently of chord identity. Excludes the excerpt edges and excerpts without annotated changes. |

## First measurements

On the [Code Monkey development recording](ACCURACY.md) and the privately supplied three-page chart, the importer recovered 131 markings and 290 words. Of 80 distinct changes over words, 72 had matched lyrics in both runs. The current metric includes quality changes over a sustained root and keeps unmatched words in the denominator. The older 61-position audit used a different subset.

| Measure | Mix only | Default separation |
| --- | ---: | ---: |
| Chord at word | 6/80 | 31/80 |
| Root at word | 29/80 | 47/80 |
| Chord order | 16.52% | 39.26% |
| Root order | 48.94% | 65.35% |
| Word error | 30/290 | 30/290 |

The default run had 25 changes without a matching nearby root, 15 quality mismatches, one bass-only mismatch and eight unmatched words. These are disagreements with one arrangement. No independent timestamps were supplied. Neither this song nor the synthetic demo estimates accuracy across genres.

On the Cedar Trail demo the default pipeline found all 12 chords in order. Timed exact agreement was 97.52%, with all 11 boundaries matched within 200 ms. Both experiments used the v11 CPU pipeline. No weights changed.
