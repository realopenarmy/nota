// Local load test on the real Room class via test/room-harness.ts (no Cloudflare). Usage:
//   node scripts/load-harness.ts [rooms=200] [rounds=3]
// Simulates shared games: board reads, out-of-turn guesses, rejected and repeated words, accepted guesses,
// and reports storage writes (put + setAlarm), calls per second and latency percentiles.
import { newRoom } from "../test/room-harness.ts";

const ROOMS = Number(process.argv[2] ?? 200);
const ROUNDS = Number(process.argv[3] ?? 3);
const WORDS = ["PLANER", "PLANES", "PLATED", "PLANET"];

async function main() {
  const lat: number[] = [];
  const tot = { put: 0, setAlarm: 0, calls: 0, noop: 0 };
  const t0 = performance.now();
  const one = async () => {
    const { room, tokens, writes } = await newRoom({ players: ["ana", "ben"], test: { secrets: Array(ROUNDS).fill("PLANET") } });
    const call = async (noop: boolean, fn: () => Promise<unknown>) => {
      const s = performance.now(); await fn(); lat.push(performance.now() - s); tot.calls++; if (noop) tot.noop++;
    };
    for (let round = 0; round < ROUNDS; round++) {
      if (round > 0) await call(false, () => room.start(tokens.ana));
      for (let i = 0; i < WORDS.length; i++) {
        const st = (await room.state(tokens.ana)).body.state;
        const cur = st.turn.player as string, other = cur === "ana" ? "ben" : "ana";
        await call(true, () => room.state(tokens[other]));
        await call(true, () => room.guess(tokens[other], "STONE"));   // not_your_turn
        await call(true, () => room.guess(tokens[cur], "Z"));         // rejected
        if (i > 0) await call(true, () => room.guess(tokens[cur], WORDS[i - 1])); // repeat
        await call(false, () => room.guess(tokens[cur], WORDS[i]));   // accepted (last one wins)
      }
    }
    tot.put += writes.put; tot.setAlarm += writes.setAlarm;
  };
  // 20 rooms at a time
  for (let i = 0; i < ROOMS; i += 20) await Promise.all(Array.from({ length: Math.min(20, ROOMS - i) }, one));
  const secs = (performance.now() - t0) / 1000;
  lat.sort((a, b) => a - b);
  const pct = (p: number) => lat[Math.min(lat.length - 1, Math.floor(p * lat.length))]!.toFixed(3);
  console.log(JSON.stringify({ rooms: ROOMS, rounds: ROUNDS, calls: tot.calls, noopCalls: tot.noop, puts: tot.put, setAlarms: tot.setAlarm,
    writesPerCall: ((tot.put + tot.setAlarm) / tot.calls).toFixed(2), seconds: secs.toFixed(2), callsPerSec: Math.round(tot.calls / secs),
    latencyMs: { p50: pct(0.5), p95: pct(0.95), p99: pct(0.99) } }));
}
main();
