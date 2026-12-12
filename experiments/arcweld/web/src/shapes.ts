import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

// Cosmetic detail is stable across resizes and independent of the simulation seed.
export const noise = (seed: number) => () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};

export const canvas = (w: number, h: number, draw: (c: CanvasRenderingContext2D) => void) => {
  const surface = document.createElement("canvas");
  surface.width = w;
  surface.height = h;
  const c = surface.getContext("2d");
  if (!c) throw Error("Cannot create texture");
  draw(c);
  const map = new T.CanvasTexture(surface);
  map.colorSpace = T.SRGBColorSpace;
  map.anisotropy = 4;
  return map;
};

const soft = canvas(128, 128, (c) => {
  const g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [at, opacity] of [
    [0, 1],
    [0.12, 0.76],
    [0.32, 0.32],
    [0.56, 0.1],
    [1, 0],
  ] as const)
    g.addColorStop(at, "rgba(255,255,255," + opacity + ")");
  c.fillStyle = g;
  c.fillRect(0, 0, 128, 128);
});

export const place = <O extends T.Object3D>(parent: T.Object3D, obj: O, x: number, y: number, z: number) => {
  parent.add(obj);
  obj.position.set(x, y, z);
  return obj;
};

export const light = (color: number) => new T.MeshBasicMaterial({ color });
export const metal = (color: number, shine = 35) =>
  new T.MeshPhongMaterial({ color, shininess: shine, specular: 0x536078 });
export const group = (p: T.Object3D, x = 0, y = 0, z = 0) => place(p, new T.Group(), x, y, z);
export const mesh = (
  p: T.Object3D,
  geometry: T.BufferGeometry,
  m: T.Material,
  x: number,
  y: number,
  z: number,
) => place(p, new T.Mesh(geometry, m), x, y, z);

const unit = new T.BoxGeometry();
const ball = new T.SphereGeometry(1, 24, 16);
export const box = (
  p: T.Object3D,
  m: T.Material,
  x: number,
  y: number,
  z: number,
  w: number,
  h: number,
  d: number,
  r = 0,
) => {
  const shape = mesh(p, r ? new RoundedBoxGeometry(w, h, d, 2, r) : unit, m, x, y, z);
  if (!r) shape.scale.set(w, h, d);
  return shape;
};
export const rod = (
  p: T.Object3D,
  m: T.Material,
  x: number,
  y: number,
  z: number,
  r: number,
  h: number,
  axis: "x" | "y" | "z" = "y",
  segments = 24,
) => {
  const shape = mesh(p, new T.CylinderGeometry(r, r, h, segments), m, x, y, z);
  if (axis === "x") shape.rotation.z = Math.PI / 2;
  if (axis === "z") shape.rotation.x = Math.PI / 2;
  return shape;
};
export const sphere = (p: T.Object3D, m: T.Material, x: number, y: number, z: number, r: number) => {
  const orb = mesh(p, ball, m, x, y, z);
  orb.scale.setScalar(r);
  return orb;
};
export const glow = (
  p: T.Object3D,
  color: number,
  x: number,
  y: number,
  z: number,
  size: number,
  opacity = 1,
) => {
  const flare = place(
    p,
    new T.Sprite(
      new T.SpriteMaterial({
        map: soft,
        color,
        transparent: true,
        depthWrite: false,
        blending: T.AdditiveBlending,
        opacity,
      }),
    ),
    x,
    y,
    z,
  );
  flare.scale.setScalar(size);
  return flare;
};
export const shadow = (p: T.Object3D, x: number, y: number, z: number, w: number, h: number) => {
  const card = mesh(
    p,
    new T.PlaneGeometry(w, h),
    new T.MeshBasicMaterial({
      color: 0x010307,
      map: soft,
      transparent: true,
      depthWrite: false,
      opacity: 1.0,
    }),
    x,
    y,
    z,
  );
  card.rotation.x = -Math.PI / 2;
  return card;
};

// Bake static assemblies once, keeping articulated groups and lights independent.
export const batch = (parent: T.Group) => {
  const batches = new Map<T.Material, T.BufferGeometry[]>();
  for (const item of [...parent.children]) {
    if (!(item instanceof T.Mesh) || !(item.material instanceof T.Material) || item.material.transparent)
      continue;
    item.updateMatrix();
    const original: T.BufferGeometry = item.geometry;
    const geo = original.index ? original.toNonIndexed() : original.clone();
    geo.applyMatrix4(item.matrix);
    const pieces = batches.get(item.material) ?? [];
    pieces.push(geo);
    batches.set(item.material, pieces);
    parent.remove(item);
  }
  for (const [mat, parts] of batches) {
    const geo = mergeGeometries(parts);
    if (geo) parent.add(new T.Mesh(geo, mat));
  }
};
