# Changelog

Newest first. Each entry starts with the VERSION it ships in. The first line of each entry is what the bot tells its owner when it picks up that version, so keep it to one plain sentence.

## 2026-12-02.1

Nota is now public and faster: just type a word to guess (no "probe"), and replies come back in well under a second.

- **Just type a word.** Any real word up to the board's length gets the clue A–B; a word of the full length is a call. A lone non-word gets "X isn't in my word list.", a too-long word gets a short reply, and chat that isn't a single word is ignored. `probe WORD` and `call WORD` still work, silently.
- **Faster.** A guess used to take 1.4 s, or 3 to 8 s whenever the board grew a row. Now about 0.3 s. Paper backgrounds are pre-drawn by `install.sh` (`nota warm`), the 172k-word dictionary is a substring search instead of a set, numpy is loaded only when needed, shadows are blurred at half size, and boards are saved as JPEG (about 340 KB instead of about 2 MB). `NOTA_IMAGE_FORMAT=png` switches back to PNG.
- **Shorter playbook.** One shell call, post the returned message and images, no "Checking…" message.
- **Public, source-available.** New `LICENSE` (non-commercial, all other rights reserved), `TERMS.md`, `NOTICE.md`, font license texts in `fonts/licenses/`, word-list sources and licenses in `data/SOURCES.md`.
- Footer and hints say "type any word". "Found after N guesses". New `nota guess` command (`probe`/`call` kept as aliases), `nota warm`, `tools/bench.py`.

## 2026-12-01.1

First version of Nota: multiplayer hidden-word games in this chat, with board images and a leaderboard.

- Commands: new game, probe WORD, call WORD, vote cancel, board, scores, rules/help.
- Clue A–B on every guess; neutral tiles, only the pair is highlighted.
- Winner scores 3 points per letter + 10. Leaderboard of points and wins.
- Cancel vote counts only players active in the last 10 minutes.
- Paper-notebook board, winner card, cancelled card and avatar.
