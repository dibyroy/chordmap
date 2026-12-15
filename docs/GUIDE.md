# Playing and editing songs

[Run ChordMap](../README.md#run-locally) and open a recording from the library. **Cedar Trail** and **Afterglow** are instrumental examples. **Let’s Go Fishin’** includes vocals. Try clicking a chord to hear that part of the recording and see guitar shapes for it.

## Add a recording

Choose **Upload audio** or drop one or more files onto the upload area. Each MP3, WAV, FLAC, or M4A file can be up to 20 minutes and 300 MB. Use recordings you have permission to analyze.

Choose a lyric mode before you upload. It applies to the whole batch and resets to **Auto-detect** afterward.

| If you’re working with… | Choose |
| --- | --- |
| A song in one language | **Auto-detect** or the language you hear |
| A song that switches languages | **Mixed languages** to check each passage separately. Short switches within a line can be missed. |
| An instrumental track, or a song you only need chords for | **Instrumental** to skip transcription |

If the app picks the wrong language, open the song menu and choose **Reanalyze**. For example, selecting Hindi can help when a song is mistaken for Urdu or English.

### Lyrics in Roman letters

ChordMap shows the original words in Roman letters during analysis, playback, editing, and export. For example, Hindi नमस्ते appears as *namaste*. ChordMap spells the words phonetically without translating them. It preserves words already written in Latin letters, including accents. Spelling is approximate, especially for regional dialects, unwritten vowels, and mixed-language passages. You can fix individual words in **Edit**.

When language detection is uncertain, ChordMap compares transcriptions of vocal passages and can retry a result dominated by repeated syllables. [Read the listening checks and limitations](ACCURACY.md).

Older sheets also show Roman letters when opened. Their saved originals stay intact. Use **Reanalyze** to run the improved recognizer. The initial words can change while ChordMap checks for missed or repeated phrases.

## Follow the analysis

Songs are processed one at a time. You can return to the library while a song is in the queue. If an upload fails temporarily, **Retry upload** resends only the affected files.

The main waveform comes from your recording. Colored layers show vocals, bass, drums, and other instruments as ChordMap separates them. Select a track name to highlight it, then select it again to show all layers. Reusing saved tracks skips part of this animation.

The vocal progress marker advances as each passage finishes. It can pause during a long phrase. Choose **Play chords now** to practice while ChordMap finishes the words, or **Keep chords only** to end transcription and save an instrumental chart. Draft words can change during alignment. Editing becomes available once the sheet is saved.

## Practice a passage

| Action | Control |
| --- | --- |
| Play or pause | Press **Space** while the page has focus. |
| Find a passage | Click a word, section name, beat number, or point on the waveform. |
| Jump between changes | Use the left and right arrow keys or click an upcoming chord. |
| Repeat a passage | Choose **A** at the start and **B** at the end, or press `[` and `]`. Leave at least a quarter second between the marks. |
| Clear the loop | Seek outside it or press **Escape** after closing open panels. |
| See the progression without lyrics | Turn on **Grid**. A dash means the previous chord continues. |

The moving line follows the words and beats. Where individual letter timings are unavailable, the line estimates its position between timed words and chord changes.

### Listen to individual parts

On a sheet with saved stems, open **Stems** and click a track name to hear that part alone. **Instrumental** plays the backing without the vocals. **Full mix** returns to the original recording. Switching tracks keeps the playback position, speed, and loop.

Each waveform uses its own scale. Use them to compare timing. To add stems to an older sheet, choose **Reanalyze** with separation enabled.

### Adjust the chords

**Full chords** shows the original chart. **Rhythm** favors recurring major and minor shapes for accompaniment. **Simplify** removes extensions and slash bass notes. **Transpose** changes the written key. **Capo** shows the shapes to play at the selected fret. These controls leave the audio unchanged.

With the [v22 engine](DEVELOPMENT.md#optional-chordformer-setup), **Full chords** can show `add11`, `11`, `m11` and `maj11`. Select the chord for fingerings and use **Hear** to audition it. In **Rhythm**, Badd11 becomes B, F♯m11 becomes F♯m, and B11 becomes B7. A slash still tells you which bass note to play. For example, F/A → F/C → F keeps the same guitar chord over A, C and F in the bass.

The capo suggestion compares frets 0 through 7 by how much of the song you can play with common open shapes. The browser remembers your choices, including speed, chart layout, and text size, for each recording.

### Correct the beat grid

When ChordMap detects sustained tempo changes, the library shows a BPM range. The BPM beside the song title follows playback. Open it to jump to a tempo section. Small triangles above the playback waveform mark the same changes. These estimates describe the recording at normal speed. A gradual tempo change can produce several entries, and two songs at the same tempo can share an entry.

In **Auto** meter, the player follows detected bar starts throughout the recording. A cut can leave a partial bar before the next beat one. On a song with a tempo menu, **Set beat 1** and **Reset beat 1** apply only to the current tempo section. An explicit meter overrides automatic bar resets and uses a single count for the whole recording.

ChordMap estimates 3/4 or 4/4. A question mark indicates an uncertain estimate. Choose **Meter** to set a different time signature. In compound meters, use **Pulse** to tell ChordMap whether each tracked pulse represents a dotted quarter note or an eighth note.

If the count starts on the wrong beat, seek to the first beat of a clear bar and choose **Set beat 1**. **Reset beat 1** restores the detected position. A pickup and the final bar can contain fewer beats than a full measure. Changes to the grid stay in this browser and leave the detected chord times intact.

## Review and edit

An amber dot beside **Review** indicates analysis warnings. Start with flagged short chords, suspensions, and power chords, or choose **All flags** for more. Flags identify uncertain estimates. A similarity score of 0.9 does not guarantee 90% accuracy.

1. Select a flagged chord. Use **Preview** to hear the recording and **Hear** to compare it with a synthesized chord.
2. Choose **Correct** or open **Edit**. Pick an alternative or type a chord name. Move the change in 50 ms steps or snap it to the nearest beat. Moving a chord clears suggestions tied to its original time.
3. Choose **Apply** to save locally. Review and editing use the original sounding chords, even if you practice with simplified shapes.

To fix lyrics, select a word or line. Changing the number of words spreads their estimated times evenly across that line. You can also edit section names or add words and chords in gaps. **Undo** and **Redo** apply to the current session. **Restore** reloads the machine analysis.

## Save a copy or try another analysis

Use **Export** for plain text, ChordPro, JSON, or enhanced LRC. Choose **Print / PDF** and select Save as PDF in the print dialog. JSON includes the analysis and separate display settings. LRC players vary in their support for word timing.

**Reanalyze** runs the current recognizer on a saved song. Failed, canceled, or interrupted attempts keep your saved sheet. After a successful run, **Previous sheet** switches between the two latest versions, including edits. Export any older work you want to keep before analyzing again.

[Back to ChordMap](../README.md) · [Settings and model downloads](DEVELOPMENT.md#configuration)
