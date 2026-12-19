import test from "node:test";
import assert from "node:assert/strict";
import { later, newRoom } from "./room-harness.ts";

const MIN = 60_000;

/** Turn timing as offsets from the turn start: [warning, skip] in ms. */
function timing(state: { turn: { started: number; deadline: number; skip_at: number } }) {
  const t = state.turn;
  return [t.deadline - t.started, t.skip_at - t.started];
}

test("normal pace, 2-3 players: 5-minute turns, warning at 4:00, skip at 5:00", async () => {
  for (const players of [["ana", "ben"], ["ana", "ben", "cy"]]) {
    const { room, tokens } = await newRoom({ players });
    const st = (await room.state(tokens.ana)).body.state;
    assert.deepEqual(timing(st), [4 * MIN, 5 * MIN]);
    assert.equal(st.limits.turn_s, 300);
  }
});

test("normal pace, 4+ players: 3-minute turns, warning at 2:00, skip at 3:00", async () => {
  for (const players of [["ana", "ben", "cy", "dee"], ["ana", "ben", "cy", "dee", "eli"]]) {
    const { room, tokens, sent } = await newRoom({ players });
    const st = (await room.state(tokens.ana)).body.state;
    assert.deepEqual(timing(st), [2 * MIN, 3 * MIN]);
    assert.equal(st.limits.turn_s, 180);
    // the warning and the skip really fire at those times
    await later(2 * MIN - 5_000, () => room.state(tokens.ana));
    await room.alarm();
    assert.equal(sent.filter((s) => s.type === "one_minute_left").length, 0);
    await later(2 * MIN + 1_000, () => room.alarm());
    assert.deepEqual(sent.filter((s) => s.type === "one_minute_left").map((s) => s.to), ["ana"]);
    await later(3 * MIN + 1_000, () => room.alarm());
    assert.equal(sent.filter((s) => s.type === "turn_skipped").length, 1);
  }
});

test("fast pace: 2-minute turns, warning at 1:00, skip at 2:00, for any room size", async () => {
  for (const players of [["ana", "ben"], ["ana", "ben", "cy", "dee"]]) {
    const { room, tokens } = await newRoom({ players, started: false });
    await room.start(tokens.ana, undefined, "fast");
    const st = (await room.state(tokens.ana)).body.state;
    assert.deepEqual(timing(st), [1 * MIN, 2 * MIN]);
    assert.equal(st.limits.turn_s, 120);
  }
});

test("the next turn gets the same timing after a guess", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben", "cy", "dee"] });
  await room.guess(tokens.ana, "stone");
  const st = (await room.state(tokens.ben)).body.state;
  assert.equal(st.turn.player, "ben");
  assert.deepEqual(timing(st), [2 * MIN, 3 * MIN]);
});

test("custom short test timers: the turn length is the total, warning one grace before the end", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben", "cy", "dee"], test: { turn_s: 8, grace_s: 4 } });
  const st = (await room.state(tokens.ana)).body.state;
  assert.deepEqual(timing(st), [4_000, 8_000]);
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
