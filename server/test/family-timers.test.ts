import test from "node:test";
import assert from "node:assert/strict";
import { later, newRoom } from "./room-harness.ts";

const MIN = 60_000;

const TURN_SERVER_MS = 75_000; // 60s player time + 15s quiet delivery buffer

/** Turn timing as offsets from the turn start: [deadline, skip] in ms. */
function timing(state: { turn: { started: number; deadline: number; skip_at: number } }) {
  const t = state.turn;
  return [t.deadline - t.started, t.skip_at - t.started];
}

test("all room sizes use 1-minute turns (75s server-side with 15s buffer) and no mid-turn warning", async () => {
  for (const players of [["ana", "ben"], ["ana", "ben", "cy"], ["ana", "ben", "cy", "dee"], ["ana", "ben", "cy", "dee", "eli"]]) {
    const { room, tokens, sent } = await newRoom({ players });
    const st = (await room.state(tokens.ana)).body.state;
    assert.deepEqual(timing(st), [TURN_SERVER_MS, TURN_SERVER_MS]);
    assert.equal(st.limits.turn_s, 60);
    assert.equal(st.limits.grace_s, 0);
    // no one_minute_left warning fires before skip
    await later(MIN + 5_000, () => room.alarm());
    assert.equal(sent.filter((s) => s.type === "one_minute_left").length, 0);
    assert.equal(sent.filter((s) => s.type === "turn_skipped").length, 0);
    // skip fires after the full 75s
    await later(TURN_SERVER_MS + 1_000, () => room.alarm());
    assert.equal(sent.filter((s) => s.type === "one_minute_left").length, 0);
    assert.equal(sent.filter((s) => s.type === "turn_skipped").length, 1);
  }
});

test("fast and normal pace stay accepted and both use 1-minute turns", async () => {
  for (const pace of ["fast", "normal"]) {
    const { room, tokens } = await newRoom({ players: ["ana", "ben"], started: false });
    await room.start(tokens.ana, undefined, pace);
    const st = (await room.state(tokens.ana)).body.state;
    assert.deepEqual(timing(st), [TURN_SERVER_MS, TURN_SERVER_MS]);
    assert.equal(st.limits.turn_s, 60);
  }
});

test("the next turn gets the same 1-minute timing after a guess", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben", "cy", "dee"] });
  await room.guess(tokens.ana, "stone");
  const st = (await room.state(tokens.ben)).body.state;
  assert.equal(st.turn.player, "ben");
  assert.deepEqual(timing(st), [TURN_SERVER_MS, TURN_SERVER_MS]);
});

test("custom short test timers: turn length is used as is with no mid-turn warning", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben", "cy", "dee"], test: { turn_s: 8, grace_s: 4 } });
  const st = (await room.state(tokens.ana)).body.state;
  assert.deepEqual(timing(st), [8_000, 8_000]);
  assert.equal(st.limits.turn_s, 8);
});

test("family-friendly mode is off by default: a crude word is a normal guess", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben"], started: false });
  const st = (await room.state(tokens.ana)).body.state;
  assert.equal(st.family_friendly, false);
  await room.start(tokens.ana);
  const r = await room.guess(tokens.ana, "prick");
  assert.equal(r.body.status, "wrong_call");
});

test("host turns family mode on and off; a non-host can't", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben"], started: false });
  const nonHost = await room.setFamily(tokens.ben, "on");
  assert.equal(nonHost.http, 403);
  assert.equal(nonHost.body.status, "not_host");
  assert.equal((await room.state(tokens.ana)).body.state.family_friendly, false);
  const on = await room.setFamily(tokens.ana, "on");
  assert.equal(on.body.status, "family_set");
  assert.equal(on.body.family_friendly, true);
  assert.equal((await room.state(tokens.ben)).body.state.family_friendly, true);
  const off = await room.setFamily(tokens.ana, "off");
  assert.equal(off.body.family_friendly, false);
  assert.equal((await room.state(tokens.ben)).body.state.family_friendly, false);
});

test("family mode: a blocked word is rejected without using the turn; other words are allowed", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben"] });
  await room.setFamily(tokens.ana, "on");
  for (const w of ["prick", "DICKS", "pussy"]) {
    const r = await room.guess(tokens.ana, w);
    assert.equal(r.body.status, "rejected", w);
    assert.equal(r.body.message, "Keep it family-friendly\u2014try another word.");
    assert.equal(r.body.state.turn.player, "ana");
    assert.equal(r.body.state.rows.length, 0);
  }
  const ok = await room.guess(tokens.ana, "stone");
  assert.equal(ok.body.status, "wrong_call");
  assert.equal(ok.body.state.turn.player, "ben");
  await room.setFamily(tokens.ana, "off");
  assert.equal((await room.guess(tokens.ben, "prick")).body.status, "wrong_call");
});

test("family mode: the host's opening word is checked too", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben"], started: false });
  await room.setFamily(tokens.ana, "on");
  const r = await room.guess(tokens.ana, "prick");
  assert.equal(r.body.status, "rejected");
  assert.equal(r.body.state.status, "lobby");
  const ok = await room.guess(tokens.ana, "stone");
  assert.equal(ok.body.state.status, "active");
});
