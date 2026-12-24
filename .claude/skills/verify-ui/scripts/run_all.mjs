// All browser checks at once: check_ui, the design audit on the app and on the public demo page.
// Usage: node run_all.mjs <out-dir>
// Every part is its own process with its own server, vault copy and Chrome (own_server.mjs), so the
// parts cannot disturb each other. At most PARALLEL run at the same time: some checks measure
// animations, and an overloaded computer would make them fail.
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const out = process.argv[2];
if (!out || process.argv.length > 3) {
  console.error("usage: node run_all.mjs <out-dir>");
  process.exit(2);
}
const PARALLEL = Math.max(1, Math.min(8, Math.floor(availableParallelism() * 0.6)));
const AUDIT_PARTS = ["light-dialogs", "dark-dialogs", "light-views", "dark-views", "phone"];
const queue = [ // longest first
  ...["work", "home", "map", "check", "notes", "questions", "mcp", "places"].map((p) => ["check_ui.mjs", "--part", p]),
  ...AUDIT_PARTS.flatMap((p) => [["design_audit.mjs", "--part", p], ["design_audit.mjs", "--demo", "--part", p]]),
  ...["views-light", "views-dark"].map((p) => ["check_ui.mjs", "--part", p]),
];
const running = new Set();
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => { for (const c of running) c.kill("SIGTERM"); process.exit(130); });

const started = Date.now();
const failed = [];
async function worker() {
  for (let job = queue.shift(); job; job = queue.shift()) {
    const [script, ...args] = job;
    const name = `${script.replace(".mjs", "")}${args.includes("--demo") ? "-demo" : ""}-${args.at(-1)}`;
    const dir = join(out, name);
    mkdirSync(dir, { recursive: true });
    const t0 = Date.now();
    let log = "";
    const child = spawn(process.execPath, [join(HERE, script), ...args, dir], { stdio: ["ignore", "pipe", "pipe"] });
    running.add(child);
    child.stdout.on("data", (c) => { log += c; });
    child.stderr.on("data", (c) => { log += c; });
    const code = await new Promise((done) => child.on("close", (c) => done(c ?? 1)));
    running.delete(child);
    writeFileSync(join(dir, "log.txt"), log);
    if (code) failed.push([name, log]);
    console.log(`${code ? "FAIL" : "ok  "} ${name} (${Math.round((Date.now() - t0) / 1000)} s)`);
  }
}
const total = queue.length;
await Promise.all(Array.from({ length: PARALLEL }, worker));
for (const [name, log] of failed) console.log(`\n===== ${name}\n${log.trim()}`);
console.log(`\n${total - failed.length} of ${total} parts passed in ${Math.round((Date.now() - started) / 1000)} s. Screenshots and logs: ${out}`);
process.exit(failed.length ? 1 : 0);
