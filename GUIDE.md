# How to play Nota

Nota hides a real English word. The board shows one slot per letter, so you always know how long it is. Everyone in the chat plays the same word. First right call wins.

## How to play

Just type a word. That's it.

    new game        start a game (only when none is going). new game 5 picks a 5-letter word; 3 to 10 are allowed. Plain new game is a random length.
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

Stuck? Type `vote cancel`. Only players who played this word and were active in the last 10 minutes count. When more than half of them vote, Nota shows the word, no winner. Type `new game` to play again.

## Play with friends (shared game)

Each friend plays from their own Nota, and everyone sees the same board.

    new shared game   you get a room code, like K7P3. Send it to your friends. new shared game 5 sets the room's length (3 to 10); plain new shared game is random.
    join K7P3         your friends type this to their own Nota (2 to 8 players).
    start             the host starts when everyone's in. start 5 (or any length from 3 to 10) sets the length for this round and later ones; plain start keeps the room's current length.
    board             see the board and whose turn it is.
    leave             leave the room and go back to solo games.

- **Turns.** Players take turns in the order they joined, host first. The board marks whose turn it is.
- **Your turn.** Type words for clues, as many as you like. A word of the full length is your call: right wins, wrong ends your turn.
- **Not your turn?** Your words aren't counted; Nota tells you whose turn it is.
- **Timer.** Each turn is 5 minutes. Then you get a "1 minute left" note, and after 6 minutes the turn passes to the next player.
- **Alerts.** If your Nota's owner turned on turn alerts, Nota tells you when it's your turn. Otherwise type `board` now and then.
- **Ending a round.** First right call wins 3 points per letter + 10. `vote cancel` ends the round when more than half of the players vote. The host types `start` for another round (or `start 5` for a 5-letter word); the room keeps its own scores. Friends can still join with `join CODE`.
- Rooms close after 24 hours with no moves. The server only keeps display names, the board and the room's scores.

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

**Shared-game server.** Runs on your Cloudflare account (free plan) as the Worker `nota-server`: `https://nota-server.openarmyqa.workers.dev`. Code in `server/` (see `server/README.md`). It stores display names, boards, room scores and each player's turn-alert webhook URL and key, and deletes a room after 24 hours idle. Free-plan ceilings: 100,000 Worker requests and 100,000 Durable Object requests a day (each move is 1 of each, each timer tick 1 DO request), which is thousands of games a day.

**Turn alerts for your own Nota.** Create a routine in Nota with a webhook trigger (name "Nota turn alerts"), then paste its webhook URL and sender key into Nota's chat and ask it to turn on turn alerts. Friends who install Nota from your template do the same in their own copy.
