// Write the games' ArgoCD config into a checkout of hbjoroy/rocket-applications.
//   node site/gitops.mjs <rocket-applications dir> <image tag> <site>...
// For each site: sets image.tag in games/values/<site>/values.yaml, creating the values file
// and the Application games/apps/<site>.yaml the first time a site is deployed. Existing files
// are only touched at the `tag:` line, so hand edits there survive.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

const catalogue = JSON.parse(readFileSync(new URL("./games.json", import.meta.url), "utf8"));

const pathFor = (site) => (site === "portal" ? "/" : `/${site}`);
const titleFor = (site) =>
  site === "portal" ? "games portal" : (catalogue.games.find((g) => g.name === site)?.title ?? site);

/** Pure: the Application for one site. Chart from game-experiments, values from rocket-applications. */
export const application = (site) => `apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: games-${site}
  namespace: argocd
  labels:
    project: rocket-applications
    app.kubernetes.io/part-of: games
spec:
  project: rocket-applications

  sources:
    - repoURL: https://github.com/hbjoroy/rocket-applications.git
      targetRevision: main
      ref: values

    - repoURL: https://github.com/hbjoroy/game-experiments.git
      targetRevision: main
      path: site/helm/static-site
      helm:
        valueFiles:
          - $values/games/values/${site}/values.yaml

  destination:
    server: https://kubernetes.default.svc
    namespace: games

  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=true
`;

/** Pure: the first values file for one site. */
export const values = (site, tag) => `# ${titleFor(site)} on https://${catalogue.host}${pathFor(site) === "/" ? "/" : `${pathFor(site)}/`}
# image.tag is updated by the game-experiments "Publish games" workflow via PR.
image:
  repository: ${catalogue.registry}/${site}
  tag: "${tag}"

host: ${catalogue.host}
path: ${pathFor(site)}
`;

/** Pure: bump the tag line of an existing values file. */
export const withTag = (text, tag) => text.replace(/^(\s+tag:).*$/m, `$1 "${tag}"`);

const write = (file, text) => {
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, text);
};

const [, , rocket, tag, ...sites] = process.argv;
if (rocket === undefined || tag === undefined || sites.length === 0) {
  console.error("usage: node site/gitops.mjs <rocket-applications dir> <image tag> <site>...");
  process.exit(2);
}
sites.forEach((site) => {
  const valuesFile = join(rocket, "games/values", site, "values.yaml");
  const appFile = join(rocket, "games/apps", `${site}.yaml`);
  write(valuesFile, existsSync(valuesFile) ? withTag(readFileSync(valuesFile, "utf8"), tag) : values(site, tag));
  if (!existsSync(appFile)) write(appFile, application(site));
  console.log(`${site}: ${tag}`);
});
