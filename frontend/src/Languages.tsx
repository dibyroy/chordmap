import { useEffect, useRef, useState } from "react";
import { ChevronDown, Languages, X } from "lucide-react";
import type { Song } from "./score";

const names = new Intl.DisplayNames(["en"], { type: "language" });
export const languageName = (code: string) =>
  code === "mul" || code === "mixed"
    ? "Mixed languages"
    : code === "auto"
      ? "Auto-detect"
      : code === "instrumental"
        ? "Instrumental"
        : names.of(code) || code;

const regional = "hi en as bn gu kn ml mr ne pa sa sd ta te ur".split(" ");

type PickerProps = {
  options: string[];
  value: string;
  onChange: (code: string) => void;
};

export function LyricLanguage({ options, value, onChange }: PickerProps) {
  const choice = (code: string) => (
    <option key={code} value={code}>
      {languageName(code)}
    </option>
  );
  return (
    <label
      className="language"
      title="Choose the language being sung. Lyrics appear in Roman letters."
    >
      <Languages aria-hidden="true" />
      <span>Lyrics</span>
      <select
        aria-label="Lyric language"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {["auto", "mixed", "instrumental"].map(choice)}
        <optgroup label="English and Indian languages">
          {regional.filter((code) => options.includes(code)).map(choice)}
        </optgroup>
        <optgroup label="More languages">
          {options.filter((code) => !regional.includes(code)).map(choice)}
        </optgroup>
      </select>
      <ChevronDown aria-hidden="true" />
    </label>
  );
}

export function Reanalyze({
  song,
  options,
  onClose,
  onConfirm,
}: {
  song: Song;
  options: string[];
  onClose: () => void;
  onConfirm: (mode: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState(song.lyric_mode || "auto");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      className="dialog reanalyze"
      ref={dialog}
      onCancel={onClose}
      aria-labelledby="retryTitle"
    >
      <button className="icon right" aria-label="Close" onClick={onClose}>
        <X />
      </button>
      <h2 id="retryTitle">Reanalyze song</h2>
      <p>
        {song.title}
        {song.language && " · " + languageName(song.language)}
      </p>
      <LyricLanguage options={options} value={mode} onChange={setMode} />
      <small>
        {mode === "mixed"
          ? "Detect each passage separately and show the original words in Roman letters. Short switches can be missed."
          : mode === "instrumental"
            ? "Skip lyric transcription and keep the chord progression."
            : "Choose the language being sung. You’ll see the original words spelled out in Roman letters, with no translation."}
      </small>
      <p>
        Your current sheet and edits will be saved. After analysis, use Previous
        sheet in the song menu to switch back. Only one previous version is
        kept.
      </p>
      <div className="actions">
        <button onClick={onClose}>Cancel</button>
        <button className="primary" onClick={() => onConfirm(mode)}>
          Reanalyze
        </button>
      </div>
    </dialog>
  );
}
