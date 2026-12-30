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

/** Whether a tune keeps its speed, follows the clock of the cavern (its horns and barrels go off on the beat), or
 *  gets faster while the air runs out, `to` this many seconds per step. */
export type Pace = { readonly kind: "Steady" } | { readonly kind: "Clocked" } | { readonly kind: "Quickening"; readonly to: number };

export type Song = {
  /** Seconds per step, to begin with. */
  readonly step: number;
  readonly pace: Pace;
  /** Steps in a bar. */
  readonly meter: number;
  /** Per step of a bar what the accompaniment plays: "1" the bass, "5" its fifth (or octave), "c" the chord. */
  readonly pattern: string;
  /** What marks an ornamented note: a quick turn (fiddle), a tremolo (bouzouki) or a slide (oud). */
  readonly ornament: "Turn" | "Tremolo" | "Slide";
  readonly drums: Drums;
  /** Who plays it where there is a whole band (deep/sound.ts). */
  readonly band: "Oud" | "Brass" | "Balalaika" | "Machine";
  readonly bars: readonly Bar[];
};

/** Every part of a tune is this many bars long. */
const PHRASE = 8;

/** A song at the speed it has once a share of the air (0 to 1) is used up. */
export const paced = (song: Song, used: number): Song =>
  song.pace.kind !== "Quickening" ? song : { ...song, step: song.step * Math.pow(song.pace.to / song.step, Math.pow(used, 0.75)) };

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

/** "Gruvemarsj" (mine march): a signal on the horn, a broad march for brass band, and in the middle a
 *  fiddle tune over a drone, with the raised fourth of the valleys. */
const NORWEGIAN = song({
  step: 0.134,
  pace: { kind: "Steady" },
  meter: 8,
  pattern: "1.c.5.c.",
  ornament: "Turn",
  drums: { low: "X...X...", high: "..x...X." },
  band: "Oud",
  chords: {
    D: "D3 A3 A3 D4 F#4", A: "A2 E3 A3 C#4 E4", G: "G2 D3 G3 B3 D4", Em: "E3 B3 G3 B3 E4", E: "E3 B3 G#3 B3 E4", Bm: "B2 F#3 B3 D4 F#4",
    drone: "G2 D3 G3 D4 G4",
  },
  parts: {
    signal: [
      "D: D5 _ _ A4 D5 _ _ _", "D: F#5 _ _ E5 D5 _ A4 _", "D: A5 _ _ F#5 D5 _ F#5 _", "A: E5 _ _ _ _ _ - -",
      "D: D5 _ _ A4 D5 _ _ _", "G: B5 _ _ A5 G5 _ D5 _", "A: E5 _ F#5 _ E5 _ C#5 _", "D: D5 _ _ _ _ _ - -",
    ],
    march: [
      "D: A4 _ _ B4 A4 _ F#4 _", "D: D5 _ _ C#5 B4 _ A4 _", "G: B4 _ _ C#5 D5 _ B4 _", "D: A4 _ _ _ F#4 _ _ _",
      "Em: G4 _ _ A4 B4 _ G4 _", "D: F#4 _ _ G4 A4 _ D5 _", "E: B4 _ _ A4 G#4 _ B4 _", "A: A4 _ _ _ _ _ A4 _",
    ],
    answer: [
      "D: A4 _ _ B4 A4 _ F#4 _", "D: D5 _ _ E5 F#5 _ D5 _", "G: G5 _ _ F#5 E5 _ D5 _", "D: F#5~ _ _ _ D5 _ _ _",
      "G: B4 _ _ C#5 D5 _ B4 _", "D: A4 _ _ D5 F#5 _ A4 _", "A: E5 _ D5 _ C#5 _ E5 _", "D: D5 _ _ _ D5 _ - -",
    ],
    brisk: [
      "D: F#5 _ F#5 G5 A5 _ F#5 _", "A: E5 _ E5 F#5 G5 _ E5 _", "D: D5 _ F#5 _ A5 _ F#5 D5", "A: E5 _ C#5 _ A4 _ _ _",
      "Bm: F#5 _ F#5 G5 F#5 _ D5 _", "G: B4 _ D5 _ G5 _ D5 _", "A: E5 D5 C#5 B4 A4 _ C#5 _", "D: D5 _ A4 _ D5 _ - -",
    ],
    fiddle: [
      "drone: D5 _ B4 C#5 D5 _ B4 _", "drone: A4 B4 G4 _ D4 _ G4 _", "drone: B4 _ B4 C#5 D5 _ E5 _", "drone: D5~ _ _ _ B4 _ _ _",
      "drone: D5 _ B4 C#5 D5 _ G5 _", "drone: F#5 E5 D5 C#5 D5 _ B4 _", "drone: A4 B4 C#5 A4 B4 _ A4 _", "drone: G4 _ _ _ G4 _ - -",
    ],
    dance: [
      "drone: G5 _ F#5 E5 D5 _ B4 _", "drone: C#5~ _ D5 E5 D5 _ B4 _", "drone: G5 _ F#5 E5 D5 C#5 B4 C#5", "drone: D5 _ _ _ D5 _ _ _",
      "drone: E5 D5 C#5 E5 D5 _ B4 _", "drone: C#5 B4 A4 C#5 B4 _ G4 _", "A: A4 B4 C#5 D5 E5 _ C#5 _", "D: D5 _ B4 _ A4 _ - -",
    ],
  },
  order: [
    ["signal", "Alone"], ["march", "Full"], ["answer", "Full"], ["brisk", "High"], ["answer", "Full"],
    ["fiddle", "Soft"], ["dance", "Full"], ["signal", "Full"], ["march", "Full"], ["answer", "High"],
  ],
});

// ── Greece ──────────────────────────────────────────────────────────────────

/** "Sti stoa" (in the gallery): a sirtaki for bouzouki. It starts as a slow, heavy dance and gets faster and
 *  faster, here as the air runs out. */
const GREEK = song({
  step: 0.255,
  pace: { kind: "Quickening", to: 0.108 },
  meter: 8,
  pattern: "1.c.5.c.",
  ornament: "Tremolo",
  drums: { low: "X.......", high: "..X...X." },
  band: "Oud",
  chords: { D: "D3 A3 A3 D4 F#4", A: "A2 E3 A3 C#4 E4", G: "G2 D3 G3 B3 D4", Dm: "D3 A3 A3 D4 F4", Gm: "G2 D3 G3 Bb3 D4" },
  parts: {
    slow: [
      "D: F#4 _ G4 A4 _ _ A4 _", "D: B4 A4 G4 F#4 _ _ D4 _", "D: F#4 _ G4 A4 _ _ D5 _", "A: C#5 B4 A4 G4 E4~ _ _ _",
      "A: E4 _ F#4 G4 _ _ G4 _", "A: A4 G4 F#4 E4 _ _ C#4 _", "A: E4 _ G4 _ B4 _ A4 G4", "D: F#4 _ _ D4 _ _ - -",
    ],
    rise: [
      "D: A4 _ D5 F#5 _ _ E5 D5", "G: B4 _ D5 G5 _ _ F#5 E5", "D: F#5 _ E5 D5 _ B4 A4 _", "A: E5~ _ _ _ C#5 _ A4 _",
      "D: A4 _ D5 F#5 _ _ E5 D5", "G: B4 _ D5 G5 _ A5 G5 F#5", "A: E5 _ D5 C#5 B4 _ C#5 _", "D: D5 _ _ _ D5 _ - -",
    ],
    run: [
      "D: D5 D5 F#5 D5 A4 A4 D5 A4", "G: B4 C#5 D5 E5 G5 _ D5 _", "A: E5 E5 G5 E5 C#5 C#5 E5 C#5", "A: A4 B4 C#5 D5 E5 _ C#5 _",
      "G: G5 G5 B5 G5 D5 D5 G5 D5", "D: F#5 E5 D5 B4 A4 _ F#4 _", "A: G4 A4 B4 C#5 E5 D5 B4 C#5", "D: D5 _ D5 _ D5 _ - -",
    ],
    dark: [
      "Dm: D5~ _ _ _ A4 _ F4 _", "Gm: Bb4 _ A4 G4 A4 _ Bb4 _", "A: C#5 _ Bb4 A4 G4 _ A4 _", "A: E4 _ G4 _ A4~ _ _ _",
      "Dm: F5~ _ _ _ D5 _ A4 _", "Gm: D5 _ C5 Bb4 A4 _ G4 _", "A: A4 Bb4 C#5 Bb4 A4 G4 F4 E4", "Dm: D4 _ _ D4 _ _ - -",
    ],
    whirl: [
      "D: A5~ _ _ _ F#5 _ D5 _", "G: B5~ _ _ _ G5 _ D5 _", "A: A5 G5 F#5 E5 G5 F#5 E5 D5", "D: F#5 _ D5 _ A4 _ _ _",
      "D: A5~ _ _ _ F#5 _ D5 _", "G: B5~ _ _ _ G5 _ D5 _", "A: E5 F#5 G5 E5 C#5 D5 E5 C#5", "D: D5 _ A4 _ D5 _ - -",
    ],
  },
  order: [
    ["slow", "Full"], ["rise", "Full"], ["run", "Full"], ["dark", "Full"], ["rise", "High"], ["whirl", "High"],
    ["run", "Full"], ["dark", "Soft"], ["whirl", "High"], ["run", "High"],
  ],
});

// ── The Arab world ──────────────────────────────────────────────────────────

/** "Fanous" (the lantern): in the mode hijaz on D, over the rhythm maqsum, for oud. */
const ARABIC = song({
  step: 0.112,
  pace: { kind: "Steady" },
  meter: 16,
  pattern: "1.....1.1...5...",
  ornament: "Slide",
  drums: { low: "X.......X.......", high: "..x...x.....X..x" },
  band: "Oud",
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

// ── The Balkans ─────────────────────────────────────────────────────────────

/** "Truba" (horn): a dance for brass band in nine, counted 2 + 2 + 2 + 3. A step lasts as long as
 *  STEP_TICKS in the core, so that the horns of the cavern blow on the long beat. */
const BALKAN = song({
  step: 11 / 60,
  pace: { kind: "Clocked" },
  meter: 9,
  pattern: "1c5c1c5cc",
  ornament: "Turn",
  drums: { low: "X...X.X..", high: "..X..x.XX" },
  band: "Brass",
  chords: {
    E: "E2 B2 G#3 B3 E4", F: "F2 C3 A3 C4 F4", Am: "A2 E3 A3 C4 E4", Dm: "D3 A2 A3 D4 F4", G: "G2 D3 B3 D4 G4", C: "C3 G2 G3 C4 E4",
  },
  parts: {
    call: [
      "E: B4 _ B4 C5 B4 A4 G#4 A4 B4", "E: A4 _ G#4 A4 F4 _ E4 _ _", "E: B4 _ B4 C5 D5 C5 B4 A4 G#4", "F: A4 _ C5 _ A4 G#4 F4~ _ _",
      "E: E4 F4 G#4 A4 B4 _ C5 B4 A4", "Dm: A4 _ F4 A4 D5 _ C5 B4 A4", "F: C5 B4 A4 C5 B4 A4 G#4 A4 F4", "E: E4 _ E4 _ E4 _ - - -",
    ],
    song: [
      "Am: C5 _ _ B4 A4 _ E5 _ _", "Dm: D5 _ C5 D5 F5 _ E5 D5 C5", "G: B4 _ D5 _ G5 _ F5 E5 D5", "C: E5~ _ _ D5 C5 _ G4 _ _",
      "Am: A4 B4 C5 D5 E5 _ A5 _ _", "Dm: F5 E5 D5 E5 F5 _ D5 C5 B4", "E: B4 _ G#4 B4 D5 C5 B4 _ G#4", "Am: A4 _ A4 _ A4 _ - - -",
    ],
    answer: [
      "E: E5 _ E5 F5 E5 D5 C5 B4 C5", "E: B4 _ C5 B4 A4 G#4 B4 _ _", "F: A4 _ C5 F5 E5 D5 C5 B4 A4", "E: G#4 A4 B4 G#4 E4 _ B4~ _ _",
      "E: E5 _ E5 F5 G#5 F5 E5 D5 C5", "Dm: D5 _ F5 _ A5 _ G#5 F5 D5", "F: C5 D5 C5 A4 F4 A4 C5 B4 A4", "E: G#4 _ E4 _ E5 _ - - -",
    ],
    slow: [
      "Am: E5~ _ _ _ D5 _ C5 B4 A4", "E: B4~ _ _ _ G#4 _ E4 _ _", "Dm: F4 _ A4 _ D5 _ F5 E5 D5", "Am: E5~ _ _ _ C5 _ A4 _ _",
      "F: A5~ _ _ _ F5 _ E5 D5 C5", "C: G5 _ E5 _ C5 _ E5 _ _", "Dm: D5 C5 A4 F4 A4 _ D5 C5 B4", "E: B4 _ G#4 _ E4 _ - - -",
    ],
    shout: [
      "E: E5 E5 - E5 E5 - G#5 A5 B5", "E: B5 _ A5 G#5 F5 _ E5~ _ _", "F: F5 F5 - F5 F5 - A5 G#5 F5", "E: E5 _ G#5 _ E5 _ B4 _ _",
      "Am: A5 _ _ G#5 A5 _ E5 C5 A4", "Dm: F5 _ _ E5 F5 _ D5 A4 F4", "E: E4 G#4 B4 D5 C5 B4 A4 G#4 F4", "E: E4 _ E5 _ E4 _ - - -",
    ],
  },
  order: [["call", "Full"], ["answer", "High"], ["song", "Full"], ["shout", "High"], ["slow", "Soft"], ["call", "Full"], ["song", "High"], ["shout", "High"]],
});

// ── Russia ──────────────────────────────────────────────────────────────────

/** "Malakhit" (malachite): a deep choir begins, slowly, and balalaikas join in for a dance. A bar lasts as long
 *  as VOLLEY_TICKS in the core, so that the powder barrels go off on the first beat of one. */
const MALAKHIT: Sheet = {
  step: 12 / 60,
  pace: { kind: "Clocked" },
  meter: 8,
  pattern: "1c5c1c5c",
  ornament: "Tremolo",
  drums: { low: "X...X...", high: "..x...x." },
  band: "Balalaika",
  chords: {
    Dm: "D2 A2 F3 A3 D4", Gm: "G2 D3 G3 Bb3 D4", A: "A2 E3 G3 A3 C#4", C: "C3 G2 G3 C4 E4", F: "F2 C3 F3 A3 C4", Bb: "Bb2 F3 F3 Bb3 D4",
  },
  parts: {
    chant: [
      "Dm: D4 _ _ _ F4 _ E4 _", "Gm: G4 _ _ _ F4 _ E4 D4", "A: E4 _ _ _ _ _ C#4 _", "Dm: D4 _ _ _ _ _ - -",
      "F: F4 _ _ _ A4 _ G4 _", "Bb: Bb4 _ _ _ A4 _ G4 F4", "A: G4 _ A4 _ G4 _ E4 _", "Dm: D4 _ _ _ _ _ - -",
    ],
    dance: [
      "Dm: A4 _ D5 D5 C5 Bb4 A4 _", "Gm: Bb4 _ G4 G4 Bb4 A4 G4 _", "A: A4 G4 F4 E4 C#4 E4 A4 _", "Dm: F4 _ D4 D4 D4 _ - -",
      "Dm: A4 _ D5 D5 F5 E5 D5 _", "C: E5 _ C5 C5 G4 _ C5 _", "A: C#5 D5 E5 C#5 A4 G4 F4 E4", "Dm: D4 _ D4 D4 D4 _ - -",
    ],
    answer: [
      "F: C5 _ A4 C5 F5 _ C5 _", "C: E5 D5 C5 Bb4 G4 _ C5 _", "Dm: D5 _ A4 D5 F5 _ D5 _", "A: E5 D5 C#5 B4 A4~ _ _ _",
      "Gm: D5 _ Bb4 D5 G5 _ D5 _", "Dm: F5 E5 D5 C5 A4 _ D5 _", "A: C#5 _ E5 _ G4 F4 E4 _", "Dm: D4 _ D5 _ D4 _ - -",
    ],
    stamp: [
      "Dm: D5 D5 - D5 C5 D5 A4 _", "Gm: Bb4 Bb4 - Bb4 A4 Bb4 G4 _", "C: C5 C5 - C5 Bb4 C5 G4 _", "F: A4 _ F4 _ C5~ _ _ _",
      "Bb: D5 D5 - D5 F5 D5 Bb4 _", "Gm: G4 A4 Bb4 D5 G5 _ D5 _", "A: E5 E5 C#5 C#5 A4 B4 C#5 E5", "Dm: D5 _ A4 _ D5 _ - -",
    ],
    lament: [
      "Dm: A4~ _ _ _ F4 _ D4 _", "Bb: Bb4~ _ _ _ A4 _ F4 _", "Gm: G4 _ Bb4 _ D5 _ C5 Bb4", "A: A4~ _ _ _ _ _ - -",
      "F: C5~ _ _ _ A4 _ F4 _", "Gm: D5~ _ _ _ Bb4 _ G4 _", "A: E4 _ G4 _ F4 _ E4 _", "Dm: D4 _ _ _ _ _ - -",
    ],
  },
  order: [
    ["chant", "Alone"], ["chant", "Soft"], ["dance", "Full"], ["answer", "High"], ["stamp", "Full"],
    ["lament", "Soft"], ["dance", "High"], ["stamp", "High"], ["answer", "Full"],
  ],
};
/** Twice as fast while the cord burns: two bars in the time of one. */
const MALAKHIT_RUSH: Sheet = {
  ...MALAKHIT,
  step: MALAKHIT.step / 2,
  pattern: "1.c.5.c.",
  drums: { low: "X...X...", high: "..X.x.Xx" },
  order: [["dance", "High"], ["stamp", "High"], ["answer", "High"]],
};

// ── Germany ─────────────────────────────────────────────────────────────────

/** "Fahrkunst" (the man engine): music for machines, with a pulse that never changes. In the middle the brass band of the
 *  miners comes in. A bar lasts as long as SHIFT_TICKS in the core and a beat as long as PULSE_TICKS, so that a hammer
 *  falls on every beat and the man engine sets off on the third. */
const GERMAN = song({
  step: 7 / 60,
  pace: { kind: "Clocked" },
  meter: 16,
  pattern: "1.5.1.5c1.5.1.5c",
  ornament: "Slide",
  drums: { low: "X...X...X...X...", high: "..x.X.x...x.X.xx" },
  band: "Machine",
  // The second note is the octave here.
  chords: {
    Am: "A1 A2 A3 C4 E4", F: "F1 F2 A3 C4 F4", G: "G1 G2 G3 B3 D4", C: "C2 C3 G3 C4 E4", Dm: "D2 D3 A3 D4 F4", Em: "E2 E3 G3 B3 E4", E: "E2 E3 G#3 B3 E4",
  },
  parts: {
    signal: [
      "Am: E5 _ _ _ _ _ _ _ - - - - - - - -", "Am: C5 _ _ _ _ _ _ _ - - - - - - - -", "F: A4 _ _ _ _ _ _ _ - - - - C5 _ _ _", "G: B4 _ _ _ _ _ _ _ - - - - - - - -",
      "Am: E5 _ _ _ _ _ _ _ - - - - - - - -", "C: G5 _ _ _ _ _ _ _ - - - - E5 _ _ _", "Dm: F5 _ _ _ E5 _ _ _ D5 _ _ _ _ _ _ _", "E: B4 _ _ _ _ _ _ _ - - - - - - - -",
    ],
    theme: [
      "Am: E4 _ E4 _ G4 _ _ _ A4 _ _ _ _ _ - -", "Am: C5 _ B4 _ A4 _ _ _ G4 _ _ _ E4 _ _ _", "F: A4 _ A4 _ C5 _ _ _ A4 _ _ _ _ _ - -", "G: B4 _ A4 _ G4 _ _ _ D4 _ _ _ _ _ - -",
      "Am: E4 _ E4 _ G4 _ _ _ A4 _ _ _ _ _ - -", "C: C5 _ D5 _ E5 _ _ _ D5 _ _ _ C5 _ _ _", "Dm: A4 _ _ _ F4 _ _ _ A4 _ _ _ D5 _ _ _", "E: B4 _ _ _ _ _ _ _ G#4 _ _ _ - - - -",
    ],
    answer: [
      "C: G5 _ _ _ E5 _ _ _ C5 _ _ _ E5 _ _ _", "G: D5 _ _ _ _ _ B4 _ G4 _ _ _ _ _ - -", "Am: E5 _ _ _ C5 _ _ _ A4 _ _ _ C5 _ _ _", "Em: B4 _ _ _ _ _ G4 _ E4 _ _ _ _ _ - -",
      "F: F5 _ _ _ E5 _ D5 _ C5 _ _ _ A4 _ _ _", "C: G4 _ _ _ C5 _ _ _ E5 _ _ _ _ _ - -", "Dm: D5 _ _ _ F5 _ E5 _ D5 _ _ _ A4 _ _ _", "E: B4 _ _ _ G#4 _ _ _ E4 _ _ _ - - - -",
    ],
    gears: [
      "Am: A4 - E5 - A4 - C5 - A4 - E5 - D5 C5 A4 -", "F: A4 - F5 - A4 - C5 - A4 - F5 - E5 C5 A4 -", "G: G4 - D5 - G4 - B4 - G4 - D5 - C5 B4 G4 -", "Am: A4 - E5 - C5 - A4 - E4 - G4 - A4 - - -",
      "Am: A4 - E5 - A4 - C5 - A4 - E5 - D5 C5 A4 -", "C: G4 - E5 - G4 - C5 - G4 - E5 - D5 C5 G4 -", "Dm: A4 - F5 - A4 - D5 - A4 - F5 - E5 D5 A4 -", "E: G#4 - E5 - B4 - G#4 - E4 - B4 - E5 - - -",
    ],
    miners: [
      "C: G4 _ _ _ C5 _ _ _ _ _ D5 _ E5 _ _ _", "G: D5 _ _ _ _ _ C5 _ B4 _ _ _ G4 _ _ _", "F: A4 _ _ _ C5 _ _ _ _ _ B4 _ A4 _ _ _", "C: G4 _ _ _ _ _ _ _ E4 _ _ _ _ _ - -",
      "Am: C5 _ _ _ E5 _ _ _ _ _ D5 _ C5 _ _ _", "Dm: F5 _ _ _ _ _ E5 _ D5 _ _ _ A4 _ _ _", "G: B4 _ _ _ D5 _ _ _ C5 _ _ _ B4 _ _ _", "C: C5 _ _ _ _ _ _ _ C5 _ _ _ - - - -",
    ],
  },
  order: [
    ["signal", "Alone"], ["theme", "Full"], ["answer", "Full"], ["gears", "Full"], ["miners", "Soft"], ["miners", "High"], ["theme", "Full"], ["answer", "High"], ["gears", "Full"],
  ],
});

const SONGS: Readonly<Record<Culture, Song>> = { Norwegian: NORWEGIAN, Greek: GREEK, Arabic: ARABIC, Balkan: BALKAN, Russian: song(MALAKHIT), German: GERMAN };

/** How a tune is played: as it is, or rushed because something is about to go off. */
export type Gear = "Walk" | "Rush";
const RUSHES: Readonly<Partial<Record<Culture, Song>>> = { Russian: song(MALAKHIT_RUSH) };
export const songOf = (culture: Culture, gear: Gear): Song => (gear === "Rush" ? RUSHES[culture] : undefined) ?? SONGS[culture];

/** Steps in one part of a tune, and how long they last (seconds). */
export const partSteps = (song: Song): number => PHRASE * song.meter;
