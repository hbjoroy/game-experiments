// The machines of the brass foundry: horns that throw the player up, and the crane over the molten brass.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Breath, Scene } from "../types";
import { HALF_DECK, runs, type Plan } from "./cave";
import { ROWS, add, clamp, ease, mix, paint, random, smooth, solid, worldX, worldY } from "./kit";
import type { Look } from "./look";
import type { Context, Prop } from "./props";

const HORN = 17;
/** How high a horn throws: two terraces. */
const THROW = 6;

/** Polished brass, for the horns that work and the ones on the wall. Dark down the throat. */
export const brassOf = (look: Look): T.MeshStandardMaterial =>
  look.standard({ color: 0xffc04a, vertexColors: true, roughness: 0.3, metalness: 1, side: T.DoubleSide, emissive: 0x6a3a08, emissiveIntensity: 0.25 });

/** A bell like that of a tuba: its mouth, a unit wide, at the origin and opening upwards. */
export const bell = (deep: number): T.BufferGeometry =>
  shaded(new T.LatheGeometry([[0.1, 1], [0.12, 0.72], [0.16, 0.52], [0.23, 0.36], [0.35, 0.22], [0.52, 0.11], [0.74, 0.035], [0.94, 0], [0.98, 0.012]].map(([r = 0, y = 0]) => new T.Vector2(r, -y * deep)), 44));

/** Light at the rim of a bell, black in its throat: that is what makes it look hollow. */
const shaded = (g: T.BufferGeometry): T.BufferGeometry => {
  const p = g.getAttribute("position");
  const shade = Float32Array.from({ length: p.count * 3 }, (_, i) => {
    const k = Math.floor(i / 3);
    return mix(0.012, 1, smooth(0.14, 0.8, Math.hypot(p.getX(k), p.getZ(k))));
  });
  g.setAttribute("color", new T.BufferAttribute(shade, 3));
  return g;
};
/** All of one brightness, for parts that go with a bell. */
const bright = (g: T.BufferGeometry): T.BufferGeometry => {
  g.setAttribute("color", new T.BufferAttribute(new Float32Array(g.getAttribute("position").count * 3).fill(1), 3));
  return g;
};

/** Streaks of air, thinning out towards the top. */
const airMap = () =>
  paint(256, 128, (c) => {
    c.clearRect(0, 0, 256, 128);
    const r = random(29);
    for (let i = 0; i < 70; i++) {
      const [x, w, h] = [r() * 256, 1 + r() * 5, 30 + r() * 98];
      const g = c.createLinearGradient(0, 128, 0, 128 - h);
      g.addColorStop(0, `rgba(255,236,200,${0.5 + r() * 0.4})`);
      g.addColorStop(1, "rgba(255,236,200,0)");
      c.fillStyle = g;
      c.fillRect(x, 128 - h, w, h);
    }
  });

/** 0 at rest, rising while the horns draw breath, 1 and falling while they blow. */
const strength = (breath: Breath): number => {
  switch (breath.kind) {
    case "Rest": return 0;
    case "Swell": return smooth(0, 1, breath.done) * 0.55;
    case "Blow": return 1 - breath.done * 0.45;
  }
};

/** The valves and windings below the mouth, seen from the front. */
const windings = (): T.BufferGeometry =>
  bright(mergeGeometries([
    ...[0, 0.17].map((z) => new T.TorusGeometry(0.4, 0.085, 10, 36).translate(0.42, -0.74, z)),
    ...[0, 1, 2].map((i) => new T.CylinderGeometry(0.06, 0.06, 0.46, 12).translate(-0.28 - i * 0.17, -0.82, 0.05)),
    new T.CylinderGeometry(0.06, 0.06, 1.1, 10).rotateZ(Math.PI / 2).translate(0, -1.08, 0.05),
  ]));

export const createHorns = ({ parent, look, plan, sparks }: Context): Prop => {
  const brass = brassOf(look);
  const streaks = airMap();
  const horns = runs(plan, (code) => code === HORN).map(({ row, from, to }, i) => {
    const root = add(parent, new T.Group(), (plan.left(from) + plan.left(to)) / 2, plan.top(row) + 0.03, plan.z(row));
    const wide = (to - from) / 2;
    const mouth = solid(root, bell(row === ROWS - 1 ? 0.5 : 1.5), brass);
    mouth.scale.set(wide, 1, HALF_DECK);
    const rim = look.light(0xffa030, 1);
    solid(root, new T.TorusGeometry(0.97, 0.055, 10, 56).rotateX(Math.PI / 2).scale(wide, 1, HALF_DECK + 0.02), rim, 0, 0.02);
    // Bars across the mouth, to stand on.
    [-0.6, -0.3, 0, 0.3, 0.6].forEach((x) => solid(root, new T.BoxGeometry(0.05, 0.04, 2 * HALF_DECK * Math.sqrt(1 - x * x) - 0.06), look.dark, x * wide));
    solid(root, windings(), brass, 0, 0, row === ROWS - 1 ? 1.42 : HALF_DECK - 0.1);
    // The breath: a column of light as high as it throws, and rings going up in it.
    const wind = streaks.clone();
    const air = new T.MeshBasicMaterial({ color: 0xffd890, map: wind, transparent: true, opacity: 0, depthWrite: false, side: T.DoubleSide, blending: T.AdditiveBlending });
    const column = add(root, new T.Mesh(new T.CylinderGeometry(1.0, 0.72, THROW, 28, 1, true).translate(0, THROW / 2, 0), air));
    column.scale.set(wide, 1, HALF_DECK);
    const rings = [0, 1, 2, 3].map(() => {
      const fade = new T.MeshBasicMaterial({ color: new T.Color(0xffd890).multiplyScalar(1.4), transparent: true, depthWrite: false, blending: T.AdditiveBlending });
      return { fade, ring: add(root, new T.Mesh(new T.TorusGeometry(0.8, 0.045, 8, 40).rotateX(Math.PI / 2), fade)) };
    });
    const halo = look.halo(0xffb040, 0.4);
    add(root, new T.Sprite(halo), 0, 0.3, 0.2).scale.setScalar(2.6 * wide);
    return { root, mouth, rim, air, wind, column, rings, halo, wide, i };
  });
  let was: Breath["kind"] = "Rest";
  return {
    update: ({ breath }, time) => {
      const power = strength(breath);
      const blowing = breath.kind === "Blow";
      horns.forEach(({ root, mouth, rim, air, wind, column, rings, halo, wide, i }) => {
        // Drawing breath the bell shivers and glows; blowing it opens wide.
        const shiver = breath.kind === "Swell" ? Math.sin(time * 55 + i) * 0.018 * breath.done : 0;
        mouth.scale.set(wide * (1 + shiver), 1 + power * 0.12, HALF_DECK * (1 + shiver));
        rim.emissive.setHex(0xff8a20).lerp(WHITE_HOT, blowing ? 1 : power * 0.8);
        rim.emissiveIntensity = 0.35 + power * 2.6;
        halo.opacity = 0.15 + power * 0.85;
        column.visible = blowing;
        air.opacity = blowing ? 0.5 * (1 - breath.done) : 0;
        column.scale.y = blowing ? smooth(-0.15, 0.3, breath.done) : 1;
        wind.offset.x = time * 0.7;
        rings.forEach(({ ring, fade }, k) => {
          // Drawn in while it swells, blown out and up on the beat.
          const at = blowing ? breath.done * 1.5 - k * 0.17 : breath.kind === "Swell" ? 1 - ((breath.done * 2 + k / 4) % 1) : -1;
          ring.visible = at > 0 && at < 1;
          ring.position.y = blowing ? at * THROW : at * 1.3;
          const size = blowing ? mix(0.8, 1.15, at) : mix(0.35, 1, at);
          ring.scale.set(size * wide, 1, size * HALF_DECK);
          fade.opacity = blowing ? (1 - at) * 0.8 : (1 - at) * 0.3;
        });
        if (blowing && was !== "Blow") sparks.burst(root.position.clone().add(new T.Vector3(0, 0.2, 0)), { count: 9, speed: 6, color: 0xffd890, heat: 1.6, life: 0.5, spread: 0.6, weight: 0.5 });
      });
      was = breath.kind;
    },
  };
};
const WHITE_HOT = new T.Color(0xfff0c8);

// ── Crane ───────────────────────────────────────────────────────────────────

/** Height of the rail above the bucket. */
const RAIL = 3.9;

/** The gantry stands on the ground on both sides; the ladle hangs from a trolley on it. */
export const createCrane = ({ parent, look, plan, sparks }: Context, s: Scene): Prop => {
  if (s.crane.kind === "None") return { update: () => undefined };
  const { y, min, max } = s.crane;
  const [top, z] = [worldY(y), plan.z(y / 8)];
  const [x0, x1] = [worldX(min) - 1.75, worldX(max) + 4.75];
  const behind = z - HALF_DECK - 0.3;
  const iron = look.metal(0x6a6470, 0.5, 0.8);
  solid(parent, new T.BoxGeometry(x1 - x0 + 0.5, 0.34, 0.3), iron, (x0 + x1) / 2, top + RAIL, behind);
  solid(parent, new T.BoxGeometry(x1 - x0 + 0.5, 0.07, 0.5), look.dark, (x0 + x1) / 2, top + RAIL - 0.2, behind);
  [x0, x1].forEach((x) => {
    solid(parent, new T.BoxGeometry(0.28, top + RAIL + 0.6, 0.28), iron, x, (top + RAIL) / 2 - 0.3, behind);
    solid(parent, new T.BoxGeometry(0.34, 0.7, 0.34), look.hazard, x, top + 0.9, behind);
  });
  const trolley = add(parent, new T.Group(), 0, top + RAIL, behind);
  solid(trolley, new T.BoxGeometry(1.7, 0.42, 0.62), look.hazard, 0, -0.02, 0.2);
  solid(trolley, new T.BoxGeometry(0.3, 0.2, 1.3), look.dark, 0, -0.22, 0.75);
  const lamp = look.light(0xffa030, 1);
  solid(trolley, new T.SphereGeometry(0.11, 14, 10), lamp, 0.6, 0.28, 0.35);

  // Everything below the trolley hangs, so it swings from there.
  const hanging = add(trolley, new T.Group(), 0, -0.2, -behind + z);
  const floor = -RAIL + 0.2;
  [-1.2, 1.2].forEach((x) => {
    const cable = solid(hanging, new T.CylinderGeometry(0.028, 0.028, 1, 6), look.steel);
    const from = new T.Vector3(x * 0.12, 0, 0);
    const to = new T.Vector3(x, floor + 1.5, 0);
    cable.position.copy(from).lerp(to, 0.5);
    cable.scale.y = from.distanceTo(to);
    cable.rotation.z = Math.atan2(from.x - to.x, to.y - from.y) + Math.PI;
    solid(hanging, new T.BoxGeometry(0.1, 1.55, 0.14), look.steel, x * 1.16, floor + 0.75);
  });
  solid(hanging, new T.BoxGeometry(2.9, 0.1, 0.14), look.steel, 0, floor + 1.5);
  // The ladle: a trough with a grating to stand on, still hot from the last pour.
  const trough = new T.CylinderGeometry(1.5, 1.05, 0.85, 4, 1).rotateY(Math.PI / 4).scale(1.414 / 1.0 / 1.414, 1, 0.52);
  trough.computeVertexNormals();
  solid(hanging, new T.BoxGeometry(3, 0.06, HALF_DECK * 2), look.grate, 0, floor - 0.03);
  solid(hanging, new T.BoxGeometry(3, 0.24, 0.08), look.hazard, 0, floor - 0.12, HALF_DECK - 0.04);
  solid(hanging, new T.BoxGeometry(3, 0.24, 0.08), look.dark, 0, floor - 0.12, -HALF_DECK + 0.04);
  [-1.46, 1.46].forEach((x) => solid(hanging, new T.BoxGeometry(0.08, 0.24, HALF_DECK * 2), look.hazard, x, floor - 0.12));
  solid(hanging, trough, look.plate, 0, floor - 0.66).scale.set(1.3, 1, 1);
  solid(hanging, new T.BoxGeometry(2.3, 0.05, 0.05), look.warm, 0, floor - 0.42, 0.72);

  let lean = 0;
  return {
    update: ({ crane }, time, dt) => {
      if (crane.kind === "None") return;
      trolley.position.x = worldX(crane.x) + 1.5;
      // It lags behind a little when it sets off and swings past when it stops. Small: people stand on it.
      lean = ease(lean, clamp(-crane.dx * 0.012, -0.02, 0.02), 5, dt);
      hanging.rotation.z = lean;
      const moving = crane.dx !== 0;
      lamp.emissiveIntensity = moving ? (Math.floor(time * 5) % 2 === 0 ? 4 : 0.4) : 1;
      if (moving && Math.floor(time * 14) % 9 === 0)
        sparks.burst(trolley.position.clone().add(new T.Vector3(0, -0.15, 0.2)), { count: 1, speed: 2, color: 0xffc060, life: 0.4, spread: 0.2 });
    },
  };
};

/** Bells on a wall, facing out over the ravine, that join in on the long beat. `rows`: x, y, size. */
export const createHornWall = (parent: T.Object3D, look: Look, plan: Plan, places: readonly (readonly [number, number, number])[]) => {
  const brass = brassOf(look);
  brass.color.setHex(0xe0a040);
  const shape = mergeGeometries([bell(2.9), bright(new T.TorusGeometry(0.97, 0.045, 10, 48).rotateX(Math.PI / 2)), bright(new T.TorusGeometry(0.42, 0.09, 10, 36).translate(0.42, -2.1, 0)), ...[0, 1, 2].map((i) => bright(new T.CylinderGeometry(0.055, 0.055, 0.5, 10).translate(-0.24 - i * 0.16, -2.1, 0.1)))]);
  const bells = places.map(([x, y, size], i) => {
    const horn = solid(parent, shape, brass, x, y, plan.back + 3.1);
    horn.rotation.set(0.62, 0, (i % 2 === 0 ? 1 : -1) * 0.12);
    horn.scale.setScalar(size);
    return { horn, size };
  });
  return (breath: Breath): void => {
    const power = strength(breath);
    brass.emissiveIntensity = 0.1 + (breath.kind === "Blow" ? power * 0.5 : power * 0.15);
    bells.forEach(({ horn, size }) => horn.scale.setScalar(size * (1 + (breath.kind === "Blow" ? power * 0.12 : -power * 0.05))));
  };
};
