// The machines of the German mine: the man engine, whose steps carry miners up and down its shaft, and the steam
// hammers. Both are drawn from what the core says about them, so they are always where the rules have them.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { assertNever, type Hammer, type Scene } from "../types";
import { HALF_DECK, type Plan } from "./cave";
import { add, clamp, createBatch, mix, paint, solid, worldX, worldY } from "./kit";
import type { Look } from "./look";
import type { Context, Prop } from "./props";

const NONE: Prop = { update: () => undefined };

/** Gold for up, blue for down. */
const WAYS = { Up: 0xffc62e, Down: 0x4fb4ff } as const;

/** An arrow on a dark plate, pointing up. */
const arrowMap = () =>
  paint(128, 64, (c) => {
    c.fillStyle = "#0a0a0c";
    c.fillRect(0, 0, 128, 64);
    c.fillStyle = "#ffffff";
    [32, 96].forEach((x) => {
      c.beginPath();
      ([[0, -26], [24, 0], [10, 0], [10, 24], [-10, 24], [-10, 0], [-24, 0]] as const).forEach(([dx, dy]) => c.lineTo(x + dx, 32 + dy));
      c.fill();
    });
  });

// ── The man engine ──────────────────────────────────────────────────────────

/** How far the rods are behind the middle of the steps. */
const BEHIND = 0.82;

/** One rod with its steps, as they are when it is all the way down. */
const rodOf = (parent: T.Object3D, look: Look, plan: Plan, x: number, feet: readonly number[], arrows: T.Texture) => {
  const root = add(parent, new T.Group());
  const ground = plan.top(plan.rows - 1);
  const slope = (y: number): number => (-2 * (y - ground)) / 3;
  const wood = look.standard({ color: 0x9a6438, roughness: 0.8, map: look.steel.map, bumpMap: look.steel.map, bumpScale: 0.8 });
  const b = createBatch();
  const [low, high] = [Math.min(...feet) - 4, Math.max(...feet) + 3.4];
  const rod = (y: number): T.Vector3Tuple => [x, y, slope(y) - BEHIND];
  b.bar(wood, rod(low), rod(high), 0.2, 4);
  for (let y = low + 1; y < high; y += 3) b.bar(look.steel, rod(y), rod(y + 0.5), 0.27, 4);
  const plates = feet.map((y) => {
    const z = slope(y);
    b.box(wood, x - 0.95, x + 0.95, y - 0.14, y, z - HALF_DECK, z + HALF_DECK);
    b.box(look.hazard, x - 0.97, x + 0.97, y - 0.2, y + 0.012, z + HALF_DECK - 0.03, z + HALF_DECK + 0.05);
    [-0.8, 0.8].forEach((dx) => b.bar(look.steel, [x + dx, y - 0.1, z + 0.4], [x, y - 1.1, slope(y - 1.1) - BEHIND + 0.1], 0.045, 6));
    // Something to hold on to.
    b.bar(look.steel, [x - 0.5, y + 1.5, slope(y + 1.5) - BEHIND + 0.3], [x + 0.5, y + 1.5, slope(y + 1.5) - BEHIND + 0.3], 0.05, 8);
    b.box(look.dark, x - 0.62, x + 0.62, y - 0.72, y - 0.14, z + HALF_DECK - 0.1, z + HALF_DECK - 0.02);
    return new T.PlaneGeometry(1.12, 0.5).translate(x, y - 0.43, z + HALF_DECK);
  });
  b.build(root);
  const map = arrows.clone();
  const lit = look.standard({ color: 0x000000, emissiveMap: map, emissive: WAYS.Up, emissiveIntensity: 2 });
  add(root, new T.Mesh(mergeGeometries(plates), lit));
  return {
    /** `up`: how far, in tiles. `alarm`: about to move. */
    move: (up: number, way: keyof typeof WAYS, bright: number): void => {
      root.position.set(0, up, (-2 * up) / 3);
      map.repeat.y = way === "Up" ? 1 : -1;
      lit.emissive.setHex(WAYS[way]);
      lit.emissiveIntensity = bright;
    },
  };
};

/** What drives the rods, up under the roof: a housing with a beam that rocks on it, and a crank. */
const drive = (parent: T.Object3D, look: Look, plan: Plan) => {
  const ground = plan.top(plan.rows - 1);
  const root = add(parent, new T.Group(), 0, ground + 28.2, -18.6);
  const green = look.standard({ color: 0x14523e, roughness: 0.35, metalness: 0.3 });
  const gold = look.metal(0xf0b848, 0.25, 0.95);
  solid(root, new T.BoxGeometry(5.6, 2.7, 2.2), green, 0, 0, -0.3);
  [-1.2, 1.2].forEach((y) => solid(root, new T.BoxGeometry(5.8, 0.22, 2.4), gold, 0, y, -0.3));
  const beam = add(root, new T.Group(), 0, 0, 0.95);
  solid(beam, new T.BoxGeometry(4.8, 0.42, 0.24), look.steel);
  [-2.1, 0, 2.1].forEach((x) => solid(beam, new T.CylinderGeometry(0.3, 0.3, 0.4, 18).rotateX(Math.PI / 2), gold, x));
  return (raised: number): void => void (beam.rotation.z = mix(0.22, -0.22, raised));
};

export const createEngine = ({ parent, look, plan }: Context, s: Scene): Prop => {
  if (s.engine.kind === "None") return NONE;
  const { x, bottom, top, wide, stroke } = s.engine;
  const arrows = arrowMap();
  const feet = [...Array((bottom - top) / stroke).keys()].map((k) => worldY(bottom - k * stroke));
  const middle = (left: number): number => worldX(left + wide / 2);
  const rods = [rodOf(parent, look, plan, middle(x), feet, arrows), rodOf(parent, look, plan, middle(x + wide), feet, arrows)] as const;
  const rock = drive(parent, look, plan);
  return {
    update: ({ engine }, time) => {
      if (engine.kind === "None") return;
      const [up, going] = [engine.raised / 8, engine.raised > 0 && engine.raised < engine.stroke];
      const bright = going ? 2.6 : 1.5 + Math.sin(time * 9) * 0.8;
      rods[0].move(up, engine.left, bright);
      rods[1].move(engine.stroke / 8 - up, engine.left === "Up" ? "Down" : "Up", bright);
      rock(engine.raised / engine.stroke);
    },
  };
};

// ── Steam hammers ───────────────────────────────────────────────────────────

/** How far the head is above the floor, more exactly than the rules need it (tiles). */
const liftOf = ({ lift, blow }: Hammer): number => (blow.kind === "Rise" ? (blow.done * 20) / 8 : lift / 8);

/** How dangerous it is under a hammer right now, from 0 to 1. */
const dangerOf = ({ blow }: Hammer, time: number): number => {
  switch (blow.kind) {
    case "Up": return 0;
    case "Rise": return 0.5 * (1 - clamp(blow.done * 2, 0, 1));
    case "Warn": return mix(0.35, 0.8, blow.done) * (0.7 + 0.3 * Math.sin(time * 26));
    case "Fall":
    case "Down": return 1;
    default: return assertNever(blow.kind);
  }
};

/** How long ago it struck: 0 right then, 1 once the head is back up. */
const sinceBlow = ({ blow }: Hammer): number => (blow.kind === "Down" ? blow.done * 0.27 : blow.kind === "Rise" ? 0.27 + blow.done * 0.73 : 1);

/** The arch of cast iron that carries the cylinder, behind whoever walks through. */
const legs = (tall: number): T.BufferGeometry => {
  const shape = new T.Shape();
  shape.moveTo(-1.75, 0);
  shape.lineTo(-1.15, 0);
  shape.quadraticCurveTo(-1.05, tall * 0.8, -0.62, tall);
  shape.lineTo(0.62, tall);
  shape.quadraticCurveTo(1.05, tall * 0.8, 1.15, 0);
  shape.lineTo(1.75, 0);
  shape.quadraticCurveTo(1.6, tall * 0.95, 0.95, tall + 0.6);
  shape.lineTo(-0.95, tall + 0.6);
  shape.quadraticCurveTo(-1.6, tall * 0.95, -1.75, 0);
  return new T.ExtrudeGeometry(shape, { depth: 0.42, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05, bevelSegments: 2, curveSegments: 14 });
};

const dialMap = () =>
  paint(128, 128, (c) => {
    c.fillStyle = "#f4ecd8";
    c.beginPath();
    c.arc(64, 64, 62, 0, 7);
    c.fill();
    c.strokeStyle = "#222";
    c.lineWidth = 3;
    [...Array(11).keys()].forEach((i) => {
      const a = 2.4 + i * 0.44;
      c.beginPath();
      c.moveTo(64 + Math.cos(a) * 44, 64 + Math.sin(a) * 44);
      c.lineTo(64 + Math.cos(a) * 54, 64 + Math.sin(a) * 54);
      c.stroke();
    });
  });

const PUFFS = 7;
/** Rows of the map that a cylinder takes up. */
const CYLINDER = 3;

export const createHammers = ({ parent, look, plan }: Context, s: Scene): Prop => {
  if (s.hammers.length === 0) return NONE;
  const [iron, green, gold] = [look.standard({ color: 0x24423f, roughness: 0.5, metalness: 0.35 }), look.standard({ color: 0x1a644c, roughness: 0.35, metalness: 0.3 }), look.metal(0xf0b848, 0.25, 0.95)];
  const face = look.standard({ map: dialMap(), roughness: 0.4 });
  const arch = legs(2.35);
  const machines = s.hammers.map((h) => {
    const row = h.y / 8;
    const root = add(parent, new T.Group(), worldX(h.x) + 1, plan.top(row), plan.z(row));
    const b = createBatch();
    b.add(iron, arch, 0, 0, -1.25);
    b.add(green, new T.CylinderGeometry(0.92, 0.92, CYLINDER, 26), 0, 2 + CYLINDER / 2, -0.15);
    [2.1, 2 + CYLINDER - 0.1].forEach((y) => b.add(gold, new T.CylinderGeometry(1, 1, 0.2, 26), 0, y, -0.15));
    b.bar(look.steel, [0.5, 2 + CYLINDER, -0.4], [0.5, 2 + CYLINDER + 1.1, -0.9], 0.13, 8);
    b.add(gold, new T.TorusGeometry(0.3, 0.05, 8, 24), 0, 3.9, 0.8);
    b.add(look.steel, new T.BoxGeometry(2.1, 0.1, 1.5), 0, -0.02, 0);
    b.build(root);
    solid(root, new T.CircleGeometry(0.29, 24), face, 0, 3.9, 0.81);
    const needle = add(root, new T.Mesh(new T.BoxGeometry(0.03, 0.24, 0.01).translate(0, 0.1, 0), look.light(0xc02818, 0.6)), 0, 3.9, 0.83);

    const head = add(root, new T.Group());
    const h1 = createBatch();
    h1.bar(look.steel, [0, 1.1, -0.1], [0, 4, -0.1], 0.17, 14);
    h1.box(look.steel, -0.92, 0.92, 0.28, 1.25, -0.72, 0.6);
    h1.box(look.hazard, -0.96, 0.96, 0, 0.3, -0.76, 0.64, 0.8);
    h1.build(head);

    // Where it lands.
    const danger = new T.MeshBasicMaterial({ color: new T.Color(0xff2a10).multiplyScalar(1.6), transparent: true, depthWrite: false });
    const patch = add(root, new T.Mesh(new T.PlaneGeometry(2, 2 * HALF_DECK).rotateX(-Math.PI / 2), danger), 0, 0.05, 0);
    patch.renderOrder = 1;
    const steam = [...Array(PUFFS).keys()].map((i) => {
      const cloud = new T.SpriteMaterial({ map: look.glow, color: 0xdfe6f0, transparent: true, depthWrite: false, fog: false });
      return { i, cloud, sprite: add(root, new T.Sprite(cloud)) };
    });
    return { head, danger, needle, steam };
  });
  return {
    update: (now, time) =>
      machines.forEach(({ head, danger, needle, steam }, k) => {
        const h = now.hammers[k];
        if (!h) return;
        head.position.y = liftOf(h);
        danger.opacity = 0.1 + dangerOf(h, time) * 0.6;
        const since = sinceBlow(h);
        needle.rotation.z = mix(2, -2, h.blow.kind === "Warn" ? h.blow.done : h.blow.kind === "Fall" ? 1 : 0.1);
        // Steam from under the head, and from the pipe on top as it goes back up.
        steam.forEach(({ i, cloud, sprite }) => {
          const above = i < 3;
          const t = above ? clamp(since * 1.3 - 0.3 - i * 0.08, 0, 1) : clamp(since * 1.8 - (i % 2) * 0.1, 0, 1);
          const side = i % 2 === 0 ? 1 : -1;
          sprite.visible = t > 0 && t < 1;
          if (above) sprite.position.set(0.5 + side * 0.2 * t, CYLINDER + 3.2 + t * 1.5, -1);
          else sprite.position.set(side * (0.9 + t * (0.7 + i * 0.12)), 0.25 + t * 0.5, 0.3 - (i % 3) * 0.4);
          sprite.scale.setScalar(0.5 + t * 1.5);
          cloud.opacity = 0.3 * (1 - t);
        });
      }),
  };
};

/** The player on a moving step: the steps move in parts of a pixel, and the rules in whole ones. */
export const swayOf = ({ player }: Scene): number => -player.sway / 8;
