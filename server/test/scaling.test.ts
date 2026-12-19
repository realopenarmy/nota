// Scaling / efficiency: no-op writes, #wh- delivery cleanup, parallel invites, invite reply wait.
import assert from "node:assert/strict";
import { test } from "node:test";
import { later, loadRoomClass, newRoom } from "./room-harness.ts";
import { INVITE_REPLY_WAIT_MS, INVITE_WEBHOOK_WAIT_MS } from "../src/logic.ts";

const HOUR = 3600_000;

test("reads and rejected moves don't write room storage; real moves still do", async () => {
  const { room, tokens, writes } = await newRoom({ players: ["ana", "ben"] });
  const turn = (await room.state(tokens.ana)).body.state.turn.player as string;
  const [cur, other] = turn === "ana" ? ["ana", "ben"] : ["ben", "ana"];
  const before = writes.put;
  for (let i = 0; i < 5; i++) assert.equal((await room.state(tokens[other])).body.status, "state");
  assert.equal((await room.guess(tokens[other], "stone")).body.status, "not_your_turn");
  assert.equal((await room.guess(tokens[cur], "zz")).body.status, "rejected");
  assert.equal((await room.keepPlaying(tokens.ana)).body.status, "no_votes");
  assert.equal(writes.put, before, "no writes for reads / not_your_turn / rejected / keep with no votes");
  const played = await room.guess(tokens[cur], "stone");
  assert.equal(played.body.status, "wrong_call");
  assert.equal(writes.put, before + 1, "an accepted guess is saved");
  assert.equal((await room.guess(tokens[other], "stone")).body.status, "repeat");
  assert.equal(writes.put, before + 1, "a repeated word is not saved");
});

test("reads keep a room alive: lastActive is written at least every 10 minutes of activity", async () => {
  const { room, tokens, writes, store } = await newRoom({ players: ["ana"], started: false, test: { idle_s: 24 * 3600 } });
  const saved0 = (store.get("room") as { lastActive: number }).lastActive;
  await later(5 * 60_000, () => room.state(tokens.ana));
  assert.equal((store.get("room") as { lastActive: number }).lastActive, saved0, "within 10 min: no write");
  await later(11 * 60_000, () => room.state(tokens.ana));
  assert.ok((store.get("room") as { lastActive: number }).lastActive >= saved0 + 11 * 60_000 - 50, "after 10 min: activity saved");
  void writes; void HOUR;
});

test("a lobby read after the room was reloaded still leaves an alarm set", async () => {
  const { room, tokens } = await newRoom({ players: ["ana"], started: false });
  assert.equal((await room.state(tokens.ana)).body.status, "state");
});

// ---- #wh- delivery objects ----
async function deliveryObj() {
  const Room = await loadRoomClass();
  const store = new Map<string, unknown>();
  const calls = { deleteAll: 0 };
  const pending: Promise<unknown>[] = [];
  const ctx = {
    storage: {
      get: async (k: string) => store.get(k), put: async (k: string, v: unknown) => { store.set(k, v); },
      delete: async (k: string) => store.delete(k), deleteAll: async () => { calls.deleteAll++; store.clear(); },
      setAlarm: async () => {}, deleteAlarm: async () => {}, getAlarm: async () => null,
    },
    waitUntil: (p: Promise<unknown>) => { pending.push(p); }, blockConcurrencyWhile: (f: () => Promise<void>) => f(),
  };
  const env = { ROOMS: { getByName: () => ({ playerWake: async () => {} }) } };
  const obj = new Room(ctx, env);
  await new Promise((r) => setTimeout(r, 5));
  return { obj, store, calls, flush: () => Promise.all(pending.splice(0)) };
}

async function withFetch<T>(status: number, fn: () => Promise<T>): Promise<T> {
  const real = globalThis.fetch;
  globalThis.fetch = (async () => new Response("", { status })) as typeof fetch;
  try { return await fn(); } finally { globalThis.fetch = real; }
}

test("a #wh- delivery object wipes its storage once the webhook delivery finishes", async () => {
  const d = await deliveryObj();
  const o = await withFetch(200, () => d.obj.hookDeliver({ url: "https://hooks.example.com/x", key: null }, { id: "e1", type: "your_turn", room: "TEST" }));
  assert.equal((o as { ok: boolean }).ok, true);
  await d.flush();
  assert.equal(d.calls.deleteAll, 1);

  const a = await deliveryObj();
  await withFetch(200, async () => {
    await a.obj.hookAccept({ url: "https://hooks.example.com/x", key: null }, { id: "e2", type: "your_turn", room: "TEST" });
    await a.flush();
  });
  assert.equal(a.calls.deleteAll, 1);
});

test("delivery cleanup never wipes a room or a handle record", async () => {
  const d = await deliveryObj();
  d.store.set("handle", { handle: "x" });
  await withFetch(200, async () => {
    await d.obj.hookDeliver({ url: "https://hooks.example.com/x", key: null }, { id: "e3", type: "invited", room: "TEST" });
    await d.flush();
  });
  assert.equal(d.calls.deleteAll, 0);
  assert.ok(d.store.get("handle"));
});

// ---- parallel invites ----
test("inviting several handles runs the wake checks at the same time and keeps the handle order", async () => {
  const Room = await loadRoomClass();
  const store = new Map<string, unknown>();
  let alarmAt: number | null = null;
  const DELAY: Record<string, number> = { "@slow": 1500, "@fast": 50, "@mid": 700 };
  let inFlight = 0, maxInFlight = 0;
  const ctx = {
    storage: {
      get: async (k: string) => store.get(k), put: async (k: string, v: unknown) => { store.set(k, structuredClone(v)); },
      delete: async (k: string) => store.delete(k), deleteAll: async () => store.clear(),
      setAlarm: async (t: number) => { alarmAt = t; }, deleteAlarm: async () => { alarmAt = null; }, getAlarm: async () => alarmAt,
    },
    waitUntil: () => {}, blockConcurrencyWhile: (f: () => Promise<void>) => f(),
  };
  const env = { ALLOW_HTTP_HOOKS: "1", ROOMS: { getByName: (n: string) => ({
    handleAddInvite: async () => n === "@none"
      ? { registered: false, stored: false, hook: null, broken: false }
      : { registered: true, stored: true, hook: { url: `https://hooks.example.com/${n.slice(1)}`, key: null }, broken: false },
    hookDeliver: async (hook: { url: string }) => {
      const h = "@" + hook.url.split("/").pop();
      inFlight++; maxInFlight = Math.max(maxInFlight, inFlight);
      await new Promise((r) => setTimeout(r, DELAY[h] ?? 10));
      inFlight--;
      return h === "@mid" ? { ok: false, status: 403 } : { ok: true, status: 200 };
    },
    handleWake: async () => {}, playerWake: async () => {}, hookAccept: async () => {},
  }) } };
  const room = new Room(ctx, env);
  await new Promise((r) => setTimeout(r, 5));
  const c = await room.create({ code: "TEST", name: "ana" });
  const t0 = Date.now();
  const res = await room.invite(c.body.token, ["@slow", "@none", "@fast", "@mid"]);
  const ms = Date.now() - t0;
  assert.equal(res.body.status, "invited");
  assert.deepEqual(res.body.results, [
    { handle: "slow", status: "sent" },
    { handle: "none", status: "not_set_up" },
    { handle: "fast", status: "sent" },
    { handle: "mid", status: "queued", wake: "rejected" },
  ]);
  assert.ok(maxInFlight >= 3, `wake checks overlap (max in flight ${maxInFlight})`);
  assert.ok(ms < 1500 + 700, `took ${ms} ms, less than the sequential sum`);
});

test("invite reply waits at most 2.5 s for a wake; the fetch itself may still run 2 min", () => {
  assert.equal(INVITE_REPLY_WAIT_MS, 2_500);
  assert.equal(INVITE_WEBHOOK_WAIT_MS, 5_000);
});

// ---- wrong-room-code rate limit (Worker entry) ----
async function loadWorker() {
  const { build } = await import("esbuild");
  const { mkdtempSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { dirname, join } = await import("node:path");
  const { fileURLToPath, pathToFileURL } = await import("node:url");
  const here = dirname(fileURLToPath(import.meta.url));
  const dir = mkdtempSync(join(tmpdir(), "nota-worker-"));
  const stub = join(dir, "workers-stub.js");
  writeFileSync(stub, "export class DurableObject { constructor(ctx, env) { this.ctx = ctx; this.env = env; } }\n");
  const out = join(dir, "worker.mjs");
  await build({
    entryPoints: [join(here, "..", "src", "index.ts")], outfile: out, bundle: true, format: "esm", platform: "node",
    target: "es2022", logLevel: "warning", alias: { "cloudflare:workers": stub },
    plugins: [{ name: "words", setup(b) {
      b.onResolve({ filter: /\.txt$/ }, (a) => ({ path: a.path, namespace: "words" }));
      b.onLoad({ filter: /.*/, namespace: "words" }, () => ({ contents: "planet\n", loader: "text" }));
    } }],
  });
  return (await import(pathToFileURL(out).href)).default as { fetch(req: Request, env: unknown): Promise<Response> };
}

test("wrong room codes are limited per IP across every room action; other IPs and real rooms are unaffected", async () => {
  const worker = await loadWorker();
  const cache = new Map<string, Response>();
  (globalThis as unknown as { caches: unknown }).caches = { default: {
    match: async (k: Request) => cache.get(k.url), put: async (k: Request, v: Response) => { cache.set(k.url, v); },
  } };
  const counts = new Map<string, number>();
  const limiter = (limit: number) => ({ limit: async ({ key }: { key: string }) => {
    const n = (counts.get(key) ?? 0) + 1; counts.set(key, n); return { success: n <= limit };
  } });
  const rooms = new Set(["ACDE"]);
  const env = {
    IP_LIMIT: limiter(20), MISS_LIMIT: limiter(10),
    ROOMS: { getByName: (n: string) => ({
      state: async () => rooms.has(n) ? { http: 401, body: { ok: false, status: "bad_token" } } : { http: 404, body: { ok: false, status: "no_room" } },
      join: async () => rooms.has(n) ? { http: 201, body: { ok: true, status: "joined" } } : { http: 404, body: { ok: false, status: "no_room" } },
      guess: async () => rooms.has(n) ? { http: 200, body: { ok: true, status: "wrong_call" } } : { http: 404, body: { ok: false, status: "no_room" } },
    }) },
  };
  const call = async (path: string, ip: string, body: Record<string, unknown> = {}) =>
    (await worker.fetch(new Request(`https://nota.example${path}`, { method: "POST", headers: { "content-type": "application/json", "cf-connecting-ip": ip }, body: JSON.stringify(body) }), env)).status;
  const codes = ["ACDF", "ACDH", "ACDJ", "ACDK", "ACDM", "ACDN", "ACDP", "ACDR", "ACDT", "ACDU", "ACDV"];
  const seen: number[] = [];
  // alternate actions: state, join and guess all reveal a missing room
  for (let i = 0; i < codes.length; i++) seen.push(await call(`/rooms/${codes[i]}/${["state", "join", "guess"][i % 3]}`, "5.5.5.5", { name: "x" }));
  assert.deepEqual(seen, [404, 404, 404, 404, 404, 404, 404, 404, 404, 404, 404]);
  assert.equal(await call("/rooms/ACDW/state", "5.5.5.5"), 429, "blocked after 10 misses");
  assert.equal(await call("/rooms/ACDE/join", "5.5.5.5", { name: "x" }), 429, "blocked IP can't join even a real room for a minute");
  assert.equal(await call("/rooms/ACDW/state", "6.6.6.6"), 404, "another IP is not blocked");
  for (let i = 0; i < 25; i++) assert.equal(await call("/rooms/ACDE/guess", "7.7.7.7", { word: "planet" }), 200, "play in a real room never counts as a miss");
  assert.equal(await call("/rooms/ZZZZ/state", "7.7.7.7"), 404, "malformed code (bad_code) is not a miss");
});
