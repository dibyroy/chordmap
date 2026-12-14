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
    <label className="language">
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
          ? "Detect language separately for each passage. Very short switches can be missed."
          : mode === "instrumental"
            ? "Skip lyric transcription and keep the chord progression."
            : "Transcribe the vocals in their original language. Choose a language if automatic detection missed it."}
      </small>
      <p className={song.edited ? "danger" : ""}>
        {song.edited
          ? "This will replace your edits. Export them first if you want to keep a copy."
          : "The new analysis will replace the current sheet."}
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
