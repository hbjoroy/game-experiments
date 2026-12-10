import { defineConfig } from "vite";

export default defineConfig({
  // Relative base so the build works from any sub-path (GitHub Pages, itch.io, Tauri).
  base: "./",
  // The shared models (props.glb, trees.glb) live in ../assets/export and are imported by URL. The
  // streamed world is not bundled: `npm run world` copies it to public/world/, which Vite serves
  // in dev and copies into dist/ as is, reachable at world/ beside the page.
  server: { fs: { allow: [".."] } },
  build: { target: "es2022", chunkSizeWarningLimit: 1500 }, // three.js alone is ~600 kB
});
