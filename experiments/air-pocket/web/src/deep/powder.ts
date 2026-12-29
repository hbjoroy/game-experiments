// Powder barrels on a cord, the box that lights it, and the blocks of ice they are there for.
import * as T from "three";
import type { Scene } from "../types";
import { runs, type Plan } from "./cave";
import { add, ease, loose, mix, noise3, solid } from "./kit";
import type { Look } from "./look";
import { dangerZone, spot, type Context, type Prop } from "./props";

const barrel = (look: Look): T.Group => {
  const g = new T.Group();
  const wood = look.standard({ color: 0xc06a30, roughness: 0.6, emissive: 0x401404, emissiveIntensity: 0.6 });
  const outline = ([[0, 0], [0.33, 0], [0.42, 0.25], [0.45, 0.48], [0.42, 0.72], [0.33, 0.96], [0, 0.96]] as const).map(([x, y]) => new T.Vector2(x, y));
  solid(g, new T.LatheGeometry(outline, 18), wood);
  ([[0.14, 0.385], [0.36, 0.445], [0.62, 0.445], [0.84, 0.385]] as const).forEach(([y, r]) => solid(g, new T.TorusGeometry(r, 0.028, 5, 20).rotateX(Math.PI / 2), look.dark, 0, y));
  solid(g, new T.PlaneGeometry(0.46, 0.46).rotateZ(0.1), look.blastSign, 0, 0.49, 0.47);
  solid(g, new T.CylinderGeometry(0.05, 0.06, 0.16, 8), look.steel, 0, 1.02);
  return g;
};

/** From the top of one thing to the top of the next: in swags along the wall, and up to the next ring behind it. */
const leg = (from: T.Vector3, to: T.Vector3): T.CatmullRomCurve3 => {
  const [up, way] = [to.y > from.y + 0.5, Math.sign(to.x - from.x)];
  const until = up ? to.x - way * 1.1 : to.x - way * 0.8;
  const count = Math.max(0, Math.round(Math.abs(until - from.x) / 1.6));
  const swags = [...Array(count).keys()].map((i) => new T.Vector3(mix(from.x, until, (i + 1) / count), from.y - (i % 2 === 0 ? 0.42 : 0.12), from.z - 0.68));
  const climb = up ? [new T.Vector3(to.x - way * 0.75, to.y - 1.7, to.z - 0.85), new T.Vector3(to.x - way * 0.45, to.y - 0.5, to.z - 0.6)] : [];
  return new T.CatmullRomCurve3([from, ...swags, ...climb, to], false, "centripetal");
};
const SEGMENTS = 70;
const SIDES = 5;

export const createPowder = ({ parent, look, plan, sparks }: Context, s: Scene): Prop => {
  if (s.powder.kind === "None") return { update: () => undefined };
  const { plunger, kegs } = s.powder;

  const box = add(parent, new T.Group());
  box.position.copy(spot(plan, plunger)).add(new T.Vector3(0, 0, -0.2));
  solid(box, new T.BoxGeometry(0.8, 0.62, 0.55), look.standard({ color: 0xc8281c, roughness: 0.5, emissive: 0x501008, emissiveIntensity: 0.8 }), 0, 0.31);
  solid(box, new T.PlaneGeometry(0.42, 0.42), look.blastSign, 0, 0.31, 0.28);
  const handle = add(box, new T.Group(), 0, 0.9);
  solid(handle, new T.CylinderGeometry(0.05, 0.05, 0.6, 10), look.steel);
  solid(handle, new T.CylinderGeometry(0.07, 0.07, 0.72, 12).rotateZ(Math.PI / 2), look.hazard, 0, 0.3);

  // Once round and further: the strip has room for the cord to go on past its end.
  const places = kegs.reduce<readonly T.Vector3[]>((found, keg) => {
    const at = spot(plan, keg).add(new T.Vector3(0, 0, -0.1));
    const last = found.at(-1)?.x ?? box.position.x;
    return [...found, at.setX(at.x + (at.x < last ? plan.cols : 0))];
  }, []);
  const barrels = places.map((at) => {
    const g = add(parent, barrel(look));
    g.position.copy(at);
    return g;
  });
  const tops = [box.position.clone().add(new T.Vector3(0, 0.5, -0.2)), ...places.map((at) => at.clone().add(new T.Vector3(0, 1.1, 0)))];
  const rope = look.standard({ color: 0xd8c08a, roughness: 0.9, emissive: 0x5a3a10, emissiveIntensity: 0.5 });
  const legs = tops.slice(1).flatMap((to, i) => {
    const from = tops[i];
    if (!from) return [];
    const curve = leg(from, to);
    const middle = (from.x + to.x) / 2;
    const cord = solid(parent, new T.TubeGeometry(curve, SEGMENTS, 0.045, SIDES).translate(-middle, 0, 0), rope, middle);
    return [{ curve, cord }];
  });
  const flame = add(parent, new T.Sprite(look.halo(0xffc060, 2.4)));
  const zone = dangerZone(parent, look);

  return {
    update: ({ powder }, time, dt) => {
      const cord = powder.kind === "None" ? ({ kind: "Burnt" } as const) : powder.cord;
      const gone = cord.kind === "Whole" ? 0 : cord.kind === "Burnt" ? kegs.length : cord.gone;
      const along = cord.kind === "Burning" ? cord.spark : 0;
      handle.position.y = ease(handle.position.y, cord.kind === "Whole" ? 0.9 : 0.55, 18, dt);
      barrels.forEach((g, i) => (g.visible = i >= gone));
      // What the spark has passed is ash.
      legs.forEach(({ cord: { geometry } }, i) => geometry.setDrawRange(i === gone ? Math.floor(along * SEGMENTS) * SIDES * 6 : 0, i < gone ? 0 : Infinity));
      const burning = cord.kind === "Burning" ? legs[gone] : undefined;
      flame.visible = zone.root.visible = burning !== undefined;
      if (!burning) return;
      const at = burning.curve.getPointAt(along);
      flame.position.copy(at);
      flame.scale.setScalar(1.7 + Math.sin(time * 34) * 0.35);
      sparks.burst(at, { count: 2, speed: 3.4, color: 0xffd890, life: 0.3, spread: 0.04 });
      // Where not to be.
      zone.root.position.copy(places[gone] ?? at);
      zone.pulse(0.5 + 0.5 * Math.sin(time * mix(9, 34, along)));
      const [next, place] = [barrels[gone], places[gone]];
      if (next && place) next.position.x = place.x + Math.sin(time * 70) * 0.08 * Math.max(0, along - 0.6);
    },
  };
};

// ── Ice ─────────────────────────────────────────────────────────────────────

const ICE = 19;
const block = (seed: number): T.BufferGeometry => {
  const g = loose(new T.BoxGeometry(1.06, 1.1, 1.1, 2, 2, 2));
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
    const bump = (k: number): number => (noise3(x * 3 + seed, y * 3 + k, z * 3) - 0.5) * 0.2;
    p.setXYZ(i, x + bump(1), y + bump(5), z + bump(9));
  }
  g.computeVertexNormals();
  return g;
};

export const createIce = ({ parent, look, plan, sparks }: Context): Prop => {
  const clear = look.standard({ color: 0xa8ecff, roughness: 0.06, metalness: 0, transparent: true, opacity: 0.42, emissive: 0x1a7a98, emissiveIntensity: 0.5, flatShading: true, depthWrite: false });
  const frost = look.standard({ color: 0xb8dce6, roughness: 0.8, emissive: 0x3a88a0, emissiveIntensity: 0.12 });
  const blocks = tilesOf(plan, ICE).map(({ row, col }) => {
    const root = add(parent, new T.Group(), plan.left(col) + 0.5, plan.top(row + 1), plan.z(row));
    solid(root, block(col), clear, 0, 0.55).castShadow = false;
    solid(root, new T.IcosahedronGeometry(0.6, 2).scale(0.92, 0.22, 0.92), frost, 0, 1.08);
    [-0.5, 0.5].forEach((x) => solid(root, new T.IcosahedronGeometry(0.24, 1).scale(1.2, 0.5, 1.6), frost, x, 0.05, 0.35));
    return { root, index: row * plan.cols + col };
  });
  let before: readonly number[] = plan.tiles;
  return {
    update: ({ tiles }) => {
      blocks.forEach(({ root, index }) => {
        root.visible = tiles[index] === ICE;
        if (root.visible || before[index] !== ICE) return;
        const at = root.position.clone().add(new T.Vector3(0, 0.6, 0));
        sparks.burst(at, { count: 30, speed: 6, color: 0x9fe8ff, heat: 0.9, size: 1.5, life: 1.1, kind: "Chunk", spread: 0.4 });
        sparks.burst(at, { count: 16, speed: 7, color: 0xd8f8ff, heat: 2, life: 0.5 });
      });
      before = tiles;
    },
  };
};

const tilesOf = (plan: Plan, wanted: number): readonly { readonly row: number; readonly col: number }[] =>
  runs(plan, (code) => code === wanted).flatMap(({ row, from, to }) => [...Array(to - from).keys()].map((i) => ({ row, col: from + i })));
