// Decide which site images a push must rebuild. Prints a JSON array, e.g. ["portal","air-pocket"].
//   node site/plan.mjs all                 every site
//   node site/plan.mjs diff <base> <head>  sites touched between two commits
// Rules: a change under site/ (catalogue, nginx, Dockerfile, chart; not site/deploy/) rebuilds everything;
// a change under experiments/<game>/ rebuilds that game if it is published; one under services/api/
// rebuilds the shared API (leaderboards, sign-in).
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const catalogue = JSON.parse(readFileSync(new URL("./games.json", import.meta.url), "utf8"));
const published = catalogue.games.map((g) => g.name);
const everything = ["portal", "api", ...published];

/** Pure: changed paths in, sites to build out (in catalogue order). */
export const sitesFor = (paths) =>
  paths.some((p) => p.startsWith("site/") && !p.startsWith("site/deploy/"))
    ? everything
    : [
        ...(paths.some((p) => p.startsWith("services/api/")) ? ["api"] : []),
        ...published.filter((name) => paths.some((p) => p.startsWith(`experiments/${name}/`))),
      ];

const changedPaths = (base, head) =>
  /^0+$/.test(base) // first push of a branch: no usable base
    ? null
    : execFileSync("git", ["diff", "--name-only", base, head], { encoding: "utf8" }).split("\n").filter(Boolean);

const [, , mode, base, head] = process.argv;
const paths = mode === "diff" && base && head ? changedPaths(base, head) : null;
process.stdout.write(JSON.stringify(paths === null ? everything : sitesFor(paths)) + "\n");
