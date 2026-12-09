import init, { Game } from "./wasm/game";
import { createSound } from "./audio";
import { attachInput, type Zone } from "./input";
import { SCREEN_H, SCREEN_W, render } from "./render";
import type { Effect, View } from "./types";

const HI_SCORE_KEY = "air-pocket.hi-score";

const element = <T extends HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`#${id} missing`);
  return el as T;
};

/** Room the touch buttons need: below the game in portrait, beside it in landscape (CSS px). */
const PAD_MIN_H = 200;
const SIDE_MIN_W = 110;

/** Pure: the game's scale for the space it gets. Whole numbers from 2× up keep pixels crisp;
 *  below that (phones) any fraction is better than a tiny 1× stamp. */
const scaleFor = (w: number, h: number): number => {
  const s = Math.min(w / SCREEN_W, h / SCREEN_H);
  return s >= 2 ? Math.floor(s) : s;
};

/** Size the game, and with touch, make room for the on-screen buttons. */
const layout = (canvas: HTMLCanvasElement, touch: boolean): void => {
  const { innerWidth: w, innerHeight: h } = window;
  const portrait = h > w;
  const scale = !touch
    ? Math.max(1, scaleFor(w, h))
    : portrait
      ? scaleFor(w, h - PAD_MIN_H)
      : scaleFor(w - 2 * SIDE_MIN_W, h);
  const [cw, ch] = [SCREEN_W * scale, SCREEN_H * scale];
  canvas.style.width = `${cw}px`;
  canvas.style.height = `${ch}px`;
  const body = document.body;
  body.classList.toggle("touch", touch);
  body.classList.toggle("portrait", touch && portrait);
  body.classList.toggle("landscape", touch && !portrait);
  body.style.setProperty("--canvas-h", `${ch}px`);
  body.style.setProperty("--pad-h", portrait ? `${h - ch}px` : `${Math.round(h * 0.75)}px`);
  body.style.setProperty("--side", `${Math.floor((w - cw) / 2) - 16}px`);
};

/** Strip boundaries for touches, halfway between neighbouring buttons. */
const splitsFrom = (pad: HTMLElement) => (): readonly [number, number] => {
  const rect = (zone: Zone) => pad.querySelector(`[data-zone="${zone}"]`)?.getBoundingClientRect();
  const [l, r, j] = [rect("left"), rect("right"), rect("jump")];
  const w = window.innerWidth;
  return l && r && j && j.width > 0 ? [(l.right + r.left) / 2, (r.right + j.left) / 2] : [w / 4, w / 2];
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
  let touch = window.matchMedia("(pointer: coarse)").matches;
  const pad = element<HTMLElement>("pad");
  const showToggles = (): void => {
    element("toggle-mute").classList.toggle("off", muted);
    element("toggle-music").classList.toggle("off", muted || !music);
  };

  const handle = (effects: readonly Effect[]): void => effects.forEach(sound.play);

  attachInput(window, {
    onControls: (controls) => handle(game.input(controls) as Effect[]),
    onConfirm: () => handle(game.confirm() as Effect[]),
    onWarp: (level) => handle(game.warp(level) as Effect[]),
    onMute: () => {
      muted = sound.toggleMute();
      showToggles();
    },
    onMusic: () => {
      music = sound.toggleMusic();
      showToggles();
    },
    onGesture: sound.unlock,
    onTouchUsed: () => {
      if (!touch) {
        touch = true;
        layout(canvas, touch);
      }
    },
    onZones: (zones) =>
      pad.querySelectorAll<HTMLElement>("[data-zone]").forEach((button) => {
        button.classList.toggle("held", zones.has(button.dataset.zone as Zone));
      }),
  }, splitsFrom(pad));

  layout(canvas, touch);
  window.addEventListener("resize", () => layout(canvas, touch));

  const frame = (last: number) => (now: number): void => {
    handle(game.advance(Math.min((now - last) / 1000, 0.25)) as Effect[]);
    const view = game.view() as View;
    sound.setMusicActive(view.kind === "Playing");
    const score = view.kind === "Title" ? 0 : view.score;
    if (score > hiScore) {
      hiScore = score;
      localStorage.setItem(HI_SCORE_KEY, String(hiScore));
    }
    render(ctx, view, { now, hiScore, muted, music, touch });
    requestAnimationFrame(frame(now));
  };
  requestAnimationFrame(frame(performance.now()));
};

main().catch((err: unknown) => {
  console.error(err);
  document.body.textContent = "Failed to start — see console.";
});
