// The land surface: one mesh over the elevation, its material blended per vertex between town
// paving and the natural covers (scrub, grass, sand, pine needles) from the terrain raster.

import * as THREE from "three";
import { CELL, type Terrain } from "../types";
import type { HeightField } from "./terrain";
import { LIMESTONE, grass, needles, paving, sand, scrub } from "./textures";

const SEABED = -3.5;

/** Blend weights for one cell: (scrub, grass, sand, wood); paving is what is left over. */
const weightsOf = (v: number): readonly [number, number, number, number] => {
  switch (v) {
    case CELL.Scrub:
      return [1, 0, 0, 0];
    case CELL.Grass:
      return [0, 1, 0, 0];
    // The seabed shows through the shallows: sand.
    case CELL.Sand:
    case CELL.Sea:
      return [0, 0, 1, 0];
    case CELL.Wood:
      return [0, 0, 0, 1];
    default:
      return [0, 0, 0, 0];
  }
};

const splatMaterial = (): THREE.MeshStandardMaterial => {
  const town = paving(LIMESTONE);
  const covers = { scrub: scrub(), grass: grass(), sand: sand(), wood: needles() };
  const material = new THREE.MeshStandardMaterial({ map: town.map, bumpMap: town.bump, bumpScale: 1, roughness: 0.95 });
  material.onBeforeCompile = (shader) => {
    shader.uniforms["scrubMap"] = { value: covers.scrub.map };
    shader.uniforms["grassMap"] = { value: covers.grass.map };
    shader.uniforms["sandMap"] = { value: covers.sand.map };
    shader.uniforms["woodMap"] = { value: covers.wood.map };
    shader.uniforms["earthBump"] = { value: covers.scrub.bump };
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec4 splat;\nvarying vec4 vSplat;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvSplat = splat;");
    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
varying vec4 vSplat;
uniform sampler2D scrubMap, grassMap, sandMap, woodMap, earthBump;
float pavedWeight() { return clamp(1.0 - vSplat.x - vSplat.y - vSplat.z - vSplat.w, 0.0, 1.0); }
// Each natural texture at two scales, so its tiling does not show across a hillside.
vec4 twoScale(sampler2D t, vec2 uv) { return mix(texture2D(t, uv * 0.6), texture2D(t, uv * 0.13), 0.4); }`,
      )
      .replace(
        "#include <map_fragment>",
        `#ifdef USE_MAP
  vec4 groundColour = texture2D(map, vMapUv) * pavedWeight()
    + twoScale(scrubMap, vMapUv) * vSplat.x
    + twoScale(grassMap, vMapUv) * vSplat.y
    + twoScale(sandMap, vMapUv) * vSplat.z
    + twoScale(woodMap, vMapUv) * vSplat.w;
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
    return vec4(texture2D(bumpMap, uv).x * paved + texture2D(earthBump, uv * 0.6).x * (1.0 - paved) * 0.6);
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
  const raw = new Float32Array(vcols * vrows * 4);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const x = t.origin[0] + i * t.cell;
      const y = t.origin[1] + j * t.cell;
      const k = j * vcols + i;
      const near = around(i, j);
      const onLand = near.some((v) => solid(v) && v !== CELL.Pier);
      positions.set([x, onLand ? height(x, y) : SEABED, -y], k * 3);
      uvs.set([x / 4, y / 4], k * 2);
      near.forEach((v) => weightsOf(v).forEach((w, n) => void (raw[k * 4 + n] = (raw[k * 4 + n] ?? 0) + w / 4)));
    }
  }
  const splat = new Float32Array(vcols * vrows * 4);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const k = j * vcols + i;
      for (let n = 0; n < 4; n++) {
        let sum = 0;
        let count = 0;
        for (let dj = -1; dj <= 1; dj++) {
          for (let di = -1; di <= 1; di++) {
            const ii = i + di;
            const jj = j + dj;
            if (ii < 0 || jj < 0 || ii >= vcols || jj >= vrows) continue;
            sum += raw[(jj * vcols + ii) * 4 + n] ?? 0;
            count++;
          }
        }
        splat[k * 4 + n] = sum / count;
      }
    }
  }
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
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geometry.setAttribute("splat", new THREE.BufferAttribute(splat, 4));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, splatMaterial());
  mesh.receiveShadow = true;
  return mesh;
};
