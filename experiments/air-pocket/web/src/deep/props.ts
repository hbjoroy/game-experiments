// Everything in a cavern that changes while you play: crystals, levers, gates, rubble, dynamite,
// crumbling planks, the lift, and the player's shadow.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Point, Scene } from "../types";
import { dynamite } from "./actors";
import { HALF_DECK, runs, type Plan } from "./cave";
import { createEngine, createHammers, swayOf } from "./engine";
import { createCrane, createHorns } from "./foundry";
import { createIce, createPowder } from "./powder";
import { ROWS, add, clamp, ease, mix, noise3, random, solid, worldX, worldY, worldZ } from "./kit";
import { COLOR, type Look } from "./look";
import type { Sparks } from "./sparks";

export type Prop = { readonly update: (s: Scene, time: number, dt: number) => void };
export type Context = { readonly parent: T.Object3D; readonly look: Look; readonly plan: Plan; readonly sparks: Sparks };

/** Middle of the bottom of a tile. */
export const spot = (plan: Plan, { x, y }: Point): T.Vector3 => new T.Vector3(worldX(x) + 0.5, worldY(y + 8), plan.z(Math.floor(y / 8)));

// ── Crystals ────────────────────────────────────────────────────────────────

/** The four colours of the pixel crystals, deeper because light is added to them here. */
const CRYSTALS = [0x22e6ff, 0xff3df2, 0xffd21f, 0x2dff6a] as const;

const shard = (h: number, r: number): T.BufferGeometry =>
  mergeGeometries([new T.ConeGeometry(r, h * 0.62, 6, 1, true).translate(0, h * 0.31, 0), new T.ConeGeometry(r, h * 0.38, 6, 1, true).rotateX(Math.PI).translate(0, -h * 0.19, 0)]);

const crystals = ({ parent, look, plan }: Context, s: Scene): Prop => {
  const items = s.items.map((item, i) => {
    const root = add(parent, new T.Group());
    root.position.copy(spot(plan, item)).add(new T.Vector3(0, 0.55, 0));
    const glass = new T.MeshPhysicalMaterial({ roughness: 0.12, metalness: 0, clearcoat: 1, flatShading: true, emissiveIntensity: 0.5 });
    const cluster = add(root, new T.Group());
    ([[0.9, 0.2, 0, 0, 0], [0.55, 0.12, 0.17, -0.1, -0.45], [0.48, 0.11, -0.18, -0.12, 0.5]] as const).forEach(([h, r, x, y, tilt]) => (solid(cluster, shard(h, r), glass, x, y).rotation.z = tilt));
    const halo = look.halo(0xffffff, 0.5);
    add(root, new T.Sprite(halo)).scale.setScalar(2.3);
    return { key: `${item.x},${item.y}`, root, cluster, glass, halo, i };
  });
  const [a, b] = [new T.Color(), new T.Color()];
  return {
    update: (now, time) => {
      const left = new Set(now.items.map(({ x, y }) => `${x},${y}`));
      items.forEach(({ key, root, cluster, glass, halo, i }) => {
        root.visible = left.has(key);
        cluster.rotation.y = time * 1.5 + i;
        cluster.position.y = Math.sin(time * 2.2 + i * 1.7) * 0.07;
        // The pixel crystals cycle through four colours; these melt from one to the next.
        const phase = time * 0.9 + i;
        const step = Math.floor(phase);
        a.setHex(CRYSTALS[step % 4] ?? 0xffffff).lerp(b.setHex(CRYSTALS[(step + 1) % 4] ?? 0xffffff), clamp((phase - step) * 3 - 1, 0, 1));
        glass.color.copy(a);
        glass.emissive.copy(a);
        halo.color.copy(a).multiplyScalar(0.26 + Math.sin(time * 3 + i) * 0.06);
      });
    },
  };
};

// ── Levers and gates ────────────────────────────────────────────────────────

const levers = ({ parent, look, plan }: Context, s: Scene): Prop => {
  const lamp = look.light(COLOR.shut, 1.7);
  const handles = s.levers.map((lever) => {
    const root = add(parent, new T.Group());
    root.position.copy(spot(plan, lever)).add(new T.Vector3(0, 0, -0.32));
    solid(root, new T.BoxGeometry(0.72, 0.3, 0.5), look.plate, 0, 0.15);
    solid(root, new T.BoxGeometry(0.76, 0.08, 0.54), look.hazard, 0, 0.3);
    const post = solid(root, new T.BoxGeometry(0.5, 0.5, 0.12), look.dark, 0, 1.25, -0.2);
    solid(post, new T.CircleGeometry(0.17, 20), lamp, 0, 0, 0.065);
    solid(root, new T.BoxGeometry(0.12, 1.1, 0.1), look.dark, 0, 0.75, -0.2);
    const pivot = add(root, new T.Group(), 0, 0.3, 0.05);
    solid(pivot, new T.CylinderGeometry(0.05, 0.05, 0.85, 10).translate(0, 0.42, 0), look.steel);
    solid(pivot, new T.SphereGeometry(0.14, 16, 12), look.standard({ color: 0xe8281c, roughness: 0.3, emissive: 0xe8281c, emissiveIntensity: 0.4 }), 0, 0.88);
    return pivot;
  });
  return {
    update: (now, time, dt) => {
      const open = now.latch.kind === "Open";
      const hurry = now.latch.kind === "Open" && now.latch.left < 0.34 && Math.floor(time * 8) % 2 === 0;
      lamp.emissive.setHex(open && !hurry ? COLOR.open : COLOR.shut);
      handles.forEach((pivot) => (pivot.rotation.z = ease(pivot.rotation.z, open ? -0.75 : 0.75, 12, dt)));
    },
  };
};

const isGate = (code: number): boolean => code === 7 || code === 16;

/** A heavy door that slides up into the bulkhead. The bar of lights in front counts the time down. */
const gates = ({ parent, look, plan, sparks }: Context): Prop => {
  const doors = runs(plan, isGate)
    .filter(({ row, from }) => !isGate(plan.at(from, row - 1)))
    .map(({ row, from }) => {
      const rows = [...Array(16).keys()].filter((r) => r >= row && isGate(plan.at(from, r))).length;
      const [x, top, front, back] = [plan.left(from) + 0.5, plan.top(row), plan.front(row), plan.back + 1];
      const door = add(parent, new T.Group(), x, top - rows, 0);
      solid(door, new T.BoxGeometry(0.42, rows, front - back - 0.35), look.plate, 0, rows / 2, (front + back) / 2 - 0.1);
      solid(door, new T.BoxGeometry(0.56, rows, 0.2), look.hazard, 0, rows / 2, front - 0.2);
      solid(door, new T.BoxGeometry(0.66, 0.16, front - back - 0.2), look.steel, 0, 0.08, (front + back) / 2);
      const lights = [...Array(6).keys()].map((i) => {
        const light = look.light(COLOR.shut, 1.7);
        solid(parent, new T.BoxGeometry(0.62, 0.12, 0.08), light, x, top + 0.24 + i * 0.2, front + 0.05);
        return light;
      });
      return { door, lights, rows, low: top - rows, x, front };
    });
  let was: Scene["latch"]["kind"] = "Shut";
  return {
    update: (now, time, dt) => {
      const open = now.latch.kind === "Open";
      const left = now.latch.kind === "Open" ? now.latch.left : 0;
      doors.forEach(({ door, lights, rows, low, x, front }) => {
        // Up with a hiss, down with a slam.
        door.position.y = ease(door.position.y, open ? low + rows * 0.93 : low, open ? 9 : 16, dt);
        lights.forEach((light, i) => {
          const lit = open && left * lights.length > i;
          const blink = left < 0.34 && Math.floor(time * 8) % 2 === 0;
          light.emissive.setHex(lit ? (left < 0.34 ? 0xffb030 : COLOR.open) : COLOR.shut);
          light.emissiveIntensity = lit ? (blink ? 0.5 : 2) : open ? 0.15 : 1.6;
        });
        if (was === "Open" && !open) sparks.burst({ x, y: low + 0.1, z: front - 0.4 }, { count: 14, speed: 4, color: 0xffb060, life: 0.4 });
      });
      was = now.latch.kind;
    },
  };
};

// ── Rubble and dynamite ─────────────────────────────────────────────────────

const rubble = ({ parent, look, plan }: Context): Prop => {
  const tiles = runs(plan, (code) => code === 6).flatMap(({ row, from, to }) => [...Array(to - from).keys()].map((i) => ({ row, col: from + i })));
  const stone = look.standard({ color: 0xa87058, roughness: 0.95, flatShading: true });
  const hot = look.light(COLOR.ember, 2.2);
  const piles = tiles.map(({ row, col }) => {
    const r = random(row * 97 + col);
    const root = add(parent, new T.Group(), plan.left(col) + 0.5, plan.top(row) - 0.5, 0);
    const [front, back] = [plan.front(row) - 0.15, plan.z(row) - 1.2];
    [...Array(9).keys()].forEach((i) => {
      const size = 0.4 + r() * 0.28;
      const rock = solid(root, new T.IcosahedronGeometry(size, 0), stone, (r() - 0.5) * 0.45, (r() - 0.5) * 0.5, mix(front - 0.3, back, i / 8));
      rock.rotation.set(r() * 6, r() * 6, r() * 6);
    });
    solid(root, new T.IcosahedronGeometry(0.42, 0), hot, 0, -0.1, front - 0.75);
    return { root, index: row * plan.cols + col };
  });
  // A sign on the rock above says what gets rid of it.
  runs(plan, (code, col, row) => code === 6 && plan.at(col, row - 1) === 2).forEach(({ row, from, to }) => {
    const sign = add(parent, new T.Group(), (plan.left(from) + plan.left(to)) / 2, plan.top(row - 1) - 0.5, plan.front(row - 1) + 0.16);
    solid(sign, new T.BoxGeometry(0.92, 0.92, 0.12), look.dark, 0, 0, -0.07);
    solid(sign, new T.PlaneGeometry(0.86, 0.86), look.blastSign);
  });
  return {
    update: (now, time) => {
      // The cracks glow brighter once there is something to blast them with.
      const armed = now.charges.some((c) => c.kind !== "Stowed");
      hot.emissiveIntensity = armed ? 2.6 + Math.sin(time * 6) * 1.6 : 1.1;
      piles.forEach(({ root, index }) => (root.visible = now.tiles[index] === 6));
    },
  };
};

/** What a blast will reach: four tiles to each side. */
export const dangerZone = (parent: T.Object3D, look: Look) => {
  const root = add(parent, new T.Group());
  const reach = look.light(0xff3018, 2.5);
  reach.transparent = true;
  [-1, 1].forEach((side) => solid(root, new T.BoxGeometry(0.07, 0.05, HALF_DECK * 2), reach, side * 3.75, 0.04));
  // Everything within is in danger.
  const danger = new T.MeshBasicMaterial({ color: 0xff2a10, transparent: true, depthWrite: false });
  add(root, new T.Mesh(new T.PlaneGeometry(7.5, HALF_DECK * 2, 8, 1).rotateX(-Math.PI / 2), danger), 0, 0.06);
  return {
    root,
    /** Between 0 and 1. */
    pulse: (v: number): void => {
      reach.opacity = 0.25 + v * 0.75;
      danger.opacity = 0.12 + v * 0.22;
    },
  };
};

const charges = ({ parent, look, plan, sparks }: Context, s: Scene): Prop => {
  const sticks = s.charges.map(() => {
    const root = add(parent, new T.Group());
    const bundle = add(root, dynamite(look), 0, 0.72);
    const crate = solid(root, new T.BoxGeometry(0.96, 0.46, 0.7), look.wood, 0, 0.23);
    solid(crate, new T.PlaneGeometry(0.9, 0.4), look.tnt, 0, 0, 0.356);
    const halo = add(root, new T.Sprite(look.halo(0xff5a30, 0.4)), 0, 0.5, 0.2);
    halo.scale.setScalar(2.2);
    return { root, bundle, crate, halo, zone: dangerZone(root, look) };
  });
  return {
    update: (now, time) =>
      sticks.forEach(({ root, bundle, crate, halo, zone }, i) => {
        const charge = now.charges[i];
        root.visible = charge !== undefined && charge.kind !== "Carried";
        if (charge === undefined || charge.kind === "Carried") return;
        root.position.copy(spot(plan, charge));
        const lit = charge.kind === "Lit";
        crate.visible = !lit;
        zone.root.visible = lit;
        bundle.position.y = lit ? 0.12 : 0.72 + Math.sin(time * 2.6) * 0.05;
        bundle.rotation.y = lit ? 0.5 : time * 0.8;
        halo.scale.setScalar(lit ? 2.4 + Math.sin(time * 30) * 0.4 : 2.2);
        if (!lit) return;
        const pulse = 0.5 + 0.5 * Math.sin(time * mix(34, 9, charge.fuse));
        zone.pulse(pulse);
        bundle.scale.setScalar(0.82 + pulse * 0.07);
        sparks.burst(root.position.clone().add(new T.Vector3(0.12, 0.55, 0.15)), { count: 2, speed: 3.2, color: 0xffd890, life: 0.25, spread: 0.03 });
      }),
  };
};

// ── Crumbling catwalks ──────────────────────────────────────────────────────

const isCrumble = (code: number): boolean => code >= 8 && code <= 15;

const crumbling = ({ parent, look, plan, sparks }: Context): Prop => {
  const planks = runs(plan, isCrumble).flatMap(({ row, from, to }) =>
    [...Array(to - from).keys()].map((i) => {
      const col = from + i;
      const r = random(row * 53 + col * 7);
      const root = add(parent, new T.Group(), plan.left(col) + 0.5, plan.top(row), plan.z(row));
      const boards = [-0.48, 0, 0.48].map((z) => {
        const board = solid(root, new T.BoxGeometry(0.97, 0.13, 0.43), look.wood, 0, -0.065, z);
        return { board, tilt: (r() - 0.5) * 0.5, sink: 0.4 + r() * 0.6 };
      });
      return { root, boards, index: row * plan.cols + col, phase: r() * 9 };
    }),
  );
  let before: readonly number[] = plan.tiles;
  return {
    update: (now, time) => {
      planks.forEach(({ root, boards, index, phase }) => {
        const code = now.tiles[index] ?? 0;
        const whole = isCrumble(code);
        if (!whole && isCrumble(before[index] ?? 0))
          sparks.burst(root.position, { count: 9, speed: 2.4, color: 0x9a5a34, heat: 0.7, size: 1.1, life: 0.8, kind: "Chunk", spread: 0.4 });
        root.visible = whole;
        const wear = whole ? (code - 8) / 8 : 0;
        root.position.x = plan.left(index % plan.cols) + 0.5 + (wear > 0 ? Math.sin(time * 60 + phase) * 0.02 : 0);
        boards.forEach(({ board, tilt, sink }) => {
          board.position.y = -0.065 - wear * sink * 0.5;
          board.rotation.set(tilt * wear * 0.6, 0, tilt * wear);
        });
      });
      before = now.tiles;
    },
  };
};

// ── Lift ────────────────────────────────────────────────────────────────────

/** How far the lift has risen with the miner in it, once the cavern is clear. */
export type Lift = Prop & { readonly rise: () => number };

const lift = ({ parent, look, plan }: Context, s: Scene, leaving: () => boolean): Lift => {
  const root = add(parent, new T.Group(), worldX(s.exit.x) + 1, worldY(s.exit.y + 16), plan.z(Math.floor(s.exit.y / 8)));
  const light = look.light(COLOR.shut, 1.7);
  const cage = add(root, new T.Group());
  solid(cage, new T.BoxGeometry(2, 0.1, 1.5), look.hazard, 0, 0.05);
  solid(cage, new T.BoxGeometry(2.1, 0.2, 1.6), look.plate, 0, 2.02);
  solid(cage, new T.BoxGeometry(1.9, 1.9, 0.06), look.grate, 0, 1, -0.72);
  ([[-0.96, 0.7], [0.96, 0.7], [-0.96, -0.7], [0.96, -0.7]] as const).forEach(([x, z]) => solid(cage, new T.BoxGeometry(0.1, 1.95, 0.1), look.painted, x, 1, z));
  solid(cage, new T.BoxGeometry(1.4, 0.07, 0.07), light, 0, 1.96, 0.8);
  [-0.96, 0.96].forEach((x) => solid(cage, new T.BoxGeometry(0.06, 1.7, 0.05), light, x, 1, 0.77));
  // Up into the rock, or no further than the roof of a hall.
  const rope = plan.rows > ROWS ? 6.6 : 12;
  [-0.4, 0.4].forEach((x) => solid(cage, new T.CylinderGeometry(0.03, 0.03, rope, 6).translate(0, 2 + rope / 2, 0), look.dark, x, 0));
  // Folding doors in front.
  const doors = [-1, 1].map((side) => {
    const door = add(cage, new T.Group(), side * 0.93, 0, 0.72);
    [0, 1, 2, 3].forEach((i) => solid(door, new T.BoxGeometry(0.045, 1.8, 0.045), look.steel, -side * (0.1 + i * 0.24), 1));
    [0.5, 1, 1.5].forEach((y) => solid(door, new T.BoxGeometry(0.86, 0.035, 0.035), look.steel, -side * 0.45, y));
    return door;
  });
  const shine = look.standard({ color: 0, emissive: COLOR.open, emissiveIntensity: 0.55, transparent: true, opacity: 0.25, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending });
  const shaft = add(cage, new T.Mesh(new T.CylinderGeometry(0.85, 1.15, 2, 20, 1, true), shine), 0, 1);
  const lamp = add(cage, new T.PointLight(COLOR.open, 0, 7, 1.6), 0, 1.5, 0.6);
  let rise = 0;
  return {
    rise: () => rise,
    update: (now, time, dt) => {
      const open = now.exit.lock === "Open";
      const going = leaving();
      rise = going ? rise + dt * (0.6 + rise * 1.1) : 0;
      cage.position.y = rise;
      doors.forEach((door) => (door.scale.x = ease(door.scale.x, open && !going ? 0.16 : 1, 7, dt)));
      light.emissive.setHex(open ? COLOR.open : COLOR.shut);
      light.emissiveIntensity = open ? 2.2 + Math.sin(time * 7) * 0.9 : 1.6;
      shaft.visible = open;
      shine.opacity = 0.2 + Math.sin(time * 5) * 0.08;
      lamp.intensity = ease(lamp.intensity, open ? 22 : 0, 4, dt);
    },
  };
};

// ── Shadow ──────────────────────────────────────────────────────────────────

/** A soft shadow straight below the player, whatever the lamps do: it shows where a jump comes down. */
const footprint = ({ parent, look }: Context): Prop => {
  const dark = new T.MeshBasicMaterial({ map: look.glow, color: 0x000000, transparent: true, depthWrite: false, opacity: 0.6 });
  const ring = new T.MeshBasicMaterial({ color: new T.Color(COLOR.lamp).multiplyScalar(1.2), transparent: true, depthWrite: false, opacity: 0 });
  const root = add(parent, new T.Group());
  add(root, new T.Mesh(new T.PlaneGeometry(1.7, 1.4).rotateX(-Math.PI / 2), dark));
  add(root, new T.Mesh(new T.RingGeometry(0.4, 0.47, 32).rotateX(-Math.PI / 2), ring), 0, 0.01);
  return {
    update: (now, _time, dt) => {
      const p = now.player;
      const height = (p.ground - p.y - 16) / 8;
      root.position.set(worldX(p.x) + 0.5, worldY(p.ground) + 0.03 + swayOf(now), worldZ(p.depth));
      root.scale.setScalar(1 - clamp(height, 0, 4) * 0.1);
      ring.opacity = ease(ring.opacity, p.pose === "Air" ? 0.5 : 0, 14, dt);
    },
  };
};

export const createProps = (context: Context, s: Scene, leaving: () => boolean): Lift => {
  const cage = lift(context, s, leaving);
  const all: readonly Prop[] = [crystals(context, s), levers(context, s), gates(context), rubble(context), charges(context, s), crumbling(context), createHorns(context), createCrane(context, s), createPowder(context, s), createIce(context), createEngine(context, s), createHammers(context, s), footprint(context), cage];
  return { rise: cage.rise, update: (now, time, dt) => all.forEach((p) => p.update(now, time, dt)) };
};

/** Where a crystal at `p` was, for the burst when it is taken. */
export const itemSpot = (plan: Plan, p: Point): T.Vector3 => spot(plan, p).add(new T.Vector3(0, 0.55, 0));
export const jitter = (time: number, k: number): number => noise3(time * 23, k * 9.1, 0.5) * 2 - 1;
