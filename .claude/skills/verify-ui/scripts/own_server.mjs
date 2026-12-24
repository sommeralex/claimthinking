// The server a UI check tests is always its own (CT-B49), on a safe copy of the example project (CT-B53).
//
// startApp()       copies the example (files Git knows only), starts this working tree's app on a free
//                  port and proves that the page comes from it. { asExample: true } puts the copy into
//                  a throwaway program folder, so the app sees "the example project is open".
// startStaticDemo() builds the public demo page and serves it on a free port.
// assertSafeUrl()  for a server somebody else started: never the owner's app, never private documents.
// Everything started here is stopped, and every copy deleted, when the check ends for any reason.
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync } from "node:fs";
import { createServer as createHttpServer } from "node:http";
import { createServer as createTcpServer } from "node:net";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../../..");
const PYTHON = process.env.PYTHON || "python3";
const EXAMPLE = "examples/exoplanet_vault";
const OWNER_PORT = "8765";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const cleanups = [];
process.on("exit", () => { for (const fn of cleanups.reverse()) { try { fn(); } catch {} } });
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => process.exit(130));

function tempFolder(prefix) {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), prefix)));
  cleanups.push(() => rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }));
  return dir;
}

const freePort = () => new Promise((done, fail) => {
  const probe = createTcpServer();
  probe.once("error", fail);
  probe.listen(0, "127.0.0.1", () => { const { port } = probe.address(); probe.close(() => done(port)); });
});

// Another program may take the free port before the app does; then the app ends and we try again.
export async function startApp({ asExample = false } = {}) {
  const dir = tempFolder("ct-verify-");
  if (asExample) mkdirSync(join(dir, "src", "claimthinking"), { recursive: true });
  const vault = asExample ? join(dir, EXAMPLE) : join(dir, "vault");
  execFileSync(PYTHON, [join(ROOT, "scripts/demo_vault_copy.py"), vault], { stdio: ["ignore", "ignore", "inherit"] });
  const env = { ...process.env, PYTHONPATH: join(ROOT, "src"), CLAIMTHINKING_SEARCH_AI: "off", // a check never loads a model
    CLAIMTHINKING_CONFIG_DIR: tempFolder("ct-verify-config-") }; // and never touches the AI places and keys of this user
  let log = "";
  for (let attempt = 0; attempt < 3; attempt++) {
    const port = await freePort();
    const child = spawn(PYTHON, ["-m", "claimthinking", "--vault", vault, "serve", "--port", String(port)], { cwd: ROOT, env, stdio: ["ignore", "pipe", "pipe"] });
    cleanups.push(() => child.kill());
    log = "";
    const keep = (chunk) => { log = (log + chunk).slice(-4000); };
    child.stdout.on("data", keep);
    child.stderr.on("data", keep);
    const base = `http://127.0.0.1:${port}/`;
    const deadline = Date.now() + 30000;
    while (child.exitCode === null && Date.now() < deadline) {
      const ws = await fetch(`${base}api/workspace`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
      if (ws) {
        if (child.exitCode !== null || ws.vault_root !== vault) break; // somebody else's server answered
        return { base, vault, ownsServer: true };
      }
      await sleep(150);
    }
    child.kill();
  }
  throw new Error(`Could not start the app for this check. Its last output:\n${log}`);
}

export async function startStaticDemo() {
  const dir = tempFolder("ct-verify-demo-");
  execFileSync(PYTHON, [join(ROOT, "scripts/build_vercel_demo.py")], {
    cwd: ROOT, env: { ...process.env, CLAIMTHINKING_DEMO_OUT: dir }, stdio: ["ignore", "ignore", "inherit"],
  });
  const page = readFileSync(join(dir, "index.html"));
  const server = createHttpServer((req, res) => {
    const found = ["/", "/index.html"].includes(req.url.split("?")[0]);
    res.writeHead(found ? 200 : 404, { "Content-Type": "text/html; charset=utf-8" });
    res.end(found ? page : "");
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  return { base: `http://127.0.0.1:${server.address().port}/`, vault: null, ownsServer: true };
}

export async function assertSafeUrl(base) {
  const url = new URL(base);
  if (url.port === OWNER_PORT) throw new Error(`Port ${OWNER_PORT} is the owner's app on their real documents. A check never uses it.`);
  const get = (path) => fetch(new URL(path, url)).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const spaces = ((await get("/api/spaces")) || {}).spaces || [];
  const known = new Set(
    execFileSync("git", ["ls-files", "-z", "--cached", "--", EXAMPLE], { cwd: ROOT, encoding: "utf8" })
      .split("\0").filter((f) => /\/papers\/[^/]+\.md$/.test(f)).map((f) => basename(f, ".md")));
  for (const { id } of spaces) {
    const ws = await get(`/api/workspace?space=${encodeURIComponent(id)}`);
    const unknown = ((ws && ws.papers) || []).filter((p) => !known.has(p.id));
    // Only the number: the names may already be private.
    if (unknown.length) throw new Error(`The app at ${base} shows ${unknown.length} document(s) that do not belong to the example project (project "${id}"). Checks and screenshots never run on them.`);
  }
  return { base, vault: null, ownsServer: false };
}

// The page of the Chrome started with this profile. Chrome picks a free debugging port itself
// (--remote-debugging-port=0) and writes it into its profile. A port drawn at random was once drawn by
// two parts at the same time, and one of them silently checked the other one's browser.
export async function connectToChrome(profile) {
  for (let i = 0; i < 60; i++) {
    try {
      const port = readFileSync(join(profile, "DevToolsActivePort"), "utf8").split("\n")[0];
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return new WebSocket(page.webSocketDebuggerUrl);
    } catch {} // not started yet
    await new Promise((r) => setTimeout(r, 250));
  }
  return null;
}

// `node <script> <out-dir>` tests this working tree on an own server; `<url> <out-dir>` an existing one.
// `--part <name>` runs one part of the script (run_all.mjs runs them side by side); without it, all.
export async function serverFromArgs(script, { demo = false, parts = [] } = {}) {
  const args = process.argv.slice(2);
  let only = "";
  const at = args.indexOf("--part");
  if (at >= 0) [, only = "?"] = args.splice(at, 2);
  if (only && !parts.includes(only)) {
    console.error(`Unknown part "${only}". Parts of ${script}: ${parts.join(", ")}`);
    process.exit(2);
  }
  const wantsDemo = demo && args[0] === "--demo";
  if (wantsDemo) args.shift();
  const url = /^https?:\/\//.test(args[0] || "") ? args.shift() : "";
  const out = args[0];
  if (!out || args.length > 1 || (wantsDemo && url)) {
    console.error(`usage: node ${script} ${demo ? "[--demo] " : ""}[--part <name>] <out-dir>      own server, started and stopped here\n       node ${script} <base-url> <out-dir>  a server you started`);
    process.exit(2);
  }
  try {
    const server = url ? await assertSafeUrl(url) : wantsDemo ? await startStaticDemo() : await startApp();
    console.log(`Checking ${server.base} (${url ? "a server started elsewhere" : wantsDemo ? "public demo page built now" : "own server on a copy of the example project"})`);
    return { ...server, out, only, part: (name) => !only || only === name };
  } catch (err) {
    console.error(err.message);
    process.exit(2);
  }
}
