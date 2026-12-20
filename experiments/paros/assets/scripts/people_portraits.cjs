// Takes the portraits shown on the title card's "who are you?" row: one square picture of each
// player choice, from the people gallery (web/people.html).
//
//   (cd web && npx vite --port 5199) &          # the gallery, served by the dev server
//   node assets/scripts/people_portraits.cjs    # writes assets/export/models/people/player-*.webp
//
// Needs Playwright with Chromium, and python3 with Pillow for the WebP conversion.
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const base = process.env.GALLERY ?? "http://localhost:5199/people.html";
const out = path.join(__dirname, "../export/models/people");
const SIZE = 256;

(async () => {
  const ids = fs.readdirSync(out).filter((f) => /^player-.*\.glb$/.test(f)).map((f) => f.slice(0, -4));
  const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const page = await browser.newPage({ viewport: { width: SIZE, height: SIZE }, deviceScaleFactor: 2 });
  for (const id of ids) {
    await page.goto(`${base}?only=${id}&d=1.5&cy=1.52&yaw=0.3&bare`);
    await page.waitForFunction(() => document.title.includes("ready"), null, { timeout: 120000 });
    const png = path.join(out, `${id}.png`);
    await page.screenshot({ path: png });
    execFileSync("python3", ["-c", "import sys; from PIL import Image; Image.open(sys.argv[1]).resize((256, 256), Image.LANCZOS).save(sys.argv[2], quality=82)", png, path.join(out, `${id}.webp`)]);
    fs.unlinkSync(png);
    console.log(`portrait: ${id}`);
  }
  await browser.close();
})();
