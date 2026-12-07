// Storefronts of real Parikia businesses (see the README's Businesses section for sources).
// Each hangs on the building wall the converter chose: a painted sign with the name, a door, an
// awning for the cafés, bars and shops, and what spills out of the door in photos of the town:
// tables and chairs, wine barrels, a postcard rack, a sandwich board, rental cars. Visual only:
// core treats a business as a place to discover, and you walk through its tables.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Business, BusinessKind, Furniture, Place } from "../types";
import type { HeightField } from "./terrain";

type Part = { readonly geometry: THREE.BufferGeometry; readonly material: Look };
type Look = "chair" | "tabletop" | "trim" | "paint" | "wood" | "metal" | "white" | "door" | "cloth" | "glass" | "barrel" | "tyre" | "carWhite" | "carRed";

const SIGN_HEIGHT = 2.75;
const AWNING_TOP = 2.45;

const box = (w: number, h: number, d: number, x: number, y: number, z: number): THREE.BufferGeometry =>
  new THREE.BoxGeometry(w, h, d).translate(x, y, z);

const cylinder = (r: number, h: number, x: number, y: number, z: number, sides = 10): THREE.BufferGeometry =>
  new THREE.CylinderGeometry(r, r, h, sides).translate(x, y, z);

// --- props, in the storefront's frame: x out from the wall, y up, z along the wall -------------

/** A café table with two chairs, centred at (x, z). */
const tableSet = (x: number, z: number): Part[] => [
  { geometry: cylinder(0.36, 0.04, x, 0.74, z, 14), material: "tabletop" },
  { geometry: cylinder(0.03, 0.72, x, 0.37, z, 6), material: "metal" },
  ...[-1, 1].flatMap((side): Part[] => {
    const cz = z + side * 0.62;
    return [
      { geometry: box(0.42, 0.04, 0.42, x, 0.45, cz), material: "chair" },
      { geometry: box(0.42, 0.45, 0.04, x, 0.7, cz + side * 0.2), material: "chair" },
      ...[-0.18, 0.18].flatMap((dx) =>
        [-0.18, 0.18].map((dz): Part => ({ geometry: box(0.03, 0.45, 0.03, x + dx, 0.22, cz + dz), material: "wood" })),
      ),
    ];
  }),
];

const tables = (count: number, width: number): Part[] =>
  Array.from({ length: count }, (_, i) => tableSet(1.7 + (i % 2) * 1.3, (i - (count - 1) / 2) * Math.min(1.8, width / count + 0.6))).flat();

const barrels = (width: number): Part[] =>
  [-1, 1].flatMap((side): Part[] => [
    { geometry: cylinder(0.32, 0.9, 0.5, 0.45, side * (width / 2 - 0.2), 12), material: "barrel" },
    { geometry: cylinder(0.335, 0.05, 0.5, 0.2, side * (width / 2 - 0.2), 12), material: "metal" },
    { geometry: cylinder(0.335, 0.05, 0.5, 0.7, side * (width / 2 - 0.2), 12), material: "metal" },
  ]);

const rack = (width: number): Part[] => [
  { geometry: cylinder(0.025, 1.6, 0.6, 0.8, width / 2 - 0.3, 6), material: "metal" },
  ...[0.5, 0.9, 1.3].map((y): Part => ({ geometry: box(0.3, 0.32, 0.4, 0.6, y, width / 2 - 0.3), material: "cloth" })),
  { geometry: box(0.5, 0.05, 1.0, 0.45, 0.9, -width / 2 + 0.7), material: "wood" },
  { geometry: box(0.4, 0.12, 0.9, 0.45, 0.98, -width / 2 + 0.7), material: "cloth" },
];

/** An A-frame sandwich board by the door. */
const board = (z: number): Part[] => [
  { geometry: box(0.03, 0.9, 0.55, 1.0, 0.45, z), material: "paint" },
  { geometry: box(0.5, 0.03, 0.5, 1.0, 0.02, z), material: "metal" },
];

/** A small rental hatchback, nose along +z: a body, a glasshouse and a roof. */
const car = (x: number, z: number, paint: Look): Part[] => [
  { geometry: box(1.6, 0.55, 3.5, x, 0.58, z), material: paint },
  { geometry: box(1.42, 0.48, 2.0, x, 1.1, z - 0.3), material: "glass" },
  { geometry: box(1.46, 0.07, 1.85, x, 1.37, z - 0.35), material: paint },
  { geometry: box(1.62, 0.12, 3.55, x, 0.36, z), material: "metal" },
  ...[-1, 1].flatMap((sx) =>
    [-1.1, 1.1].map((dz): Part => ({
      geometry: new THREE.CylinderGeometry(0.31, 0.31, 0.22, 14).rotateZ(Math.PI / 2).translate(x + sx * 0.72, 0.31, z + dz),
      material: "tyre",
    })),
  ),
];

const SPILL: Readonly<Record<BusinessKind, (width: number) => Part[]>> = {
  Restaurant: (w) => tables(4, w),
  Cafe: (w) => tables(3, w),
  Bar: (w) => [...tables(2, w), ...board(-w / 2 - 0.3)],
  IceCream: (w) => [...tables(2, w), ...board(w / 2 + 0.3)],
  WineShop: (w) => barrels(w),
  Shop: (w) => rack(w),
  CarRental: () => [...car(3.4, -2.2, "carWhite"), ...car(3.4, 2.2, "carRed")],
  TravelAgency: (w) => board(w / 2 + 0.3),
};

const AWNING: Readonly<Record<BusinessKind, boolean>> = {
  Restaurant: true,
  Cafe: true,
  Bar: true,
  IceCream: true,
  WineShop: false,
  Shop: true,
  CarRental: false,
  TravelAgency: true,
};

// --- textures ----------------------------------------------------------------------------------

const canvasTexture = (w: number, h: number, draw: (ctx: CanvasRenderingContext2D) => void): THREE.CanvasTexture => {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (ctx) draw(ctx);
  const t = new THREE.CanvasTexture(canvas);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
};

const light = (colour: string): boolean => new THREE.Color(colour).getHSL({ h: 0, s: 0, l: 0 }, THREE.SRGBColorSpace).l > 0.6;

/** The painted name board: the business colour with the name in white (dark on pale boards). */
const signTexture = (name: string, colour: string): THREE.CanvasTexture =>
  canvasTexture(512, 128, (ctx) => {
    ctx.fillStyle = colour;
    ctx.fillRect(0, 0, 512, 128);
    ctx.strokeStyle = light(colour) ? "#6b4a2a" : "#f4f1e8";
    ctx.lineWidth = 6;
    ctx.strokeRect(10, 10, 492, 108);
    ctx.fillStyle = light(colour) ? "#5a3a1e" : "#fbf8f0";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const size = Math.min(64, Math.floor(900 / Math.max(6, name.length)));
    ctx.font = `600 ${size}px Georgia, "Times New Roman", serif`;
    ctx.fillText(name, 256, 66, 470);
  });

/** Striped canvas awning in the business colour and off-white. */
const awningTexture = (colour: string): THREE.CanvasTexture =>
  canvasTexture(128, 32, (ctx) => {
    Array.from({ length: 8 }, (_, i) => {
      ctx.fillStyle = i % 2 === 0 ? colour : "#f2eee4";
      ctx.fillRect(i * 16, 0, 16, 32);
    });
  });

// --- assembly ----------------------------------------------------------------------------------

const looks = (colour: string, furniture: Furniture | undefined): Readonly<Record<Look, THREE.Material>> => ({
  chair: new THREE.MeshStandardMaterial({ color: furniture?.chairs ?? colour, roughness: 0.7 }),
  tabletop: new THREE.MeshStandardMaterial({ color: furniture?.tables ?? 0xf0eee8, roughness: 0.6 }),
  trim: new THREE.MeshStandardMaterial({ color: furniture?.trim ?? 0xf0eee8, roughness: 0.6 }),
  paint: new THREE.MeshStandardMaterial({ color: colour, roughness: 0.7 }),
  wood: new THREE.MeshStandardMaterial({ color: 0x7a5a3c, roughness: 0.9 }),
  metal: new THREE.MeshStandardMaterial({ color: 0x3a3d40, roughness: 0.5, metalness: 0.6 }),
  white: new THREE.MeshStandardMaterial({ color: 0xf0eee8, roughness: 0.6 }),
  door: new THREE.MeshStandardMaterial({ color: furniture?.door ?? new THREE.Color(colour).multiplyScalar(0.55), roughness: 0.7 }),
  cloth: new THREE.MeshStandardMaterial({ color: 0xd8c9a8, roughness: 0.95 }),
  glass: new THREE.MeshStandardMaterial({ color: 0x24313a, roughness: 0.15, metalness: 0.3 }),
  barrel: new THREE.MeshStandardMaterial({ color: 0x6b4428, roughness: 0.85 }),
  tyre: new THREE.MeshStandardMaterial({ color: 0x1c1c1c, roughness: 0.9 }),
  carWhite: new THREE.MeshStandardMaterial({ color: 0xeeeeea, roughness: 0.35, metalness: 0.2 }),
  carRed: new THREE.MeshStandardMaterial({ color: 0xb02a25, roughness: 0.35, metalness: 0.2 }),
});

const storefront = (place: Place, business: Business, height: HeightField): THREE.Group => {
  const { front, colour, kind } = business;
  const [x, y] = front.pos;
  const out = [Math.cos(front.facing), Math.sin(front.facing)] as const;
  // Stand on the street just outside the wall: the wall's own base may be up a slope.
  const floor = height(x + out[0] * 1.2, y + out[1] * 1.2);
  const width = Math.max(2.4, front.width);
  const look = looks(colour, business.furniture);
  const awning = business.furniture?.awning;
  const hasAwning = awning === undefined ? AWNING[kind] : awning === "Striped";

  const parts: Part[] = [
    { geometry: box(0.08, 2.15, 1.1, 0.04, 1.07, 0), material: "door" },
    { geometry: box(0.1, 0.08, 1.3, 0.06, 2.2, 0), material: "trim" },
    { geometry: box(0.1, 2.2, 0.08, 0.06, 1.1, -0.61), material: "trim" },
    { geometry: box(0.1, 2.2, 0.08, 0.06, 1.1, 0.61), material: "trim" },
    ...SPILL[kind](width),
  ];
  const byLook = new Map<Look, THREE.BufferGeometry[]>();
  parts.forEach((p) => byLook.set(p.material, [...(byLook.get(p.material) ?? []), p.geometry.toNonIndexed()]));
  const group = new THREE.Group();
  byLook.forEach((geometries, key) => {
    const merged = mergeGeometries(geometries.map((g) => (g.deleteAttribute("uv"), g)));
    if (merged) {
      const mesh = new THREE.Mesh(merged, look[key]);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      group.add(mesh);
    }
  });

  // The name board, facing out from the wall.
  const sign = new THREE.Mesh(
    new THREE.PlaneGeometry(Math.min(width, 3.6), 0.62).rotateY(Math.PI / 2),
    new THREE.MeshStandardMaterial({ map: signTexture(place.name, colour), roughness: 0.6 }),
  );
  sign.position.set(0.07, SIGN_HEIGHT + (hasAwning ? 0.15 : 0), 0);
  group.add(sign);

  if (hasAwning) {
    // A sloping canvas awning above the door, 1.3 m deep.
    const depth = 1.3;
    const drop = 0.4;
    // Plane: width along the wall (z), depth out from it (x), tilted down towards the street.
    const cloth = new THREE.PlaneGeometry(width, Math.hypot(depth, drop))
      .rotateX(-Math.PI / 2)
      .rotateY(Math.PI / 2)
      .rotateZ(-Math.atan2(drop, depth));
    const awning = new THREE.Mesh(
      cloth,
      new THREE.MeshStandardMaterial({ map: awningTexture(colour), roughness: 0.9, side: THREE.DoubleSide }),
    );
    awning.position.set(depth / 2, AWNING_TOP - drop / 2, 0);
    awning.castShadow = true;
    group.add(awning);
  }

  group.position.set(x, floor, -y);
  group.rotation.y = front.facing;
  group.name = `business:${place.id}`;
  return group;
};

export const businesses = (places: readonly Place[], height: HeightField): THREE.Group => {
  const group = new THREE.Group();
  places.forEach((p) => {
    if (p.business) group.add(storefront(p, p.business, height));
  });
  return group;
};
