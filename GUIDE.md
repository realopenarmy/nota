# How to play Nota

Nota hides a real English word. The board shows one slot per letter, so you always know how long it is. Everyone in the chat plays the same word. First right call wins.

## How to play

Just type a word. That's it.

    new game        start a game (only when none is going)
    <any word>      type a real word, no keyword needed. Shorter than the board is fine. Free, unlimited.
    vote cancel     vote to give up on this word
    board           show the board again
    scores          leaderboard
    rules           the rules in short

A word that is **shorter** than the board gets a clue. A word with **exactly** the board's length is a **call**: if it's the secret you win, if not you just get a clue. Wrong calls cost nothing.

If you type something that isn't a word, Nota says so and nothing is counted. A word longer than the board is rejected too. Chat that isn't a single word is ignored, so talk freely.

## The clue: A–B

Every guess gets two numbers.

- **A**: how many letters your word shares with the secret. A repeated letter counts once per copy in both words.
- **B**: how many of those are in the same slot, counting from the left.

Tiles never change colour. Only the numbers tell you anything.

Examples with the secret **WATER**:

    PLAY   1–0   shares A, but not in the same slot
    WA     2–2   W and A, both in place
    TREAT  4–0   T, R, E, A shared (only one T counts), none in place

With the secret **PLANET**:

    STONE  3–2   T, N, E shared; N and E in place
    PLAN   4–4   all four in place
    TABLE  4–1   T, A, L, E shared; only E in place
    PLATE  5–4
    CANE   3–0

## Winning

The first player to call the word wins **3 points per letter + 10** (a 6-letter word is worth 28). Points and wins add up on the leaderboard.

## Cancelling

Stuck? Type `vote cancel`. Only players who played this word and were active in the last 10 minutes count. When more than half of them vote, Nota shows the word and starts a new one, no winner.

## Tips

- Short words are great for testing a few letters at a time: `at`.
- Compare two guesses that differ by one letter to find out about that letter.
- Calls are free too, so call as soon as you're fairly sure.

By playing you agree to `TERMS.md`. © Nota, all rights reserved.

---

## Owner notes (not part of the player guide; the bot never posts this section)

**This is not legal advice.** The written terms here (`LICENSE`, `TERMS.md`, `NOTICE.md`) help, but they are only as strong as your ability to prove authorship and enforce them. For real protection before you launch an app:

1. **Register the copyright** with the US Copyright Office (copyright.gov). Registration is what lets you sue and claim statutory damages, and it is cheap compared with what it protects. Register the source code and the artwork (board, cards, avatar) as separate works if you can.
2. **Search for the name "Nota" and file a trademark** (USPTO TESS/trademark search, then an application, or ask a trademark attorney). "Nota" is a short common word and may be taken in games or software. Search before you invest in branding, and have a plan B name.
3. **Keep the dated record**: `CHANGELOG.md`, git history, and the files in this repo. Don't delete early history.
4. **Rules are not protected by copyright**, only their wording and the code are. Game mechanics are hard to protect on their own. Your real moat is the name, the art, the polish, and shipping first. A patent is possible but rarely worth it for a word game.
5. Before an app: replace or license the secret-word source (see `data/SOURCES.md`), and have a lawyer review the license, terms and a privacy policy that fits the App Store.
