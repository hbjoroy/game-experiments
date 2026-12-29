// "Shift Change": an original, looping minor-key tune in eighth notes. The beeper plays it bare;
// the 3D caverns play the same notes with a band around them (deep/sound.ts).

const SEMITONES: Readonly<Record<string, number>> = { C: 0, "C#": 1, D: 2, "D#": 3, E: 4, F: 5, "F#": 6, G: 7, "G#": 8, A: 9, "A#": 10, B: 11 };

/** Pitch of a note like "G#3" in Hz; "-" is a rest (0). */
const pitch = (note: string): number => {
  const step = SEMITONES[note.slice(0, -1)];
  return step === undefined ? 0 : 440 * Math.pow(2, (step - 9) / 12 + Number(note.slice(-1)) - 4);
};
const notes = (line: string): readonly number[] => line.split(" ").map(pitch);

export const TUNE: readonly number[] = [
  "A3 C4 E4 A4 G4 E4 C4 E4", "F3 A3 C4 F4 E4 C4 A3 C4", "D3 F3 A3 D4 C4 A3 F3 A3", "E3 G#3 B3 E4 D4 B3 G#3 B3",
  "A3 C4 E4 A4 B4 C5 B4 A4", "G4 E4 C4 E4 G4 A4 G4 E4", "F4 D4 B3 D4 F4 E4 D4 B3", "C4 E4 B3 G#3 A3 - A3 -",
  "E4 A4 C5 A4 E4 A4 C5 E5", "D5 C5 B4 A4 G#4 A4 B4 G#4", "A4 E4 C4 E4 A4 E4 C4 E4", "B3 D4 G#4 B4 A4 - A3 -",
].flatMap(notes);

/** Seconds per eighth note (~200 bpm in quarters). */
export const EIGHTH = 0.15;
export const BAR = 8;
export const BARS = TUNE.length / BAR;

/** The harmony under each bar: a bass note for each half of it, and a chord. */
export type Harmony = { readonly bass: readonly number[]; readonly chord: readonly number[] };
export const HARMONY: readonly Harmony[] = (
  [
    ["A1 A1", "A3 E4 G4 C5"], ["F1 F1", "A3 E4 F4 C5"], ["D1 D1", "A3 D4 F4 C5"], ["E1 E1", "G#3 D4 E4 B4"],
    ["A1 A1", "A3 E4 G4 B4"], ["C2 C2", "G3 E4 A4 C5"], ["D1 B1", "A3 D4 F4 B4"], ["E1 A1", "G#3 D4 E4 B4"],
    ["A1 A1", "A3 E4 G4 C5"], ["E1 E1", "G#3 D4 E4 B4"], ["F1 F1", "A3 C4 E4 G4"], ["E1 A1", "G#3 D4 E4 B4"],
  ] as const
).map(([bass, chord]) => ({ bass: notes(bass), chord: notes(chord) }));
