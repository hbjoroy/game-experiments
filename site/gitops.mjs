// Write the ArgoCD Applications for the published sites into site/deploy/ (one file per site).
//   node site/gitops.mjs <image tag> <site>...
// ArgoCD's "games" app (hbjoroy/rocket-applications apps/games.yaml) watches site/deploy/ on main,
// so committing these files is the deploy. Existing files are only touched at the `tag:` line,
// so hand edits elsewhere survive. The Publish games workflow runs this after pushing images.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const catalogue = JSON.parse(readFileSync(new URL("./games.json", import.meta.url), "utf8"));
const deployDir = new URL("./deploy/", import.meta.url).pathname;

const urlFor = (site) => `https://${catalogue.host}/${site === "portal" ? "" : `${site}/`}`;

/** Values only some sites need, as extra lines under `valuesObject`. */
const extras = {
  api: `
        # Not in git: DATABASE_URL, SECRET_KEY and OIDC_CLIENT_SECRET. See services/api/README.md.
        envFromSecret: games-api
        env:
          PUBLIC_URL: https://${catalogue.host}
          OIDC_ISSUER: https://identity.limani-parou.com/application/o/games/
          OIDC_CLIENT_ID: games`,
};

/** Pure: the Application for one site: the static-site chart from this repo, image tag inline. */
export const application = (site, tag) => `# ${urlFor(site)}
# Deployed by ArgoCD from main. image.tag is set by the "Publish games" workflow.
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: games-${site}
  namespace: argocd
  labels:
    project: rocket-applications
    app.kubernetes.io/part-of: games
spec:
  project: rocket-applications
  source:
    repoURL: https://github.com/hbjoroy/game-experiments.git
    targetRevision: main
    path: site/helm/static-site
    helm:
      valuesObject:
        image:
          repository: ${catalogue.registry}/${site}
          tag: "${tag}"${extras[site] ?? ""}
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

/** Pure: bump the tag line of an existing Application file. */
export const withTag = (text, tag) => text.replace(/^(\s+tag:).*$/m, `$1 "${tag}"`);

const [, , tag, ...sites] = process.argv;
if (tag === undefined || sites.length === 0) {
  console.error("usage: node site/gitops.mjs <image tag> <site>...");
  process.exit(2);
}
mkdirSync(deployDir, { recursive: true });
sites.forEach((site) => {
  const file = join(deployDir, `${site}.yaml`);
  writeFileSync(file, existsSync(file) ? withTag(readFileSync(file, "utf8"), tag) : application(site, tag));
  console.log(`${site}: ${tag}`);
});
