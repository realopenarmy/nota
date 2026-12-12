import assert from "node:assert/strict";
import { test } from "node:test";
import { later, newRoom } from "./room-harness.ts";

const types = (sent: { type: string; to: string }[], type: string) => sent.filter((s) => s.type === type).map((s) => s.to).sort();

test("a vote that doesn't end the round alerts the players who haven't voted", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  const r = await room.vote(tokens.ana);
  assert.equal(r.body.status, "vote_recorded");
  assert.equal(r.body.already, false);
  assert.deepEqual(types(sent, "vote_cancel"), ["ben", "cy"]);
});

test("keep playing clears the cancel votes, so the next vote starts from zero (the stale-vote bug)", async () => {
  const { room, tokens, sent } = await newRoom();
  assert.equal((await room.vote(tokens.ana)).body.status, "vote_recorded"); // Ana votes to cancel; Ben is alerted
  assert.deepEqual(types(sent, "vote_cancel"), ["ben"]);
  sent.length = 0;
  const kept = await room.keepPlaying(tokens.ben); // Ben taps Keep playing
  assert.equal(kept.body.status, "votes_cleared");
  assert.equal(kept.body.cleared, 1);
  assert.equal(kept.body.state.votes.count, 0);
  assert.deepEqual(types(sent, "vote_cleared"), ["ana"]);
  assert.equal(sent.find((s) => s.type === "vote_cleared")!.extra.by, "ben");
  sent.length = 0;
  const again = await room.vote(tokens.ben); // later Ben votes cancel: Ana's old vote must not count
  assert.equal(again.body.status, "vote_recorded");
  assert.equal(again.body.votes, 1);
  assert.equal(again.body.state.status, "active");
  assert.deepEqual(types(sent, "vote_cancel"), ["ana"]); // and Ana is alerted again
});

test("without keep playing (an older client) a stale vote still counts, as before", async () => {
  const { room, tokens } = await newRoom();
  await room.vote(tokens.ana);
  const r = await room.vote(tokens.ben);
  assert.equal(r.body.status, "cancelled");
});

test("a repeat vote re-alerts the players who haven't voted, at most once a minute", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  await room.vote(tokens.ana);
  sent.length = 0;
  const soon = await room.vote(tokens.ana);
  assert.equal(soon.body.already, true);
  assert.equal(soon.body.alerted, false);
  assert.deepEqual(sent, []);
  const later61 = await later(61_000, () => room.vote(tokens.ana));
  assert.equal(later61.body.already, true);
  assert.equal(later61.body.alerted, true);
  assert.deepEqual(types(sent, "vote_cancel"), ["ben", "cy"]);
  assert.equal(sent[0].extra.repeat, true);
});

test("after keep playing the next vote alerts everyone again, even within a minute", async () => {
  const { room, tokens, sent } = await newRoom({ players: ["ana", "ben", "cy"] });
  await room.vote(tokens.ana);
  assert.equal((await room.keepPlaying(tokens.cy)).body.status, "votes_cleared");
  assert.deepEqual(types(sent, "vote_cleared"), ["ana", "ben"]);
  sent.length = 0;
  await room.vote(tokens.ana);
  assert.deepEqual(types(sent, "vote_cancel"), ["ben", "cy"]);
});

test("keep playing is quiet when no vote is pending or no round is running", async () => {
  const { room, tokens, sent } = await newRoom();
  const none = await room.keepPlaying(tokens.ana);
  assert.equal(none.body.status, "no_votes");
  assert.deepEqual(sent, []);
  const lobby = await newRoom({ started: false });
  assert.equal((await lobby.room.keepPlaying(lobby.tokens.ana)).body.status, "no_game");
  assert.equal((await room.keepPlaying("x".repeat(30))).http, 401);
});
