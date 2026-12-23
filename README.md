# Nota

A multiplayer hidden-word game played in a chat. Nota hides a real English word and shows one slot per letter on a wide board picture that fills a phone chat. You type any real word up to that length, and Nota answers with a two-number clue **A–B**: A = letters in common, B = how many of those are in the same slot. A word of the full length is a call. First right call wins.

Copyright (c) 2026 RealOpenArmy. All rights reserved. Source-available, **non-commercial** license: see `LICENSE`, `TERMS.md` and `NOTICE.md`. "Nota", the logo and the art are not licensed for other products.

- `GUIDE.md`: how to play. In chat, type `guide` (or `how to play`) for the PDF (`Nota-How-to-Play.pdf`), or `video` for the explainer video (`Nota-explainer.mp4`).
- `SETUP.md`: first-conversation steps for a new Nota (the getting-started skill just installs the repo and follows this file).
- `PLAYBOOK.md`: how the bot runs games (operating manual, kept short).
- `CHANGELOG.md`, `VERSION`.
- `server/`: the shared-game server (Cloudflare Worker + Durable Objects), see `server/README.md`.

## Play with friends

Each friend runs their own copy of the Nota bot. One types `new shared game` and gets a room code (like `K7P3`), then invites friends with `invite @handle` (their Nota tells them; they type `join`) or texts them the code (they type `join K7P3` to their own Nota); the host types `start` (or `start 5` for a 5-letter word). Turns go in join order, host first: 5 minutes each with 2 or 3 players, 3 minutes with 4 or more, or 2 minutes with `fast`, with a 1-minute warning before the end. On your turn, type words for clues; a full-length word is your call and ends your turn. Every Nota draws the same board from the server, with each player's colour dot and whose turn it is. With turn alerts on, the server wakes each player's Nota when it's their turn (see `PLAYBOOK.md`).

## Play vs. Bot

Type `vs bot` (also `vs. bot`, `play vs bot`, `vs grok bot`) and pick a level: **Casual**, **Sharp** or **Ruthless**. Or start directly, like `vs bot sharp` or `vs bot ruthless 6`. Without a length the word is a random 4 to 6 letters; any length from 3 to 10 can be named. You go first, there is no timer, and Grok Bot never sees the secret: it plays only from the guesses and clues on the board and may use shorter probe words. Casual works mostly from the last 4 board rows. Mid-round turns show just the clean board; Grok Bot adds a short line only at the opening and at the win or loss, and `banter off` turns those off. After a round: **Rematch (Casual/Sharp/Ruthless)**, **Change level** and **Not now**. `scores` shows your vs. Grok Bot record overall and by level. The welcome "Play?" card offers Play solo, vs. Bot and Play with a friend.

During an active round, a guess with punctuation stuck to it, like `Haha, fair enough`, gets a one-line nudge instead of silence: "Send one word to guess." in solo and vs. Bot (vs. Bot also nudges `Haha fair enough`), or "Use a space after your guess for banter (like PLANT beat that), or send one word to guess." in a shared room.

## Install

    bash install.sh        # idempotent; ends with "nota ok <version>"

Creates `venv/` (Pillow, NumPy, pytest), builds word lists if missing, pre-draws the board paper (`nota warm`), links `bin/nota` into `~/.local/bin`.

## Engine commands

Every command prints one JSON line:

    {"status": "...", "message": "<text to post>", "image": "<first image or null>", "images": ["<path>", ...], ...}

| Command | Does |
|---|---|
| `nota say --chat C --player P [--msg ID] "<raw chat text>"` | Route a chat message. `status: ignored` if it is not for Nota. The entry point the bot uses. |
| `nota new --chat C --player P [--length N]` | Start a game if none is active, else `game_active`. `--length` picks 3 to 10 letters; plain is random. A finished game is never restarted automatically. |
| `nota guess --chat C --player P WORD` | Guess: real word, 1..length letters. Full length = call. |
| `nota vote --chat C --player P [cancel]` | Vote to cancel. |
| `nota board --chat C` | Current board. |
| `nota scores --chat C` | Leaderboard. |
| `nota rules` / `nota help` | Rules text. |
| `nota guide` | The how-to-play PDF (`files`). |
| `nota video` | The explainer video (`Nota-explainer.mp4`, in `files`). |
| `nota setup-status [--handle-offer asked|skipped] [--no-ping]` | Whether the turn-alert webhook and invite handle are set (never the keys), the playbook version, `ask_handle` / `handle_prompt` when the owner should be offered invites, and `handle_missing` (`true` whenever no handle is saved and the offer isn't `skipped`, even after it was `asked`). `--handle-offer` records that they were asked, or said skip. With a webhook saved, it also asks the server to ping the hook it has for this Nota (the handle's, else a room's): `webhook_ok` is `true` (2xx), `false` (refused, broken or missing; `webhook_hint` says what to do) or `null` (no answer yet, or nothing to check), with `webhook_check`, `webhook_http` and `webhook_checked_via`. Also `alerts_broken` (the server flagged this Nota's hook, or the ping was refused) and `handle_notice` (the handle was auto-released; see below). The first ping waits up to about 4 s; the server reuses the answer (30 min after a 2xx, 2 min otherwise), so repeat calls are quick and don't wake the routine again. `--no-ping` skips it. |
| `nota event --chat C '<webhook JSON>'` (or `-` for stdin) | Handle a shared-game turn alert. Re-reads the room from the server and returns the message to post, or `ignored` (stale, duplicate, another room, not in a room). |
| `nota handle set @x` / `show` / `clear` | Opt in to direct invites: claim the owner's X handle on the server for this Nota. A random owner key is made on first use and kept in `state/shared/handle.json` (mode 600); the server stores only its hash, so the first claim wins and only this Nota can update it (e.g. a new webhook), read its invites or release it. `show` never prints the key. |
| `nota webhook set --url URL [--key KEY] [--routine-id ID]` / `show` / `clear` / `test [--wait S]` | This Nota's turn-alert webhook (a routine webhook URL and its sender key; when `--key` is omitted, reads `ROUTINE_WEBHOOK_SECRET_<ID>` from the environment; `Bearer ` prefix optional). Stored in `state/shared/webhook.json` (mode 600) and sent only to the server. `show` never prints the key. `test` pings the registered hook and waits (default 60 s) until it answers (recording a pending repair flag if it fails). |
| `nota server` | The shared-game server URL in use. |
| `nota warm` | Pre-draw the paper backgrounds (about 4 s, once). |
| `nota avatar [--out PATH]` | Render the profile picture. |
| `nota version` | Print VERSION. |

`nota probe` and `nota call` are old names for `nota guess`.

`--msg ID` makes a call idempotent: the same message id returns the stored result (`"duplicate": true`) and changes nothing.

What `say` does with a message:

- `new game` (or `new game 5`, 3 to 10 letters), `vote cancel`, `board`, `scores`, `rules`, `help`, `guide` (or `how to play`): that command. `guide` attaches `Nota-How-to-Play.pdf` in `files` (not `images`). `video` attaches `Nota-explainer.mp4` in `files`. After a win or cancel nothing restarts by itself; type `new game`.
- `new shared game` (or `shared game`), `join CODE`, and, inside a shared room, `start` (or `start 5`) and `leave`. Outside a room `start` and `leave` are ordinary words, as before.
- Plain words (2026-12-19.1): `quit room`, `exit room`, `close room` and `cancel invite` mean `leave`; `new multiplayer game` / `start multiplayer game` mean `new shared game`; `start new game` asks "Solo, or with a friend?" with Play solo / Play with a friend buttons; "start a shared game and invite @ben", "new game with @ben" and "play with @ben" open a room and invite @ben in one step. In a shared room's lobby or between rounds, a bare `quit` or `exit` asks "Did you mean leave?" (Leave / Stay) instead of being a guess; during a round it is a guess. After a solo win or cancel, a Rematch button starts a new game of the same length; after a shared round, the host gets Rematch (same length) and New length. Solo phrasings: `play solo`, `solo`, `solo game`, `new solo game` and `start new game solo` (optionally with a length) start a solo game; inside a shared room they ask "You're still in K7P3. Leave K7P3 to play solo?" (Leave K7P3 & play solo / Stay in K7P3) instead of leaving. During a 4-letter round bare `solo` is a guess.
- Board pictures (2026-12-19.1): boards are saved 1080 px wide (about 4 times smaller JPEG files). Optional dark mode, off by default and saved per chat: `dark mode` / `light mode` (bare `dark` / `light` too, except during an active round of that word's length). Footer hint and compact text lines on long boards are larger for phones.
- `invite @handle` (up to 5 handles, each with `@`; any player, in the lobby or between rounds), `invites` (pending invites to this Nota's handle, with the inviter's @handle and hours left), `not now` (the invite card's second button: the invite stays pending; quiet when none is waiting), and plain `join` (accepts the newest invite; with no invite waiting it is still a guess during a solo game, and inside a room it stays a word).
- Shorter messages (2026-12-18.2): `new shared game` replies "Room K7P3 is open." with `question` and `buttons` ["Invite a friend" = `invite a friend`]; `invite a friend` replies "Who should I invite? Type invite @handle."; `invite @handle` (or `invite a friend`) before a room is open replies "No room yet." with `buttons` ["Open a room" = `new shared game`]; "How do I open a room?" (and similar) replies "Tap Open a room, then invite @handle." with the same button; inviting this Nota's own handle replies "That's your own handle. Invite a friend with invite @handle."; a refused invite wake replies "@handle didn't get the invite. Send them code K7P3." with that friend's handle. The bot shows `buttons` as a question widget, like the invite card's.
- While the chat is in a shared room, words, `vote cancel` (or `cancel`), `board`, `scores` and `rules` go to the room on the server; the solo game state is not touched. In the lobby or after a round, the host's `vote cancel` closes the room; anyone else just leaves. Mid-round with one player, cancel closes the room at once; with two or more, majority voting is unchanged.
- One word, with or without trailing `.!?,`: a guess. An old `probe` or `call` prefix before the word is still accepted.
- Anything else, or a lone word when no game is running, or lone chatter that is not a word (`lol`, `hahaha`): `ignored`.

2026-12-22.1: `vs bot` (also `vs. bot`, `play vs bot`, `vs grok bot`, optionally with a level and a length) starts a one-on-one game against Grok Bot; without a level Nota asks Casual / Sharp / Ruthless; random length is 4 to 6 letters (3 to 10 explicit); you go first; no timer; the bot uses only public board rows; mid-round replies are the clean board, with bot lines only at the opening and the end (`banter off` hides them); after a round the buttons are Rematch (<level>), Change level and Not now; `scores` adds a vs. Grok Bot record by level; the welcome "Play?" card adds vs. Bot; badly formatted guess-plus-note messages during an active round get a one-line nudge.

2026-12-21.1: the banter hint shows once per player (on the first YOUR TURN board for non-hosts, never after `banter on` / `banter off`); `stop the game`, `end game`, `quit game`, `cancel game` and similar phrases vote to cancel the round on or off turn, bare `stop` / `quit` mid-round ask Guess STOP / Vote to cancel when legal, and bare `leave` mid-round adds **End this round (stay in room)**; with `banter off`, a multi-word message during a round gets "Banter is off. Send one word to guess, or type banter on."; 86 everyday words (ramen, boba, matcha, emoji, podcast, email, wifi and more) are allowed guesses; when everyone else leaves, no "Another round?", just **Play solo** and **Leave room**; "Not your turn" is suppressed for 10 seconds after a timeout notice; the update note only appears on solo start or round end; after a timeout only the player who ran out of time is told, the next player gets the board with the YOUR TURN badge, and waiting players hear nothing.

2026-12-20.3: per-chat `banter off` / `banter on` (and natural variants like `no banter`, `mute banter`, `turn off banter`, on by default) hides incoming banter and the round-1 hint and stops multi-word replies from being played as guesses; mid-round single-word commands (`leave`, `board`, `rules`, `help`, `scores`, `cancel`, `close`, `invite`) skip the "Guess WORD" button whenever the word is already on the board or longer than the board (running safe commands directly and showing a clean 2-button confirm for destructive ones); failed `game_started` and `your_turn` webhooks automatically retry once ~25 s later via Durable Object alarm with the same idempotency key (never retrying on 2xx), and the client shows a one-line pending-invite reminder at most once per invite ID; the board's `N LETTERS` header is bolder on mobile (light and dark) and round-start with host banter keeps the word length visible (`10 letters · @host: note`); `start game` outside a room uses the clearer solo opener ("No shared room open, so I started a solo game. Type new shared game to play with friends."); and the server tracks strictly anonymous daily/all-time friction counters exposed at `GET /admin/stats` (protected by `ADMIN_KEY`).

2026-12-20.2: outside a shared room, `start game` (or `start game N`, `start N`) starts a solo game like `new game`; during a solo game bare `leave` asks Guess LEAVE / End game, and `leave game`, `quit game`, `exit game` ask End game / Keep playing (Keep playing replies "OK, keep playing. Type a word to guess."); with no game, and for `leave room`, `quit room`, `exit room` outside a room, Nota says you're not in a room or no game is running; bare `invite` explains `invite @handle` and `invites`, or on a 6+ letter board asks Guess INVITE / How to invite; the player who started a solo game can `vote cancel` before the first guess; after a chat message that starts, joins or opens a game or ends a round, Nota may append "Update available (<version>). Type update Nota to get it." once per version (GitHub VERSION checked at most every 6 hours, cached in `state/.update_check.json`, silent when offline).

Unreleased (batch-2026-12-20): catch-ups are board-first (`message` is empty, or only `@sender: note` when the latest move has banter; `not_your_turn` keeps its own short text with the board attached), late or duplicate wakes for a board the chat already saw come back `ignored` with `stale: true` (also a `turn_skipped` after the round ended or the turn moved on), a late `your_turn` after the turn passed is a `catch_up` without the YOUR TURN badge, bare `close` asks "Did you mean to guess CLOSE, or leave the room?" with Guess CLOSE / Leave room (Close room when alone) during a round and acts like `cancel` in the lobby or between rounds, and round 1 of a shared room adds one line "Add banter after your guess, like PLANT beat that." to the opening message.

Shared statuses: `disambiguate`, `shared_created`, `shared_joined`, `invited`, `invites`, `no_invites`, `not_now`, `in_room`, `room_closed`, `started`, `game_active`, `probed`, `wrong_call`, `won`, `not_your_turn`, `repeat`, `rejected`, `vote_recorded`, `cancelled`, `board`, `scores`, `left`, `room_closed`, `rate_limited`, `error` (server unreachable); events: `your_turn`, `one_minute_left`, `turn_skipped`, `game_over`, `game_started`, `player_joined`, `player_left`, `invited`, `room_closed`, `vote_cancel` (another player voted to cancel and the round isn't over: `message` plus `question` "Cancel the game?" and `buttons` "Cancel the game" = `vote cancel` / "Keep playing" = `keep playing`, which the engine ignores).

Statuses: `started`, `game_active`, `probed` (clue; in shared rooms the clue also passed the turn), `wrong_call`, `won`, `repeat`, `rejected`, `vote_recorded`, `cancelled`, `board`, `scores`, `rules`, `guide`, `no_game`, `ignored`.

Extra fields: `a`, `b` (clue), `length`, `word` + `winner` + `points` (on `won`), `word` + `votes` + `needed` + `active` (votes), `leaderboard`.

## Rules implemented

- Clue: A = multiset intersection of letters; B = same letter, same slot from the left.
- Repeated letters count once per copy in both words (GUIDE.md shows it with the secret APPLE: POP 2–1, PUPPY 2–1, PALE 4–0, PULP 3–0). A guess longer than the hidden word is rejected.
- Guess: any word in `data/words_valid.txt`, 1..length letters. A repeat of an already-tried word returns its clue without a new row. A full-length word is a call.
- Solo: calls are free and unlimited, wrong ones just show their clue; no cap on guesses. Shared rooms: one guess per turn. Every accepted guess that doesn't win, a clue or a call, passes the turn (rejected words and repeats don't). Points never depend on how many guesses were made or on the word's length.
- Score (winner only): 1 point per win, whatever the length (was 3 per letter + 10). The leaderboard ranks by wins and shows points = wins, so scores saved under the old rule don't linger.
- Vote: only players who guessed in this game may vote. Active = guessed or voted within 600 s. Passes when valid votes > half of active players; votes of players gone inactive drop off. On pass: reveal, close with no winner, start a new game.

## Shared games

`nota/shared.py` is a small client (urllib, 6 s timeout, one retry; moves are retried only when the server was unreachable, so a guess is never sent twice). The server holds the secret, the turn order, the timers and the scores; the engine only renders. Per chat it keeps the room code and a random player token in `state/shared/<chat>.json` (mode 600). `--msg ID` dedupes shared moves too.

Server URL: `NOTA_SERVER`, else `state/shared/server.txt`, else `server.txt` in the project, else `https://nota-server.openarmyqa.workers.dev`.

Turn alerts: the player's Nota registers its webhook (URL + optional sender key) when it creates or joins a room, and `nota webhook set` updates rooms it is already in. The server POSTs `{"context": "...", "nota_event": {"v":1, "id", "type", "room", "round", "player", "at", ...}}` with `Authorization: Bearer <key>` and `Idempotency-Key: <id>`. `nota event` uses the payload only to know *what* happened: it checks the room and event id, then reads the room with its own token, so a forged or replayed payload can't put new text in the chat. A `ping` event (`{"type": "ping", "id", "room", "handle?"}`, sent only when this Nota asks for a setup check) is always `ignored`; each ping still wakes the routine once, which is why the server reuses ping answers and allows 6 fresh pings an hour per hook record.

Self-repair flag: when a wake (`invited` or a turn event) or a ping to a handle's or player's hook is refused (HTTP 4xx except 408/429), the server records it on that handle or player (first and last time, count, last status). Every later authenticated answer to that Nota (handle calls with the owner key; room calls with the player token, e.g. `state`, `invite`, a guess) carries `alerts_broken: {scope, since, at, count, http}`. The client keeps it in `state/shared/alerts.json` and adds `alerts_broken` + `alerts_hint` to the next command output (once per run of failures, again after 12 hours; never to `nota event`), and the playbook repairs the routine. A 2xx wake or ping, or `nota webhook set` (a re-claim or `/webhook` with a hook), clears it. No extra wakes are sent for this.

Cautious handle release: the server releases a claimed handle only after at least 3 refused wakes or pings with 401, 403, 404 or 410, at least 7 days apart from the first to the last, with no 2xx in between and no authenticated owner-key call since the first (an active Nota is never released). Timeouts, 5xx, 408 and 429 never count. Releasing deletes the hook, the key hash and pending invites, so invites get "hasn't set up invites" with the code. The old Nota's next handle call gets 401; the client then claims the handle again with its key if it's still free (`handle_notice` explains it), or drops the local handle if another Nota took it. Constants: `RELEASE_STATUSES`, `RELEASE_MIN_REJECTIONS`, `RELEASE_MIN_SPAN_MS` in `server/src/logic.ts`.

Room names (2026-12-11.4): a Nota with a claimed handle creates and joins rooms as `@handle` (`room_name()`), not the chat's label. A Nota that joined before it held a handle (or before this version) asks the server once, on its next room action, to rename it: `POST /rooms/CODE/rename` with its token, the handle and the owner key; the server checks the key against the handle record, renames the player (made unique if needed) and moves its rows, score and last win. A failed rename (an older server, no network) is retried at most every 10 minutes; `name_handle` in the room record marks it done.

Board picture (client only, 2026-12-12.3, server unchanged at 2026-12-12.2): every guess is drawn, solo and shared. One column at the usual tile size while the rows fit under MAX_PAPER_H (2520 px); then the tiles shrink in 8 px steps to MIN_TILE (100 px); then two columns (word lengths up to 4; longer words are too wide for two columns at 100 px); then the oldest guesses become compact text lines (WORD A–B). The old 12-row cap and the "+ N earlier guesses" line are gone. Layout is pure arithmetic in render.board_layout(n, rows).

Client-only changes in 2026-12-11.5 (server unchanged): an invite to the room the chat is already in answers "You're already in K7P3 with @ana. Type board to see it." (`invite_in_room`); `webhook set --routine-id` stores a hash of the owner routine's id in `webhook.json` so a second Nota on the same folder can tell the link isn't its own (`setup-status --my-routines` returns `webhook_is_mine` and `move_alerts_due`; `--alerts-choice keep` delays the question a day; `webhook owner` stamps a pre-11.5 link); and `new shared game` in a lobby or between rounds returns `confirm_new_room`, whose `new shared game [N] confirm` makes the host close the room (the server's host vote) or a non-host leave, then creates the new room.

Handle reminder (client only, 2026-12-11.3): `nota webhook set` replies with `message` ("Turn alerts are on.", plus "Last step: what's your X handle..." while `handle_missing`) and marks the offer `asked`; `new shared game` and `join` replies add one reminder line at most once a day (`setup.json` `handle_nudge_at`) while no handle is saved and the offer isn't `skipped`, with `handle_nudge: true`; `nota event` never does. The server needed no change.

Direct invites: `invite @x` posts to `/rooms/CODE/invite`; the room checks the token, the room state (lobby or over) and its budget (10 invites per room per rolling hour), then hands each handle to that handle's record (a Durable Object named `@x`). A claimed handle stores the invite (24 hours, newest 20) and, if it has a webhook, gets an `invited` event (`{"type": "invited", "id", "room", "from", "length", "handle", ...}`). The inviter learns "sent" only after that webhook returns HTTP 2xx; if the wake fails or there is no webhook, the invite is still stored and the reply is "queued" plus the room code (they can type `invites` or `join`). Each queued result also carries `wake`: `rejected` (the hook answered 4xx, e.g. a deleted routine or a wrong key), `no_answer` (not answered within about 5 s; the wake keeps running), `failed` (5xx or a network error) or `no_hook`. For `rejected` the reply says "@x's Nota alerts look broken, so they didn't get the card. Send them the code K7P3 and ask them to type setup status."; older clients ignore `wake` and keep the queued wording. Unclaimed handles come back as `not_set_up`, which the client words as "@x hasn't turned on invites by handle yet (their Nota may not have their X handle). Send them the code K7P3. If they have Nota, they can tell it their X handle." Anyone else asking about a handle gets the same 401 whether it exists or not. `nota event` checks an `invited` event against `/handles/x/invites` (owner key) before saying anything, and plain `join` takes the newest invite whose room is still open.

## Speed

A guess is one cold `python` process: about 0.4 to 0.7 s end to end on the wide board (more rows takes longer), and a message that needs no picture (chatter, `scores`, a rejection) about 0.03 to 0.05 s. `tools/bench.py` measures it. Where the time goes: Python start and imports (about 30 ms), state lock, read and write (about 5 ms), word check (about 2 ms), board drawing (about 150 to 500 ms, a wider, taller picture costs more), JPEG write (about 10 to 20 ms). The board paper is pre-drawn per size in `renders/_cache/` (`nota warm`); if it is missing it is drawn on first use (about 0.4 s extra, once per size).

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
    tests/              pytest suite; e2e_shared.py = end-to-end run against a live server
    server/             shared-game server (TypeScript Worker + Durable Object), its tests and deploy scripts

Env overrides: `NOTA_STATE`, `NOTA_RENDERS`, `NOTA_HOME`, `NOTA_IMAGE_FORMAT` (`jpg` default, or `png`), `NOTA_SERVER`. Hidden test-only flags: `--now`, `--secret`, `--seed`; for shared games `NOTA_TEST_KEY`, `NOTA_TEST_TIMERS="turn,grace,idle"` (seconds) and `NOTA_TEST_SECRETS="PLANT,CRANE"`, which the server honours only with its test key.

## Tests

    venv/bin/python -m pytest -q tests
    (cd server && npm install && npm test && npm run typecheck)
    # end to end, against `wrangler dev` (needs ALLOW_HTTP_HOOKS="1" and TEST_KEY in server/.dev.vars):
    NOTA_TEST_KEY=... venv/bin/python tests/e2e_shared.py --server http://127.0.0.1:8787 --local

Scaling, 1080 px boards, dark mode and plain commands (2026-12-19.1, client and server): server scaling skips Durable Object writes on reads and rejected moves (about 76% fewer writes in load testing), clears finished `#wh-` webhook delivery objects, sends multi-handle invites in parallel (each waiting up to 2.5 s), and blocks an IP for about a minute after 10 wrong room codes in a minute (`MISS_LIMIT`). Board pictures are saved at 1080 px wide; footer and compact guess lines are larger; optional per-chat dark mode (`dark mode` / `light mode`, off by default). Plain commands: `quit room` / `exit room` / `close room` / `cancel invite` = `leave`; `multiplayer` = `shared`; `start new game` asks solo or with a friend; plain-English shared game + invite; solo phrasings ask before leaving a shared room. One-tap Rematch after solo and shared rounds (host).

One-tap room switching, family-friendly mode and turn timers (2026-12-18.5, client and server): an invite to another room while the chat is in one comes with a "Leave OLD and join NEW" button (`leave and join NEW`) and "Stay in OLD"; a non-host who types `start` gets "Only the host (@x) can start. Type leave, then new shared game, to host your own." with a "Leave and open my own room" button (`leave and open room`, or `leave and open room N`). Optional family-friendly mode, off by default: the room-open message ends " Type family for a family-friendly game."; the host types `family` / `family on` or `family off` (`POST /rooms/CODE/family`), and bare `family` toggles only in the lobby or between rounds. With it on, the server rejects guesses in `data/family_blocklist.txt` with "Keep it family-friendly, try another word." without using the turn. Turn timers: the turn length is the total time and the 1-minute warning comes inside it (no extra minute). Normal pace: 5 minutes with 2–3 players, 3 minutes with 4+ players; `fast`: 2 minutes.

Two-column boards and room-open hint (2026-12-18.4, client only, server unchanged at 2026-12-18.3): in two columns each row shows only the player's colour dot (the legend at the top names the colours; solo boards show no dot), which frees room for the tiles, so two columns now open for every word length, 3 to 10 letters, before the oldest guesses become compact text lines. Tiles in two columns stay at least 100 px when they can, and 7- to 10-letter words may shrink to 64 px (`TWO_MIN_TILE`). `new shared game` replies "Room K7P3 is open. Once a friend joins, type start (or start 5) or just play your first word."; with a length, "Room K7P3 is open. 5 letters. Once a friend joins, type start or just play your first word." The button widget's `question` stays "Room K7P3 is open."

Board updates and invite retries (2026-12-18.3): after each guess in a 3+ player room, the server sends `board_updated` to every other player who is not up next (older clients ignore unknown event types safely); the client posts the updated board picture with who played and whose turn is next. For direct invites, if the recipient's Nota hasn't reported the invite as shown within about a minute, the handle Durable Object automatically resends the same invite via alarm up to 3 times (+1m, +2m, +5m) with distinct `Idempotency-Key` headers, stopping once the client reports it shown (`POST /handles/<handle>/shown`, owner key), or once it is dismissed/joined or expired; fetching the invite list does not stop retries. The client marks an invite as shown, and reports it, only after rendering succeeds; typing `invites` also counts the listed invites as shown. Older clients never report shown, so they get all 3 retries, but they ignore a repeat of an invite they already processed.

Keep playing (2026-12-12.2): `keep playing` is a shared-room command (`shared.keep_playing`, POST `/rooms/CODE/keep`). It clears the round's pending cancel votes on the server; the other players get a `vote_cleared` event ("@x wants to keep playing. The cancel vote was cleared."). A repeat `vote cancel` re-alerts the players who haven't voted, at most once a minute. Statuses: `votes_cleared`, `no_votes`. An older server answers 404; the client stays quiet then.
