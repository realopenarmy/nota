// Build dist/worker.js: filter the word lists from ../data and bundle them with the Worker as text.
import { build } from "esbuild";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const data = join(here, "..", "data");
const dist = join(here, "dist");
mkdirSync(dist, { recursive: true });

const MAX_LEN = 10; // longest secret word; longer guesses are always "too long"
const valid = readFileSync(join(data, "words_valid.txt"), "utf8").split(/\s+/)
  .map((w) => w.trim().toLowerCase()).filter((w) => /^[a-z]+$/.test(w) && w.length <= MAX_LEN);
const secret = readFileSync(join(data, "words_secret.txt"), "utf8").split(/\s+/)
  .map((w) => w.trim().toUpperCase()).filter((w) => /^[A-Z]{3,10}$/.test(w));
writeFileSync(join(dist, "words_valid.txt"), valid.join("\n") + "\n");
writeFileSync(join(dist, "words_secret.txt"), secret.join("\n") + "\n");

const family = readFileSync(join(data, "family_blocklist.txt"), "utf8").split("\n")
  .filter((l) => !l.trim().startsWith("#")).join(" ").split(/\s+/)
  .map((w) => w.trim().toLowerCase()).filter((w) => /^[a-z]+$/.test(w));
writeFileSync(join(dist, "family_blocklist.txt"), family.join("\n") + "\n");

await build({
  entryPoints: [join(here, "src", "index.ts")],
  outfile: join(dist, "worker.js"),
  bundle: true,
  format: "esm",
  target: "es2022",
  platform: "neutral",
  external: ["cloudflare:workers"],
  loader: { ".txt": "text" },
  minify: false,
  legalComments: "none",
  logLevel: "warning",
});
console.log(`built dist/worker.js (${valid.length} valid words, ${secret.length} secrets, ${family.length} family-blocked)`);
