// The tunes: one per cavern, each original and in the manner of the music of some place. A tune is
// written once, as notes over chords; the beeper plays it with two voices, the band of the 3D
// caverns puts drums and strings around it (deep/sound.ts).
import { assertNever, type Culture } from "./types";

/** How a part of a tune is played: by the melody alone, by everyone, softly, or with the melody doubled. */
export type Section = "Alone" | "Full" | "Soft" | "High";

export type Note = {
  readonly hz: number;
  /** Length in steps. */
  readonly steps: number;
  readonly manner: "Plain" | "Ornament";
};
export type Chord = { readonly bass: number; readonly fifth: number; readonly notes: readonly number[] };

export type Bar = {
  /** What starts on each step. */
  readonly melody: readonly (Note | undefined)[];
  readonly chord: Chord;
  readonly section: Section;
};

/** Per step of a bar: "X" strong, "x" soft, "." nothing. */
export type Drums = { readonly low: string; readonly high: string };

export type Song = {
  /** Seconds per step. */
  readonly step: number;
  /** Steps in a bar. */
  readonly meter: number;
  /** Per step of a bar what the accompaniment plays: "1" the bass, "5" its fifth, "c" the chord. */
  readonly pattern: string;
  /** What marks an ornamented note: a quick turn (fiddle), a tremolo (bouzouki) or a slide (oud). */
  readonly ornament: "Turn" | "Tremolo" | "Slide";
  readonly drums: Drums;
  readonly bars: readonly Bar[];
};

/** Every part of a tune is this many bars long. */
export const PHRASE = 8;

/** One stroke of the bow or the plectrum. `from`: the pitch it slides up from. */
export type Stroke = { readonly at: number; readonly seconds: number; readonly hz: number; readonly from: number };

/** A note as it is played, ornament included, starting at time `at`. */
export const strokes = ({ hz, steps, manner }: Note, { step, ornament }: Song, at: number): readonly Stroke[] => {
  const seconds = (steps - 0.3) * step; // a little air between the notes
  const plain: Stroke = { at, seconds, hz, from: hz };
  if (manner === "Plain") return [plain];
  switch (ornament) {
    case "Turn": {
      const quick = 0.042;
      return [{ ...plain, seconds: quick }, { at: at + quick, seconds: quick, hz: hz * 1.1225, from: hz * 1.1225 }, { ...plain, at: at + 2 * quick, seconds: seconds - 2 * quick }];
    }
    case "Tremolo": {
      const count = Math.max(2, Math.round(seconds / 0.075));
      return [...Array(count).keys()].map((i) => ({ ...plain, at: at + (i * seconds) / count, seconds: (seconds / count) * 0.72 }));
    }
    case "Slide":
      return [{ ...plain, from: hz * 0.9 }];
    default:
      return assertNever(ornament);
  }
};

// ── Notation ────────────────────────────────────────────────────────────────

const SEMITONES: Readonly<Record<string, number>> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
/** "d" is half a flat: the notes between the keys of a piano that Arabic music uses. */
const BENDS: Readonly<Record<string, number>> = { "": 0, "#": 1, b: -1, d: -0.5 };

/** Pitch of a note like "G#3", "Eb4" or "Bd4", in Hz. */
const pitch = (name: string): number => {
  const [, letter = "", bend = "", octave = ""] = /^([A-G])([#bd]?)(\d)$/.exec(name) ?? [];
  const step = SEMITONES[letter];
  if (step === undefined) throw new Error(`Not a note: ${name}`);
  return 440 * Math.pow(2, (step + (BENDS[bend] ?? 0) - 9) / 12 + Number(octave) - 4);
};

/** Notes by name, "_" holds the note before, "-" is silence, and "~" after a note ornaments it. */
const melodyOf = (line: string): readonly (Note | undefined)[] => {
  const signs = line.split(" ");
  return signs.map((sign, i) => {
    if (sign === "_" || sign === "-") return undefined;
    const held = signs.slice(i + 1).findIndex((next) => next !== "_");
    return { hz: pitch(sign.replace("~", "")), steps: 1 + (held < 0 ? signs.length - i - 1 : held), manner: sign.endsWith("~") ? "Ornament" : "Plain" };
  });
};

type Sheet = Omit<Song, "bars"> & {
  /** Bass, its fifth, and the notes above. */
  readonly chords: Readonly<Record<string, string>>;
  /** Bars, as "chord: melody". */
  readonly parts: Readonly<Record<string, readonly string[]>>;
  readonly order: readonly (readonly [part: string, section: Section])[];
};

const phrase = (bars: readonly string[]): readonly string[] => {
  if (bars.length !== PHRASE) throw new Error(`${bars.length} bars instead of ${PHRASE}: ${bars[0]}`);
  return bars;
};

const song = ({ chords, parts, order, ...rest }: Sheet): Song => ({
  ...rest,
  bars: order.flatMap(([part, section]) =>
    phrase(parts[part] ?? []).map((line) => {
      const [name = "", tune = ""] = line.split(": ");
      const [bass = 0, fifth = 0, ...notes] = (chords[name] ?? "").split(" ").map(pitch);
      const melody = melodyOf(tune);
      if (melody.length !== rest.meter) throw new Error(`${melody.length} steps instead of ${rest.meter} in "${line}"`);
      return { melody, chord: { bass, fifth, notes }, section };
    }),
  ),
});

// ── Norway ──────────────────────────────────────────────────────────────────

/** "Gruvehalling": a dance in six-eight for Hardanger fiddle, with its raised fourth and its drones. */
const NORWEGIAN = song({
  step: 0.165,
  meter: 6,
  pattern: "1..5..",
  ornament: "Turn",
  drums: { low: "X.....", high: "...X.." },
  chords: { D: "D3 A3 A3 D4 F#4 A4", A: "A2 E3 A3 C#4 E4", E: "E3 B3 G#3 B3 E4", Bm: "B2 F#3 B3 D4 F#4", G: "G2 D3 G3 B3 D4" },
  parts: {
    A: [
      "D: D4 _ F#4 A4 _ F#4", "E: G#4~ _ A4 B4 A4 G#4", "D: F#4 _ A4 D5 _ A4", "A: C#5 B4 A4 E4 _ _",
      "D: D4 _ F#4 A4 _ F#4", "E: G#4~ _ A4 B4 C#5 D5", "A: C#5 A4 E4 G#4 F#4 E4", "D: D4 _ _ D4 _ -",
    ],
    A2: [
      "D: D5 _ C#5 D5 _ A4", "E: B4~ _ A4 G#4 A4 B4", "D: D5 _ C#5 D5 _ E5", "D: F#5 E5 D5 A4 _ _",
      "D: D5 _ C#5 D5 _ A4", "E: B4~ _ A4 G#4 F#4 E4", "A: C#4 E4 A4 G#4 F#4 E4", "D: D4 _ _ D4 _ -",
    ],
    B: [
      "D: F#5~ _ E5 D5 _ A4", "A: E5 F#5 E5 C#5 _ A4", "D: F#5~ _ E5 D5 E5 F#5", "E: G#5 F#5 E5 B4 _ _",
      "D: A5~ _ G#5 F#5 _ D5", "A: E5 F#5 E5 C#5 _ A4", "E: B4 C#5 D5 E5 D5 B4", "D: D5 _ _ D5 _ -",
    ],
    C: [
      "Bm: B4 _ D5 F#5 _ D5", "Bm: C#5~ _ B4 F#4 _ _", "G: G4 _ B4 D5 _ B4", "D: A4~ _ F#4 D4 _ _",
      "Bm: B4 _ D5 F#5 _ E5", "Bm: D5 C#5 B4 F#4 _ B4", "E: E4 F#4 G#4 B4 _ G#4", "A: A4 _ _ E4 _ _",
    ],
    D: [
      "D: D5 - A4 F#4 A4 D5", "A: C#5 - A4 E4 A4 C#5", "E: B4 - G#4 E4 G#4 B4", "D: A4 F#4 D4 F#4 A4 _",
      "D: D5 - A4 F#4 A4 D5", "A: E5 - C#5 A4 C#5 E5", "E: G#5 E5 B4 G#4 B4 D5", "D: D5 A4 F#4 D4 _ -",
    ],
  },
  order: [["A", "Alone"], ["A", "Full"], ["A2", "Full"], ["B", "High"], ["A2", "Full"], ["C", "Soft"], ["C", "Soft"], ["D", "Full"], ["B", "High"], ["A", "Full"]],
});

// ── Greece ──────────────────────────────────────────────────────────────────

/** "Sti stoa" (in the gallery): a kalamatianos, danced in seven-eight as 3 + 2 + 2, for bouzouki. */
const GREEK = song({
  step: 0.168,
  meter: 7,
  pattern: "1..c.c.",
  ornament: "Tremolo",
  drums: { low: "X......", high: "...x.X." },
  chords: { Am: "A2 E3 A3 C4 E4", Dm: "D3 A3 A3 D4 F4", E: "E2 B2 G#3 B3 E4", C: "C3 G3 G3 C4 E4", G: "G2 D3 G3 B3 D4", F: "F2 C3 A3 C4 F4" },
  parts: {
    A: [
      "Am: A4 _ B4 C5 B4 A4 _", "Am: E5 _ D5 C5 B4 A4 _", "Dm: D5 _ E5 F5 E5 D5 _", "Am: C5 _ D5 E5~ _ _ _",
      "Dm: F5 _ E5 D5 C5 D5 _", "Am: E5 _ D5 C5 B4 A4 _", "E: B4 _ C5 B4 A4 G#4 _", "Am: A4 _ _ A4 _ A4 _",
    ],
    A2: [
      "Am: A4 B4 C5 E5 C5 B4 A4", "Am: E5 D5 C5 B4 C5 A4 _", "Dm: D5 E5 F5 A5 F5 E5 D5", "Am: C5 D5 E5 E5~ _ _ _",
      "Dm: F5 E5 D5 A4 D5 F5 _", "Am: E5 D5 C5 B4 C5 A4 _", "E: B4 C5 D5 E5 D5 C5 B4", "Am: A4 _ _ A4 _ - -",
    ],
    B: [
      "C: G5~ _ E5 G5 E5 C5 _", "G: D5 _ E5 F5 E5 D5 _", "F: C5 _ D5 F5 D5 C5 _", "C: E5~ _ _ G4 _ C5 _",
      "C: G5~ _ E5 G5 E5 C5 _", "G: D5 _ E5 F5 E5 D5 _", "E: E5 _ D5 B4 D5 G#4 _", "Am: A4 _ _ A4 _ - -",
    ],
    C: [
      "E: E4 _ F4 G#4 _ B4 _", "E: B4 _ A4 G#4 F4 E4 _", "Dm: F4 _ A4 D5 _ A4 _", "E: B4~ _ _ G#4 _ E4 _",
      "E: E4 _ F4 G#4 _ B4 _", "Dm: D5 _ C5 A4 _ F4 _", "E: G#4 A4 B4 A4 G#4 F4 _", "E: E4 _ _ E4 _ - -",
    ],
    D: [
      "Am: A5~ _ _ G5 F5 E5 _", "Dm: F5~ _ _ E5 D5 A4 _", "G: D5~ _ _ G5 F5 D5 _", "C: E5~ _ _ C5 _ E5 _",
      "Dm: F5 E5 D5 A5 F5 D5 _", "Am: E5 C5 A4 E5 C5 A4 _", "E: B4 C5 D5 C5 B4 G#4 _", "Am: A4 _ _ A4 _ A4 _",
    ],
  },
  order: [["A", "Alone"], ["A2", "Full"], ["B", "High"], ["A2", "Full"], ["C", "Soft"], ["C", "Soft"], ["D", "High"], ["B", "Full"], ["A", "Full"]],
});

// ── The Arab world ──────────────────────────────────────────────────────────

/** "Fanous" (the lantern): in the mode hijaz on D, over the rhythm maqsum, for oud. */
const ARABIC = song({
  step: 0.112,
  meter: 16,
  pattern: "1.....1.1...5...",
  ornament: "Slide",
  drums: { low: "X.......X.......", high: "..x...x.....X..x" },
  chords: { D: "D2 A2 A3 D4 F#4", D5: "D2 A2 A3 D4 A4", Gm: "G1 D2 G3 Bb3 D4", Cm: "C2 G2 G3 C4 Eb4", Eb: "Eb2 Bb2 G3 Bb3 Eb4" },
  parts: {
    A: [
      "D: D4 _ A4 _ _ G4 F#4 _ G4 _ F#4 Eb4 D4 _ _ _", "D: F#4 _ G4 _ A4~ _ _ _ Bb4 A4 G4 _ A4 _ _ _",
      "Gm: Bb4 _ A4 G4 A4 _ G4 F#4 G4 _ _ _ D4 _ G4 _", "Eb: Eb4 _ F#4 _ G4 _ F#4 Eb4 D4 _ _ _ - - A3 _",
      "D: D4 _ A4 _ _ G4 F#4 _ G4 _ F#4 Eb4 D4 _ _ _", "D5: A4 _ Bd4 _ C5 _ Bd4 C5 D5~ _ _ _ A4 _ _ _",
      "Cm: C5 _ Bb4 A4 G4 _ Bb4 A4 G4 _ F#4 _ Eb4 _ F#4 _", "D: D4 _ _ D4 _ _ D4 _ - - - - - - - -",
    ],
    B: [
      "D5: D5~ _ _ _ _ _ C5 Bd4 C5 _ _ _ A4 _ _ _", "D5: - - D4 Eb4 F#4 _ G4 _ A4 _ _ _ _ _ - -",
      "Gm: D5 _ Eb5 D5 C5 _ D5 C5 Bb4 _ _ _ G4 _ _ _", "Gm: - - G4 A4 Bb4 _ A4 G4 F#4 _ G4 _ A4 _ _ _",
      "Cm: Eb5~ _ _ _ D5 _ C5 _ D5 C5 Bb4 _ C5 _ _ _", "Gm: D5 _ C5 Bb4 C5 _ Bb4 A4 Bb4 _ A4 G4 A4 _ _ _",
      "Eb: G4 _ Bb4 _ A4 _ G4 _ F#4 _ G4 F#4 Eb4 _ _ _", "D: D4 _ _ D4 _ _ D4 _ _ _ _ _ - - - -",
    ],
    C: [
      "D5: D4~ _ _ _ _ _ _ _ - - Eb4 _ F#4 _ G4 _", "D5: A4~ _ _ _ _ _ _ _ _ _ G4 _ F#4 _ _ _",
      "Eb: G4 _ _ _ F#4 _ Eb4 _ F#4 _ _ _ Eb4 _ _ _", "D: D4 _ _ _ _ _ _ _ _ _ _ _ - - - -",
      "Gm: G4~ _ _ _ _ _ A4 _ Bb4 _ _ _ A4 _ G4 _", "D: A4~ _ _ _ _ _ G4 _ F#4 _ _ _ D4 _ _ _",
      "Cm: Eb4 _ _ _ G4 _ _ _ F#4 _ Eb4 _ C4 _ _ _", "D: D4 _ _ _ _ _ _ _ A3 _ _ _ - - - -",
    ],
    D: [
      "D: D4 D4 A4 D4 G4 D4 F#4 D4 G4 F#4 Eb4 F#4 D4 _ _ _", "D: D4 D4 A4 D4 Bb4 D4 A4 D4 G4 A4 F#4 G4 A4 _ _ _",
      "Gm: G4 G4 D5 G4 C5 G4 Bb4 G4 C5 Bb4 A4 Bb4 G4 _ _ _", "Cm: C5 Bb4 A4 G4 Bb4 A4 G4 F#4 A4 G4 F#4 Eb4 F#4 _ _ _",
      "D: D4 D4 A4 D4 G4 D4 F#4 D4 G4 F#4 Eb4 F#4 D4 _ _ _", "D5: A4 A4 D5 A4 C5 A4 Bd4 A4 C5 Bd4 A4 Bd4 D5 _ _ _",
      "Eb: Eb5 D5 C5 Bb4 D5 C5 Bb4 A4 C5 Bb4 A4 G4 F#4 _ Eb4 _", "D: D4 _ - D4 _ - D4 _ - - - - - - - -",
    ],
  },
  order: [["A", "Alone"], ["A", "Full"], ["B", "High"], ["D", "Full"], ["C", "Soft"], ["A", "Full"], ["B", "Soft"], ["D", "High"]],
});

export const SONGS: Readonly<Record<Culture, Song>> = { Norwegian: NORWEGIAN, Greek: GREEK, Arabic: ARABIC };
