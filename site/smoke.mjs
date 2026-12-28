#!/usr/bin/env node
// Check the staged sites together, laid out as on games.bjoroy.me (portal at /, games at /<name>/).
//
//   site/build.sh portal && site/build.sh <game> ...   then   node site/smoke.mjs
//   node site/smoke.mjs https://games.bjoroy.me          check a running site instead
//
// Serves every site/out/*/html tree from one local server, opens the portal in headless Chromium,
// follows each game link, presses Space, and saves screenshots to site/out/smoke/. Exits non-zero
// on page errors, console errors, failed requests (404s), or a portal link with no staged game.
import { createServer } from "node:http";
import { existsSync, mkdirSync, readdirSync, statSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const out = new URL("./out/", import.meta.url).pathname;
const roots = readdirSync(out)
  .map((site) => join(out, site, "html"))
  .filter((dir) => existsSync(dir));
const mime = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".json": "application/json", ".png": "image/png" };

/** First staged file matching the URL path (directories serve index.html). */
const locate = (urlPath) =>
  roots
    .map((root) => join(root, normalize(decodeURIComponent(urlPath))))
    .map((p) => (existsSync(p) && statSync(p).isDirectory() ? join(p, "index.html") : p))
    .find((p) => existsSync(p) && statSync(p).isFile());

const server = createServer(async (req, res) => {
  const file = locate(new URL(req.url ?? "/", "http://x").pathname);
  if (file === undefined) return res.writeHead(404).end();
  res.writeHead(200, { "content-type": mime[extname(file)] ?? "application/octet-stream" });
  res.end(await readFile(file));
});

/** The API needs a database and an identity provider, so it is not running here. Games must cope. */
const expected = (url, local) => local && new URL(url, "http://x").pathname.startsWith("/api/");

const check = async (base, local) => {
  const shots = join(out, "smoke");
  mkdirSync(shots, { recursive: true });
  const problems = [];
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 900, height: 700 } });
  page.on("pageerror", (e) => problems.push(`page error at ${page.url()}: ${e}`));
  page.on("console", (m) => m.type() === "error" && !expected(m.location().url || "/", local) && problems.push(`console error at ${page.url()}: ${m.text()}`));
  page.on("response", (r) => r.status() >= 400 && !expected(r.url(), local) && problems.push(`${r.status()} ${r.url()}`));

  await page.goto(`${base}/`);
  await page.screenshot({ path: join(shots, "portal.png") });
  const links = await page.$$eval("a.card", (as) => as.map((a) => a.getAttribute("href") ?? ""));
  if (links.length === 0) problems.push("portal lists no games (is the portal staged?)");

  for (const link of links) {
    const name = link.replace(/^\.\//, "").replace(/\/$/, "");
    await page.goto(`${base}/`);
    await page.click(`a.card[href="${link}"]`);
    // 3D games can take a while to start under software rendering.
    const hasCanvas = await page.waitForSelector("canvas", { timeout: 60_000 }).then(() => true, () => false);
    await page.waitForTimeout(1500);
    await page.keyboard.press("Space");
    await page.waitForTimeout(1500);
    if (!hasCanvas) problems.push(`${name}: no <canvas> on ${page.url()} (game not staged?)`);
    await page.screenshot({ path: join(shots, `${name}.png`) });
    console.log(`${name}: ${page.url()} ${hasCanvas ? "ok" : "MISSING"}`);
  }

  await browser.close();
  if (problems.length > 0) {
    console.error(problems.join("\n"));
    process.exit(1);
  }
  console.log(`ok: ${base} portal + ${links.length} game(s), screenshots in ${shots}`);
};

const target = process.argv[2];
if (target !== undefined) {
  await check(target.replace(/\/$/, ""), false);
} else {
  server.listen(0, async () => {
    await check(`http://localhost:${server.address().port}`, true);
    server.close();
  });
}
