// Square-wave beeper sound effects, synthesised on the fly (no audio assets).
import { assertNever, type Effect } from "./types";

type Note = readonly [freq: number, ms: number];

const tune = (effect: Effect): readonly Note[] => {
  switch (effect.kind) {
    case "Jumped":
      return [[520, 40], [700, 40]];
    case "ItemCollected":
      return [[880, 50], [1320, 70]];
    case "ExitOpened":
      return [[660, 60], [880, 60], [1100, 60], [1320, 120]];
    case "Died":
      return [[400, 80], [300, 80], [200, 80], [110, 200]];
    case "AirCounted":
      // Rising pitch as the air drains; only every few ticks so it stays a ticker, not a drone.
      return effect.air % 120 < 30 ? [[200 + 1200 * (1 - Math.min(effect.air, 5400) / 5400), 20]] : [];
    case "CavernCleared":
      return [[523, 80], [659, 80], [784, 80], [1046, 160]];
    case "CavernEntered":
      return [[330, 60], [440, 60]];
    case "ExtraLife":
      return [[1046, 60], [1318, 60], [1568, 60], [2093, 120]];
    case "GameOver":
      return [[330, 150], [262, 150], [196, 300]];
    case "Victory":
      return [[523, 100], [659, 100], [784, 100], [1046, 100], [784, 100], [1046, 300]];
    default:
      return assertNever(effect);
  }
};

export type Sound = {
  readonly play: (effect: Effect) => void;
  readonly toggleMute: () => boolean;
};

export const createSound = (): Sound => {
  // Created lazily: browsers only allow audio after a user gesture.
  let ctx: AudioContext | undefined;
  let muted = false;

  const audio = (): AudioContext | undefined => {
    if (ctx === undefined && typeof AudioContext !== "undefined") ctx = new AudioContext();
    return ctx;
  };

  const play = (effect: Effect): void => {
    const notes = tune(effect);
    const ac = muted || notes.length === 0 ? undefined : audio();
    if (ac === undefined) return;
    notes.reduce((start, [freq, ms]) => {
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = "square";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.06, start);
      gain.gain.exponentialRampToValueAtTime(0.001, start + ms / 1000);
      osc.connect(gain).connect(ac.destination);
      osc.start(start);
      osc.stop(start + ms / 1000);
      return start + ms / 1000;
    }, ac.currentTime);
  };

  return {
    play,
    toggleMute: () => {
      muted = !muted;
      return muted;
    },
  };
};
