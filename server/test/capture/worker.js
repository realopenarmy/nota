// Test-only webhook receiver for the end-to-end run against the deployed server.
// POST /h/<box>  stores {headers, body};  GET /h/<box>?k=<READ_KEY> lists them;  DELETE same clears.
// Deployed temporarily as nota-hooktest and deleted after the run. No real data passes through it.
import { DurableObject } from "cloudflare:workers";

export class Box extends DurableObject {
  async add(entry) {
    const list = (await this.ctx.storage.get("list")) ?? [];
    list.push(entry);
    await this.ctx.storage.put("list", list.slice(-300));
    await this.ctx.storage.setAlarm(Date.now() + 6 * 3600_000);
  }
  async list() { return (await this.ctx.storage.get("list")) ?? []; }
  async clear() { await this.ctx.storage.deleteAll(); }
  async alarm() { await this.ctx.storage.deleteAll(); }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const m = url.pathname.match(/^\/h\/([A-Za-z0-9_-]{1,64})$/);
    if (!m) return new Response("not found", { status: 404 });
    const box = env.BOX.getByName(m[1]);
    if (req.method === "POST") {
      const body = await req.text();
      if (body.length > 8192) return new Response("too big", { status: 413 });
      await box.add({ at: Date.now(), auth: req.headers.get("authorization"), idem: req.headers.get("idempotency-key"), body });
      return Response.json({ ok: true });
    }
    if (url.searchParams.get("k") !== env.READ_KEY) return new Response("no", { status: 403 });
    if (req.method === "DELETE") { await box.clear(); return Response.json({ ok: true }); }
    return Response.json(await box.list());
  },
};
