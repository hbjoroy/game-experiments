// Land-surface heights from world.json, interpolated exactly like core's `World::land_height`.

import type { Elevation } from "../types";

export type HeightField = (x: number, y: number) => number;

export const heightField = (e: Elevation): HeightField => {
  const bytes = Uint8Array.from(atob(e.data), (c) => c.charCodeAt(0));
  const view = new DataView(bytes.buffer);
  const heights = Float32Array.from({ length: e.cols * e.rows }, (_, k) => e.offset + e.scale * view.getUint16(k * 2, true));
  const node = (c: number, r: number): number => heights[r * e.cols + c] ?? 0;
  return (x, y) => {
    const fx = Math.max(0, (x - e.origin[0]) / e.cell);
    const fy = Math.max(0, (y - e.origin[1]) / e.cell);
    const col = Math.min(Math.floor(fx), e.cols - 2);
    const row = Math.min(Math.floor(fy), e.rows - 2);
    const tx = Math.min(1, Math.max(0, fx - col));
    const ty = Math.min(1, Math.max(0, fy - row));
    const south = node(col, row) + (node(col + 1, row) - node(col, row)) * tx;
    const north = node(col, row + 1) + (node(col + 1, row + 1) - node(col, row + 1)) * tx;
    return south + (north - south) * ty;
  };
};
