import init, { Game } from "./wasm/game";
import { createSound } from "./audio";
import { connectGames, type Games } from "./games";
import { attachInput, type Toggle, type Zone } from "./input";
import { SCREEN_H, SCREEN_W, render } from "./render";
import type { Effect, View } from "./types";
import { registerOffline } from "./pwa";

const HI_SCORE_KEY = "air-pocket.hi-score";
/** "on" / "off" once chosen with the TOUCH button; unset means: decide by the device. */
const TOUCH_KEY = "air-pocket.touch-controls";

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
      : scaleFor(w - 2 * Math.max(SIDE_MIN_W, w * 0.12), h);
  const [cw, ch] = [SCREEN_W * scale, SCREEN_H * scale];
  canvas.style.width = `${cw}px`;
  canvas.style.height = `${ch}px`;
  const body = document.body;
  body.classList.toggle("touch", touch);
  body.classList.toggle("portrait", touch && portrait);
  body.classList.toggle("landscape", touch && !portrait);
  body.style.setProperty("--canvas-h", `${ch}px`);
  // The canvas starts at the top in portrait, and is centred otherwise.
  body.style.setProperty("--canvas-y", `${touch && portrait ? 0 : Math.max(0, (h - ch) / 2)}px`);
  body.style.setProperty("--margin", `${Math.max(0, (w - cw) / 2)}px`);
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
  const stored = localStorage.getItem(TOUCH_KEY);
  let touch = stored === null ? window.matchMedia("(pointer: coarse)").matches : stored === "on";
  const pad = element<HTMLElement>("pad");
  const fullscreen = element<HTMLButtonElement>("toggle-fullscreen");
  // iPhone Safari has no Fullscreen API for pages; hide the button where it can't work.
  fullscreen.hidden = !document.fullscreenEnabled;
  const showToggles = (): void => {
    element("toggle-touch").classList.toggle("off", !touch);
    fullscreen.textContent = document.fullscreenElement ? "WINDOW" : "FULLSCREEN";
    element("toggle-mute").classList.toggle("off", muted);
    element("toggle-music").classList.toggle("off", muted || !music);
  };
  const setTouch = (on: boolean): void => {
    touch = on;
    layout(canvas, touch);
    showToggles();
  };
  const toggle = (which: Toggle): void => {
    switch (which) {
      case "touch":
        localStorage.setItem(TOUCH_KEY, touch ? "off" : "on");
        setTouch(!touch);
        return;
      case "fullscreen":
        if (!document.fullscreenEnabled) return;
        void (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen())
          .catch((err: unknown) => console.warn("fullscreen refused", err));
        return;
      case "mute":
        muted = sound.toggleMute();
        showToggles();
        return;
      case "music":
        music = sound.toggleMusic();
        showToggles();
        return;
    }
  };
  document.addEventListener("fullscreenchange", showToggles);

  const handle = (effects: readonly Effect[]): void => effects.forEach(sound.play);

  // The shared leaderboard. A run that starts in a later cavern (keys 2 and 3) is practice.
  let games: Games | undefined;
  let shown: View["kind"] = "Title";
  let run: "Ranked" | "Practice" = "Practice";
  const rank = (view: View): void => {
    if (view.kind === shown) return;
    const idle = shown === "Title" || shown === "GameOver";
    shown = view.kind;
    document.body.dataset.view = shown;
    if (view.kind === "Playing" && idle) {
      run = view.level === 0 && games ? "Ranked" : "Practice";
      element("result").hidden = run === "Practice";
      if (run === "Ranked") games?.started();
    }
    if (view.kind === "GameOver" && run === "Ranked") games?.finished(view.score);
  };
  document.body.dataset.view = shown;
  void connectGames("air-pocket").then((connected) => {
    games = connected;
    if (!games) return;
    document.body.classList.add("online");
    element("scores").append(games.board());
    element("result").append(games.result());
  });

  const { pollPads } = attachInput(window, {
    onControls: (controls) => handle(game.input(controls) as Effect[]),
    onConfirm: () => handle(game.confirm() as Effect[]),
    onWarp: (level) => handle(game.warp(level) as Effect[]),
    onToggle: toggle,
    onGesture: sound.unlock,
    // A real finger brings the controls up, unless they were switched off with the TOUCH button.
    onTouchUsed: () => {
      if (!touch && localStorage.getItem(TOUCH_KEY) !== "off") setTouch(true);
    },
    touchMode: () => touch,
    onZones: (zones) =>
      pad.querySelectorAll<HTMLElement>("[data-zone]").forEach((button) => {
        button.classList.toggle("held", zones.has(button.dataset.zone as Zone));
      }),
  }, splitsFrom(pad));

  layout(canvas, touch);
  showToggles();
  window.addEventListener("resize", () => layout(canvas, touch));

  const frame = (last: number) => (now: number): void => {
    const gamepad = games?.busy() ? false : pollPads();
    handle(game.advance(Math.min((now - last) / 1000, 0.25)) as Effect[]);
    const view = game.view() as View;
    rank(view);
    sound.setMusicActive(view.kind === "Playing");
    const score = view.kind === "Title" ? 0 : view.score;
    if (score > hiScore) {
      hiScore = score;
      localStorage.setItem(HI_SCORE_KEY, String(hiScore));
    }
    render(ctx, view, { now, hiScore, muted, music, touch, gamepad });
    requestAnimationFrame(frame(now));
  };
  requestAnimationFrame(frame(performance.now()));
};

registerOffline();
main().catch((err: unknown) => {
  console.error(err);
  document.body.textContent = "Failed to start — see console.";
});
