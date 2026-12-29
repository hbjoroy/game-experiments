// The 3D presentation of a cavern: draws the same core `View` as render.ts, with depth.
// Loaded only when a cavern needs it (see main.ts).
import * as T from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import type { Effect, Point, Scene, Theme } from "../types";
import { createGuardians, createMiner } from "./actors";
import { createCave, planOf, type Plan } from "./cave";
import { createDecor } from "./decor";
import { guideFor, type Guide } from "./guide";
import { createHud, type HudContext, type Marker } from "./hud";
import { clamp, ease, mix, smooth, worldX, worldY, worldZ } from "./kit";
import { COLOR, createLook } from "./look";
import { createProps, itemSpot, jitter } from "./props";
import { createEmbers, createSparks } from "./sparks";

export type Moment = "Playing" | "Dying" | "Completing" | "Victory";

/** Where the pixel version draws the cavern on the page (CSS px): the 3D view starts out in the same place. */
export type FlatFrame = { readonly centreX: number; readonly centreY: number; readonly tile: number };

/** Light and air of a cavern, and how far the camera swings round while the player climbs (radians). */
type Air = { readonly dark: number; readonly fog: number; readonly above: number; readonly below: number; readonly glow: number; readonly swing: number };
const FURNACE: Air = { dark: 0x0c0405, fog: 0x1c0806, above: 0xa3a4d8, below: 0xd2521c, glow: 0xff5a1a, swing: 0 };
const AIR: Readonly<Record<Theme, Air>> = {
  Amber: FURNACE,
  Moss: FURNACE,
  Ember: FURNACE,
  Brass: { dark: 0x04060f, fog: 0x0a1030, above: 0x8fa6ff, below: 0xc98a30, glow: 0xffb030, swing: 0.6 },
};

/** Seconds for the flat picture to unfold into depth. */
const UNFOLD = 3.4;

/** `untouched` gives a cavern in its opening state, to build the scenery from. */
export const createStage = (container: HTMLElement, untouched: (level: number) => Scene | undefined) => {
  const renderer = new T.WebGLRenderer({ antialias: false, powerPreference: "high-performance" });
  container.append(renderer.domElement);
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const look = createLook(renderer);
  const hud = createHud(container);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");

  const scene = new T.Scene();
  const [dark, fog] = [new T.Color(FURNACE.dark), new T.Fog(FURNACE.fog, 40, 80)];
  scene.background = dark;
  scene.fog = fog;
  scene.environment = look.environment;
  const camera = new T.PerspectiveCamera(28, 1, 1, 200);
  // Squashed flat at first, then stretched into the screen.
  const world = new T.Group();
  scene.add(world);

  // Cool light from above against the warm glow from below: that contrast is what shows the shapes.
  const sky = new T.HemisphereLight(FURNACE.above, FURNACE.below, 1);
  const key = new T.DirectionalLight(0xffeee0, 1);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0006;
  key.shadow.normalBias = 0.035;
  Object.assign(key.shadow.camera, { left: -19, right: 19, top: 15, bottom: -13, near: 1, far: 60 });
  key.position.set(-7, 25, 19);
  key.target.position.set(0, 6, -4);
  const furnace = new T.PointLight(FURNACE.glow, 0, 26, 1.5);
  furnace.position.set(0, 3, -10.5);
  const under = new T.PointLight(FURNACE.glow, 0, 20, 1.6);
  under.position.set(0, -1.6, 6);
  const flash = new T.PointLight(0xffc070, 0, 30, 1.2);
  scene.add(sky, key, key.target, furnace, under, flash);

  const target = new T.WebGLRenderTarget(1, 1, { type: T.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(renderer, target);
  const bloom = new UnrealBloomPass(new T.Vector2(1, 1), 0.42, 0.6, 1);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  type Set = {
    readonly level: number;
    readonly root: T.Group;
    readonly plan: Plan;
    readonly total: number;
    readonly update: (s: Scene, moment: Moment, time: number, dt: number) => void;
    readonly sparks: ReturnType<typeof createSparks>;
  };
  let set: Set | undefined;
  let moment: Moment = "Playing";
  let size = { w: 1, h: 1, clear: 0, unit: 40 };
  let frame: FlatFrame = { centreX: 0, centreY: 0, tile: 24 };
  let unfolded = 1;
  let clock = 0;
  let shake = 0;
  let follow = { x: 0, y: 7 };
  let swing = 0;
  /** Marker over the horns until one has thrown the player. */
  let horns: "New" | "Known" = "New";
  let quality: "Full" | "NoGlow" = "Full";
  let resolution = 1;
  let slow = 0;
  let known: readonly Point[] = [];
  /** "Fetch the dynamite" stays up for a while after walking away from the rubble. */
  let fetch: { readonly guide: Guide; readonly until: number } | undefined;
  // `?quality=high` keeps everything on however slow it gets, for screenshots.
  const pinned = new URLSearchParams(location.search).get("quality") === "high";

  /** Build a cavern from its map. Everything is thrown away again when the next one starts. */
  const build = (s: Scene): Set => {
    set?.root.removeFromParent();
    set?.root.traverse((o) => {
      if (o instanceof T.Mesh || o instanceof T.Points) (o.geometry as T.BufferGeometry).dispose();
    });
    const root = new T.Group();
    world.add(root);
    const plan = planOf(s);
    const air = AIR[s.theme];
    dark.setHex(air.dark);
    fog.color.setHex(air.fog);
    sky.color.setHex(air.above);
    sky.groundColor.setHex(air.below);
    [furnace, under].forEach((lamp) => lamp.color.setHex(air.glow));
    look.dress(s.theme);
    const sparks = createSparks(root);
    const embers = createEmbers(root, plan.back);
    const cave = createCave(root, look, plan, s.theme === "Brass" ? "Brass" : "Lava");
    const decor = createDecor(root, look, plan, s.culture);
    const props = createProps({ parent: root, look, plan, sparks }, s, () => moment === "Completing" || moment === "Victory");
    const guardians = createGuardians(root, look, s);
    const miner = createMiner(root, look);
    return {
      level: s.level,
      root,
      plan,
      total: s.items.length,
      sparks,
      update: (now, doing, time, dt) => {
        const heat = 0.85 + Math.sin(time * 1.7) * 0.08 + Math.sin(time * 4.3) * 0.04;
        cave.update(now.tick, time, heat * mix(0.35, 1, unfolded));
        embers.update(time, size.unit * renderer.getPixelRatio(), unfolded);
        decor.update(time, now.breath);
        props.update(now, time, dt);
        guardians.update(now, time, dt);
        miner.update(now, doing === "Dying" ? "Dying" : doing === "Playing" ? "Working" : "Leaving", dt, time);
        miner.root.position.y += props.rise();
        sparks.update(dt);
      },
    };
  };

  const resize = (w: number, h: number, clear: number, flat: FlatFrame): void => {
    frame = flat;
    const ratio = Math.min(devicePixelRatio, 2, Math.sqrt(2600000 / (w * h))) * resolution;
    renderer.setPixelRatio(ratio);
    renderer.setSize(w, h);
    composer.setPixelRatio(ratio);
    composer.setSize(w, h);
    bloom.setSize((w * ratio) / 2, (h * ratio) / 2);
    size = { ...size, w, h, clear };
    camera.aspect = w / h;
  };

  /** Give up the glow first and sharpness second when the device cannot keep up. */
  const adapt = (dt: number): void => {
    if (pinned || dt <= 0) return;
    slow = dt > 0.03 ? slow + 1 : Math.max(0, slow - 1);
    if (slow < 40 || (quality === "NoGlow" && resolution < 0.65)) return;
    slow = 0;
    if (quality === "Full") quality = "NoGlow";
    else resolution *= 0.82;
    resize(size.w, size.h, size.clear, frame);
  };

  /** From a flat, straight-on picture that lines up with the pixels, to a camera looking down into the cavern. */
  const aim = (s: Scene, dt: number): void => {
    const u = unfolded;
    const open = smooth(0, 1, u);
    world.scale.z = Math.max(0.02, open);
    const wide = size.h - size.clear;
    // Whole cavern where it fits; on a narrow screen, closer in and following the player.
    const full = 17.4 * (size.h / wide);
    const fit = Math.max(full, 34 / camera.aspect);
    const close = Math.min(fit, Math.max(full, 19.5 / camera.aspect));
    const tall = mix(size.h / frame.tile, close, open);
    const across = tall * camera.aspect;
    const roam = Math.max(0, 16.8 - across / 2);
    const p = s.player;
    const near = clamp(worldX(p.x) + 0.5, -roam, roam);
    const speed = dt > 0 ? 4.5 : 1000;
    follow = { x: ease(follow.x, near + (worldX(p.x) - near) * 0.05, speed, dt || 1), y: ease(follow.y, worldY(p.y), speed, dt || 1) };
    const fov = mix(1.2, 30, open * open);
    camera.fov = fov;
    const distance = tall / 2 / Math.tan(T.MathUtils.degToRad(fov / 2));
    const pitch = open * 0.23;
    const lift = (size.clear / size.h) * tall * 0.5;
    const flatX = -(frame.centreX - size.w / 2) / frame.tile;
    const flatY = 7 + (frame.centreY - size.h / 2) / frame.tile;
    const look = new T.Vector3(mix(flatX, follow.x, open), mix(flatY, 7.35 + (follow.y - 7) * 0.05 - lift, open), mix(0, -3.6, open));
    const wobble = reduced.matches ? 0 : shake * shake * 0.9;
    // Leaning the camera with the player shows the depth between catwalks.
    const drift = reduced.matches ? 0 : open * (worldX(p.x) - follow.x * 0.4) * 0.12;
    camera.position.set(look.x + drift + jitter(clock, 1) * wobble, look.y + Math.sin(pitch) * distance + jitter(clock, 2) * wobble, look.z + Math.cos(pitch) * distance);
    // Higher up the camera swings round, slowly even when a horn throws the player: left stays left.
    const turn = reduced.matches ? 0 : open * smooth(1.5, 12, worldY(p.y + 16)) * AIR[s.theme].swing;
    swing = dt > 0 ? ease(swing, turn, 1.5, dt) : turn;
    const back = Math.cos(pitch) * distance;
    camera.position.x += Math.sin(swing) * back;
    camera.position.z += (Math.cos(swing) - 1) * back;
    // Seen from the side, what is further in moves across the picture. Follow the player there.
    const aside = (look.z - worldZ(p.depth)) * Math.tan(swing) * smooth(0.5, 5, roam);
    camera.position.x += aside;
    look.x += aside;
    camera.near = Math.max(0.5, distance - 32);
    camera.far = distance + 60;
    camera.lookAt(look);
    camera.updateProjectionMatrix();
    size.unit = size.h / tall;
    fog.near = distance - 1;
    fog.far = distance + mix(80, 34, open);
    // Even, shadowless light for the flat picture; lava and lamps for the deep one.
    const flicker = 1 + Math.sin(clock * 7.3) * 0.05 + Math.sin(clock * 12.7) * 0.04;
    sky.intensity = mix(3.4, 0.5, open);
    scene.environmentIntensity = mix(0.2, 0.4, open);
    key.intensity = mix(0.6, 1.9, open);
    key.shadow.intensity = open;
    furnace.intensity = open * 170 * flicker;
    under.intensity = open * 14 * flicker;
    flash.intensity = ease(flash.intensity, 0, 6, dt);
    bloom.strength = 0.34 * open;
  };

  const guideNow = (s: Scene): Guide | undefined => {
    const guide = guideFor(s, horns);
    if (guide?.kind === "Fetch") fetch = { guide, until: clock + 6 };
    const wanted = s.charges.some((c) => c.kind === "Stowed") && fetch !== undefined && clock < fetch.until;
    return guide ?? (wanted ? fetch?.guide : undefined);
  };
  /** Where a guide is on the page, once the camera has been aimed. */
  const locate = (s: Scene, plan: Plan): Marker | undefined => {
    const guide = guideNow(s);
    if (!guide) return undefined;
    const spot = new T.Vector3(worldX(guide.at.x) + 0.5, worldY(guide.at.y + 8) + (guide.kind === "Blast" ? 2.1 : 1.15), plan.z(Math.floor(guide.at.y / 8)) + (guide.kind === "Blast" ? 1 : 0.3));
    world.localToWorld(spot).project(camera);
    return { guide, x: ((spot.x + 1) / 2) * size.w, y: ((1 - spot.y) / 2) * size.h };
  };

  return {
    resize,
    /** Coming from a flat cavern: play the change from pixels to depth. */
    enter: (): void => {
      unfolded = reduced.matches ? 1 : 0;
      fetch = undefined;
      shake = 0;
      container.classList.add("deep");
    },
    leave: (): void => container.classList.remove("deep"),
    /** Build a cavern ahead of time, so that entering it does not stutter. */
    prepare: (level: number): void => {
      if (set !== undefined) return;
      const s = untouched(level);
      if (!s) return;
      set = build(s);
      set.update(s, "Playing", 0, 0);
      aim(s, 0);
      composer.render(0);
    },
    react: (e: Effect, s: Scene, now: number): void => {
      hud.react(e, s, now);
      if (!set) return;
      if (e.kind === "Blown") horns = "Known";
      const { plan, sparks } = set;
      const feet = new T.Vector3(worldX(s.player.x) + 0.5, worldY(s.player.y + 16), worldZ(s.player.depth));
      switch (e.kind) {
        case "Landed":
          sparks.burst(feet, { count: 7, speed: 1.6, color: 0xb08a70, heat: 0.7, size: 0.6, life: 0.35, kind: "Chunk", weight: 0.4, spread: 0.3 });
          shake = Math.max(shake, 0.12);
          return;
        case "ItemCollected": {
          const left = new Set(s.items.map(({ x, y }) => `${x},${y}`));
          known.filter(({ x, y }) => !left.has(`${x},${y}`)).forEach((item) => {
            const at = itemSpot(plan, item);
            [0x7dfcff, 0xff7dfc, 0xfff17d].forEach((color) => sparks.burst(at, { count: 12, speed: 5, color, heat: 2.6, weight: 0.3, life: 0.7 }));
            // In front of the miner, who is standing right there.
            flash.position.copy(at).add(new T.Vector3(0, 0.5, 1.6));
            flash.color.setHex(0x9ff0ff);
            flash.intensity = 40;
          });
          return;
        }
        case "GatesOpened":
          sparks.burst(feet.add(new T.Vector3(0, 0.9, -0.2)), { count: 16, speed: 3.5, color: COLOR.open, life: 0.5 });
          return;
        case "GatesShut":
          shake = Math.max(shake, 0.3);
          return;
        case "Blast": {
          const at = new T.Vector3(worldX(e.at.x) + 0.5, worldY(e.at.y + 4), plan.z(Math.floor(e.at.y / 8)));
          sparks.burst(at, { count: 110, speed: 15, color: 0xffa040, heat: 5, size: 2, life: 0.8, spread: 0.6 });
          sparks.burst(at, { count: 70, speed: 9, color: 0x8a5848, heat: 0.8, size: 2.3, life: 1.5, kind: "Chunk", spread: 1 });
          sparks.burst(at, { count: 30, speed: 3, color: 0xffd070, heat: 6, size: 4, life: 0.35, kind: "Chunk", weight: 0, spread: 1.2 });
          flash.position.copy(at).add(new T.Vector3(0, 1, 1.5));
          flash.color.setHex(0xffb060);
          flash.intensity = reduced.matches ? 200 : 900;
          shake = 1;
          return;
        }
        case "Blown":
          sparks.burst(feet, { count: 26, speed: 9, color: 0xffd890, heat: 2.2, life: 0.55, spread: 0.7 });
          shake = Math.max(shake, 0.3);
          return;
        case "Died":
          sparks.burst(feet.add(new T.Vector3(0, 0.9, 0)), { count: 34, speed: 6, color: 0xff4030, heat: 3 });
          shake = Math.max(shake, 0.5);
          return;
        case "ExitOpened":
          shake = Math.max(shake, 0.2);
          return;
        default:
          return;
      }
    },
    render: (s: Scene, doing: Moment, now: number, dt: number, c: HudContext): void => {
      if (set?.level !== s.level) set = build(untouched(s.level) ?? s);
      moment = doing;
      adapt(dt);
      clock += dt;
      unfolded = Math.min(1, unfolded + dt / UNFOLD);
      // First the 3D picture replaces the pixels, then the new score panel comes up.
      container.style.setProperty("--shown", smooth(0, 0.16, unfolded).toFixed(3));
      container.style.setProperty("--panel", smooth(0.35, 0.65, unfolded).toFixed(3));
      shake = Math.max(0, shake - dt * 1.5);
      set.update(s, doing, clock, dt);
      known = s.items;
      aim(s, dt);
      hud.update(s, set.total, doing, now, c, locate(s, set.plan));
      if (quality === "Full") composer.render(dt);
      else renderer.render(scene, camera);
    },
    /** How far the picture has unfolded, 0 to 1. */
    unfolded: (): number => unfolded,
  };
};
export type Stage = ReturnType<typeof createStage>;
