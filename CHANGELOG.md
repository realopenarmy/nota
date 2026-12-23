# Changelog

Newest first. Each entry starts with the VERSION it ships in. The first line of each entry is what the bot tells its owner when it picks up that version, so keep it to one plain sentence.

## 2026-12-22.1 (Dec 22, 2026)

New Play vs. Bot mode: take on Grok Bot one on one at Casual, Sharp or Ruthless, with rematch and change-level buttons after each round.

- **Play vs. Bot (client).** Type `vs bot` (also `vs. bot`, `play vs bot`, `play vs. bot`, `vs grok bot`, `play vs grok bot`) and Nota asks "Pick Grok Bot's level:" with **Casual**, **Sharp** and **Ruthless** buttons. Name the level and an optional length to start directly, like `vs bot sharp` or `vs bot ruthless 6`. Without a length the word is a random 4 to 6 letters; any length from 3 to 10 can be named. You go first, there is no timer, and your name shows as You on the board, which is labeled "vs. Grok Bot · <level>".
- **Fair play (client).** Grok Bot never sees the secret word: it chooses from the guesses and clues on the board only, and it may play shorter probe words. Casual plays a relaxed game, working mostly from the last 4 board rows; Sharp plays carefully; Ruthless plays hard and takes a calculated shot once only a few words can still fit.
- **Clean mid-round boards (client).** Mid-round vs. Bot turns show just the updated board. Grok Bot adds a short line only at the opening and at the win or loss, never repeats its previous line, and `banter off` hides those lines too.
- **After a vs. Bot round (client).** Three buttons: **Rematch (Casual)**, **Rematch (Sharp)** or **Rematch (Ruthless)** for the level just played (or type `rematch` or `another round`, same level and length), **Change level** (opens the level picker), and **Not now** ("No problem. Type vs bot, new game, or new shared game whenever you're ready."). `stop the game` asks to confirm before ending a vs. Bot round.
- **Scores by level (client).** `scores` adds "vs. Grok Bot: 3-2 (Casual 2-0, Sharp 1-1, Ruthless 0-1)", your wins and losses overall and for each level played.
- **Welcome card and idle prompt (client).** The welcome "Play?" card now offers Play solo, vs. Bot and Play with a friend (see `SETUP.md`). With no game going, Nota says "No game right now. Type new game, vs bot, or new shared game to start." Typing `vs bot` inside a shared room asks before leaving the room.
- **Bad banter format nudge (client).** During an active round, a guess with punctuation stuck to it, like "Haha, fair enough", used to be ignored silently. Now it gets one short line: "Send one word to guess." in solo and vs. Bot (vs. Bot also nudges a plain "Haha fair enough"), or "Use a space after your guess for banter (like PLANT beat that), or send one word to guess." in a shared room (the banter-off notice if banter is off). Questions ending in `?`, idle chats, and missed-board catch-ups are unchanged.
- **Tests and docs.** Added `tests/test_vs_bot.py` and `tests/test_banter_format.py`; updated `GUIDE.md`, `README.md`, `SETUP.md`, `CHANGELOG.md` and `Nota-How-to-Play.pdf`. The shared-game server is unchanged, so this release is client-only.

## 2026-12-21.1 (Dec 21, 2026)

Clearer stop, quit and leave options mid-round, a banter hint shown only once, a short reply when banter is off, 86 more everyday words, and quieter timeout and round-end messages.

- **Banter hint once per player (client).** Each player sees "Add banter after your guess, like PLANT beat that." at most once: the host when round 1 opens, every other player on their first YOUR TURN board, and never on the `game_started` message (which used to repeat it for player 2). A player who has typed `banter on` or `banter off` never sees it.
- **Stop, quit and leave mid-round (client).** `stop the game`, `stop game`, `end game`, `end the game`, `quit game`, `quit the game`, `cancel game` and `cancel the game` count as `vote cancel` on or off turn and are never played as guesses; the room stays open. Between rounds they say no round is running, and in a solo game they ask "End this solo round and reveal the word?" first. During a round, bare `stop` or `quit` asks "Did you mean to guess STOP, or cancel this round?" with **Guess STOP** and **Vote to cancel** when the word fits and is untried, otherwise votes to cancel. Bare `leave` mid-round now offers **End this round (stay in room)** (your vote to cancel, you stay in the room) alongside **Leave the room**, plus **Guess LEAVE** only when LEAVE fits the board and hasn't been tried.
- **`banter off` reply (client).** With banter off, a multi-word message during an active shared round now gets "Banter is off. Send one word to guess, or type banter on." instead of going silent or resending the board. Single words, `guess WORD` and commands still work.
- **Everyday words (client and server word list).** Added 86 everyday words, including `ramen`, `boba`, `matcha`, `gyoza`, `emoji`, `meme`, `podcast`, `selfie`, `wifi`, `app`, `online`, `email`, `inbox`, `screenshot` and `login`, to the allowed guess dictionary (`data/words_extra.txt`, merged into `data/words_valid.txt`). They are never secret words. The server bundles the word list, so it is redeployed with this release.
- **Everyone else left (client).** When a round ends because everyone else left, Nota no longer asks "Another round?". The remaining player sees "Everyone else left. The word was MODEM. Invite @handle to play here, or leave." with **Play solo** and **Leave room** buttons.
- **Timeout then "Not your turn" (client).** For 10 seconds after a timeout notice in the same room and round, a "Not your turn" reply is suppressed, so the two messages no longer stack.
- **Update note timing (client).** The passive "Update available" note now appears only after a solo start or a round end, never while opening a room, inviting or joining.
- **Quiet turn skips (client).** Only the player whose turn ran out gets the timeout message. If the skip makes it your turn, you just get the board with the YOUR TURN badge, and other waiting players hear nothing.
- **Copy cleanup (server).** The family-friendly rejection now reads "Keep it family-friendly, try another word." with a comma, and the remaining em dashes in server comments are gone.
- **Tests and docs.** Added `tests/test_batch_2026_12_21_2.py` and `server/test/words.test.ts`; updated `GUIDE.md`, `PLAYBOOK.md`, `README.md`, `CHANGELOG.md` and `Nota-How-to-Play.pdf`.

## 2026-12-20.3 (Dec 20, 2026)

Per-player `banter off` / `banter on`, smarter mid-round command prompts, automatic one-shot retries for failed game-start and turn alerts, bolder word-length headers, clearer solo `start game` wording, and anonymous server-health counters.

- **Per-player `banter off` / `banter on` (client).** Stored per chat just like dark mode, on by default. Supports `banter off`, `banter on`, `turn off banter`, `turn on banter`, `turn banter off`, `turn banter on`, `disable banter`, `enable banter`, `no banter`, `mute banter`, and `unmute banter`. When banter is off, incoming banter lines and the round-1 banter hint are hidden, and multi-word chat replies are ignored instead of being played as guesses (single words and `guess WORD` still work normally).
- **Skip pointless "Guess WORD" prompts (client).** For `leave`, `board`, `rules`, `help`, `scores`, `cancel`, `close`, and `invite` in both solo and shared rounds, Nota checks the active board first. If the word was already tried or is longer than the board, safe commands (`board`, `rules`, `help`, `scores`, `invite`) run directly and destructive ones (`leave`, `cancel`, `close`) show a clean 2-button confirmation without offering an invalid guess.
- **Retry failed game-start and turn webhooks + pending-invite reminder (server + client).** When a `game_started` or `your_turn` webhook POST fails (non-2xx, network error, or timeout), the server schedules one automatic retry ~25 s later via Durable Object alarm, preserving the original idempotency key (never retrying on 2xx). On the client, if an unopened pending invite is waiting, Nota appends a concise one-line reminder under the player's next reply at most once per invite ID.
- **Word-length clarity (client).** The `N LETTERS` header on rendered boards is noticeably bolder and larger on mobile in both light and dark themes, and round-start alerts with host banter keep the word length visible (`10 letters · @host: note`). Turn timers remain 1 minute unchanged.
- **Clearer solo-start wording (client).** Typing `start game` or `start game N` outside a shared room now opens with "No shared room open, so I started a solo game. Type new shared game to play with friends." while `new game` keeps "New game! ...".
- **Anonymous server friction counters (server).** Added strictly anonymous per-UTC-day and all-time counters (`games_started`, `games_won`, `games_canceled`, `rooms_abandoned_lobby`, `turn_timeouts`, `webhook_ok`, `webhook_failed`, `webhook_retried_ok`, `webhook_retried_failed`) with zero PII, exposed read-only at `GET /admin/stats` protected by `ADMIN_KEY`.
- **Tests and docs.** Added `tests/test_batch_2026_12_21.py` and `server/test/retry-stats.test.ts`; cleaned up legacy em dashes in `nota/game.py`; updated `GUIDE.md`, `PLAYBOOK.md`, `README.md`, `CHANGELOG.md`, and `Nota-How-to-Play.pdf`.

## 2026-12-20.2 (Dec 20, 2026)

Clearer solo replies for `start game`, `leave` and `invite`, and a one-time note in chat when a new Nota version is out.

- **`start game` in solo play.** Outside a shared room, `start game` no longer fails with "Nota hit a snag". It starts a solo game, just like `new game`, and `start game 6` or `start 6` start a solo game of that length. If a solo game is already going, Nota replies "A game is going (...). Keep guessing, or type vote cancel." Inside a shared room, `start`, `start game` and `start 6` work as before.
- **Leave words in solo play.** Outside a shared room, during a solo game, bare `leave` asks "Did you mean to guess LEAVE, or end this solo game?" with **Guess LEAVE** and **End game**. `leave game`, `quit game` and `exit game` ask "End this solo round and reveal the word?" with **End game** and **Keep playing**, instead of guessing LEAVE or staying quiet. **End game** (`vote cancel`) now works for the player who started a solo game even before their first guess. **Keep playing** replies "OK, keep playing. Type a word to guess." With no game running, bare `leave` replies "You're not in a room. Type new game or new shared game." and the game-exit phrases reply "No game is running. Type new game or new shared game." `leave room`, `quit room` and `exit room` reply "You're not in a room. Type new game or new shared game." Inside a shared room, all leave words work as before.
- **Bare `invite`.** A lone `invite` no longer turns into a guess. With no game running, or on a board shorter than 6 letters, Nota replies "To invite someone, type invite @handle. To check invites waiting for you, type invites." On a 6+ letter board (solo or shared) it asks "Did you mean to guess INVITE, or invite someone?" with **Guess INVITE** and **How to invite**. `invite @handle`, `invite a friend` and `invites` are unchanged.
- **Update note in chat.** When the player starts, joins or opens a game, or a round ends, Nota may add one line: "Update available (2026-12-20.2). Type update Nota to get it." It never checks in the background and never messages anyone who isn't playing. It checks the latest VERSION on GitHub at most once every 6 hours (2-second timeout, silent when offline) and mentions each new version once per chat. Mid-round guesses and status checks never trigger it.
- **Tests and docs.** New `tests/test_batch_2026_12_20_2.py`; guide, playbook, README and `Nota-How-to-Play.pdf` updated. Server unchanged.

## 2026-12-20.1 (Dec 20, 2026)

Cleaner catch-ups, quiet late alerts, a safer `close`, and a one-line banter hint for new players.

- **Board-first catch-up.** When Nota catches a chat up on a missed or late board, the message above the board is now empty, or only `@sender: note` when the latest move has banter. The old "@x calls WORD: 1-1. Not it. Your turn, @y (1:00)." line is gone. Replies like `Not your turn, @you. @other's (0:44).` stay short and no longer have the last move glued on; the latest board picture still comes with them. Game-over and lobby catch-ups are unchanged.
- **Late and out-of-order alerts stay quiet.** A `your_turn` or `board_updated` wake for a board this chat already saw is ignored (`stale`). A late `your_turn` after your turn passed shows the board without the YOUR TURN badge, and after the round ended it shows the result once. A `turn_skipped` wake after the round ended, or after the turn moved on, is ignored, so the "Time's up" line no longer stacks on top of "Nobody played for two full rounds." Every board Nota shows is remembered as seen.
- **Bare `close`.** During an active shared round, `close` asks "Did you mean to guess CLOSE, or leave the room?" with **Guess CLOSE** and **Leave room** (or "close the room?" with **Close room** when you are the only one in the room). In the lobby or between rounds it behaves like `cancel`: the host closes the room, anyone else leaves. Outside a room it is a normal word.
- **Round-1 banter hint.** The opening message of round 1 in a shared room (host `start` or first word, and the first board other players see) adds "Add banter after your guess, like PLANT beat that." It does not repeat on round 2 or later, or on normal turns, and it is left out when the board already comes with banter.
- **Tests and docs.** New `tests/test_batch_2026_12_20.py`; guide, playbook, README and `Nota-How-to-Play.pdf` updated. Server unchanged.

## 2026-12-19.2 (Dec 19, 2026)

Board-first turns with a visual YOUR TURN badge, turn-attached table talk, 1-minute turns, full command-vs-guess protection, and a Not now option between rounds.

- **Board-first turns and visual YOUR TURN graphic.** Normal shared-room guesses now deliver the updated board image alone (empty text message) instead of repeating the last move and turn line above it. When it is your turn, the board image itself displays a crisp **YOUR TURN** badge in the top-right header (in both light and dark modes).
- **Turn-attached in-game chat.** During an active shared round, players can add a short note after their guess (`PLANT beat that` or `PLANT "beat that"`, quotes stripped, up to 140 characters). Other players receive only `@sender: <note>` right above the board image (no quotes, no extra clue or turn text), and the guesser gets only the board image.
- **1-minute turn timer.** Every shared room now uses 1-minute turns regardless of word length or player count, with a quiet 15-second server delivery buffer (75 seconds server-side, displayed capped at `1:00`) and no mid-turn warning. `fast` and `normal` stay accepted gracefully.
- **Command-vs-guess fix and 2-button disambiguation.** During an active round (solo or shared), bare `new`, `start`, `join`, `stay`, `solo`, `dark`, `light`, `fast`, `normal`, `family`, `rematch`, `video`, `guide`, `invites`, `vote`, and `score` are treated as guesses whenever they fit the board length (their multi-word forms like `new game`, `dark mode`, `vote cancel` still work anytime). The 6 mid-round commands (`board`, `rules`, `help`, `scores`, `leave`, `cancel`) prompt with 2 buttons (`Guess WORD` vs. the command) during any active round regardless of board length. Added explicit `guess <word>` prefix alongside `probe` and `call`.
- **Cleaner turn alerts.** Dropped the repetitive "One guess per turn: any word up to N letters gets a clue; a N-letter word is your call." sentence from turn alerts.
- **Not now between rounds.** Added a 3rd **Not now** button to "Another round?" and stopped conversational declines (`no`, `nope`, `nah`, `no thanks`, `done`, `stop`, `pass`, `later`) in a lobby or between rounds from auto-starting a round as a word guess.
- **Upgrade alias.** Accepted `upgrade Nota` as an alias for `update Nota` in `PLAYBOOK.md`.

## 2026-12-19.1

Boards are smaller and easier to read on a phone, with an optional dark mode, plain-English commands, a one-tap Rematch button, and a lighter shared-game server.

- **Smaller board pictures.** Boards are laid out on the same 1920 px grid but saved 1080 px wide (JPEG quality 88), so the files are about 4 times smaller (roughly 190 KB instead of 740 KB) and load faster on phones. The layout is unchanged.
- **Easier to read on a phone.** The footer hint grew from 22 px to 38 px, and the compact text lines that older guesses become on very long boards grew from 34 px to 48 px. Empty boards now grow so the "No guesses yet" explainer no longer runs into the footer.
- **Dark mode (optional, off by default).** Each player can type `dark mode` for a dark board and `light mode` to go back to the light paper board. The choice is saved per chat and applies to that chat's solo and shared boards, winner and cancelled pictures; other players in the room are not affected. Bare `dark` or `light` switches it too, except during an active round of that word's length (4 letters for `dark`, 5 for `light`), where it is played as a guess; `dark mode` and `light mode` always switch it.
- **Plain words work too.** `quit room`, `exit room`, `close room` and `cancel invite` mean `leave`. `new multiplayer game` / `start multiplayer game` mean `new shared game`. `start new game` asks "Solo, or with a friend?" with **Play solo** and **Play with a friend** buttons. "Start a shared game and invite @ben", "new game with @ben" or "play with @ben" opens a room and invites @ben in one step. In a shared room's lobby or between rounds, a bare `quit` or `exit` asks "Did you mean leave?" with **Leave** and **Stay** buttons instead of being played as a word; during a round it is a guess.
- **Solo phrasings.** `play solo`, `solo`, `solo game`, `new solo game` and `start new game solo` start a solo game (optionally with a length). Inside a shared room, Nota no longer leaves on its own: it asks "You're still in K7P3. Leave K7P3 to play solo?" with **Leave K7P3 & play solo** and **Stay in K7P3** buttons. During a 4-letter round, bare `solo` is a guess.
- **One-tap Rematch.** After a solo win or cancel, a **Rematch** button starts a new game with the same length (or type `rematch`). After a shared round, the host gets **Rematch** (next round, same length) and **New length**.
- **Lighter shared-game server.** The room no longer writes to storage on reads and rejected moves (`not_your_turn`, invalid or repeated words), which cut Durable Object writes by about 76% in load testing; activity is still saved at least every 10 minutes so idle rooms keep their 24-hour life. Finished `#wh-` webhook delivery objects now clear their storage and alarms instead of lingering. Invites to several handles are sent in parallel, each waiting up to 2.5 s for a reply, so inviting 5 friends with slow wakes dropped from about 20 s to about 2.5 s. An IP that sends 10 wrong room codes in a minute is blocked for about a minute.
- **Client and server.** Client and server version `2026-12-19.1`. Guide, README, playbook, and `Nota-How-to-Play.pdf` updated.

## 2026-12-18.5

Switching rooms now takes one tap, the host can turn on an optional family-friendly mode, and turns are shorter with 4 or more players, with no extra minute.

- **One-tap room switching.** An invite to another room while you're in one now has a **Leave OLD and join NEW** button (and **Stay in OLD**); one tap leaves the current room and joins the new one, or type `leave and join NEW`. If you're not the host and type `start`, Nota says "Only the host (@x) can start. Type leave, then new shared game, to host your own." with a **Leave and open my own room** button, which leaves and opens your own room in one tap.
- **Family-friendly mode (optional, off by default).** Opening a room ends with "Type family for a family-friendly game." The host turns it on with `family` or `family on`, and off with `family off`. Bare `family` only switches it in the lobby or between rounds; during a round it is a guess. Only the host can change it. When it's on, crude words (profanity, slurs and sexual words, listed in `data/family_blocklist.txt`) are turned down with "Keep it family-friendly, try another word." and don't use the turn.
- **Turn timers.** A turn's length is now its total time: the 1-minute warning comes inside it, and there is no extra minute. Normal pace: 5 minutes with 2 or 3 players (warning at 4:00), 3 minutes with 4 or more players (warning at 2:00). `fast`: 2 minutes (warning at 1:00).
- **Client and server.** Client and server version `2026-12-18.5`. Guide, README, playbook, and `Nota-How-to-Play.pdf` updated.

## 2026-12-18.4

Long boards now use two columns for every word length, and opening a shared room tells the host how to start.

- **Two-column boards for 3 to 10 letters.** Before, two columns only opened for 3- and 4-letter words, because each column reserved room for the player's full name. In two columns each row now shows only the player's colour dot (the list of players at the top names the colours; solo boards show no dot), so words of 5 to 10 letters fit side by side too. Long games such as a 29-guess 6-letter game now keep every guess as tiles in two columns instead of moving the oldest guesses into text lines while the top rows seemed to disappear. In two columns, tiles stay at least 100 px when they fit; 7- to 10-letter words may shrink to 64 px. A wide clue such as "10–10" shrinks to stay inside its column. One-column boards are unchanged.
- **How to start a shared game.** `new shared game` now replies "Room K7P3 is open. Once a friend joins, type start (or start 5) or just play your first word." With a chosen length, "Room K7P3 is open. 5 letters. Once a friend joins, type start or just play your first word." The Invite a friend button's question stays "Room K7P3 is open."
- **Client only.** The server is unchanged at `2026-12-18.3`. Guide, README, playbook, and `Nota-How-to-Play.pdf` updated.

## 2026-12-18.3

Turn alerts register and repair themselves without asking for keys, missed invites retry automatically, and every player gets the updated board after each guess.

- **Automatic turn-alert setup and repair.** Removed every instruction in `SETUP.md`, `PLAYBOOK.md`, and `GUIDE.md` that asked anyone to paste a sender key or webhook URL or fall back to typing `board`. `nota webhook set` now resolves `ROUTINE_WEBHOOK_SECRET_<ID>` from the environment automatically when `--key` is omitted (never displaying or logging the key), and `nota webhook test` flags failed registrations/tests so Nota automatically looks up (or recreates) its "Nota turn alerts" routine and retries repair on the next use. Existing ask-before-resuming behavior for paused routines is preserved.
- **Automatic invite retries.** When an invite is sent to a claimed handle, the handle Durable Object now schedules an alarm (~1 minute later) to resend the same invite (with a distinct `Idempotency-Key` header) up to 3 times (+1m, +2m, +5m) until the recipient's Nota reports that the invite was shown. Requesting the invite list (`/handles/<handle>/invites`) no longer stops retries, because `nota event` asks for that list before it draws the card. After the card renders successfully, `nota event` records the invite in its local `shown` list and reports it to `POST /handles/<handle>/shown` (owner key required), which stops that invite's retries. Typing `invites` lists the pending invites, so it also marks them shown and reports them. Retries also stop when the invite is joined/dismissed or expires. On the client, `nota event` now tracks `shown` separately from legacy `seen` and marks an invite shown only after the invite card renders, so repeated deliveries aren't dropped unless an earlier attempt actually produced the card.
- **Updated board for every player after each guess.** In 3+ player rooms, `playGuess` now sends a `board_updated` event to every other player who is not up next (2-player games and winning guesses are unchanged; host opening words still use `game_started`). New clients post the updated board picture (which underlines whoever's turn it is in red) with who played and whose turn is next; older clients safely ignore `board_updated`.
- **Client and server.** Server version bumped to `2026-12-18.3` (not yet deployed). Guide, README, playbook, setup, and `Nota-How-to-Play.pdf` updated.

## 2026-12-18.2

Nota's first messages and invite replies are shorter, with buttons for the next step.

- **First conversation.** The X handle is asked on one card, "Is your X handle @handle?", with Yes and Skip (a different handle can still be typed). The hello is "Hi, I'm Nota. Guess the hidden word. Each guess gets two numbers: letters in common, then letters in the right spot." with the example board, and ends "Have more questions? Type guide for the full guide, or type video to watch how to play." The 8-page guide and the video are no longer attached automatically. Under the hello: Play solo (`new game`) and Play with a friend (`new shared game`). After "Turn alerts are on." the engine now adds "Next: your X handle." instead of the old handle question.
- **video.** New `video` command (also "watch the video") sends "Here's the how-to-play video." with `Nota-explainer.mp4`, the 66.5-second explainer with the PLAN / PLATE reasoning, now in the repo (6.4 MB, re-encoded from the 38 MB original).
- **Video players.** In the explainer video, the two players Ana and Ben are now Adam and Eve. Guesses, scores, reasoning and length (66.5 seconds) are unchanged.
- **Video story.** The explainer video keeps the Adam and Eve players and now uses six rows: Eve APPLE 4–1, Adam NOPE 3–0, Eve SNAKE 3–2, Adam PLAN 4–4, Eve PLATE 5–4, then Adam calls PLANET 6–6. The close-up explains APPLE's 4–1. The PLAN / PLATE reasoning is back: four cards show how PLAN 4–4 puts P L A N in slots 1–4, how PLATE 5–4 puts T and E in the word and E in slot 5, and how T can only go in slot 6, giving PLANET, with the known letters drawn into the hidden row and PLATE's T moving to slot 6. Across every six-letter sequence of letters A–Z, PLANET is the only one that fits PLAN 4–4 and PLATE 5–4, so Adam's call follows from those clues. There are no story captions, and the ending says "Adam wins the point, and they're sent to Earth!" The reasoning card before it keeps "That gives PLANET." Six rows fit on the board, and the video is now 80 seconds (repo copy about 4.5 MB).
- **Invites.** `invite @handle` before a room is open replies "No room yet." with an Open a room button (`new shared game`). "How do I open a room?" replies "Tap Open a room, then invite @handle." with the same button. `new shared game` replies "Room K7P3 is open." with an Invite a friend button; tapping it sends `invite a friend`, and Nota asks "Who should I invite? Type invite @handle." A refused invite wake now says "@handle didn't get the invite. Send them code K7P3." with that friend's handle.
- **Own handle.** Inviting this Nota's own handle replies "That's your own handle. Invite a friend with invite @handle."
- **@handle in examples.** Generic examples that said `invite @name` now say `invite @handle` (lobby, between rounds, waiting for a friend).
- **Guide.** GUIDE.md, README.md and the how-to-play PDF (now 9 pages) describe the new messages, buttons and `video`. The APPLE example stays.
- **Client only.** The server stays at 2026-12-12.2 (deployed).

## 2026-12-18.1

The guide now shows how repeated letters are scored, with an APPLE example.

- **Repeated letters in the guide.** After the PLANET examples, GUIDE.md and the how-to-play PDF add a short APPLE example: POP 2–1, PUPPY 2–1, PALE 4–0 and PULP 3–0, plus a note that a guess longer than the hidden word (like PROMPT on a 5-letter board) is turned down. Scoring itself is unchanged.
- **Explainer video.** The how-to-play video now spells out the reasoning from PLAN 4–4 and PLATE 5–4 to PLANET (kept outside the repo).
- **Client only.** No game or server change; the server stays at 2026-12-12.2 (deployed).

## 2026-12-12.3

The board picture now shows every guess: tiles shrink, then a second column opens, then the oldest guesses become text lines.

- **No more "+ N earlier guesses".** Before, a board kept only the latest 5 to 12 rows and folded the rest into a line. Now every guess is on the picture, in solo and shared games, for words of 3 to 10 letters.
- **Tiles shrink in steps.** Guesses 1 to 5 of a 4-letter word look exactly as before. When the next row wouldn't fit under the height cap (2520 px), the tiles get a little smaller (8 px steps) so all rows fit in one column, down to 100 px tiles.
- **Two columns.** Past that, 4-letter (and shorter) boards split in two: oldest first, left column top to bottom, then the right. Longer words are too wide for two readable columns, so they go straight to the next step.
- **Text lines.** When the board is full at the smallest size, the oldest guesses become compact lines like "TIDE 0–0 · CORN 0–0 · SLAB 2–0" at the top of the guesses (wrapping as needed); the newest stay as tiles.
- **Readable.** Clue numbers stay at least 72 px and names stay readable. The small CALL tag is dropped when tiles are smaller than at the start, or in two columns.
- **Client only.** The server stays at 2026-12-12.2 (deployed); nothing to redeploy.

## 2026-12-12.2

A win is now worth 1 point, shared games are one guess per turn, and a cancel vote can be taken back: "Keep playing" clears it for everyone.

- **1 point per win (solo and shared).** The winner used to get 3 points per letter + 10. Now every win is 1 point, whatever the length. The winner line is "@alex called it: PLANET! +1 pt. 7 guesses." and the winner card shows +1. The scores list ranks by wins and shows points = wins, so points saved under the old rule don't linger (old saved files still load). The server reports the same, so it needs a deploy.

- **One guess per turn (shared rooms).** A clue word used to be free: you could type clue after clue and the turn only passed on a full-length call, so two guesses in a row were both accepted. Now every accepted guess that doesn't win, a clue or a call, passes the turn, including the host's opening word. Rejected words and repeats still don't use the turn, and a second guess in a row gets "not your turn". Your reply to a clue is "Ana · ANT 3–0. Ben's turn now." (it used to end "Still your turn"), and the next player is alerted after every guess. Solo games have no turns and are unchanged. Scoring no longer depends on how many guesses were made.
- **Late alerts say so.** An alert that arrives after the board moved on now starts "The board has moved on." and shows the current board, instead of reading like a fresh turn.
- **Server status.** A clue now comes back as status "wrong_call" with kind "probe" and next set (older clients print "{next}'s turn now" for it; the new client shows it as probed). No new route.
- **Keep playing is a command.** Tapping "Keep playing" under a cancel alert (or typing `keep playing`) used to do nothing, so the earlier cancel vote stayed counted for the rest of the round, and a later `vote cancel` from the other player ended the game at once. Now it tells the server to clear every pending cancel vote for the round.
- **Everyone is told.** The other players' Notas get "@x wants to keep playing. The cancel vote was cleared." with the board. Your own reply is "OK, the cancel vote was cleared. The game goes on." ("Nobody has voted to cancel. The game goes on." when none was pending).
- **Fresh start.** After a clear, the next `vote cancel` starts from zero and alerts the others again. The cancel alert now ends "Type vote cancel to agree, or keep playing to clear the vote."
- **Repeat votes.** If you type `vote cancel` again while your vote is still pending, the players who haven't voted are reminded, at most once a minute (before, a repeat vote sent nothing).
- **Older clients keep working.** They never call keep playing, so for them votes behave as before; an older server answers 404 and the client stays quiet.
- **Server 2026-12-12.2.** Needs a deploy of `nota-server`: new `/rooms/CODE/keep` route, `vote_cleared` event, and the repeat-vote reminder.

## 2026-12-12.1

Nota now says clearly whose move it is and what to do when a shared game is waiting to start.

- **Host:** in the lobby and between rounds, the host now reads "Type start to begin the game, or start 5 to play with 5-letter words (3 to 10). Or just type your first word." This replaces "Play the first word to start." on the alert when a friend joins, "Play the first word to start, or type start 5." on the lobby board, the between-rounds line "Ana plays a word (or types start) for another round.", the "Play a word to start" hint after `fast`/`normal`, the hint on the result pictures, and the reply to `new game` inside a room.
- **Other players:** they read "Waiting for @host to start the game." (the host's real name or @handle) instead of "Waiting for … to play the first word." This includes the alert a non-host gets when someone joins, the lobby board, the reply to `join`, and the reply when they type a word before the host starts. The client uses this wording even if the server still sends the older sentence.
- **Unchanged:** while the host is alone, Nota still says "Play your first word once a friend joins." The leading "@x joined CODE. CODE · N players (…)" part of the join alert is unchanged.
- **Server:** the server's own "waiting for host" reply now uses the new wording too.
- **Inviting someone who is already in your room.** If you invite a friend who is already a player in your current room, Nota no longer sends the invite. It replies "@theopendoorguy is already in RM44 with you." (status `already_in_room`), followed in the lobby or between rounds by the start line for the host ("Type start to begin the game, or start 5 to play with 5-letter words (3 to 10). Or just type your first word.") or "Waiting for @host to start the game." for anyone else, and by "Type board to see it." during a round. Handles match the usual way: any case, with or without the @. If you invite several friends and only some are already in the room, those are named and the others are still invited. The check on the receiving side stays, for invites that cross in flight. Client only.

## 2026-12-11.5

A second Nota on the same computer can now take over turn alerts, and a few silent or blocked moments now answer back.

- **Invite to the room you're already in.** Instead of staying silent, Nota says "You're already in K7P3 with @ana. Type board to see it." (several players: "with @ana and @cy"). Invites to another room are unchanged.
- **Move turn alerts to this Nota.** Two Notas on one computer share one alert link, so the first one to register it got every alert and invite. Now the link remembers (as a hash, never printed) which Nota's routine it belongs to. A Nota that doesn't own it asks, in setup and on its first wake after an update: "Turn alerts are going to another Nota on this computer. Move them here?" with Yes or Keep as is. Yes creates its own turn-alert routine, registers it and tests it; Keep as is is remembered and asked again at most once a day. A link saved by an older version is stamped by the Nota that owns a routine (`nota webhook owner`). New commands: `webhook set --routine-id`, `webhook owner`, `setup-status --my-routines` and `--alerts-choice keep`.
- **New shared game between rounds.** In the lobby or between rounds, `new shared game` now offers "You're in K7P3, between rounds. Close it and open a new room?" The host closes the room for everyone (a non-host leaves it), then the new room opens. During a round it still says to type `leave` first.
- **Playbook.** "update Nota" runs `git pull --ff-only` in /workspace/nota and then the after-an-update steps, which now include the alerts owner check.
- Tests: updated the simulation test to the current win message.
- **Client only.** The server is unchanged (2026-12-11.4); no deploy is needed. A vote to cancel still ends only the round, and turn order is unchanged.

## 2026-12-11.4

Players with a claimed X handle now show as @handle in shared games, and a vote to cancel now alerts the other players.

- **Why a player showed as "host".** The room takes the name the client sends, and the client sent the chat's own label for the owner ("host"), not the claimed handle. The invite card was right because it carries the verified handle separately. Now a Nota with a claimed handle creates and joins rooms as @handle. Without a handle the chat's label is still used.
- **Handle claimed later.** A Nota that joined before it held a handle (and any room made before this version) asks the server once, on its next room action, to rename it: the server checks the owner key against the handle, renames the player (made unique if needed) and moves the player's rows, score and last win over. Retried at most every 10 minutes if it fails.
- **Votes to cancel now reach the other players.** The server used to send nothing when a vote didn't end the round yet, and the client's event filter didn't know a vote event, so a lone vote in a two-player room just sat there. Now each player who hasn't voted gets a `vote_cancel` alert ("@x wants to cancel the game (1 of 2 votes). Type vote cancel to agree, or keep playing.") with a board and "Cancel the game" / "Keep playing" buttons. A vote that ends the round already sent `game_over` (cancelled) to everyone else, and still does.
- **The voter's own reply says how to get out.** After a vote that doesn't end the round: "Ana votes to cancel: 1 of 2 needed (2 players). Waiting on the other player, or type leave to quit now (in a 2-player game that ends it)." With 3 or more players it says only you drop out and the game goes on while 2 or more are left. Leaving always works, so nobody is stuck if the others won't vote.
- **Server 2026-12-11.4.** Needs a deploy of `nota-server`: new `/rooms/{code}/rename` route and `vote_cancel` event. Older clients ignore the new event; older servers answer 404 to the rename and the client tries again later.

## 2026-12-11.3

Nota now asks for your X handle as its own step, so friends can invite you.

- **Handle step in setup.** SETUP.md asks for the X handle on its own, never bundled with the webhook key, and no longer shows "Start a game / Later" while that question is open (it shows only once the handle is set or skipped). Right after `nota webhook set` saves the key, the reply is "Turn alerts are on. Last step: what's your X handle, so friends can invite you? Or say skip." (only while no handle is saved and the owner hasn't skipped).
- **Confirm, never guess.** If Nota has the owner's own X connector with an authenticated-user ("me") lookup, it reads the handle there and asks "Is your X handle @x? Yes / No, it's different / Skip for now" before running `nota handle set`. With no connector it asks plainly (a widget with "Skip for now", or just type it). It never claims a handle the owner hasn't confirmed.
- **`setup-status` flags it.** New `handle_missing`: true whenever no handle is saved and the offer isn't `skipped`, even after it was `asked`. The `setup status` reply then ends with the handle question.
- **A nudge, at most once a day.** While a handle is missing, `new shared game` and `join` replies get one line: "Friends can't invite you by @handle yet. Tell me your X handle to turn that on." (`handle_nudge` is true on that reply). Never in `nota event` runs, never after skip.
- **Friendlier invite reply.** When the invited handle isn't claimed: "@x hasn't turned on invites by handle yet (their Nota may not have their X handle). Send them the code K7P3. If they have Nota, they can tell it their X handle."
- **Server unchanged.** Still 2026-12-11.2; no deploy needed. These are client and playbook changes only.

## 2026-12-11.2

Nota now notices when its turn alerts start failing and repairs them on its own.

- **Self-repair flag.** When a wake or ping to a handle's or player's hook is refused (HTTP 4xx), the server records when, how often and the last status. Every later answer to that Nota (handle calls with its owner key, room calls with its token) carries `alerts_broken`. The engine adds `alerts_broken` and `alerts_hint` to the next command output (once per run of failures, again after 12 hours), and `setup-status` reports it. A 2xx wake or ping, or `nota webhook set`, clears it. No extra wakes.
- **Repair.** The playbook fixes it without asking: a missing "Nota turn alerts" routine is recreated, registered and tested; a routine that's on is re-registered and tested; a paused routine is never resumed on its own (Nota asks the owner first).
- **Cautious handle release.** The server releases a claimed handle only after at least 3 refused wakes or pings (401, 403, 404 or 410) over at least 7 days, with no 2xx in between and no call from its Nota in that time. Timeouts and 5xx never count. Releasing drops the hook, key hash and pending invites. If the old Nota comes back, it claims the handle again if it's free and tells the owner (`handle_notice`).
- **Server 2026-12-11.2.** Needs a deploy of `nota-server`. Older Notas ignore the new fields.

## 2026-12-11.1

Nota now checks that its turn-alert link still works, and fixes a dead one during setup.

- **Webhook ping.** New server endpoints `/handles/{handle}/ping` (owner key) and `/rooms/{code}/ping` (player token) send a harmless `ping` event to the hook the server has for this Nota and return the HTTP status (never the URL or key). The answer is reused for 30 minutes after a 2xx and 2 minutes otherwise, with at most 6 fresh pings an hour per hook record. `nota event` ignores `ping`, so the routine run ends quietly (older Notas ignore it too). `nota webhook test` pings and waits up to a minute.
- **setup-status.** Adds `webhook_ok` (true, false or null), `webhook_check`, `webhook_http` and a `webhook_hint` when the link is broken. The first ping waits up to about 4 seconds; `--no-ping` skips it.
- **Setup and after-update.** When no "Nota turn alerts" routine exists but a link is saved, Nota pings it. It leaves the link alone only when the ping gets a 2xx; otherwise it creates the routine and re-registers it, which also re-points the invite handle. Previously a leftover link to a deleted routine stayed, setup said alerts were on, and invites came back "queued".
- **Invite reply.** When a friend's Nota refuses the wake (HTTP 4xx), the reply says "@x's Nota alerts look broken, so they didn't get the card. Send them the code K7P3 and ask them to type setup status." A slow or missing answer still says "queued". The server adds `wake` to queued results; `status` is unchanged for older clients.
- **Server 2026-12-11.1.** Webhook fetches clear their timer once the hook answers, so a delivery no longer holds its Durable Object for the full two minutes. Needs a deploy of `nota-server`.

## 2026-12-10.1

Invites now arrive as a Nota card with Join game and Not now buttons, and show who invited you by their X handle.

- **Invite card.** When a friend invites you, your Nota posts a card: the inviter's @handle, the room code in big letter tiles, the word length and the time left, then a question with **Join game** (`join CODE`) and **Not now**. If buttons can't be shown, the card comes with "Type join to play." If you're already in another room, there are no buttons and the card says to leave first.
- **Inviter's handle.** The inviting Nota proves its own claimed handle to the server (with its owner key), and the invite carries it. Without a claimed handle, or before the server update is deployed, the card and `invites` show the inviter's room name instead.
- **`not now`.** A new harmless command (the second button): the invite stays waiting until it expires. Quiet when no invite is waiting.
- **`invites`** lists the inviter's @handle and hours left. Joining with `join CODE` now also clears the invite to that room.
- **Server 2026-12-10.1.** `/rooms/{code}/invite` accepts `from_handle` and `owner_key`; invites carry `fromHandle` when they match. Needs a deploy of `nota-server`.

## 2026-12-04.2

The host's first word starts a shared round once a friend has joined.

- **Play a word to start.** In a shared room with two or more players, the host's first word starts the round and counts as their first guess (the same between rounds). An invalid word is rejected and starts nothing. The room keeps its length and speed. Friends who type a word in the lobby are told they're waiting for the host; a host who is still alone is asked to invite a friend.
- **Fast in the lobby.** The host can type `fast` or `normal` in the lobby or between rounds to set the turn speed without starting. `start`, `start 5`, and `start 5 fast` still work.
- **Help and guide.** Help, the playbook, and the how-to-play guide cover playing a word to start.

## 2026-12-04.1

The host can start a shared game with faster 2-minute turns.

- **Fast turns.** `start 5 fast` (or `start fast`, `fast start 5`) gives 2-minute turns plus the same 1-minute warning. The default is still 5-minute turns. The room keeps the chosen speed for later rounds until the host restarts with `normal`.
- **Help and guide.** Help lists `start 5 fast`. The how-to-play guide covers the fast option.

## 2026-12-03.13

Player messages are shorter, and you can type help any time for tips and commands.

- **Shorter copy.** Turn prompts, turn alerts, lobby, start, join, invite, guess, end-of-round, cancel, and error messages are one or two short lines. They keep what you need to act and drop details the board already shows.
- **Help.** Type `help`, `?`, or `commands` any time, including mid-game. It never uses a turn or changes the room. You get quick tips and a compact command list. New games mention `help` once so it's easy to find.
- **Setup.** The invite handle prompt and the first-conversation hello in SETUP.md are shorter too.

## 2026-12-03.12

Turn alerts are sent in the background and are no longer cut off if they take more than half a minute to post the board.

- **Wakes.** `your_turn` and `room_closed` (and the other room alerts) are posted in the background, so nothing in the room waits on them. The server does not abort that webhook for two minutes, so a slow or cold routine can finish instead of being cancelled.
- **Invites.** "Invite sent" is still a quick check (about 5 seconds). If the wake has not answered by then, the reply is queued plus the room code, but the same wake is left running so it can still arrive.
- **Logs.** The server logs each webhook's HTTP status and how long it took (never the URL or key).

## 2026-12-03.11

Turn-alert wakes now have 30 seconds to post the board, and a timer tick no longer blocks the room.

- **Wakes.** The server waits up to 30 seconds for the turn-alert webhook (20 seconds was still not enough for a routine to finish and post). Invites stay a 5-second check.
- **Timers.** The 1-minute warning and skipped-turn wakes no longer hold the room while the webhook runs, so `board` and guesses are not stuck behind a slow alert.

## 2026-12-03.10

Turn alerts now have time to post the board in the friend's chat, and a missed wake shows up when they type anything.

- **Wakes.** The server waits up to 20 seconds for the turn-alert webhook (it was 5, which cut off the routine after a brief spinner). "Invite sent" is still a 5-second check.
- **Routine.** The "Nota turn alerts" prompt tells the run to call WakeParent so the message and board appear in this chat, and to run `nota event` immediately (no reading other files first). After an update, Nota updates that prompt on the existing routine.
- **Catch-up.** If a wake is missed, the next message in the room (including chatter, or a word played off-turn) shows the current board and the last move.

## 2026-12-03.9

Invite sent only appears after the friend's Nota received the wake; otherwise the invite is queued and you get the room code.

- **Delivery.** The server waits for the friend's turn-alert webhook to answer with HTTP 2xx before saying the invite was sent. A timeout or error no longer looks like success. The invite is still stored, and they can type `invites` or `join` (or `join CODE`) even if the wake never arrived.
- **Handle webhook.** Re-claiming a handle without a webhook URL no longer clears a webhook that was already saved for that handle.

## 2026-12-03.8

In a shared lobby, the host can type vote cancel to close the room; a lone player mid-round can cancel at once.

- **Closing a room.** In the lobby or after a round, the host types `vote cancel` (or `cancel`) to close the room for everyone. Anyone else who types it just leaves, so they don't end the room for the others. The reply is "Room CODE is closed. Type new game to play solo, or new shared game."
- **One player mid-round.** `vote cancel` shows the word and closes the room immediately.
- **Two or more mid-round.** Majority voting is unchanged: more than half of the players ends the round, the host can type `start` again, and a later `vote cancel` closes the room.

## 2026-12-03.7

Vote cancel in a shared room no longer crashes when no round is in play.

- **vote.** `vote cancel` (or `vote`) in a shared lobby or after a round ends replies with the room status. It had copied a check from guesses that used a name that does not exist, and the engine crashed instead of replying.

## 2026-12-03.6

Setup now lives in the repo, existing bots can turn on invites after an update, and you can report a problem from the guide.

- **SETUP.md.** A new Nota's first conversation follows this file (picture, turn alerts, the invite offer, a hello that attaches the guide PDF, never a web link). If turn alerts or a handle are already registered on the box, the new copy notes that and leaves them alone.
- **After an update.** On the first wake with a new version, if invites aren't on, Nota asks once: "New: friends can invite you by X handle. Tell me your handle to turn it on (or say skip)." It remembers the answer and does not ask again.
- **setup-status.** `nota setup-status` reports whether the webhook and handle are set (never the keys).
- **report a problem.** Type `report a problem` or `feedback`. Nota drafts a short report, shows it, and sends it only after you say yes.

## 2026-12-03.5

Type guide (or how to play) and Nota sends the how-to-play guide as a PDF.

- **guide.** `guide` or `how to play` returns a short message and attaches `Nota-How-to-Play.pdf` in `files` (the pictures stay in `images`). `rules` mentions it. Works in a solo game and in a shared room.
- The PDF lives in the repo, so a new Nota can send it without fetching a web page.

## 2026-12-03.4

You can invite friends to a shared game by their X handle: type invite @ben in your room, and they type join.

- **invite @handle.** In a shared room, anyone can type `invite @ben` (up to 5 handles, before the first round or between rounds). If Ben's Nota has turned on invites, it tells him right away: "Ana invited you to a shared game (5 letters). Type join to play." If not, Nota says "@ben hasn't set up Nota invites yet. Send them the code K7P3 instead." Up to 10 invites per room per hour; invites last 24 hours or until the room closes.
- **join and invites.** Plain `join` accepts the newest invite (with none waiting, it is still a guess in a solo game); `join K7P3` works as before. `invites` lists the ones waiting.
- **Turn on invites (owner).** Give Nota your X handle and ask it to turn on invites (`nota handle set @you`). It's opt-in; the first Nota to claim a handle keeps it, and only that Nota can change it, read its invites or release it (`nota handle clear`). Invite wakes use the same "Nota turn alerts" routine.
- Room messages now mention `invite @name` next to the code.

## 2026-12-03.3

After a shared round, friends can join with the room code, and the host can pick the next word's length with start 5.

- **Join after a round.** When a shared round ends, the result message includes the room code and how to start another: the host types `start` (or `start 5` for a 5-letter word), and friends can still `join CODE`.
- **start N.** In a shared room the host can type `start 5` (any length from 3 to 10) to set the length for that round and later ones. Plain `start` keeps the room's current length (random if none). A number outside 3 to 10 gets the same short note as `new game 99`.

## 2026-12-03.2

The board is a wider card that fills the chat, a finished game waits for you to type new game, and you can pick the word length.

- **Wider board.** Same notebook style as before (title, empty row at the top, names on the left, clues on the right, paper and spine), on a wider card so it fills a phone chat bubble. Tiles, letters, names and clues are larger, and the clue numbers sit near the right edge. Height still follows how many guesses are on the board.
- **No auto-start.** After a win or a cancel, Nota shows the result card and waits. Type `new game` to play again. A word typed in between gets a short nudge.
- **Pick a length.** `new game 5` (or any length from 3 to 10) hides a word of that length; plain `new game` is still random. `new shared game 5` sets the room's length. A number outside 3 to 10 gets a short note naming the range.

## 2026-12-03.1

You can now play one game with friends who have their own Nota: type new shared game, share the room code, and take 5-minute turns.

- **Shared games.** `new shared game` gives a room code like `K7P3`; friends type `join K7P3` to their own Nota (2 to 8 players); the host types `start`. Everyone's Nota draws the same board, with each player's colour dot and whose turn it is. `board`, `scores`, `vote cancel` (more than half of the players) and `leave` work in the room. Solo games are untouched and come back after `leave`.
- **Turns.** Join order, host first. On your turn, type words for clues; a full-length word is your call and ends your turn. Out-of-turn words get "not your turn, it's X's". 5 minutes per turn, then a "1 minute left" note, then the turn passes. If nobody plays for two full rounds the game stops and shows the word.
- **Turn alerts.** With a routine webhook saved (`nota webhook set`), the server wakes this Nota for your turn, the 1-minute warning, a skipped turn, the end of the game, the start, and players joining or leaving. `nota event` turns each wake into a message, re-reading the room so nothing from the payload is posted as is.
- **Server.** `server/`: a Cloudflare Worker with one Durable Object per room on the free plan. It holds the word (never sent before the game ends), checks words, works out clues and scores, enforces turns, rate-limits (30 requests a minute per player, 20 new rooms or joins a minute per address), and closes rooms after 24 hours idle. No accounts; only display names.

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
