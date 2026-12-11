// CC0 photo scans (Poly Haven) processed by assets/scripts/make_textures.py: Parikia's lane flags
// with whitewashed joints, town asphalt, brushed concrete, the coast's rock and the unpaved lots' dirt.

import * as THREE from "three";
import asphaltDiff from "../../../assets/export/textures/asphalt_diff.jpg";
import asphaltNor from "../../../assets/export/textures/asphalt_nor.jpg";
import asphaltRough from "../../../assets/export/textures/asphalt_rough.jpg";
import concreteDiff from "../../../assets/export/textures/concrete_diff.jpg";
import concreteNor from "../../../assets/export/textures/concrete_nor.jpg";
import concreteRough from "../../../assets/export/textures/concrete_rough.jpg";
import dirtDiff from "../../../assets/export/textures/dirt_diff.jpg";
import dirtNor from "../../../assets/export/textures/dirt_nor.jpg";
import dirtRough from "../../../assets/export/textures/dirt_rough.jpg";
import laneDiff from "../../../assets/export/textures/lane_diff.jpg";
import laneNor from "../../../assets/export/textures/lane_nor.jpg";
import laneRough from "../../../assets/export/textures/lane_rough.jpg";
import rockDiff from "../../../assets/export/textures/rock_diff.jpg";
import rockNor from "../../../assets/export/textures/rock_nor.jpg";
import rockRough from "../../../assets/export/textures/rock_rough.jpg";

export type Scan = { readonly diff: string; readonly nor: string; readonly rough: string };

export const SCANS = {
  lane: { diff: laneDiff, nor: laneNor, rough: laneRough },
  asphalt: { diff: asphaltDiff, nor: asphaltNor, rough: asphaltRough },
  concrete: { diff: concreteDiff, nor: concreteNor, rough: concreteRough },
  rock: { diff: rockDiff, nor: rockNor, rough: rockRough },
  dirt: { diff: dirtDiff, nor: dirtNor, rough: dirtRough },
} as const satisfies Record<string, Scan>;

const loader = new THREE.TextureLoader();
const cache = new Map<string, THREE.Texture>();

/** A repeating texture from a scan file, loaded once and shared. */
export const scanTexture = (url: string, colour: boolean): THREE.Texture => {
  const cached = cache.get(url);
  if (cached) return cached;
  const t = loader.load(url);
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  cache.set(url, t);
  return t;
};
