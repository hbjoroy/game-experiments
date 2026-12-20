// The land surface: one mesh over the elevation, its material blended per vertex between town
// paving and the natural covers (scrub, grass, sand, pine needles, the bare earth of unpaved lots)
// and the private yards between houses (pale limewashed courtyards, green gardens) from the terrain
// raster, with bare rock on armour-stone cells and on faces too steep to hold soil
// (the cliffs).

import * as THREE from "three";
import { CELL, type Terrain } from "../types";
import type { HeightField } from "./terrain";
import type { Shoreline } from "./shoreline";
import { SCANS, scanTexture } from "./scans";
import { grass, needles, sand, scrub } from "./textures";

const SEABED = -3.5;

type Weights = readonly [number, number, number, number, number, number, number];
/** Blend weights for one cell: (scrub, grass, sand, wood, dirt, courtyard, garden); paving is what
 * is left over. */
const weightsOf = (v: number): Weights => {
  switch (v) {
    case CELL.Scrub:
      return [1, 0, 0, 0, 0, 0, 0];
    case CELL.Grass:
      return [0, 1, 0, 0, 0, 0, 0];
    // The seabed shows through the shallows: sand.
    case CELL.Sand:
    case CELL.Sea:
      return [0, 0, 1, 0, 0, 0, 0];
    case CELL.Wood:
      return [0, 0, 0, 1, 0, 0, 0];
    case CELL.Dirt:
      return [0, 0, 0, 0, 1, 0, 0];
    case CELL.Courtyard:
      return [0, 0, 0, 0, 0, 1, 0];
    case CELL.Garden:
      return [0, 0, 0, 0, 0, 0, 1];
    default:
      return [0, 0, 0, 0, 0, 0, 0];
  }
};
const CHANNELS = 7;

const splatMaterial = (): THREE.MeshStandardMaterial => {
  // Town ground (squares, yards, lane edges) is paved like the lanes: flags with lime joints.
  const town = { map: scanTexture(SCANS.lane.diff, true), bump: scanTexture(SCANS.lane.rough, false) };
  const covers = { scrub: scrub(), grass: grass(), sand: sand(), wood: needles() };
  const material = new THREE.MeshStandardMaterial({ map: town.map, bumpMap: town.bump, bumpScale: 1, roughness: 0.95 });
  material.onBeforeCompile = (shader) => {
    shader.uniforms["scrubMap"] = { value: covers.scrub.map };
    shader.uniforms["grassMap"] = { value: covers.grass.map };
    shader.uniforms["sandMap"] = { value: covers.sand.map };
    shader.uniforms["woodMap"] = { value: covers.wood.map };
    shader.uniforms["earthBump"] = { value: covers.scrub.bump };
    shader.uniforms["laneRough"] = { value: scanTexture(SCANS.lane.rough, false) };
    shader.uniforms["rockMap"] = { value: scanTexture(SCANS.rock.diff, true) };
    shader.uniforms["dirtMap"] = { value: scanTexture(SCANS.dirt.diff, true) };
    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        "#include <common>\nattribute vec4 splat;\nattribute float rock;\nattribute float dirt;\nattribute vec2 yard;\nvarying vec4 vSplat;\nvarying float vRock;\nvarying float vDirt;\nvarying vec2 vYard;\nvarying vec3 vGround;\nvarying vec3 vGroundNormal;",
      )
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvSplat = splat;\nvRock = rock;\nvDirt = dirt;\nvYard = yard;\nvGround = position;\nvGroundNormal = normal;");
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
varying vec4 vSplat;
varying float vRock;
varying float vDirt;
varying vec2 vYard;
varying vec3 vGround;
varying vec3 vGroundNormal;
uniform sampler2D scrubMap, grassMap, sandMap, woodMap, earthBump, laneRough, rockMap, dirtMap;
// Rock is projected from three sides (cliff faces are near vertical), 6 m to a tile.
vec4 rockColour() {
  vec3 w = pow(abs(normalize(vGroundNormal)), vec3(4.0));
  w /= w.x + w.y + w.z;
  vec3 p = vGround / 6.0;
  return texture2D(rockMap, p.zy) * w.x + texture2D(rockMap, p.xz) * w.y + texture2D(rockMap, p.xy) * w.z;
}
// The lane scan covers 5 m; the ground's UVs are in units of 4 m.
const float PAVED_SCALE = 0.8;
// Yards meet the lanes in a clean edge, not a blend: their weights (not blurred, see groundMesh)
// are sharpened about one half.
vec2 yardWeight() { return smoothstep(vec2(0.35), vec2(0.65), vYard); }
float pavedWeight() { vec2 y = yardWeight(); return clamp(1.0 - vSplat.x - vSplat.y - vSplat.z - vSplat.w - vDirt - y.x - y.y, 0.0, 1.0); }
// Courtyard paving: square pale limestone slabs, 60 cm, each a shade apart, in thin grey joints.
vec4 courtyardColour() {
  vec2 p = vec2(vGround.x, vGround.z) / 0.6;
  vec2 slab = floor(p);
  vec2 f = fract(p);
  float joint = 1.0 - smoothstep(0.015, 0.045, min(min(f.x, 1.0 - f.x), min(f.y, 1.0 - f.y)));
  float shade = 0.93 + 0.09 * fract(sin(dot(slab, vec2(12.9898, 78.233))) * 43758.5453);
  return vec4(mix(vec3(0.87, 0.85, 0.8) * shade, vec3(0.6, 0.58, 0.55), joint), 1.0);
}
// Each natural texture at two scales, so its tiling does not show across a hillside.
vec4 twoScale(sampler2D t, vec2 uv) { return mix(texture2D(t, uv * 0.6), texture2D(t, uv * 0.13), 0.4); }`,
      )
      // Polished flags catch the sky; lime joints and natural ground stay matt.
      .replace(
        "#include <roughnessmap_fragment>",
        `float roughnessFactor = mix(roughness, texture2D(laneRough, vMapUv * PAVED_SCALE).g, pavedWeight());`,
      )
      .replace(
        "#include <map_fragment>",
        `#ifdef USE_MAP
  // Only read the covers that contribute here: most pixels are a single cover, and texture reads
  // dominate this shader's cost.
  float paved = pavedWeight();
  vec4 groundColour = vec4(0.0);
  if (paved > 0.004) groundColour += texture2D(map, vMapUv * PAVED_SCALE) * paved;
  if (vSplat.x > 0.004) groundColour += twoScale(scrubMap, vMapUv) * vSplat.x;
  if (vSplat.y > 0.004) groundColour += twoScale(grassMap, vMapUv) * vSplat.y;
  if (vSplat.z > 0.004) groundColour += twoScale(sandMap, vMapUv) * vSplat.z;
  if (vSplat.w > 0.004) groundColour += twoScale(woodMap, vMapUv) * vSplat.w;
  // The dirt scan covers about 2.5 m: finer than the procedural covers, mixed with a coarse
  // read of itself so the lot does not show a grid.
  if (vDirt > 0.004) groundColour += mix(texture2D(dirtMap, vMapUv * 1.6), texture2D(dirtMap, vMapUv * 0.37), 0.35) * vDirt;
  vec2 yards = yardWeight();
  // Courtyards: their own pale slab paving, not the lane flags.
  if (yards.x > 0.004) groundColour += courtyardColour() * yards.x;
  // Gardens: watered grass over dark earth, greener and darker than the hillside, up to the walls.
  if (yards.y > 0.004) groundColour += mix(twoScale(grassMap, vMapUv) * vec4(0.72, 0.86, 0.62, 1.0), texture2D(dirtMap, vMapUv * 1.6) * 0.75, 0.3) * yards.y;
  if (vRock > 0.004) groundColour = mix(groundColour, rockColour(), vRock);
  diffuseColor *= groundColour;
#endif`,
      )
      // Paving keeps its own joints; the natural covers share a stony-earth bump. Includes are
      // resolved after this hook, so the bump chunk is inlined and edited here.
      .replace(
        "#include <bumpmap_pars_fragment>",
        THREE.ShaderChunk.bumpmap_pars_fragment
          .replaceAll("texture2D( bumpMap, vBumpMapUv", "groundHeight( vBumpMapUv")
          .replace(
            "vec2 dHdxy_fwd() {",
            `vec4 groundHeight(vec2 uv) {
    float paved = pavedWeight();
    float h = 0.0;
    if (paved > 0.004) h += texture2D(bumpMap, uv * PAVED_SCALE).x * 0.5 * paved;
    if (paved < 0.996) h += texture2D(earthBump, uv * 0.6).x * (1.0 - paved) * 0.6;
    return vec4(h);
  }
  vec2 dHdxy_fwd() {`,
          ),
      );
  };
  return material;
};

/**
 * The land surface. Along the quay lines (`shore`) the 2 m raster would end the land in a staircase:
 * a vertex within reach of a line takes the line's side (as the rules do, core `World::ground_at`),
 * and one on the water side is moved onto the line, so the paving ends exactly on it, where the quay
 * wall's face stands (shore.ts). The triangles that would run from such a vertex down to the seabed
 * are left out: under the quay, behind the wall, where nobody sees.
 */
export const groundMesh = (t: Terrain, cells: Uint8Array, height: HeightField, shore: Shoreline): THREE.Mesh => {
  const cell = (c: number, r: number): number =>
    c >= 0 && r >= 0 && c < t.cols && r < t.rows ? (cells[r * t.cols + c] ?? CELL.Sea) : CELL.Sea;
  const solid = (v: number): boolean => v !== CELL.Sea;
  const land = (c: number, r: number): boolean => solid(cell(c, r)) && cell(c, r) !== CELL.Pier;
  const vcols = t.cols + 1;
  const vrows = t.rows + 1;
  const around = (i: number, j: number): readonly number[] => [cell(i - 1, j - 1), cell(i, j - 1), cell(i - 1, j), cell(i, j)];
  const positions = new Float32Array(vcols * vrows * 3);
  const uvs = new Float32Array(vcols * vrows * 2);
  /** Per vertex: 0 seabed, 1 land, 2 land moved onto a quay line. */
  const kind = new Uint8Array(vcols * vrows);
  // Per vertex: the mean of the cells around it, then one box blur, so covers meet in soft edges.
  const raw = new Float32Array(vcols * vrows * CHANNELS);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const x = t.origin[0] + i * t.cell;
      const y = t.origin[1] + j * t.cell;
      const k = j * vcols + i;
      const near = around(i, j);
      const rasterLand = near.some((v) => solid(v) && v !== CELL.Pier);
      const hit = rasterLand || near.some((v) => v === CELL.Sea) ? shore([x, y]) : null;
      const [px, py] = hit?.side === "Water" ? hit.closest : [x, y];
      kind[k] = hit ? (hit.side === "Water" ? 2 : 1) : rasterLand ? 1 : 0;
      positions.set([px, kind[k] ? height(px, py) : SEABED, -py], k * 3);
      uvs.set([px / 4, py / 4], k * 2);
      // On the quay the paving runs to the edge: the water's cells do not lend it sand.
      const covers = hit ? near.filter((v) => v !== CELL.Sea && v !== CELL.Pier) : near;
      covers.forEach((v) => weightsOf(v).forEach((w, n) => void (raw[k * CHANNELS + n] = (raw[k * CHANNELS + n] ?? 0) + w / Math.max(1, covers.length))));
    }
  }
  const blurred = new Float32Array(vcols * vrows * CHANNELS);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const k = j * vcols + i;
      for (let n = 0; n < CHANNELS; n++) {
        let sum = 0;
        let count = 0;
        for (let dj = -1; dj <= 1; dj++) {
          for (let di = -1; di <= 1; di++) {
            const ii = i + di;
            const jj = j + dj;
            if (ii < 0 || jj < 0 || ii >= vcols || jj >= vrows) continue;
            sum += raw[(jj * vcols + ii) * CHANNELS + n] ?? 0;
            count++;
          }
        }
        blurred[k * CHANNELS + n] = sum / count;
      }
    }
  }
  // Four natural covers go in one vec4 attribute, dirt in its own, the two yard covers in a vec2.
  const splat = Float32Array.from({ length: vcols * vrows * 4 }, (_, q) => blurred[Math.floor(q / 4) * CHANNELS + (q % 4)] ?? 0);
  const dirt = Float32Array.from({ length: vcols * vrows }, (_, k) => blurred[k * CHANNELS + 4] ?? 0);
  // The yards are not blurred: the shader sharpens them into a clean edge against the lanes (the
  // converter gives the cells under a house the cover of the yard beside it, so a garden runs right
  // up to the walls).
  const yard = Float32Array.from({ length: vcols * vrows * 2 }, (_, q) => raw[Math.floor(q / 2) * CHANNELS + 5 + (q % 2)] ?? 0);
  const indices: number[] = [];
  for (let j = 0; j < t.rows; j++) {
    for (let i = 0; i < t.cols; i++) {
      const near = [-1, 0, 1].some((dj) => [-1, 0, 1].some((di) => land(i + di, j + dj)));
      if (!near) continue;
      const a = j * vcols + i;
      const b = a + 1;
      const c = a + vcols;
      const d = c + 1;
      // A triangle from the quay line down to the seabed would stick out of the quay's face.
      const keep = (tri: readonly number[]): boolean => !(tri.some((v) => kind[v] === 2) && tri.some((v) => kind[v] === 0));
      [[a, b, d], [a, d, c]].filter(keep).forEach((tri) => indices.push(...tri));
    }
  }
  // Rock: armour-stone cells, and anything steeper than about 50 degrees (the cliffs, the face where
  // a rocky shore drops to the seabed), except on beaches.
  const heightAt = (i: number, j: number): number =>
    positions[(Math.min(vrows - 1, Math.max(0, j)) * vcols + Math.min(vcols - 1, Math.max(0, i))) * 3 + 1] ?? 0;
  const rock = Float32Array.from({ length: vcols * vrows }, (_, k) => {
    const i = k % vcols;
    const j = Math.floor(k / vcols);
    const h = heightAt(i, j);
    const grade = Math.max(...[heightAt(i + 1, j), heightAt(i - 1, j), heightAt(i, j + 1), heightAt(i, j - 1)].map((n) => Math.abs(n - h))) / t.cell;
    const steep = THREE.MathUtils.smoothstep(grade, 0.9, 1.8);
    const armour = around(i, j).filter((v) => v === CELL.Rock).length / 4;
    const beach = splat[k * 4 + 2] ?? 0;
    return Math.min(1, Math.max(armour, steep * (1 - beach)));
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("rock", new THREE.BufferAttribute(rock, 1));
  geometry.setAttribute("dirt", new THREE.BufferAttribute(dirt, 1));
  geometry.setAttribute("yard", new THREE.BufferAttribute(yard, 2));
  geometry.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geometry.setAttribute("splat", new THREE.BufferAttribute(splat, 4));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, splatMaterial());
  mesh.receiveShadow = true;
  return mesh;
};
