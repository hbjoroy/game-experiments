import { defineConfig } from "vite";

export default defineConfig({
  // Relative base so the build works from any sub-path (GitHub Pages, itch.io, Tauri).
  base: "./",
  // world.json lives in ../assets/export and is imported as raw text.
  server: { fs: { allow: [".."] } },
  build: { target: "es2022", chunkSizeWarningLimit: 1500 }, // three.js alone is ~600 kB
});
