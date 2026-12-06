// Renders the games.bjoroy.me landing page from site/games.json. No dependencies.
// Usage: node site/portal/build.mjs <games.json> <out-dir>
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const escape = (text) =>
  String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const card = (game) => `
      <li>
        <a class="card" href="./${escape(game.name)}/">
          <h2>${escape(game.title)}</h2>
          <p>${escape(game.blurb)}</p>
          <p class="controls">${escape(game.controls ?? "")}</p>
          <span class="play">Play ▸</span>
        </a>
      </li>`;

/** Pure: catalogue in, HTML out. */
export const renderPortal = (catalogue) => `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Games · ${escape(catalogue.host)}</title>
    <meta name="description" content="Small browser games and experiments." />
    <style>
      :root { color-scheme: dark; --bg: #0b0b14; --panel: #161628; --ink: #e8e8f0; --dim: #9a9ab0; --accent: #ffd23f; --edge: #3a3a66; }
      * { box-sizing: border-box; }
      body { margin: 0; min-height: 100vh; background: var(--bg); color: var(--ink);
             font: 16px/1.5 ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace; }
      main { max-width: 56rem; margin: 0 auto; padding: 3rem 1.25rem; }
      h1 { margin: 0 0 .25rem; font-size: 2rem; letter-spacing: .1em; text-transform: uppercase; color: var(--accent); }
      header p { margin: 0 0 2.5rem; color: var(--dim); }
      ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 1rem; grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr)); }
      .card { display: block; height: 100%; padding: 1.25rem; background: var(--panel); color: inherit; text-decoration: none;
              border: 2px solid var(--edge); box-shadow: 4px 4px 0 var(--edge); transition: transform .08s, box-shadow .08s; }
      .card:hover, .card:focus-visible { transform: translate(-2px, -2px); box-shadow: 6px 6px 0 var(--accent); border-color: var(--accent); outline: none; }
      h2 { margin: 0 0 .5rem; font-size: 1.2rem; }
      p { margin: 0 0 .75rem; }
      .controls { color: var(--dim); font-size: .85rem; }
      .play { color: var(--accent); font-weight: bold; }
      footer { margin-top: 3rem; color: var(--dim); font-size: .8rem; }
    </style>
  </head>
  <body>
    <main>
      <header>
        <h1>Games</h1>
        <p>Small browser games and experiments. They run entirely in your browser.</p>
      </header>
      <ul>${catalogue.games.map(card).join("")}
      </ul>
      <footer>${catalogue.games.length} game${catalogue.games.length === 1 ? "" : "s"} · ${escape(catalogue.host)}</footer>
    </main>
  </body>
</html>
`;

const [, , catalogueFile, outDir] = process.argv;
if (catalogueFile !== undefined && outDir !== undefined) {
  const catalogue = JSON.parse(readFileSync(catalogueFile, "utf8"));
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, "index.html"), renderPortal(catalogue));
  writeFileSync(join(outDir, "games.json"), JSON.stringify(catalogue.games, null, 2) + "\n");
}
