import { parse } from "./score";

// Keep the ninth and eleventh in the upper octave of the preview.
const tones = new Map<string, number[]>([
  ["", [0, 4, 7]],
  ["m", [0, 3, 7]],
  ["5", [0, 7, 12]],
  ["sus2", [0, 2, 7]],
  ["sus4", [0, 5, 7]],
  ["dim", [0, 3, 6]],
  ["aug", [0, 4, 8]],
  ["6", [0, 4, 7, 9]],
  ["m6", [0, 3, 7, 9]],
  ["7", [0, 4, 7, 10]],
  ["maj7", [0, 4, 7, 11]],
  ["m7", [0, 3, 7, 10]],
  ["m7b5", [0, 3, 6, 10]],
  ["dim7", [0, 3, 6, 9]],
  ["add9", [0, 4, 7, 14]],
  ["9", [0, 4, 7, 10, 14]],
  ["m9", [0, 3, 7, 10, 14]],
  ["maj9", [0, 4, 7, 11, 14]],
  ["add11", [0, 4, 7, 17]],
  ["11", [0, 4, 7, 10, 14, 17]],
  ["m11", [0, 3, 7, 10, 14, 17]],
  ["maj11", [0, 4, 7, 11, 14, 17]],
]);

function pitch(note: string) {
  const natural = (
    { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 } as Record<string, number>
  )[note[0]];
  return (natural + (note[1] === "#" ? 1 : note[1] === "b" ? -1 : 0) + 12) % 12;
}

export function midiNotes(symbol: string) {
  const chord = parse(symbol.trim());
  if (!chord) return [];
  const steps = tones.get(chord.quality);
  if (!steps) return [];
  return [
    36 + pitch(chord.bass ?? chord.root),
    ...steps.map((n) => 48 + pitch(chord.root) + n),
  ];
}

let context: AudioContext | undefined;
let prior: GainNode | undefined;
export async function playNotes(notes: number[]) {
  const ctx = (context ??= new AudioContext());
  if (ctx.state === "suspended") await ctx.resume();
  const t = ctx.currentTime;
  prior?.gain.setTargetAtTime(0, t, 0.009);
  const bus = ctx.createGain();
  bus.connect(ctx.destination);
  prior = bus;
  for (const [i, note] of notes.entries()) {
    const start = t + 0.024 * i;
    const voice = ctx.createOscillator();
    const envelope = ctx.createGain();
    voice.type = "triangle";
    voice.frequency.value = 440 * 2 ** ((note - 69) / 12);
    envelope.gain.setValueAtTime(0, start);
    envelope.gain.linearRampToValueAtTime(0.12, start + 0.012);
    envelope.gain.exponentialRampToValueAtTime(0.0001, start + 1.75);
    voice.connect(envelope).connect(bus);
    voice.start(start);
    voice.stop(start + 1.8);
  }
}
