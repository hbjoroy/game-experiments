// The distant backdrop: the land around the map out to about 6 km (the long ridge to the south
// and south-east, the hills behind the town, Krios across the bay, Antiparos and the islets to the
// west), from the Copernicus GLO-30 surface model every 64 m (assets/scripts/crop_dem.py). One
// mesh, one draw call: vertex colours carry the land's colour, a fixed hill-shading from the sun
// and the haze of distance (baked against the map's middle, since the player never leaves the
// map), so it needs no lights, no shadows and no scene fog (whose far end, 2.4 km, would hide it).
// Visual only: nothing collides with it. Cells the map's own ground covers are left out, and their
// corners sunk under it; so are the sea's, under the water. Landmarks (the monastery of Agioi
// Anargyroi on the hillside south-east of the town) are a few white blocks in the same mesh.
// In lite mode (phones) every other row and column: a quarter of the triangles.

import * as THREE from "three";
import type { BackdropInfo, BackdropLandmark, Terrain } from "../types";

/** Haze: the share of the fog colour at distance d (metres) is 1 - exp(-d / HAZE). */
const HAZE = 11000;
const FOG = new THREE.Color(0xcfd9e0);
/** The sun as environment.ts has it: elevation 32°, azimuth 112° (east-south-east). */
const SUN = new THREE.Vector3(Math.sin(THREE.MathUtils.degToRad(112)), Math.tan(THREE.MathUtils.degToRad(32)), -Math.cos(THREE.MathUtils.degToRad(112))).normalize();
/** How far under the map's ground and the sea a hidden corner is sunk. */
const SINK = 4;

const LOW_GREEN = new THREE.Color("#5a7230"); // terraced fields and olive groves low down
const SCRUB = new THREE.Color("#8f7a47"); // phrygana on the open hillsides
const ROCK = new THREE.Color("#928571"); // the bare grey-brown ridge tops
const OCHRE = new THREE.Color("#b3824a"); // steep earth cliffs by the shore (Krios)
const DARK = new THREE.Color("#46562a"); // olive and cypress clumps, field walls

const hash = (n: number): number => {
  const h = Math.sin(n * 12.9898) * 43758.5453;
  return h - Math.floor(h);
};

/** The land's colour by height and steepness (rise over run), mottled vertex by vertex so a hill
 * does not read as one flat sheet. */
const landColour = (h: number, slope: number, k: number): THREE.Color => {
  const byHeight = h < 110 ? LOW_GREEN.clone().lerp(SCRUB, Math.max(0, (h - 40) / 70)) : h < 380 ? SCRUB.clone().lerp(ROCK, (h - 110) / 270) : ROCK.clone();
  const steep = Math.min(1, Math.max(0, (slope - 0.45) / 0.4));
  const cliff = h < 70 ? OCHRE : ROCK;
  const mottled = byHeight.lerp(cliff, steep * 0.8).lerp(DARK, hash(k * 1.7) < 0.3 && h < 300 ? 0.55 : 0);
  return mottled.multiplyScalar(0.85 + hash(k) * 0.3);
};

/** Corners (core x, y) of a landmark's blocks: a main range, a church and a courtyard wall. */
const landmarkBlocks = (l: BackdropLandmark): readonly { readonly x: number; readonly y: number; readonly w: number; readonly d: number; readonly h: number }[] => {
  const [w, d] = l.size;
  return [
    { x: l.pos[0] - w * 0.15, y: l.pos[1] + d * 0.25, w: w * 0.6, d: d * 0.4, h: 7 },
    { x: l.pos[0] + w * 0.28, y: l.pos[1] - d * 0.1, w: w * 0.3, d: d * 0.45, h: 9 },
    { x: l.pos[0] - w * 0.2, y: l.pos[1] - d * 0.3, w: w * 0.55, d: d * 0.35, h: 4.5 },
  ];
};

export const backdropMesh = (info: BackdropInfo, heights: Float32Array, terrain: Terrain, lite: boolean): THREE.Mesh => {
  const step = lite ? 2 : 1;
  const cols = Math.floor((info.cols - 1) / step) + 1;
  const rows = Math.floor((info.rows - 1) / step) + 1;
  const cell = info.cell * step;
  const raw = (c: number, r: number): number => heights[Math.min(r * step, info.rows - 1) * info.cols + Math.min(c * step, info.cols - 1)] ?? 0;
  const at = (c: number, r: number): readonly [number, number] => [info.origin[0] + c * cell, info.origin[1] + r * cell];
  // The map's own ground: a little inside its edge, so the backdrop meets it without a gap.
  const [mx0, my0] = terrain.origin;
  const mx1 = mx0 + terrain.cols * terrain.cell;
  const my1 = my0 + terrain.rows * terrain.cell;
  const inMap = (x: number, y: number): boolean => x > mx0 + 1 && x < mx1 - 1 && y > my0 + 1 && y < my1 - 1;
  const centre = new THREE.Vector2((mx0 + mx1) / 2, (my0 + my1) / 2);

  const count = cols * rows;
  const position = new Float32Array(count * 3);
  const colour = new Float32Array(count * 3);
  Array.from({ length: count }, (_, k) => {
    const c = k % cols;
    const r = Math.floor(k / cols);
    const [x, y] = at(c, r);
    const h = raw(c, r);
    const dx = (raw(Math.min(c + 1, cols - 1), r) - raw(Math.max(c - 1, 0), r)) / (2 * cell);
    const dy = (raw(c, Math.min(r + 1, rows - 1)) - raw(c, Math.max(r - 1, 0))) / (2 * cell);
    // three: x east, y up, z south; the surface normal of z = h(x, y)
    const normal = new THREE.Vector3(-dx, 1, dy).normalize();
    const lit = 0.42 + 0.7 * Math.max(0, normal.dot(SUN));
    const haze = 1 - Math.exp(-centre.distanceTo(new THREE.Vector2(x, y)) / HAZE);
    const shade = landColour(h, Math.hypot(dx, dy), k).multiplyScalar(lit).lerp(FOG, haze);
    const sunk = h <= 0.5 || inMap(x, y) ? -SINK : 0;
    position.set([x, Math.max(h, 0) + sunk, -y], k * 3);
    colour.set([shade.r, shade.g, shade.b], k * 3);
    return k;
  });
  // Two triangles per cell, unless the map's ground covers all of it or it is all sea.
  const index = Array.from({ length: (cols - 1) * (rows - 1) }, (_, q) => {
    const c = q % (cols - 1);
    const r = Math.floor(q / (cols - 1));
    const corners = [r * cols + c, r * cols + c + 1, (r + 1) * cols + c, (r + 1) * cols + c + 1] as const;
    const covered = corners.every((k) => inMap(info.origin[0] + (k % cols) * cell, info.origin[1] + Math.floor(k / cols) * cell));
    const sea = corners.every((k) => (position[k * 3 + 1] ?? 0) < 0);
    const [a, b, d, e] = corners;
    return covered || sea ? [] : [a, d, b, b, d, e];
  }).flat();
  const land = new THREE.BufferGeometry();
  land.setAttribute("position", new THREE.BufferAttribute(position, 3));
  land.setAttribute("color", new THREE.BufferAttribute(colour, 3));
  land.setIndex(index);

  // Landmarks: white blocks standing on the backdrop, hazed like the land around them.
  const ground = (x: number, y: number): number => {
    const fc = (x - info.origin[0]) / cell;
    const fr = (y - info.origin[1]) / cell;
    const c = Math.floor(fc);
    const r = Math.floor(fr);
    const tc = fc - c;
    const tr = fr - r;
    const south = raw(c, r) + (raw(c + 1, r) - raw(c, r)) * tc;
    const north = raw(c, r + 1) + (raw(c + 1, r + 1) - raw(c, r + 1)) * tc;
    return south + (north - south) * tr;
  };
  const blocks = info.landmarks.flatMap(landmarkBlocks).map((b) => {
    const base = ground(b.x, b.y);
    const haze = 1 - Math.exp(-centre.distanceTo(new THREE.Vector2(b.x, b.y)) / HAZE);
    // sunk into the slope on its low side, so it never floats
    const g = new THREE.BoxGeometry(b.w, b.h + 6, b.d).translate(b.x, base - 6 + (b.h + 6) / 2, -b.y).toNonIndexed();
    const normals = g.getAttribute("normal");
    const white = new THREE.Color("#f3f0e8");
    const tint = Float32Array.from({ length: normals.count * 3 }, (_, i) => {
      const v = Math.floor(i / 3);
      const lit = 0.62 + 0.5 * Math.max(0, normals.getX(v) * SUN.x + normals.getY(v) * SUN.y + normals.getZ(v) * SUN.z);
      const c = white.clone().multiplyScalar(lit).lerp(FOG, haze);
      return [c.r, c.g, c.b][i % 3] ?? 1;
    });
    g.setAttribute("color", new THREE.BufferAttribute(tint, 3));
    g.deleteAttribute("normal");
    g.deleteAttribute("uv");
    return g;
  });
  const geometry = blocks.length > 0 ? merge(land, blocks) : land;
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ vertexColors: true, fog: false }));
  mesh.name = "backdrop";
  mesh.matrixAutoUpdate = false;
  return mesh;
};

/** The land plus the landmarks' (non-indexed) blocks, as one indexed geometry. */
const merge = (land: THREE.BufferGeometry, blocks: readonly THREE.BufferGeometry[]): THREE.BufferGeometry => {
  const landCount = land.getAttribute("position").count;
  const extra = blocks.reduce((n, g) => n + g.getAttribute("position").count, 0);
  const position = new Float32Array((landCount + extra) * 3);
  const colour = new Float32Array((landCount + extra) * 3);
  position.set(land.getAttribute("position").array as Float32Array, 0);
  colour.set(land.getAttribute("color").array as Float32Array, 0);
  blocks.reduce((offset, g) => {
    position.set(g.getAttribute("position").array as Float32Array, offset * 3);
    colour.set(g.getAttribute("color").array as Float32Array, offset * 3);
    return offset + g.getAttribute("position").count;
  }, landCount);
  const landIndex = Array.from(land.getIndex()?.array ?? []);
  const merged = new THREE.BufferGeometry();
  merged.setAttribute("position", new THREE.BufferAttribute(position, 3));
  merged.setAttribute("color", new THREE.BufferAttribute(colour, 3));
  merged.setIndex([...landIndex, ...Array.from({ length: extra }, (_, i) => landCount + i)]);
  return merged;
};
