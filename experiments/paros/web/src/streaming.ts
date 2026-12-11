// Keeps the detailed town near a focus point (the player, or the town centre during the title
// fly-by) and the low-detail town everywhere else (docs/streaming.md, "Client"). Which tiles are
// loaded is device state and inherently mutable: it stays in this closure, as input.ts keeps the
// keyboard's, and the rest of the client sees one command per frame (`update`) and pure reads.
//
// A tile's life: Fetching (its JSON and .glb in flight) → Loaded (scene in the town, chunk in the
// core, far mesh hidden) → released (scene removed and freed, chunk dropped, far mesh shown).
// Tiles the manifest does not list are Empty: loaded into the core as "{}" with nothing to draw.

import * as THREE from "three";
import { parseBodies } from "./render/models";
import { trianglesOf, type ChunkScene, type Town } from "./render/town";
import { tileKey, type ChunkData, type Manifest, type TileId, type Vec2 } from "./types";
import { fetchChunk, type ChunkFiles } from "./world";

/** The part of the wasm `Game` this module drives. */
export type ChunkSink = {
  readonly load_chunk: (i: number, j: number, json: string) => void;
  readonly drop_chunk: (i: number, j: number) => void;
};

export type StreamingOptions = {
  /** Tiles in every direction around the focus kept detailed; released beyond `near + 1`. */
  readonly near: number;
  /** Most tiles with a detailed scene (loaded or in flight): the device memory budget. Must hold
   * the whole near window, `(2 near + 1)²`, or tiles would be evicted while still wanted. */
  readonly budget: number;
  /** Tiles fetched at once (two requests each). */
  readonly concurrency: number;
};

/** 5×5 tiles (640 m) near the player; 36 leaves room for 11 of the 24 in the hysteresis ring, so
 * walking back and forth along a tile edge does not refetch, yet memory stays bounded. */
export const DEFAULT_OPTIONS: StreamingOptions = { near: 2, budget: 36, concurrency: 3 };

/** Development readout (`window.__stream` in main.ts). */
export type StreamStats = {
  /** Tiles with a detailed scene in the town. */
  readonly loaded: number;
  readonly empty: number;
  readonly fetching: number;
  /** Triangles held for the town's buildings and trees: detailed tiles plus the far meshes shown. */
  readonly triangles: number;
  /** Geometries owned by the detailed tiles (freed on release; shared ones not counted). */
  readonly tileGeometries: number;
};

export type Streaming = {
  /** Call once per frame. `focus` gets the near window; each point in `keep` gets its 3×3 (e.g.
   * where the player will appear when the title card is dismissed). `now` in milliseconds. */
  readonly update: (focus: Vec2, keep: readonly Vec2[], now: number) => void;
  /** Whether the 3×3 tiles around `p` are loaded (the same test as the core's `ready_at`). */
  readonly holds: (p: Vec2) => boolean;
  /** Camera-blocking meshes of the loaded tiles. */
  readonly solids: () => readonly THREE.Object3D[];
  readonly animate: (time: number) => void;
  readonly stats: () => StreamStats;
};

type Tile =
  | { readonly kind: "Fetching"; readonly abort: AbortController }
  | { readonly kind: "Loaded"; readonly scene: ChunkScene }
  | { readonly kind: "Empty" }
  | { readonly kind: "Failed"; readonly retryAt: number };

type Slot = { readonly id: TileId; readonly tile: Tile; /** Last update that wanted it (LRU). */ readonly seen: number };

type Target = { readonly wanted: ReadonlyMap<string, TileId>; readonly distance: (t: TileId) => number };

const RETRY_MS = 3000;

const tileOf = (p: Vec2, size: number): TileId => ({ i: Math.floor(p[0] / size), j: Math.floor(p[1] / size) });

const square = (c: TileId, r: number): TileId[] =>
  Array.from({ length: (2 * r + 1) ** 2 }, (_, k) => ({ i: c.i - r + (k % (2 * r + 1)), j: c.j - r + Math.floor(k / (2 * r + 1)) }));

const chebyshev = (a: TileId, b: TileId): number => Math.max(Math.abs(a.i - b.i), Math.abs(a.j - b.j));

const isAbort = (err: unknown): boolean => err instanceof DOMException && err.name === "AbortError";

export const createStreaming = (manifest: Manifest, town: Town, game: ChunkSink, options: StreamingOptions = DEFAULT_OPTIONS): Streaming => {
  const size = manifest.tile;
  const farTriangles = new Map([...town.far].map(([key, object]) => [key, trianglesOf(object)] as const));

  // --- device state: everything mutable lives here ---
  const tiles = new Map<string, Slot>();
  let frame = 0;
  let solidsCache: readonly THREE.Object3D[] | null = null;
  /** What the latest `update` asked for. Kept so that a tile arriving starts the next fetch at
   * once: on a slow device frames can be far apart, and waiting for the next one would idle the
   * network. */
  let target: Target = { wanted: new Map(), distance: () => 0 };

  const setFar = (key: string, visible: boolean): void => {
    const far = town.far.get(key);
    if (far) far.visible = visible;
  };

  const fail = (id: TileId, abort: AbortController, err: unknown): void => {
    const key = tileKey(id);
    const slot = tiles.get(key);
    // Released meanwhile (an aborted fetch lands here too): nothing to record.
    if (slot?.tile.kind !== "Fetching" || slot.tile.abort !== abort || isAbort(err)) return;
    console.error(`tile ${key} failed to load; retrying`, err);
    tiles.set(key, { ...slot, tile: { kind: "Failed", retryAt: performance.now() + RETRY_MS } });
  };

  const arrive = async (id: TileId, abort: AbortController, files: ChunkFiles): Promise<void> => {
    const key = tileKey(id);
    const bodies = files.model ? await parseBodies(files.model) : null;
    const slot = tiles.get(key);
    if (slot?.tile.kind !== "Fetching" || slot.tile.abort !== abort) {
      bodies?.forEach((g) => g.dispose());
      return;
    }
    try {
      // The core first: it rejects a broken chunk and leaves its world unchanged.
      game.load_chunk(id.i, id.j, files.json);
      const scene = town.chunk(JSON.parse(files.json) as ChunkData, bodies);
      town.group.add(scene.group);
      setFar(key, false);
      tiles.set(key, { ...slot, tile: { kind: "Loaded", scene } });
      solidsCache = null;
    } catch (err) {
      bodies?.forEach((g) => g.dispose());
      fail(id, abort, err);
    }
  };

  const start = (id: TileId): void => {
    const key = tileKey(id);
    const entry = manifest.tiles[key];
    if (!entry) {
      game.load_chunk(id.i, id.j, "{}");
      tiles.set(key, { id, tile: { kind: "Empty" }, seen: frame });
      return;
    }
    const abort = new AbortController();
    tiles.set(key, { id, tile: { kind: "Fetching", abort }, seen: frame });
    fetchChunk(key, entry, abort.signal)
      .then((files) => arrive(id, abort, files))
      .catch((err: unknown) => fail(id, abort, err))
      .finally(() => fill(performance.now()));
  };

  const release = (key: string): void => {
    const slot = tiles.get(key);
    if (!slot) return;
    const { tile, id } = slot;
    switch (tile.kind) {
      case "Fetching":
        tile.abort.abort();
        break;
      case "Loaded":
        town.group.remove(tile.scene.group);
        tile.scene.dispose();
        game.drop_chunk(id.i, id.j);
        setFar(key, true);
        solidsCache = null;
        break;
      case "Empty":
        game.drop_chunk(id.i, id.j);
        break;
      case "Failed":
        break;
    }
    tiles.delete(key);
  };

  /** Tiles counted against the budget: those holding or about to hold a detailed scene. */
  const heavy = (): number => [...tiles.values()].filter((s) => s.tile.kind === "Fetching" || s.tile.kind === "Loaded").length;

  /** Starts fetching the nearest wanted tiles that are missing, while there is room. */
  const fill = (now: number): void => {
    const { wanted, distance } = target;
    const missing = [...wanted.values()]
      .filter((t) => {
        const slot = tiles.get(tileKey(t));
        return !slot || (slot.tile.kind === "Failed" && now >= slot.tile.retryAt);
      })
      .sort((a, b) => distance(a) - distance(b));
    missing.forEach((t) => {
      const listed = manifest.tiles[tileKey(t)] !== undefined;
      const inFlight = [...tiles.values()].filter((s) => s.tile.kind === "Fetching").length;
      if (listed && inFlight >= options.concurrency) return;
      if (listed && heavy() >= options.budget) {
        // Over budget: evict the least recently wanted detailed tile that is not wanted now.
        const victim = [...tiles.values()]
          .filter((s) => (s.tile.kind === "Loaded" || s.tile.kind === "Fetching") && !wanted.has(tileKey(s.id)))
          .sort((a, b) => a.seen - b.seen)[0];
        if (!victim) return;
        release(tileKey(victim.id));
      }
      start(t);
    });
  };

  const update = (focus: Vec2, keep: readonly Vec2[], now: number): void => {
    frame += 1;
    const centre = tileOf(focus, size);
    const anchors = keep.map((p) => tileOf(p, size));
    const points = [focus, ...keep];
    const retained = (t: TileId): boolean => chebyshev(t, centre) <= options.near + 1 || anchors.some((a) => chebyshev(t, a) <= 1);
    target = {
      wanted: new Map([...square(centre, options.near), ...anchors.flatMap((a) => square(a, 1))].map((t) => [tileKey(t), t] as const)),
      distance: (t) => Math.min(...points.map((p) => Math.hypot((t.i + 0.5) * size - p[0], (t.j + 0.5) * size - p[1]))),
    };

    // Release what is out of range (hysteresis: one tile beyond the near window).
    [...tiles.values()].filter((s) => !retained(s.id)).forEach((s) => release(tileKey(s.id)));
    // Stamp what is wanted (for the LRU budget), then fetch.
    target.wanted.forEach((_, key) => {
      const slot = tiles.get(key);
      if (slot) tiles.set(key, { ...slot, seen: frame });
    });
    fill(now);
  };

  const loadedScenes = (): ChunkScene[] => [...tiles.values()].flatMap((s) => (s.tile.kind === "Loaded" ? [s.tile.scene] : []));

  const holds = (p: Vec2): boolean =>
    square(tileOf(p, size), 1).every((t) => {
      const kind = tiles.get(tileKey(t))?.tile.kind;
      return kind === "Loaded" || kind === "Empty";
    });

  const solids = (): readonly THREE.Object3D[] => {
    solidsCache ??= loadedScenes().flatMap((s) => s.solids);
    return solidsCache;
  };

  const stats = (): StreamStats => {
    const count = (kind: Tile["kind"]): number => [...tiles.values()].filter((s) => s.tile.kind === kind).length;
    const detailed = loadedScenes().reduce((sum, s) => sum + s.triangles, 0);
    const far = [...town.far].reduce((sum, [key, o]) => sum + (o.visible ? (farTriangles.get(key) ?? 0) : 0), 0);
    const tileGeometries = loadedScenes().reduce((sum, s) => sum + s.geometries, 0);
    return { loaded: count("Loaded"), empty: count("Empty"), fetching: count("Fetching"), triangles: detailed + far, tileGeometries };
  };

  return { update, holds, solids, animate: (time) => loadedScenes().forEach((s) => s.animate(time)), stats };
};
