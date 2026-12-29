// 1-bit "beeper" sound: hard square waves at constant volume, no envelopes — the character of
// early home-computer sound. Effects are synthesised on the fly; the tunes are original (tune.ts).
// The 3D caverns hand the same cues and their tune to a modern kit instead (deep/sound.ts).
import { createKit, type Kit, type Mood } from "./deep/sound";
import { paced, partSteps, songOf, strokes, type Bar, type Gear, type Song, type Stroke } from "./tune";
import { assertNever, type Culture, type Effect } from "./types";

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
    case "HornsBlew":
      return []; // on the long beat of the tune, where the bass is
    case "Blown":
      return [...Array(16).keys()].map((i) => [220 * Math.pow(1.09, i), 0.014] as const);
    case "GatesOpened":
      return arpeggio([196, 262, 330, 392], 0.04);
    case "LatchTick":
      return [[effect.left < 0.34 ? 1400 : 900, 0.015]];
    case "CartRang":
      return arpeggio([1568, 0, 1568, 0, 1568, 0, 1568], 0.05);
    case "CordLit":
      return [...Array(30).keys()].map((i) => [i % 3 === 0 ? 0 : 1800 + ((i * 7919) % 900), 0.014] as const);
    case "CordTick":
      return [[700 + (3 - effect.beats) * 250, 0.03]];
    case "GatesShut":
      return arpeggio([160, 110, 80], 0.04);
    case "BeltsTurned":
      return arpeggio([330, 262, 196, 262, 330, 392], 0.03);
    case "BeltsBack":
      return arpeggio([392, 330, 262, 196], 0.03);
    case "EngineMoved":
      return [];
    case "HammerFell":
      return [[120, 0.012], [80, 0.014], [55, 0.03]];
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

/** Levels of the two voices and the drum that play a tune. */
const LEAD = 0.07;
const BACKING = 0.03;
const DRUM = 0.05;

/** What the second voice plays on one step of a bar: a bass note, or a chord as a quick arpeggio. */
const backing = (bar: Bar, song: Song, beat: number): Steps => {
  const { bass, fifth, notes } = bar.chord;
  // A soft part has only the first bass note of each bar, a lonely one nothing at all.
  if (bar.section === "Alone" || (bar.section === "Soft" && beat > 0)) return [];
  switch (song.pattern[beat]) {
    case "1":
      return [[bass, song.step * 0.8]];
    case "5":
      return [[fifth, song.step * 0.8]];
    case "c":
      return arpeggio(notes, 0.022);
    default:
      return [];
  }
};

/** Drums out of a beeper: a falling blip for a stamp of the foot, a click for a clap. */
const drum = (bar: Bar, song: Song, beat: number): Steps => {
  if (bar.section === "Alone" || bar.section === "Soft") return [];
  if (song.drums.low[beat] === "X") return [130, 95, 70, 50].map((hz) => [hz, 0.009] as const);
  return song.drums.high[beat] === "X" ? [[2100, 0.002], [0, 0.002], [2900, 0.002]] : [];
};

// ── Engine ──────────────────────────────────────────────────────────────────

/** Which instruments play. */
export type Style = { readonly kind: "Beeper" } | ({ readonly kind: "Modern" } & Mood);

/** How loud the tune is next to the effects. */
export type MusicLevel = "Normal" | "Low" | "Off";
export const nextMusicLevel = (level: MusicLevel): MusicLevel => (level === "Normal" ? "Low" : level === "Low" ? "Off" : "Normal");
const VOLUME: Readonly<Record<MusicLevel, number>> = { Normal: 0.5, Low: 0.2, Off: 0 };

/** Where something is heard: `pan` from -1 (left) to 1 (right), `near` from 0 (hardly to be heard) to 1. */
export type Heard = { readonly pan: number; readonly near: number };

export type Sound = {
  /** Call from a user gesture (key/touch): browsers only start audio after one. */
  readonly unlock: () => void;
  readonly play: (effect: Effect, heard: Heard) => void;
  readonly setStyle: (style: Style) => void;
  /** Which tune belongs to where the player is, how much of the air there is used up (0 to 1), how many
   *  ticks the cavern has run, and how the tune should go. */
  readonly setPlace: (culture: Culture, used: number, tick: number, gear: Gear) => void;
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
  /** Which tune, how many steps into it, and how much air is gone. */
  let culture: Culture = "Norwegian";
  let position = 0;
  let airUsed = 0;
  /** For a tune that follows the cavern's clock: its step 0, and when that was (audio time). */
  let origin = 0;
  let zero = 0;
  /** How it is played. A clocked tune changes at the end of a bar, `turnAt` seconds into the cavern, and goes
   *  on with the slow version where it left it (`resume`). */
  let gear: Gear = "Walk";
  let wanted: Gear = "Walk";
  let turnAt = 0;
  let resume = 0;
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
  const voice = (steps: Steps, start: number, level: number, to: AudioNode): void => {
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
        gain.gain.setValueAtTime(0, t + dur);
      }
      return t + dur;
    }, start);
    osc.connect(gain).connect(to);
    osc.start(start);
    osc.stop(end + 0.01);
  };

  const lead = ({ at, seconds, hz, from }: Stroke, to: AudioNode): void =>
    voice(from === hz ? [[hz, seconds]] : [[from, 0.03], [(from + hz) / 2, 0.03], [hz, seconds - 0.06]], at, LEAD, to);

  // Look-ahead scheduler for the tune: queue notes a little ahead of the audio clock.
  const LOOKAHEAD = 0.2;
  /** When a clocked tune's cavern began: early, by as much as the device plays late. */
  const began = (ac: AudioContext): number =>
    zero - Math.min(0.15, [ac.baseLatency, ac.outputLatency].reduce((sum, lag) => sum + (Number.isFinite(lag) ? lag : 0), 0));
  /** When step `index` of it is due. */
  const due = (index: number, step: number, ac: AudioContext): number => began(ac) + (index - origin) * step;
  /** The next whole part of a tune from `index` on. */
  const nextPart = (index: number, song: Song): number => Math.ceil(index / partSteps(song)) * partSteps(song);
  /** Go over to the other version of the tune: the fast one from its beginning. */
  const shift = (): void => {
    if (gear === "Walk") resume = position;
    gear = wanted;
    const song = songOf(culture, gear);
    position = gear === "Rush" ? 0 : nextPart(resume, song);
    origin = position - Math.round(turnAt / song.step);
  };
  const scheduleMusic = (): void => {
    const a = audio();
    if (a === undefined || musicLevel === "Off" || !musicActive || a.ac.state !== "running") return;
    const now = a.ac.currentTime;
    /** Skip what is already past, and start over from here after a jump in time. */
    const settle = (): void => {
      const { pace, step } = songOf(culture, gear);
      if (pace.kind === "Clocked") {
        const next = origin + Math.max(0, Math.ceil((now + 0.005 - due(origin, step, a.ac)) / step));
        // What is only just late, such as the very first note, is still played.
        const missed = position === next - 1 && due(position, step, a.ac) > now - 0.1;
        if ((position < next && !missed) || position > next + 3) position = next;
        nextNoteAt = Math.max(now + 0.005, due(position, step, a.ac));
      } else if (nextNoteAt < now) nextNoteAt = now + 0.05;
    };
    settle();
    while (nextNoteAt < now + LOOKAHEAD) {
      if (gear !== wanted && nextNoteAt > began(a.ac) + turnAt - 0.02) {
        shift();
        settle();
      }
      const at = nextNoteAt;
      const song = paced(songOf(culture, gear), airUsed);
      const beat = position % song.meter;
      const bar = song.bars[Math.floor(position / song.meter) % song.bars.length];
      if (style.kind === "Modern") modern()?.step(song, position, at, style);
      else if (bar) {
        const note = bar.melody[beat];
        if (note) strokes(note, song, at).forEach((stroke) => lead(stroke, a.music));
        voice(backing(bar, song, beat), at, BACKING, a.music);
        voice(drum(bar, song, beat), at, DRUM, a.music);
      }
      nextNoteAt += song.step;
      position += 1;
    }
  };
  setInterval(scheduleMusic, 50);

  return {
    unlock: () => {
      const a = audio();
      if (a !== undefined && a.ac.state === "suspended") void a.ac.resume();
    },
    play: (effect, { pan, near }) => {
      if (effect.kind === "CavernEntered") {
        // A new try goes on with the next part, so that a hard cavern is not always the same few bars.
        origin = position = nextPart(gear === "Walk" ? position : resume, songOf(culture, "Walk"));
        gear = wanted = "Walk";
      }
      const a = audio();
      if (a === undefined) return;
      if (style.kind === "Modern") modern()?.cue(effect, a.ac.currentTime, { pan, near }, style);
      else voice(effectSteps(effect), a.ac.currentTime, 0.12 * near, a.out);
    },
    setStyle: (next) => {
      style = next;
    },
    setPlace: (next, used, tick, how) => {
      airUsed = used;
      // The two clocks are compared once a frame, so even the difference out unless it really jumped.
      const start = (ctx?.currentTime ?? 0) - tick * TICK;
      zero = Math.abs(start - zero) > 0.08 ? start : zero + (start - zero) * 0.05;
      if (culture !== next) {
        culture = next;
        origin = position = 0;
        gear = wanted = "Walk";
      }
      if (wanted === how) return;
      wanted = how;
      // On to the fast version with the next bar of the slow one, and back when a part of it is over.
      const song = songOf(culture, gear);
      const elapsed = tick * TICK;
      const every = song.step * (how === "Rush" ? song.meter : partSteps(song));
      const from = gear === "Rush" ? turnAt : 0;
      turnAt = from + Math.ceil((elapsed - from) / every) * every;
      if (how === "Walk") kit?.hush((ctx?.currentTime ?? 0));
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
