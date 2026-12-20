// The seafront's shops, tavernas, cafés and hotels (assets/source/seafront-businesses.json, names
// from OpenStreetMap and Overture Maps): streamed per tile like the barriers. Each shopfront is a
// glazed front with a door in the shop's colour, a sign board with its name, an awning (plain,
// striped or cream) or, for a taverna with room in front, a pergola with reed matting, and tables
// and chairs out to the road (never on it: the converter measured the terrace). Hotels get balcony
// railings on the upper floors. Covered terraces (the Little Green Rocket's reeds on white beams,
// the vine canopy over the Trata block's yard) come with their own tile.
//
// Draw calls stay low: a tile's fronts, furniture, awnings and terraces are merged into one
// vertex-coloured mesh, the glass into a second, and every sign into a third that reads one canvas
// atlas per tile. Visual only: the rules let you walk through all of it. In lite mode (phones) the
// furniture and the railings are left out.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Shopfront, ShopKind, Terrace, Vec2 } from "../types";

/** Generic signs, when a business has no name we may show. */
const GENERIC: Readonly<Record<ShopKind, string>> = {
  Taverna: "ΤΑΒΕΡΝΑ",
  Rental: "RENT A CAR · MOTO",
  Travel: "TRAVEL",
  Cafe: "ΚΑΦΕ",
  Shop: "ΚΑΤΑΣΤΗΜΑ",
  Supermarket: "SUPER MARKET",
  Hotel: "HOTEL",
  Bakery: "ΑΡΤΟΠΟΙΕΙΟ",
  Pharmacy: "ΦΑΡΜΑΚΕΙΟ",
  PostOffice: "ΕΛΤΑ",
  Kiosk: "ΠΕΡΙΠΤΕΡΟ",
  Bar: "BAR",
  Bank: "ΤΡΑΠΕΖΑ",
  IceCream: "GELATO",
};

const CREAM = "#efe6cf";
const WHITE = "#f2f0ea";
const REED = "#c9ad78";
const VINE = "#3d5a2a";
/** Waterfront terraces: yellow wooden chairs (owner's photos). */
const CHAIR = "#d8b13c";
const PLANTER = "#b0302a";
/** Sign atlas: one row per sign, the text drawn in a part as wide as the board's aspect so
 * letters keep their shape. */
const SIGN_ROW = 80;
const SIGN_W = 640;

type Piece = { readonly geometry: THREE.BufferGeometry; readonly colour: string };

const coloured = (g: THREE.BufferGeometry, colour: string): THREE.BufferGeometry => {
  const flatG = g.index ? g.toNonIndexed() : g;
  flatG.deleteAttribute("uv");
  const c = new THREE.Color(colour);
  const n = flatG.getAttribute("position").count;
  flatG.setAttribute("color", new THREE.BufferAttribute(Float32Array.from({ length: n * 3 }, (_, i) => [c.r, c.g, c.b][i % 3] ?? 1), 3));
  return flatG;
};

/** A box in a shopfront's frame: x out from the wall, y up, z along the wall. */
const box = (w: number, h: number, d: number, x: number, y: number, z: number, colour: string): Piece => ({
  geometry: new THREE.BoxGeometry(w, h, d).translate(x, y, z),
  colour,
});

const frameOf = (s: Shopfront): THREE.Matrix4 =>
  new THREE.Matrix4().compose(
    new THREE.Vector3(s.pos[0], s.z, -s.pos[1]),
    new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), s.facing),
    new THREE.Vector3(1, 1, 1),
  );

const SEATED: readonly ShopKind[] = ["Taverna", "Cafe", "Bar", "IceCream", "Bakery"];

/** Tables and chairs on the terrace in front: square white tables, yellow chairs either side. */
const furniture = (s: Shopfront): Piece[] => {
  const width = Math.max(s.width, 3);
  const rows = Math.max(1, Math.floor((s.terrace - 0.6) / 1.9));
  const cols = Math.max(1, Math.floor(width / 1.9));
  return Array.from({ length: rows * cols }, (_, k) => {
    const x = 1.2 + Math.floor(k / cols) * 1.9;
    const z = (k % cols - (cols - 1) / 2) * 1.9;
    return [
      box(0.75, 0.04, 0.75, x, 0.74, z, WHITE),
      box(0.06, 0.72, 0.06, x, 0.36, z, "#3a3d40"),
      ...[-1, 1].flatMap((side) => [
        box(0.42, 0.04, 0.42, x, 0.45, z + side * 0.62, CHAIR),
        box(0.42, 0.5, 0.04, x, 0.72, z + side * 0.82, CHAIR),
        box(0.04, 0.45, 0.4, x, 0.22, z + side * 0.62, "#8a6a3c"),
      ]),
    ];
  }).flat();
};

/** Sign board: centre height above the street and its height; the awning hangs below it. */
const SIGN_Y = 3.05;
const SIGN_H = 0.62;
const AWNING_TOP = SIGN_Y - SIGN_H / 2 - 0.04;
/** Front beam heights of a taverna's pergola: under reeds, and under a striped canvas. */
const PERGOLA_FRONT = 2.6;
const CANVAS_FRONT = 2.35;

/** A taverna with room in front has a pergola over its terrace instead of an awning. */
const covered = (s: Shopfront): boolean => s.kind === "Taverna" && s.terrace >= 2.5;

/** Where the sign board stands in the shop's frame (x out from the wall, y up): over the front,
 * or, under a pergola (whose roof would hide a sign on the wall from the road), on top of the
 * pergola's front beam, facing the road. */
const signAt = (s: Shopfront): { readonly x: number; readonly y: number } =>
  covered(s)
    ? { x: s.terrace - 0.02, y: (s.awning === "Stripes" ? CANVAS_FRONT + 0.1 : PERGOLA_FRONT + 0.1) + SIGN_H / 2 + 0.06 }
    : { x: 0.08, y: SIGN_Y };
const AWNING_DROP = 0.55;
const VALANCE = 0.32;
/** Stripes wide enough to read from across the road (about 1° at 35 m). */
const STRIPE = 0.6;

/** Colour of stripe `i` of `n` across a front: odd stripe counts keep both ends coloured. */
const stripeColour = (s: Shopfront, i: number): string =>
  s.awning === "Cream" ? CREAM : s.awning === "Stripes" ? (i % 2 === 0 ? s.colour : WHITE) : s.colour;
const stripeCount = (s: Shopfront, width: number): number => {
  const n = Math.max(5, Math.round(width / STRIPE));
  return s.awning === "Stripes" ? n + (n % 2 === 0 ? 1 : 0) : 1;
};

/** A sloping awning over the front, in stripes, plain colour or cream, with a valance in the same
 * stripes along its front edge (the part you read from the road). */
const awning = (s: Shopfront, depth: number): Piece[] => {
  const width = Math.max(1.8, s.width);
  const stripes = stripeCount(s, width);
  const w = width / stripes;
  return Array.from({ length: stripes }, (_, i): Piece[] => {
    const z = -width / 2 + w * (i + 0.5);
    const colour = stripeColour(s, i);
    const g = new THREE.PlaneGeometry(Math.hypot(depth, AWNING_DROP), w)
      .rotateX(-Math.PI / 2)
      .rotateZ(-Math.atan2(AWNING_DROP, depth))
      .translate(depth / 2, AWNING_TOP - AWNING_DROP / 2, z);
    return [{ geometry: g, colour }, box(0.02, VALANCE, w, depth, AWNING_TOP - AWNING_DROP - VALANCE / 2, z, colour)];
  }).flat();
};

/** A taverna's pergola over its terrace: white posts and beams under reed matting, or under a
 * striped canvas (with a striped valance) when the taverna's look is stripes (the Trata). */
const pergola = (s: Shopfront): Piece[] => {
  const width = Math.max(3, s.width);
  const d = s.terrace;
  const rafters = Math.max(2, Math.round(width / 1.2));
  const frame = (h: number): Piece[] => [
    ...[-1, 1].map((side) => box(0.12, h, 0.12, d - 0.1, h / 2, side * (width / 2 - 0.1), WHITE)),
    box(0.14, 0.16, width, d - 0.1, h + 0.02, 0, WHITE),
  ];
  if (s.awning === "Stripes") {
    // canvas from under the sign down to a lower front beam, pitched so it reads from the road,
    // with a deep striped valance along the front
    const front = CANVAS_FRONT;
    const drop = AWNING_TOP - front - 0.1;
    const stripes = stripeCount(s, width);
    const w = width / stripes;
    return [
      ...frame(front),
      ...Array.from({ length: stripes }, (_, i): Piece[] => {
        const z = -width / 2 + w * (i + 0.5);
        const colour = stripeColour(s, i);
        const g = new THREE.PlaneGeometry(Math.hypot(d, drop), w)
          .rotateX(-Math.PI / 2)
          .rotateZ(-Math.atan2(drop, d))
          .translate(d / 2, AWNING_TOP - drop / 2, z);
        return [{ geometry: g, colour }, box(0.03, VALANCE + 0.18, w, d + 0.02, front + 0.1 - (VALANCE + 0.18) / 2, z, colour)];
      }).flat(),
    ];
  }
  return [
    ...frame(PERGOLA_FRONT),
    ...Array.from({ length: rafters }, (_, i) => box(d, 0.1, 0.08, d / 2, 2.72, -width / 2 + (width * (i + 0.5)) / rafters, WHITE)),
    { geometry: new THREE.PlaneGeometry(d, width).rotateX(-Math.PI / 2).translate(d / 2, 2.79, 0), colour: REED },
  ];
};

/** Upper-floor balconies with railings across a hotel's front. */
const railings = (s: Shopfront): Piece[] => {
  // the first balcony slab sits above the sign board, never across it
  const first = SIGN_Y + SIGN_H / 2 + 0.25;
  const floors = Math.max(0, Math.floor((s.height - first - 0.2) / 3.1));
  const width = Math.max(2.4, s.width);
  return Array.from({ length: floors }, (_, f) => {
    const y = first + f * 3.1;
    return [
      box(0.9, 0.12, width, 0.45, y, 0, WHITE),
      box(0.05, 0.05, width, 0.88, y + 1.0, 0, WHITE),
      ...Array.from({ length: Math.floor(width / 0.15) }, (_, k) => box(0.025, 1.0, 0.025, 0.88, y + 0.5, -width / 2 + 0.075 + k * 0.15, WHITE)),
    ];
  }).flat();
};

/** The front itself: a glazed shopfront in a painted frame with a door, and the sign board's
 * backing. Glass is returned apart (its own material). */
const front = (s: Shopfront): { readonly pieces: Piece[]; readonly glass: THREE.BufferGeometry[] } => {
  const width = Math.max(1.8, s.width);
  const door = Math.min(1.1, width * 0.4);
  const pane = (width - door) / 2 - 0.12;
  const frame = s.kind === "Pharmacy" ? WHITE : s.colour;
  return {
    pieces: [
      box(0.1, 0.12, width, 0.05, 2.36, 0, frame),
      ...[-1, 1].map((side) => box(0.1, 2.4, 0.1, 0.05, 1.2, side * (width / 2 - 0.05), frame)),
      ...[-1, 1].map((side) => box(0.1, 2.3, 0.08, 0.05, 1.15, side * door / 2, frame)),
      box(0.06, 2.2, door - 0.1, 0.03, 1.1, 0, new THREE.Color(s.colour).multiplyScalar(0.6).getStyle()),
      ...[-1, 1].map((side) => box(0.1, 0.45, pane, 0.05, 0.22, side * (door / 2 + 0.06 + pane / 2), frame)),
      box(0.06, SIGN_H + 0.12, signWidth(s) + 0.12, signAt(s).x - 0.04, signAt(s).y, 0, "#3a3d40"),
      ...(s.kind === "Pharmacy"
        ? [box(0.12, 0.7, 0.22, 0.5, 3.0, width / 2 + 0.2, "#2fa84a"), box(0.12, 0.22, 0.7, 0.5, 3.0, width / 2 + 0.2, "#2fa84a")]
        : []),
    ],
    glass: [-1, 1].map((side) => new THREE.PlaneGeometry(pane, 1.75).rotateY(Math.PI / 2).translate(0.06, 1.33, side * (door / 2 + 0.06 + pane / 2))),
  };
};

const signWidth = (s: Shopfront): number => Math.min(Math.max(1.8, s.width), 4.2);
/** Pixels of an atlas row the board of width `w` shows. */
const signPixels = (w: number): number => Math.min(SIGN_W, Math.round((SIGN_ROW * w) / SIGN_H));

const signAtlas = (signs: readonly { readonly text: string; readonly colour: string; readonly width: number }[]): THREE.CanvasTexture => {
  const canvas = document.createElement("canvas");
  canvas.width = SIGN_W;
  canvas.height = SIGN_ROW * Math.max(1, signs.length);
  const ctx = canvas.getContext("2d");
  if (ctx)
    signs.forEach(({ text, colour, width }, i) => {
      const light = new THREE.Color(colour).getHSL({ h: 0, s: 0, l: 0 }, THREE.SRGBColorSpace).l > 0.55;
      const y = i * SIGN_ROW;
      const px = signPixels(width);
      ctx.fillStyle = colour;
      ctx.fillRect(0, y, px, SIGN_ROW);
      ctx.strokeStyle = light ? "#5a3c20" : "#f4f1e8";
      ctx.lineWidth = 4;
      ctx.strokeRect(5, y + 5, px - 10, SIGN_ROW - 10);
      ctx.fillStyle = light ? "#2a1d10" : "#ffffff";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      // as tall as the board allows (caps about 60 % of it), narrower only when the name is long;
      // sans-serif bold reads best from the road and every system font has the Greek glyphs
      const family = `"Helvetica Neue", Arial, "Noto Sans", "DejaVu Sans", sans-serif`;
      const base = 50;
      ctx.font = `bold ${base}px ${family}`;
      const fit = Math.min(base, Math.floor((base * (px - 26)) / Math.max(1, ctx.measureText(text).width)));
      ctx.font = `bold ${Math.max(18, fit)}px ${family}`;
      ctx.fillText(text, px / 2, y + SIGN_ROW / 2 + 2, px - 26);
    });
  const t = new THREE.CanvasTexture(canvas);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
};

const inside = (poly: readonly Vec2[], x: number, y: number): boolean =>
  poly.reduce((odd, a, i) => {
    const b = poly[(i + 1) % poly.length] ?? a;
    return (a[1] > y) !== (b[1] > y) && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0] ? !odd : odd;
  }, false);

/** A covered terrace in world coordinates (three: x, y up, -north). */
const terrace = (t: Terrace, lite: boolean): Piece[] => {
  const poly = t.polygon;
  const top = t.z + t.height;
  const at = (p: Vec2, y: number, w: number, h: number, d: number, colour: string): Piece => box(w, h, d, p[0], y, -p[1], colour);
  const roofShape = new THREE.Shape(poly.map(([x, y]) => new THREE.Vector2(x, y)));
  const roof = new THREE.ShapeGeometry(roofShape).rotateX(-Math.PI / 2).translate(0, top + 0.08, 0);
  const edges = poly.map((a, i) => [a, poly[(i + 1) % poly.length] ?? a] as const);
  const beam = (a: Vec2, b: Vec2, y: number, w: number, h: number, colour: string): Piece => {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const g = new THREE.BoxGeometry(len, h, w)
      .rotateY(Math.atan2(b[1] - a[1], b[0] - a[0]))
      .translate((a[0] + b[0]) / 2, y, -(a[1] + b[1]) / 2);
    return { geometry: g, colour };
  };
  const posts = edges.flatMap(([a, b]) => {
    const n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 3.2));
    return Array.from({ length: n }, (_, k) => [a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n] as const);
  });
  const xs = poly.map((p) => p[0]);
  const ys = poly.map((p) => p[1]);
  const grid = Array.from({ length: Math.ceil((Math.max(...xs) - Math.min(...xs)) / 2.3) }, (_, i) =>
    Array.from({ length: Math.ceil((Math.max(...ys) - Math.min(...ys)) / 2.3) }, (_, j) => [Math.min(...xs) + 1.4 + i * 2.3, Math.min(...ys) + 1.4 + j * 2.3] as const),
  )
    .flat()
    .filter(([x, y]) => [[0, 0], [0.9, 0.9], [-0.9, -0.9], [0.9, -0.9], [-0.9, 0.9]].every(([dx, dy]) => inside(poly, x + (dx ?? 0), y + (dy ?? 0))));
  switch (t.style) {
    case "Reeds":
      return [
        { geometry: roof, colour: REED },
        ...posts.map((p) => at(p, t.z + t.height / 2, 0.14, t.height, 0.14, WHITE)),
        ...edges.map(([a, b]) => beam(a, b, top, 0.14, 0.16, WHITE)),
        // reed screens on the sides, low, with the corners left open as ways in
        ...edges.map(([a, b]) => beam([a[0] + (b[0] - a[0]) * 0.15, a[1] + (b[1] - a[1]) * 0.15], [a[0] + (b[0] - a[0]) * 0.85, a[1] + (b[1] - a[1]) * 0.85], t.z + 0.65, 0.05, 1.3, REED)),
        ...poly.map((p) => at(p, t.z + 0.3, 0.6, 0.6, 0.6, PLANTER)),
        ...(lite
          ? []
          : grid.flatMap(([x, y]) => [
              at([x, y], t.z + 0.74, 0.8, 0.04, 0.8, WHITE),
              at([x, y], t.z + 0.36, 0.06, 0.72, 0.06, "#3a3d40"),
              ...[-1, 1].flatMap((s) => [at([x + s * 0.62, y], t.z + 0.45, 0.42, 0.04, 0.42, "#6d9fa6"), at([x + s * 0.82, y], t.z + 0.72, 0.04, 0.5, 0.42, "#6d9fa6")]),
            ])),
      ];
    case "Vine":
      return [
        { geometry: roof, colour: VINE },
        { geometry: new THREE.ShapeGeometry(roofShape).rotateX(-Math.PI / 2).translate(0, top + 0.3, 0), colour: "#4d6b34" },
        ...posts.map((p) => at(p, t.z + t.height / 2, 0.12, t.height, 0.12, "#6a5238")),
        ...edges.map(([a, b]) => beam(a, b, top, 0.1, 0.12, "#6a5238")),
      ];
  }
};

export type ShopMaterials = { readonly painted: THREE.Material; readonly glass: THREE.Material };

export const shopMaterials = (): ShopMaterials => ({
  painted: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.75, side: THREE.DoubleSide }),
  glass: new THREE.MeshStandardMaterial({ color: 0x22303a, roughness: 0.08, metalness: 0.4 }),
});

/** One tile's shopfronts and covered terraces: three meshes at most. The caller disposes the
 * geometries and the sign material (its atlas is this tile's alone). */
export const shopMeshes = (
  shops: readonly Shopfront[],
  terraces: readonly Terrace[],
  materials: ShopMaterials,
  lite: boolean,
): readonly THREE.Mesh[] => {
  if (shops.length === 0 && terraces.length === 0) return [];
  const pieces = shops.flatMap((s) => {
    const f = frameOf(s);
    const seated = SEATED.includes(s.kind) && s.terrace > 0;
    const own: Piece[] = [
      ...front(s).pieces,
      ...(covered(s) ? pergola(s) : s.awning === "None" ? [] : awning(s, Math.min(1.5, seated ? s.terrace : 1.2))),
      ...(seated && !lite ? furniture(s) : []),
      ...(s.kind === "Hotel" && !lite ? railings(s) : []),
    ];
    return own.map((p) => ({ geometry: p.geometry.applyMatrix4(f), colour: p.colour }));
  });
  const all = [...pieces, ...terraces.flatMap((t) => terrace(t, lite))];
  const meshes: THREE.Mesh[] = [];
  const merged = all.length > 0 ? mergeGeometries(all.map((p) => coloured(p.geometry, p.colour))) : null;
  if (merged) meshes.push(new THREE.Mesh(merged, materials.painted));
  const glass = shops.flatMap((s) => front(s).glass.map((g) => g.applyMatrix4(frameOf(s))));
  const glassMerged = glass.length > 0 ? mergeGeometries(glass.map((g) => (g.deleteAttribute("uv"), g.toNonIndexed()))) : null;
  if (glassMerged) meshes.push(new THREE.Mesh(glassMerged, materials.glass));
  if (shops.length > 0) {
    const signs = shops.map((s) => ({ text: s.name ?? GENERIC[s.kind], colour: s.kind === "Pharmacy" ? "#2a8a3e" : s.colour, width: signWidth(s) }));
    const atlas = signAtlas(signs);
    const rows = signs.length;
    const boards = shops.map((s, i) => {
      const w = signWidth(s);
      const at = signAt(s);
      const g = new THREE.PlaneGeometry(w, SIGN_H).rotateY(Math.PI / 2).translate(at.x + 0.04, at.y, 0);
      const uv = g.getAttribute("uv");
      const u = signPixels(w) / SIGN_W;
      Array.from({ length: uv.count }, (_, k) => {
        uv.setX(k, uv.getX(k) * u);
        uv.setY(k, 1 - (i + 1 - uv.getY(k)) / rows);
      });
      return g.applyMatrix4(frameOf(s)).toNonIndexed();
    });
    const signGeometry = mergeGeometries(boards);
    // a little self-lit so a sign in the shade of its own awning or the street still reads
    const signMaterial = new THREE.MeshStandardMaterial({ map: atlas, roughness: 0.6, emissive: 0xffffff, emissiveMap: atlas, emissiveIntensity: 0.35 });
    if (signGeometry) meshes.push(new THREE.Mesh(signGeometry, signMaterial));
  }
  meshes.forEach((m) => {
    m.castShadow = true;
    m.receiveShadow = true;
  });
  return meshes;
};
