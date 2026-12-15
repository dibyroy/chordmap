# ChordMap

ChordMap turns a recording into an editable chord sheet that follows the music as you play. See where the chords change, follow the lyrics beat by beat, and loop a tricky passage until you can play along.

It runs on your computer. Your recordings stay local, and you don’t need an account or API key.

![ChordMap playing Cedar Trail, with the current beat highlighted in the chord grid and upcoming changes above the waveform](docs/images/cedar-trail.png)

## Run locally

Install [Python](https://www.python.org/downloads/) 3.11 or 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js](https://nodejs.org/) 22.12 or newer with npm, and [FFmpeg](https://ffmpeg.org/download.html) with `ffprobe` and `libmp3lame`.

```sh
git clone https://github.com/dibyroy/chordmap.git
cd chordmap
python start.py
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and choose **Cedar Trail** to try the chord grid above, or **Let’s Go Fishin’** to follow a song with lyrics. Both are ready to play.

To try your own recording, choose **Upload audio** and select an MP3, WAV, FLAC, or M4A file. The first analysis downloads the models and can take several minutes. A CPU is enough. See [setup and troubleshooting](docs/DEVELOPMENT.md#setup) for storage and memory requirements.

## Practice a song

- **Learn a section.** Click a chord or word to jump to it. Slow down playback and mark **A** and **B** to repeat a passage.
- **Hear a part.** Isolate the bass to check a chord change, or mute the vocals to sing over the backing track.
- **Find easier shapes.** Try a capo suggestion, transpose the chart, or simplify complex chords.
- **Make corrections.** Chords, lyrics, and timing are estimates. Listen back, edit the sheet, then export it as text, ChordPro, JSON, enhanced LRC, or PDF.

## Learn more

[Player guide](docs/GUIDE.md) · [Setup and development](docs/DEVELOPMENT.md) · [How it works](docs/ARCHITECTURE.md) · [Accuracy and limitations](docs/ACCURACY.md) · [Evaluate your recordings](docs/PAIRED_EVAL.md)

ChordMap’s code is available under the [MIT License](LICENSE). See [credits and licenses](docs/NOTICES.md) for the sample recordings, models, and other dependencies.
