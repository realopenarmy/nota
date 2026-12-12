import assert from "node:assert/strict";
import { test } from "node:test";
import { newRoom } from "./room-harness.ts";

// One guess per turn (2026-12-12.2): every accepted guess that doesn't win passes the turn, a clue or a call.
// Secret in the harness is PLANET (6 letters). "stone"/"cat"/"ant" are clues, "planer"/"planes" are wrong calls.

const to = (sent: { type: string; to: string }[], type: string) => sent.filter((s) => s.type === type).map((s) => s.to).sort();

test("a clue word uses the turn: the next player is alerted and the same player can't go again", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  const r = await room.guess(tokens.ana, "ant");
  assert.equal(r.body.status, "wrong_call"); // old clients print "{next}'s turn now" for this status
  assert.equal(r.body.kind, "probe");
  assert.equal(r.body.next, "ben");
  assert.equal(r.body.state.turn.player, "ben");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  const again = await room.guess(tokens.ana, "cat"); // the back-to-back second guess from the bug report
  assert.equal(again.body.status, "not_your_turn");
  assert.equal(again.body.turn, "ben");
  assert.equal(r.body.state.rows.length, 1); // only the first guess was recorded
});

test("a wrong call also passes the turn, with kind call", async () => {
  const { room, tokens, sent } = await newRoom();
  const r = await room.guess(tokens.ana, "planer");
  assert.equal(r.body.status, "wrong_call");
  assert.equal(r.body.kind, "call");
  assert.equal(r.body.next, "ben");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
});

test("rejected words and repeats do not use the turn", async () => {
  const { room, tokens, sent } = await newRoom();
  const bad = await room.guess(tokens.ana, "zzzz");
  assert.equal(bad.body.status, "rejected");
  const tooLong = await room.guess(tokens.ana, "planets");
  assert.equal(tooLong.body.status, "rejected");
  assert.deepEqual(sent, []);
  assert.equal((await room.guess(tokens.ana, "ant")).body.status, "wrong_call");
  assert.equal((await room.guess(tokens.ben, "ant")).body.status, "repeat"); // Ben's repeat: still Ben's turn
  const ok = await room.guess(tokens.ben, "cat");
  assert.equal(ok.body.status, "wrong_call");
  assert.equal(ok.body.next, "ana");
});

test("the host's opening word is a guess too: it passes the turn", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"], started: false });
  const r = await room.guess(tokens.ana, "stone");
  assert.equal(r.body.status, "wrong_call");
  assert.equal(r.body.kind, "probe");
  assert.equal(r.body.opened, true);
  assert.equal(r.body.next, "ben");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  assert.deepEqual(to(sent, "game_started"), ["cy"]); // the others hear the round started; the host got the reply
  assert.equal((await room.guess(tokens.ana, "cat")).body.status, "not_your_turn");
  assert.equal((await room.guess(tokens.ben, "cat")).body.next, "cy");
});

test("the turn goes round in join order, clue or call, then back to the host", async () => {
  const { room, tokens } = await newRoom({ players: ["ana", "ben", "cy"] });
  const order: string[] = [];
  for (const [who, w] of [["ana", "ant"], ["ben", "planer"], ["cy", "cat"], ["ana", "plan"]] as const) {
    const r = await room.guess(tokens[who], w);
    assert.equal(r.body.status, "wrong_call", who + " " + w);
    order.push(r.body.next);
  }
  assert.deepEqual(order, ["ben", "cy", "ana", "ben"]);
});

test("a winning call ends the round and does not pass the turn; points don't depend on earlier clues", async () => {
  const a = await newRoom();
  const w1 = await a.room.guess(a.tokens.ana, "planet");
  assert.equal(w1.body.status, "won");
  assert.equal(w1.body.points, 28); // 3 per letter + 10
  const b = await newRoom();
  await b.room.guess(b.tokens.ana, "ant");
  await b.room.guess(b.tokens.ben, "planer");
  const w2 = await b.room.guess(b.tokens.ana, "planet");
  assert.equal(w2.body.status, "won");
  assert.equal(w2.body.points, 28);
});
