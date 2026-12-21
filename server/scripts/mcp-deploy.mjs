// Write dist/mcp-deploy.js: one async arrow function for the Cloudflare MCP `execute` tool that uploads
// dist/worker.js (gzip+base64 inside, unpacked in the sandbox) with the same bindings as wrangler.jsonc,
// then turns on the workers.dev route. Usage: node scripts/mcp-deploy.mjs [--test-key-file PATH]
// The test key (optional) only enables the hidden test switches; it is never written into the repo.
import { readFileSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const i = process.argv.indexOf("--test-key-file");
const testKey = i > 0 ? readFileSync(process.argv[i + 1], "utf8").trim() : null;
const j = process.argv.indexOf("--admin-key-file");
const adminKey = j > 0 ? readFileSync(process.argv[j + 1], "utf8").trim() : null;
const js = readFileSync(join(here, "dist", "worker.js"));
const b64 = gzipSync(js, { level: 9 }).toString("base64");
const bindings = [
  { type: "durable_object_namespace", name: "ROOMS", class_name: "Room" },
  { type: "ratelimit", name: "IP_LIMIT", namespace_id: "4101", simple: { limit: 20, period: 60 } },
];
if (testKey) bindings.push({ type: "secret_text", name: "TEST_KEY", text: testKey });
if (adminKey) bindings.push({ type: "secret_text", name: "ADMIN_KEY", text: adminKey });
const metadata = {
  main_module: "worker.js",
  compatibility_date: "2026-11-01",
  compatibility_flags: ["global_fetch_strictly_public"],
  bindings,
  migrations: { new_tag: "v1", new_sqlite_classes: ["Room"] },
  observability: { enabled: true },
};
const code = `async () => {
  const NAME = "nota-server";
  const b64 = ${JSON.stringify(b64)};
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const js = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  const metadata = ${JSON.stringify(metadata)};
  let current = null;
  try {
    const s = await cloudflare.request({ method: "GET", path: \`/accounts/\${accountId}/workers/scripts/\${NAME}/settings\` });
    current = s.result;
  } catch (e) { current = null; }
  if (current) {
    // already deployed: the v1 migration has run, so don't send it again
    delete metadata.migrations;
  }
  const form = new FormData();
  form.append("metadata", new Blob([JSON.stringify(metadata)], { type: "application/json" }));
  form.append("worker.js", new Blob([js], { type: "application/javascript+module" }), "worker.js");
  const up = await cloudflare.request({ method: "PUT", path: \`/accounts/\${accountId}/workers/scripts/\${NAME}\`, body: form });
  const sub = await cloudflare.request({ method: "POST", path: \`/accounts/\${accountId}/workers/scripts/\${NAME}/subdomain\`, body: { enabled: true, previews_enabled: false } });
  const acct = await cloudflare.request({ method: "GET", path: \`/accounts/\${accountId}/workers/subdomain\` });
  return { uploaded: up.success, etag: up.result && up.result.etag, size: js.length, subdomain: sub.success,
           url: \`https://\${NAME}.\${acct.result.subdomain}.workers.dev\`, errors: up.errors, messages: up.messages };
}`;
writeFileSync(join(here, "dist", "mcp-deploy.js"), code);
console.log(`dist/mcp-deploy.js: ${code.length} bytes (worker ${js.length} bytes, test key ${testKey ? "on" : "off"})`);
