// Boats in the harbours (docs/spawn-area.md): moored rows and single boats read off aerial imagery
// and photos, placed by the converter clear of quays, piers and each other, and solid in the core,
// so they arrive with the tile they lie in like the parked vehicles. Each tile instances the Blender
// models (blender_boats.py) at its boats, scaled by length; the sheer band's colour (and on caiques
// the hull's and the wheelhouse's) is hashed from the boat's id, so a boat looks the same every time
// its tile loads. Afloat boats sit at sea level; hauled-out ones stand on a steel cradle.

import * as THREE from "three";
import { SEA_LEVEL, type Boat, type BoatKind } from "../types";
import type { Models, Parts } from "./models";
import type { HeightField } from "./terrain";

/** Hull length and draft per kind: BoatKind::hull in core, HULL in blender_boats.py. */
const HULL: Readonly<Record<BoatKind, { readonly length: number; readonly draft: number }>> = {
  Varka: { length: 5.5, draft: 0.4 },
  Caique: { length: 9.0, draft: 1.0 },
  Rib: { length: 6.0, draft: 0.35 },
  Yacht: { length: 13.0, draft: 2.0 },
  Cruiser: { length: 11.0, draft: 0.9 },
};
/** The cradle's height under the keel (core `CRADLE`). */
const CRADLE = 0.45;
const KINDS: readonly BoatKind[] = ["Varka", "Caique", "Rib", "Yacht", "Cruiser"];

/** Sheer bands seen in the harbour: island blue most of all, then red, green, yellow, turquoise. */
const BANDS = [
  ...Array<string>(5).fill("#1f5fa8"),
  ...Array<string>(2).fill("#2a7fc0"),
  ...Array<string>(2).fill("#a8302a"),
  "#2f7a4f",
  "#d6a72a",
  "#2b8f8f",
  "#1c2a44",
] as const;
/** Caiques: blue hulls and ochre wheelhouses occur as well as white (owner's photos). */
const CAIQUE_HULLS = ["#f1efe9", "#f1efe9", "#2a5ea8", "#1f4f8f"] as const;
const CAIQUE_CABINS = ["#c8902f", "#f1efe9", "#d9a441", "#2a5ea8"] as const;

const unit = (text: string, salt: number): number => {
  const h = [...text].reduce((acc, ch) => Math.imul(acc ^ ch.charCodeAt(0), 16777619) >>> 0, (2166136261 ^ salt) >>> 0);
  return (Math.imul(h ^ (h >>> 15), 2246822507) >>> 0) / 4294967296;
};
const pick = <T>(list: readonly T[], u: number, fallback: T): T => list[Math.floor(u * list.length)] ?? fallback;

const placement = (b: Boat, height: HeightField): { readonly hull: THREE.Matrix4; readonly cradle: THREE.Matrix4 | null } => {
  const [x, y] = b.pos;
  const s = b.length / HULL[b.kind].length;
  const turn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), b.heading);
  switch (b.berth) {
    case "Afloat":
      return { hull: new THREE.Matrix4().compose(new THREE.Vector3(x, SEA_LEVEL, -y), turn, new THREE.Vector3(s, s, s)), cradle: null };
    case "Ashore": {
      const keel = height(x, y) + CRADLE;
      return {
        hull: new THREE.Matrix4().compose(new THREE.Vector3(x, keel + HULL[b.kind].draft * s, -y), turn, new THREE.Vector3(s, s, s)),
        cradle: new THREE.Matrix4().compose(new THREE.Vector3(x, keel, -y), turn, new THREE.Vector3(s, 1, s)),
      };
    }
  }
};

export type Harbour = (boats: readonly Boat[]) => readonly THREE.InstancedMesh[];

/** Creates the boat materials once; the returned function is called per tile. */
export const harbour = (models: Models["boats"], height: HeightField): Harbour => {
  const materials: Readonly<Record<string, THREE.Material>> = {
    // White, tinted per boat through the instance colour.
    Hull: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35 }),
    Band: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.4 }),
    Antifoul: new THREE.MeshStandardMaterial({ color: 0x7a2a20, roughness: 0.9 }),
    Deck: new THREE.MeshStandardMaterial({ color: 0xd9d2c2, roughness: 0.8 }),
    Cabin: new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.6 }),
    Glass: new THREE.MeshStandardMaterial({ color: 0x18222c, roughness: 0.1, metalness: 0.5 }),
    Trim: new THREE.MeshStandardMaterial({ color: 0x2a2c30, roughness: 0.6, metalness: 0.3 }),
    Wood: new THREE.MeshStandardMaterial({ color: 0x7a5434, roughness: 0.85 }),
    Canvas: new THREE.MeshStandardMaterial({ color: 0xe8e2d2, roughness: 0.9 }),
    Tube: new THREE.MeshStandardMaterial({ color: 0x4a4f55, roughness: 0.7 }),
    Steel: new THREE.MeshStandardMaterial({ color: 0x5b5f64, roughness: 0.6, metalness: 0.4 }),
  };
  const fallback = materials["Trim"] ?? new THREE.MeshStandardMaterial();
  const white = new THREE.Color(1, 1, 1);
  const tint = (b: Boat, part: string): THREE.Color => {
    switch (part) {
      case "Band":
        return new THREE.Color(pick(BANDS, unit(b.id, 1), "#1f5fa8"));
      case "Hull":
        return b.kind === "Caique" ? new THREE.Color(pick(CAIQUE_HULLS, unit(b.id, 2), "#f1efe9")) : white;
      case "Cabin":
        return b.kind === "Caique" ? new THREE.Color(pick(CAIQUE_CABINS, unit(b.id, 3), "#c8902f")) : white;
      default:
        return white;
    }
  };
  const instanced = (parts: Parts, items: readonly { readonly boat: Boat; readonly matrix: THREE.Matrix4 }[]): THREE.InstancedMesh[] =>
    items.length === 0
      ? []
      : [...parts].map(([name, geometry]) => {
          const mesh = new THREE.InstancedMesh(geometry, materials[name] ?? fallback, items.length);
          items.forEach(({ boat, matrix }, i) => {
            mesh.setMatrixAt(i, matrix);
            mesh.setColorAt(i, tint(boat, name));
          });
          mesh.castShadow = true;
          mesh.receiveShadow = true;
          mesh.computeBoundingSphere();
          return mesh;
        });

  return (boats) => {
    const placed = boats.map((boat) => ({ boat, ...placement(boat, height) }));
    return [
      ...KINDS.flatMap((kind) => instanced(models[kind], placed.filter((p) => p.boat.kind === kind).map((p) => ({ boat: p.boat, matrix: p.hull })))),
      ...instanced(
        models.Cradle,
        placed.flatMap((p) => (p.cradle ? [{ boat: p.boat, matrix: p.cradle }] : [])),
      ),
    ];
  };
};
