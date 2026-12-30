// The 3D presentation of a cavern: draws the same core `View` as render.ts, with depth.
// Loaded only when a cavern needs it (see main.ts).
import * as T from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { scrollOf, type Effect, type Point, type Scene, type Theme } from "../types";
import { createGuardians, createMiner } from "./actors";
import { bendable, createTurntable, nearest, rolled, setBend } from "./bend";
import { createCave, planOf, type Plan } from "./cave";
import { createDecor } from "./decor";
import { swayOf } from "./engine";
import { guideFor, isStill, rodUnder, wayUnder, type Guide, type Way } from "./guide";
import { createHall } from "./hall";
import { createHud, type HudContext, type Marker } from "./hud";
import { clamp, ease, mix, smooth, worldX, worldY, worldZ } from "./kit";
import { COLOR, createLook } from "./look";
import { createMine } from "./mine";
import { createProps, itemSpot, jitter } from "./props";
import { createEmbers, createSparks } from "./sparks";
import { createTower } from "./tower";
import { createWorks, slant } from "./works";

export type Moment = "Playing" | "Dying" | "Completing" | "Victory";

/** Where the pixel version draws the cavern on the page (CSS px): the 3D view starts out in the same place. */
export type FlatFrame = { readonly centreX: number; readonly centreY: number; readonly tile: number };

type Lamp = { readonly at: T.Vector3Tuple; readonly power: number };
/** Light and air of a cavern, and the camera's place in it. */
type Air = {
  readonly dark: number;
  readonly fog: number;
  /** How far one can see past the player. */
  readonly clear: number;
  readonly above: number;
  readonly below: number;
  readonly sky: number;
  /** The one lamp that throws shadows. */
  readonly sun: { readonly color: number; readonly power: number };
  /** Warm lamps, from the middle of the picture. A cavern with a lamp of its own more than the others has one less
   *  here: with as many lamps everywhere, the caverns share their shaders, and there is no wait at the door. */
  readonly glow: number;
  readonly lamps: readonly [Lamp, Lamp?];
  /** How steeply the camera looks down, how far in it looks, and how far it swings round while the player climbs. */
  readonly pitch: number;
  readonly focus: number;
  readonly swing: number;
};
const FURNACE: Air = {
  dark: 0x0c0405, fog: 0x1c0806, clear: 34, above: 0xa3a4d8, below: 0xd2521c, sky: 0.5, sun: { color: 0xffeee0, power: 1.9 },
  glow: 0xff5a1a, lamps: [{ at: [0, 3, -10.5], power: 170 }, { at: [0, -1.6, 6], power: 14 }], pitch: 0.23, focus: -3.6, swing: 0,
};
const AIR: Readonly<Record<Theme, Air>> = {
  Amber: FURNACE,
  Moss: FURNACE,
  Ember: FURNACE,
  Brass: { ...FURNACE, dark: 0x04060f, fog: 0x0a1030, above: 0x8fa6ff, below: 0xc98a30, glow: 0xffb030, swing: 0.6 },
  Malachite: {
    dark: 0x030f0e, fog: 0x0a2c2a, clear: 74, above: 0xc8f4ff, below: 0x1f6a54, sky: 0.8, sun: { color: 0xe0f6ff, power: 2.3 },
    glow: 0xffa04a, lamps: [{ at: [8, 9, 6], power: 64 }], pitch: 0.2, focus: -2, swing: 0,
  },
  // The hall. Its lamp goes with the player.
  Brick: {
    dark: 0x0d1530, fog: 0x1a1820, clear: 60, above: 0xffd8b8, below: 0x2a3a5a, sky: 0.62, sun: { color: 0xffd9a8, power: 2 },
    glow: 0xffb060, lamps: [{ at: [1.5, 4.5, 5.5], power: 34 }], pitch: 0.17, focus: 1, swing: 0,
  },
};
/** Down in the mine below the hall. */
const PIT: Air = {
  dark: 0x04060a, fog: 0x04070e, clear: 44, above: 0x7f9fd8, below: 0x1a2030, sky: 0.3, sun: { color: 0x9fc0ff, power: 0.62 },
  glow: 0xffb060, lamps: [{ at: [1.5, 3.4, 5], power: 24 }], pitch: 0.17, focus: 1, swing: 0,
};

/** Seconds for the flat picture to unfold into depth. */
const UNFOLD = 3.4;
/** Seconds for a round cavern to roll itself up, once it is deep. */
const ROLL = 3.2;
/** Seconds that all of a tall cavern is in the picture, and then for the camera to dive in to the player. */
const WHOLE = 1.6;
const DIVE = 2.4;
/** The shadow lamp follows the player in steps of this many tiles: moving all the time, it would make shadows crawl. */
const STRIDE = 4;
/** Further than this and the camera cuts to the player rather than whirling round the tower (tiles). */
const CUT = 12;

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
  const camera = new T.PerspectiveCamera(28, 1, 1, 200);
  // Squashed flat at first, then stretched into the screen.
  const world = new T.Group();
  scene.add(world);

  // Cool light from above against the warm glow from below: that contrast is what shows the shapes.
  const sky = new T.HemisphereLight(FURNACE.above, FURNACE.below, 1);
  const key = new T.DirectionalLight(FURNACE.sun.color, 1);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.bias = -0.0006;
  key.shadow.normalBias = 0.035;
  const furnace = new T.PointLight(FURNACE.glow, 0, 26, 1.5);
  const under = new T.PointLight(FURNACE.glow, 0, 20, 1.6);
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
    readonly roots: readonly T.Object3D[];
    readonly plan: Plan;
    readonly total: number;
    readonly air: Air;
    /** Whether it is all in the picture, goes round and turns with the player, or is too high for one picture. */
    readonly shape: "Open" | "Round" | "Tall";
    readonly update: (s: Scene, moment: Moment, time: number, dt: number) => void;
    /** After the camera has been aimed: have everything where it is seen. */
    readonly settle: (time: number) => void;
    readonly sparks: ReturnType<typeof createSparks>;
  };
  let set: Set | undefined;
  let moment: Moment = "Playing";
  let size = { w: 1, h: 1, clear: 0, unit: 40 };
  let frame: FlatFrame = { centreX: 0, centreY: 0, tile: 24 };
  let unfolded = 1;
  /** 0: a strip. 1: a tower. */
  let up = 1;
  /** Seconds since the opening picture of a tall cavern. */
  let dived = WHOLE + DIVE;
  let clock = 0;
  let shake = 0;
  let follow = { x: 0, y: 7 };
  let swing = 0;
  /** Marker over the horns until one has thrown the player. */
  let horns: "New" | "Known" = "New";
  /** And over the next step of the man engine, until the player has stepped across this often. */
  const ENOUGH = 4;
  let crossed = 0;
  let rod: ReturnType<typeof rodUnder> = "None";
  let carried: Way | "None" = "None";
  let quality: "Full" | "NoGlow" = "Full";
  let resolution = 1;
  let slow = 0;
  let known: readonly Point[] = [];
  /** "Fetch the dynamite" stays up for a while after walking away from the rubble. */
  let fetch: { readonly guide: Guide; readonly until: number } | undefined;
  // `?quality=high` keeps everything on however slow it gets, for screenshots.
  const pinned = new URLSearchParams(location.search).get("quality") === "high";

  /** Where the picture shows what is at `x`: in a round cavern, the way round that is shorter. */
  const place = (x: number): number => (set?.shape === "Round" ? nearest(x, follow.x) : x);

  /** What stands still in a cavern. `apart` is what must not be squashed or rolled up with it. */
  type Scenery = { readonly apart: readonly T.Object3D[]; readonly update: (s: Scene, time: number) => void; readonly settle: (time: number) => void };
  const openScenery = (root: T.Object3D, plan: Plan, s: Scene): Scenery => {
    const embers = createEmbers(root, plan.back);
    const cave = createCave(root, look, plan, s.theme === "Brass" ? "Brass" : "Lava");
    const decor = createDecor(root, look, plan, s.culture);
    return {
      apart: [],
      settle: () => undefined,
      update: (now, time) => {
        const heat = 0.85 + Math.sin(time * 1.7) * 0.08 + Math.sin(time * 4.3) * 0.04;
        cave.update(now.tick, time, heat * mix(0.35, 1, unfolded));
        embers.update(time, size.unit * renderer.getPixelRatio(), unfolded);
        decor.update(time, now.breath);
      },
    };
  };
  const roundScenery = (root: T.Object3D, plan: Plan): Scenery => {
    createTower(root, look, plan);
    const hall = createHall(scene, look);
    return { apart: [hall.root], update: () => undefined, settle: (time) => hall.update(time, size.unit * renderer.getPixelRatio(), follow.x, smooth(0.2, 1, unfolded)) };
  };

  const tallScenery = (root: T.Object3D, plan: Plan): Scenery => {
    const base = plan.top(plan.rows - 1);
    const mine = createMine(root, look, plan, base);
    const works = createWorks(root, look, plan, base);
    let turns = 0;
    let last: number | undefined;
    return {
      apart: [],
      settle: () => undefined,
      update: (now) => {
        mine.update(now);
        if (now.engine.kind === "None") return;
        // The wheels go on turning the same way while the rods go up and down.
        const raised = now.engine.raised / now.engine.stroke;
        turns += Math.abs(raised - (last ?? raised)) * 0.5;
        last = raised;
        works.update(turns);
      },
    };
  };
  const SHAPES = { Flat: "Open", Terraced: "Open", Round: "Round", Tall: "Tall" } as const;

  /** Build a cavern from its map. Everything is thrown away again when the next one starts. */
  const build = (s: Scene): Set => {
    set?.roots.forEach((old) => {
      old.removeFromParent();
      old.traverse((o) => {
        if (o instanceof T.Mesh || o instanceof T.Points) (o.geometry as T.BufferGeometry).dispose();
        if (o instanceof T.InstancedMesh) o.dispose();
      });
    });
    const root = new T.Group();
    world.add(root);
    const plan = planOf(s);
    const air = AIR[s.theme];
    const shape = SHAPES[s.space.kind];
    up = reduced.matches ? 1 : 0;
    dived = reduced.matches ? WHOLE + DIVE : 0;
    reach(shape);
    dark.setHex(air.dark);
    fog.color.setHex(air.fog);
    sky.color.setHex(air.above);
    sky.groundColor.setHex(air.below);
    key.color.setHex(air.sun.color);
    [furnace, under].forEach((lamp) => lamp.color.setHex(air.glow));
    scene.environment = look.environment(s.theme);
    look.dress(s.theme);
    // Sparks and the hall go their own ways round.
    const bits = new T.Group();
    const sparks = createSparks(bits);
    const scenery = shape === "Round" ? roundScenery(root, plan) : shape === "Tall" ? tallScenery(root, plan) : openScenery(root, plan, s);
    const props = createProps({ parent: root, look, plan, sparks }, s, () => moment === "Completing" || moment === "Victory");
    const guardians = createGuardians(root, look, s);
    const miner = createMiner(root, look);
    const table = shape === "Round" ? createTurntable(root) : undefined;
    root.add(bits);
    bendable(root);
    return {
      level: s.level,
      roots: [root, ...scenery.apart],
      plan,
      total: s.items.length,
      air,
      shape,
      sparks,
      settle: (time) => {
        setBend(follow.x, shape === "Round" ? smooth(0, 1, up) : 0);
        table?.turn(follow.x, up);
        scenery.settle(time);
      },
      update: (now, doing, time, dt) => {
        scenery.update(now, time);
        props.update(now, time, dt);
        guardians.update(now, time, dt);
        miner.update(now, doing === "Dying" ? "Dying" : doing === "Playing" ? "Working" : "Leaving", dt, time);
        miner.root.position.y += props.rise() + swayOf(now);
        sparks.update(dt, place);
      },
    };
  };

  /** How much the shadows have to cover. The mine is lit from one place, wherever the player is in it. */
  const reach = (shape: Set["shape"]): void => {
    const box = shape === "Tall" ? { left: -20, right: 20, top: 23, bottom: -23, near: 1, far: 90 } : { left: -19, right: 19, top: 15, bottom: -13, near: 1, far: 60 };
    Object.assign(key.shadow.camera, box);
    key.shadow.camera.updateProjectionMatrix();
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

  /** From the evening light of the hall to the dark of the mine below it. */
  const descend = (hall: Air): Air => {
    const down = smooth(3.4, -1.5, follow.y) * smooth(WHOLE, WHOLE + DIVE, dived);
    const between = (of: (a: Air) => number): number => mix(of(hall), of(PIT), down);
    const shade = (c: T.Color, of: (a: Air) => number): T.Color => c.setHex(of(hall)).lerp(tone.setHex(of(PIT)), down);
    shade(dark, (a) => a.dark);
    shade(fog.color, (a) => a.fog);
    shade(sky.color, (a) => a.above);
    shade(sky.groundColor, (a) => a.below);
    shade(key.color, (a) => a.sun.color);
    const lamp = { at: hall.lamps[0].at, power: between((a) => a.lamps[0].power) };
    return { ...hall, clear: between((a) => a.clear), sky: between((a) => a.sky), sun: { ...hall.sun, power: between((a) => a.sun.power) }, lamps: [lamp] };
  };
  const tone = new T.Color();

  /** From a flat, straight-on picture that lines up with the pixels, to a camera looking down into the cavern. */
  const aim = (s: Scene, { air: home, shape }: Set, dt: number): void => {
    const u = unfolded;
    const air = shape === "Tall" ? descend(home) : home;
    const open = smooth(0, 1, u);
    world.scale.z = Math.max(0.02, open);
    const wide = size.h - size.clear;
    // Whole cavern where it fits; on a narrow screen, closer in and following the player.
    const full = 17.4 * (size.h / wide);
    const fit = Math.max(full, 34 / camera.aspect);
    const close = Math.min(fit, Math.max(full, 19.5 / camera.aspect));
    const high = shape === "Tall";
    // A tall cavern opens with all of it in the picture, cut open like a doll's house.
    const whole = high ? 1 - smooth(WHOLE, WHOLE + DIVE, dived) : 0;
    const everything = Math.max(45 * (size.h / wide), 35 / camera.aspect);
    const tall = mix(size.h / frame.tile, mix(close, everything, whole), open);
    const across = tall * camera.aspect;
    const roam = Math.max(0, 16.8 - across / 2);
    const p = s.player;
    const round = shape === "Round";
    const near = clamp(worldX(p.x) + 0.5, -roam, roam);
    // Round the tower there are no sides to stop at: keep to the copy of the player that is nearest.
    const to = round ? nearest(worldX(p.x) + 0.5, follow.x) : near + (worldX(p.x) - near) * 0.05;
    const speed = dt > 0 && !(round && Math.abs(to - follow.x) > CUT) ? 4.5 : 1000;
    follow = { x: ease(follow.x, to, speed, dt || 1), y: ease(follow.y, worldY(p.y), speed, dt || 1) };
    const fov = mix(1.2, 30, open * open);
    camera.fov = fov;
    const distance = tall / 2 / Math.tan(T.MathUtils.degToRad(fov / 2));
    const pitch = open * mix(air.pitch, 0.1, whole);
    const lift = (size.clear / size.h) * tall * 0.5;
    // Up on the last ring of a tower the map would be in the way.
    const height = round ? 7 + Math.max(0, follow.y - 5) * 0.36 : high ? mix(clamp(follow.y + 1, -5, 10), 6.2, whole) : 7.35 + (follow.y - 7) * 0.05;
    // A tall cavern goes further in the higher it gets, and so does the camera.
    const focus = high ? mix(slant(height + 12) + air.focus, -6, whole) : air.focus;
    const middleX = follow.x * (1 - whole);
    const flatX = (round ? follow.x : 0) - (frame.centreX - size.w / 2) / frame.tile;
    const flatY = 7 - scrollOf(s) / 8 + (frame.centreY - size.h / 2) / frame.tile;
    const look = new T.Vector3(mix(flatX, middleX, open), mix(flatY, height - lift, open), mix(0, focus, open));
    const wobble = reduced.matches ? 0 : shake * shake * 0.9;
    // Leaning the camera with the player shows the depth between catwalks.
    const drift = reduced.matches || round ? 0 : open * (1 - whole) * (worldX(p.x) - follow.x * 0.4) * 0.12;
    camera.position.set(look.x + drift + jitter(clock, 1) * wobble, look.y + Math.sin(pitch) * distance + jitter(clock, 2) * wobble, look.z + Math.cos(pitch) * distance);
    // Higher up the camera swings round, slowly even when a horn throws the player: left stays left.
    const turn = reduced.matches ? 0 : open * smooth(1.5, 12, worldY(p.y + 16)) * air.swing;
    swing = dt > 0 ? ease(swing, turn, 1.5, dt) : turn;
    const back = Math.cos(pitch) * distance;
    camera.position.x += Math.sin(swing) * back;
    camera.position.z += (Math.cos(swing) - 1) * back;
    // Seen from the side, what is further in moves across the picture. Follow the player there.
    const aside = (look.z - worldZ(p.depth)) * Math.tan(swing) * smooth(0.5, 5, roam);
    camera.position.x += aside;
    look.x += aside;
    camera.near = Math.max(0.5, distance - 32);
    camera.far = distance + (round || high ? 90 : 60);
    camera.lookAt(look);
    camera.updateProjectionMatrix();
    size.unit = size.h / tall;
    fog.near = distance - 1;
    fog.far = distance + mix(80, mix(air.clear, 160, whole), open);
    // Even, shadowless light for the flat picture; lava and lamps for the deep one.
    const flicker = 1 + Math.sin(clock * 7.3) * 0.05 + Math.sin(clock * 12.7) * 0.04;
    sky.intensity = mix(3.4, air.sky, open);
    scene.environmentIntensity = mix(0.2, 0.4, open);
    key.intensity = mix(0.6, air.sun.power, open);
    key.shadow.intensity = open;
    const middle = round ? follow.x : 0;
    const step = Math.round(middle / STRIDE) * STRIDE;
    if (high) {
      key.position.set(-14, 34, 34);
      key.target.position.set(0, 2, -8);
    } else {
      key.position.set(step - 7, 25, 19);
      key.target.position.set(step, 6, -4);
    }
    [furnace, under].forEach((lamp, i) => {
      const { at, power } = air.lamps[i] ?? air.lamps[0];
      lamp.visible = i < air.lamps.length;
      if (high) lamp.position.set(at[0] + follow.x, at[1] + follow.y, at[2] + slant(follow.y + 12));
      else lamp.position.set(at[0] + middle, at[1], at[2]);
      lamp.intensity = open * power * flicker * (1 - whole);
    });
    flash.intensity = ease(flash.intensity, 0, 6, dt);
    bloom.strength = 0.34 * open;
  };

  const guideNow = (s: Scene): Guide | undefined => {
    const now = rodUnder(s);
    if (now !== "None" && rod !== "None" && now !== rod) crossed += 1;
    if (s.player.pose !== "Air") {
      rod = now;
      if (now === "None" || !isStill(s)) carried = wayUnder(s);
    }
    const guide = guideFor(s, { horns, engine: crossed < ENOUGH ? "New" : "Known", carried });
    if (guide?.kind === "Fetch") fetch = { guide, until: clock + 6 };
    const wanted = s.charges.some((c) => c.kind === "Stowed") && fetch !== undefined && clock < fetch.until;
    return guide ?? (wanted ? fetch?.guide : undefined);
  };
  /** Where a guide is on the page, once the camera has been aimed. */
  const locate = (s: Scene, plan: Plan): Marker | undefined => {
    const guide = guideNow(s);
    if (!guide) return undefined;
    const spot = new T.Vector3(worldX(guide.at.x) + 0.5, worldY(guide.at.y + 8) + (guide.kind === "Blast" ? 2.1 : 1.15), plan.z(Math.floor(guide.at.y / 8)) + (guide.kind === "Blast" ? 1 : 0.3));
    const x = place(spot.x);
    const aside = Math.sign(x - follow.x);
    // Behind the tower there is nothing to point at, only a way round.
    const hidden = set?.shape === "Round" && Math.abs(x - follow.x) > 14;
    const at = rolled(world.localToWorld(spot.setX(x))).project(camera);
    return { guide, x: hidden ? size.w * (0.5 + aside) : ((at.x + 1) / 2) * size.w, y: ((1 - at.y) / 2) * size.h };
  };

  // A phone may take the graphics memory back while the game is out of sight. three.js sends its own things again,
  // but not what the card itself has drawn: build the cavern anew with that.
  renderer.domElement.addEventListener("webglcontextrestored", () => {
    look.redraw();
    if (!set) return;
    const s = untouched(set.level);
    if (s) set = build(s);
  });

  return {
    resize,
    /** Coming from a flat cavern: play the change from pixels to depth. */
    enter: (): void => {
      unfolded = reduced.matches ? 1 : 0;
      up = reduced.matches ? 1 : 0;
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
      aim(s, set, 0);
      set.settle(0);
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
            flash.position.set(place(at.x), at.y + 0.5, at.z + 1.6);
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
          // Barrels go off one after the other, so each is a little less than a stick of dynamite.
          if (s.powder.kind === "Laid") {
            sparks.burst(at, { count: 120, speed: 13, color: 0xff8a28, heat: 4, size: 1.9, life: 0.8, spread: 0.6 });
            sparks.burst(at, { count: 28, speed: 9, color: 0x9a5a34, heat: 0.7, size: 1.5, life: 1.3, kind: "Chunk", spread: 1 });
            sparks.burst(at, { count: 24, speed: 3.6, color: 0xffa040, heat: 4, size: 3.2, life: 0.35, kind: "Chunk", weight: 0, spread: 1.2 });
            flash.position.set(place(at.x), at.y + 1, at.z + 1.5);
            flash.color.setHex(0xffb060);
            flash.intensity = reduced.matches ? 90 : 260;
            // The further round the tower, the less it shakes.
            shake = Math.max(shake, 0.95 * smooth(30, 4, Math.abs(place(at.x) - follow.x)));
            return;
          }
          sparks.burst(at, { count: 110, speed: 15, color: 0xffa040, heat: 5, size: 2, life: 0.8, spread: 0.6 });
          sparks.burst(at, { count: 70, speed: 9, color: 0x8a5848, heat: 0.8, size: 2.3, life: 1.5, kind: "Chunk", spread: 1 });
          sparks.burst(at, { count: 30, speed: 3, color: 0xffd070, heat: 6, size: 4, life: 0.35, kind: "Chunk", weight: 0, spread: 1.2 });
          flash.position.copy(at).add(new T.Vector3(0, 1, 1.5));
          flash.color.setHex(0xffb060);
          flash.intensity = reduced.matches ? 200 : 900;
          shake = 1;
          return;
        }
        case "BeltsTurned":
          sparks.burst(feet.add(new T.Vector3(0, 0.9, -0.2)), { count: 16, speed: 3.5, color: COLOR.open, life: 0.5 });
          return;
        case "HammerFell": {
          const at = new T.Vector3(worldX(e.at.x) + 1, worldY(e.at.y) + 0.12, plan.z(Math.floor(e.at.y / 8)));
          const away = at.distanceTo(feet);
          if (away > 22) return;
          sparks.burst(at, { count: 26, speed: 8, color: 0xffa840, heat: 4, size: 1.4, life: 0.5, spread: 0.7 });
          shake = Math.max(shake, 0.32 * smooth(14, 3, away));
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
      if (unfolded > 0.55) up = Math.min(1, up + dt / ROLL);
      // Whoever sets off at once does not have to wait for the camera.
      const eager = s.player.pose !== "Stand";
      if (unfolded > 0.8 || eager) dived = Math.min(WHOLE + DIVE, dived + dt * (eager ? 2.5 : 1));
      // First the 3D picture replaces the pixels, then the new score panel comes up.
      container.style.setProperty("--shown", smooth(0, 0.16, unfolded).toFixed(3));
      container.style.setProperty("--panel", smooth(0.35, 0.65, unfolded).toFixed(3));
      shake = Math.max(0, shake - dt * 1.5);
      set.update(s, doing, clock, dt);
      known = s.items;
      aim(s, set, dt);
      set.settle(clock);
      hud.update(s, set.total, doing, now, c, locate(s, set.plan), size.w / size.unit / 2);
      if (quality === "Full") composer.render(dt);
      else renderer.render(scene, camera);
    },
    /** How far the picture has unfolded, 0 to 1. */
    unfolded: (): number => unfolded,
  };
};
export type Stage = ReturnType<typeof createStage>;
