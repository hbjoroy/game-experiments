// Parked cars, vans and scooters (docs/spawn-area.md): surveyed spots from aerial imagery, placed
// by the converter and solid in the core, so they arrive with the tile they stand in like the trees.
// Each tile instances the Blender models (blender_vehicles.py) at its vehicles: the model and the
// body colour are hashed from the vehicle's id, so a car looks the same every time its tile loads.
// The models face +x with their origin at the ground centre, so the core heading turns them about
// three's y axis unchanged; on a slope they are tilted to the ground under their wheels.

import * as THREE from "three";
import type { Vehicle, VehicleKind } from "../types";
import type { Models, Parts, VehicleModel } from "./models";
import type { HeightField } from "./terrain";

/** Paint as seen on the island's parked cars: mostly white, silver and grey (they stay cool in the
 * sun), some black, dark blue and red. Repeats set the odds. */
const CAR_PAINT = [
  ...Array<string>(9).fill("#ecebe7"),
  ...Array<string>(5).fill("#b6b9bd"),
  ...Array<string>(4).fill("#73777c"),
  ...Array<string>(2).fill("#1c1e21"),
  ...Array<string>(2).fill("#1e3154"),
  ...Array<string>(2).fill("#8f1d1b"),
  "#c9c1ad",
] as const;
/** Work vans are nearly always white. */
const VAN_PAINT = [...Array<string>(6).fill("#efeeea"), "#b6b9bd", "#1e3154"] as const;
const SCOOTER_PAINT = ["#1c1e21", "#ecebe7", "#8f1d1b", "#b6b9bd", "#2b4f8a", "#5c6a3c"] as const;

/** Body length and width per kind (core's `VehicleKind::size`): where the wheels touch the ground. */
const FOOTPRINT: Readonly<Record<VehicleKind, readonly [number, number]>> = {
  Car: [4.2, 1.78],
  Van: [4.5, 1.86],
  Scooter: [1.85, 0.7],
};

/** FNV-1a of a string, in [0, 1). */
const unit = (text: string, salt: number): number => {
  const h = [...text].reduce((acc, ch) => Math.imul(acc ^ ch.charCodeAt(0), 16777619) >>> 0, (2166136261 ^ salt) >>> 0);
  return (Math.imul(h ^ (h >>> 15), 2246822507) >>> 0) / 4294967296;
};

const pick = <T>(list: readonly T[], u: number, fallback: T): T => list[Math.floor(u * list.length)] ?? fallback;

const modelOf = (v: Vehicle): VehicleModel => {
  switch (v.kind) {
    case "Car":
      return unit(v.id, 1) < 0.6 ? "Hatchback" : "Saloon";
    case "Van":
      return "Van";
    case "Scooter":
      return "Scooter";
  }
};

const paintOf = (v: Vehicle): string => {
  const u = unit(v.id, 2);
  switch (v.kind) {
    case "Car":
      return pick(CAR_PAINT, u, "#ecebe7");
    case "Van":
      return pick(VAN_PAINT, u, "#efeeea");
    case "Scooter":
      return pick(SCOOTER_PAINT, u, "#1c1e21");
  }
};

/** Where a vehicle stands: at the ground height of its centre (where core puts its roof from),
 * yawed to its heading and tilted to the slope between its ends and between its sides. */
const placement = (v: Vehicle, height: HeightField): THREE.Matrix4 => {
  const [x, y] = v.pos;
  const [length, width] = FOOTPRINT[v.kind];
  const fx = Math.cos(v.heading);
  const fy = Math.sin(v.heading);
  const at = (along: number, left: number): number => height(x + fx * along - fy * left, y + fy * along + fx * left);
  const pitch = Math.atan2(at(length / 2, 0) - at(-length / 2, 0), length);
  const roll = Math.atan2(at(0, width / 2) - at(0, -width / 2), width);
  // Model frame in three: front +x, left -z. Yaw about y, then pitch about the model's z (front
  // up), then roll about its x (left side up).
  const turn = new THREE.Quaternion()
    .setFromAxisAngle(new THREE.Vector3(0, 1, 0), v.heading)
    .multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), pitch))
    .multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), roll));
  return new THREE.Matrix4().compose(new THREE.Vector3(x, height(x, y), -y), turn, new THREE.Vector3(1, 1, 1));
};

/** Instances one tile's vehicles. The meshes share the model geometries and materials, so
 * releasing a tile only frees its instance buffers (`InstancedMesh.dispose`). */
export type Garage = (vehicles: readonly Vehicle[]) => readonly THREE.InstancedMesh[];

/** Creates the vehicle materials once; the returned function is called per tile. */
export const garage = (models: Models["vehicles"], height: HeightField): Garage => {
  const materials: Readonly<Record<string, THREE.Material>> = {
    // White, tinted per vehicle through the instance colour.
    Body: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.38, metalness: 0.2 }),
    Glass: new THREE.MeshStandardMaterial({ color: 0x161d24, roughness: 0.08, metalness: 0.5 }),
    Tyre: new THREE.MeshStandardMaterial({ color: 0x18181a, roughness: 0.92 }),
    Trim: new THREE.MeshStandardMaterial({ color: 0x1e1f21, roughness: 0.7 }),
    Light: new THREE.MeshStandardMaterial({ color: 0xd8dcdc, roughness: 0.15, metalness: 0.3 }),
    TailLight: new THREE.MeshStandardMaterial({ color: 0x8c1512, roughness: 0.3 }),
    // Alloy wheels (blender_vehicles.py).
    Rim: new THREE.MeshStandardMaterial({ color: 0xb4b8bc, roughness: 0.35, metalness: 0.6 }),
  };
  const fallback = materials["Trim"] ?? new THREE.MeshStandardMaterial();
  const white = new THREE.Color(1, 1, 1);

  return (vehicles) =>
    (["Hatchback", "Saloon", "Van", "Scooter"] as const).flatMap((model) => {
      const mine = vehicles.filter((v) => modelOf(v) === model);
      if (mine.length === 0) return [];
      const matrices = mine.map((v) => placement(v, height));
      const paints = mine.map((v) => new THREE.Color(paintOf(v)));
      const parts: Parts = models[model];
      return [...parts].map(([name, geometry]) => {
        const mesh = new THREE.InstancedMesh(geometry, materials[name] ?? fallback, mine.length);
        matrices.forEach((m, i) => {
          mesh.setMatrixAt(i, m);
          mesh.setColorAt(i, name === "Body" ? (paints[i] ?? white) : white);
        });
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        mesh.computeBoundingSphere();
        return mesh;
      });
    });
};
