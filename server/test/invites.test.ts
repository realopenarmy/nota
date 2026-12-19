import assert from "node:assert/strict";
import { test } from "node:test";
import { loadRoomClass, later } from "./room-harness.ts";
import {
  INVITE_RETRY_DELAYS_MS,
  INVITE_TTL_MS,
  nextInviteRetryAt,
  popDueInviteRetries,
  pruneInviteRetries,
  scheduleInviteRetry,
  type Invite,
} from "../src/logic.ts";

function makeInv(id: string, room: string, now: number, exp = now + INVITE_TTL_MS): Invite {
  return { id, room, from: "@ana", fromHandle: "ana", length: 5, at: now, exp };
}

test("invite retry schedule advances through all delays and stops", () => {
  const t0 = 1_700_000_000_000;
  const inv = makeInv("inv-AEKP-1", "AEKP", t0);
  let retries = scheduleInviteRetry(undefined, [inv], inv, t0);
  assert.equal(nextInviteRetryAt(retries), t0 + INVITE_RETRY_DELAYS_MS[0]);

  // Too early: nothing due
  const early = popDueInviteRetries(retries, [inv], t0 + INVITE_RETRY_DELAYS_MS[0] - 1);
  assert.equal(early.due.length, 0);

  // Retry 1, 2, 3
  let now = t0;
  for (let i = 0; i < INVITE_RETRY_DELAYS_MS.length; i++) {
    now += INVITE_RETRY_DELAYS_MS[i];
    const step = popDueInviteRetries(retries, [inv], now);
    assert.equal(step.due.length, 1);
    assert.equal(step.due[0]!.attempt, i + 1);
    assert.equal(step.due[0]!.invite.id, inv.id);
    retries = step.next;
  }
  assert.equal(nextInviteRetryAt(retries), null);
  assert.deepEqual(retries, {});
});

test("pruneInviteRetries drops expired and dismissed invites", () => {
  const t0 = 1_700_000_000_000;
  const a = makeInv("inv-AAAA-1", "AAAA", t0, t0 + 1000);
  const b = makeInv("inv-BBBB-1", "BBBB", t0, t0 + 60_000);
  let retries = scheduleInviteRetry(undefined, [a, b], a, t0);
  retries = scheduleInviteRetry(retries, [a, b], b, t0);
  const pruned = pruneInviteRetries(retries, [a, b], t0 + 2000);
  assert.deepEqual(Object.keys(pruned), ["inv-BBBB-1"]);
});

async function newHandleObj() {
  const Room = await loadRoomClass();
  const store = new Map<string, unknown>();
  let alarmAt: number | null = null;
  const deliveries: { url: string; event: Record<string, unknown>; idempotencyKey?: string }[] = [];
  const pending: Promise<unknown>[] = [];
  const ctx = {
    storage: {
      get: async (k: string) => store.get(k),
      put: async (k: string, v: unknown) => { store.set(k, structuredClone(v)); },
      delete: async (k: string) => store.delete(k),
      deleteAll: async () => store.clear(),
      setAlarm: async (t: number) => { alarmAt = t; }, getAlarm: async () => alarmAt,
      deleteAlarm: async () => { alarmAt = null; },
    },
    waitUntil: (p: Promise<unknown>) => { pending.push(p); },
    blockConcurrencyWhile: (f: () => Promise<void>) => f(),
  };
  const env = {
    ROOMS: {
      getByName: () => ({
        hookDeliver: async (hook: { url: string }, event: Record<string, unknown>, idempotencyKey?: string) => {
          deliveries.push({ url: hook.url, event, idempotencyKey });
          return { ok: true, status: 200 };
        },
      }),
    },
  };
  const obj = new Room(ctx, env);
  await new Promise((r) => setTimeout(r, 5));
  const ownerKey = "k".repeat(40);
  const claim = await obj.handleClaim("bob", ownerKey, "https://hooks.example.com/bob", "secret-key-value");
  assert.equal(claim.http, 200);
  return {
    obj, ownerKey, store, deliveries,
    getAlarm: () => alarmAt,
    flush: async () => { await Promise.all(pending.splice(0)); },
  };
}

test("unchecked invite triggers automatic retries via alarm with distinct idempotency keys, and never deletes the handle", async () => {
  const h = await newHandleObj();
  const t0 = Date.now();
  const inv = makeInv("inv-AEKP-1", "AEKP", t0);
  const add = await h.obj.handleAddInvite(inv);
  assert.equal((add as unknown as { stored: boolean }).stored, true);
  assert.ok(h.getAlarm() !== null);

  // Fire retry 1 after 1 min
  await later(INVITE_RETRY_DELAYS_MS[0] + 10, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 1);
  assert.equal(h.deliveries[0]!.event.id, "inv-AEKP-1");
  assert.equal(h.deliveries[0]!.event.type, "invited");
  assert.equal(h.deliveries[0]!.idempotencyKey, "inv-AEKP-1-r1");
  assert.ok(h.getAlarm() !== null);
  assert.ok(h.store.get("handle")); // handle record preserved

  // Fire retry 2 after +2 min
  await later(INVITE_RETRY_DELAYS_MS[0] + INVITE_RETRY_DELAYS_MS[1] + 20, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 2);
  assert.equal(h.deliveries[1]!.idempotencyKey, "inv-AEKP-1-r2");
  assert.ok(h.getAlarm() !== null);

  // Fire retry 3 after +5 min -> final retry, alarm cleared
  await later(INVITE_RETRY_DELAYS_MS[0] + INVITE_RETRY_DELAYS_MS[1] + INVITE_RETRY_DELAYS_MS[2] + 30, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 3);
  assert.equal(h.deliveries[2]!.idempotencyKey, "inv-AEKP-1-r3");
  assert.equal(h.getAlarm(), null);
  assert.ok(h.store.get("handle"));
});

test("requesting the invite list does not stop automatic retries (the list is fetched before the card is drawn)", async () => {
  const h = await newHandleObj();
  const inv = makeInv("inv-AEKP-2", "AEKP", Date.now());
  await h.obj.handleAddInvite(inv);
  assert.ok(h.getAlarm() !== null);

  const res = await h.obj.handleInvites(h.ownerKey);
  assert.equal(res.body.invites.length, 1);
  assert.ok(h.getAlarm() !== null);

  // Card never drawn: the retry still goes out
  await later(INVITE_RETRY_DELAYS_MS[0] + 1000, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 1);
  assert.equal(h.deliveries[0]!.idempotencyKey, "inv-AEKP-2-r1");
});

test("a shown report from the owner stops that invite's retries and cancels the alarm; a wrong key is refused", async () => {
  const h = await newHandleObj();
  const inv = makeInv("inv-AEKP-5", "AEKP", Date.now());
  await h.obj.handleAddInvite(inv);
  await h.obj.handleInvites(h.ownerKey);

  const bad = await h.obj.handleInviteShown("x".repeat(40), ["inv-AEKP-5"]);
  assert.equal(bad.http, 401);
  assert.ok(h.getAlarm() !== null);

  const ok = await h.obj.handleInviteShown(h.ownerKey, ["inv-AEKP-5"]);
  assert.equal(ok.http, 200);
  assert.equal(h.getAlarm(), null);

  // The invite itself is still pending for `invites` / join
  const list = await h.obj.handleInvites(h.ownerKey);
  assert.equal(list.body.invites.length, 1);

  await later(INVITE_RETRY_DELAYS_MS[0] + 1000, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 0);
});

test("a shown report for one invite leaves another invite's retries scheduled", async () => {
  const h = await newHandleObj();
  const now = Date.now();
  await h.obj.handleAddInvite(makeInv("inv-AAAA-1", "AAAA", now));
  await later(1000, async () => { await h.obj.handleAddInvite(makeInv("inv-BBBB-1", "BBBB", Date.now())); });
  await h.obj.handleInviteShown(h.ownerKey, "inv-AAAA-1");
  assert.ok(h.getAlarm() !== null);
  await later(INVITE_RETRY_DELAYS_MS[0] + 2000, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.deepEqual(h.deliveries.map((d) => d.event.id), ["inv-BBBB-1"]);
});

test("listing invites still prunes retries of expired invites", async () => {
  const h = await newHandleObj();
  const now = Date.now();
  await h.obj.handleAddInvite(makeInv("inv-AEKP-6", "AEKP", now, now + 30_000));
  await later(31_000, async () => {
    const res = await h.obj.handleInvites(h.ownerKey);
    assert.equal(res.body.invites.length, 0);
  });
  assert.equal(h.getAlarm(), null);
});

test("dismissing an invite stops its retries and cancels the alarm", async () => {
  const h = await newHandleObj();
  const inv = makeInv("inv-AEKP-3", "AEKP", Date.now());
  await h.obj.handleAddInvite(inv);
  assert.ok(h.getAlarm() !== null);

  await h.obj.handleDismiss(h.ownerKey, "AEKP");
  assert.equal(h.getAlarm(), null);

  await later(INVITE_RETRY_DELAYS_MS[0] + 1000, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 0);
});

test("an expired invite is not retried", async () => {
  const h = await newHandleObj();
  const now = Date.now();
  const inv = makeInv("inv-AEKP-4", "AEKP", now, now + 30_000);
  await h.obj.handleAddInvite(inv);
  assert.ok(h.getAlarm() !== null);

  await later(INVITE_RETRY_DELAYS_MS[0] + 1000, async () => {
    await h.obj.alarm();
    await h.flush();
  });
  assert.equal(h.deliveries.length, 0);
  assert.equal(h.getAlarm(), null);
});
