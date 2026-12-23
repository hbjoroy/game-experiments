import * as T from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { arena, type Motion } from "./arena";
import { dock } from "./dock";
import { robot } from "./robot";
import { byId, type Effect, type View } from "./types";
import { Game } from "./wasm/game";

export const createView = () => {
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: false });
  byId("stage").append(renderer.domElement);
  const hero = dock();
  const bot = robot();
  const board = arena(Game.width(), Game.height(), Game.step(), Game.mine_step());
  const compact = matchMedia("(pointer:coarse),(max-width:720px)");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  // `?quality=high` keeps every effect on, whatever the frame rate. Use it for screenshots.
  const pinned = new URLSearchParams(location.search).get("quality") === "high";
  const target = new T.WebGLRenderTarget(1, 1, { type: T.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(renderer, target);
  const pass = new RenderPass(new T.Scene(), new T.PerspectiveCamera());
  const bloom = new UnrealBloomPass(new T.Vector2(1, 1), 0.3, 0.36, 0.66);
  composer.addPass(pass);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
  let glowing = true;
  let clock = 0;
  let lastTitle = false;
  let draw = true;
  let previous: View["phase"] = "Title";
  let settled = 0;
  let slowFrames = 0;
  let resolution = 1;
  const resize = () => {
    draw = true;
    const w = innerWidth,
      h = innerHeight;
    const ratio = Math.min(devicePixelRatio, 2, Math.sqrt(2300000 / (w * h))) * resolution;
    renderer.setPixelRatio(ratio);
    renderer.setSize(w, h);
    composer.setPixelRatio(ratio);
    composer.setSize(w, h);
    // Bloom is soft anyway. A quarter of the pixels looks the same.
    bloom.setSize((w * ratio) / 2, (h * ratio) / 2);
    hero.resize(w, h);
    const wide = h <= 530 && w > h;
    // Full screen can put the HUD under a camera cutout. The style sheet moves it down by as much.
    const inset = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--safe-top")) || 0;
    const top = inset + (wide ? 49 : w <= 720 ? 112 : Math.min(104, Math.max(68, h * 0.1)));
    const bottom =
      compact.matches && !wide ? Math.max(h * 0.28, 161) : wide ? 39 : Math.min(85, Math.max(55, h * 0.08));
    board.resize(w, h, top, bottom, wide && compact.matches ? w * 0.33 : 0);
  };
  const paint = (scene: T.Scene, camera: T.Camera) => {
    if (!glowing) {
      renderer.render(scene, camera);
      return;
    }
    pass.scene = scene;
    pass.camera = camera;
    composer.render();
  };
  // Give up the glow first and sharpness second.
  const adapt = (dt: number) => {
    if (pinned || (!glowing && resolution <= 0.7)) return;
    slowFrames = dt > (glowing ? 0.031 : 0.042) ? slowFrames + 1 : Math.max(0, slowFrames - 1);
    if (slowFrames <= 24) return;
    slowFrames = 0;
    if (glowing) {
      glowing = false;
      target.dispose();
    } else resolution *= 0.81;
    resize();
  };
  const render = (s: View, dt: number, steady: boolean) => {
    const title = s.phase === "Title";
    settled = s.phase === previous ? settled + dt : 0;
    // Let the last shot of a deck play out, then stop drawing behind the dialog.
    const finale = !reduce.matches && settled < 4 && ["Clear", "Won", "Lost"].includes(s.phase);
    const live = s.phase === "Playing" || finale || (title && !reduce.matches);
    if (!draw && !live && s.phase === previous) return;
    draw = false;
    previous = s.phase;
    if (live) adapt(dt);
    if (lastTitle !== title || !bot.root.parent) {
      (title ? hero : board).rig.add(bot.root);
      bot.root.scale.setScalar(title ? 1 : 0.56);
      lastTitle = title;
    }
    if (title || s.phase === "Playing") clock += dt;
    const t = title && reduce.matches ? 1 : clock;
    bot.animated(t, title);
    const motion: Motion = steady || reduce.matches ? "Steady" : "Action";
    if (title) hero.render(paint, t);
    else board.render(paint, s, dt, motion);
  };
  resize();
  window.addEventListener("resize", resize);
  return {
    render,
    paint: board.paint,
    direction: board.direction,
    react: (e: Effect, before: View, after: View) => board.react(e, before, after),
    redraw: () => {
      draw = true;
    },
    // Seconds a finished deck is shown off before its dialog opens.
    finale: () => (reduce.matches ? 0 : 1.9),
  };
};
