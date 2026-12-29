// 1-bit "beeper" sound: hard square waves at constant volume, no envelopes — the character of
// early home-computer sound. Effects are synthesised on the fly; the in-game tune is original.
// The 3D caverns hand the same cues and the same tune to a modern kit instead (deep/sound.ts).
import { createKit, type Kit, type Mood } from "./deep/sound";
import { EIGHTH, TUNE } from "./tune";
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

    // The rest of the beeper's vocabulary is only heard if a 3D cavern cannot use the modern kit.
    case "Hopped":
      return [[180, 0.02]];
    case "GatesOpened":
      return arpeggio([196, 262, 330, 392], 0.04);
    case "LatchTick":
      return [[effect.left < 0.34 ? 1400 : 900, 0.015]];
    case "GatesShut":
      return arpeggio([160, 110, 80], 0.04);
    case "ChargeTaken":
      return arpeggio([440, 587, 880], 0.04);
    case "FuseLit":
      return [...Array(24).keys()].map((i) => [i % 2 === 0 ? 2400 : 0, 0.02] as const);
    case "Blast":
      return [...Array(40).keys()].map((i) => [60 + ((i * 7919) % 97) * (6 - i / 8), 0.01] as const);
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

const ARTICULATION = 0.7; // beeper staccato: sound for 70% of each step

// ── Engine ──────────────────────────────────────────────────────────────────

/** Which instruments play. `pan` is where the player is: -1 left, 1 right. */
export type Style = { readonly kind: "Beeper" } | ({ readonly kind: "Modern"; readonly pan: number } & Mood);

/** How loud the tune is next to the effects. */
export type MusicLevel = "Normal" | "Low" | "Off";
export const nextMusicLevel = (level: MusicLevel): MusicLevel => (level === "Normal" ? "Low" : level === "Low" ? "Off" : "Normal");
const VOLUME: Readonly<Record<MusicLevel, number>> = { Normal: 0.5, Low: 0.2, Off: 0 };

export type Sound = {
  /** Call from a user gesture (key/touch): browsers only start audio after one. */
  readonly unlock: () => void;
  readonly play: (effect: Effect) => void;
  readonly setStyle: (style: Style) => void;
  /** Whether the tune should be playing right now (e.g. only during play). */
  readonly setMusicActive: (active: boolean) => void;
  readonly toggleMute: () => boolean;
  readonly setMusicLevel: (level: MusicLevel) => void;
};

export const createSound = (level: MusicLevel): Sound => {
  let ctx: AudioContext | undefined;
  let master: GainNode | undefined;
  let tune: GainNode | undefined;
  let muted = false;
  let musicLevel = level;
  let musicActive = false;
  let nextNoteAt = 0;
  let noteIndex = 0;
  let style: Style = { kind: "Beeper" };
  let kit: Kit | undefined;

  /** `out` is for effects, `music` for the beeper's tune. */
  const audio = (): { readonly ac: AudioContext; readonly out: GainNode; readonly music: GainNode } | undefined => {
    if (ctx === undefined && typeof AudioContext !== "undefined") {
      ctx = new AudioContext();
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 1;
      master.connect(ctx.destination);
      tune = ctx.createGain();
      tune.gain.value = VOLUME[musicLevel];
      tune.connect(master);
    }
    return ctx !== undefined && master !== undefined && tune !== undefined ? { ac: ctx, out: master, music: tune } : undefined;
  };

  /** The modern instruments, set up the first time they are needed. */
  const modern = (): Kit | undefined => {
    const a = audio();
    if (a !== undefined) kit ??= createKit(a.ac, a.out, VOLUME[musicLevel]);
    return kit;
  };

  /** One square-wave voice stepping through `steps` from `start`, at a constant `level`. */
  const voice = (steps: Steps, start: number, level: number, part: "Effect" | "Tune" = "Effect"): void => {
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
        gain.gain.setValueAtTime(0, t + dur * (part === "Tune" ? ARTICULATION : 1));
      }
      return t + dur;
    }, start);
    osc.connect(gain).connect(part === "Tune" ? a.music : a.out);
    osc.start(start);
    osc.stop(end + 0.01);
  };

  // Look-ahead scheduler for the tune: queue notes a little ahead of the audio clock.
  const LOOKAHEAD = 0.2;
  const scheduleMusic = (): void => {
    const a = audio();
    if (a === undefined || musicLevel === "Off" || !musicActive || a.ac.state !== "running") return;
    const now = a.ac.currentTime;
    if (nextNoteAt < now) nextNoteAt = now + 0.05;
    while (nextNoteAt < now + LOOKAHEAD) {
      if (style.kind === "Modern") modern()?.step(noteIndex, nextNoteAt, style);
      else voice([[TUNE[noteIndex % TUNE.length] ?? 0, EIGHTH]], nextNoteAt, 0.07, "Tune");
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
      if (a === undefined) return;
      if (style.kind === "Modern") modern()?.cue(effect, a.ac.currentTime, style.pan);
      else voice(effectSteps(effect), a.ac.currentTime, 0.12);
    },
    setStyle: (next) => {
      style = next;
    },
    setMusicActive: (active) => {
      musicActive = active;
    },
    toggleMute: () => {
      muted = !muted;
      if (master !== undefined && ctx !== undefined) master.gain.setValueAtTime(muted ? 0 : 1, ctx.currentTime);
      return muted;
    },
    setMusicLevel: (next) => {
      musicLevel = next;
      if (ctx === undefined) return;
      tune?.gain.setTargetAtTime(VOLUME[next], ctx.currentTime, 0.04);
      kit?.setVolume(VOLUME[next], ctx.currentTime);
    },
  };
};
