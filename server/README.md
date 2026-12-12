# Nota shared-game server

A Cloudflare Worker with one Durable Object (SQLite-backed, free plan) per room. Deployed as `nota-server`:
`https://nota-server.openarmyqa.workers.dev`.

The room object holds the secret word, the players in join order, the turn and its timer (one Durable Object
alarm: nudge at 5 min, skip at 6 min, delete after 24 h idle), the room's scores and each player's turn-alert
webhook. Word lists are bundled into the Worker as text (words of 1 to 10 letters, about 1.1 MB; the upload is
about 350 KB gzipped, the free limit is 3 MB) and checked with a substring search, so no big set is built.

## API (JSON over HTTPS, all `POST` except `GET /`)

| Path | Body | Returns |
|---|---|---|
| `/rooms` | `name`, `webhook?`, `key?` | `code`, `token`, `state` (caller is host) |
| `/rooms/{code}/join` | `name`, `webhook?`, `key?` | `token`, `state` (name made unique: "Ana 2") |
| `/rooms/{code}/state` | `token` | `state` |
| `/rooms/{code}/guess` | `token`, `word` | `wrong_call` (every accepted guess that doesn't win passes the turn; `kind` is `probe` or `call`, `next` is who is up; the old `probed` status is gone), `won`, `repeat`, `rejected`, `not_your_turn`, `no_game` |
| `/rooms/{code}/vote` | `token` | mid-round, 2+ players: `vote_recorded` or `cancelled` (more than half). Mid-round, 1 player, or the host in lobby/`over`: `room_closed` (others get a `room_closed` event). A non-host in lobby/`over`: same as `leave`. |
| `/rooms/{code}/keep` | `token` | "Keep playing": mid-round, clears every pending cancel vote for the round (a later vote starts from zero) and sends a `vote_cleared` event to the other players: `votes_cleared` (`cleared`). `no_votes` when none is pending, `no_game` outside a round. Older clients never call it, so their votes stay until the round ends. |
| `/rooms/{code}/leave` | `token` | `left` (room deleted when the last player leaves) |
| `/rooms/{code}/webhook` | `token`, `webhook?`, `key?` | update or clear this player's alert target |
| `/rooms/{code}/start` | `token`, `length?` | host only, 2 to 8 players; `length` (3 to 10) sets this and later rounds |
| `/rooms/{code}/invite` | `token`, `handles` (up to 5), `from_handle?` + `owner_key?` (the inviter's own claimed handle and key; when they match, each invite carries `fromHandle`) | any player, lobby or between rounds; `results`: each handle `sent` (wake got 2xx within 5 s), `queued` (stored; plus `wake`: `rejected` 4xx, `no_answer`, `failed` 5xx/network, `no_hook`), `busy` or `not_set_up`; `game_active`, `full`, 429 `invite_limit` (10 per room per hour) |
| `/rooms/{code}/ping` | `token` | ping this player's own turn-alert hook (see Pings) |
| `/rooms/{code}/rename` | `token`, `handle`, `owner_key` | rename this player to `@handle` if the owner key holds that handle (403 `not_owner` otherwise); unique-ified like a join; their rows, score and last win follow. `renamed` |
| `/handles/{handle}/claim` | `owner_key`, `webhook?`, `key?` | `claimed` / `updated`; 409 `taken` if another key holds it |
| `/handles/{handle}/invites` | `owner_key` | pending invites, newest first (`id`, `room`, `from`, `fromHandle?`, `length`, `at`, `exp`) |
| `/handles/{handle}/dismiss` | `owner_key`, `room` | drop the invite to that room |
| `/handles/{handle}/release` | `owner_key` | delete the handle record |
| `/handles/{handle}/ping` | `owner_key` | ping the hook stored with this handle (see Pings) |

Handle records live in the same Durable Object class as rooms, in objects named `@handle` (room codes can't
contain `@`). The owner key is a random string the Nota keeps; the server stores its SHA-256. A wrong key and an
unclaimed handle get the same 401 `bad_key`. A handle accepts at most 20 invites an hour; an invite lasts 24 hours.

`state` is the player's view: code, status (`lobby`, `active`, `over`), round, host, players (name, colour,
host, turn, points, wins), length, rows, turn (player, deadline, skip_at, nudged), votes, last (the word, only once
the round is over), scores, limits, server time. It never contains the secret during play or anyone's webhook.

Player tokens are random (24 bytes), stored hashed (SHA-256). Errors: 401 bad token, 404 unknown or expired room,
409 full/not enough players, 429 rate limited (30 requests a minute per player; 20 creates or joins a minute
per IP through the Workers rate-limit binding).

Self-repair flag: a refused wake or ping (4xx except 408/429) to a handle's or player's hook is recorded on that
record as `broken: {since, at, count, http}` (plus the release counters). Every authenticated answer to that Nota then
includes `alerts_broken: {scope: "handle"|"player", since, at, count, http}`: handle `claim`/`invites`/`dismiss`/`ping`,
and every room answer built for that player (`state`, `guess`, `invite`, ...). A 2xx wake or ping clears it, and so does a
re-claim with a hook or `/rooms/{code}/webhook` (which also drop the cached ping). Delivery objects report refusals (and
a 2xx only when the player is flagged) back to the room; invite deliveries report to the handle record whenever
they finish. No extra wakes are sent.

Cautious release (constants in `src/logic.ts`): a handle is released when `RELEASE_MIN_REJECTIONS` (3) refusals with a
status in `RELEASE_STATUSES` (401, 403, 404, 410) span at least `RELEASE_MIN_SPAN_MS` (7 days) from the first to the last,
with no 2xx in between and no authenticated owner-key call since the first (`lastOwnerCall`, written at most hourly,
always on the first call after a run starts). Timeouts, 5xx, 408 and 429 never count. Release deletes the record (hook,
key hash, pending invites); the next owner-key call gets the usual 401 and the client re-claims if it's free.

Pings: `ping` sends `{"type": "ping", "id", "room", "handle?", "at"}` to the caller's own registered hook and returns
`{"status": "ping", "result", "http", "webhook_ok", "at", "cached"}` (never the URL or key). `result`: `ok` (2xx),
`rejected` (4xx), `failed` (5xx or network error), `no_answer` (aborted after 2 minutes), `no_hook`, or `pending`
(not answered within 4 s; the fetch keeps going and stores its answer for the next call). `webhook_ok` is true for `ok`,
false for `rejected`/`failed`/`no_hook`, null otherwise. The answer is stored per hook (handle record, or player in a
room) and reused, with no new wake, for 30 minutes after a 2xx and 2 minutes otherwise, or until the hook changes;
at most 6 fresh pings an hour per hook record (then `rate_limited: true` with the last answer), and the IP limit.

Webhook events (POST to the player's own URL, `Authorization: Bearer <key>` when a key was given,
`Idempotency-Key: <event id>`, not aborted for 2 minutes; turn alerts are sent in the background, an invite waits about 5 s for a 2xx):
`{"context": "Nota shared game K7P3: your turn. ...", "nota_event": {"v": 1, "id", "type", "room", "round", "player", "at", ...}}`
with `type` one of `your_turn` (+`deadline`, `skip_at`, `after_skip`), `one_minute_left`, `turn_skipped` (+`next`),
`game_over` (+`status`, `winner`, `word`, `points`; a vote that ends the round sends it with `status` `cancelled` to every player but the one who cast the deciding vote), `vote_cleared` (+`by`, `cleared`; sent to every other player when someone answers Keep playing), `vote_cancel` (+`by`, `votes`, `needed`, `players`, `repeat`; a vote that doesn't end the round yet, sent to each player who hasn't voted yet; a repeat vote by the same player alerts them again at most once a minute), `game_started`, `player_joined` (+`joined`), `player_left` (+`left`), `room_closed` (+`closed_by`, `word?`),
`invited` (to a handle's webhook: `id`, `room`, `from`, `fromHandle?`, `length`, `handle`, `exp`; the Nota re-checks it with its key), and `ping` (setup check; every Nota ignores it).
A player's own action never wakes their own Nota.

## Develop, test, deploy

    npm install
    npm test                # unit tests of the game math, plus room tests that run the real Room class (node --test)
    npm run typecheck
    npm run build           # dist/worker.js with the word lists inlined
    npx wrangler dev        # local server on :8787; put TEST_KEY="..." and ALLOW_HTTP_HOOKS="1" in .dev.vars

End to end (three players, real `nota` CLI, webhook capture): see `../tests/e2e_shared.py`.
Test switches (short timers, fixed words, `/_destroy`) only work with the `x-nota-test-key` header matching
the `TEST_KEY` secret, which is not set in production.

Deploy with `npx wrangler deploy` (needs a Cloudflare login), or without wrangler through the Cloudflare MCP:
`npm run build && node scripts/mcp-deploy.mjs` writes `dist/mcp-deploy.js`, an async function to run with the
MCP `execute` tool. It uploads the Worker with the same bindings as `wrangler.jsonc` and turns on workers.dev.
No secrets are kept in this folder. Note that an upload keeps secrets already set on the Worker; remove one with
`DELETE /accounts/{account}/workers/scripts/nota-server/secrets/TEST_KEY`.

Note (2026-12-11.3): an unclaimed handle still comes back as `not_set_up`; only the client's wording of it changed ("hasn't turned on invites by handle yet..."), and the handle reminders live in the client. 2026-12-11.4 adds `/rooms/{code}/rename` and the `vote_cancel` event.
