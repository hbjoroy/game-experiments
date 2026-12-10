// The town's server as the client sees it (docs/streaming.md): static files under world/ beside
// the page for now, a Rust service later. Nothing here assumes the files never change: the
// manifest is always revalidated, and every other file is requested by its content hash, so a new
// deploy is picked up at once and an unchanged file can come straight from the cache.

import type { BaseData, Manifest } from "./types";

const ROOT = "world/";

const get = async (file: string, init?: RequestInit): Promise<Response> => {
  const res = await fetch(`${ROOT}${file}`, init);
  if (!res.ok) throw new Error(`${ROOT}${file}: HTTP ${res.status}`);
  return res;
};

const hashed = (file: string, hash: string, signal?: AbortSignal): Promise<Response> =>
  get(`${file}?v=${hash}`, signal ? { signal } : undefined);

export const fetchManifest = async (): Promise<Manifest> =>
  (await (await get("manifest.json", { cache: "no-cache" })).json()) as Manifest;

/** What every device holds: base.json (as text for the wasm core, and parsed for the renderer),
 * the minimap's building layer and the low-detail town. */
export type Base = {
  readonly text: string;
  readonly data: BaseData;
  readonly map: ImageBitmap;
  readonly far: ArrayBuffer;
};

export const fetchBase = async (manifest: Manifest): Promise<Base> => {
  const [text, map, far] = await Promise.all([
    hashed("base.json", manifest.base).then((r) => r.text()),
    hashed("map.png", manifest.map)
      .then((r) => r.blob())
      .then((b) => createImageBitmap(b)),
    hashed("far.glb", manifest.far).then((r) => r.arrayBuffer()),
  ]);
  return { text, data: JSON.parse(text) as BaseData, map, far };
};

/** One tile's files: the chunk JSON as text (the core parses it) and its house bodies, if any. */
export type ChunkFiles = { readonly json: string; readonly model: ArrayBuffer | null };

/** A tile listed in the manifest (an unlisted tile is empty and needs no request). */
export const fetchChunk = async (
  key: string,
  entry: Manifest["tiles"][string],
  signal: AbortSignal,
): Promise<ChunkFiles> => {
  const [json, model] = await Promise.all([
    hashed(`c_${key}.json`, entry.data, signal).then((r) => r.text()),
    entry.model === null ? Promise.resolve(null) : hashed(`c_${key}.glb`, entry.model, signal).then((r) => r.arrayBuffer()),
  ]);
  return { json, model };
};
