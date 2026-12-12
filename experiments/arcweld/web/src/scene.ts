import * as T from "three";
import { arena } from "./arena";
import { dock } from "./dock";
import { robot } from "./robot";
import { byId, type View } from "./types";
import { Game } from "./wasm/game";

export const createView = () => {
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: false });
  byId("stage").append(renderer.domElement);
  const hero = dock();
  const bot = robot();
  const board = arena(Game.width(), Game.height(), Game.step(), Game.mine_step());
  const compact = matchMedia("(pointer:coarse),(max-width:720px)");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let clock = 0;
  let lastTitle = false;
  let draw = true;
  let previous: View["phase"] = "Title";
  let slowFrames = 0;
  let resolution = 1;
  const resize = () => {
    draw = true;
    const w = innerWidth,
      h = innerHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2, Math.sqrt(2300000 / (w * h))) * resolution);
    renderer.setSize(w, h);
    hero.resize(w, h);
    const wide = h <= 530 && w > h;
    const top = wide ? 49 : w <= 720 ? 112 : Math.min(104, Math.max(68, h * 0.1));
    const bottom =
      compact.matches && !wide ? Math.max(h * 0.28, 161) : wide ? 39 : Math.min(85, Math.max(55, h * 0.08));
    board.resize(w, h, top, bottom, wide && compact.matches ? w * 0.33 : 0);
  };
  const render = (s: View, dt: number) => {
    const title = s.phase === "Title";
    const live = s.phase === "Playing" || (title && !reduce.matches);
    if (!draw && !live && s.phase === previous) return;
    draw = false;
    previous = s.phase;
    if (live && resolution > 0.7) {
      slowFrames = dt > 0.042 ? slowFrames + 1 : Math.max(0, slowFrames - 1);
      if (slowFrames > 24) {
        resolution *= 0.81;
        slowFrames = 0;
        resize();
      }
    }
    if (lastTitle !== title || !bot.root.parent) {
      (title ? hero : board).rig.add(bot.root);
      bot.root.scale.setScalar(title ? 1 : 0.535);
      lastTitle = title;
    }
    if (title || s.phase === "Playing") clock += dt;
    const t = title && reduce.matches ? 1 : clock;
    bot.animated(t, title);
    if (title) hero.render(renderer, t);
    else board.render(renderer, s, t, dt);
  };
  resize();
  window.addEventListener("resize", resize);
  return { render, paint: board.paint, direction: board.direction };
};
