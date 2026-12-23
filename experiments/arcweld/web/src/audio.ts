import type { Effect } from "./types";

// Original, clocked synth loop. No audio fetches, and no sound before a gesture.
export const audio = () => {
  let ctx: AudioContext | undefined;
  let muted = false;
  let next = 0,
    index = 0;
  const wake = () => {
    if (muted || !window.AudioContext) return;
    ctx ??= new AudioContext();
    if (ctx.state === "suspended") void ctx.resume();
  };
  const tone = (
    freq: number,
    duration: number,
    volume: number,
    wave: OscillatorType = "sine",
    delay = 0,
    end = freq,
  ) => {
    if (muted || !ctx) return;
    const time = ctx.currentTime + delay;
    const osc = ctx.createOscillator(),
      gain = ctx.createGain();
    osc.type = wave;
    osc.frequency.setValueAtTime(freq, time);
    osc.frequency.exponentialRampToValueAtTime(end, time + duration);
    gain.gain.setValueAtTime(0.0001, time);
    gain.gain.exponentialRampToValueAtTime(volume, time + 0.009);
    gain.gain.exponentialRampToValueAtTime(0.0001, time + duration);
    osc.connect(gain).connect(ctx.destination);
    osc.start(time);
    osc.stop(time + duration + 0.03);
  };
  const chord = (notes: number[]) =>
    notes.forEach((note, i) => tone(note, 0.37, 0.13, "triangle", i * 0.084));
  const play = (e: Effect) => {
    switch (e.kind) {
      case "Launch":
        index = 0;
        chord([220, 330, 440, 659]);
        break;
      case "Weld":
        chord(e.cores ? [440, 660, 880, 1320] : [330, 495, 660]);
        // A deep hit, then a run of clicks as the plates turn over.
        tone(128, 0.55, 0.2, "sine", 0, 34);
        for (let i = 0; i < Math.min(12, 3 + e.points / 160); i++)
          tone(1500 + i * 130, 0.03, 0.016, "square", 0.05 + i * 0.043, 700);
        break;
      case "Damage":
      case "MineHit":
        tone(171, 0.47, 0.14, "sawtooth", 0, 33);
        tone(92, 0.7, 0.2, "sine", 0, 27);
        break;
      case "Pulse":
        tone(870, 0.61, 0.126, "sine", 0, 67);
        tone(75, 0.85, 0.12, "triangle", 0.08, 440);
        break;
      case "Clear":
        chord([330, 440, 554, 660, 880]);
        break;
      case "Win":
        chord([330, 440, 554, 660, 880, 988, 1108, 1320, 1760]);
        break;
      case "Lose":
        chord([220, 165, 147, 110, 82]);
        break;
    }
  };
  const beat = (slow: boolean) => {
    if (!ctx || muted || ctx.state !== "running" || next > ctx.currentTime + 0.05) return;
    const delay = Math.max(0, next - ctx.currentTime);
    const key = [55, 43.654, 65.406, 49][Math.floor(index / 16) % 4] ?? 55;
    if (index % 2 === 0) tone(key, 0.28, 0.063, "triangle", delay);
    if (index % 4 === 0) tone(122, 0.17, 0.09, "sine", delay, 35);
    const octave = [4, 6, 8, 12, 8, 6, 9, 8][index % 8] ?? 4;
    tone(key * octave, 0.24, 0.022, "sine", delay);
    if (index % 8 === 3) tone(key * octave * 1.5, 0.45, 0.022, "triangle", delay + 0.09);
    index++;
    next = ctx.currentTime + delay + (slow ? 0.205 : 0.142);
  };
  const mute = (value: boolean) => {
    muted = value;
    if (muted) void ctx?.suspend();
    else {
      wake();
      tone(640, 0.17, 0.09);
    }
  };
  const alarm = (launched: boolean) => {
    tone(launched ? 580 : 880, 0.18, 0.055, "square", 0, launched ? 165 : 720);
    if (launched) tone(420, 0.25, 0.052, "square", 0.12, 120);
  };
  return { wake, play, beat, mute, alarm, wire: () => tone(930, 0.037, 0.014, "triangle", 0, 442) };
};
