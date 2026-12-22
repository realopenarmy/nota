#!/usr/bin/env python3
"""Rebuild data/words_valid.txt and data/words_secret.txt from data/sources/.

words_valid.txt  : every word a player may probe or call (ENABLE + "a", "i" + data/words_extra.txt).
words_secret.txt : common words Nota may pick as a secret, 3-10 letters, minus
                   first names and data/secret_blocklist.txt.
"""
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SRC = DATA / "sources"


URLS = {
    "enable1.txt": "https://github.com/dolph/dictionary (enable1.txt)",
    "google-10000-usa-no-swears.txt": "https://github.com/first20hours/google-10000-english (see data/SOURCES.md: license flag)",
    "first-names.txt": "https://github.com/dominictarr/random-name (first-names.txt)",
}


def main() -> None:
    missing = [n for n in URLS if not (SRC / n).exists()]
    if missing:
        raise SystemExit("missing data/sources files (see data/SOURCES.md):\n" +
                         "\n".join(f"  {n}: {URLS[n]}" for n in missing))
    enable = {w.strip().lower() for w in (SRC / "enable1.txt").read_text().split() if w.strip().isalpha()}
    extra = {line.strip().lower() for line in (DATA / "words_extra.txt").read_text().splitlines()
             if line.strip().isalpha()}  # everyday words ENABLE lacks (ramen, emoji, online...), guess-only; "#" lines skipped
    valid = sorted(enable | {"a", "i"} | extra)
    (DATA / "words_valid.txt").write_text("\n".join(valid) + "\n")

    names = {w.strip().lower() for w in (SRC / "first-names.txt").read_text().split()}
    block = set()
    for line in (DATA / "secret_blocklist.txt").read_text().splitlines():
        if not line.startswith("#"):
            block.update(line.lower().split())

    common = [w.strip().lower() for w in (SRC / "google-10000-usa-no-swears.txt").read_text().split()]
    out = []
    for rank, w in enumerate(common[:7000]):
        if not (w.isalpha() and 3 <= len(w) <= 10 and w in enable):
            continue
        if w in names or w in block:
            continue
        if len(w) == 3 and rank > 1500:  # only very common 3-letter words
            continue
        out.append(w)
    (DATA / "words_secret.txt").write_text("\n".join(out) + "\n")
    print(f"valid={len(valid)} secret={len(out)}")


if __name__ == "__main__":
    main()
