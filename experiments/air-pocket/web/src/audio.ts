// 1-bit "beeper" sound: hard square waves at constant volume, no envelopes — the character of
// early home-computer sound. Effects are synthesised on the fly; the in-game tune is original.
import { assertNever, type Effect } from "./types";

/** Pitch steps: [frequency Hz (0 = silence), duration seconds]. */
type Steps = readonly (readonly [number, number])[];

const TICK = 1 / 60;

// ── Effects ─────────────────────────────────────────────────────────────────

// Pitch shapes follow the original beeper routines (per the SkoolKit disassembly): the tone's
// period is proportional to the distance from the top of the jump, and grows with fall length.

/** Jump: sharp peak at the top of the arc (frame 15.5 of 32), falling away on both sides. */
const jumpPitch = (frame: number): number => 1400 / (1 + Math.abs(frame - 15.5) * 0.55);

/** Falling: starts low and keeps dropping, period ∝ how long you've been falling. */
const fallPitch = (drop: number): number => Math.max(55, 700 / (2 + drop / 4));

/** Stepped downward zap. */
const DEATH: Steps = [...Array(40).keys()].map((i) => [900 * Math.pow(0.93, i) + 60 * (i % 2), 0.012] as const);

const arpeggio = (freqs: readonly number[], each: number): Steps => freqs.map((f) => [f, each] as const);

const effectSteps = (effect: Effect): Steps => {
  switch (effect.kind) {
    case "Jumped":
      return []; // the sound comes from the per-tick JumpStep cues
    case "JumpStep":
      return [[jumpPitch(effect.frame), TICK]];
    case "FallStep":
      return [[fallPitch(effect.drop), TICK]];
    case "Landed":
      return []; // the original lands silently

    case "ItemCollected":
      return arpeggio([1568, 2093, 2637], 0.03);
    case "ExitOpened":
      return arpeggio([523, 659, 784, 1047, 0, 1047], 0.07);
    case "Died":
      return DEATH;
    case "AirCounted":
      // A ticker whose pitch rises as the air is counted down.
      return effect.air % 60 < 30 ? [[300 + 1800 * (1 - Math.min(effect.air, 5400) / 5400), 0.012]] : [];
    case "CavernCleared":
      return arpeggio([392, 523, 659, 784, 1047], 0.06);
    case "CavernEntered":
      return arpeggio([262, 0, 262, 392], 0.05);
    case "ExtraLife":
      return arpeggio([1047, 1319, 1568, 2093, 1568, 2093], 0.05);
    case "GameOver":
      return arpeggio([392, 0, 349, 0, 311, 0, 262], 0.12);
    case "Victory":
      return arpeggio([523, 659, 784, 1047, 0, 784, 1047, 0, 1319], 0.1);
    default:
      return assertNever(effect);
  }
};

// ── Music ───────────────────────────────────────────────────────────────────

const NOTE: Readonly<Record<string, number>> = {
  D3: 146.83, E3: 164.81, F3: 174.61, G3: 196.0, "G#3": 207.65, A3: 220.0, B3: 246.94,
  C4: 261.63, D4: 293.66, E4: 329.63, F4: 349.23, G4: 392.0, "G#4": 415.3, A4: 440.0, B4: 493.88,
  C5: 523.25, D5: 587.33, E5: 659.25,
};

/** "Shift Change" — an original, looping minor-key tune in eighth notes. "-" is a rest. */
const TUNE = [
  "A3 C4 E4 A4 G4 E4 C4 E4", "F3 A3 C4 F4 E4 C4 A3 C4", "D3 F3 A3 D4 C4 A3 F3 A3", "E3 G#3 B3 E4 D4 B3 G#3 B3",
  "A3 C4 E4 A4 B4 C5 B4 A4", "G4 E4 C4 E4 G4 A4 G4 E4", "F4 D4 B3 D4 F4 E4 D4 B3", "C4 E4 B3 G#3 A3 - A3 -",
  "E4 A4 C5 A4 E4 A4 C5 E5", "D5 C5 B4 A4 G#4 A4 B4 G#4", "A4 E4 C4 E4 A4 E4 C4 E4", "B3 D4 G#4 B4 A4 - A3 -",
].flatMap((bar) => bar.split(" ").map((n) => NOTE[n] ?? 0));

const EIGHTH = 0.15; // seconds per eighth note (~200 bpm in quarters)
const ARTICULATION = 0.7; // beeper staccato: sound for 70% of each step

// ── Engine ──────────────────────────────────────────────────────────────────

export type Sound = {
  /** Call from a user gesture (key/touch): browsers only start audio after one. */
  readonly unlock: () => void;
  readonly play: (effect: Effect) => void;
  /** Whether the tune should be playing right now (e.g. only during play). */
  readonly setMusicActive: (active: boolean) => void;
  readonly toggleMute: () => boolean;
  readonly toggleMusic: () => boolean;
};

export const createSound = (): Sound => {
  let ctx: AudioContext | undefined;
  let master: GainNode | undefined;
  let muted = false;
  let musicOn = true;
  let musicActive = false;
  let nextNoteAt = 0;
  let noteIndex = 0;

  const audio = (): { readonly ac: AudioContext; readonly out: GainNode } | undefined => {
    if (ctx === undefined && typeof AudioContext !== "undefined") {
      ctx = new AudioContext();
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 1;
      master.connect(ctx.destination);
    }
    return ctx !== undefined && master !== undefined ? { ac: ctx, out: master } : undefined;
  };

  /** One square-wave voice stepping through `steps` from `start`, at a constant `level`. */
  const voice = (steps: Steps, start: number, level: number, articulation = 1): void => {
    const a = audio();
    if (a === undefined || steps.length === 0) return;
    const osc = a.ac.createOscillator();
    const gain = a.ac.createGain();
    osc.type = "square";
    gain.gain.setValueAtTime(0, start);
    const end = steps.reduce((t, [freq, dur]) => {
      if (freq > 0) {
        osc.frequency.setValueAtTime(freq, t);
        gain.gain.setValueAtTime(level, t);
        gain.gain.setValueAtTime(0, t + dur * articulation);
      }
      return t + dur;
    }, start);
    osc.connect(gain).connect(a.out);
    osc.start(start);
    osc.stop(end + 0.01);
  };

  // Look-ahead scheduler for the tune: queue notes a little ahead of the audio clock.
  const LOOKAHEAD = 0.2;
  const scheduleMusic = (): void => {
    const a = audio();
    if (a === undefined || !musicOn || !musicActive || a.ac.state !== "running") return;
    const now = a.ac.currentTime;
    if (nextNoteAt < now) nextNoteAt = now + 0.05;
    while (nextNoteAt < now + LOOKAHEAD) {
      voice([[TUNE[noteIndex % TUNE.length] ?? 0, EIGHTH]], nextNoteAt, 0.07, ARTICULATION);
      nextNoteAt += EIGHTH;
      noteIndex += 1;
    }
  };
  setInterval(scheduleMusic, 50);

  return {
    unlock: () => {
      const a = audio();
      if (a !== undefined && a.ac.state === "suspended") void a.ac.resume();
    },
    play: (effect) => {
      if (effect.kind === "CavernEntered") noteIndex = 0;
      const a = audio();
      if (a !== undefined) voice(effectSteps(effect), a.ac.currentTime, 0.12);
    },
    setMusicActive: (active) => {
      musicActive = active;
    },
    toggleMute: () => {
      muted = !muted;
      if (master !== undefined && ctx !== undefined) master.gain.setValueAtTime(muted ? 0 : 1, ctx.currentTime);
      return muted;
    },
    toggleMusic: () => {
      musicOn = !musicOn;
      return musicOn;
    },
  };
};
