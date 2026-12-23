import { defineConfig } from "vite";

// One self-contained module, served as /api/client.js.
export default defineConfig({
  build: {
    target: "es2022",
    lib: { entry: "src/index.ts", formats: ["es"], fileName: () => "client.js" },
  },
});
