// The inside of the home (docs/home.md): one Blender-built mesh per material
// (assets/scripts/blender_home.py), in world coordinates, always in the scene. Its vertex colours are
// paint × baked daylight; the materials here say how each surface takes the light and give floors
// and tiles their pattern, laid out along the house's own walls.

import * as THREE from "three";
import type { HomePlan, Motion } from "../types";
import type { Models } from "./models";
import { floorTiles, plaster, terrazzo } from "./textures";
import { toThree } from "./town";
import { createSupplies, type Supply } from "./water";

export type HomeScene = {
  readonly group: THREE.Group;
  /** Walls, floors, ceilings and panes: what the camera must not pass through. Furniture does not
   * push it about. */
  readonly solids: readonly THREE.Object3D[];
  /** The bed clothes: over the player while they lie there, thrown flat as they get up. */
  readonly sleeper: (motion: Motion) => void;
  /** What stands on the kitchen's worktop. */
  readonly water: (supply: Supply | undefined) => void;
  /** Daylight in the rooms, by the time of day. */
  readonly light: (time: "Morning" | "Evening") => void;
};

/** Metres per repeat of the wall and floor textures. */
const REPEAT = { Wall: 3, Terrazzo: 1.2, FloorTile: 0.99 } as const;

/** Light the rooms give back by themselves, as a share of the vertex colour: the baked daylight. The
 * scene's own sky light reaches indoors too, but was tuned for walls that also get the sun. */
const DAYLIGHT = 0.8;
const EVENING_LIGHT = 0.5;

const CAMERA_STOPS: readonly string[] = ["Wall", "Terrazzo", "FloorTile", "Door", "Glass"];

/** Texture coordinates in the house's frame: floors from above, walls along whichever of the
 * house's axes they run. */
const houseUvs = (g: THREE.BufferGeometry, plan: HomePlan, repeat: number): THREE.BufferGeometry => {
  const p = g.getAttribute("position");
  const n = g.getAttribute("normal");
  const { origin, x: ax, y: ay } = plan.frame;
  const uv = new Float32Array(p.count * 2);
  Array.from({ length: p.count }, (_, i) => {
    // three (x, up, -y) → core → house frame
    const [cx, cy] = [p.getX(i) - origin[0], -p.getZ(i) - origin[1]];
    const [hx, hy] = [cx * ax[0] + cy * ax[1], cx * ay[0] + cy * ay[1]];
    const acrossX = Math.abs(n.getX(i) * ax[0] - n.getZ(i) * ax[1]);
    const flat = Math.abs(n.getY(i)) > 0.6;
    uv[i * 2] = (flat || acrossX < 0.7 ? hx : hy) / repeat;
    uv[i * 2 + 1] = (flat ? hy : p.getY(i)) / repeat;
  });
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  return g;
};

export const buildHome = (models: Models["home"], plan: HomePlan): HomeScene => {
  const daylight = { value: DAYLIGHT };
  const lit = (options: THREE.MeshStandardMaterialParameters): THREE.MeshStandardMaterial => {
    const material = new THREE.MeshStandardMaterial({ vertexColors: true, ...options });
    material.onBeforeCompile = (shader) => {
      shader.uniforms["daylight"] = daylight;
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform float daylight;")
        .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance += diffuseColor.rgb * daylight;");
    };
    return material;
  };
  const walls = plaster().bump;
  const chips = terrazzo();
  const tiles = floorTiles();
  const materials: Readonly<Record<string, THREE.Material>> = {
    Wall: lit({ bumpMap: walls, bumpScale: 0.5, roughness: 0.95 }),
    Matte: lit({ roughness: 0.95 }),
    Satin: lit({ roughness: 0.45 }),
    Door: lit({ roughness: 0.45 }),
    Terrazzo: lit({ map: chips, roughness: 0.35 }),
    FloorTile: lit({ map: tiles.map, bumpMap: tiles.bump, bumpScale: 1, roughness: 0.4 }),
    Cloth: lit({ roughness: 1, side: THREE.DoubleSide }),
    Metal: lit({ roughness: 0.3, metalness: 0.6 }),
    Glass: new THREE.MeshStandardMaterial({ color: 0xcfe0e6, roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.14, depthWrite: false }),
  };
  const group = new THREE.Group();
  const meshOf = ([name, geometry]: readonly [string, THREE.BufferGeometry]): THREE.Mesh => {
    const material = materials[name];
    if (!material) throw new Error(`home.glb: no material ${name}`);
    const repeat = name === "Wall" || name === "Terrazzo" || name === "FloorTile" ? REPEAT[name] : 1;
    const mesh = new THREE.Mesh(houseUvs(geometry, plan, repeat), material);
    mesh.name = name;
    mesh.castShadow = name !== "Glass";
    mesh.receiveShadow = name !== "Glass";
    return mesh;
  };
  const meshes = [...models.rooms].map(meshOf);
  // Scaled about the mattress when it is thrown flat.
  const cover = new THREE.Group();
  const bedTop = plan.bed.lie[2];
  cover.add(...[...models.cover].map(meshOf).map((m) => (m.geometry.translate(0, -bedTop, 0), m)));
  cover.position.y = bedTop;
  const supplies = createSupplies();
  supplies.object.position.copy(toThree(...plan.water));
  // Its length along the wall, as the worktop runs.
  supplies.object.rotation.y = Math.atan2(plan.frame.y[1], plan.frame.y[0]);
  group.add(...meshes, cover, supplies.object);
  return {
    group,
    solids: meshes.filter((m) => CAMERA_STOPS.includes(m.name)),
    sleeper: (motion) => {
      const flat = motion.kind === "Lying" ? 0 : motion.kind === "GettingUp" ? THREE.MathUtils.smoothstep(motion.t, 0, 0.22) : 1;
      cover.visible = flat < 1;
      cover.scale.y = 1 - 0.8 * flat;
    },
    water: supplies.show,
    light: (time) => {
      daylight.value = time === "Evening" ? EVENING_LIGHT : DAYLIGHT;
    },
  };
};
