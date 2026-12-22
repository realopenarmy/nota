import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

// The Worker bundles data/words_valid.txt (scripts/build.mjs keeps words of 10 letters or fewer), so the
// everyday words in data/words_extra.txt must be in it. (The room harness swaps in a tiny word list.)
const here = dirname(fileURLToPath(import.meta.url));
const data = join(here, "..", "..", "data");
const lines = (f: string) => readFileSync(join(data, f), "utf8").split(/\r?\n/).map((w) => w.trim()).filter((w) => w && !w.startsWith("#"));

test("every everyday word in words_extra.txt is a valid guess for the Worker, including ramen", () => {
  const extra = lines("words_extra.txt");
  const valid = new Set(lines("words_valid.txt"));
  assert.ok(extra.length >= 80);
  assert.ok(extra.includes("ramen"));
  assert.deepEqual(extra.filter((w) => !valid.has(w) || w.length > 10 || !/^[a-z]+$/.test(w)), []);
});

test("the built Worker word list (when built) contains ramen", () => {
  const built = join(here, "..", "dist", "words_valid.txt");
  if (!existsSync(built)) return;
  assert.ok(("\n" + readFileSync(built, "utf8") + "\n").includes("\nramen\n"));
});
