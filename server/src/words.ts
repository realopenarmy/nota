// Word lists bundled into the Worker as text (built by scripts/build.mjs from ../data).
// Membership is a substring search on one newline-wrapped blob: no 125k-entry Set to build per isolate.
import VALID from "../dist/words_valid.txt";
import SECRET from "../dist/words_secret.txt";
import FAMILY from "../dist/family_blocklist.txt";

let blob: string | null = null;
let secrets: string[] | null = null;

export function validBlob(): string {
  return (blob ??= "\n" + VALID.trim() + "\n");
}

export function secretWords(): string[] {
  return (secrets ??= SECRET.split(/\s+/).filter(Boolean));
}

let family: string | null = null;

/** Family-friendly blocklist as a newline-wrapped blob (comment lines dropped). */
export function familyBlob(): string {
  return (family ??= "\n" + FAMILY.split(/\s+/).filter((w) => w && !w.startsWith("#")).join("\n").toLowerCase() + "\n");
}

export function familyBlocked(word: string): boolean {
  return familyBlob().includes("\n" + word.toLowerCase() + "\n");
}
