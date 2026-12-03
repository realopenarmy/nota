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
| `/rooms/{code}/start` | `token` | host only, 2 to 8 players |
| `/rooms/{code}/guess` | `token`, `word` | `probed`, `wrong_call` (turn passes), `won`, `repeat`, `rejected`, `not_your_turn`, `no_game` |
| `/rooms/{code}/vote` | `token` | `vote_recorded` or `cancelled` (more than half of the players) |
| `/rooms/{code}/leave` | `token` | `left` (room deleted when the last player leaves) |
| `/rooms/{code}/webhook` | `token`, `webhook?`, `key?` | update or clear this player's alert target |

`state` is the player's view: code, status (`lobby`, `active`, `over`), round, host, players (name, colour,
host, turn, points, wins), length, rows, turn (player, deadline, skip_at, nudged), votes, last (the word, only once
the round is over), scores, limits, server time. It never contains the secret during play or anyone's webhook.

Player tokens are random (24 bytes), stored hashed (SHA-256). Errors: 401 bad token, 404 unknown or expired room,
409 full/not enough players, 429 rate limited (30 requests a minute per player; 20 creates or joins a minute
per IP through the Workers rate-limit binding).

Webhook events (POST to the player's own URL, `Authorization: Bearer <key>` when a key was given,
`Idempotency-Key: <event id>`, 5 s timeout, one retry):
`{"context": "Nota shared game K7P3: your turn. ...", "nota_event": {"v": 1, "id", "type", "room", "round", "player", "at", ...}}`
with `type` one of `your_turn` (+`deadline`, `skip_at`, `after_skip`), `one_minute_left`, `turn_skipped` (+`next`),
`game_over` (+`status`, `winner`, `word`, `points`), `game_started`, `player_joined` (+`joined`), `player_left` (+`left`).
A player's own action never wakes their own Nota.

## Develop, test, deploy

    npm install
    npm test                # unit tests of the game math (node --test)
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
