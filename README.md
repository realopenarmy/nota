# Nota

A multiplayer hidden-word game played in a chat. Nota hides a real English word and shows one slot per letter. You type any real word up to that length, and Nota answers with a two-number clue **A–B**: A = letters in common, B = how many of those are in the same slot. A word of the full length is a call. First right call wins.

Copyright (c) 2026 RealOpenArmy. All rights reserved. Source-available, **non-commercial** license: see `LICENSE`, `TERMS.md` and `NOTICE.md`. "Nota", the logo and the art are not licensed for other products.

- `GUIDE.md`: how to play.
- `PLAYBOOK.md`: how the bot runs games (operating manual, kept short).
- `CHANGELOG.md`, `VERSION`.

## Install

    bash install.sh        # idempotent; ends with "nota ok <version>"

Creates `venv/` (Pillow, NumPy, pytest), builds word lists if missing, pre-draws the board paper (`nota warm`), links `bin/nota` into `~/.local/bin`.

## Engine commands

Every command prints one JSON line:

    {"status": "...", "message": "<text to post>", "image": "<first image or null>", "images": ["<path>", ...], ...}

| Command | Does |
|---|---|
| `nota say --chat C --player P [--msg ID] "<raw chat text>"` | Route a chat message. `status: ignored` if it is not for Nota. The entry point the bot uses. |
| `nota new --chat C --player P` | Start a game if none is active, else `game_active`. |
| `nota guess --chat C --player P WORD` | Guess: real word, 1..length letters. Full length = call. |
| `nota vote --chat C --player P [cancel]` | Vote to cancel. |
| `nota board --chat C` | Current board. |
| `nota scores --chat C` | Leaderboard. |
| `nota rules` / `nota help` | Rules text. |
| `nota warm` | Pre-draw the paper backgrounds (about 4 s, once). |
| `nota avatar [--out PATH]` | Render the profile picture. |
| `nota version` | Print VERSION. |

`nota probe` and `nota call` are old names for `nota guess`.

`--msg ID` makes a call idempotent: the same message id returns the stored result (`"duplicate": true`) and changes nothing.

What `say` does with a message:

- `new game`, `vote cancel`, `board`, `scores`, `rules`, `help`: that command.
- One word, with or without trailing `.!?,`: a guess. An old `probe` or `call` prefix before the word is still accepted.
- Anything else, or a lone word when no game is running, or lone chatter that is not a word (`lol`, `hahaha`): `ignored`.

Statuses: `started`, `game_active`, `probed` (clue), `wrong_call`, `won`, `repeat`, `rejected`, `vote_recorded`, `cancelled`, `board`, `scores`, `rules`, `no_game`, `ignored`.

Extra fields: `a`, `b` (clue), `length`, `word` + `winner` + `points` (on `won`), `word` + `votes` + `needed` + `active` (votes), `leaderboard`.

## Rules implemented

- Clue: A = multiset intersection of letters; B = same letter, same slot from the left.
- Guess: any word in `data/words_valid.txt`, 1..length letters. A repeat of an already-tried word returns its clue without a new row. A full-length word is a call.
- Calls are free and unlimited, wrong ones just show their clue. No cap on guesses.
- Score (winner only): A + 2·B + 10 = 3·length + 10. The leaderboard keeps points and wins per player per chat.
- Vote: only players who guessed in this game may vote. Active = guessed or voted within 600 s. Passes when valid votes > half of active players; votes of players gone inactive drop off. On pass: reveal, close with no winner, start a new game.

## Speed

A guess is one cold `python` process: about 0.25 to 0.35 s end to end, and a message that needs no picture (chatter, `scores`, a rejection) about 0.03 s. `tools/bench.py` measures it. Where the time goes: Python start and imports (about 30 ms), state lock, read and write (about 5 ms), word check (about 2 ms), board drawing (about 150 to 300 ms, more rows means a taller picture), JPEG write (about 10 ms). The board paper is pre-drawn per height in `renders/_cache/` (`nota warm`); if it is missing it is drawn on first use (about 0.4 s extra, once per height).

## Layout

    bin/nota            CLI wrapper (uses venv)
    nota/               rules.py (math, words), game.py (state machine), store.py (locked atomic JSON),
                        render.py (images), cli.py
    data/               word lists, blocklist, sources (see data/SOURCES.md)
    fonts/              OFL fonts + licenses/
    state/              per-chat JSON (gitignored)
    renders/            generated images and paper cache (gitignored)
    samples/            sample images
    tools/              build_words.py, simulate.py, bench.py
    tests/              pytest suite

Env overrides: `NOTA_STATE`, `NOTA_RENDERS`, `NOTA_HOME`, `NOTA_IMAGE_FORMAT` (`jpg` default, or `png`). Hidden test-only flags: `--now`, `--secret`, `--seed`.

## Tests

    venv/bin/python -m pytest -q tests
