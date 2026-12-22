// One Durable Object per room. Holds the secret word, the turn order, timers (alarm) and webhooks.
// The same class also backs handle records: the object named "@<handle>" stores which Nota claimed an
// X handle (a hash of its owner key), that Nota's webhook, and its pending invites (with alarms for
// automatic invite retries). Room codes can't start with "@", so the two never meet.
import { DurableObject } from "cloudflare:workers";
import {
  MAX_PLAYERS, MIN_PLAYERS, PALETTE, checkWord, clue, cleanKey, nextSeat, normalizeWord, pickSecret,
  parseWordLength, applyTurnPace, uniqueName, validWebhookUrl, votesNeeded, winPoints, castVote, clearVotes, voteAlertDue,
  INVITE_TTL_MS, INVITE_REPLY_WAIT_MS, MAX_HANDLES_PER_INVITE, WEBHOOK_TIMEOUT_MS,
  NORMAL_TURN_MS, FAST_TURN_MS, GRACE_MS, effectiveTurnMs, playerTurnSeconds, cleanNote,
  addInvite, firstSettledOrWait, inviteBudget, inviteResultStatus, nextHandleHook,
  normalizeHandle, validOwnerKey, migrateName, webhookLogLine, webhookOk, type Invite,
  PING_WAIT_MS, PINGS_PER_HOUR, pingReusable, pingVerdict, wakeResult,
  type HookOutcome, type HookStatus, type PingRec, type WakeResult,
  brokenView, isRefusal, nextBroken, ownerCallNeedsWrite, shouldRelease, type Broken,
  nextInviteRetryAt, popDueInviteRetries, pruneInviteRetries, scheduleInviteRetry, type InviteRetry,
  HOOK_RETRY_DELAY_MS, RETRYABLE_HOOK_TYPES, applyStatIncrements, summarizeStats, type StatCounts, type StatsStore,
} from "./logic";
import { familyBlocked, secretWords, validBlob } from "./words";

export interface Env {
  ROOMS: DurableObjectNamespace<Room>;
  TEST_KEY?: string;
  ADMIN_KEY?: string;
  ALLOW_HTTP_HOOKS?: string; // local dev only
  IP_LIMIT?: { limit(o: { key: string }): Promise<{ success: boolean }> };
  MISS_LIMIT?: { limit(o: { key: string }): Promise<{ success: boolean }> }; // wrong room codes per IP
}

export const DEFAULTS = { turnMs: NORMAL_TURN_MS, graceMs: GRACE_MS, idleMs: 24 * 3600_000 };
const RATE_PER_MIN = 30;
const ACTIVE_SAVE_EVERY_MS = 10 * 60_000;
const RECENT_SECRETS = 200;
// Turn-alert and invite fetches use WEBHOOK_TIMEOUT_MS from logic.ts (~120s).
// A shorter abort cancels a still-running routine (5s, 20s, and 30s all did).

type Kind = "probe" | "call";
interface Hook { url: string; key: string | null }
interface Player {
  id: string; name: string; tokenHash: string; color: string; joinedAt: number;
  hook: Hook | null; skipsInRow: number;
  broken?: Broken; // self-repair flag: this player's hook refused a wake or ping (cleared by a 2xx or a new hook)
}
interface Row { player: string; word: string; a: number; b: number; kind: Kind; t: number; note?: string }
interface Game {
  secret: string; startedAt: number; rows: Row[]; turn: string; turnStart: number; deadline: number;
  skipAt: number; nudged: boolean; turnSeq: number; votes: string[]; voteAlertAt?: number; skipsInRow: number;
}
interface Last {
  status: "won" | "cancelled" | "timeout" | "abandoned"; word: string; winner: string | null;
  points: number; guesses: number; votes: number; players: number; round: number; endedAt: number; note?: string;
}
interface HookRetry {
  id: string; playerId: string; hookUrl: string; event: Record<string, unknown>; dueAt: number;
}
interface RoomState {
  code: string; createdAt: number; lastActive: number; host: string; players: Player[];
  status: "lobby" | "active" | "over"; round: number; game: Game | null; last: Last | null;
  scores: Record<string, { points: number; wins: number }>; cfg: typeof DEFAULTS;
  recent: string[]; forced: string[]; seq: number;
  wordLength: number | null;
  invitesSent?: number[];
  familyFriendly?: boolean; // host toggle (family / family off); off by default
  hookRetries?: HookRetry[];
}
interface HandleRec {
  handle: string; keyHash: string; hook: Hook | null; invites: Invite[]; inbound: number[];
  claimedAt: number; updatedAt: number;
  broken?: Broken; // self-repair flag for the handle's hook; also drives the cautious release
  lastOwnerCall?: number; // last authenticated owner-key call (an active Nota is never released)
  inviteRetries?: Record<string, InviteRetry>; // pending automatic retries for unchecked invites
}
const HANDLE_INBOUND_PER_HOUR = 20;
export interface Reply { http: number; body: Record<string, unknown> }
interface Outgoing { to: Player; event: Record<string, unknown> }

export interface CreateOpts {
  code: string; name: string; hook?: unknown; key?: unknown;
  length?: number | null;
  test?: { turn_s?: number; grace_s?: number; idle_s?: number; secrets?: string[] } | null;
}

function randHex(bytes: number): string {
  const b = new Uint8Array(bytes);
  crypto.getRandomValues(b);
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

async function sha256(s: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return Array.from(new Uint8Array(d), (x) => x.toString(16).padStart(2, "0")).join("");
}

function rand01(): number {
  const b = new Uint32Array(1);
  crypto.getRandomValues(b);
  return b[0] / 2 ** 32;
}

function hookFrom(url: unknown, key: unknown, allowHttp = false): Hook | null | "bad" {
  if (url == null || url === "") return null;
  const u = validWebhookUrl(url, allowHttp);
  if (!u) return "bad";
  const k = cleanKey(key);
  if (key != null && key !== "" && !k) return "bad";
  return { url: u, key: k };
}

function err(http: number, status: string, message: string, extra: Record<string, unknown> = {}): Reply {
  return { http, body: { ok: false, status, message, ...extra } };
}

export class Room extends DurableObject<Env> {
  room: RoomState | null = null;
  hits = new Map<string, number[]>();
  // lastActive as last written to storage, and the stored alarm time: reads and rejected moves only write
  // when the idle deadline moved by more than ACTIVE_SAVE_EVERY_MS, or when the alarm must move later.
  private savedActive = 0;
  private savedAlarm: number | null = null;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => {
      this.room = (await ctx.storage.get<RoomState>("room")) ?? null;
      this.savedActive = this.room?.lastActive ?? 0;
      this.savedAlarm = this.room ? await ctx.storage.getAlarm() : null;
    });
  }

  // ---------- storage / timers ----------

  private alarmFor(r: RoomState): number {
    let next = r.lastActive + r.cfg.idleMs;
    if (r.status === "active" && r.game) next = Math.min(next, r.game.skipAt);
    for (const hr of r.hookRetries ?? []) next = Math.min(next, hr.dueAt);
    return next;
  }

  private async save(): Promise<void> {
    const r = this.room!;
    await this.ctx.storage.put("room", r);
    const next = this.alarmFor(r);
    await this.ctx.storage.setAlarm(next);
    this.savedActive = r.lastActive;
    this.savedAlarm = next;
  }

  /**
   * A request that changed nothing except lastActive (a read, not_your_turn, a rejected or repeated word...).
   * Skip the write unless the stored idle deadline is more than ACTIVE_SAVE_EVERY_MS behind, so an idle room
   * still lives idleMs after its last read (give or take ACTIVE_SAVE_EVERY_MS), or unless the stored alarm is
   * earlier than the room now needs (it would fire early and cost an alarm run).
   */
  private async touch(): Promise<void> {
    const r = this.room!;
    const next = this.alarmFor(r);
    const stale = r.lastActive - this.savedActive >= ACTIVE_SAVE_EVERY_MS;
    const alarmEarly = this.savedAlarm !== null && this.savedAlarm < next && this.savedAlarm <= Date.now() + ACTIVE_SAVE_EVERY_MS;
    if (!stale && !alarmEarly && this.savedAlarm !== null) return;
    await this.save();
  }

  private async destroy(countAbandoned = true): Promise<void> {
    const abandonedLobby = countAbandoned && !!this.room && this.room.round === 0;
    this.room = null;
    await this.ctx.storage.deleteAlarm();
    await this.ctx.storage.deleteAll();
    if (abandonedLobby) this.bumpStats({ rooms_abandoned_lobby: 1 });
  }

  private bumpStats(increments: Partial<StatCounts>): void {
    try {
      const stub = this.env.ROOMS.getByName("#stats") as unknown as Room;
      if (typeof stub?.statsBump !== "function") return;
      this.ctx.waitUntil(stub.statsBump(increments).catch(() => undefined));
    } catch { /* never block or break gameplay */ }
  }

  private statsQueue: Promise<void> = Promise.resolve();

  async statsBump(increments: Partial<StatCounts>, nowMs?: number): Promise<void> {
    const task = this.statsQueue.then(async () => {
      const cur = await this.ctx.storage.get<StatsStore>("stats");
      const next = applyStatIncrements(cur, increments, nowMs ?? Date.now());
      await this.ctx.storage.put("stats", next);
    });
    this.statsQueue = task.catch(() => undefined);
    return task;
  }

  async statsRead(nowMs?: number): Promise<Record<string, unknown>> {
    const cur = await this.ctx.storage.get<StatsStore>("stats");
    return summarizeStats(cur, nowMs ?? Date.now());
  }

  private async auth(token: unknown): Promise<Player | Reply> {
    const r = this.room;
    if (!r) return err(404, "no_room", "That room code doesn't exist or has expired.");
    if (typeof token !== "string" || token.length < 16 || token.length > 128)
      return err(401, "bad_token", "You're not in this room.");
    const h = await sha256(token);
    const p = r.players.find((x) => x.tokenHash === h);
    if (!p) return err(401, "bad_token", "You're not in this room.");
    const now = Date.now();
    const list = (this.hits.get(p.id) ?? []).filter((t) => now - t < 60_000);
    list.push(now);
    this.hits.set(p.id, list);
    if (list.length > RATE_PER_MIN) return err(429, "rate_limited", "Slow down a little, then try again.");
    r.lastActive = now;
    return p;
  }

  private name(id: string | null | undefined): string | null {
    return this.room?.players.find((p) => p.id === id)?.name ?? null;
  }

  private colorFor(): string {
    const used = new Set(this.room!.players.map((p) => p.color));
    return PALETTE.find((c) => !used.has(c)) ?? PALETTE[this.room!.players.length % PALETTE.length];
  }

  // ---------- views ----------

  view(me: Player | null): Record<string, unknown> {
    const r = this.room!;
    const g = r.status === "active" ? r.game : null;
    const colors = new Map(r.players.map((p) => [p.name, p.color]));
    const lastGame = r.game;
    const rowsFrom = g ?? (r.status === "over" ? lastGame : null);
    return {
      code: r.code,
      status: r.status,
      round: r.round,
      host: this.name(r.host),
      you: me ? me.name : null,
      players: r.players.map((p) => ({
        name: p.name, color: p.color, host: p.id === r.host, you: me ? p.id === me.id : false,
        turn: g ? g.turn === p.id : false, webhook: me && p.id === me.id ? !!p.hook : undefined,
        points: r.scores[p.name]?.wins ?? 0, wins: r.scores[p.name]?.wins ?? 0,
      })),
      length: rowsFrom ? rowsFrom.secret.length : r.wordLength,
      family_friendly: !!r.familyFriendly,
      rows: (rowsFrom?.rows ?? []).map((x) => ({ ...x, color: colors.get(x.player) ?? "#8a7050" })),
      turn: g ? {
        player: this.name(g.turn), you: me ? g.turn === me.id : false, seq: g.turnSeq,
        started: g.turnStart, deadline: g.deadline, skip_at: g.skipAt, nudged: g.nudged,
      } : null,
      votes: g ? { count: g.votes.length, needed: votesNeeded(r.players.length), voters: g.votes.map((v) => this.name(v)) } : null,
      last: r.last ? { ...r.last, points: r.last.status === "won" ? 1 : r.last.points } : r.last,
      scores: Object.entries(r.scores).map(([player, v]) => ({ player, points: v.wins, wins: v.wins }))
        .sort((a, b) => b.wins - a.wins || a.player.localeCompare(b.player)),
      limits: { turn_s: playerTurnSeconds(effectiveTurnMs(r.cfg.turnMs, r.players.length)), grace_s: 0, idle_s: r.cfg.idleMs / 1000, max_players: MAX_PLAYERS },
      now: Date.now(),
    };
  }

  private ok(me: Player | null, status: string, extra: Record<string, unknown> = {}, http = 200): Reply {
    const flag = brokenView(me?.broken);
    return { http, body: { ok: true, status, ...extra, ...(flag ? { alerts_broken: { scope: "player", ...flag } } : {}), state: this.view(me) } };
  }

  // ---------- events ----------

  private ev(type: string, to: Player, extra: Record<string, unknown> = {}): Outgoing {
    const r = this.room!;
    r.seq += 1;
    return { to, event: { v: 1, id: `${r.code}-${r.createdAt.toString(36)}-${r.seq}`, type, room: r.code, round: r.round, player: to.name, at: Date.now(), ...extra } };
  }

  private static CONTEXT: Record<string, string> = {
    your_turn: "your turn",
    board_updated: "A word was played",
    one_minute_left: "1 minute left on your turn",
    turn_skipped: "Your turn was skipped",
    game_over: "The game is over",
    vote_cancel: "A player wants to cancel the game",
    vote_cleared: "A player wants to keep playing, the cancel vote was cleared",
    game_started: "The game has started",
    player_joined: "A player joined",
    player_left: "A player left",
    room_closed: "The room was closed",
    invited: "You were invited to a shared game",
    ping: "setup check, nothing to post",
  };

  private static async post(hook: Hook, event: Record<string, unknown>, attempts = 2, timeoutMs = WEBHOOK_TIMEOUT_MS, idempotencyKey?: string): Promise<HookOutcome> {
    const body = JSON.stringify({
      context: `Nota shared game ${event.room}: ${Room.CONTEXT[event.type as string] ?? event.type}. Pass this whole JSON body to nota event.`,
      nota_event: event,
    });
    const headers: Record<string, string> = { "content-type": "application/json", "idempotency-key": idempotencyKey ?? String(event.id), "user-agent": "nota-server" };
    if (hook.key) headers.authorization = `Bearer ${hook.key}`;
    let last: HookOutcome = { ok: false, status: "error" };
    for (let attempt = 0; attempt < attempts; attempt++) {
      const started = Date.now();
      // A plain timer that is cleared, not AbortSignal.timeout: that one kept the object alive for the full
      // WEBHOOK_TIMEOUT_MS even after the hook had answered.
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(new DOMException("timeout", "TimeoutError")), timeoutMs);
      try {
        const res = await fetch(hook.url, { method: "POST", headers, body, signal: ctl.signal });
        res.body?.cancel().catch(() => undefined);
        const ok = webhookOk(res.status);
        console.log(webhookLogLine({ type: event.type, room: event.room, status: res.status, durationMs: Date.now() - started, ok }));
        last = { ok, status: res.status };
        if (ok || res.status < 500) return last; // 4xx: the hook rejected it; don't retry
      } catch (err) {
        const name = err && typeof err === "object" && "name" in err ? String((err as { name: unknown }).name) : "";
        const status: HookStatus = name === "TimeoutError" || name === "AbortError" ? "timeout" : "error";
        console.log(webhookLogLine({ type: event.type, room: event.room, status, durationMs: Date.now() - started, ok: false }));
        last = { ok: false, status };
      } finally {
        clearTimeout(timer);
      }
    }
    return last;
  }

  /** Throwaway object name for a webhook job. Room codes are 4 chars; handles start with @. */
  private hookStub(eventId: unknown): Room {
    const id = String(eventId ?? "").replace(/[^A-Za-z0-9._-]/g, "").slice(0, 80) || randHex(8);
    return this.env.ROOMS.getByName(`#wh-${id}`) as unknown as Room;
  }

  // Run the fetch on this (delivery) object. waitUntil keeps it going if the room stops awaiting.
  async hookDeliver(hook: Hook, event: Record<string, unknown>, idempotencyKey?: string, isRetry = false): Promise<HookOutcome> {
    const p = Room.post(hook, event, 1, WEBHOOK_TIMEOUT_MS, idempotencyKey);
    this.ctx.waitUntil(p.then((o) => {
      this.bumpStats(isRetry
        ? (o.ok ? { webhook_retried_ok: 1 } : { webhook_retried_failed: 1 })
        : (o.ok ? { webhook_ok: 1 } : { webhook_failed: 1 }));
    }, () => undefined).then(() => this.dropDeliveryStorage()));
    return p;
  }

  /**
   * A `#wh-` delivery object never keeps data, but once touched it stays in storage listings and the constructor's
   * read may leave metadata behind. When its delivery is done, wipe it so finished deliveries don't pile up.
   * Guarded: only for an object that holds neither a room nor a handle record.
   */
  private async dropDeliveryStorage(): Promise<void> {
    try {
      if (this.room || (await this.ctx.storage.get("handle")) || (await this.ctx.storage.get("stats"))) return;
      await this.ctx.storage.deleteAlarm();
      await this.ctx.storage.deleteAll();
    } catch { /* best effort */ }
  }

  // Start the fetch and return at once so the room's output gate is not held. `back` reports a refusal (or,
  // when the player is flagged, a 2xx) to the room so it can set or clear that player's alerts_broken flag,
  // and schedules one automatic retry (~25 s later) if a game_started or your_turn webhook fails.
  async hookAccept(
    hook: Hook,
    event: Record<string, unknown>,
    back?: { room: string; player: string; reportOk: boolean; isRetry?: boolean; idempotencyKey?: string },
  ): Promise<void> {
    this.ctx.waitUntil(Room.post(hook, event, 1, WEBHOOK_TIMEOUT_MS, back?.idempotencyKey).then(async (o) => {
      this.bumpStats(back?.isRetry
        ? (o.ok ? { webhook_retried_ok: 1 } : { webhook_retried_failed: 1 })
        : (o.ok ? { webhook_ok: 1 } : { webhook_failed: 1 }));
      if (!back) return;
      const roomStub = this.env.ROOMS.getByName(back.room) as unknown as Room;
      if (isRefusal(o.status) || (o.ok && back.reportOk)) {
        try {
          await roomStub.playerWake(back.player, hook.url, o.status);
        } catch { /* the room may be gone */ }
      }
      if (!o.ok && !back.isRetry && RETRYABLE_HOOK_TYPES.has(String(event.type))) {
        try {
          if (typeof roomStub?.scheduleHookRetry === "function") {
            await roomStub.scheduleHookRetry(back.player, hook.url, event);
          }
        } catch { /* the room may be gone */ }
      }
    }).finally(() => this.dropDeliveryStorage()));
  }

  private send(out: Outgoing[]): void {
    const jobs = out.filter((o) => o.to.hook);
    if (!jobs.length) return;
    // Hand each wake to a delivery object and return; the room never awaits the webhook. (The room may already
    // be destroyed here, e.g. room_closed, so the code comes from the event; playerWake then finds no room.)
    this.ctx.waitUntil(Promise.all(jobs.map(({ to, event }) =>
      this.hookStub(event.id).hookAccept(to.hook!, event, { room: String(event.room), player: to.id, reportOk: !!to.broken }))));
  }

  /** Called by a delivery object: how a wake to this player's hook went (refusal or 2xx only). */
  async playerWake(playerId: string, hookUrl: string, status: HookStatus): Promise<void> {
    const r = this.room;
    const p = r?.players.find((x) => x.id === playerId);
    if (!r || !p || !p.hook || p.hook.url !== hookUrl) return;
    const nb = nextBroken(p.broken, status, Date.now());
    if (nb === undefined) return;
    if (nb) p.broken = nb; else delete p.broken;
    await this.save();
  }

  /** Called by a delivery object when a game_started or your_turn webhook fails: schedule one retry ~25 s later. */
  async scheduleHookRetry(playerId: string, hookUrl: string, event: Record<string, unknown>): Promise<void> {
    const r = this.room;
    if (!r || r.status !== "active" || !r.game) return;
    if (event.round !== undefined && Number(event.round) !== r.round) return;
    const p = r.players.find((x) => x.id === playerId);
    if (!p || !p.hook || p.hook.url !== hookUrl) return;
    const id = String(event.id ?? "");
    if (!id) return;
    const list = r.hookRetries ?? [];
    if (list.some((x) => x.id === id)) return;
    list.push({ id, playerId, hookUrl, event, dueAt: Date.now() + HOOK_RETRY_DELAY_MS });
    r.hookRetries = list;
    await this.save();
  }

  private sendRetries(jobs: { to: Player; event: Record<string, unknown>; id: string }[]): void {
    if (!jobs.length) return;
    this.ctx.waitUntil(Promise.all(jobs.map(({ to, event, id }) =>
      this.hookStub(`${id}-r1`).hookAccept(to.hook!, event, {
        room: String(event.room), player: to.id, reportOk: !!to.broken, isRetry: true, idempotencyKey: id,
      }))));
  }

  private others(except: Player | null): Player[] {
    return this.room!.players.filter((p) => !except || p.id !== except.id);
  }

  // ---------- turn machinery ----------

  private beginTurn(g: Game, playerId: string, now: number): void {
    const cfg = this.room!.cfg;
    // 1-minute turns (plus quiet 15s delivery buffer) have no mid-turn warning.
    const turnMs = effectiveTurnMs(cfg.turnMs, this.room!.players.length);
    g.turn = playerId;
    g.turnStart = now;
    g.deadline = now + turnMs;
    g.skipAt = now + turnMs;
    g.nudged = true;
    g.turnSeq += 1;
  }

  private turnEvent(g: Game, extra: Record<string, unknown> = {}): Outgoing[] {
    const p = this.room!.players.find((x) => x.id === g.turn);
    return p ? [this.ev("your_turn", p, { turn: p.name, deadline: g.deadline, skip_at: g.skipAt, ...extra })] : [];
  }

  private advance(g: Game, now: number): void {
    const ps = this.room!.players;
    const i = ps.findIndex((p) => p.id === g.turn);
    this.beginTurn(g, ps[nextSeat(i, ps.length)].id, now);
  }

  private finish(status: Last["status"], winner: Player | null, points: number, now: number, note?: string | null): void {
    const r = this.room!;
    const g = r.game!;
    r.status = "over";
    delete r.hookRetries;
    r.last = {
      status, word: g.secret, winner: winner?.name ?? null, points, guesses: g.rows.length,
      votes: g.votes.length, players: r.players.length, round: r.round, endedAt: now,
      ...(note ? { note } : {}),
    };
    if (status === "won") this.bumpStats({ games_won: 1 });
    else if (status === "cancelled") this.bumpStats({ games_canceled: 1 });
  }

  private overEvents(except: Player | null): Outgoing[] {
    const l = this.room!.last!;
    return this.others(except).map((p) => this.ev("game_over", p, {
      status: l.status, winner: l.winner, word: l.word, points: l.status === "won" ? 1 : l.points, guesses: l.guesses,
      ...(l.note ? { note: l.note, by: l.winner } : {}),
    }));
  }

  // ---------- RPC: commands ----------

  async create(o: CreateOpts): Promise<Reply> {
    if (this.room) return err(409, "exists", "code taken");
    const name = o.name;
    const hook = hookFrom(o.hook, o.key, this.env.ALLOW_HTTP_HOOKS === "1");
    if (hook === "bad") return err(400, "bad_webhook", "The webhook must be an https URL (and the key plain text).");
    const now = Date.now();
    const t = o.test ?? null;
    const cfg = {
      turnMs: t?.turn_s ? Math.max(2, t.turn_s) * 1000 : DEFAULTS.turnMs,
      graceMs: t?.grace_s ? Math.max(1, t.grace_s) * 1000 : DEFAULTS.graceMs,
      idleMs: t?.idle_s ? Math.max(5, t.idle_s) * 1000 : DEFAULTS.idleMs,
    };
    const token = randHex(24);
    const p: Player = { id: randHex(6), name, tokenHash: await sha256(token), color: PALETTE[0], joinedAt: now, hook, skipsInRow: 0 };
    const parsed = parseWordLength(o.length, secretWords());
    if (parsed.error) return err(400, "bad_length", parsed.error);
    const wordLength = parsed.length;
    this.room = {
      code: o.code, createdAt: now, lastActive: now, host: p.id, players: [p], status: "lobby", round: 0,
      game: null, last: null, scores: {}, cfg, recent: [], forced: (t?.secrets ?? []).map(normalizeWord).filter((w) => /^[A-Z]{3,10}$/.test(w)), seq: 0,
      wordLength,
    };
    await this.save();
    return { http: 201, body: { ok: true, status: "created", code: o.code, token, state: this.view(p) } };
  }

  async join(name: string, hookUrl: unknown, key: unknown): Promise<Reply> {
    const r = this.room;
    if (!r) return err(404, "no_room", "That room code doesn't exist or has expired.");
    if (r.players.length >= MAX_PLAYERS) return err(409, "full", `Room ${r.code} is full (${MAX_PLAYERS} players).`);
    const hook = hookFrom(hookUrl, key, this.env.ALLOW_HTTP_HOOKS === "1");
    if (hook === "bad") return err(400, "bad_webhook", "The webhook must be an https URL (and the key plain text).");
    const now = Date.now();
    const token = randHex(24);
    const p: Player = {
      id: randHex(6), name: uniqueName(name, r.players.map((x) => x.name)), tokenHash: await sha256(token),
      color: this.colorFor(), joinedAt: now, hook, skipsInRow: 0,
    };
    const out = r.players.map((x) => this.ev("player_joined", x, { joined: p.name, players: r.players.length + 1 }));
    r.players.push(p);
    r.lastActive = now;
    await this.save();
    this.send(out);
    return { http: 201, body: { ok: true, status: "joined", code: r.code, token, state: this.view(p) } };
  }

  async state(token: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    await this.touch();
    return this.ok(me, "state");
  }

  /**
   * Show a player as @handle: their Nota proves it holds that handle (owner key), then the player's name becomes
   * "@handle" (made unique if someone else already has it) and their rows, score and last win follow the new name.
   * Used when a handle is claimed after the player joined, or for rooms made before the client sent @handle.
   */
  async rename(token: unknown, handle: unknown, ownerKey: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const fh = normalizeHandle(handle);
    const owns = fh && validOwnerKey(ownerKey)
      ? await (this.env.ROOMS.getByName("@" + fh) as unknown as Room).handleOwns(ownerKey)
      : false;
    if (!fh || !owns) return err(403, "not_owner", "This Nota doesn't hold that handle.");
    const r = this.room!;
    const name = uniqueName("@" + fh, r.players.filter((p) => p.id !== me.id).map((p) => p.name));
    if (me.name !== name) {
      migrateName(r, me.name, name);
      me.name = name;
      await this.save();
    }
    return this.ok(me, "renamed");
  }

  async setHook(token: unknown, hookUrl: unknown, key: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const hook = hookFrom(hookUrl, key, this.env.ALLOW_HTTP_HOOKS === "1");
    if (hook === "bad") return err(400, "bad_webhook", "The webhook must be an https URL (and the key plain text).");
    me.hook = hook;
    delete me.broken; // a new or re-registered hook starts clean
    if (this.room?.hookRetries?.length) {
      const left = this.room.hookRetries.filter((x) => x.playerId !== me.id);
      if (left.length) this.room.hookRetries = left; else delete this.room.hookRetries;
    }
    await this.ctx.storage.delete(`ping:p:${me.id}`);
    await this.save();
    return this.ok(me, "webhook_saved");
  }

  private peekSecret(): string {
    const r = this.room!;
    if (r.forced.length) return r.forced[0]!;
    return pickSecret(secretWords(), rand01, new Set(r.recent), r.wordLength ?? undefined).toUpperCase();
  }

  private takeSecret(secret: string): void {
    const r = this.room!;
    if (r.forced.length && r.forced[0] === secret) r.forced.shift();
    r.recent = [...r.recent, secret].slice(-RECENT_SECRETS);
  }

  private beginRound(secret: string, now: number): Game {
    const r = this.room!;
    r.round += 1;
    r.status = "active";
    r.last = null;
    delete r.hookRetries;
    const first = r.players[0].id;
    const g: Game = { secret, startedAt: now, rows: [], turn: first, turnStart: now, deadline: 0, skipAt: 0, nudged: false, turnSeq: 0, votes: [], skipsInRow: 0 };
    this.beginTurn(g, first, now);
    r.game = g;
    for (const p of r.players) p.skipsInRow = 0;
    this.bumpStats({ games_started: 1 });
    return g;
  }

  async start(token: unknown, length?: unknown, pace?: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    if (r.status === "active") return this.ok(me, "game_active");
    if (r.host !== me.id) return { http: 403, body: { ok: false, status: "not_host", message: `Only the host (${this.name(r.host)}) can start.`, state: this.view(me) } };
    if (r.players.length < MIN_PLAYERS) return { http: 409, body: { ok: false, status: "need_players", message: `Need at least ${MIN_PLAYERS} players. Share the code ${r.code}.`, state: this.view(me) } };
    const parsed = parseWordLength(length, secretWords());
    if (parsed.error) return err(400, "bad_length", parsed.error);
    if (parsed.length != null) r.wordLength = parsed.length;
    const paced = applyTurnPace(r.cfg.turnMs, pace);
    if (paced.error) return err(400, "bad_pace", paced.error);
    r.cfg.turnMs = paced.turnMs;
    const now = Date.now();
    const secret = this.peekSecret();
    this.takeSecret(secret);
    const g = this.beginRound(secret, now);
    const out: Outgoing[] = [];
    for (const p of this.others(me)) {
      out.push(p.id === g.turn ? this.turnEvent(g)[0] : this.ev("game_started", p, { turn: this.name(g.turn), length: secret.length, deadline: g.deadline }));
    }
    await this.save();
    this.send(out);
    return this.ok(me, "started", {}, 200);
  }

  async setPace(token: unknown, pace: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    if (r.status === "active") return this.ok(me, "game_active");
    if (r.host !== me.id) return { http: 403, body: { ok: false, status: "not_host", message: "Only the host can set the turn speed.", state: this.view(me) } };
    const paced = applyTurnPace(r.cfg.turnMs, pace ?? "");
    if (paced.error) return err(400, "bad_pace", paced.error);
    if (pace == null || String(pace).trim() === "") return err(400, "bad_pace", "Turn speed is fast or normal.");
    r.cfg.turnMs = paced.turnMs;
    await this.save();
    return this.ok(me, "pace_set", { pace: r.cfg.turnMs === FAST_TURN_MS ? "fast" : "normal" });
  }

  /** Host turns family-friendly mode on or off (lobby, between rounds, or mid-round). */
  async setFamily(token: unknown, on: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    if (r.host !== me.id) return { http: 403, body: { ok: false, status: "not_host", message: "Only the host can change family-friendly mode.", state: this.view(me) } };
    const v = on == null ? "" : String(on).trim().toLowerCase();
    if (!["on", "off", "true", "false", "1", "0"].includes(v)) return err(400, "bad_family", "Family-friendly mode is on or off.");
    r.familyFriendly = v === "on" || v === "true" || v === "1";
    await this.save();
    return this.ok(me, "family_set", { family_friendly: r.familyFriendly });
  }

  async guess(token: unknown, raw: unknown, rawNote?: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const word = normalizeWord(raw);
    const note = cleanNote(rawNote);
    const r = this.room!;
    if (r.status === "lobby" || r.status === "over") return this.openWithGuess(me, word, note);
    const g = r.game;
    if (r.status !== "active" || !g) { await this.touch(); return this.ok(me, "no_game"); }
    if (g.turn !== me.id) { await this.touch(); return this.ok(me, "not_your_turn", { turn: this.name(g.turn) }); }
    return this.playGuess(me, word, Date.now(), {}, note);
  }

  private async openWithGuess(me: Player, word: string, note: string | null = null): Promise<Reply> {
    const r = this.room!;
    if (r.host !== me.id) {
      await this.touch();
      return this.ok(me, "waiting_for_host", { message: `Waiting for ${this.name(r.host)} to start the game.` });
    }
    if (r.players.length < MIN_PLAYERS) {
      await this.touch();
      return this.ok(me, "waiting_for_friend", { message: `Waiting for a friend to join: invite @name or share code ${r.code}.` });
    }
    const secret = this.peekSecret();
    const bad = checkWord(word, secret.length, validBlob());
    if (bad) { await this.touch(); return this.ok(me, "rejected", { message: bad }); }
    if (r.familyFriendly && familyBlocked(word)) {
      await this.touch();
      return this.ok(me, "rejected", { message: "Keep it family-friendly, try another word." });
    }
    const now = Date.now();
    this.takeSecret(secret);
    this.beginRound(secret, now);
    return this.playGuess(me, word, now, { opened: true }, note);
  }

  private async playGuess(me: Player, word: string, now: number, extra: Record<string, unknown>, note: string | null = null): Promise<Reply> {
    const r = this.room!;
    const g = r.game!;
    const bad = checkWord(word, g.secret.length, validBlob());
    if (bad) { await this.touch(); return this.ok(me, "rejected", { message: bad }); }
    if (r.familyFriendly && familyBlocked(word)) {
      await this.touch();
      return this.ok(me, "rejected", { message: "Keep it family-friendly, try another word." });
    }
    const [a, b] = clue(g.secret, word);
    const dup = g.rows.find((x) => x.word === word);
    if (dup && word !== g.secret) { await this.touch(); return this.ok(me, "repeat", { word, a, b, by: dup.player }); }
    const kind: Kind = word.length === g.secret.length ? "call" : "probe";
    g.rows.push({ player: me.name, word, a, b, kind, t: now, ...(note ? { note } : {}) });
    me.skipsInRow = 0;
    g.skipsInRow = 0;
    const noteExtra = note ? { note, by: me.name } : {};
    if (word === g.secret) {
      const pts = winPoints(word);
      const s = (r.scores[me.name] ??= { points: 0, wins: 0 });
      s.points += pts;
      s.wins += 1;
      this.finish("won", me, pts, now, note);
      const out = this.overEvents(me);
      await this.save();
      this.send(out);
      return this.ok(me, "won", { word, a, b, points: pts, ...(note ? { note } : {}), ...extra });
    }
    // One guess per turn (2026-12-12.2): every accepted guess that doesn't win, a clue or a call, passes the turn.
    // Status stays "wrong_call" for old clients, which print "{next}'s turn now" for it; "kind" says clue or call.
    // Rejected words and repeats returned above, so they never use the turn.
    this.advance(g, now);
    const out = this.turnEvent(g, noteExtra);
    for (const p of this.others(me)) {
      if (p.id === g.turn) continue;
      if (extra.opened) {
        out.push(this.ev("game_started", p, { turn: this.name(g.turn), length: g.secret.length, deadline: g.deadline, ...noteExtra }));
      } else {
        out.push(this.ev("board_updated", p, { by: me.name, word, a, b, kind, turn: this.name(g.turn), deadline: g.deadline, ...(note ? { note } : {}) }));
      }
    }
    await this.save();
    this.send(out.filter((o) => o.to.id !== me.id));
    return this.ok(me, "wrong_call", { word, a, b, kind, next: this.name(g.turn), ...(note ? { note } : {}), ...extra });
  }

  /** Host closes the room for everyone. Callers must already be authenticated. */
  private async closeRoom(me: Player, extra: Record<string, unknown> = {}): Promise<Reply> {
    const r = this.room!;
    const code = r.code;
    const out = this.others(me).map((p) => this.ev("room_closed", p, { closed_by: me.name, code, ...extra }));
    await this.destroy();
    this.send(out);
    return { http: 200, body: { ok: true, status: "room_closed", code, closed_by: me.name, ...extra } };
  }

  async vote(token: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    const g = r.game;
    // Lobby or after a round: the host closes the room; anyone else just leaves.
    if (r.status !== "active" || !g) {
      if (r.host !== me.id) return this.leave(token);
      return this.closeRoom(me);
    }
    // Mid-round with only one player: cancel at once and close the room.
    if (r.players.length < 2) {
      this.finish("cancelled", null, 0, Date.now());
      return this.closeRoom(me, { word: g.secret, last: r.last });
    }
    const now = Date.now();
    const cast = castVote(g.votes, me.id);
    const already = cast.already;
    g.votes = cast.votes;
    const needed = votesNeeded(r.players.length);
    if (g.votes.length < needed) {
      // Tell the players who haven't voted yet (their own Nota's alert): on every new vote, and on a repeat
      // vote at most once a minute (the voter may be nudging a friend who missed it).
      const alert = voteAlertDue(already, g.voteAlertAt, now);
      if (alert) g.voteAlertAt = now;
      const out = alert ? r.players.filter((p) => !g.votes.includes(p.id)).map((p) =>
        this.ev("vote_cancel", p, { by: me.name, votes: g.votes.length, needed, players: r.players.length, repeat: already })) : [];
      // A repeat vote that sends no alert changed nothing but lastActive.
      if (already && !alert) await this.touch(); else await this.save();
      this.send(out);
      return this.ok(me, "vote_recorded", { already, alerted: alert, votes: g.votes.length, needed, players: r.players.length });
    }
    this.finish("cancelled", null, 0, Date.now());
    const out = this.overEvents(me);
    await this.save();
    this.send(out);
    return this.ok(me, "cancelled", { word: g.secret, votes: g.votes.length, needed, players: r.players.length });
  }

  /**
   * "Keep playing": the player answers a cancel alert by clearing every pending cancel vote for this round, so a
   * later vote cancel starts from zero. Everyone else is told. Quiet when no vote is pending.
   */
  async keepPlaying(token: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    const g = r.game;
    if (r.status !== "active" || !g) { await this.touch(); return this.ok(me, "no_game"); }
    if (!g.votes.length) { await this.touch(); return this.ok(me, "no_votes"); }
    const cleared = clearVotes(g.votes);
    g.votes = cleared.votes;
    g.voteAlertAt = undefined;
    const out = r.players.filter((p) => p.id !== me.id).map((p) =>
      this.ev("vote_cleared", p, { by: me.name, cleared: cleared.cleared }));
    await this.save();
    this.send(out);
    return this.ok(me, "votes_cleared", { cleared: cleared.cleared });
  }

  async leave(token: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    const now = Date.now();
    const idx = r.players.findIndex((p) => p.id === me.id);
    const g = r.status === "active" ? r.game : null;
    const hadTurn = g?.turn === me.id;
    r.players.splice(idx, 1);
    if (r.hookRetries?.length) {
      const left = r.hookRetries.filter((x) => x.playerId !== me.id);
      if (left.length) r.hookRetries = left; else delete r.hookRetries;
    }
    if (!r.players.length) {
      await this.destroy();
      return { http: 200, body: { ok: true, status: "left", room_closed: true } };
    }
    if (r.host === me.id) r.host = r.players[0].id;
    let out: Outgoing[] = r.players.map((p) => this.ev("player_left", p, { left: me.name, host: this.name(r.host), players: r.players.length }));
    if (g) {
      g.votes = g.votes.filter((v) => v !== me.id);
      if (r.players.length < MIN_PLAYERS) {
        this.finish("abandoned", null, 0, now);
        out = this.overEvents(null);
      } else if (hadTurn) {
        this.beginTurn(g, r.players[idx % r.players.length].id, now);
        out = out.concat(this.turnEvent(g));
      }
    }
    await this.save();
    this.send(out);
    return { http: 200, body: { ok: true, status: "left", room_closed: false } };
  }

  // Any player can invite, in the lobby or between rounds. Each handle gets "sent" (webhook 2xx),
  // "queued" (stored, wake failed or no hook), "busy" (inbound flood, not stored), "not_set_up" or
  // "bad_handle"; only the inviter sees that, and the invitee's Nota only learns of rooms it was invited to.
  async invite(token: unknown, handles: unknown, fromHandle?: unknown, ownerKey?: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    if (r.status === "active") return this.ok(me, "game_active");
    if (r.players.length >= MAX_PLAYERS) return err(409, "full", `Room ${r.code} is full (${MAX_PLAYERS} players).`);
    const raw = Array.isArray(handles) ? handles.slice(0, MAX_HANDLES_PER_INVITE) : [];
    const list = [...new Set(raw.map(normalizeHandle).filter((h): h is string => !!h))];
    const bad = raw.filter((h) => !normalizeHandle(h)).map((h) => String(h).slice(0, 20));
    if (!list.length) return { http: 400, body: { ok: false, status: "bad_handle", message: "Invite friends by their X handle, like invite @ben.", bad } };
    const now = Date.now();
    const budget = inviteBudget(r.invitesSent ?? [], now, list.length);
    if (!budget.ok) return { http: 429, body: { ok: false, status: "invite_limit", message: `Too many invites. Send the code ${r.code}, or try again in an hour.`, state: this.view(me) } };
    r.invitesSent = [...budget.recent, ...list.map(() => now)];
    await this.save();
    // The inviter's handle goes on the invite only if their Nota proves it holds it; otherwise just the room name.
    const fh = normalizeHandle(fromHandle);
    const verified = fh && validOwnerKey(ownerKey)
      ? await (this.env.ROOMS.getByName("@" + fh) as unknown as Room).handleOwns(ownerKey)
      : false;
    // All handles at once: the reply waits for the slowest wake check (INVITE_REPLY_WAIT_MS), not the sum,
    // so inviting 5 friends can't hold the room for ~25 s. Results keep the order of the handles given.
    const results = await Promise.all(list.map(async (h): Promise<{ handle: string; status: string; wake?: WakeResult }> => {
      const inv: Invite = { id: `inv-${r.code}-${randHex(5)}`, room: r.code, from: me.name, ...(verified && fh ? { fromHandle: fh } : {}), length: r.wordLength, at: now, exp: now + INVITE_TTL_MS };
      const res = await (this.env.ROOMS.getByName(`@${h}`) as unknown as Room).handleAddInvite(inv);
      const event = { v: 1, type: "invited", handle: h, ...inv };
      // Quick 2xx check for "sent"; if it is still running after INVITE_REPLY_WAIT_MS, say queued
      // but leave the same fetch going (do not abort, that would cancel the routine).
      // `status` stays sent/queued/busy/not_set_up for old clients; `wake` says why a stored invite is queued.
      const wake: WakeResult | null = !res.stored ? null : res.hook ? await this.deliverInvite(h, res.hook, event, res.broken) : "no_hook";
      const status = inviteResultStatus({ registered: res.registered, stored: res.stored, delivered: wake === "ok" });
      return { handle: h, status, ...(wake && status === "queued" ? { wake } : {}) };
    }));
    return this.ok(me, "invited", { results, bad });
  }

  private async deliverInvite(handle: string, hook: Hook, event: Record<string, unknown>, flagged: boolean): Promise<WakeResult> {
    const task = this.hookStub(event.id).hookDeliver(hook, event);
    // Whenever it finishes (even after the 5 s check), tell the handle record about a refusal, or a 2xx when flagged.
    this.ctx.waitUntil(task.then(async (o) => {
      if (!(isRefusal(o.status) || (o.ok && flagged))) return;
      await (this.env.ROOMS.getByName(`@${handle}`) as unknown as Room).handleWake(hook.url, o.status);
    }).catch(() => undefined));
    const raced = await firstSettledOrWait(task, INVITE_REPLY_WAIT_MS);
    return raced.timedOut ? "no_answer" : wakeResult(raced.value.status);
  }

  // ---------- webhook ping (setup check) ----------
  // Sends a harmless {"type": "ping"} to a hook this caller registered and reports the HTTP status, never the
  // URL or key. The answer is stored under `ping:<slot>` and reused for a while, so asking again (setup-status,
  // `nota webhook test`) doesn't wake the routine again. At most PINGS_PER_HOUR fresh wakes per slot an hour.

  private async pingHook(slot: string, hook: Hook | null, event: Record<string, unknown>,
                         record: (url: string, status: HookStatus) => Promise<void>,
                         flag: () => Promise<{ scope: string; b: Broken | undefined }>): Promise<Reply> {
    const view = async (rec: Pick<PingRec, "result" | "http" | "at"> | null, extra: Record<string, unknown> = {}): Promise<Reply> => {
      const result = rec ? rec.result : "not_checked";
      const f = await flag();
      const fb = brokenView(f.b);
      return { http: 200, body: { ok: true, status: "ping", result, http: rec?.http ?? null, at: rec?.at ?? null,
        webhook_ok: pingVerdict(result), ...extra, ...(fb ? { alerts_broken: { scope: f.scope, ...fb } } : {}) } };
    };
    if (!hook) return view({ result: "no_hook", http: null, at: Date.now() });
    const key = `ping:${slot}`;
    const now = Date.now();
    const hookHash = await sha256(`${hook.url}\n${hook.key ?? ""}`);
    const prev = (await this.ctx.storage.get<PingRec>(key)) ?? null;
    if (pingReusable(prev, hookHash, now)) return view(prev, { cached: true });
    const recent = (prev?.recent ?? []).filter((t) => now - t < 3600_000);
    if (recent.length >= PINGS_PER_HOUR) {
      return view(prev && prev.hook === hookHash ? prev : null, { cached: true, rate_limited: true });
    }
    const rec: PingRec = { hook: hookHash, at: now, result: "pending", http: null, recent: [...recent, now] };
    await this.ctx.storage.put(key, rec);
    const done = Room.post(hook, event, 1, WEBHOOK_TIMEOUT_MS).then(async (o) => {
      const cur = await this.ctx.storage.get<PingRec>(key);
      const next: PingRec = { ...(cur ?? rec), result: wakeResult(o.status), http: typeof o.status === "number" ? o.status : null };
      if (cur && cur.at === rec.at) await this.ctx.storage.put(key, next);
      await record(hook.url, o.status);
      return next;
    });
    this.ctx.waitUntil(done.then(() => undefined));
    const raced = await firstSettledOrWait(done, PING_WAIT_MS);
    return view(raced.timedOut ? rec : raced.value, { cached: false });
  }

  /** POST /rooms/{code}/ping: ping this player's own turn-alert hook. */
  async ping(token: unknown): Promise<Reply> {
    const me = await this.auth(token);
    if ("http" in me) return me;
    const r = this.room!;
    return this.pingHook(`p:${me.id}`, me.hook, { v: 1, type: "ping", id: `ping-${r.code}-${randHex(5)}`, room: r.code, at: Date.now() },
      (url, status) => this.playerWake(me.id, url, status),
      async () => ({ scope: "player", b: this.room?.players.find((x) => x.id === me.id)?.broken }));
  }

  /** POST /handles/{handle}/ping: ping the hook stored with this handle (owner key). */
  async handlePing(key: unknown): Promise<Reply> {
    const rec = await this.hauth(key);
    if ("http" in rec) return rec;
    return this.pingHook("h", rec.hook, { v: 1, type: "ping", id: `ping-h-${randHex(5)}`, room: "PING", handle: rec.handle, at: Date.now() },
      (url, status) => this.handleWake(url, status),
      async () => ({ scope: "handle", b: (await this.hrec())?.broken }));
  }

  // ---------- handle records (objects named "@<handle>") ----------

  private async hrec(): Promise<HandleRec | null> {
    return (await this.ctx.storage.get<HandleRec>("handle")) ?? null;
  }

  private async hauth(key: unknown): Promise<HandleRec | Reply> {
    const k = validOwnerKey(key);
    const rec = await this.hrec();
    // same answer for "no such handle" and "wrong key": a key holder learns nothing about others
    if (!k || !rec || rec.keyHash !== (await sha256(k))) return err(401, "bad_key", "This Nota doesn't hold that handle.");
    const now = Date.now();
    if (ownerCallNeedsWrite(rec.lastOwnerCall, rec.broken, now)) {
      rec.lastOwnerCall = now; // this Nota is alive: it can't be auto-released for the current run
      await this.ctx.storage.put("handle", rec);
    }
    return rec;
  }

  private static handleFlag(rec: HandleRec): Record<string, unknown> {
    const fb = brokenView(rec.broken);
    return fb ? { alerts_broken: { scope: "handle", ...fb } } : {};
  }

  /**
   * How a wake or ping to this handle's hook went (refusals and 2xx only matter). Sets or clears the flag, and
   * releases the handle once shouldRelease() holds: RELEASE_MIN_REJECTIONS refusals (401/403/404/410) over
   * RELEASE_MIN_SPAN_MS, no 2xx in between, and no owner-key call since the first. Releasing drops the hook,
   * the key hash and pending invites; the old Nota can claim it again if it's still free.
   */
  async handleWake(hookUrl: string, status: HookStatus): Promise<void> {
    const rec = await this.hrec();
    if (!rec || !rec.hook || rec.hook.url !== hookUrl) return;
    const nb = nextBroken(rec.broken, status, Date.now());
    if (nb === undefined) return;
    if (nb && shouldRelease(nb, rec.lastOwnerCall)) {
      console.log(`nota handle auto-released after ${nb.relCount} refusals over ${Math.round((nb.relAt! - nb.relSince!) / 3600_000)}h`);
      await this.ctx.storage.deleteAlarm();
      await this.ctx.storage.deleteAll();
      return;
    }
    const next: HandleRec = { ...rec };
    if (nb) next.broken = nb; else delete next.broken;
    await this.ctx.storage.put("handle", next);
  }

  /** First claim wins; a re-claim (to change the webhook) needs the same owner key. */
  async handleClaim(handle: string, key: unknown, hookUrl: unknown, hookKey: unknown): Promise<Reply> {
    const k = validOwnerKey(key);
    if (!k) return err(400, "bad_key", "Missing owner key.");
    const hook = hookFrom(hookUrl, hookKey, this.env.ALLOW_HTTP_HOOKS === "1");
    if (hook === "bad") return err(400, "bad_webhook", "The webhook must be an https URL (and the key plain text).");
    const now = Date.now();
    const h = await sha256(k);
    const rec = await this.hrec();
    if (rec && rec.keyHash !== h) return err(409, "taken", `@${handle} is already claimed by another Nota.`);
    const storedHook = rec ? nextHandleHook(rec.hook, hook) : hook;
    const next: HandleRec = rec
      ? { ...rec, hook: storedHook, updatedAt: now, lastOwnerCall: now }
      : { handle, keyHash: h, hook: storedHook, invites: [], inbound: [], claimedAt: now, updatedAt: now, lastOwnerCall: now };
    if (hook) {
      delete next.broken; // `nota webhook set` (a re-claim with a hook) clears the flag and the cached ping
      await this.ctx.storage.delete("ping:h");
    }
    await this.ctx.storage.put("handle", next);
    return { http: 200, body: { ok: true, status: rec ? "updated" : "claimed", handle, webhook: !!storedHook, ...Room.handleFlag(next) } };
  }

  async handleRelease(key: unknown): Promise<Reply> {
    const rec = await this.hauth(key);
    if ("http" in rec) return rec;
    await this.ctx.storage.deleteAlarm();
    await this.ctx.storage.deleteAll();
    return { http: 200, body: { ok: true, status: "released", handle: rec.handle } };
  }

  private async syncHandleAlarm(retries: Record<string, InviteRetry> | undefined): Promise<void> {
    const at = nextInviteRetryAt(retries);
    if (at !== null) await this.ctx.storage.setAlarm(at);
    else await this.ctx.storage.deleteAlarm();
  }

  async handleInvites(key: unknown): Promise<Reply> {
    const rec = await this.hauth(key);
    if ("http" in rec) return rec;
    const now = Date.now();
    const invites = rec.invites.filter((x) => x.exp > now);
    // Listing invites does NOT stop retries: the caller (e.g. `nota event`) asks for the list before it
    // draws the invite card. Retries stop only when the recipient's Nota reports the invite shown
    // (handleInviteShown), or when the invite is joined/dismissed or expires.
    const retries = pruneInviteRetries(rec.inviteRetries, invites, now); // expired invites: no more retries
    const retriesChanged = Object.keys(retries).length !== Object.keys(rec.inviteRetries ?? {}).length;
    if (invites.length !== rec.invites.length || retriesChanged) {
      const next: HandleRec = { ...rec, invites };
      if (Object.keys(retries).length) next.inviteRetries = retries;
      else delete next.inviteRetries;
      await this.ctx.storage.put("handle", next);
      if (retriesChanged) await this.syncHandleAlarm(next.inviteRetries);
    }
    return { http: 200, body: { ok: true, status: "invites", handle: rec.handle, invites: [...invites].reverse(), now, ...Room.handleFlag(rec) } };
  }

  async handleDismiss(key: unknown, room: unknown): Promise<Reply> {
    const rec = await this.hauth(key);
    if ("http" in rec) return rec;
    const now = Date.now();
    const invites = rec.invites.filter((x) => x.room !== String(room ?? "").toUpperCase());
    const retries = pruneInviteRetries(rec.inviteRetries, invites, now);
    const next: HandleRec = { ...rec, invites };
    if (Object.keys(retries).length) next.inviteRetries = retries;
    else delete next.inviteRetries;
    await this.ctx.storage.put("handle", next);
    await this.syncHandleAlarm(next.inviteRetries);
    return { http: 200, body: { ok: true, status: "dismissed", left: invites.length, ...Room.handleFlag(rec) } };
  }

  /** The recipient's Nota reports that an invite was shown (card prepared, or listed by `invites`).
   * Stops that invite's automatic retries. Owner key required. The invite itself stays pending. */
  async handleInviteShown(key: unknown, ids: unknown): Promise<Reply> {
    const rec = await this.hauth(key);
    if ("http" in rec) return rec;
    const list = (Array.isArray(ids) ? ids : [ids]).filter((x) => typeof x === "string" && x).map((x) => String(x).slice(0, 80));
    const now = Date.now();
    const invites = rec.invites.filter((x) => x.exp > now);
    const retries = pruneInviteRetries(rec.inviteRetries, invites, now);
    for (const id of list) delete retries[id];
    const next: HandleRec = { ...rec, invites };
    if (Object.keys(retries).length) next.inviteRetries = retries;
    else delete next.inviteRetries;
    await this.ctx.storage.put("handle", next);
    await this.syncHandleAlarm(next.inviteRetries);
    return { http: 200, body: { ok: true, status: "invite_shown", ...Room.handleFlag(rec) } };
  }

  /** Called by a room: does this owner key hold this handle? (No details either way.) */
  async handleOwns(key: unknown): Promise<boolean> {
    const rec = await this.hauth(key);
    return !("http" in rec);
  }

  /** Called by a room. Stores the invite if the handle is claimed; returns the hook to wake (if any). */
  async handleAddInvite(inv: Invite): Promise<{ registered: boolean; stored: boolean; hook: Hook | null; broken: boolean }> {
    const rec = await this.hrec();
    if (!rec) return { registered: false, stored: false, hook: null, broken: false };
    const now = Date.now();
    const inbound = rec.inbound.filter((t) => now - t < 3600_000);
    const flood = inbound.length >= HANDLE_INBOUND_PER_HOUR;
    if (!flood) {
      inbound.push(now);
      const invites = addInvite(rec.invites, inv, now);
      const retries = rec.hook
        ? scheduleInviteRetry(rec.inviteRetries, invites, inv, now)
        : pruneInviteRetries(rec.inviteRetries, invites, now);
      const next: HandleRec = { ...rec, inbound, invites };
      if (Object.keys(retries).length) next.inviteRetries = retries;
      else delete next.inviteRetries;
      await this.ctx.storage.put("handle", next);
      await this.syncHandleAlarm(next.inviteRetries);
    }
    return { registered: true, stored: !flood, hook: flood ? null : rec.hook, broken: !!rec.broken };
  }

  async testDestroy(): Promise<Reply> {
    const had = !!this.room;
    await this.destroy(false);
    return { http: 200, body: { ok: true, status: "destroyed", existed: had } };
  }

  // ---------- timers ----------

  private async handleAlarm(rec: HandleRec): Promise<void> {
    const now = Date.now();
    const invites = rec.invites.filter((x) => x.exp > now);
    if (!rec.hook) {
      const next: HandleRec = { ...rec, invites };
      delete next.inviteRetries;
      await this.ctx.storage.put("handle", next);
      await this.ctx.storage.deleteAlarm();
      return;
    }
    const { due, next: retries } = popDueInviteRetries(rec.inviteRetries, invites, now);
    const updated: HandleRec = { ...rec, invites };
    if (Object.keys(retries).length) updated.inviteRetries = retries;
    else delete updated.inviteRetries;
    await this.ctx.storage.put("handle", updated);
    await this.syncHandleAlarm(updated.inviteRetries);
    if (!due.length) return;
    const hook = rec.hook;
    const flagged = !!rec.broken;
    this.ctx.waitUntil(Promise.all(due.map(({ invite, attempt }) => {
      const event = { v: 1, type: "invited", handle: rec.handle, ...invite };
      const deliveryId = `${invite.id}-r${attempt}`;
      return this.hookStub(deliveryId).hookDeliver(hook, event, deliveryId, true).then(async (o) => {
        if (!(isRefusal(o.status) || (o.ok && flagged))) return;
        await this.handleWake(hook.url, o.status);
      }).catch(() => undefined);
    })));
  }

  async alarm(): Promise<void> {
    const r = this.room;
    if (!r) {
      const rec = await this.hrec();
      if (rec) { await this.handleAlarm(rec); return; }
      await this.ctx.storage.deleteAll();
      return;
    }
    const now = Date.now();
    if (now >= r.lastActive + r.cfg.idleMs) { await this.destroy(); return; }
    const out: Outgoing[] = [];
    const retryJobs: { to: Player; event: Record<string, unknown>; id: string }[] = [];
    if (r.hookRetries?.length) {
      const future: HookRetry[] = [];
      for (const hr of r.hookRetries) {
        if (hr.dueAt <= now) {
          const p = r.players.find((x) => x.id === hr.playerId);
          if (r.status === "active" && r.game && p?.hook && p.hook.url === hr.hookUrl
              && (hr.event.round === undefined || Number(hr.event.round) === r.round)) {
            retryJobs.push({ to: p, event: hr.event, id: hr.id });
          }
        } else {
          future.push(hr);
        }
      }
      if (future.length) r.hookRetries = future; else delete r.hookRetries;
    }
    const g = r.status === "active" ? r.game : null;
    if (g && now >= g.skipAt) {
      this.bumpStats({ turn_timeouts: 1 });
      const skipped = r.players.find((p) => p.id === g.turn)!;
      skipped.skipsInRow += 1;
      g.skipsInRow += 1;
      if (g.skipsInRow >= 2 * r.players.length) {
        this.finish("timeout", null, 0, now);
        out.push(...this.overEvents(null));
      } else {
        this.advance(g, now);
        out.push(this.ev("turn_skipped", skipped, { skipped: skipped.name, next: this.name(g.turn) }));
        out.push(...this.turnEvent(g, { after_skip: skipped.name }));
      }
    }
    await this.save();
    // Don't await delivery: a long webhook must not block every other request on this room.
    this.send(out);
    this.sendRetries(retryJobs);
  }
}
