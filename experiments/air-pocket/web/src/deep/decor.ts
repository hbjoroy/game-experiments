// What a 3D cavern owes to the place its tune comes from. Everything is lit warmer and duller than the
// crystals, so that nobody tries to collect it.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { LAMPS } from "../decor";
import { assertNever, type Culture } from "../types";
import { BAYS, CHAMBER_ROWS, chamberOf, isRock, runs, type Plan } from "./cave";
import { createBatch, loose, mix, paint } from "./kit";
import type { Look } from "./look";

type Decor = { readonly update: (time: number) => void };
const STILL: Decor = { update: () => undefined };

const add = (parent: T.Object3D, shape: T.BufferGeometry, material: T.Material): void => {
  const mesh = new T.Mesh(shape, material);
  mesh.castShadow = mesh.receiveShadow = true;
  parent.add(mesh);
};

/** Where each lamp hangs from. */
const hooks = (plan: Plan): readonly T.Vector3[] => LAMPS.map(([x, row]) => new T.Vector3(x, plan.top(row) + 2.35, plan.z(row) - 0.98));

/** Plain work lamps on the rock. */
const workLamps = (parent: T.Object3D, look: Look, plan: Plan): Decor => {
  const b = createBatch();
  hooks(plan).forEach(({ x, y, z }) => {
    b.box(look.dark, x - 0.24, x + 0.24, y - 0.39, y - 0.29, z - 0.32, z + 0.05, 1);
    b.box(look.lamp, x - 0.17, x + 0.17, y - 0.47, y - 0.39, z - 0.19, z + 0.01, 1);
  });
  b.build(parent);
  return STILL;
};

// ── Lanterns ────────────────────────────────────────────────────────────────

/** Panes of coloured glass between strips of lead. */
const glassMap = () =>
  paint(192, 128, (c) => {
    c.fillStyle = "#ffb04a";
    c.fillRect(0, 0, 192, 128);
    for (let i = 0; i < 6; i++) {
      const x = i * 32 + 16;
      ([[64, 26, "#d8401c"], [64, 12, "#ffe2a0"], [14, 12, "#1f9c8c"], [114, 12, "#1f9c8c"]] as const).forEach(([y, r, color]) => {
        c.fillStyle = color;
        c.beginPath();
        c.moveTo(x, y - r);
        c.lineTo(x + r * 0.5, y);
        c.lineTo(x, y + r);
        c.lineTo(x - r * 0.5, y);
        c.fill();
        c.strokeStyle = "#2a1206";
        c.lineWidth = 2.5;
        c.stroke();
      });
      c.fillStyle = "#2a1206";
      c.fillRect(i * 32 - 2, 0, 4, 128);
    }
  });

/** Brass lanterns on chains, swaying a little in the draught. */
const lanterns = (parent: T.Object3D, look: Look, plan: Plan): Decor => {
  const at = (g: T.BufferGeometry, y: number): T.BufferGeometry => loose(g.translate(0, y, 0));
  // Built downwards from the hook, so that turning it swings the lantern.
  const brass = mergeGeometries([
    at(new T.CylinderGeometry(0.014, 0.014, 0.34, 5), -0.17),
    at(new T.TorusGeometry(0.055, 0.014, 6, 14), -0.36),
    at(new T.SphereGeometry(0.05, 10, 8), -0.44),
    at(new T.ConeGeometry(0.27, 0.26, 6), -0.58),
    at(new T.CylinderGeometry(0.3, 0.3, 0.035, 6), -0.72),
    ...[...Array(6).keys()].map((i) => {
      const a = (i / 6) * Math.PI * 2;
      return loose(new T.CylinderGeometry(0.016, 0.016, 0.45, 5).rotateX(0.13).rotateY(a).translate(Math.sin(a) * 0.235, -0.955, Math.cos(a) * 0.235));
    }),
    at(new T.CylinderGeometry(0.22, 0.17, 0.05, 6), -1.19),
    at(new T.ConeGeometry(0.12, 0.13, 6).rotateX(Math.PI), -1.27),
  ]);
  const glass = new T.CylinderGeometry(0.245, 0.19, 0.45, 6, 1, true).translate(0, -0.955, 0);
  const map = glassMap();
  const lit = look.standard({ color: 0x000000, emissiveMap: map, emissive: 0xffffff, emissiveIntensity: 1.7 });
  const places = hooks(plan);
  const meshes = [new T.InstancedMesh(brass, look.metal(0xe0a848, 0.3, 0.9), places.length), new T.InstancedMesh(glass, lit, places.length)];
  meshes.forEach((mesh) => {
    mesh.frustumCulled = false;
    parent.add(mesh);
  });
  const halo = look.halo(0xff9a3a, 0.34);
  const halos = places.map(() => {
    const sprite = new T.Sprite(halo);
    sprite.scale.setScalar(2.1);
    parent.add(sprite);
    return sprite;
  });
  const pose = new T.Object3D();
  return {
    update: (time) => {
      places.forEach((hook, i) => {
        pose.position.copy(hook);
        pose.rotation.set(Math.sin(time * 1.1 + i * 2.3) * 0.05, i * 0.9 + Math.sin(time * 0.5 + i) * 0.25, Math.sin(time * 1.4 + i * 1.7) * 0.07);
        pose.updateMatrix();
        meshes.forEach((mesh) => mesh.setMatrixAt(i, pose.matrix));
        halos[i]?.position.set(0, -0.95, 0.1).applyMatrix4(pose.matrix);
      });
      meshes.forEach((mesh) => (mesh.instanceMatrix.needsUpdate = true));
      // Flames.
      lit.emissiveIntensity = 1.65 + Math.sin(time * 9) * 0.08 + Math.sin(time * 23.7) * 0.07;
    },
  };
};

// ── Arches ──────────────────────────────────────────────────────────────────

/** The opening of a horseshoe arch: a circle that closes in again below its middle, on two straight sides. */
const ARCH = { radius: 0.74, middle: 1.02, half: 0.6 } as const;
const SPRING = ARCH.middle - Math.sqrt(ARCH.radius ** 2 - ARCH.half ** 2);
const FROM = Math.atan2(SPRING - ARCH.middle, ARCH.half);

/** One wall panel: stones in two colours around the opening, stars in the corners. Two units wide and high. */
const archMap = () =>
  paint(512, 512, (c) => {
    const unit = 256;
    const [cx, cy] = [unit, 512 - ARCH.middle * unit];
    c.fillStyle = "#6e3a26";
    c.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 700; i++) {
      c.fillStyle = i % 2 === 0 ? "rgba(30,8,4,0.16)" : "rgba(255,190,140,0.1)";
      c.fillRect((i * 193) % 512, (i * 367) % 512, 3 + (i % 7), 2);
    }
    const stones = 17;
    // Canvas angles run the other way round.
    const angle = (k: number): number => mix(-FROM, FROM - Math.PI, k / stones);
    for (let i = 0; i < stones; i++) {
      const [from, to] = [angle(i), angle(i + 1)];
      c.fillStyle = i % 2 === 0 ? "#e8cfa2" : "#a8351c";
      c.beginPath();
      c.arc(cx, cy, 1 * unit, from, to, true);
      c.arc(cx, cy, 0.7 * unit, to, from, false);
      c.fill();
    }
    c.strokeStyle = "#e2b25a";
    c.lineWidth = 7;
    c.beginPath();
    c.arc(cx, cy, 0.985 * unit, 0, 7);
    c.stroke();
    [46, 466].forEach((x) => star(c, x, 46, 34, "#1d7f86", "#f0dcae"));
  });

/** An eight-pointed star: two squares, one of them on its corner. */
const star = (c: CanvasRenderingContext2D, x: number, y: number, r: number, fill: string, line: string): void => {
  c.beginPath();
  [...Array(16).keys()].forEach((i) => {
    const d = i % 2 === 0 ? r : r * 0.765; // where the sides of the squares cross
    c.lineTo(x + Math.sin((i * Math.PI) / 8) * d, y - Math.cos((i * Math.PI) / 8) * d);
  });
  c.closePath();
  c.fillStyle = fill;
  c.fill();
  c.strokeStyle = line;
  c.lineWidth = Math.max(2, r * 0.07);
  c.stroke();
};

const arches = (parent: T.Object3D, look: Look, plan: Plan): void => {
  const room = chamberOf(plan);
  if (!room) return;
  const { x0, x1 } = room;
  const wide = (x1 - x0) / BAYS;
  const high = 1.98;
  const panel = new T.Shape([new T.Vector2(-wide / 2, 0), new T.Vector2(wide / 2, 0), new T.Vector2(wide / 2, high), new T.Vector2(-wide / 2, high)]);
  const opening = new T.Path();
  opening.moveTo(-ARCH.half, 0.02);
  opening.lineTo(-ARCH.half, SPRING);
  opening.absarc(0, ARCH.middle, ARCH.radius, Math.PI - FROM, FROM, true);
  opening.lineTo(ARCH.half, 0.02);
  opening.closePath();
  panel.holes.push(opening);
  const wall = new T.ExtrudeGeometry(panel, { depth: 0.14, bevelEnabled: false, curveSegments: 28 });
  // The picture covers two by two units, with the arch in the middle.
  const uv = wall.getAttribute("uv");
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (uv.getX(i) + 1) / 2, uv.getY(i) / 2);
  const edge = new T.TorusGeometry(ARCH.radius, 0.032, 6, 40, Math.PI - 2 * FROM).rotateZ(FROM).translate(0, ARCH.middle, 0.15);
  const bays = CHAMBER_ROWS.flatMap((row) => [...Array(BAYS).keys()].map((i) => [x0 + (i + 0.5) * wide, plan.top(row) + 0.54, plan.z(row) - 1.13] as const));
  const all = (g: T.BufferGeometry) => mergeGeometries(bays.map((p) => loose(g).translate(...p)));
  const map = archMap();
  add(parent, all(wall), look.standard({ color: 0xb8a8a4, map, roughness: 0.7, metalness: 0.05, emissive: 0xffffff, emissiveMap: map, emissiveIntensity: 0.03 }));
  add(parent, all(edge), look.metal(0xe0a848, 0.3, 0.9));
};

// ── Tiles ───────────────────────────────────────────────────────────────────

/** Stars and the crosses between them. */
const tileMap = () =>
  paint(256, 256, (c) => {
    c.fillStyle = "#e6d2a4";
    c.fillRect(0, 0, 256, 256);
    c.fillStyle = "#a63a1e";
    [[128, 0], [0, 128], [256, 128], [128, 256]].forEach(([x = 0, y = 0]) => {
      c.beginPath();
      [[0, -52], [52, 0], [0, 52], [-52, 0]].forEach(([dx = 0, dy = 0]) => c.lineTo(x + dx, y + dy));
      c.fill();
    });
    [[128, 128], [0, 0], [256, 0], [0, 256], [256, 256]].forEach(([x = 0, y = 0], i) => {
      star(c, x, y, 88, i === 0 ? "#17506e" : "#14706c", "#f4e6c0");
      star(c, x, y, 46, "#e6d2a4", "#2a1a10");
      star(c, x, y, 26, "#b0781e", "#2a1a10");
    });
  });

/** Tiles on the front of the bulkheads. */
const tiles = (parent: T.Object3D, look: Look, plan: Plan): void => {
  const faces = runs(plan, (code, col, row) => code === 2 && !isRock(plan, col, row)).map(({ row, from }) =>
    loose(new T.PlaneGeometry(0.62, 1)).translate(plan.left(from) + 0.5, plan.top(row) - 0.5, plan.front(row) + 0.012));
  if (faces.length === 0) return;
  const map = tileMap();
  add(parent, mergeGeometries(faces), look.standard({ map, roughness: 0.28, metalness: 0.05, emissive: 0xffffff, emissiveMap: map, emissiveIntensity: 0.1 }));
};

// ── All together ────────────────────────────────────────────────────────────

export const createDecor = (parent: T.Object3D, look: Look, plan: Plan, culture: Culture): Decor => {
  switch (culture) {
    // Their caverns are flat so far.
    case "Norwegian":
    case "Greek":
      return workLamps(parent, look, plan);
    case "Arabic":
      arches(parent, look, plan);
      tiles(parent, look, plan);
      return lanterns(parent, look, plan);
    default:
      return assertNever(culture);
  }
};
