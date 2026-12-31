// The morning's errand as things you can see: the crate of bottles, empty or filled at the machine,
// and the six-pack from the mini-market. They stand in the kitchen (render/home.ts) and hang from the
// player's hand on the way (render/people.ts). What is where follows from the day's stage alone.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Stage } from "../types";

export type Supply = "Empties" | "Bottled" | "Filtered";

const SUPPLIES: readonly Supply[] = ["Empties", "Bottled", "Filtered"];

/** What the player is carrying home, or away from it. */
export const inHand = (stage: Stage): Supply | undefined => {
  if (stage.kind !== "Thirsty") return undefined;
  switch (stage.carrying.kind) {
    case "Nothing":
      return undefined;
    case "EmptyBottles":
      return "Empties";
    case "Water":
      return stage.carrying.source;
  }
};

/** What stands on the kitchen's worktop. */
export const inKitchen = (stage: Stage): Supply | undefined => {
  switch (stage.kind) {
    case "Thirsty": {
      const { carrying } = stage;
      const left = carrying.kind === "Nothing" || (carrying.kind === "Water" && carrying.source === "Bottled");
      return left ? "Empties" : undefined;
    }
    case "Evening":
    case "Night":
      return stage.water;
  }
};

/** Height of the handle above the bottom: where the hand goes, metres. */
export const GRIP = 0.35;

// Six bottles of a litre and a half, three by two.
const PITCH = 0.092;
const BOTTLES: readonly (readonly [number, number])[] = [-1, 0, 1].flatMap((i) => [-0.5, 0.5].map((j) => [i * PITCH, j * PITCH] as const));

const lathe = (points: readonly (readonly [number, number])[]): THREE.BufferGeometry =>
  new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), 14);

const box = (w: number, h: number, d: number, x: number, y: number, z: number): THREE.BufferGeometry =>
  new THREE.BoxGeometry(w, h, d).translate(x, y, z);

const six = (geometry: THREE.BufferGeometry): THREE.BufferGeometry =>
  mergeGeometries(BOTTLES.map(([x, z]) => geometry.clone().translate(x, 0, z)));

const bottle = lathe([[0, 0], [0.036, 0], [0.043, 0.012], [0.043, 0.09], [0.04, 0.1], [0.043, 0.11], [0.043, 0.2], [0.034, 0.24], [0.015, 0.275], [0.014, 0.29]]);
const contents = lathe([[0, 0.006], [0.038, 0.01], [0.0405, 0.09], [0.0405, 0.2], [0.03, 0.238], [0, 0.238]]);
const cap = new THREE.CylinderGeometry(0.0165, 0.0165, 0.02, 12).translate(0, 0.293, 0);
const label = new THREE.CylinderGeometry(0.0437, 0.0437, 0.062, 14, 1, true).translate(0, 0.155, 0);

/** A plastic crate with slatted sides and a bow over the top to carry it by. */
const crate = (): THREE.BufferGeometry => {
  const [w, d, wall] = [0.302, 0.208, 0.01];
  const rail = (y: number, h: number): readonly THREE.BufferGeometry[] =>
    [-1, 1].flatMap((side) => [box(w, h, wall, 0, y, (side * d) / 2), box(wall, h, d, (side * w) / 2, y, 0)]);
  const posts = [-1, 1].flatMap((i) => [-1, 1].map((j) => box(0.026, 0.19, 0.026, i * (w / 2 - 0.008), 0.095, j * (d / 2 - 0.008))));
  const bow = [box(0.02, 0.2, 0.012, -w / 2, 0.26, 0), box(0.02, 0.2, 0.012, w / 2, 0.26, 0), box(w + 0.02, 0.02, 0.026, 0, GRIP, 0)];
  return mergeGeometries([box(w, 0.012, d, 0, 0.006, 0), ...rail(0.03, 0.04), ...rail(0.1, 0.035), ...rail(0.17, 0.04), ...posts, ...bow]);
};

/** The strap over a six-pack. */
const strap = (): THREE.BufferGeometry =>
  mergeGeometries([
    box(0.12, 0.004, 0.028, 0, GRIP, 0),
    box(0.1, 0.004, 0.028, 0, 0, 0).rotateZ(0.72).translate(-0.096, GRIP - 0.033, 0),
    box(0.1, 0.004, 0.028, 0, 0, 0).rotateZ(-0.72).translate(0.096, GRIP - 0.033, 0),
  ]);

const plastic = (color: number, opacity: number): THREE.MeshStandardMaterial =>
  new THREE.MeshStandardMaterial({ color, roughness: 0.12, transparent: true, opacity, depthWrite: false });

/** The three things to carry, each with its bottom at the origin and its length along x. Only the
 * one last asked for is seen. */
export const createSupplies = (): { readonly object: THREE.Group; readonly show: (supply: Supply | undefined) => void } => {
  const clear = plastic(0xd9ecf2, 0.34);
  const wrap = plastic(0xf2f8fa, 0.2);
  const water = new THREE.MeshStandardMaterial({ color: 0x6db6d6, roughness: 0.1, transparent: true, opacity: 0.85 });
  const caps = new THREE.MeshStandardMaterial({ color: 0x1f5fae, roughness: 0.5 });
  const paper = new THREE.MeshStandardMaterial({ color: 0x2c7fc4, roughness: 0.6 });
  const crated = new THREE.MeshStandardMaterial({ color: 0xd9502e, roughness: 0.6 });
  const white = new THREE.MeshStandardMaterial({ color: 0xf4f4f0, roughness: 0.6 });
  const [bottles, filling, lids, labels, box6, band] = [six(bottle), six(contents), six(cap), six(label), crate(), strap()];
  const pack = new THREE.BoxGeometry(0.28, 0.225, 0.188).translate(0, 0.114, 0);

  const mesh = (geometry: THREE.BufferGeometry, material: THREE.Material): THREE.Mesh => {
    const m = new THREE.Mesh(geometry, material);
    m.castShadow = !material.transparent;
    m.receiveShadow = true;
    return m;
  };
  const parts: Readonly<Record<Supply, readonly THREE.Mesh[]>> = {
    Empties: [mesh(box6, crated), mesh(lids, caps), mesh(bottles, clear)],
    Filtered: [mesh(box6, crated), mesh(lids, caps), mesh(filling, water), mesh(bottles, clear)],
    Bottled: [mesh(lids, caps), mesh(labels, paper), mesh(band, white), mesh(filling, water), mesh(bottles, clear), mesh(pack, wrap)],
  };
  const object = new THREE.Group();
  const groups = SUPPLIES.map((supply) => {
    const g = new THREE.Group();
    g.add(...parts[supply]);
    g.visible = false;
    object.add(g);
    return [supply, g] as const;
  });
  return {
    object,
    show: (supply) => groups.forEach(([s, g]) => (g.visible = s === supply)),
  };
};
