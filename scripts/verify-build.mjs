// Build-label guard: the footer version is read from the bundle, so a stale bundle shows the previous
// build number and the shop cannot tell which version it is on. Run after `next build` (npm run build
// does it automatically) and it refuses a build whose chunks do not carry the label in src/lib/build.ts.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const BUILD = readFileSync("src/lib/build.ts", "utf8").match(/BUILD\s*=\s*"([^"]+)"/)?.[1];
if (!BUILD) { console.error("verify-build: BUILD not found in src/lib/build.ts"); process.exit(1); }

const root = process.argv[2] ?? ".next";
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    if (name === "standalone" || name === "node_modules" || name === "cache") continue;
    const p = join(dir, name);
    const st = statSync(p);
    if (st.isDirectory()) walk(p);
    else if (/\.(js|html|json)$/.test(name) && st.size < 8_000_000) files.push(p);
  }
})(root);

let hit = 0;
const stale = new Set();
for (const f of files) {
  const txt = readFileSync(f, "utf8");
  if (txt.includes(BUILD)) hit++;
  for (const m of txt.matchAll(/v\d+\.\d+\.\d+-r\d+[a-z]?/g)) if (m[0] !== BUILD) stale.add(m[0]);
}
if (!hit) { console.error(`verify-build: the label ${BUILD} is not in ${root} — the bundle is stale, do not ship it.`); process.exit(1); }
if (stale.size) { console.error(`verify-build: the bundle still carries ${[...stale].join(", ")} — rebuild before shipping.`); process.exit(1); }
console.log(`verify-build: ${BUILD} present in ${hit} built file(s), no other label found in ${root}.`);
