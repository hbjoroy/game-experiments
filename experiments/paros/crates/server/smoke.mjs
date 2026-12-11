#!/usr/bin/env node
// Browser smoke test against a running paros_server (modelled on scripts/web-smoke.mjs, which
// serves a dist folder itself; this one only talks to the server you started).
//
//   cargo run --release -p paros_server &               # serves web/dist at :8080/paros/
//   node crates/server/smoke.mjs [url] [screenshot.png]
//
// Defaults: http://127.0.0.1:8080/paros/ and $TMPDIR/paros-server-smoke.png. Opens the page in
// headless Chromium, waits for the canvas and the first streamed tiles, and exits non-zero on page
// errors, console errors, failed requests or HTTP errors, or if no world file came from world/.
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const url = process.argv[2] ?? "http://127.0.0.1:8080/paros/";
const shot = process.argv[3] ?? join(tmpdir(), "paros-server-smoke.png");

const problems = [];
const world = [];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1024, height: 768 }, deviceScaleFactor: 1 });
page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
page.on("console", (m) => m.type() === "error" && problems.push(`console.error: ${m.text()}`));
page.on("requestfailed", (r) => problems.push(`request failed: ${r.url()} ${r.failure()?.errorText ?? ""}`));
page.on("response", (r) => {
  if (r.status() >= 400) problems.push(`${r.status()} ${r.url()}`);
  if (r.url().includes("/world/")) world.push(`${r.status()} ${new URL(r.url()).pathname.split("/").pop()}`);
});

await page.goto(url, { waitUntil: "load" });
// Software rendering (SwiftShader) is slow: allow the heavy scene time to start.
await page.waitForSelector("canvas", { timeout: 120_000 });
await page.waitForFunction(
  () => performance.getEntriesByType("resource").some((e) => /\/world\/c_.*\.json/.test(e.name)),
  undefined,
  { timeout: 120_000 },
).catch(() => problems.push("no tile (world/c_*.json) was requested within 2 minutes"));
await page.waitForTimeout(2000);
await page.screenshot({ path: shot, timeout: 120_000 });
await browser.close();

const tiles = world.filter((w) => / c_/.test(w)).length;
console.log(`world requests: ${world.length} (${tiles} tile files), e.g. ${world.slice(0, 4).join(", ")}`);
if (!world.some((w) => w.endsWith("manifest.json"))) problems.push("manifest.json was not requested");
if (problems.length > 0) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`ok: ${url} → ${shot}`);
