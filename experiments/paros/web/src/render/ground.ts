// The land surface: one mesh over the elevation, its material blended per vertex between town
// paving and the natural covers (scrub, grass, sand, pine needles, the bare earth of unpaved lots)
// and the private yards between houses (pale limewashed courtyards, green gardens) from the terrain
// raster, with bare rock on armour-stone cells and on faces too steep to hold soil
// (the cliffs).

import * as THREE from "three";
import { CELL, type Terrain } from "../types";
import type { HeightField } from "./terrain";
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
float pavedWeight() { return clamp(1.0 - vSplat.x - vSplat.y - vSplat.z - vSplat.w - vDirt - vYard.x - vYard.y, 0.0, 1.0); }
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
  // Courtyards: the same flags, larger and washed pale with lime, as the yards behind the walls are.
  if (vYard.x > 0.004) groundColour += mix(texture2D(map, vMapUv * 0.55), vec4(0.93, 0.91, 0.86, 1.0), 0.55) * vYard.x;
  // Gardens: watered grass over dark earth, greener and darker than the hillside.
  if (vYard.y > 0.004) groundColour += mix(twoScale(grassMap, vMapUv) * vec4(0.72, 0.86, 0.62, 1.0), texture2D(dirtMap, vMapUv * 1.6) * 0.75, 0.3) * vYard.y;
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

export const groundMesh = (t: Terrain, cells: Uint8Array, height: HeightField): THREE.Mesh => {
  const cell = (c: number, r: number): number =>
    c >= 0 && r >= 0 && c < t.cols && r < t.rows ? (cells[r * t.cols + c] ?? CELL.Sea) : CELL.Sea;
  const solid = (v: number): boolean => v !== CELL.Sea;
  const land = (c: number, r: number): boolean => solid(cell(c, r)) && cell(c, r) !== CELL.Pier;
  const vcols = t.cols + 1;
  const vrows = t.rows + 1;
  const around = (i: number, j: number): readonly number[] => [cell(i - 1, j - 1), cell(i, j - 1), cell(i - 1, j), cell(i, j)];
  const positions = new Float32Array(vcols * vrows * 3);
  const uvs = new Float32Array(vcols * vrows * 2);
  // Per vertex: the mean of the cells around it, then one box blur, so covers meet in soft edges.
  const raw = new Float32Array(vcols * vrows * CHANNELS);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const x = t.origin[0] + i * t.cell;
      const y = t.origin[1] + j * t.cell;
      const k = j * vcols + i;
      const near = around(i, j);
      const onLand = near.some((v) => solid(v) && v !== CELL.Pier);
      positions.set([x, onLand ? height(x, y) : SEABED, -y], k * 3);
      uvs.set([x / 4, y / 4], k * 2);
      near.forEach((v) => weightsOf(v).forEach((w, n) => void (raw[k * CHANNELS + n] = (raw[k * CHANNELS + n] ?? 0) + w / 4)));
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
  const yard = Float32Array.from({ length: vcols * vrows * 2 }, (_, q) => blurred[Math.floor(q / 2) * CHANNELS + 5 + (q % 2)] ?? 0);
  const indices: number[] = [];
  for (let j = 0; j < t.rows; j++) {
    for (let i = 0; i < t.cols; i++) {
      const near = [-1, 0, 1].some((dj) => [-1, 0, 1].some((di) => land(i + di, j + dj)));
      if (!near) continue;
      const a = j * vcols + i;
      const b = a + 1;
      const c = a + vcols;
      const d = c + 1;
      indices.push(a, b, d, a, d, c);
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
