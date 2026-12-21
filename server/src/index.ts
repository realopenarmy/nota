// Nota shared-game server: a tiny JSON API in front of one Durable Object per room.
import { CODE_LEN, cleanName, isCode, normalizeCode, normalizeHandle, randomCode } from "./logic";
import { Room, type Env, type Reply } from "./room";

export { Room };

const VERSION = "2026-12-19.2";
const MAX_BODY = 4096;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

function reply(r: Reply): Response {
  return json(r.body, r.http);
}

function randInt(n: number): number {
  const b = new Uint32Array(1);
  crypto.getRandomValues(b);
  return b[0] % n;
}

async function readBody(req: Request): Promise<Record<string, unknown> | null> {
  const text = await req.text();
  if (text.length > MAX_BODY) return null;
  if (!text) return {};
  try {
    const v = JSON.parse(text);
    return v && typeof v === "object" && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

function isTest(req: Request, env: Env): boolean {
  const k = req.headers.get("x-nota-test-key");
  return !!env.TEST_KEY && !!k && k === env.TEST_KEY;
}

function eqSecret(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function isAdmin(req: Request, env: Env): boolean {
  if (!env.ADMIN_KEY) return false;
  const auth = req.headers.get("authorization") ?? "";
  const bearer = auth.toLowerCase().startsWith("bearer ") ? auth.slice(7).trim() : "";
  const hdr = req.headers.get("x-nota-admin-key") ?? "";
  const k = hdr || bearer;
  return !!k && eqSecret(k, env.ADMIN_KEY);
}

// Room-code guessing: codes are 4 chars from a 22-char alphabet (234,256 codes). Joins were limited to 20 a
// minute per IP, but every other room action (state, guess, leave...) also answers 404 `no_room` for a code
// that doesn't exist, which tells a guesser the same thing, and those weren't limited at all. Now each `no_room`
// answer to a well-formed code counts as a miss for that IP; after MISS_LIMIT misses in a minute, that IP's
// requests to room codes get 429 until its misses age out. Players in a real room never get `no_room` unless
// their room expired, so normal play is unaffected. The block is remembered in the colo cache for a minute.
const MISS_BLOCK_S = 60;

function missKey(req: Request): Request {
  const ip = req.headers.get("cf-connecting-ip") ?? "?";
  return new Request(`https://nota-miss-block.invalid/${encodeURIComponent(ip)}`);
}

async function missBlocked(env: Env, req: Request): Promise<boolean> {
  if (!env.MISS_LIMIT) return false;
  try {
    return !!(await caches.default.match(missKey(req)));
  } catch {
    return false;
  }
}

async function noteMiss(env: Env, req: Request, r: Reply): Promise<void> {
  if (!env.MISS_LIMIT || r.body.status !== "no_room") return;
  try {
    if (!(await env.MISS_LIMIT.limit({ key: `miss:${req.headers.get("cf-connecting-ip") ?? "?"}` })).success) {
      await caches.default.put(missKey(req), new Response("1", { headers: { "cache-control": `max-age=${MISS_BLOCK_S}` } }));
    }
  } catch { /* never fail a reply over the limiter */ }
}

async function limited(env: Env, req: Request, what: string): Promise<boolean> {
  if (!env.IP_LIMIT) return false;
  const ip = req.headers.get("cf-connecting-ip") ?? "?";
  try {
    return !(await env.IP_LIMIT.limit({ key: `${what}:${ip}` })).success;
  } catch {
    return false;
  }
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const url = new URL(req.url);
    const parts = url.pathname.split("/").filter(Boolean);
    if (req.method === "GET" && (parts.length === 0 || parts[0] === "health")) {
      return json({ ok: true, name: "nota-server", version: VERSION });
    }
    if (req.method === "GET" && parts.length === 2 && parts[0] === "admin" && parts[1] === "stats") {
      if (!isAdmin(req, env)) return json({ ok: false, status: "unauthorized", message: "Unauthorized." }, 401);
      const stats = await (env.ROOMS.getByName("#stats") as unknown as Room).statsRead();
      return json(stats);
    }
    if (req.method !== "POST" || (parts[0] !== "rooms" && parts[0] !== "handles")) {
      return json({ ok: false, status: "not_found", message: "Not found." }, 404);
    }
    const body = await readBody(req);
    if (!body) return json({ ok: false, status: "bad_request", message: "Send a small JSON object." }, 400);
    const test = isTest(req, env);

    // POST /handles/<handle>/{claim,release,invites,dismiss,shown,ping}: a Nota's own handle record (owner key required)
    if (parts[0] === "handles") {
      const handle = normalizeHandle(parts[1] ?? "");
      if (!handle || parts.length !== 3) return json({ ok: false, status: "bad_handle", message: "X handles are 1 to 15 letters, digits or _." }, 400);
      const hs = env.ROOMS.getByName(`@${handle}`) as unknown as Room;
      switch (parts[2]) {
        case "claim":
          if (!test && (await limited(env, req, "handle"))) return json({ ok: false, status: "rate_limited", message: "Too many tries, wait a minute." }, 429);
          return reply(await hs.handleClaim(handle, body.owner_key, body.webhook, body.key));
        case "release": return reply(await hs.handleRelease(body.owner_key));
        case "invites": return reply(await hs.handleInvites(body.owner_key));
        case "dismiss": return reply(await hs.handleDismiss(body.owner_key, body.room));
        case "shown": return reply(await hs.handleInviteShown(body.owner_key, body.ids ?? body.id));
        case "ping":
          if (!test && (await limited(env, req, "ping"))) return json({ ok: false, status: "rate_limited", message: "Too many tries, wait a minute." }, 429);
          return reply(await hs.handlePing(body.owner_key));
      }
      return json({ ok: false, status: "not_found", message: "Not found." }, 404);
    }

    // POST /rooms  -> new room, caller is host
    if (parts.length === 1) {
      if (!test && (await limited(env, req, "create"))) return json({ ok: false, status: "rate_limited", message: "Too many new rooms, wait a minute." }, 429);
      const name = cleanName(body.name);
      if (!name) return json({ ok: false, status: "bad_name", message: "A display name is needed." }, 400);
      const t = test && body.test && typeof body.test === "object" ? (body.test as Record<string, unknown>) : null;
      for (let i = 0; i < 6; i++) {
        const code = randomCode(randInt);
        const r = await (env.ROOMS.getByName(code) as unknown as Room).create({
          code, name, hook: body.webhook, key: body.key,
          length: body.length != null && body.length !== "" ? Number(body.length) : null,
          test: t ? {
            turn_s: Number(t.turn_s) || undefined, grace_s: Number(t.grace_s) || undefined,
            idle_s: Number(t.idle_s) || undefined,
            secrets: Array.isArray(t.secrets) ? t.secrets.map(String) : undefined,
          } : null,
        });
        if (r.body.status !== "exists") return reply(r);
      }
      return json({ ok: false, status: "busy", message: "Couldn't find a free code, try again." }, 503);
    }

    const code = normalizeCode(parts[1]);
    if (!isCode(code)) return json({ ok: false, status: "bad_code", message: `Room codes are ${CODE_LEN} letters and digits, like K7P3.` }, 404);
    if (!test && (await missBlocked(env, req))) return json({ ok: false, status: "rate_limited", message: "Too many wrong room codes, wait a minute." }, 429);
    const stub = env.ROOMS.getByName(code) as unknown as Room; // RPC stub, typed as the class
    const action = parts[2] ?? "state";
    const answer = async (p: Promise<Reply>): Promise<Response> => {
      const r = await p;
      if (!test) await noteMiss(env, req, r);
      return reply(r);
    };
    switch (action) {
      case "join": {
        if (!test && (await limited(env, req, "join"))) return json({ ok: false, status: "rate_limited", message: "Too many tries, wait a minute." }, 429);
        const name = cleanName(body.name);
        if (!name) return json({ ok: false, status: "bad_name", message: "A display name is needed." }, 400);
        return answer(stub.join(name, body.webhook, body.key));
      }
      case "state": return answer(stub.state(body.token));
      case "start": return answer(stub.start(body.token, body.length, body.pace));
      case "pace": return answer(stub.setPace(body.token, body.pace));
      case "family": return answer(stub.setFamily(body.token, body.on));
      case "guess": return answer(stub.guess(body.token, body.word, body.note));
      case "vote": return answer(stub.vote(body.token));
      case "keep": return answer(stub.keepPlaying(body.token));
      case "leave": return answer(stub.leave(body.token));
      case "webhook": return answer(stub.setHook(body.token, body.webhook, body.key));
      case "rename": return answer(stub.rename(body.token, body.handle, body.owner_key));
      case "invite": return answer(stub.invite(body.token, body.handles, body.from_handle, body.owner_key));
      case "ping":
        if (!test && (await limited(env, req, "ping"))) return json({ ok: false, status: "rate_limited", message: "Too many tries, wait a minute." }, 429);
        return answer(stub.ping(body.token));
      case "_destroy":
        if (!test) break;
        return answer(stub.testDestroy());
    }
    return json({ ok: false, status: "not_found", message: "Not found." }, 404);
  },
} satisfies ExportedHandler<Env>;
