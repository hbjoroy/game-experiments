import init, { Game } from "./wasm/game";
import { createSound } from "./audio";
import { attachInput } from "./input";
import { SCREEN_H, SCREEN_W, render } from "./render";
import type { Effect, View } from "./types";

const HI_SCORE_KEY = "air-pocket.hi-score";

const element = <T extends HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`#${id} missing`);
  return el as T;
};

/** Largest whole-number scale that fits, so pixels stay square and crisp. */
const fit = (canvas: HTMLCanvasElement): void => {
  const scale = Math.max(1, Math.floor(Math.min(window.innerWidth / SCREEN_W, window.innerHeight / SCREEN_H)));
  canvas.style.width = `${SCREEN_W * scale}px`;
  canvas.style.height = `${SCREEN_H * scale}px`;
};

const main = async (): Promise<void> => {
  await init();
  const game = new Game();
  const sound = createSound();
  const canvas = element<HTMLCanvasElement>("screen");
  canvas.width = SCREEN_W;
  canvas.height = SCREEN_H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("2D canvas unavailable");

  // Shell state: the hi-score (persisted) and the sound toggles.
  let hiScore = Number(localStorage.getItem(HI_SCORE_KEY) ?? 0) || 0;
  let muted = false;
  let music = true;

  const handle = (effects: readonly Effect[]): void => effects.forEach(sound.play);

  attachInput(window, canvas, {
    onControls: (controls) => handle(game.input(controls) as Effect[]),
    onConfirm: () => handle(game.confirm() as Effect[]),
    onWarp: (level) => handle(game.warp(level) as Effect[]),
    onMute: () => {
      muted = sound.toggleMute();
    },
    onMusic: () => {
      music = sound.toggleMusic();
    },
    onGesture: sound.unlock,
  });

  fit(canvas);
  window.addEventListener("resize", () => fit(canvas));

  const frame = (last: number) => (now: number): void => {
    handle(game.advance(Math.min((now - last) / 1000, 0.25)) as Effect[]);
    const view = game.view() as View;
    sound.setMusicActive(view.kind === "Playing");
    const score = view.kind === "Title" ? 0 : view.score;
    if (score > hiScore) {
      hiScore = score;
      localStorage.setItem(HI_SCORE_KEY, String(hiScore));
    }
    render(ctx, view, { now, hiScore, muted, music });
    requestAnimationFrame(frame(now));
  };
  requestAnimationFrame(frame(performance.now()));
};

main().catch((err: unknown) => {
  console.error(err);
  document.body.textContent = "Failed to start — see console.";
});
