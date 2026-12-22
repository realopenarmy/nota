import assert from "node:assert/strict";
import { test } from "node:test";
import { later, newRoom } from "./room-harness.ts";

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
  assert.equal(w1.body.points, 1); // 1 point per win
  const b = await newRoom();
  await b.room.guess(b.tokens.ana, "ant");
  await b.room.guess(b.tokens.ben, "planer");
  const w2 = await b.room.guess(b.tokens.ana, "planet");
  assert.equal(w2.body.status, "won");
  assert.equal(w2.body.points, 1);
});

test("a guess in a 3+ player room sends board_updated to non-next players only", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy", "dan"] });
  const r = await room.guess(tokens.ana, "ant");
  assert.equal(r.body.status, "wrong_call");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  assert.deepEqual(to(sent, "board_updated"), ["cy", "dan"]);
  const bu = sent.find((s) => s.type === "board_updated")!;
  assert.equal(bu.extra.by, "ana");
  assert.equal(bu.extra.word, "ANT");
  assert.equal(bu.extra.turn, "ben");
});

test("a guess in a 2-player room sends only your_turn and no board_updated", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben"] });
  await room.guess(tokens.ana, "ant");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  assert.deepEqual(to(sent, "board_updated"), []);
});

test("a winning guess sends game_over to others and no board_updated", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  const w = await room.guess(tokens.ana, "planet");
  assert.equal(w.body.status, "won");
  assert.deepEqual(to(sent, "game_over"), ["ben", "cy"]);
  assert.deepEqual(to(sent, "board_updated"), []);
  assert.deepEqual(to(sent, "your_turn"), []);
});

test("host opening word sends game_started to others without duplicate board_updated", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"], started: false });
  await room.guess(tokens.ana, "stone");
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  assert.deepEqual(to(sent, "game_started"), ["cy"]);
  assert.deepEqual(to(sent, "board_updated"), []);
});

test("turn-attached chat note is sanitized, stored on row, and relayed on your_turn and board_updated", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  const r = await room.guess(tokens.ana, "ant", '  "beat that 😂"  ');
  assert.equal(r.body.status, "wrong_call");
  assert.equal(r.body.note, "beat that 😂");
  assert.equal(r.body.state.rows[0].note, "beat that 😂");
  const yt = sent.find((s) => s.type === "your_turn")!;
  assert.equal(yt.to, "ben");
  assert.equal(yt.extra.note, "beat that 😂");
  assert.equal(yt.extra.by, "ana");
  const bu = sent.find((s) => s.type === "board_updated")!;
  assert.equal(bu.to, "cy");
  assert.equal(bu.extra.note, "beat that 😂");
  assert.equal(bu.extra.by, "ana");
});

test("turn-attached chat note is capped at 140 chars and relayed on winning guess", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben"] });
  const longNote = "x".repeat(200);
  const w = await room.guess(tokens.ana, "planet", longNote);
  assert.equal(w.body.status, "won");
  assert.equal(w.body.note.length, 140);
  assert.equal(w.body.state.last.note.length, 140);
  const go = sent.find((s) => s.type === "game_over")!;
  assert.equal(go.extra.note.length, 140);
  assert.equal(go.extra.by, "ana");
});

test("a turn timeout wakes only the timed-out player (turn_skipped) and the next player (your_turn), nobody else", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  await later(76_000, () => room.alarm());
  assert.deepEqual(to(sent, "turn_skipped"), ["ana"]);
  assert.deepEqual(to(sent, "your_turn"), ["ben"]);
  assert.equal(sent.find((s) => s.type === "your_turn")!.extra.after_skip, "ana");
  assert.deepEqual(sent.map((s) => s.to).filter((t) => t === "cy"), []); // the waiting 3rd player hears nothing
  assert.equal((await room.state(tokens.cy)).body.state.turn.player, "ben");
});
