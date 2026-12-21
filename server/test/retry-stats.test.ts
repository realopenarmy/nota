import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { build } from "esbuild";
import {
  HOOK_RETRY_DELAY_MS,
  STAT_KEYS,
  applyStatIncrements,
  emptyStats,
  summarizeStats,
} from "../src/logic.ts";
import { later, loadRoomClass } from "./room-harness.ts";

const here = dirname(fileURLToPath(import.meta.url));

async function loadWorker() {
  const dir = mkdtempSync(join(tmpdir(), "nota-worker-"));
  const stub = join(dir, "workers-stub.js");
  writeFileSync(stub, "export class DurableObject { constructor(ctx, env) { this.ctx = ctx; this.env = env; } }\n");
  const out = join(dir, "worker.mjs");
  await build({
    entryPoints: [join(here, "..", "src", "index.ts")],
    outfile: out,
    bundle: true,
    format: "esm",
    platform: "node",
    target: "es2022",
    logLevel: "warning",
    alias: { "cloudflare:workers": stub },
    plugins: [{
      name: "words",
      setup(b) {
        b.onResolve({ filter: /(words_(valid|secret)|family_blocklist)\.txt$/ }, (a) => ({ path: a.path, namespace: "words" }));
        b.onLoad({ filter: /.*/, namespace: "words" }, () => ({ contents: "planet\nstone\ntable\n", loader: "text" }));
      },
    }],
  });
  return (await import(pathToFileURL(out).href)).default;
}

/** Multi-object harness where rooms, #wh-* delivery stubs, and #stats all run real Room instances. */
async function createCluster() {
  const Room = await loadRoomClass();
  const objs = new Map<string, {
    inst: Record<string, (...a: unknown[]) => Promise<unknown>>;
    store: Map<string, unknown>;
    getAlarm: () => number | null;
  }>();
  const pending: Promise<unknown>[] = [];

  const env = {
    ROOMS: {
      getByName(name: string) {
        let entry = objs.get(name);
        if (!entry) {
          const store = new Map<string, unknown>();
          let alarmAt: number | null = null;
          const ctx = {
            storage: {
              get: async (k: string) => store.get(k),
              put: async (k: string, v: unknown) => { store.set(k, structuredClone(v)); },
              delete: async (k: string) => store.delete(k),
              deleteAll: async () => { store.clear(); alarmAt = null; },
              setAlarm: async (t: number) => { alarmAt = t; },
              deleteAlarm: async () => { alarmAt = null; },
              getAlarm: async () => alarmAt,
            },
            waitUntil: (p: Promise<unknown>) => { pending.push(p.catch(() => undefined)); },
            blockConcurrencyWhile: (f: () => Promise<void>) => f(),
          };
          const inst = new Room(ctx, env);
          entry = { inst, store, getAlarm: () => alarmAt };
          objs.set(name, entry);
        }
        return entry.inst;
      },
    },
  };

  async function drain() {
    for (let i = 0; i < 6; i++) {
      if (!pending.length) break;
      const batch = pending.splice(0, pending.length);
      await Promise.all(batch);
    }
  }

  return { env, objs, drain };
}

test("applyStatIncrements and summarizeStats track daily, 7-day, and all-time anonymous counters", () => {
  const day1 = Date.UTC(2026, 11, 14, 12, 0, 0);
  const day7 = Date.UTC(2026, 11, 20, 18, 0, 0);
  const oldDay = Date.UTC(2026, 10, 1, 12, 0, 0); // > 30 days before day7

  let s = applyStatIncrements(null, { games_started: 3, webhook_ok: 5 }, oldDay);
  s = applyStatIncrements(s, { games_started: 2, games_won: 1, turn_timeouts: 1 }, day1);
  s = applyStatIncrements(s, { games_started: 4, games_canceled: 1, webhook_failed: 2, webhook_retried_ok: 1 }, day7);

  assert.equal(s.days["2026-11-01"], undefined, "days older than 30 days are pruned");
  const summary = summarizeStats(s, day7);
  assert.equal(summary.today_utc, "2026-12-20");
  assert.equal(summary.today.games_started, 4);
  assert.equal(summary.today.games_canceled, 1);
  assert.equal(summary.today.webhook_failed, 2);
  assert.equal(summary.today.webhook_retried_ok, 1);
  assert.equal(summary.last_7_days.games_started, 6);
  assert.equal(summary.last_7_days.games_won, 1);
  assert.equal(summary.last_7_days.turn_timeouts, 1);
  assert.equal(summary.all_time.games_started, 9);
  assert.equal(summary.all_time.webhook_ok, 5);
  assert.deepEqual(Object.keys(summary.all_time).sort(), [...STAT_KEYS].sort());
});

test("failed game_started and your_turn webhooks retry once after ~25 s with the same idempotency key", async () => {
  const { env, objs, drain } = await createCluster();
  const realFetch = globalThis.fetch;
  const calls: { url: string; type: string; idempotencyKey: string | null }[] = [];
  let failBenOnce = true;

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const body = JSON.parse(String(init?.body ?? "{}"));
    const headers = (init?.headers ?? {}) as Record<string, string>;
    const ev = body.nota_event ?? {};
    calls.push({ url, type: String(ev.type), idempotencyKey: headers["idempotency-key"] ?? null });
    if (url.endsWith("/ben") && failBenOnce) {
      failBenOnce = false;
      return new Response("upstream error", { status: 502 });
    }
    return new Response("ok", { status: 200 });
  }) as typeof fetch;

  try {
    const room = env.ROOMS.getByName("RTRY");
    const key = "abcdefghijklmnop";
    const c = (await room.create({
      code: "RTRY", name: "ana", hook: "https://hooks.example.com/ana", key,
      length: 6, test: { secrets: ["PLANET"] },
    })) as { body: { token: string } };
    await room.join("ben", "https://hooks.example.com/ben", key);
    await drain();

    calls.length = 0;
    await room.start(c.body.token);
    await drain();

    // game_started to ben failed with 502 -> scheduled one retry ~25 s later
    assert.equal(calls.length, 1);
    assert.equal(calls[0].type, "game_started");
    const origKey = calls[0].idempotencyKey;
    assert.ok(origKey);

    const roomEntry = objs.get("RTRY")!;
    const alarmAt = roomEntry.getAlarm();
    assert.ok(alarmAt !== null && alarmAt <= Date.now() + HOOK_RETRY_DELAY_MS + 2000);

    // Advance 25 s and fire alarm -> retry succeeds with the exact same idempotency-key
    await later(HOOK_RETRY_DELAY_MS + 100, async () => {
      await room.alarm();
      await drain();
    });

    assert.equal(calls.length, 2);
    assert.equal(calls[1].type, "game_started");
    assert.equal(calls[1].idempotencyKey, origKey, "retry preserves original idempotency-key");

    // Check anonymous stats recorded initial failure + retried success
    const stats = (await env.ROOMS.getByName("#stats").statsRead()) as { all_time: ReturnType<typeof emptyStats> };
    assert.equal(stats.all_time.games_started, 1);
    assert.equal(stats.all_time.webhook_failed, 1);
    assert.equal(stats.all_time.webhook_retried_ok, 1);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("2xx game_started/your_turn webhooks never schedule retries, and failed retries do not loop", async () => {
  const { env, objs, drain } = await createCluster();
  const realFetch = globalThis.fetch;
  const calls: { url: string; type: string }[] = [];
  let mode: "ok" | "always_fail" = "ok";

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const body = JSON.parse(String(init?.body ?? "{}"));
    calls.push({ url, type: String(body.nota_event?.type ?? "") });
    if (mode === "always_fail") throw new Error("network down");
    return new Response("ok", { status: 200 });
  }) as typeof fetch;

  try {
    const room = env.ROOMS.getByName("ONCE");
    const key = "abcdefghijklmnop";
    const c = (await room.create({
      code: "ONCE", name: "ana", hook: "https://hooks.example.com/ana", key,
      length: 6, test: { secrets: ["PLANET"] },
    })) as { body: { token: string } };
    const j = (await room.join("ben", "https://hooks.example.com/ben", key)) as { body: { token: string } };
    await drain();

    calls.length = 0;
    await room.start(c.body.token);
    await drain();
    assert.equal(calls.length, 1);
    assert.equal((objs.get("ONCE")!.store.get("room") as { hookRetries?: unknown[] }).hookRetries, undefined);

    // Now force network failure on your_turn when ana guesses
    mode = "always_fail";
    calls.length = 0;
    await room.guess(c.body.token, "stone");
    await drain();
    assert.equal(calls.length, 1);
    assert.equal(calls[0].type, "your_turn");
    assert.equal((objs.get("ONCE")!.store.get("room") as { hookRetries?: unknown[] }).hookRetries?.length, 1);

    // Fire alarm at +25 s: retry runs once, fails again, and does NOT schedule a second retry
    await later(HOOK_RETRY_DELAY_MS + 100, async () => {
      await room.alarm();
      await drain();
    });
    assert.equal(calls.length, 2);
    assert.equal((objs.get("ONCE")!.store.get("room") as { hookRetries?: unknown[] }).hookRetries, undefined);

    const stats = (await env.ROOMS.getByName("#stats").statsRead()) as { all_time: ReturnType<typeof emptyStats> };
    assert.equal(stats.all_time.webhook_retried_failed, 1);
    // ben winning counts games_won
    mode = "ok";
    await room.guess(j.body.token, "planet");
    await drain();
    const stats2 = (await env.ROOMS.getByName("#stats").statsRead()) as { all_time: ReturnType<typeof emptyStats> };
    assert.equal(stats2.all_time.games_won, 1);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("anonymous stats track abandoned lobbies, cancel votes, and turn timeouts", async () => {
  const { env, drain } = await createCluster();
  const key = "abcdefghijklmnop";

  // 1. Abandoned lobby (closed before any round started)
  const r1 = env.ROOMS.getByName("LOB1");
  const c1 = (await r1.create({ code: "LOB1", name: "ana", hook: null, key, length: 6 })) as { body: { token: string } };
  await r1.vote(c1.body.token); // host closes lobby -> rooms_abandoned_lobby +1
  await drain();

  // 2. Round canceled by vote + turn timeout
  const r2 = env.ROOMS.getByName("CAN1");
  const c2 = (await r2.create({
    code: "CAN1", name: "ana", hook: null, key, length: 6, test: { secrets: ["PLANET"], turn_s: 1 },
  })) as { body: { token: string } };
  const j2 = (await r2.join("ben", null, key)) as { body: { token: string } };
  await r2.start(c2.body.token);
  await later(20_000, async () => {
    await r2.alarm(); // turn timeout -> turn_timeouts +1
    await drain();
  });
  await r2.vote(c2.body.token);
  await r2.vote(j2.body.token); // cancel passes -> games_canceled +1
  await drain();

  const stats = (await env.ROOMS.getByName("#stats").statsRead()) as { all_time: ReturnType<typeof emptyStats> };
  assert.equal(stats.all_time.rooms_abandoned_lobby, 1);
  assert.equal(stats.all_time.games_started, 1);
  assert.equal(stats.all_time.turn_timeouts, 1);
  assert.equal(stats.all_time.games_canceled, 1);
});

test("GET /admin/stats enforces ADMIN_KEY and returns anonymous counters only", async () => {
  const worker = await loadWorker();
  const { env, drain } = await createCluster();
  await env.ROOMS.getByName("#stats").statsBump({ games_started: 7, games_won: 3, webhook_ok: 10 });
  await drain();

  const noKeyEnv = { ...env };
  const rNoKey = await worker.fetch(new Request("https://nota.test/admin/stats"), noKeyEnv);
  assert.equal(rNoKey.status, 401);

  const authEnv = { ...env, ADMIN_KEY: "super-secret-admin-key" };
  const rBad = await worker.fetch(new Request("https://nota.test/admin/stats", {
    headers: { authorization: "Bearer wrong-key" },
  }), authEnv);
  assert.equal(rBad.status, 401);

  const rBearer = await worker.fetch(new Request("https://nota.test/admin/stats", {
    headers: { authorization: "Bearer super-secret-admin-key" },
  }), authEnv);
  assert.equal(rBearer.status, 200);
  const body = await rBearer.json() as { ok: boolean; today: Record<string, number>; last_7_days: Record<string, number>; all_time: Record<string, number> };
  assert.equal(body.ok, true);
  assert.equal(body.all_time.games_started, 7);
  assert.equal(body.all_time.games_won, 3);
  assert.equal(body.today.webhook_ok, 10);

  const rHdr = await worker.fetch(new Request("https://nota.test/admin/stats", {
    headers: { "x-nota-admin-key": "super-secret-admin-key" },
  }), authEnv);
  assert.equal(rHdr.status, 200);
});
