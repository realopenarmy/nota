// Runs the real Room class under node: bundles src/room.ts with esbuild, stubs cloudflare:workers and swaps the
// word lists for a tiny fixed set, so room behaviour (votes, turns, alerts) can be tested without a Worker.
import { build } from "esbuild";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const VALID = ["planet", "planer", "planes", "plated", "stone", "table", "plate", "cat", "ant", "plan", "prick", "dicks", "pussy", "family"].join("\n");
const SECRET = "PLANET\n";
const FAMILY = "prick\ndicks\nboobs\nhorny\npenis\npussy\nfuck\n";

export interface Sent { to: string; type: string; extra: Record<string, unknown> }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Body = any;

export async function loadRoomClass(): Promise<new (ctx: unknown, env: unknown) => Record<string, (...a: unknown[]) => Promise<{ http: number; body: Body }>>> {
  const dir = mkdtempSync(join(tmpdir(), "nota-room-"));
  const stub = join(dir, "workers-stub.js");
  writeFileSync(stub, "export class DurableObject { constructor(ctx, env) { this.ctx = ctx; this.env = env; } }\n");
  const out = join(dir, "room.mjs");
  await build({
    entryPoints: [join(here, "..", "src", "room.ts")], outfile: out, bundle: true, format: "esm", platform: "node",
    target: "es2022", logLevel: "warning", alias: { "cloudflare:workers": stub },
    plugins: [{
      name: "words",
      setup(b) {
        b.onResolve({ filter: /(words_(valid|secret)|family_blocklist)\.txt$/ }, (a) => ({ path: a.path, namespace: "words" }));
        b.onLoad({ filter: /.*/, namespace: "words" }, (a) => ({ contents: a.path.includes("family") ? FAMILY : a.path.includes("valid") ? VALID : SECRET, loader: "text" }));
      },
    }],
  });
  return (await import(pathToFileURL(out).href)).Room;
}

/** One room with its webhook deliveries recorded in `sent`. */
export async function newRoom(opts: { players?: string[]; started?: boolean; test?: Record<string, unknown>; length?: number } = {}) {
  const Room = await loadRoomClass();
  const store = new Map<string, unknown>();
  const writes = { put: 0, setAlarm: 0 };
  let alarmAt: number | null = null;
  const sent: Sent[] = [];
  const ctx = {
    storage: {
      get: async (k: string) => store.get(k), put: async (k: string, v: unknown) => { writes.put++; store.set(k, structuredClone(v)); },
      delete: async (k: string) => store.delete(k), deleteAll: async () => store.clear(),
      setAlarm: async (t: number) => { writes.setAlarm++; alarmAt = t; }, deleteAlarm: async () => { alarmAt = null; },
      getAlarm: async () => alarmAt,
    },
    waitUntil: () => {}, blockConcurrencyWhile: (f: () => Promise<void>) => f(),
  };
  const env = { ROOMS: { getByName: () => ({
    hookAccept: async (hook: { url: string }, ev: Record<string, unknown>) => {
      const { type, ...extra } = ev; sent.push({ to: hook.url.split("/").pop()!, type: String(type), extra });
    },
    playerWake: async () => {},
  }) } };
  const room = new Room(ctx, env);
  await new Promise((r) => setTimeout(r, 5));
  const names = opts.players ?? ["ana", "ben"];
  const key = "abcdefghijklmnop";
  const hook = (n: string) => `https://hooks.example.com/${n}`;
  const tokens: Record<string, string> = {};
  const c = await room.create({ code: "TEST", name: names[0], hook: hook(names[0]), key, length: opts.length ?? 6, test: { secrets: ["PLANET"], ...(opts.test ?? {}) } });
  tokens[names[0]] = c.body.token;
  for (const n of names.slice(1)) tokens[n] = (await room.join(n, hook(n), key)).body.token;
  if (opts.started !== false) await room.start(tokens[names[0]]);
  sent.length = 0;
  return { room, tokens, sent, writes, store };
}

/** Run `fn` with Date.now() moved forward by `ms`. */
export async function later<T>(ms: number, fn: () => Promise<T>): Promise<T> {
  const real = Date.now;
  Date.now = () => real() + ms;
  try { return await fn(); } finally { Date.now = real; }
}
