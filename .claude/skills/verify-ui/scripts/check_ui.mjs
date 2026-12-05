// Headless UI check for the Claimthinking Web Visualization Studio.
// Usage: node check_ui.mjs <base-url> <out-dir>
// Visits every nav view in light and dark theme, opens the Copilot drawer, and reports
// console errors, uncaught exceptions, HTTP >= 400 responses and horizontal overflow.
// Exit code 1 if anything was found. Needs Node >= 22 (global WebSocket) and Chrome/Chromium.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const [BASE, OUT] = process.argv.slice(2);
if (!BASE || !OUT) {
  console.error("usage: node check_ui.mjs <base-url> <out-dir>");
  process.exit(2);
}
mkdirSync(OUT, { recursive: true });

function findChrome() {
  if (process.env.CHROME && existsSync(process.env.CHROME)) return process.env.CHROME;
  const candidates = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ];
  const pw = join(homedir(), "Library/Caches/ms-playwright");
  if (existsSync(pw)) {
    for (const d of readdirSync(pw).filter((x) => x.startsWith("chromium-")).sort().reverse()) {
      candidates.push(join(pw, d, "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"));
    }
  }
  return candidates.find((c) => existsSync(c));
}

const chrome = findChrome();
if (!chrome) {
  console.error("No Chrome/Chromium found. Set CHROME=/path/to/chrome.");
  process.exit(2);
}
const port = 9300 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(OUT, "profile-"));
const proc = spawn(chrome, ["--headless=new", "--disable-gpu", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--window-size=1440,900", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let ws;
for (let i = 0; i < 60 && !ws; i++) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const page = list.find((t) => t.type === "page");
    if (page) ws = new WebSocket(page.webSocketDebuggerUrl);
  } catch {}
  if (!ws) await sleep(250);
}
if (!ws) {
  console.error("Could not connect to Chrome DevTools.");
  proc.kill();
  process.exit(2);
}
await new Promise((r) => ws.addEventListener("open", r));

let seq = 0;
const pending = new Map();
const problems = [];
let where = "load";
ws.addEventListener("message", (event) => {
  const m = JSON.parse(event.data);
  if (m.id && pending.has(m.id)) {
    pending.get(m.id)(m);
    pending.delete(m.id);
  }
  if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
    problems.push(`[${where}] console.error: ${m.params.args.map((a) => a.value ?? a.description).join(" ")}`);
  }
  if (m.method === "Runtime.exceptionThrown") {
    const d = m.params.exceptionDetails;
    problems.push(`[${where}] exception: ${d.exception?.description || d.text}`);
  }
  if (m.method === "Network.responseReceived" && m.params.response.status >= 400) {
    problems.push(`[${where}] HTTP ${m.params.response.status} ${m.params.response.url}`);
  }
});
const send = (method, params = {}) =>
  new Promise((resolve) => {
    const id = ++seq;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
const evaluate = async (expression) =>
  (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.result?.value;
const shot = async (name) => {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(OUT, `${name}.png`), Buffer.from(r.result.data, "base64"));
};
const overflowCheck = async () => {
  const over = await evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1");
  if (over) problems.push(`[${where}] horizontal overflow`);
};

await send("Runtime.enable");
await send("Network.enable");
await send("Page.enable");
await send("Page.navigate", { url: BASE });
await sleep(4000);

const views = (await evaluate(`[...document.querySelectorAll(".nav-tab[data-view]")].map((b) => b.dataset.view)`)) || [];
if (!views.length) problems.push("[load] no .nav-tab[data-view] buttons found");

for (const theme of ["light", "dark"]) {
  const current = await evaluate(`document.documentElement.getAttribute("data-theme") || localStorage.getItem("ct_theme") || "light"`);
  if (current !== theme) {
    await evaluate(`document.getElementById("themeToggleBtn") && document.getElementById("themeToggleBtn").click()`);
    await sleep(400);
  }
  for (const view of views) {
    where = `${theme}/${view}`;
    await evaluate(`document.querySelector('.nav-tab[data-view="${view}"]').click()`);
    await sleep(900);
    await overflowCheck();
    await shot(`${theme}-${view}`);
  }
  where = `${theme}/copilot`;
  await evaluate(`document.getElementById("copilotToggleBtn") && document.getElementById("copilotToggleBtn").click()`);
  await sleep(1200);
  await overflowCheck();
  await shot(`${theme}-copilot`);
  await evaluate(`document.getElementById("copilotCloseBtn") && document.getElementById("copilotCloseBtn").click()`);
  await sleep(300);
}

ws.close();
proc.kill();
console.log(`Checked ${views.length} views x 2 themes + Copilot drawer. Screenshots: ${OUT}`);
if (problems.length) {
  console.log(`PROBLEMS (${problems.length}):\n` + problems.join("\n"));
  process.exit(1);
}
console.log("No console errors, exceptions, HTTP errors or horizontal overflow.");
process.exit(0);
