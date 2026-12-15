import { midiNotes } from "./ear";

type Position = { baseFret: number; frets: number[]; fingers: number[] };
const tuning = [40, 45, 50, 55, 59, 64];

export function eleventhVoicings(
  root: string,
  quality: string,
  positions: Position[],
) {
  const [bass, ...notes] = midiNotes(root + quality);
  const allowed = new Set(notes.map((n) => n % 12));
  // A guitar can omit the fifth or ninth. The third, eleventh and any
  // specified seventh should agree with the symbol and audio preview.
  const essential = notes.filter((n) => ![7, 14].includes(n - notes[0]));
  const valid = positions.filter(({ baseFret, frets }) => {
    const played = frets.flatMap((f, i) =>
      f < 0 ? [] : [(tuning[i] + (f ? f + baseFret - 1 : 0)) % 12],
    );
    return (
      played.every((n) => allowed.has(n)) &&
      essential.every((n) => played.includes(n % 12))
    );
  });
  if (valid.length) return valid;

  // Movable E and A shapes. Leave the fourth ringing on the next string
  // and place the third in the octave above it.
  const seventh = quality === "add11" ? 2 : quality === "maj11" ? 1 : 0;
  const major = quality !== "m11";
  return [0, 1]
    .map((string) => {
      const fret = (bass - tuning[string] + 12) % 12;
      const offsets = string
        ? [-1, 0, 0, seventh, major ? 2 : 1, 0]
        : [0, 0, seventh, major ? 1 : 0, 0, 0];
      return {
        baseFret: Math.max(1, fret),
        frets: offsets.map((n) => (n < 0 ? -1 : n + Number(fret > 0))),
        fingers: offsets.map((n, i) => {
          if (n < 0) return 0;
          if (!n) return Number(fret > 0);
          return n + 1 + Number(i === 4 && seventh === 2);
        }),
      };
    })
    .sort((a, b) => a.baseFret - b.baseFret);
}
