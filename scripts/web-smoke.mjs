#!/usr/bin/env node
// Browser smoke test for a built web client (web/dist).
//
//   node scripts/web-smoke.mjs <dist-dir> <screenshot.png> [steps...]
//
// Serves <dist-dir> on a local port, opens it in headless Chromium (Playwright),
// runs the steps, saves a screenshot and exits non-zero on page errors / console errors.
// Steps: "press:Space", "down:ArrowRight", "up:ArrowRight", "wait:500", "shot:path.png".
// Default steps: press Space, wait 1000 ms.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize, resolve } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const [distArg, shotArg, ...stepArgs] = process.argv.slice(2);
if (!distArg || !shotArg) {
  console.error("usage: web-smoke.mjs <dist-dir> <screenshot.png> [steps...]");
  process.exit(2);
}
const dist = resolve(distArg);
const steps = stepArgs.length > 0 ? stepArgs : ["press:Space", "wait:1000"];

const mime = {
  ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".wasm": "application/wasm",
  ".png": "image/png", ".svg": "image/svg+xml", ".json": "application/json", ".glb": "model/gltf-binary",
  ".ogg": "audio/ogg", ".mp3": "audio/mpeg",
};

const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url ?? "/", "http://x").pathname));
  const file = join(dist, path.endsWith("/") ? `${path}index.html` : path);
  if (!file.startsWith(dist)) return void res.writeHead(403).end();
  try {
    const body = await readFile(file);
    res.writeHead(200, { "content-type": mime[extname(file)] ?? "application/octet-stream" }).end(body);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const url = `http://127.0.0.1:${server.address().port}/`;

const problems = [];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1024, height: 768 }, deviceScaleFactor: 1 });
page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
page.on("console", (m) => m.type() === "error" && problems.push(`console.error: ${m.text()}`));

await page.goto(url, { waitUntil: "load" });
// Software rendering (SwiftShader in CI/containers) can block the page for seconds per frame, so
// allow time for the first frames of a heavy 3D scene before declaring the page broken.
await page.waitForSelector("canvas", { timeout: 60_000 });
await page.waitForTimeout(500);

for (const step of steps) {
  const [op, arg = ""] = step.split(/:(.*)/s);
  switch (op) {
    case "press": await page.keyboard.press(arg); break;
    case "down": await page.keyboard.down(arg); break;
    case "up": await page.keyboard.up(arg); break;
    case "wait": await page.waitForTimeout(Number(arg)); break;
    case "shot": await page.screenshot({ path: arg }); break;
    default: problems.push(`unknown step ${step}`);
  }
}

// Software rendering (CI, cloud sessions) can take a while to present a frame of a big scene.
await page.screenshot({ path: shotArg, timeout: 120_000 });
await browser.close();
server.close();

if (problems.length > 0) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`ok: ${url} → ${shotArg}`);
