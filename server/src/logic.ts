// Pure game math shared by the room object and the unit tests. No I/O.

export const CODE_ALPHABET = "ACDEFHJKMNPRTUVWXY3479"; // no 0/O, 1/I/L, 2/Z, 5/S, 6/G, 8/B
export const CODE_LEN = 4;
export const MAX_PLAYERS = 8;
export const MIN_PLAYERS = 2;
export const NAME_MAX = 24;
export const WHOLE_WORD_BONUS = 10;
export const PALETTE = [
  "#FF573E", "#14AAA4", "#7B6CFF", "#E8A548", "#3D8BFF", "#E0559A", "#3FAE5A", "#9C6B3F",
];
const LENGTH_WEIGHTS: Record<number, number> = { 3: 0.35, 4: 1, 5: 1, 6: 1, 7: 1, 8: 0.9, 9: 0.45, 10: 0.3 };

/** A = letters in common (multiset), B = same letter in the same slot from the left. */
export function clue(secret: string, guess: string): [number, number] {
  const s = secret.toUpperCase();
  const g = guess.toUpperCase();
  const count = new Map<string, number>();
  for (const ch of s) count.set(ch, (count.get(ch) ?? 0) + 1);
  let a = 0;
  for (const ch of g) {
    const n = count.get(ch) ?? 0;
    if (n > 0) {
      a++;
      count.set(ch, n - 1);
    }
  }
  let b = 0;
  for (let i = 0; i < Math.min(s.length, g.length); i++) if (s[i] === g[i]) b++;
  return [a, b];
}

/** Winner's points: 1 per win (2026-12-12.2), whatever the length. */
export function winPoints(_secret: string): number {
  return 1;
}

export function normalizeWord(raw: unknown): string {
  return String(raw ?? "").replace(/\s+/g, "").toUpperCase();
}

export function normalizeCode(raw: unknown): string {
  return String(raw ?? "").trim().toUpperCase();
}

export function isCode(code: string): boolean {
  if (code.length !== CODE_LEN) return false;
  for (const ch of code) if (!CODE_ALPHABET.includes(ch)) return false;
  return true;
}

export function randomCode(rand: (n: number) => number): string {
  let out = "";
  for (let i = 0; i < CODE_LEN; i++) out += CODE_ALPHABET[rand(CODE_ALPHABET.length)];
  return out;
}

/** Display name: printable, trimmed, at most NAME_MAX characters. Empty -> null. */
export const NOTE_MAX = 140;

/** Optional chat note attached to a guess: printable, trimmed, outer quotes stripped, at most NOTE_MAX chars. */
export function cleanNote(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  let s = raw
    .replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (s.length >= 2) {
    const first = s[0], last = s[s.length - 1];
    if ((first === '"' && last === '"') || (first === "'" && last === "'")
      || (first === "\u201c" && last === "\u201d") || (first === "\u2018" && last === "\u2019")) {
      s = s.slice(1, -1).trim();
    }
  }
  const chars = Array.from(s).slice(0, NOTE_MAX).join("").trim();
  return chars ? chars : null;
}

export function cleanName(raw: unknown): string | null {
  const s = String(raw ?? "")
    .replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2066-\u2069]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  const chars = Array.from(s).slice(0, NAME_MAX).join("").trim();
  return chars ? chars : null;
}

/** Make `name` unique among `taken` (case-insensitive) by adding " 2", " 3", ... */
export function uniqueName(name: string, taken: string[]): string {
  const low = new Set(taken.map((t) => t.toLowerCase()));
  if (!low.has(name.toLowerCase())) return name;
  for (let i = 2; ; i++) {
    const base = Array.from(name).slice(0, NAME_MAX - 3).join("");
    const cand = `${base} ${i}`;
    if (!low.has(cand.toLowerCase())) return cand;
  }
}

/** Votes needed to cancel: more than half of the players in the game. */
export function votesNeeded(players: number): number {
  return Math.floor(players / 2) + 1;
}

/** A repeat cancel vote re-alerts the players who haven't voted at most this often (per round). */
export const REVOTE_ALERT_MS = 60_000;

/** Cast a cancel vote. Voting twice changes nothing (already = true). */
export function castVote(votes: string[], id: string): { votes: string[]; already: boolean } {
  return votes.includes(id) ? { votes, already: true } : { votes: [...votes, id], already: false };
}

/** Should a vote alert go out now? A new vote always alerts; a repeat only when the last alert is old enough. */
export function voteAlertDue(already: boolean, lastAlertAt: number | undefined, now: number): boolean {
  return !already || lastAlertAt === undefined || now - lastAlertAt >= REVOTE_ALERT_MS;
}

/** "Keep playing": drop every pending cancel vote for the round. */
export function clearVotes(votes: string[]): { votes: string[]; cleared: number } {
  return { votes: [], cleared: votes.length };
}

/** Newline-wrapped word blob membership (lowercase words, one per line). */
export function inBlob(blob: string, word: string): boolean {
  const w = word.toLowerCase();
  if (!/^[a-z]+$/.test(w)) return false;
  return blob.includes("\n" + w + "\n");
}

export function checkWord(word: string, length: number, blob: string): string | null {
  if (!/^[A-Za-z]+$/.test(word)) return "Letters only, one word.";
  if (word.length > length) return `${word} is too long. The board has ${length} letters.`;
  if (!inBlob(blob, word)) return `${word} isn't in my word list.`;
  return null;
}

export function lengthBounds(words: string[]): [number, number] {
  let lo = Infinity, hi = 0;
  for (const w of words) {
    if (w.length < lo) lo = w.length;
    if (w.length > hi) hi = w.length;
  }
  return [lo, hi];
}

export function lengthError(lo: number, hi: number): string {
  return `Pick a length from ${lo} to ${hi}, or type new game for a random one.`;
}

/** Optional word length for create/start: omitted -> null, a valid n, or an error message. */
export function parseWordLength(raw: unknown, words: string[]): { length: number | null; error?: string } {
  if (raw == null || raw === "") return { length: null };
  const n = typeof raw === "number" ? raw : Number(raw);
  const [lo, hi] = lengthBounds(words);
  if (!Number.isInteger(n) || n < lo || n > hi) return { length: null, error: lengthError(lo, hi) };
  return { length: n };
}

/** Player-facing turn limit (1 minute) plus a quiet 15s server delivery buffer (75s total, no mid-turn warning). */
export const PLAYER_TURN_MS = 60_000;
export const TURN_BUFFER_MS = 15_000;
export const NORMAL_TURN_MS = PLAYER_TURN_MS + TURN_BUFFER_MS;
export const BIG_ROOM_TURN_MS = NORMAL_TURN_MS;
export const BIG_ROOM_PLAYERS = 4;
export const FAST_TURN_MS = NORMAL_TURN_MS;
/** Total server-side turn length. All rooms use 75s (1 min + 15s delivery buffer); custom test timers are used as is. */
export function effectiveTurnMs(turnMs: number, _players: number): number {
  return turnMs;
}
/** Player-facing turn seconds reported in room limits (hides the quiet 15s delivery buffer). */
export function playerTurnSeconds(turnMs: number): number {
  const ms = turnMs === NORMAL_TURN_MS ? PLAYER_TURN_MS : turnMs;
  return Math.max(1, Math.round(ms / 1000));
}
export const GRACE_MS = 0;

export type TurnPace = "fast" | "normal";

/** Apply a host-chosen pace to the room's current turn length. All rooms use 1-minute turns; fast/normal stay accepted. */
export function applyTurnPace(turnMs: number, pace: unknown): { turnMs: number; error?: string } {
  if (pace == null || pace === "") return { turnMs };
  const p = String(pace).trim().toLowerCase();
  if (p === "fast" || p === "normal") return { turnMs: NORMAL_TURN_MS };
  return { turnMs, error: "Turn speed is fast or normal." };
}

export function pickSecret(words: string[], rand: () => number, avoid: Set<string> = new Set(), length?: number): string {
  const matches = (w: string, skip: Set<string>) => !skip.has(w) && (length == null || w.length === length);
  let pool = words.filter((w) => matches(w, avoid));
  if (!pool.length) pool = words.filter((w) => matches(w, new Set()));
  if (!pool.length) pool = words;
  let total = 0;
  for (const w of pool) total += LENGTH_WEIGHTS[w.length] ?? 0.2;
  let r = rand() * total;
  for (const w of pool) {
    r -= LENGTH_WEIGHTS[w.length] ?? 0.2;
    if (r <= 0) return w;
  }
  return pool[pool.length - 1];
}

/** Next seat after `from` in a ring of `n` seats. */
export function nextSeat(from: number, n: number): number {
  return n ? (from + 1) % n : 0;
}

/** Webhook target: https only, sane length, no credentials in the URL. */
export function validWebhookUrl(raw: unknown, allowHttp = false): string | null {
  if (typeof raw !== "string" || raw.length > 600) return null;
  let u: URL;
  try {
    u = new URL(raw);
  } catch {
    return null;
  }
  if ((u.protocol !== "https:" && !(allowHttp && u.protocol === "http:")) || u.username || u.password) return null;
  return u.toString();
}

/** Sender key: printable ASCII, no spaces; a leading "Bearer " or "Authorization: Bearer " is dropped. */
export function cleanKey(raw: unknown): string | null {
  if (raw == null || raw === "") return null;
  let s = String(raw).trim().replace(/^authorization:\s*/i, "").replace(/^bearer\s+/i, "").trim();
  if (!/^[\x21-\x7e]{8,400}$/.test(s)) return null;
  return s;
}

// ---------- handles and invites ----------

export const INVITES_PER_ROOM_HOUR = 10;
export const INVITE_TTL_MS = 24 * 3600_000;
export const MAX_HANDLES_PER_INVITE = 5;
export const MAX_PENDING_INVITES = 20;

/** An X handle without the @, lowercased; null if it can't be one (1-15 letters, digits, _). */
export function normalizeHandle(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const h = raw.trim().replace(/^@/, "").toLowerCase();
  return /^[a-z0-9_]{1,15}$/.test(h) ? h : null;
}

/** The owner key a Nota proves its handle claim with: 32-128 url-safe characters. */
export function validOwnerKey(raw: unknown): string | null {
  return typeof raw === "string" && /^[A-Za-z0-9_-]{32,128}$/.test(raw) ? raw : null;
}

/** Invites sent in the last hour, and whether `n` more fit under the per-room limit. */
export function inviteBudget(sent: number[], now: number, n: number): { recent: number[]; ok: boolean } {
  const recent = sent.filter((t) => now - t < 3600_000);
  return { recent, ok: recent.length + n <= INVITES_PER_ROOM_HOUR };
}

// fromHandle: the inviter's own X handle, only when their Nota proved it holds that handle (owner key).
export interface Invite { id: string; room: string; from: string; fromHandle?: string; length: number | null; at: number; exp: number }

/** Drop expired invites, replace any older invite to the same room, keep the newest few. */
export function addInvite(list: Invite[], inv: Invite, now: number): Invite[] {
  const kept = list.filter((x) => x.exp > now && x.room !== inv.room);
  return [...kept, inv].slice(-MAX_PENDING_INVITES);
}

/** What one webhook attempt came back with: an HTTP status, an abort after WEBHOOK_TIMEOUT_MS, or a network error. */
export type HookStatus = number | "timeout" | "error";
export interface HookOutcome { ok: boolean; status: HookStatus }

/** HTTP 2xx: the only webhook response that counts as delivered. */
export function webhookOk(status: number): boolean {
  return status >= 200 && status < 300;
}

/** Re-claim with no webhook URL keeps the hook already stored for this handle. */
export function nextHandleHook<T>(existing: T | null | undefined, incoming: T | null): T | null {
  return incoming ?? existing ?? null;
}

export type InviteDelivery = "sent" | "queued" | "not_set_up" | "busy";

/**
 * How a wake went, for the inviter and for pings. "rejected": the hook answered 4xx (dead routine or wrong key,
 * it will not work until the owner re-registers). "failed": 5xx or a network error. "no_answer": not answered yet
 * (still running) or aborted after WEBHOOK_TIMEOUT_MS. "no_hook": nothing registered.
 */
export type WakeResult = "ok" | "rejected" | "failed" | "no_answer" | "no_hook";

export function wakeResult(status: HookStatus | "pending" | null): WakeResult {
  if (status === null) return "no_hook";
  if (typeof status === "number") {
    if (webhookOk(status)) return "ok";
    return status >= 400 && status < 500 ? "rejected" : "failed";
  }
  if (status === "error") return "failed";
  return "no_answer";
}

/** Ping verdict for setup: true only on 2xx, false when the hook is missing, rejected or broken, null while unknown. */
export function pingVerdict(result: WakeResult | "pending" | "not_checked"): boolean | null {
  if (result === "ok") return true;
  if (result === "rejected" || result === "failed" || result === "no_hook") return false;
  return null;
}

// ---------- self-repair flag and cautious handle release ----------

/** A run of rejected wakes or pings on one hook (handle record or room player). Cleared by any 2xx. */
export interface Broken {
  since: number; at: number; count: number; http: number;
  /** The part of the run that counts toward releasing a handle (RELEASE_STATUSES only). */
  relSince: number | null; relAt: number | null; relCount: number;
}

/** Only these refusals count toward an automatic handle release. Timeouts, 5xx, 408 and 429 never do. */
export const RELEASE_STATUSES: readonly number[] = [401, 403, 404, 410];
/** Release a handle after at least this many counted refusals... */
export const RELEASE_MIN_REJECTIONS = 3;
/** ...spread over at least this long (first to last counted refusal), with no 2xx and no owner-key call since the first. */
export const RELEASE_MIN_SPAN_MS = 7 * 24 * 3600_000;
/** lastOwnerCall is rewritten at most this often (it only has to be precise against a 7-day window). */
export const OWNER_CALL_WRITE_MS = 3600_000;

/** A refusal that sets the alerts_broken flag: 4xx except 408 (timeout) and 429 (rate limit). */
export function isRefusal(status: HookStatus): boolean {
  return typeof status === "number" && status >= 400 && status < 500 && status !== 408 && status !== 429;
}

/**
 * The next flag after one wake or ping. Returns null to clear it (2xx), the updated run for a refusal, and
 * undefined for "no change" (timeouts, network errors, 5xx, 408, 429).
 */
export function nextBroken(prev: Broken | null | undefined, status: HookStatus, now: number): Broken | null | undefined {
  if (typeof status === "number" && webhookOk(status)) return prev ? null : undefined;
  if (!isRefusal(status)) return undefined;
  const http = status as number;
  const b: Broken = prev
    ? { ...prev, at: now, count: prev.count + 1, http }
    : { since: now, at: now, count: 1, http, relSince: null, relAt: null, relCount: 0 };
  if (RELEASE_STATUSES.includes(http)) {
    b.relSince = b.relSince ?? now;
    b.relAt = now;
    b.relCount += 1;
  }
  return b;
}

/** Release only after RELEASE_MIN_REJECTIONS counted refusals over RELEASE_MIN_SPAN_MS with no owner-key call since the first. */
export function shouldRelease(b: Broken | null | undefined, lastOwnerCall: number | null | undefined): boolean {
  if (!b || b.relSince === null || b.relAt === null) return false;
  if (b.relCount < RELEASE_MIN_REJECTIONS) return false;
  if (b.relAt - b.relSince < RELEASE_MIN_SPAN_MS) return false;
  return !((lastOwnerCall ?? 0) >= b.relSince);
}

/** Should this authenticated owner-key call rewrite lastOwnerCall? */
export function ownerCallNeedsWrite(last: number | null | undefined, b: Broken | null | undefined, now: number): boolean {
  if (last == null) return true;
  if (b && b.relSince !== null && last < b.relSince) return true; // first call since the run began: always record
  return now - last >= OWNER_CALL_WRITE_MS;
}

/** What a Nota sees about its own flag (no URL, no key). */
export function brokenView(b: Broken | null | undefined): Record<string, unknown> | undefined {
  return b ? { since: b.since, at: b.at, count: b.count, http: b.http } : undefined;
}

/** How long the ping caller waits for the answer before getting "pending" (the fetch keeps going). */
export const PING_WAIT_MS = 4_000;
/** Fresh pings allowed per hook record per rolling hour; past that the last result is returned. */
export const PINGS_PER_HOUR = 6;
/** A stored ping result is reused (no new wake) for this long: 30 min after a 2xx, 2 min after anything else. */
export const PING_REUSE_OK_MS = 30 * 60_000;
export const PING_REUSE_BAD_MS = 2 * 60_000;

export interface PingRec { hook: string; at: number; result: WakeResult | "pending"; http: number | null; recent: number[] }

/** Can a stored ping for this hook be reused instead of waking the routine again? */
export function pingReusable(prev: PingRec | null | undefined, hookHash: string, now: number): boolean {
  if (!prev || prev.hook !== hookHash) return false;
  const age = now - prev.at;
  if (prev.result === "pending") return age < WEBHOOK_TIMEOUT_MS + 15_000; // still in flight
  return age < (prev.result === "ok" ? PING_REUSE_OK_MS : PING_REUSE_BAD_MS);
}

/** "sent" only after a 2xx wake; "queued" when the invite is stored but the wake failed or there is no hook. */
export function inviteResultStatus(opts: { registered: boolean; stored: boolean; delivered: boolean }): InviteDelivery {
  if (!opts.registered) return "not_set_up";
  if (opts.stored && opts.delivered) return "sent";
  if (opts.stored) return "queued";
  return "busy";
}

/** How long the inviter waits for a 2xx before the reply says "queued". The fetch itself is not aborted. */
export const INVITE_WEBHOOK_WAIT_MS = 5_000;
/** How long an invite reply waits for the wake's answer before saying "queued" (was INVITE_WEBHOOK_WAIT_MS, 5 s).
 * The fetch itself keeps going up to WEBHOOK_TIMEOUT_MS either way; a slow wake just reports "queued"/no_answer
 * and invite retries / the stored invite still deliver it. */
export const INVITE_REPLY_WAIT_MS = 2_500;
/** Don't abort a turn-alert or invite fetch sooner than this. Aborting cancels a still-running routine. */
export const WEBHOOK_TIMEOUT_MS = 120_000;

/** Log line for a webhook attempt. Never includes a URL, key, or IP. */
export function webhookLogLine(opts: {
  type?: unknown;
  room?: unknown;
  status: number | "timeout" | "error";
  durationMs: number;
  ok: boolean;
}): string {
  const token = (v: unknown, max: number) => {
    const first = String(v ?? "").trim().split(/[^A-Za-z0-9_]/)[0] ?? "";
    if (!first || /^(https?|ftp|javascript)$/i.test(first)) return "unknown";
    return first.slice(0, max);
  };
  const type = token(opts.type, 40);
  const room = token(opts.room, 8);
  const ms = Number.isFinite(opts.durationMs) ? Math.max(0, Math.round(opts.durationMs)) : 0;
  return `nota webhook type=${type} room=${room} status=${opts.status} durationMs=${ms} ok=${opts.ok}`;
}

/** Wait for `p` to settle, or `waitMs` to elapse — without cancelling `p`. */
export async function firstSettledOrWait<T>(
  p: Promise<T>,
  waitMs: number,
): Promise<{ timedOut: false; value: T } | { timedOut: true }> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      p.then((value) => ({ timedOut: false as const, value })),
      new Promise<{ timedOut: true }>((resolve) => {
        timer = setTimeout(() => resolve({ timedOut: true }), waitMs);
      }),
    ]);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
  }
}

/** The bits of a room that remember a player by display name. */
export interface NameBearing {
  game: { rows: { player: string }[] } | null;
  scores: Record<string, { points: number; wins: number }>;
  last: { winner: string | null } | null;
}

/** A player was renamed: carry their rows, score and last win over to the new name (scores add up if the new name already has some). */
export function migrateName(r: NameBearing, from: string, to: string): void {
  if (from === to) return;
  for (const row of r.game?.rows ?? []) if (row.player === from) row.player = to;
  const s = r.scores[from];
  if (s) {
    const into = (r.scores[to] ??= { points: 0, wins: 0 });
    into.points += s.points;
    into.wins += s.wins;
    delete r.scores[from];
  }
  if (r.last?.winner === from) r.last.winner = to;
}

/** Automatic invite retry schedule: if the recipient's Nota hasn't reported the invite as shown within ~1 min,
 * resend the same invite to its turn-alert routine with increasing gaps (1m, +2m, +5m = 3 retries). */
export const INVITE_RETRY_DELAYS_MS = [60_000, 120_000, 300_000] as const;

export interface InviteRetry { attempts: number; nextAt: number }

/** Keep only retry entries for still-valid (unexpired, undismissed) invites. */
export function pruneInviteRetries(
  retries: Record<string, InviteRetry> | undefined,
  invites: Invite[],
  now: number,
): Record<string, InviteRetry> {
  if (!retries) return {};
  const valid = new Set(invites.filter((x) => x.exp > now).map((x) => x.id));
  const out: Record<string, InviteRetry> = {};
  for (const [id, r] of Object.entries(retries)) {
    if (valid.has(id)) out[id] = r;
  }
  return out;
}

/** Schedule the first automatic retry for a newly stored invite. */
export function scheduleInviteRetry(
  retries: Record<string, InviteRetry> | undefined,
  invites: Invite[],
  inv: Invite,
  now: number,
): Record<string, InviteRetry> {
  const next = pruneInviteRetries(retries, invites, now);
  next[inv.id] = { attempts: 0, nextAt: now + INVITE_RETRY_DELAYS_MS[0] };
  return next;
}

/** Earliest pending retry timestamp, or null if none. */
export function nextInviteRetryAt(retries: Record<string, InviteRetry> | undefined): number | null {
  if (!retries) return null;
  let earliest: number | null = null;
  for (const r of Object.values(retries)) {
    if (earliest === null || r.nextAt < earliest) earliest = r.nextAt;
  }
  return earliest;
}

/** Advance any due invite retries: returns the invites to resend (with 1-based attempt number) and the updated map. */
export function popDueInviteRetries(
  retries: Record<string, InviteRetry> | undefined,
  invites: Invite[],
  now: number,
): { due: { invite: Invite; attempt: number }[]; next: Record<string, InviteRetry> } {
  const valid = invites.filter((x) => x.exp > now);
  const byId = new Map(valid.map((x) => [x.id, x]));
  const next: Record<string, InviteRetry> = {};
  const due: { invite: Invite; attempt: number }[] = [];
  for (const [id, r] of Object.entries(retries ?? {})) {
    const inv = byId.get(id);
    if (!inv) continue;
    if (r.nextAt <= now) {
      const attempt = r.attempts + 1;
      due.push({ invite: inv, attempt });
      if (attempt < INVITE_RETRY_DELAYS_MS.length) {
        next[id] = { attempts: attempt, nextAt: now + INVITE_RETRY_DELAYS_MS[attempt] };
      }
    } else {
      next[id] = r;
    }
  }
  return { due, next };
}

/** Automatic one-shot retry delay for failed game_started / your_turn webhooks (~25 s). */
export const HOOK_RETRY_DELAY_MS = 25_000;
export const RETRYABLE_HOOK_TYPES: ReadonlySet<string> = new Set(["game_started", "your_turn"]);

/** Strictly anonymous server-side friction and health counters (no PII, room codes, handles, or chat text). */
export const STAT_KEYS = [
  "games_started",
  "games_won",
  "games_canceled",
  "rooms_abandoned_lobby",
  "turn_timeouts",
  "webhook_ok",
  "webhook_failed",
  "webhook_retried_ok",
  "webhook_retried_failed",
] as const;

export type StatKey = typeof STAT_KEYS[number];
export type StatCounts = Record<StatKey, number>;

export interface StatsStore {
  all_time: StatCounts;
  days: Record<string, StatCounts>;
}

export function emptyStats(): StatCounts {
  return {
    games_started: 0,
    games_won: 0,
    games_canceled: 0,
    rooms_abandoned_lobby: 0,
    turn_timeouts: 0,
    webhook_ok: 0,
    webhook_failed: 0,
    webhook_retried_ok: 0,
    webhook_retried_failed: 0,
  };
}

export function utcDayKey(nowMs: number): string {
  return new Date(nowMs).toISOString().slice(0, 10);
}

export function applyStatIncrements(store: StatsStore | null | undefined, increments: Partial<StatCounts>, nowMs: number): StatsStore {
  const allTime: StatCounts = { ...emptyStats(), ...(store?.all_time ?? {}) };
  const days: Record<string, StatCounts> = {};
  const cutoff = utcDayKey(nowMs - 30 * 24 * 3600_000);
  for (const [d, counts] of Object.entries(store?.days ?? {})) {
    if (d >= cutoff) days[d] = { ...emptyStats(), ...counts };
  }
  const day = utcDayKey(nowMs);
  const dayCounts = (days[day] ??= emptyStats());
  for (const k of STAT_KEYS) {
    const n = increments[k];
    if (typeof n === "number" && Number.isFinite(n) && n > 0) {
      const add = Math.floor(n);
      allTime[k] += add;
      dayCounts[k] += add;
    }
  }
  return { all_time: allTime, days };
}

export function summarizeStats(store: StatsStore | null | undefined, nowMs: number): {
  ok: true;
  today_utc: string;
  today: StatCounts;
  last_7_days: StatCounts;
  days: Record<string, StatCounts>;
  all_time: StatCounts;
} {
  const allTime: StatCounts = { ...emptyStats(), ...(store?.all_time ?? {}) };
  const todayKey = utcDayKey(nowMs);
  const last7: StatCounts = emptyStats();
  const daysOut: Record<string, StatCounts> = {};
  for (let i = 6; i >= 0; i--) {
    const d = utcDayKey(nowMs - i * 24 * 3600_000);
    const c: StatCounts = { ...emptyStats(), ...(store?.days?.[d] ?? {}) };
    daysOut[d] = c;
    for (const k of STAT_KEYS) last7[k] += c[k];
  }
  const today: StatCounts = { ...emptyStats(), ...(store?.days?.[todayKey] ?? {}) };
  return { ok: true, today_utc: todayKey, today, last_7_days: last7, days: daysOut, all_time: allTime };
}
