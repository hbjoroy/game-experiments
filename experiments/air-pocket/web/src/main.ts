import init, { Game } from "./wasm/game";
import { createSound, nextMusicLevel, type Heard, type MusicLevel } from "./audio";
import { connectGames, type Games } from "./games";
import type { FlatFrame, Stage } from "./deep/stage";
import { attachInput, type Splits, type Toggle, type Zone } from "./input";
import { SCREEN_H, SCREEN_W, hintsFor, render, soundLabel } from "./render";
import { across, sceneOf, type Effect, type Scene, type View } from "./types";
import { registerOffline } from "./pwa";

const HI_SCORE_KEY = "air-pocket.hi-score";
/** "on" / "off" once chosen with the TOUCH button; unset means: decide by the device. */
const TOUCH_KEY = "air-pocket.touch-controls";
const MUSIC_KEY = "air-pocket.music";

const storedMusic = (): MusicLevel => {
  const stored = localStorage.getItem(MUSIC_KEY);
  return stored === "Low" || stored === "Off" ? stored : "Normal";
};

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

/** `Deep` caverns are drawn in 3D over the whole window; the pixel canvas is what they unfold from. */
type Look = "Flat" | "Deep";
/** Room for the score panel at the bottom of the 3D view (CSS px). */
const HUD_H = { desktop: 76, portrait: 92, landscape: 74 } as const;

/** Size the game, and with touch, make room for the on-screen buttons. Tells the 3D view how much
 *  of the bottom is taken, and where the pixel picture is. */
const layout = (canvas: HTMLCanvasElement, touch: boolean, look: Look): { readonly clear: number; readonly flat: FlatFrame } => {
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
  body.classList.toggle("deep", look === "Deep");
  // The 3D view can use more height than the pixel canvas, so the buttons leave it some.
  const padH = look === "Deep" ? Math.min(h - ch, Math.max(PAD_MIN_H + 40, h * 0.36)) : h - ch;
  body.style.setProperty("--canvas-h", `${portrait && touch ? h - padH : ch}px`);
  // The canvas starts at the top in portrait, and is centred otherwise.
  const top = touch && portrait ? 0 : Math.max(0, (h - ch) / 2);
  body.style.setProperty("--canvas-y", `${top}px`);
  body.style.setProperty("--margin", `${Math.max(0, (w - cw) / 2)}px`);
  body.style.setProperty("--pad-h", portrait ? `${padH}px` : `${Math.round(h * 0.75)}px`);
  // ...and is wider than it, so the buttons beside it are slimmer.
  body.style.setProperty("--side", `${Math.floor(((w - cw) / 2 - 16) * (look === "Deep" ? 0.82 : 1))}px`);
  return {
    clear: !touch ? HUD_H.desktop : portrait ? padH + HUD_H.portrait : HUD_H.landscape,
    flat: { centreX: w / 2, centreY: top + ch / 3, tile: 8 * scale },
  };
};

/** Zone boundaries for touches, halfway between neighbouring buttons. */
const splitsFrom = (pad: HTMLElement) => (): Splits => {
  const rect = (zone: Zone) => pad.querySelector(`[data-zone="${zone}"]`)?.getBoundingClientRect();
  const [l, r, j, d] = [rect("left"), rect("right"), rect("jump"), rect("hop")];
  const w = window.innerWidth;
  return {
    ...(l && r && j && j.width > 0 ? { leftRight: (l.right + r.left) / 2, rightJump: (r.right + j.left) / 2 } : { leftRight: w / 4, rightJump: w / 2 }),
    jumpHop: j && d && d.height > 0 ? (j.bottom + d.top) / 2 : Infinity,
  };
};

/** A cavern as it is before anyone has been there, for building its scenery. */
const untouched = (level: number): Scene | undefined => {
  const game = new Game();
  game.warp(level);
  const scene = sceneOf(game.view() as View);
  game.free();
  return scene;
};
/** Where something at `x` is heard. In a round cavern the player is always in the middle. */
const panOf = (scene: Scene, x: number): number =>
  Math.min(1, Math.max(-1, scene.space.kind === "Round" ? across(scene, scene.player.x, x) / 128 : x / 128 - 1)) * 0.5;
const heard = (scene: Scene | undefined, effect: Effect): Heard => {
  if (scene === undefined) return { pan: 0, near: 1 };
  const { player, engine } = scene;
  /** Machines work all the time, so only those close by are loud. */
  const from = (x: number, y: number, reach: number): Heard => ({ pan: panOf(scene, x), near: Math.max(0, 1 - Math.hypot(x - player.x, 1.4 * (y - player.y - 16)) / reach) });
  switch (effect.kind) {
    // The cart always comes from the right.
    case "CartRang": return { pan: 0.6, near: 1 };
    case "Blast": return { pan: panOf(scene, effect.at.x), near: 1 };
    case "HammerFell": return from(effect.at.x + 4, effect.at.y, 150);
    case "EngineMoved": return from(engine.kind === "None" ? player.x : engine.x + engine.wide, player.y + 16, 110);
    default: return { pan: panOf(scene, player.x), near: 1 };
  }
};
/** How far below the ground a tall cavern is entered at the player is, from 0 to 1. */
const depthOf = ({ space, player }: Scene): number => (space.kind === "Tall" ? Math.min(1, Math.max(0, (player.y - 84) / 110)) : 0);
const isDeep = (scene: Scene | undefined): scene is Scene => scene !== undefined && scene.space.kind !== "Flat";

const main = async (): Promise<void> => {
  await init();
  const game = new Game();
  let music = storedMusic();
  const sound = createSound(music);
  const canvas = element<HTMLCanvasElement>("screen");
  canvas.width = SCREEN_W;
  canvas.height = SCREEN_H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("2D canvas unavailable");

  // Shell state: the hi-score (persisted) and the sound toggles.
  let hiScore = Number(localStorage.getItem(HI_SCORE_KEY) ?? 0) || 0;
  let muted = false;
  const stored = localStorage.getItem(TOUCH_KEY);
  let touch = stored === null ? window.matchMedia("(pointer: coarse)").matches : stored === "on";
  const pad = element<HTMLElement>("pad");

  const start = game.view() as View;
  const firstDeep = start.kind === "Title" ? start.levels.findIndex((_, level) => isDeep(untouched(level))) : -1;

  // The 3D view is a separate download, fetched while the title screen is up. Without it (no WebGL,
  // or it has not arrived yet) every cavern can be played in the pixel view.
  let look: Look = "Flat";
  let stage: Stage | undefined;
  const arrange = (): void => {
    const { clear, flat } = layout(canvas, touch, look);
    stage?.resize(window.innerWidth, window.innerHeight, clear, flat);
  };
  const loaded = import("./deep/stage")
    .then(({ createStage }) => {
      stage = createStage(element("stage"), untouched);
      arrange();
    })
    .catch((err: unknown) => console.warn("no 3D view, staying with pixels:", err));
  // Only then keep everything for offline play, so that the 3D view and its fonts are included.
  void loaded.then(() => document.fonts.ready).then(registerOffline);

  const fullscreen = element<HTMLButtonElement>("toggle-fullscreen");
  // iPhone Safari has no Fullscreen API for pages; hide the button where it can't work.
  fullscreen.hidden = !document.fullscreenEnabled;
  const showToggles = (): void => {
    element("toggle-touch").classList.toggle("off", !touch);
    fullscreen.textContent = document.fullscreenElement ? "WINDOW" : "FULLSCREEN";
    element("toggle-mute").classList.toggle("off", muted);
    element("toggle-music").classList.toggle("off", muted || music === "Off");
    element("toggle-music").textContent = music === "Low" ? "MUSIC LOW" : "MUSIC";
  };
  const setTouch = (on: boolean): void => {
    touch = on;
    arrange();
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
        music = nextMusicLevel(music);
        sound.setMusicLevel(music);
        localStorage.setItem(MUSIC_KEY, music);
        showToggles();
        return;
    }
  };
  document.addEventListener("fullscreenchange", showToggles);

  // What happened since the last frame. Sound and picture react once the new view is known.
  let news: readonly Effect[] = [];
  const handle = (effects: readonly Effect[]): void => {
    news = [...news, ...effects];
  };

  // The shared leaderboard. A run that starts in a later cavern (keys 2 to 6) is practice.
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

  arrange();
  showToggles();
  window.addEventListener("resize", arrange);

  /** Switch between pixels and depth when the player goes from one kind of cavern to the other. */
  const present = (scene: Scene | undefined): Stage | undefined => {
    const next: Look = stage !== undefined && isDeep(scene) ? "Deep" : "Flat";
    if (next !== look) {
      look = next;
      arrange();
      if (look === "Deep") stage?.enter();
      else stage?.leave();
    }
    return look === "Deep" ? stage : undefined;
  };

  const frame = (last: number) => (now: number): void => {
    const gamepad = games?.busy() ? false : pollPads();
    handle(game.advance(Math.min((now - last) / 1000, 0.25)) as Effect[]);
    const view = game.view() as View;
    rank(view);
    const scene = sceneOf(view);
    const deep = present(scene);
    sound.setStyle(
      isDeep(scene)
        ? { kind: "Modern", open: deep?.unfolded() ?? 1, pressure: scene.air < scene.airMax * 0.2 ? "Urgent" : "Calm", charges: scene.powder.kind === "None" ? "Rock" : "Ice", depth: depthOf(scene) }
        : { kind: "Beeper" },
    );
    if (scene) {
      const burning = view.kind === "Playing" && scene.powder.kind === "Laid" && scene.powder.cord.kind === "Burning";
      sound.setPlace(scene.culture, 1 - scene.air / scene.airMax, scene.tick, burning ? "Rush" : "Walk");
    }
    news.forEach((effect) => {
      sound.play(effect, heard(scene, effect));
      if (scene) deep?.react(effect, scene, now);
    });
    news = [];
    sound.setMusicActive(view.kind === "Playing");
    const score = view.kind === "Title" ? 0 : view.score;
    if (score > hiScore) {
      hiScore = score;
      localStorage.setItem(HI_SCORE_KEY, String(hiScore));
    }
    const context = { now, hiScore, muted, music, touch, gamepad };
    if (deep && scene && view.kind !== "Title" && view.kind !== "GameOver")
      deep.render(scene, view.kind, now, Math.min((now - last) / 1000, 0.1), { hiScore, sound: soundLabel(context), hints: hintsFor(context) });
    // Underneath, the pixel picture stays up until the 3D one has faded in over it.
    if (!deep || deep.unfolded() < 0.4) render(ctx, view, context);
    // Build the first 3D cavern while nobody is playing: it takes a moment.
    if (!deep && firstDeep >= 0 && (view.kind === "Completing" || (view.kind === "Title" && now > 1500))) stage?.prepare(firstDeep);
    requestAnimationFrame(frame(now));
  };
  requestAnimationFrame(frame(performance.now()));
};

main().catch((err: unknown) => {
  console.error(err);
  document.body.textContent = "Failed to start — see console.";
});
