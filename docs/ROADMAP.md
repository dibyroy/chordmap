# ChordMap roadmap

## Version 19 · Finding beat one and showing live audio

1. Compare every possible starting beat in 3/4 and 4/4 across 24-pulse windows. Use root changes, bass and accompaniment note changes, and low drum energy. A single loud backbeat or pickup has limited influence. Check for missed pulses when the tempo appears slow and repeated harmonic changes and audio attacks support a faster count.
2. Keep an opening pickup and any silent lead-in before bar one. Show an assumed meter when the accents are ambiguous. Keep manual meter, pulse and beat-one choices available. The automatic count assumes one meter and phase throughout a song.
3. Draw the decoded mix and each completed portion of the stems on the same time axis. Animate particles within the signed peak envelopes. Allow visual isolation, stream draft lyrics, and dissolve into the actual playback waveform and chord sheet. Skip the transition for reduced motion or when the draft is already playing.

### Beat checks

Run `python -m pytest tests/test_downbeat.py` from the backend environment. The 49 full tracker cases use 12 bars each, seven tempos from 74 to 180 BPM, every opening pickup length in 3/4 and 4/4, and a stronger backbeat than kick. All 588 expected downbeats matched within 90 ms with no extra downbeats. These controlled cases supply generated stems and chord events to isolate rhythm tracking. The local song charts lack reference downbeat timestamps, so they support listening checks only.

## Version 18 · Chorus changes and following the song

1. Verify short dominant resolutions using repeated musical context and local evidence. Re-run all three recordings and compare each chorus omission with the same scoring rules. [Results and remaining misses](ACCURACY.md).
2. Follow the current word with a vertical playhead. Use reliable letter times, chord changes inside words and the audio clock. Preserve alignment after seeking, tempo changes, looping and switching stems.
3. Group tracked beats across the song. Label partial bars, highlight the current beat and allow a jump to any beat. Support meter, compound pulse and downbeat corrections per recording.

## Version 17 · Hearing the evidence

1. Check brief resolutions against repeated progressions, the current bass and accompaniment. Reject passing attacks. Verify all 12 keys and compare the same three songs with v16. [Recognition results](ACCURACY.md) distinguish missing changes from chord substitutions.
2. Use the actual recording for the progress display. Decode the full mix first. Show only the completed part of each stem, then mark chord changes and display the most recent draft lyric segments with their times. Fall back to polling after a dropped connection.
3. Make those tracks playable on the same timeline. Listen to a bass line or isolate vocals without losing the current position, loop or practice speed. Offer a backing track without requiring a second song export.

### Audio and storage

The separator stores four mono tracks together in a local 44.1 kHz floating-point WAV. Drums guide the beat grid. Bass and the remaining instruments help check harmony and inversions. Vocals feed transcription. Separation can leak sound from another instrument. The backing track sums drums, bass and other instruments, so faint vocals can remain.

The browser receives up to 1,024 signed minimum/maximum sample pairs per row. Each separation step advances nine seconds of song time, with one second of overlap for a crossfade. Updates depend on processing speed. Lyrics arrive in recognition batches, and later alignment can revise timing. The server reads requested byte ranges from the stem cache to deliver mono PCM audio on demand. It keeps no extra per-part playback files.

## Version 16 · Practice and review

The goal is to get from a recording to a playable sheet quickly, then help a musician hear and fix the remaining mistakes. This plan covers the local FastAPI and React app. The earlier project plan describes the original prototype.

| Priority | Work | Acceptance check |
| --- | --- | --- |
| 1 | Resolve ambiguous thirds, distinguish added notes from suspensions, and use repeated bass movement to check inversions | Re-score the same three recordings against v15. Compare close and exact chord order, root order, missing changes and extras. Test transpositions, borrowed chords and the timed demo. |
| 2 | Make chords playable before lyrics finish. Report real transcription position, elapsed time and queue state. Recover from a disconnected progress feed. | Open a running upload, play the draft, reload and reach the completed sheet. No made-up percentages. |
| 3 | Protect the library during cancellation, interruptions and reanalysis | Keep the last successful sheet if a retry fails. Allow a successful replacement to be undone, including saved edits. |
| 4 | Make difficult chords easier to check | Explain review flags, jump between them, preview a change, and adjust timing in small steps or snap to a beat. |
| 5 | Make practice easier | Add current and upcoming chords, custom A–B loops, keyboard navigation, saved display preferences and a capo suggestion based on the song. Verify narrow screens, keyboard use and print. |
| 6 | Verify and ship | Run backend and frontend tests, exercise real uploads and recovery, compare all scores, and inspect the app on desktop and mobile. |

## Release checks

1. **Recognition passed.** The [accuracy notes](ACCURACY.md) describe the third and bass checks, their limits and the new controls. Full-sequence chord order improved by 2.53 percentage points on compatible symbols and 2.05 points on exact symbols. Missing and extra counts stayed level.
2. **Upload and playback passed.** Batch upload queues files in order. Retry resends only transient failures. A live vocal test reached a playable draft and the completed sheet used the same audio element. A separate test disabled the progress stream, reloaded the page and verified recovery through polling.
3. **Library recovery passed.** Cancellation, interrupted startup, provider failure, stale worker updates, retaining chords and swapping a saved version with edits all have automated checks. One previous sheet is kept per recording.
4. **Review passed.** Review prioritizes short flagged events, suspensions and power chords. A listener can step through flagged events, hear a synthesized chord, compare the original audio, nudge a change or align it to a beat. The full sequence stays available while editing.
5. **Practice passed.** The grid follows sustained chords by bar. Rhythm accompaniment, optional simplification, capo suggestions, upcoming changes, keyboard shortcuts and independent loop points work with saved per-song preferences. Printing uses the visible arrangement, capo and transposition. Guitar fingering data loads when a diagram opens.
6. **Local release verified.** On Windows, 230 backend tests, 23 frontend tests and 11 browser workflows passed. Five optional backend checks need additional model weights, credentials or media. Edge checks included print and viewport widths from 320 to 1360 pixels. The saved sample sheet matched the prior Windows build pixel for pixel with the player and toolbar hidden. The Linux screenshot baseline was skipped on Windows.

## Evaluation policy

Keep the scorer and chart settings fixed across the comparison. Recompute cached metrics independently and run fresh inference. A chart can omit instrumental notes or describe a different arrangement. Use separately timed controls for timing claims. All three current recordings informed development. Reserve new recordings for independent evaluation before drawing conclusions about generalization.

The application stays local. Recordings, lyrics, saved edits and per-song results remain outside source control. The recognition path must never read a chart or a song name.

Further recognition changes need independent evidence. In particular, an untimed chart cannot establish whether a disputed passing note really changes the chord. A useful next corpus would include aligned chord changes, optional ornament labels, several genres and a mix of vocal languages. Keep new evaluation recordings separate from decoder tuning.
