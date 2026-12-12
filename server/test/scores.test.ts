import assert from "node:assert/strict";
import { test } from "node:test";
import { newRoom } from "./room-harness.ts";

test("a win is worth 1 point and the room scores report points = wins", async () => {
  const { room, tokens } = await newRoom();
  const w = await room.guess(tokens.ana, "planet");
  assert.equal(w.body.status, "won");
  assert.equal(w.body.points, 1);
  assert.equal(w.body.state.last.points, 1);
  const s = await room.state(tokens.ben);
  const ana = s.body.state.scores.find((x: { player: string }) => x.player === "ana");
  assert.deepEqual(ana, { player: "ana", points: 1, wins: 1 });
});

test("scores saved under the old 3-per-letter + 10 rule rank by wins and show points = wins", async () => {
  const { room, tokens } = await newRoom({ started: false });
  // reach into storage the way an old room would have it
  // the Room keeps its state in memory after loading it, so edit that copy
  const r = (room as unknown as { room: { scores: Record<string, { points: number; wins: number }> } }).room;
  r.scores = { ana: { points: 28, wins: 1 }, ben: { points: 47, wins: 2 } };
  const s = await room.state(tokens.ana);
  assert.deepEqual(s.body.state.scores, [
    { player: "ben", points: 2, wins: 2 },
    { player: "ana", points: 1, wins: 1 },
  ]);
  const ana = s.body.state.players.find((p: { name: string }) => p.name === "ana");
  assert.equal(ana.points, 1);
});
