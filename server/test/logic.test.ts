import assert from "node:assert/strict";
import { test } from "node:test";
import {
  CODE_ALPHABET, checkWord, cleanKey, cleanName, clue, isCode, nextSeat, pickSecret, randomCode,
  uniqueName, validWebhookUrl, votesNeeded, winPoints, lengthBounds, lengthError, parseWordLength,
  applyTurnPace, FAST_TURN_MS, NORMAL_TURN_MS,
  INVITES_PER_ROOM_HOUR, INVITE_WEBHOOK_WAIT_MS, MAX_PENDING_INVITES, WEBHOOK_TIMEOUT_MS,
  addInvite, firstSettledOrWait, inviteBudget, inviteResultStatus,
  nextHandleHook, normalizeHandle, validOwnerKey, webhookLogLine, webhookOk,
  PING_REUSE_BAD_MS, PING_REUSE_OK_MS, pingReusable, pingVerdict, wakeResult,
  RELEASE_MIN_REJECTIONS, RELEASE_MIN_SPAN_MS, RELEASE_STATUSES, OWNER_CALL_WRITE_MS,
  brokenView, isRefusal, nextBroken, ownerCallNeedsWrite, shouldRelease, migrateName, type Broken,
  castVote, clearVotes, voteAlertDue, REVOTE_ALERT_MS,
} from "../src/logic.ts";

const BLOB = "\nant\ncat\nplant\nplane\nsteep\n";

test("clue matches the Python engine (A multiset, B same slot)", () => {
  assert.deepEqual(clue("PLANT", "ANT"), [3, 0]);
  assert.deepEqual(clue("PLANT", "PLANE"), [4, 4]);
  assert.deepEqual(clue("WATER", "WA"), [2, 2]);
  assert.deepEqual(clue("WATER", "PLAY"), [1, 0]);
  assert.deepEqual(clue("STEEP", "EEE"), [2, 1]);
});

test("winner scores 1 point per win, any length", () => {
  assert.equal(winPoints("PLANT"), 1);
  assert.equal(winPoints("CAT"), 1);
});

test("room codes use only unambiguous characters", () => {
  for (const bad of "0O1IL2Z5S6G8B") assert.ok(!CODE_ALPHABET.includes(bad), bad);
  let i = 0;
  const code = randomCode((n) => (i++ * 7) % n);
  assert.ok(isCode(code));
  assert.ok(!isCode("K7P"));
  assert.ok(!isCode("K0P3"));
});

test("word checks", () => {
  assert.equal(checkWord("ANT", 5, BLOB), null);
  assert.match(checkWord("PLANTS", 5, BLOB)!, /too long/);
  assert.match(checkWord("ZZZQ", 5, BLOB)!, /isn't in my word list/);
  assert.match(checkWord("AN-T", 5, BLOB)!, /Letters only/);
});

test("names: cleaned, capped, deduplicated", () => {
  assert.equal(cleanName("  Ana\u200b \n Bee "), "Ana Bee");
  assert.equal(cleanName(""), null);
  assert.equal(Array.from(cleanName("x".repeat(50))!).length, 24);
  assert.equal(uniqueName("ana", ["Ana", "Ben"]), "ana 2");
  assert.equal(uniqueName("Cy", ["Ana"]), "Cy");
});

test("cancel needs more than half of the players", () => {
  assert.equal(votesNeeded(2), 2);
  assert.equal(votesNeeded(3), 2);
  assert.equal(votesNeeded(4), 3);
  assert.equal(votesNeeded(8), 5);
});

test("turn order wraps", () => {
  assert.equal(nextSeat(0, 3), 1);
  assert.equal(nextSeat(2, 3), 0);
});

test("webhooks: https only, key accepts a pasted Bearer header", () => {
  assert.equal(validWebhookUrl("http://x.example/h"), null);
  assert.equal(validWebhookUrl("https://user:pw@x.example/h"), null);
  assert.equal(validWebhookUrl("https://api2.cursor.sh/automations/webhook/abc"), "https://api2.cursor.sh/automations/webhook/abc");
  assert.equal(validWebhookUrl("http://127.0.0.1/h", true), "http://127.0.0.1/h");
  assert.equal(cleanKey("Authorization: Bearer crsr_abcdef123"), "crsr_abcdef123");
  assert.equal(cleanKey("short"), null);
  assert.equal(cleanKey(null), null);
});

test("secret pick avoids recent words when it can", () => {
  const words = ["PLANT", "CRANE", "STONE"];
  for (let i = 0; i < 20; i++) assert.notEqual(pickSecret(words, Math.random, new Set(["PLANT", "CRANE"])), "PLANT");
  assert.ok(words.includes(pickSecret(words, Math.random, new Set(words))));
});

test("secret pick can be fixed to one length", () => {
  const words = ["CAT", "PLANT", "CRANE", "STONE", "CHAMPIONS"];
  assert.deepEqual(lengthBounds(words), [3, 9]);
  assert.match(lengthError(3, 10), /3 to 10/);
  for (let i = 0; i < 20; i++) assert.equal(pickSecret(words, Math.random, new Set(), 5).length, 5);
});

test("parseWordLength accepts a start/create length or returns the range error", () => {
  const words = ["CAT", "PLANT", "CRANE", "STONE", "CHAMPIONS"];
  assert.deepEqual(parseWordLength(undefined, words), { length: null });
  assert.deepEqual(parseWordLength("", words), { length: null });
  assert.deepEqual(parseWordLength(5, words), { length: 5 });
  assert.deepEqual(parseWordLength("8", words), { length: 8 });
  const bad = parseWordLength(99, words);
  assert.equal(bad.length, null);
  assert.equal(bad.error, lengthError(3, 9));
  assert.match(bad.error!, /3 to 9/);
  assert.equal(parseWordLength(2, words).error, lengthError(3, 9));
});

test("normalizeHandle accepts X handles with or without @, nothing else", () => {
  assert.equal(normalizeHandle("@Ben_42"), "ben_42");
  assert.equal(normalizeHandle(" ana "), "ana");
  assert.equal(normalizeHandle("@"), null);
  assert.equal(normalizeHandle("a".repeat(16)), null);
  assert.equal(normalizeHandle("ben.k"), null);
  assert.equal(normalizeHandle("../x"), null);
  assert.equal(normalizeHandle(7), null);
});

test("owner keys must be long url-safe strings", () => {
  assert.equal(validOwnerKey("k".repeat(32)), "k".repeat(32));
  assert.equal(validOwnerKey("short"), null);
  assert.equal(validOwnerKey("k".repeat(31) + " "), null);
  assert.equal(validOwnerKey(null), null);
});

test("invite budget: 10 per room per rolling hour", () => {
  const now = 10_000_000;
  const sent = Array.from({ length: INVITES_PER_ROOM_HOUR - 1 }, () => now - 60_000);
  assert.equal(inviteBudget(sent, now, 1).ok, true);
  assert.equal(inviteBudget(sent, now, 2).ok, false);
  const old = sent.map(() => now - 3_700_000);
  const b = inviteBudget(old, now, 5);
  assert.equal(b.ok, true);
  assert.equal(b.recent.length, 0);
});

test("addInvite drops expired, replaces the same room, caps the list", () => {
  const mk = (room: string, at: number, exp = at + 1000) => ({ id: room + at, room, from: "Ana", length: 5, at, exp });
  let list = addInvite([], mk("K7P3", 1), 2);
  list = addInvite(list, mk("K7P3", 5), 6);
  assert.equal(list.length, 1);
  assert.equal(list[0].at, 5);
  list = addInvite([mk("AAAA", 1, 3)], mk("K7P3", 10), 10);
  assert.deepEqual(list.map((x) => x.room), ["K7P3"]);
  for (let i = 0; i < MAX_PENDING_INVITES + 5; i++) list = addInvite(list, mk("R" + String(i).padStart(3, "0"), 20 + i), 20 + i);
  assert.equal(list.length, MAX_PENDING_INVITES);
});

test("webhookOk is 2xx only", () => {
  assert.equal(webhookOk(200), true);
  assert.equal(webhookOk(204), true);
  assert.equal(webhookOk(199), false);
  assert.equal(webhookOk(301), false);
  assert.equal(webhookOk(404), false);
  assert.equal(webhookOk(500), false);
});

test("re-claim with no webhook keeps the stored hook", () => {
  const hook = { url: "https://hooks.example/x", key: "k" };
  assert.deepEqual(nextHandleHook(hook, null), hook);
  assert.deepEqual(nextHandleHook(hook, { url: "https://hooks.example/y", key: "n" }), { url: "https://hooks.example/y", key: "n" });
  assert.equal(nextHandleHook(null, null), null);
  assert.deepEqual(nextHandleHook(undefined, hook), hook);
});

test("invite result: sent only after delivery, queued if stored", () => {
  assert.equal(inviteResultStatus({ registered: false, stored: false, delivered: false }), "not_set_up");
  assert.equal(inviteResultStatus({ registered: true, stored: true, delivered: true }), "sent");
  assert.equal(inviteResultStatus({ registered: true, stored: true, delivered: false }), "queued");
  assert.equal(inviteResultStatus({ registered: true, stored: false, delivered: false }), "busy");
  assert.equal(inviteResultStatus({ registered: true, stored: false, delivered: true }), "busy");
});

test("webhook abort is at least two minutes; invite reply check stays short", () => {
  assert.equal(WEBHOOK_TIMEOUT_MS, 120_000);
  assert.equal(INVITE_WEBHOOK_WAIT_MS, 5_000);
  assert.ok(WEBHOOK_TIMEOUT_MS >= 120_000);
  assert.ok(INVITE_WEBHOOK_WAIT_MS < WEBHOOK_TIMEOUT_MS);
});

test("webhook log is status and duration only", () => {
  const line = webhookLogLine({
    type: "your_turn",
    room: "DXTU",
    status: 200,
    durationMs: 7447.6,
    ok: true,
  });
  assert.equal(line, "nota webhook type=your_turn room=DXTU status=200 durationMs=7448 ok=true");
  const dirty = webhookLogLine({
    type: "your_turn https://hooks.example/secret",
    room: "DXTU/?key=abc",
    status: "timeout",
    durationMs: 120_000,
    ok: false,
  });
  assert.equal(dirty, "nota webhook type=your_turn room=DXTU status=timeout durationMs=120000 ok=false");
  assert.ok(!dirty.includes("hooks.example"));
  assert.ok(!dirty.includes("secret"));
  assert.ok(!dirty.includes("abc"));
  assert.equal(webhookLogLine({ type: "https://evil.example", room: "", status: "error", durationMs: 3, ok: false }),
    "nota webhook type=unknown room=unknown status=error durationMs=3 ok=false");
});

test("firstSettledOrWait does not cancel the slower promise", async () => {
  let finished = false;
  const slow = new Promise<string>((resolve) => {
    setTimeout(() => { finished = true; resolve("done"); }, 40);
  });
  const raced = await firstSettledOrWait(slow, 10);
  assert.deepEqual(raced, { timedOut: true });
  assert.equal(finished, false);
  assert.equal(await slow, "done");
  assert.equal(finished, true);
  const fast = firstSettledOrWait(Promise.resolve("ok"), 50);
  assert.deepEqual(await fast, { timedOut: false, value: "ok" });
});

test("applyTurnPace: fast and normal, omit keeps the current (including test timers)", () => {
  assert.equal(applyTurnPace(NORMAL_TURN_MS, "fast").turnMs, FAST_TURN_MS);
  assert.equal(applyTurnPace(FAST_TURN_MS, "normal").turnMs, NORMAL_TURN_MS);
  assert.equal(applyTurnPace(10_000, undefined).turnMs, 10_000);
  assert.equal(applyTurnPace(10_000, "").turnMs, 10_000);
  assert.equal(applyTurnPace(FAST_TURN_MS, null).turnMs, FAST_TURN_MS);
  assert.equal(applyTurnPace(NORMAL_TURN_MS, "FAST").turnMs, FAST_TURN_MS);
  assert.ok(applyTurnPace(NORMAL_TURN_MS, "blitz").error);
});

test("wakeResult separates a rejected hook (4xx) from a slow or broken one", () => {
  assert.equal(wakeResult(200), "ok");
  assert.equal(wakeResult(204), "ok");
  for (const s of [400, 401, 403, 404, 410]) assert.equal(wakeResult(s), "rejected", String(s));
  assert.equal(wakeResult(500), "failed");
  assert.equal(wakeResult(503), "failed");
  assert.equal(wakeResult("error"), "failed");
  assert.equal(wakeResult("timeout"), "no_answer");
  assert.equal(wakeResult("pending"), "no_answer");
  assert.equal(wakeResult(null), "no_hook");
});

test("pingVerdict: true only on 2xx, null while unknown", () => {
  assert.equal(pingVerdict("ok"), true);
  for (const r of ["rejected", "failed", "no_hook"] as const) assert.equal(pingVerdict(r), false, r);
  for (const r of ["no_answer", "pending", "not_checked"] as const) assert.equal(pingVerdict(r), null, r);
});

test("pingReusable: reuse per hook, short reuse after a failure, a new hook pings again", () => {
  const rec = (result: "ok" | "rejected" | "pending", at = 0) => ({ hook: "h1", at, result, http: null, recent: [at] });
  assert.equal(pingReusable(null, "h1", 0), false);
  assert.equal(pingReusable(rec("ok"), "h2", 1), false);
  assert.equal(pingReusable(rec("ok"), "h1", PING_REUSE_OK_MS - 1), true);
  assert.equal(pingReusable(rec("ok"), "h1", PING_REUSE_OK_MS), false);
  assert.equal(pingReusable(rec("rejected"), "h1", PING_REUSE_BAD_MS - 1), true);
  assert.equal(pingReusable(rec("rejected"), "h1", PING_REUSE_BAD_MS), false);
  assert.equal(pingReusable(rec("pending"), "h1", WEBHOOK_TIMEOUT_MS), true);
  assert.equal(pingReusable(rec("pending"), "h1", WEBHOOK_TIMEOUT_MS + 60_000), false);
});

const DAY = 24 * 3600_000;
function run(statuses: Array<[number | "timeout" | "error", number]>, start: Broken | null = null): Broken | null {
  let b: Broken | null = start;
  for (const [st, t] of statuses) {
    const n = nextBroken(b, st, t);
    if (n !== undefined) b = n;
  }
  return b;
}

test("release thresholds are the documented constants", () => {
  assert.deepEqual([...RELEASE_STATUSES], [401, 403, 404, 410]);
  assert.equal(RELEASE_MIN_REJECTIONS, 3);
  assert.equal(RELEASE_MIN_SPAN_MS, 7 * DAY);
});

test("nextBroken: refusals set the flag, 2xx clears it, timeouts and 5xx change nothing", () => {
  assert.equal(nextBroken(null, 200, 1), undefined); // nothing to clear
  assert.equal(nextBroken(null, "timeout", 1), undefined);
  assert.equal(nextBroken(null, 503, 1), undefined);
  assert.equal(nextBroken(null, 429, 1), undefined);
  assert.equal(nextBroken(null, 408, 1), undefined);
  const b = nextBroken(null, 401, 10)!;
  assert.deepEqual(brokenView(b), { since: 10, at: 10, count: 1, http: 401 });
  assert.equal(b.relCount, 1);
  const b2 = nextBroken(b, 400, 20)!; // flags, but doesn't count toward release
  assert.equal(b2.count, 2);
  assert.equal(b2.relCount, 1);
  assert.equal(b2.http, 400);
  assert.equal(nextBroken(b2, "timeout", 30), undefined);
  assert.equal(nextBroken(b2, 500, 30), undefined);
  assert.equal(nextBroken(b2, 204, 40), null);
  assert.ok(isRefusal(404) && isRefusal(410) && !isRefusal(429) && !isRefusal(500) && !isRefusal("timeout"));
});

test("shouldRelease: 3 counted refusals over 7 days, no 2xx, no owner call (time faked)", () => {
  const t0 = 1_000_000;
  // three 401s across exactly 7 days, owner last seen before the run: released
  const b = run([[401, t0], [404, t0 + 3 * DAY], [410, t0 + 7 * DAY]]);
  assert.equal(shouldRelease(b, t0 - 1), true);
  assert.equal(shouldRelease(b, undefined), true);
  // the owner's Nota called after the first refusal: never released
  assert.equal(shouldRelease(b, t0), false);
  assert.equal(shouldRelease(b, t0 + 5 * DAY), false);
  // too early: 3 refusals within 7 days
  assert.equal(shouldRelease(run([[401, t0], [401, t0 + DAY], [401, t0 + 7 * DAY - 1]]), 0), false);
  // too few: 2 refusals over 10 days
  assert.equal(shouldRelease(run([[401, t0], [401, t0 + 10 * DAY]]), 0), false);
  // a 2xx in between resets the run
  assert.equal(shouldRelease(run([[401, t0], [401, t0 + 2 * DAY], [200, t0 + 3 * DAY], [401, t0 + 4 * DAY], [401, t0 + 8 * DAY]]), 0), false);
  // timeouts and 5xx never count
  assert.equal(shouldRelease(run([[401, t0], ["timeout", t0 + 3 * DAY], [503, t0 + 5 * DAY], [401, t0 + 8 * DAY]]), 0), false);
  // other 4xx (400, 429) flag but don't count
  assert.equal(shouldRelease(run([[401, t0], [400, t0 + 3 * DAY], [429, t0 + 5 * DAY], [401, t0 + 8 * DAY]]), 0), false);
  // counted span starts at the first counted refusal, not at a 400
  assert.equal(shouldRelease(run([[400, t0], [401, t0 + 2 * DAY], [401, t0 + 5 * DAY], [401, t0 + 8 * DAY]]), 0), false);
  assert.equal(shouldRelease(run([[400, t0], [401, t0 + 2 * DAY], [401, t0 + 5 * DAY], [401, t0 + 9 * DAY]]), 0), true);
  assert.equal(shouldRelease(null, 0), false);
});

test("ownerCallNeedsWrite: hourly, but always the first call after a run began", () => {
  const b = run([[401, 5000]])!;
  assert.equal(ownerCallNeedsWrite(undefined, null, 1), true);
  assert.equal(ownerCallNeedsWrite(1000, null, 1000 + OWNER_CALL_WRITE_MS - 1), false);
  assert.equal(ownerCallNeedsWrite(1000, null, 1000 + OWNER_CALL_WRITE_MS), true);
  assert.equal(ownerCallNeedsWrite(4000, b, 6000), true);
  assert.equal(ownerCallNeedsWrite(5500, b, 6000), false);
});


test("migrateName carries rows, score and last win to the new name", () => {
  const r = {
    game: { rows: [{ player: "host" }, { player: "@mina" }, { player: "host" }] },
    scores: { host: { points: 10, wins: 1 }, "@mina": { points: 5, wins: 0 } },
    last: { winner: "host" },
  };
  migrateName(r, "host", "@ben");
  assert.deepEqual(r.game.rows.map((x) => x.player), ["@ben", "@mina", "@ben"]);
  assert.deepEqual(r.scores, { "@ben": { points: 10, wins: 1 }, "@mina": { points: 5, wins: 0 } });
  assert.equal(r.last.winner, "@ben");
});

test("migrateName adds scores when the new name already has some, and ignores a no-op or an empty room", () => {
  const r = { game: null, scores: { host: { points: 4, wins: 1 }, "@ben": { points: 6, wins: 2 } }, last: { winner: "@mina" } };
  migrateName(r, "host", "@ben");
  assert.deepEqual(r.scores, { "@ben": { points: 10, wins: 3 } });
  assert.equal(r.last.winner, "@mina");
  migrateName(r, "@ben", "@ben");
  assert.deepEqual(r.scores, { "@ben": { points: 10, wins: 3 } });
  const empty = { game: null, scores: {}, last: null };
  migrateName(empty, "a", "b");
  assert.deepEqual(empty, { game: null, scores: {}, last: null });
});

test("the handle name for a player always fits the name limit", () => {
  assert.equal(cleanName("@" + "a".repeat(15)), "@" + "a".repeat(15));
  assert.equal(uniqueName("@ben", ["@ben"]), "@ben 2");
});

test("a cancel vote counts once per player", () => {
  const a = castVote([], "p1");
  assert.deepEqual(a, { votes: ["p1"], already: false });
  assert.deepEqual(castVote(a.votes, "p1"), { votes: ["p1"], already: true });
  assert.deepEqual(castVote(a.votes, "p2"), { votes: ["p1", "p2"], already: false });
});

test("keep playing clears every pending cancel vote, so the next vote starts fresh", () => {
  const voted = castVote([], "p1").votes;
  const cleared = clearVotes(voted);
  assert.deepEqual(cleared, { votes: [], cleared: 1 });
  assert.deepEqual(clearVotes([]), { votes: [], cleared: 0 });
  // two players: p1's old vote no longer counts, so p2's vote alone does not reach the majority
  assert.ok(castVote(cleared.votes, "p2").votes.length < votesNeeded(2));
  // without the clear the stale vote would have ended the round
  assert.equal(castVote(voted, "p2").votes.length, votesNeeded(2));
});

test("vote alerts: always for a new vote, at most once a minute for a repeat", () => {
  assert.equal(voteAlertDue(false, undefined, 1000), true);
  assert.equal(voteAlertDue(false, 1000, 1001), true); // a different player's new vote
  assert.equal(voteAlertDue(true, 1000, 1000 + REVOTE_ALERT_MS - 1), false);
  assert.equal(voteAlertDue(true, 1000, 1000 + REVOTE_ALERT_MS), true);
  assert.equal(voteAlertDue(true, undefined, 5), true); // cleared since: the first repeat alerts again
});
