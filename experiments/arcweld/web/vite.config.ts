import { defineConfig } from "vite";

export default defineConfig({
  // Relative base so the build works from any sub-path (GitHub Pages, itch.io, Tauri).
  base: "./",
  build: { target: "es2022", chunkSizeWarningLimit: 1024 }, // three.js alone is ~600 kB
});
