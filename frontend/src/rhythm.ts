import type { Chord } from "./score";

// An optional accompaniment arrangement, never written to the original sheet.
// Use durations so a long tonic weighs more than a series of small flourishes.
export function rhythmChords(chords: Chord[]) {
  const families = new Map<string, [number, number]>();
  for (const { root, quality, start, end } of chords) {
    if (
      !root ||
      quality === null ||
      !/^(|m|maj7|7|m7|maj9|9|m9|add9|6|m6|add11|11|m11|maj11)$/.test(quality)
    )
      continue;
    const durations = families.get(root) ?? [0, 0];
    durations[/^m(?!aj)/.test(quality) ? 1 : 0] += end - start;
    families.set(root, durations);
  }
  const arranged: Chord[] = [];
  for (const event of chords) {
    let { root, quality, bass } = event;
    const family = root && families.get(root);
    // Preserve ambiguous suspensions and all explicit bass notes.
    if (family && !bass && /^(5|sus2|sus4)$/.test(quality ?? "")) {
      const longest = Math.max(...family);
      if (longest >= 2 && longest > 0.8 * (family[0] + family[1])) {
        quality = family[1] > family[0] ? "m" : "";
      }
    }
    if (/^(maj7|maj9|maj11|6|add9|add11)$/.test(quality ?? "")) quality = "";
    if (/^m(6|7|9|11)$/.test(quality ?? "")) quality = "m";
    if (quality === "11") quality = "7";
    const symbol = root
      ? root + (quality ?? "") + (bass ? "/" + bass : "")
      : event.symbol;
    const last = arranged.at(-1);
    if (last && last.symbol === symbol && last.end === event.start) {
      last.end = event.end;
    } else {
      arranged.push({
        ...event,
        symbol,
        quality,
        review: false,
        fit: null,
        reasons: [],
        alternatives: [],
      });
    }
  }
  return arranged;
}

export function checkFirst(chord: Chord) {
  return (
    !!chord.root &&
    ((chord.fit != null && /^(5|sus2|sus4)$/.test(chord.quality ?? "")) ||
      (chord.review && chord.end - chord.start < 0.7))
  );
}
