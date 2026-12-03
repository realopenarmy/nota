// Word lists bundled into the Worker as text (built by scripts/build.mjs from ../data).
// Membership is a substring search on one newline-wrapped blob: no 125k-entry Set to build per isolate.
import VALID from "../dist/words_valid.txt";
import SECRET from "../dist/words_secret.txt";

let blob: string | null = null;
let secrets: string[] | null = null;

export function validBlob(): string {
  return (blob ??= "\n" + VALID.trim() + "\n");
}

export function secretWords(): string[] {
  return (secrets ??= SECRET.split(/\s+/).filter(Boolean));
}
