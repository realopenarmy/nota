# Word data: sources and licenses

Checked 2026-12-02. This is not legal advice.

| File | What | Source | License | Status |
|---|---|---|---|---|
| `sources/enable1.txt` | ENABLE word list (172,823 words) | github.com/dolph/dictionary (`enable1.txt`); ENABLE by Alan Beale and others | Public domain (ENABLE was released to the public domain; the dolph repo carries no separate license file) | OK to redistribute |
| `words_valid.txt` | Every word players may type: ENABLE + "a", "i" + `words_extra.txt` | built by `tools/build_words.py` | Public domain (derived from ENABLE) plus Nota's own list below | OK |
| `words_extra.txt` | 86 everyday words ENABLE lacks (ramen, emoji, online, podcast...), guess-only, never picked as a secret | Nota (curated) | Copyright (c) 2026 RealOpenArmy, covered by `LICENSE` | OK |
| `sources/google-10000-usa-no-swears.txt` | 10k most common US English words, used to pick which words can become a secret | github.com/first20hours/google-10000-english (Josh Kaufman), derived from the Google Web Trillion Word Corpus distributed by the Linguistic Data Consortium (LDC2006T13) with Peter Norvig's contributions under MIT | **Unclear for commercial use.** The repo says educational and personal/research use is permitted and "I do not recommend using this data for commercial purposes without licensing it from the Linguistic Data Consortium." | **Flag.** Fine for a free public game; review before a paid app. This raw file is not committed to the public repo. See "Replacement" below |
| `words_secret.txt` | About 3,900 common words Nota may pick (3 to 10 letters) | filtered from the google-10000 list, ENABLE, the names list and the blocklist by `tools/build_words.py` | Derived from the row above, so same status | **Flag** (same reason) |
| `sources/first-names.txt` | First names, used only to drop names from the secret pool | github.com/dominictarr/random-name | MIT, Copyright (c) 2012 Dominic Tarr (package license). Where the underlying names came from is not documented | Used only as a filter. Not committed to the public repo. Output contains no names |
| `secret_blocklist.txt` | Words never picked as a secret | Nota (curated) | Copyright (c) 2026 RealOpenArmy, covered by `LICENSE` | OK |

## Replacement for the flagged list

Before a commercial app, swap the secret-word source for one with a clear license and rebuild:

- **SCOWL** (Spell Checker Oriented Word Lists, wordlist.aspell.net): permissive license, sizes 20 to 50 give
  graded common words. Easiest swap: take the words at size 35 or less, keep 3 to 10 letters, intersect with ENABLE.
- **wordfreq** or Wiktionary frequency lists: data is CC BY-SA, which needs attribution and share-alike, so
  check that it fits before using it.
- Or hand-curate a list yourself (about 4,000 words): then you own it outright.

Then edit `tools/build_words.py` to read the new file and run `venv/bin/python tools/build_words.py`.
`words_valid.txt` stays as is.

Rebuild after editing the blocklist: `venv/bin/python tools/build_words.py` (needs the files in `sources/`;
the two that are not in the public repo are listed above with their URLs).
