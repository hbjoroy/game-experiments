// The sound of the 3D caverns: the same kind of tune and the same cues as the beeper, played by a band in
// a large metal room. Everything is synthesised. It works on any audio context, so it can also be
// rendered to a file and looked at.
import { assertNever, type Effect } from "../types";
import { strokes, type Bar, type Song } from "../tune";
import { clamp, mix, random, smooth } from "./kit-math";

/** What the music should feel like right now. */
export type Mood = {
  /** 0: the lone beeper of the flat caverns. 1: the whole band. */
  readonly open: number;
  /** Air is running out. */
  readonly pressure: "Calm" | "Urgent";
  /** What explosions break here. */
  readonly charges: "Rock" | "Ice";
  /** How far down a mine this is, 0 to 1: the deeper, the duller the music. */
  readonly depth: number;
};

type Env = { readonly at: number; readonly level: number; readonly attack?: number; readonly decay: number };
type Sends = { readonly pan?: number; readonly room?: number; readonly echo?: number };

/** Partials of struck metal: not multiples of each other, so it clanks instead of singing. */
const ANVIL = [1, 1.51, 2.36, 2.97, 4.12, 5.43] as const;

/** `volume`: how loud the music is, 0 to 1. The cues are not affected. */
export const createKit = (ac: BaseAudioContext, out: AudioNode, volume: number) => {
  // ── Mixer ────────────────────────────────────────────────────────────────
  const limiter = ac.createDynamicsCompressor();
  limiter.threshold.value = -9;
  limiter.ratio.value = 14;
  limiter.attack.value = 0.002;
  limiter.release.value = 0.16;
  limiter.connect(out);

  const bus = (to: AudioNode, level: number): GainNode => {
    const g = ac.createGain();
    g.gain.value = level;
    g.connect(to);
    return g;
  };
  /** The band goes through one filter, which opens as the cavern unfolds, and dips for explosions. */
  const music = bus(limiter, volume);
  const duck = bus(music, 1);
  const tone = ac.createBiquadFilter();
  tone.type = "lowpass";
  tone.frequency.value = 18000;
  tone.connect(duck);
  const band = bus(tone, 0.8);
  /** Pads and bass make way for every kick. */
  const pumped = bus(band, 1);
  const cues = bus(limiter, 0.85);

  const noise = (() => {
    const buffer = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate);
    const r = random(5);
    buffer.copyToChannel(Float32Array.from({ length: buffer.length }, () => r() * 2 - 1), 0);
    return buffer;
  })();

  /** The echo of the cavern: noise that fades and darkens. */
  const room = ac.createConvolver();
  room.buffer = (() => {
    const seconds = 1.7;
    const buffer = ac.createBuffer(2, ac.sampleRate * seconds, ac.sampleRate);
    [11, 23].forEach((seed, channel) => {
      const r = random(seed);
      let low = 0;
      buffer.copyToChannel(
        Float32Array.from({ length: buffer.length }, (_, i) => {
          const t = i / buffer.length;
          low = mix(r() * 2 - 1, low, clamp(0.25 + t * 0.7, 0, 0.94));
          return low * Math.exp(-5.5 * t) * smooth(0, 0.012, t);
        }),
        channel,
      );
    });
    return buffer;
  })();
  room.connect(bus(limiter, 0.55));
  const musicRoom = bus(room, volume);

  /** Ping-pong delay, dotted, for the tune. */
  const echo = ac.createGain();
  const [left, right] = [-0.7, 0.7].map((pan) => {
    const d = ac.createDelay(1);
    d.delayTime.value = 0.336;
    const p = ac.createStereoPanner();
    p.pan.value = pan;
    d.connect(p).connect(bus(band, 0.5));
    return d;
  }) as [DelayNode, DelayNode];
  echo.connect(left).connect(bus(right, 0.55));
  right.connect(bus(left, 0.55));
  /** Three steps of whatever is playing. */
  let repeat = 0.336;
  const retime = (seconds: number, at: number): void => {
    if (Math.abs(seconds - repeat) < 0.001) return;
    repeat = seconds;
    [left, right].forEach((d) => d.delayTime.setValueAtTime(seconds, at));
  };

  // ── Voices ───────────────────────────────────────────────────────────────

  const envelope = ({ at, level, attack = 0.003, decay }: Env): GainNode => {
    const g = ac.createGain();
    g.gain.setValueAtTime(0, at);
    g.gain.linearRampToValueAtTime(level, at + attack);
    g.gain.exponentialRampToValueAtTime(Math.max(level * 0.001, 0.00001), at + attack + decay);
    return g;
  };
  // Notes share their sends and pan positions, rounded a little: fewer nodes for a phone to run.
  const shared = <N extends AudioNode>(make: (value: number) => N): ((value: number) => N) => {
    const made = new Map<number, N>();
    return (value) => {
      const key = Math.round(value * 10) / 10;
      const node = made.get(key) ?? make(key);
      made.set(key, node);
      return node;
    };
  };
  const cueToRoom = shared((wet) => bus(room, wet));
  const musicToRoom = shared((wet) => bus(musicRoom, wet));
  const toEcho = shared((wet) => bus(echo, wet));
  const panners = new Map<AudioNode, (pan: number) => StereoPannerNode>();
  const panned = (to: AudioNode, pan: number): AudioNode => {
    if (Math.abs(pan) < 0.05) return to;
    const at = panners.get(to) ?? shared((value) => {
      const p = ac.createStereoPanner();
      p.pan.value = value;
      p.connect(to);
      return p;
    });
    panners.set(to, at);
    return at(pan);
  };
  const route = (node: AudioNode, to: AudioNode, { pan = 0, room: wet = 0, echo: repeat = 0 }: Sends): void => {
    node.connect(panned(to, pan));
    if (wet > 0) node.connect((to === cues ? cueToRoom : musicToRoom)(wet));
    if (repeat > 0) node.connect(toEcho(repeat));
  };
  const run = (source: OscillatorNode | AudioBufferSourceNode, at: number, seconds: number): void => {
    source.start(at);
    source.stop(at + seconds + 0.05);
  };

  /** A tone that may slide from one pitch to another, through a filter that may move too. */
  const note = (
    to: AudioNode,
    o: Env & Sends & {
      readonly type: OscillatorType;
      readonly hz: number;
      readonly slide?: number;
      readonly slideTime?: number;
      readonly cutoff?: readonly [number, number];
      readonly bite?: number;
      readonly detune?: readonly number[];
    },
  ): void => {
    const seconds = (o.attack ?? 0.003) + o.decay;
    const env = envelope(o);
    const input = o.cutoff ? ac.createBiquadFilter() : env;
    if (o.cutoff && input instanceof BiquadFilterNode) {
      input.type = "lowpass";
      input.Q.value = o.bite ?? 1;
      input.frequency.setValueAtTime(o.cutoff[0], o.at);
      input.frequency.exponentialRampToValueAtTime(o.cutoff[1], o.at + seconds * 0.8);
      input.connect(env);
    }
    (o.detune ?? [0]).forEach((cents) => {
      const osc = ac.createOscillator();
      osc.type = o.type;
      osc.detune.value = cents;
      osc.frequency.setValueAtTime(o.hz, o.at);
      if (o.slide !== undefined) osc.frequency.exponentialRampToValueAtTime(o.slide, o.at + (o.slideTime ?? seconds));
      osc.connect(input);
      run(osc, o.at, seconds);
    });
    route(env, to, o);
  };

  /** Filtered noise: air, sparks, grit, the body of an explosion. */
  const hiss = (to: AudioNode, o: Env & Sends & { readonly filter: BiquadFilterType; readonly hz: number; readonly slide?: number; readonly q?: number }): void => {
    const seconds = (o.attack ?? 0.003) + o.decay;
    const source = ac.createBufferSource();
    source.buffer = noise;
    source.loop = true;
    source.loopStart = (o.at * 7.3) % 1;
    const f = ac.createBiquadFilter();
    f.type = o.filter;
    f.Q.value = o.q ?? 0.8;
    f.frequency.setValueAtTime(o.hz, o.at);
    if (o.slide !== undefined) f.frequency.exponentialRampToValueAtTime(o.slide, o.at + seconds);
    const env = envelope(o);
    source.connect(f).connect(env);
    run(source, o.at, seconds);
    route(env, to, o);
  };

  const clank = (to: AudioNode, hz: number, o: Env & Sends): void =>
    ANVIL.forEach((partial, i) => note(to, { ...o, type: i % 2 === 0 ? "sine" : "triangle", hz: hz * partial, level: o.level / (i + 1.5), decay: o.decay / (1 + i * 0.45) }));

  /** A glassy bell: two sines, the upper one short. */
  const bell = (to: AudioNode, hz: number, o: Env & Sends): void => {
    note(to, { ...o, type: "sine", hz });
    note(to, { ...o, type: "sine", hz: hz * 2.76, level: o.level * 0.35, decay: o.decay * 0.3 });
    note(to, { ...o, type: "triangle", hz: hz * 2, level: o.level * 0.22, decay: o.decay * 0.6 });
  };

  // ── The band ─────────────────────────────────────────────────────────────

  const kick = (at: number, level: number): void => {
    note(band, { type: "sine", hz: 150, slide: 46, slideTime: 0.09, at, level, decay: 0.3 });
    hiss(band, { filter: "highpass", hz: 2500, at, level: level * 0.12, decay: 0.012 });
    pumped.gain.setTargetAtTime(0.42, at, 0.008);
    pumped.gain.setTargetAtTime(1, at + 0.07, 0.09);
  };
  const snare = (at: number, level: number): void => {
    hiss(band, { filter: "bandpass", hz: 1900, q: 0.7, at, level, decay: 0.16, room: 0.35 });
    note(band, { type: "triangle", hz: 210, slide: 150, at, level: level * 0.7, decay: 0.09 });
  };
  const hat = (at: number, level: number, decay: number): void => hiss(band, { filter: "highpass", hz: 8200, at, level, decay, pan: 0.18 });

  const pad = (chord: readonly number[], at: number, level: number, seconds: number): void =>
    chord.forEach((hz, i) =>
      note(pumped, { type: "sawtooth", hz, detune: [-9, 8], cutoff: [420, 1250], at, level, attack: 0.3, decay: seconds, pan: (i - 1) * 0.6, room: 0.3 }));

  const bass = (hz: number, at: number, level: number, seconds: number): void => {
    note(pumped, { type: "sawtooth", hz: hz * 2, detune: [-5, 5], cutoff: [900, 150], bite: 5, at, level: level * 0.55, decay: seconds });
    note(pumped, { type: "sine", hz, at, level, decay: seconds });
  };

  const beep = (hz: number, at: number, level: number, seconds: number): void => {
    const osc = ac.createOscillator();
    osc.type = "square";
    osc.frequency.value = hz;
    const g = ac.createGain();
    g.gain.setValueAtTime(level, at);
    g.gain.setValueAtTime(0, at + seconds);
    osc.connect(g);
    route(g, music, {});
    run(osc, at, seconds);
  };

  /** The darbuka: a deep stroke in the middle of the skin, a sharp one at its edge. */
  const dum = (at: number, level: number): void => note(band, { type: "sine", hz: 118, slide: 74, slideTime: 0.05, at, level, decay: 0.24, pan: 0.15, room: 0.15 });
  const tek = (at: number, level: number): void => {
    hiss(band, { filter: "bandpass", hz: 3100, q: 1.6, at, level, decay: 0.05, pan: 0.28, room: 0.3 });
    note(band, { type: "triangle", hz: 540, slide: 430, at, level: level * 0.6, decay: 0.045, pan: 0.28 });
  };

  /** The oud: a pair of gut strings and the click of the plectrum. */
  const oud = ({ hz, from }: { readonly hz: number; readonly from: number }, at: number, level: number, seconds: number): void => {
    note(band, { type: "sawtooth", hz: from, slide: hz, slideTime: 0.07, detune: [-7, 6], cutoff: [3400, 480], bite: 3, at, level, decay: 0.12 + seconds * 1.1, pan: -0.12, room: 0.16, echo: 0.18 });
    hiss(band, { filter: "bandpass", hz: 2400, q: 2, at, level: level * 0.5, decay: 0.012, pan: -0.12 });
  };
  /** Violins doubling the tune. */
  const strings = (hz: number, at: number, level: number, seconds: number): void =>
    note(band, { type: "sawtooth", hz: hz * 0.985, slide: hz, slideTime: 0.08, detune: [-11, 0, 10], cutoff: [1300, 2600], at, level, attack: 0.05, decay: 0.12 + seconds, pan: 0.3, room: 0.45 });

  /** A brass instrument: the tone brightens as the air gets going, holds, and stops when the breath does.
   *  `shine`: how many times the pitch its overtones reach. */
  const brass = (hz: number, at: number, seconds: number, o: { readonly level: number; readonly shine: number; readonly soft?: number } & Sends): void => {
    const attack = o.soft ?? 0.016;
    const hold = Math.max(0.03, seconds - attack);
    const f = ac.createBiquadFilter();
    f.type = "lowpass";
    f.Q.value = 1.4;
    f.frequency.setValueAtTime(hz * 1.2, at);
    f.frequency.exponentialRampToValueAtTime(Math.min(11000, hz * o.shine), at + attack + 0.03);
    f.frequency.exponentialRampToValueAtTime(Math.min(9000, hz * o.shine * 0.55), at + attack + 0.03 + hold);
    const g = ac.createGain();
    g.gain.setValueAtTime(0, at);
    g.gain.linearRampToValueAtTime(o.level, at + attack);
    g.gain.linearRampToValueAtTime(o.level * 0.72, at + attack + hold);
    g.gain.linearRampToValueAtTime(0, at + attack + hold + 0.045);
    [-7, 6].forEach((cents) => {
      const osc = ac.createOscillator();
      osc.type = "sawtooth";
      osc.detune.value = cents;
      osc.frequency.setValueAtTime(hz * 0.965, at);
      osc.frequency.exponentialRampToValueAtTime(hz, at + attack + 0.02);
      osc.connect(f);
      run(osc, at, attack + hold + 0.05);
    });
    f.connect(g);
    route(g, band, o);
  };
  /** Short notes low down: the tuba, with a little sub under it. */
  const tuba = (hz: number, at: number, level: number, seconds: number): void => {
    note(pumped, { type: "sawtooth", hz: hz * 0.97, slide: hz, slideTime: 0.03, detune: [-4, 4], cutoff: [hz * 7, hz * 2], bite: 1.5, at, level: level * 0.7, attack: 0.012, decay: seconds, pan: -0.1 });
    note(pumped, { type: "sine", hz, at, level, attack: 0.008, decay: seconds });
  };
  /** The big drum on its strap: a beater on one side, a thin stick on the other. */
  const tapan = (at: number, level: number): void => {
    note(band, { type: "sine", hz: 105, slide: 58, slideTime: 0.07, at, level, decay: 0.34, pan: 0.1, room: 0.18 });
    hiss(band, { filter: "lowpass", hz: 900, at, level: level * 0.4, decay: 0.03, pan: 0.1 });
  };
  const stick = (at: number, level: number): void => hiss(band, { filter: "bandpass", hz: 4200, q: 1.2, at, level, decay: 0.035, pan: 0.32, room: 0.25 });

  /** A choir of deep voices: buzzing throats, shaped by a mouth that sings "oh". */
  const choir = (() => {
    let mouth: { readonly input: AudioNode; readonly waver: AudioNode } | undefined;
    const open = (): { readonly input: AudioNode; readonly waver: AudioNode } => {
      if (mouth) return mouth;
      const input = ac.createGain();
      ([[430, 5, 1], [780, 7, 0.55], [2350, 9, 0.12]] as const).forEach(([hz, q, level]) => {
        const f = ac.createBiquadFilter();
        f.type = "bandpass";
        f.frequency.value = hz;
        f.Q.value = q;
        input.connect(f).connect(bus(pumped, level * 2.4));
        f.connect(bus(musicRoom, level * 1.5));
      });
      // The chest, which the mouth does not shape.
      const chest = ac.createBiquadFilter();
      chest.type = "lowpass";
      chest.frequency.value = 230;
      input.connect(chest).connect(bus(pumped, 0.8));
      const lfo = ac.createOscillator();
      lfo.frequency.value = 5.1;
      const waver = ac.createGain();
      waver.gain.value = 11; // cents
      lfo.connect(waver);
      lfo.start();
      mouth = { input, waver };
      return mouth;
    };
    return (hz: number, at: number, level: number, seconds: number): void => {
      const { input, waver } = open();
      const [attack, release] = [Math.min(0.16, seconds * 0.4), 0.22];
      const g = ac.createGain();
      g.gain.setValueAtTime(0, at);
      g.gain.linearRampToValueAtTime(level, at + attack);
      g.gain.setValueAtTime(level, at + Math.max(attack, seconds - 0.05));
      g.gain.linearRampToValueAtTime(0, at + seconds + release);
      g.connect(input);
      [-13, 9].forEach((cents) => {
        const osc = ac.createOscillator();
        osc.type = "sawtooth";
        osc.detune.value = cents;
        osc.frequency.setValueAtTime(hz * 0.985, at);
        osc.frequency.exponentialRampToValueAtTime(hz, at + attack);
        waver.connect(osc.detune);
        osc.connect(g);
        run(osc, at, seconds + release);
      });
    };
  })();
  /** A balalaika: three thin strings, struck with a finger. */
  const balalaika = (hz: number, at: number, level: number, seconds: number, pan: number): void => {
    note(band, { type: "sawtooth", hz, detune: [-6, 5], cutoff: [Math.min(9000, hz * 11), hz * 2.2], bite: 1.6, at, level, attack: 0.002, decay: 0.1 + seconds * 0.55, pan, room: 0.2 });
    note(band, { type: "square", hz: hz * 2, at, level: level * 0.16, decay: 0.07, pan });
    hiss(band, { filter: "bandpass", hz: 3400, q: 1.5, at, level: level * 0.45, decay: 0.014, pan });
  };
  /** The one as big as a door, which plays the bass. */
  const contrabass = (hz: number, at: number, level: number, seconds: number): void => {
    note(pumped, { type: "sawtooth", hz, detune: [-3, 4], cutoff: [hz * 9, hz * 1.6], bite: 2, at, level: level * 0.75, decay: 0.16 + seconds });
    note(pumped, { type: "sine", hz, at, level, decay: 0.14 + seconds });
  };
  const tambourine = (at: number, level: number): void => {
    hiss(band, { filter: "highpass", hz: 6800, at, level, decay: 0.09, pan: -0.3, room: 0.2 });
    hiss(band, { filter: "bandpass", hz: 9500, q: 6, at: at + 0.012, level: level * 0.8, decay: 0.14, pan: -0.3 });
  };

  /** The voice of the machines: two hard tones, almost the same, that open and close quickly. */
  const synth = (hz: number, at: number, level: number, seconds: number, pan: number): void =>
    note(band, { type: "square", hz, detune: [-6, 7], cutoff: [Math.min(8000, hz * 9), hz * 2.4], bite: 3, at, level, attack: 0.006, decay: 0.1 + seconds * 0.9, pan, room: 0.18, echo: 0.22 });
  /** Its bass, short and always the same. */
  const pulse = (hz: number, at: number, level: number, seconds: number): void => {
    note(pumped, { type: "sawtooth", hz: hz * 2, detune: [-4, 5], cutoff: [1500, 190], bite: 7, at, level: level * 0.6, decay: seconds });
    note(pumped, { type: "sine", hz, at, level, decay: seconds });
  };
  /** Steam let out of a valve, for a cymbal. */
  const valve = (at: number, level: number, decay: number, pan: number): void => hiss(band, { filter: "bandpass", hz: 6800, slide: 4200, q: 0.9, at, level, decay, pan, room: 0.12 });
  /** A plate of iron, for a snare. */
  const plate = (at: number, level: number): void => {
    clank(band, 290, { at, level: level * 0.55, decay: 0.16, room: 0.3, pan: -0.15 });
    hiss(band, { filter: "bandpass", hz: 2400, q: 0.8, at, level, decay: 0.12, room: 0.3, pan: -0.15 });
  };

  type Moment = { readonly song: Song; readonly bar: Bar; readonly beat: number; readonly round: number; readonly at: number; readonly open: number; readonly urgent: boolean; readonly depth: number };

  const oudBand = ({ song, bar: { melody: line, chord, section }, beat, round, at, open, urgent }: Moment): void => {
    const melody = line[beat];
    if (melody) {
      const seconds = melody.steps * song.step;
      if (section === "Soft") {
        bell(band, melody.hz * 2, { at, level: 0.055 * open, decay: 0.7 + seconds, room: 0.5, echo: 0.3, pan: 0.2 });
        oud({ hz: melody.hz / 2, from: melody.hz / 2 }, at, 0.05 * open, seconds);
      } else strokes(melody, song, at).forEach((s) => oud(s, s.at, 0.085 * open, s.seconds));
      if (section === "High") strings(melody.hz * 2, at, 0.021 * open, seconds);
    }
    if (open < 0.12) return;
    if (beat === 0) pad(chord.notes, at, 0.024 * open, song.meter * song.step * 1.15);
    const low = { "1": chord.bass, "5": chord.fifth }[song.pattern[beat] ?? ""];
    if (low !== undefined && (section !== "Soft" || beat === 0)) bass(low, at, 0.17 * open, song.step * (section === "Soft" ? 8 : 2.6));

    // The first part starts without drums; soft ones keep only the darbuka.
    const drums = section === "Alone" ? (round % song.bars.length >= 3 ? "All" : "None") : section === "Soft" ? "Light" : "All";
    if (drums === "None") return;
    const [deep, sharp] = [song.drums.low[beat], song.drums.high[beat]];
    if (deep === "X") dum(at, 0.26 * open);
    if (sharp === "X" || sharp === "x") tek(at, (sharp === "X" ? 0.2 : 0.13) * open);
    if (drums === "All" && beat === 0) kick(at, 0.4);
    if (drums === "All" && sharp === "X") snare(at, 0.13);
    if (drums === "All" && (beat % 2 === 0 || urgent)) hat(at, beat % 4 === 2 ? 0.04 : 0.02, beat % 8 === 6 ? 0.08 : 0.03);
    // Someone is still hammering, far down in the works.
    if (round % 4 === 3 && beat === 12) clank(band, 420, { at, level: 0.07 * open, decay: 0.7, room: 0.7, pan: 0.55 });
    if (round % 4 === 1 && beat === 4) clank(band, 315, { at, level: 0.045 * open, decay: 0.6, room: 0.8, pan: -0.6 });
  };

  /** The second trumpet: the nearest note of the chord a third or more below the first. */
  const below = (hz: number, chord: Bar["chord"]): number =>
    Math.max(hz / 2, ...chord.notes.flatMap((n) => [n, n * 2, n * 4]).filter((n) => n < hz * 0.86));

  const brassBand = ({ song, bar: { melody: line, chord, section }, beat, round, at, open, urgent }: Moment): void => {
    const melody = line[beat];
    const soft = section === "Soft";
    if (melody) {
      const seconds = (melody.steps - 0.25) * song.step;
      if (soft) {
        // One flugelhorn, close by, over a held chord.
        strokes(melody, song, at).forEach((s) => brass(s.hz, s.at, s.seconds, { level: 0.075 * open, shine: 4, soft: 0.035, pan: -0.1, room: 0.4, echo: 0.2 }));
      } else {
        strokes(melody, song, at).forEach((s) => brass(s.hz, s.at, s.seconds, { level: 0.08 * open, shine: 8, pan: -0.25, room: 0.2 }));
        brass(below(melody.hz, chord), at, seconds, { level: 0.05 * open, shine: 7, pan: 0.3, room: 0.2 });
        if (section === "High") brass(melody.hz * 2, at, seconds, { level: 0.02 * open, shine: 5, pan: 0.05, room: 0.35 });
      }
    }
    if (open < 0.12) return;
    const play = song.pattern[beat];
    if (soft) {
      if (beat === 0) pad(chord.notes, at, 0.03 * open, song.meter * song.step * 1.1);
      if (play === "1" || beat === 6) tuba(chord.bass, at, 0.2 * open, song.step * 2.4);
      if (song.drums.low[beat] === "X") tapan(at, 0.17 * open);
      if (beat % 2 === 0) hat(at, 0.02, 0.03);
      return;
    }
    if (play === "1" || play === "5") tuba(play === "1" ? chord.bass : chord.fifth, at, 0.27 * open, song.step * 1.5);
    // The off-beats: three small horns, a little apart.
    if (play === "c") chord.notes.forEach((hz, i) => brass(hz, at + i * 0.004, song.step * 0.42, { level: 0.034 * open, shine: 6, pan: 0.45 - i * 0.4, room: 0.15 }));
    const [deep, sharp] = [song.drums.low[beat], song.drums.high[beat]];
    if (deep === "X") tapan(at, 0.34 * open);
    if (deep === "X") kick(at, beat === 0 ? 0.36 : 0.22);
    if (sharp === "X") snare(at, 0.12);
    if (sharp !== "." || urgent) stick(at, 0.09 * open);
    hat(at, beat % 2 === 1 ? 0.035 : 0.016, beat === 7 ? 0.09 : 0.03);
    // A roll into the next eight bars.
    if (round % 8 === 7 && beat >= 6) [0, 1, 2].forEach((i) => snare(at + (i * song.step) / 3, 0.05 + 0.02 * (beat - 6)));
  };

  const balalaikaBand = ({ song, bar: { melody: line, chord, section }, beat, round, at, open, urgent }: Moment): void => {
    const melody = line[beat];
    const [alone, soft] = [section === "Alone", section === "Soft"];
    const quick = song.step < 0.15;
    if (melody) {
      const seconds = melody.steps * song.step;
      if (alone || soft) {
        choir(melody.hz / 2, at, (alone ? 0.105 : 0.085) * open, seconds);
        choir(melody.hz / 4, at, 0.042 * open, seconds);
      }
      if (soft) {
        // A single balalaika trembles far above the choir.
        const count = Math.max(1, Math.round(seconds / 0.1));
        [...Array(count).keys()].forEach((i) => balalaika(melody.hz * 2, at + (i * seconds) / count, 0.034 * open * (i % 2 === 0 ? 1 : 0.75), 0.05, 0.25));
      }
      if (!alone && !soft) {
        strokes(melody, song, at).forEach((s) => balalaika(s.hz, s.at, 0.13 * open, s.seconds, -0.22));
        // The second one a third or more below, or an octave up when everybody plays.
        balalaika(section === "High" ? melody.hz * 2 : below(melody.hz, chord), at, (section === "High" ? 0.05 : 0.075) * open, seconds, 0.35);
      }
    }
    if (open < 0.12) return;
    // The choir holds the chords, very softly once the dance is on.
    if (beat === 0) chord.notes.slice(0, 2).forEach((hz) => choir(hz, at, (alone ? 0.05 : soft ? 0.045 : 0.024) * open, song.meter * song.step * 0.92));
    if (alone) {
      if (beat === 0) choir(chord.bass, at, 0.08 * open, song.meter * song.step * 0.9);
      // One stroke of a great bell far below, every fourth bar.
      if (beat === 0 && round % 4 === 0) clank(band, 98, { at, level: 0.11 * open, decay: 3, room: 0.9 });
      return;
    }
    const play = song.pattern[beat];
    if ((play === "1" || play === "5") && (!soft || beat === 0)) contrabass(play === "1" ? chord.bass : chord.fifth, at, 0.2 * open, song.step * (soft ? 5 : 1.1));
    if (soft) {
      if (beat === 4) tambourine(at, 0.03 * open);
      return;
    }
    // The off-beats: a quick stroke across all strings.
    if (play === "c") chord.notes.forEach((hz, i) => balalaika(hz * 2, at + i * 0.007, 0.034 * open, 0.03, 0.12 + i * 0.12));
    const [deep, sharp] = [song.drums.low[beat], song.drums.high[beat]];
    if (deep === "X") kick(at, (beat === 0 ? 0.4 : 0.3) * open);
    if (deep === "X" && beat === 4) snare(at, 0.07 * open);
    if (sharp !== ".") tambourine(at, (sharp === "X" ? 0.075 : 0.045) * open);
    if (urgent && beat % 2 === 1) hat(at, 0.03, 0.03);
    // Heels on a wooden floor, into the next part.
    if (round % 4 === 3 && beat >= 4) [0, 0.5].slice(0, quick ? 1 : 2).forEach((half) => tek(at + half * song.step, 0.1 * open));
  };

  /** Machines that keep time, and a brass band of miners that joins them half-way. */
  const machineBand = ({ song, bar: { melody: line, chord, section }, beat, round, at, open, urgent, depth }: Moment): void => {
    const melody = line[beat];
    const [alone, miners] = [section === "Alone", section === "Soft"];
    /** The tune stays behind in the hall; the pulse goes all the way down. */
    const tune = open * (1 - 0.55 * depth);
    if (melody) {
      const seconds = melody.steps * song.step;
      if (miners || section === "High") {
        const breath = seconds - 0.05;
        const level = miners ? 1 : 0.8;
        brass(melody.hz, at, breath, { level: 0.1 * tune * level, shine: 6, soft: 0.03, pan: -0.25, room: 0.35 });
        brass(below(melody.hz, chord), at, breath, { level: 0.07 * tune * level, shine: 5, soft: 0.03, pan: 0.3, room: 0.35 });
        brass(melody.hz / 2, at, breath, { level: 0.05 * tune * level, shine: 5, soft: 0.04, pan: 0.05, room: 0.35 });
      }
      if (!miners) {
        synth(melody.hz, at, (alone ? 0.07 : 0.095) * tune, seconds, -0.1);
        if (alone) bell(band, melody.hz * 2, { at, level: 0.03 * open, decay: 1.4, room: 0.6, echo: 0.4, pan: 0.3 });
      }
    }
    if (open < 0.12) return;
    if (beat === 0) pad(chord.notes, at, (miners ? 0.014 : 0.022) * open, song.meter * song.step * 1.05);
    const play = song.pattern[beat];
    if (miners) {
      // The tuba walks in step with the machines.
      if (beat % 8 === 0) tuba(beat === 0 ? chord.bass * 2 : chord.fifth * 1.5, at, 0.2 * open, song.step * 3);
      if (beat % 8 === 4) chord.notes.forEach((hz, i) => brass(hz, at + i * 0.004, song.step * 1.2, { level: 0.028 * open, shine: 5, pan: 0.45 - i * 0.4, room: 0.2 }));
    }
    if (play === "1" || play === "5") pulse(play === "1" ? chord.bass : chord.fifth, at, (miners ? 0.1 : 0.17) * open, song.step * 1.7);
    // A small wheel that turns three times while the great one turns twice.
    if (!alone && !miners && round % 8 >= 4) {
      const hz = chord.notes[(round * song.meter + beat) % 3] ?? chord.bass * 4;
      note(band, { type: "square", hz: hz * 2, cutoff: [3200, 900], at, level: 0.018 * open, decay: 0.07, pan: 0.4, echo: 0.25 });
    }
    const [deep, sharp] = [song.drums.low[beat], song.drums.high[beat]];
    if (deep === "X") kick(at, (alone ? 0.28 : 0.36) * open);
    if (alone && round % song.bars.length < 4) return;
    if (sharp === "X") plate(at, 0.15 * open);
    if (sharp === "x" || urgent) valve(at, (beat % 4 === 2 ? 0.06 : 0.035) * open, beat === 14 ? 0.16 : 0.05, beat % 8 === 2 ? 0.35 : -0.35);
  };

  /** How loud each band plays, so that all caverns are equally loud. */
  const LEVELS: Readonly<Record<Song["band"], number>> = { Oud: 0.8, Brass: 0.62, Balalaika: 0.62, Machine: 0.66 };

  /** One step of the music, `index` steps into the song. */
  const step = (song: Song, index: number, at: number, { open, pressure, depth }: Mood): void => {
    const beat = index % song.meter;
    const round = Math.floor(index / song.meter);
    const bar = song.bars[round % song.bars.length];
    if (bar === undefined) return;
    const urgent = pressure === "Urgent";
    const melody = bar.melody[beat];
    // Rock swallows the high notes first.
    tone.frequency.setTargetAtTime(mix(500, urgent ? 9000 : 16000, open * open) * Math.pow(0.055, depth), at, 0.1);
    retime(song.step * 3, at);
    band.gain.setTargetAtTime(LEVELS[song.band], at, 0.02);
    // The beeper hands over to the band, but never leaves entirely.
    const old = mix(0.07, bar.section === "Soft" || song.band === "Balalaika" || song.band === "Machine" ? 0 : 0.009, smooth(0.15, 0.8, open));
    if (melody && old > 0) beep(melody.hz, at, old, melody.steps * song.step * 0.7);
    const now: Moment = { song, bar, beat, round, at, open, urgent, depth };
    switch (song.band) {
      case "Oud":
        oudBand(now);
        return;
      case "Brass":
        brassBand(now);
        return;
      case "Balalaika":
        balalaikaBand(now);
        return;
      case "Machine":
        machineBand(now);
        return;
      default:
        assertNever(song.band);
    }
  };

  // ── Cues ─────────────────────────────────────────────────────────────────

  /** Jumping and falling are one voice that glides, following the same curve as the beeper's. */
  const glide = (() => {
    const osc = ac.createOscillator();
    osc.type = "triangle";
    const f = ac.createBiquadFilter();
    f.type = "lowpass";
    f.frequency.value = 1500;
    const g = ac.createGain();
    g.gain.value = 0;
    osc.connect(f).connect(g);
    route(g, cues, { room: 0.25 });
    osc.start();
    return (hz: number, at: number, level: number): void => {
      osc.frequency.setTargetAtTime(hz, at, 0.012);
      g.gain.cancelScheduledValues(at);
      g.gain.setTargetAtTime(level, at, 0.008);
      g.gain.setTargetAtTime(0, at + 0.035, 0.03);
    };
  })();

  /** The burning fuse, which has to stop early if the player does. */
  let fuse: { readonly gain: GainNode; readonly source: AudioBufferSourceNode } | undefined;
  const snuff = (at: number): void => {
    fuse?.gain.gain.cancelScheduledValues(at);
    fuse?.gain.gain.setTargetAtTime(0, at, 0.02);
    fuse?.source.stop(at + 0.2);
    fuse = undefined;
  };
  /** `crackle`: how loud it is at first and in the end. */
  const light = (at: number, pan: number, seconds: number, crackle: readonly [number, number]): void => {
    snuff(at);
    const source = ac.createBufferSource();
    source.buffer = noise;
    source.loop = true;
    const f = ac.createBiquadFilter();
    f.type = "bandpass";
    f.frequency.setValueAtTime(3800, at);
    f.frequency.linearRampToValueAtTime(7500, at + seconds);
    const gain = ac.createGain();
    gain.gain.setValueAtTime(0.0, at);
    // Crackle: the level jumps about, and rises towards the end.
    const r = random(31);
    const steps = Math.round(seconds / 0.02);
    [...Array(steps).keys()].forEach((i) => gain.gain.setTargetAtTime(mix(...crackle, i / steps) * (0.35 + r()), at + i * 0.02, 0.006));
    source.connect(f).connect(gain);
    route(gain, cues, { pan, room: 0.15 });
    source.start(at);
    source.stop(at + seconds + 0.5);
    fuse = { gain, source };
  };

  const ring = (freqs: readonly number[], each: number, at: number, o: { readonly level: number; readonly decay: number } & Sends): void =>
    freqs.forEach((hz, i) => bell(cues, hz, { ...o, at: at + i * each }));
  const swell = (freqs: readonly number[], at: number, level: number, decay: number): void =>
    freqs.forEach((hz, i) => note(cues, { type: "sawtooth", hz, detune: [-8, 7], cutoff: [600, 2600], at, level, attack: 0.05, decay, pan: (i / Math.max(1, freqs.length - 1) - 0.5) * 0.9, room: 0.4 }));
  const thud = (at: number, hz: number, level: number, decay: number, pan: number): void =>
    note(cues, { type: "sine", hz, slide: hz * 0.38, slideTime: decay * 0.5, at, level, decay, pan, room: 0.12 });

  const cue = (e: Effect, at: number, { pan, near }: { readonly pan: number; readonly near: number }, { charges }: Mood): void => {
    switch (e.kind) {
      case "Jumped":
        hiss(cues, { filter: "bandpass", hz: 700, slide: 2200, at, level: 0.07, attack: 0.02, decay: 0.12, pan });
        return;
      case "JumpStep":
        glide(700 / (1 + Math.abs(e.frame - 15.5) * 0.14), at, 0.085);
        return;
      case "FallStep":
        glide(Math.max(70, 900 / (2 + e.drop / 6)), at, 0.075);
        return;
      case "Hopped":
        hiss(cues, { filter: "bandpass", hz: 1800, slide: 600, at, level: 0.3, attack: 0.02, decay: 0.2, pan });
        return;
      case "HornsBlew":
        // Two great horns down in the rock, in the key of the tune. It is heard with the music off, too.
        [[82.4, -0.5], [123.5, 0.5]].forEach(([hz = 0, side = 0]) =>
          note(cues, { type: "sawtooth", hz: hz * 0.94, slide: hz, slideTime: 0.06, detune: [-9, 8], cutoff: [180, 900], at, level: 0.05, attack: 0.03, decay: 0.42, pan: side, room: 0.5 }));
        return;
      case "Blown":
        note(cues, { type: "sawtooth", hz: 165, slide: 660, slideTime: 0.34, detune: [-12, 0, 11], cutoff: [500, 5200], bite: 2, at, level: 0.12, attack: 0.012, decay: 0.42, pan, room: 0.4 });
        hiss(cues, { filter: "bandpass", hz: 500, slide: 3800, q: 0.9, at, level: 0.26, attack: 0.02, decay: 0.45, pan, room: 0.35 });
        thud(at, 140, 0.35, 0.2, pan);
        return;
      case "Landed":
        thud(at, 130, 0.3, 0.13, pan);
        clank(cues, 620, { at, level: 0.035, decay: 0.16, pan, room: 0.4 });
        return;
      case "ItemCollected":
        ring([1568, 2093, 2637], 0.055, at, { level: 0.13, decay: 0.9, pan, room: 0.45 });
        hiss(cues, { filter: "highpass", hz: 7000, at, level: 0.035, attack: 0.02, decay: 0.35, pan, room: 0.5 });
        return;
      case "ExitOpened":
        ring([523, 659, 784, 1047, 1319], 0.08, at, { level: 0.12, decay: 1.2, room: 0.5 });
        swell([262, 392, 523, 659], at, 0.05, 1.6);
        thud(at, 110, 0.35, 0.3, 0);
        return;
      case "GatesOpened":
        clank(cues, 240, { at, level: 0.16, decay: 0.35, pan, room: 0.5 });
        note(cues, { type: "sawtooth", hz: 62, slide: 190, slideTime: 0.45, detune: [-10, 10], cutoff: [300, 1500], bite: 4, at: at + 0.05, level: 0.13, attack: 0.05, decay: 0.5, room: 0.3 });
        hiss(cues, { filter: "highpass", hz: 3000, slide: 6500, at: at + 0.05, level: 0.09, attack: 0.03, decay: 0.6, room: 0.3 });
        return;
      case "LatchTick": {
        const late = e.left < 0.34;
        note(cues, { type: "triangle", hz: late ? 1320 : 880, slide: late ? 1100 : 700, at, level: late ? 0.3 : 0.2, decay: 0.06, room: 0.3 });
        if (late) note(cues, { type: "triangle", hz: 1320, slide: 1100, at: at + 0.12, level: 0.22, decay: 0.06, room: 0.3 });
        return;
      }
      case "GatesShut":
        thud(at, 120, 0.55, 0.35, 0);
        clank(cues, 170, { at, level: 0.24, decay: 0.8, room: 0.6 });
        hiss(cues, { filter: "lowpass", hz: 1800, slide: 200, at, level: 0.2, decay: 0.18, room: 0.4 });
        return;
      case "BeltsTurned":
      case "BeltsBack": {
        // The lever, and the motor: slower and slower, and off again the other way.
        const [from, to] = e.kind === "BeltsTurned" ? [150, 210] : [210, 150];
        clank(cues, 260, { at, level: 0.13, decay: 0.3, pan, room: 0.4 });
        note(cues, { type: "sawtooth", hz: from, slide: 45, slideTime: 0.22, detune: [-9, 9], cutoff: [900, 300], bite: 3, at, level: 0.1, decay: 0.26, room: 0.3 });
        note(cues, { type: "sawtooth", hz: 45, slide: to, slideTime: 0.4, detune: [-9, 9], cutoff: [300, 1400], bite: 3, at: at + 0.24, level: 0.11, attack: 0.03, decay: 0.5, room: 0.3 });
        return;
      }
      case "EngineMoved":
        // Timber that takes a load, and a rod that slides past.
        [0, 0.09].forEach((later, i) => note(cues, { type: "sawtooth", hz: 88 + i * 21, slide: 71 + i * 17, detune: [0, 31], cutoff: [700, 260], bite: 6, at: at + later, level: 0.05 * near, attack: 0.02, decay: 0.16, pan, room: 0.35 }));
        hiss(cues, { filter: "bandpass", hz: 260, slide: 520, q: 1.3, at, level: 0.13 * near, attack: 0.3, decay: 0.7, pan, room: 0.2 });
        return;
      case "HammerFell":
        thud(at, 118, 0.36 * near, 0.24, pan);
        clank(cues, 196, { at, level: 0.11 * near, decay: 0.32, pan, room: 0.45 });
        hiss(cues, { filter: "highpass", hz: 2600, slide: 5200, at: at + 0.05, level: 0.06 * near * near, attack: 0.02, decay: 0.3, pan, room: 0.2 });
        return;
      case "ChargeTaken":
        clank(cues, 520, { at, level: 0.07, decay: 0.2, pan, room: 0.3 });
        ring([440, 587, 880], 0.07, at, { level: 0.11, decay: 0.5, pan, room: 0.35 });
        return;
      case "FuseLit":
        light(at, pan, 2.5, [0.06, 0.2]);
        return;
      case "CordLit":
        // Down goes the handle, and off goes the spark.
        clank(cues, 330, { at, level: 0.12, decay: 0.25, pan, room: 0.4 });
        thud(at, 170, 0.4, 0.16, pan);
        light(at + 0.05, 0, 12, [0.07, 0.07]);
        return;
      case "CordTick": {
        // Three, two, one: up a step each time.
        const hz = [0, 1175, 880, 587][e.beats] ?? 587;
        note(cues, { type: "triangle", hz, slide: hz * 0.8, at, level: 0.24, decay: 0.09, room: 0.35 });
        hiss(cues, { filter: "bandpass", hz: hz * 2.4, q: 3, at, level: 0.12, decay: 0.03, room: 0.3 });
        return;
      }
      case "CartRang":
        // Its bell, twice, and the rumble of its wheels coming closer.
        [0, 0.17, 0.42, 0.59].forEach((later) => bell(cues, later % 0.42 === 0 ? 1319 : 1175, { at: at + later, level: 0.15, decay: 0.55, pan, room: 0.35 }));
        hiss(cues, { filter: "lowpass", hz: 180, slide: 420, at, level: 0.3, attack: 1.9, decay: 1.1, pan: pan * 0.6, room: 0.2 });
        return;
      case "Blast": {
        const from = pan * 1.2;
        if (charges === "Ice") {
          // A powder barrel: short and dry, because the next one is on its way. Then the ice comes down.
          duck.gain.cancelScheduledValues(at);
          duck.gain.setTargetAtTime(0.45, at, 0.01);
          duck.gain.setTargetAtTime(1, at + 0.16, 0.16);
          note(cues, { type: "sine", hz: 145, slide: 34, slideTime: 0.4, at, level: 0.6, decay: 0.75, pan: from * 0.4 });
          hiss(cues, { filter: "lowpass", hz: 5200, slide: 140, at, level: 0.5, decay: 0.7, pan: from, room: 0.7 });
          const shatter = random(23);
          [...Array(11).keys()].forEach((i) =>
            bell(cues, 2100 + shatter() * 2600, { at: at + 0.09 + i * 0.045 + shatter() * 0.03, level: 0.05 * (1 - i / 13), decay: 0.28, pan: clamp(from + (shatter() - 0.5) * 0.7, -1, 1), room: 0.5 }));
          return;
        }
        snuff(at);
        duck.gain.cancelScheduledValues(at);
        duck.gain.setTargetAtTime(0.18, at, 0.01);
        duck.gain.setTargetAtTime(1, at + 0.35, 0.5);
        note(cues, { type: "sine", hz: 130, slide: 28, slideTime: 0.6, at, level: 0.62, decay: 1.3, pan: from * 0.4 });
        hiss(cues, { filter: "lowpass", hz: 5200, slide: 90, at, level: 0.55, decay: 1.2, pan: from, room: 0.8 });
        hiss(cues, { filter: "highpass", hz: 2500, at, level: 0.25, decay: 0.08, pan: from });
        // Stones coming down afterwards.
        const r = random(17);
        [...Array(9).keys()].forEach((i) =>
          hiss(cues, { filter: "bandpass", hz: 300 + r() * 900, q: 4, at: at + 0.35 + i * 0.09 + r() * 0.08, level: 0.2 * (1 - i / 11), decay: 0.07, pan: from + (r() - 0.5) * 0.6, room: 0.5 }));
        return;
      }
      case "Died":
        snuff(at);
        note(cues, { type: "sawtooth", hz: 520, slide: 45, detune: [-18, 0, 21], cutoff: [3200, 160], bite: 4, at, level: 0.13, decay: 0.8, pan, room: 0.5 });
        thud(at, 160, 0.5, 0.5, pan);
        hiss(cues, { filter: "lowpass", hz: 2600, slide: 150, at, level: 0.2, decay: 0.45, pan, room: 0.4 });
        return;
      case "AirCounted":
        // The same rising ticker as the beeper.
        if (e.air % 60 < 30) note(cues, { type: "triangle", hz: 300 + 1800 * (1 - Math.min(e.air, 7200) / 7200), at, level: 0.06, decay: 0.03, room: 0.2 });
        return;
      case "CavernCleared":
        ring([392, 523, 659, 784, 1047], 0.075, at, { level: 0.14, decay: 1.2, room: 0.5 });
        swell([196, 330, 392, 523], at, 0.055, 2);
        return;
      case "CavernEntered":
        thud(at, 90, 0.5, 0.9, 0);
        // A long breath in while the cavern opens up.
        hiss(cues, { filter: "bandpass", hz: 220, slide: 4200, q: 1.4, at, level: 0.13, attack: 2.4, decay: 0.7, room: 0.5 });
        return;
      case "ExtraLife":
        ring([1047, 1319, 1568, 2093, 1568, 2093], 0.07, at, { level: 0.12, decay: 0.7, room: 0.4 });
        return;
      case "GameOver":
        ring([392, 349, 311, 262], 0.24, at, { level: 0.14, decay: 1.5, room: 0.6 });
        swell([131, 196, 262, 311], at + 0.72, 0.05, 2.4);
        return;
      case "Victory":
        ring([523, 659, 784, 1047, 784, 1047, 1319], 0.12, at, { level: 0.14, decay: 1.4, room: 0.5 });
        swell([262, 330, 392, 523], at, 0.05, 1);
        swell([262, 392, 523, 659, 784], at + 0.84, 0.05, 3);
        return;
      default:
        assertNever(e);
    }
  };

  const setVolume = (level: number, at: number): void =>
    [music, musicRoom].forEach((g) => g.gain.setTargetAtTime(level, at, 0.04));

  return {
    step,
    cue,
    setVolume,
    /** Whatever was burning is out. */
    hush: snuff,
  };
};
export type Kit = ReturnType<typeof createKit>;
