// Headless UI check for the Claimthinking Web Visualization Studio.
// Usage: node check_ui.mjs <out-dir>  (own server, see own_server.mjs; or: <base-url> <out-dir>)
// Visits every nav view in light and dark theme, opens the Copilot drawer, and reports
// console errors, uncaught exceptions, HTTP >= 400 responses and horizontal overflow.
// Exit code 1 if anything was found. Needs Node >= 22 (global WebSocket) and Chrome/Chromium.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { homedir } from "node:os";
import { join } from "node:path";
import { connectToChrome, serverFromArgs, startApp } from "./own_server.mjs";

const { base: BASE, vault, out: OUT, ownsServer, only, part } = await serverFromArgs("check_ui.mjs", {
  parts: ["views-light", "views-dark", "home", "map", "notes", "work", "questions", "mcp", "places", "check"], // the blocks `if (part(...))` below
});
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
const profile = mkdtempSync(join(OUT, "profile-"));
const proc = spawn(chrome, [
  "--headless=new", "--disable-gpu", "--disable-renderer-backgrounding",
  "--disable-backgrounding-occluded-windows", "--disable-background-timer-throttling",
  "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--window-size=1440,900", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const ws = await connectToChrome(profile);
if (!ws) {
  console.error("Could not connect to Chrome DevTools.");
  proc.kill();
  process.exit(2);
}
await new Promise((r) => ws.addEventListener("open", r));

let seq = 0;
const pending = new Map();
const problems = [];
const eventHooks = [];
let where = "load";
ws.addEventListener("message", (event) => {
  const m = JSON.parse(event.data);
  for (const hook of eventHooks) hook(m);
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
  // The page itself asks nobody but the app (CT-B84): no fonts, scripts, statistics or services from outside.
  if (m.method === "Network.requestWillBeSent" && /^(https?|wss?):/.test(m.params.request.url) && new URL(m.params.request.url).hostname !== new URL(BASE).hostname) {
    problems.push(`[${where}] the page asked another address: ${m.params.request.url}`);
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
  // Page-level overflow misses content that sticks out of its own card (e.g. a long badge in a
  // narrow card's disclosure row), so also compare every visible element with its card's box.
  const escaped = await evaluate(`(() => {
    const out = [];
    document.querySelectorAll(".view.active .card, .view.active details.disclosure").forEach((box) => {
      const b = box.getBoundingClientRect();
      if (!b.width) return;
      box.querySelectorAll(".badge, summary > *, button, h3").forEach((el) => {
        const r = el.getBoundingClientRect();
        if (!r.width || el.closest(".hidden")) return;
        // A badge squeezed into a column too narrow for it wraps letter by letter.
        if (el.matches(".badge") && r.height > 44) out.push((el.id || el.textContent.trim().slice(0, 40)) + " badge is squeezed onto several lines");
        if (el.closest(".table-scroll, pre")) return;
        if (r.right > b.right + 1 || r.left < b.left - 1) out.push((el.id || el.textContent.trim().slice(0, 40)) + " sticks out of its card");
      });
    });
    return [...new Set(out)].slice(0, 10);
  })()`);
  for (const e of escaped || []) problems.push(`[${where}] ${e}`);
};

await send("Runtime.enable");
await send("Network.enable");
await send("Page.enable");
await send("Page.navigate", { url: BASE });
await send("Page.bringToFront");
await sleep(4000);
// Opening Ask AI would wake (load) a sleeping local model; this check never loads a model, so the
// setting is off for the run and is switched on only where the wake-up is answered with a canned reply.
await evaluate(`localStorage.setItem("ct-ai-autowake", "0")`);
// Hard guard: a real model load (many GB) fails the run. Only the busy-feedback section may ask for
// one, and there the request is answered with a canned reply and never reaches the app.
let modelLoadAnsweredHere = false;
eventHooks.push((m) => {
  if (m.method === "Network.requestWillBeSent" && /\/api\/ollama\/warmup/.test(m.params.request.url) && !modelLoadAnsweredHere) {
    problems.push(`[${where}] the page asked the app to load a local model (POST /api/ollama/warmup); verify-ui must never load one`);
  }
});

const views = (await evaluate(`[...document.querySelectorAll("section.view[id^='view-']")].map((s) => s.id.slice(5))`)) || []; // every view, also those only reachable from the Tools menu
if (!views.length) problems.push("[load] no views (section.view) found");

const expect = async (label, expr) => {
  const ok = await evaluate(expr);
  if (!ok) problems.push(`[interaction] ${label}`);
};
const expectEventually = async (label, expr) => {
  for (let attempt = 0; attempt < 30; attempt++) {
    if (await evaluate(expr)) return;
    await sleep(150);
  }
  problems.push(`[interaction] ${label}`);
};
const wordCounts = {};
const WORD_BUDGET = 150; // words above the fold, see "Information density" below

for (const theme of ["light", "dark"].filter((t) => part(`views-${t}`))) {
  await evaluate(`document.querySelector('#themeChoice [data-theme-choice="${theme}"]').click()`);
  await sleep(400);
  for (const view of views) {
    where = `${theme}/${view}`;
    await evaluate(`location.hash = "#${view}"`);
    await sleep(900);
    await overflowCheck();
    await shot(`${theme}-${view}`);
    // Also check what is hidden in accordions: open them all, check, close them again.
    where = `${theme}/${view}/opened`;
    await evaluate(`document.querySelectorAll(".view.active details:not([open])").forEach((d) => { d.dataset.ctOpened = "1"; d.open = true; })`);
    await sleep(300);
    await overflowCheck();
    await evaluate(`document.querySelectorAll("details[data-ct-opened]").forEach((d) => { d.open = false; delete d.dataset.ctOpened; })`);
  }
  where = `${theme}/copilot`;
  await evaluate(`document.getElementById("copilotToggleBtn") && document.getElementById("copilotToggleBtn").click()`);
  await sleep(1200);
  await overflowCheck();
  await shot(`${theme}-copilot`);
  await evaluate(`document.getElementById("copilotCloseBtn") && document.getElementById("copilotCloseBtn").click()`);
  await sleep(300);
}

// Every part below starts as after the walk through the views: dark theme, 1440 x 900. The blocks are
// not indented, so that the history of the checks inside them stays readable.
await evaluate(`document.querySelector('#themeChoice [data-theme-choice="dark"]').click()`);
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await sleep(400);

if (part("home")) {
// Information density (CLAUDE.md §4.1, CT-B18): count the words a first-time researcher sees on the
// first screen (1440 x 900, scrolled to the top, closed accordions and graph labels not counted).
// Budget: 150 words. Adults read English non-fiction silently at about 238 words per minute
// (Brysbaert 2019, J. Memory and Language 109, meta-analysis), so 150 words take about 40 seconds:
// the most a first screen may ask before the researcher can act. Views not reworked yet carry a
// higher cap that may only go down (they are listed as open work in CT-B18); never raise a cap.
const WORD_CAPS_NOT_REWORKED = { linter: 190, settings: 240 };
const countVisibleWords = `(() => {
  const root = document.querySelector(".view.active"); if (!root) return -1;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  let n = 0, node;
  while ((node = walker.nextNode())) {
    const el = node.parentElement;
    if (!el || el.closest("svg, script, style, .hidden, details:not([open]) > :not(summary)")) continue;
    if (el.checkVisibility && !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    range.selectNodeContents(node);
    const r = range.getBoundingClientRect();
    if (!r.width || r.top >= innerHeight || r.bottom <= 0) continue;
    n += node.textContent.split(/\\s+/).filter((t) => /[A-Za-z0-9]/.test(t)).length;
  }
  return n;
})()`;
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
for (const view of views) {
  where = `density/${view}`;
  await evaluate(`location.hash = "#${view}"`);
  await sleep(900);
  await evaluate(`window.scrollTo(0, 0)`);
  await sleep(150);
  const n = await evaluate(countVisibleWords);
  wordCounts[view] = n;
  const cap = WORD_CAPS_NOT_REWORKED[view] ?? WORD_BUDGET;
  if (n > cap) problems.push(`[${where}] ${n} visible words above the fold (budget ${cap}): move explanations into ⓘ or "Learn more"`);
}

// Home is one column: every block shares the same left and right edge, and the footer ends the page.
where = "layout/home-alignment";
await evaluate(`location.hash = "#home"`);
await sleep(900);
const homeEdges = await evaluate(`(() => {
  const out = [];
  document.querySelectorAll("#view-home .scrolly-hero, #view-home .scrolly-stage, #view-home .home-block").forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width) out.push([el.className.split(" ").slice(0, 2).join("."), Math.round(r.left), Math.round(r.right)]);
  });
  return out;
})()`);
if (!homeEdges || homeEdges.length < 4) problems.push(`[${where}] expected at least 4 home blocks, found ${homeEdges ? homeEdges.length : 0}`);
else for (const [name, l, r] of homeEdges) {
  if (Math.abs(l - homeEdges[0][1]) > 1 || Math.abs(r - homeEdges[0][2]) > 1) problems.push(`[${where}] ${name} spans ${l}-${r} px, not the shared column ${homeEdges[0][1]}-${homeEdges[0][2]} px`);
}
for (const hash of ["#home", "#ach", "#settings"]) {
  await evaluate(`location.hash = "${hash}"`);
  await sleep(700);
  await evaluate(`window.scrollTo(0, document.documentElement.scrollHeight)`);
  await sleep(300);
  const gap = await evaluate(`Math.round(document.documentElement.scrollHeight - (document.querySelector(".app-footer").getBoundingClientRect().bottom + scrollY))`);
  if (gap > 1) problems.push(`[layout/footer${hash}] ${gap} px of empty page below the footer`);
}
await evaluate(`window.scrollTo(0, 0)`);

// Interaction checks (CLAUDE.md §4.6-4.7): graph nodes are clickable and sync with the cards,
// hypotheses open as smart cards, terms open explanations, the reader numbers paragraphs.
where = "interaction/home-animation";
await evaluate('location.hash = "#home"; document.documentElement.dataset.theme = "light"');
await sleep(600);
await evaluate(`document.querySelector(".workflow-player").scrollIntoView({ block: "start" })`);
await expect("The animation waits for Play and shows the initial demo scene", `(() => {
  const stage = document.getElementById("workflowStage");
  return document.getElementById("workflowPlay").textContent === "Play animation" &&
    stage.dataset.scene === "0" && stage.textContent.includes("Drop files here") &&
    document.getElementById("workflowLabel").textContent.includes("45 seconds");
})()`);
let watchWorkflow = true;
const workflowWrites = [];
eventHooks.push((event) => {
  if (watchWorkflow && event.method === "Network.requestWillBeSent" &&
      ["POST", "PUT", "PATCH", "DELETE"].includes(event.params.request.method)) {
    workflowWrites.push(event.params.request.url);
  }
});
await evaluate(`document.getElementById("workflowPlay").click()`);
await expectEventually("A file moves into the upload area during playback", `(() => {
  const asset = document.querySelector('#workflowStage [data-workflow-motion="upload"]');
  const progress = document.getElementById("workflowProgress").value;
  return asset && progress > 1240 && progress < 1970 && Number(getComputedStyle(asset).opacity) > 0 &&
    getComputedStyle(asset).transform !== "matrix(1, 0, 0, 1, 0, 0)";
})()`);
await shot("interaction-workflow-upload");
await sleep(6400);
await expectEventually("The animation advances by itself and visibly types an unfinished hypothesis", `(() => {
  const field = document.querySelector('#workflowStage [data-workflow-type]');
  return document.getElementById("workflowStage").dataset.scene === "1" &&
    field?.textContent.length > 0 && field.textContent.length < field.dataset.workflowType.length;
})()`);
const paused = await evaluate(`(() => {
  document.getElementById("workflowPlay").click();
  return document.getElementById("workflowProgress").value;
})()`);
await sleep(400);
await expect("Pausing stops the playback clock", `document.getElementById("workflowPlay").textContent === "Resume animation" &&
  document.getElementById("workflowProgress").value === ${paused}`);
await shot("interaction-workflow-typing");
const typingPauses = await evaluate(`(() => {
  document.querySelector("#workflowChapters button:nth-child(2)").click();
  const field = document.querySelector("#workflowStage [data-workflow-type]");
  const play = document.getElementById("workflowPlay");
  const clock = document.getElementById("workflowProgress");
  const request = window.requestAnimationFrame;
  const cancel = window.cancelAnimationFrame;
  let frame;
  let previous = "";
  let lastChange = 0;
  let comma = 0;
  let period = 0;
  let jumped = false;
  // Drive the real playback UI with a controlled frame clock so scheduling jitter cannot hide a pause.
  window.requestAnimationFrame = (callback) => { frame = callback; return 1; };
  window.cancelAnimationFrame = () => {};
  try {
    const start = performance.now();
    play.click();
    frame(start - 2); // a frame stamped just before the click must not show the previous scene
    jumped = document.getElementById("workflowStage").dataset.scene !== "1";
    for (let time = 0; time <= 5200; time += 10) {
      frame(start + time);
      const text = field.textContent;
      if (text !== previous) {
        if (previous.endsWith(",")) comma = Math.max(comma, clock.value - lastChange);
        previous = text;
        lastChange = clock.value;
      }
      if (text === field.dataset.workflowType && !field.hasAttribute("data-typing")) {
        period = clock.value - lastChange;
        break;
      }
    }
    play.click();
  } finally {
    window.requestAnimationFrame = request;
    window.cancelAnimationFrame = cancel;
  }
  return { comma, period, jumped };
})()`);
if (typingPauses?.jumped) problems.push("[interaction/home-animation] Play jumped back to the previous scene");
if (!(typingPauses?.comma >= 140 && typingPauses.period >= 220 && typingPauses.period > typingPauses.comma)) {
  problems.push(`[interaction/home-animation] punctuation pauses: ${JSON.stringify(typingPauses)}`);
}
await evaluate(`document.querySelector("#workflowChapters button:last-child").click()`);
await expect("The final scene shows actual quote-check and hypothesis outcomes", `(() => {
  const stage = document.getElementById("workflowStage");
  return stage.dataset.scene === "4" && ["7 quotes verified word for word", "3 verified quotes",
    "Full replacement · refuted", "Replacement falls short · contested", "discount of 6 percent", "discount was 17 percent"].every((word) => stage.textContent.includes(word));
})()`);
watchWorkflow = false;
if (workflowWrites.length) problems.push("[interaction/home-animation] playback attempted to write to the server");
for (const width of [320, 390, 720]) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: true });
  await expect(`The animated player and controls fit at ${width}px`, `(() => {
    const player = document.querySelector(".workflow-player");
    const stage = document.getElementById("workflowStage");
    return player.scrollWidth <= player.clientWidth + 1 && stage.scrollWidth <= stage.clientWidth + 1 &&
      [...player.querySelectorAll("button:not([hidden])")].every((button) => button.getBoundingClientRect().height >= 38);
  })()`);
}
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await expectEventually("Reduced motion shows the outcome and the steps are readable without playback", `(() => {
  const stage = document.getElementById("workflowStage");
  if (stage.dataset.scene !== "4" || document.getElementById("workflowPlay").checkVisibility()) return false;
  document.querySelector("#workflowChapters button:nth-child(2)").click();
  const field = stage.querySelector("[data-workflow-type]");
  return field?.textContent === field?.dataset.workflowType;
})()`);
await send("Emulation.setEmulatedMedia", { features: [] });
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await evaluate(`window.scrollTo(0, 0)`);

where = "interaction/home-replay";
await evaluate('location.hash = "#home"; document.documentElement.dataset.theme = "light"');
await sleep(600);
await expect("Home replay is below the first screen", `document.getElementById("homeReplay").getBoundingClientRect().top > innerHeight`);
const scrollReplayStep = async (step) => {
  await evaluate(`(() => {
    const card = document.querySelector('[data-replay-step="${step}"]');
    scrollTo({ top: scrollY + card.getBoundingClientRect().top - 86, behavior: "instant" });
  })()`);
  await sleep(350);
};
for (const step of [0, 1, 2, 3, 1]) {
  await scrollReplayStep(step);
  await expectEventually(`Replay scroll selects step ${step + 1} from its top edge`, `document.getElementById("replaySticky").dataset.replayActive === "${step}"`);
}
await expect("The recorded AI step names the model, date and hardware", `(() => {
  const panel = document.getElementById("replaySticky");
  return ["Demo", "Fictional company", "AI synthesis", "qwen4:35b-a3b", "8 December 2026", "Apple M4 Pro"].every((word) => panel.textContent.includes(word));
})()`);
await shot("interaction-replay-ai");
await scrollReplayStep(3);
await expectEventually("The final evidence graph is separate from the recorded AI proposal", `(() => {
  const panel = document.getElementById("replaySticky");
  return panel.dataset.replayActive === "3" && !panel.querySelector(".replay-panel-meta [data-term='ai-synthesis']") &&
    Boolean(panel.querySelector('[data-replay-source="P-003"]'));
})()`);
await evaluate(`document.querySelector('#replaySticky [data-replay-node="C-104"]').focus()`);
await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", text: "\r", unmodifiedText: "\r", windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 36 });
await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 36 });
await expect("A replay node is selectable with the keyboard and highlights the corresponding item", `(() => {
  const panel = document.getElementById("replaySticky");
  return panel.querySelector('[data-replay-node="C-104"]').getAttribute("aria-pressed") === "true" &&
    panel.querySelector(".replay-selected-name").textContent.includes("Smaller discount");
})()`);
await shot("interaction-replay-result");
await evaluate(`document.querySelector("#replaySticky [data-replay-open]").click()`);
await expect("A selected quote opens word-for-word proof, page and fingerprint", `(() => {
  const body = document.getElementById("modalBody");
  return body.querySelector("blockquote")?.textContent.includes("discount of 6 percent") &&
    body.textContent.includes("discount was 17 percent") && body.textContent.includes("page 2") &&
    /[0-9a-f]{64}/.test(body.textContent);
})()`);
await evaluate(`document.querySelector('#modalBody [data-replay-document="demofreight_review2026"]')?.click()`);
await expect("The source action opens the archived page", `document.querySelector("#modalBody .replay-paper h3")?.textContent === "Page 2"`);
await evaluate(`document.querySelector('#modalBackdrop button[aria-label="Close"]').click()`);
await evaluate(`document.documentElement.dataset.theme = "dark"`);
await shot("dark-replay-result");
await evaluate(`document.documentElement.dataset.theme = "light"`);
for (const width of [320, 390, 720]) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: true });
  await sleep(200);
  await expect(`Replay fits at ${width}px, with all four inline graphs and their legends`, `(() => {
    const cards = [...document.querySelectorAll(".replay-step")];
    return cards.length === 4 && cards.every((card) =>
      card.textContent.includes("Demo") && card.textContent.includes("Fictional company") &&
      card.querySelector(".replay-legend").checkVisibility() && card.scrollWidth <= card.clientWidth + 1
    ) && document.documentElement.scrollWidth <= innerWidth + 1;
  })()`);
}
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 900, deviceScaleFactor: 1, mobile: true });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await evaluate(`document.querySelector(".replay-final").scrollIntoView({ block: "center" })`);
await sleep(350);
await expect("Reduced motion shows the complete final result without intermediate stages", `(() => {
  const visible = [...document.querySelectorAll(".replay-step")].filter((step) => step.checkVisibility());
  return visible.length === 1 && visible[0].matches(".replay-final") &&
    visible[0].querySelector(".replay-inline").checkVisibility() &&
    visible[0].textContent.includes("contested") && visible[0].textContent.includes("refuted");
})()`);
await shot("interaction-replay-reduced-390");
await send("Emulation.setEmulatedMedia", { features: [] });
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await evaluate(`window.scrollTo(0, 0)`);

// Comparison table (owner, 2026-12-06): capability and Claimthinking stay in place while the
// other tools scroll sideways, so our column is always visible next to each row.
where = "interaction/comparison";
await evaluate(`location.hash = "#home"`);
await sleep(800);
await evaluate(`document.getElementById("homeComparisonTable").scrollIntoView({ block: "center" })`);
await sleep(300);
await expect("the comparison is grouped and leads with working on the map", `(() => { const g = [...document.querySelectorAll("#homeComparisonTable .usp-group-name")].map((x) => x.textContent); return g.length >= 4 && /map/i.test(g[0]) && g[g.length - 1] === "Basics"; })()`);
await expect("Claimthinking is the second column of the comparison", `(() => { const th = document.querySelectorAll("#homeComparisonTable thead th"); return th.length > 3 && /Claimthinking/.test(th[1].textContent); })()`);
await evaluate(`(() => { const sc = document.getElementById("homeComparisonTable").parentElement; sc.style.maxWidth = "640px"; sc.scrollLeft = 10000; sc.dispatchEvent(new Event("scroll")); })()`);
await sleep(300);
await expect("capability and Claimthinking stay in place while the other tools scroll", `(() => { const sc = document.getElementById("homeComparisonTable").parentElement; const box = sc.getBoundingClientRect(); const a = document.querySelector("#homeComparisonTable thead .usp-stick-1").getBoundingClientRect(); const b = document.querySelector("#homeComparisonTable thead .usp-stick-2").getBoundingClientRect(); return sc.scrollLeft > 0 && Math.abs(a.left - box.left) < 2 && Math.abs(b.left - a.right) < 2; })()`);
await shot("interaction-comparison-scrolled");
await evaluate(`(() => { const sc = document.getElementById("homeComparisonTable").parentElement; sc.style.maxWidth = ""; sc.scrollLeft = 0; sc.dispatchEvent(new Event("scroll")); })()`);
}


// CT-B119: Home for business decisions, the Decide tabs, and German wording that leaves quotes alone.
if (part("home") && ownsServer) {
  where = "interaction/business-home";
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await evaluate(`localStorage.setItem("ct_space", "austria-bjr-erp")`);
  await send("Page.navigate", { url: `${BASE}?business=1#home` });
  await sleep(3000);
  const visible = (sel) => `(() => { const e = document.querySelector('${sel}'); return !!e && e.checkVisibility(); })()`;
  await expect("a business project opens the business Home", `document.getElementById("view-home").dataset.audience === "business" && ${visible('#homeHeroDecision')} && !${visible('#homeHeroGraphic')}`);
  await shot("home-business");
  await evaluate(`document.querySelector('[data-audience-choice="research"]').click()`);
  await sleep(300);
  await expect("the reader can switch to the research Home", `${visible('#homeHeroGraphic')} && !${visible('#homeHeroDecision')}`);
  await evaluate(`document.querySelector('[data-audience-choice="business"]').click()`);
  await sleep(300);
  await evaluate(`document.querySelector('.scrolly-step[data-step-idx="2"] [data-jump-view]').click()`);
  await sleep(700);
  await expect("the costs chapter opens the comparison tab", `location.hash === "#decide" && ${visible('#decideCbaCard')} && !${visible('#decideGovCard')}`);
  await expect("a business project says option, not hypothesis", `/Where the options stand/.test(document.getElementById("decide-overview").textContent)`);
  await evaluate(`document.querySelector('[data-lang-choice="de"]').click(); document.getElementById("topbarMenu").open = true`);
  await sleep(800);
  await expect("German reaches the decision cards", `/Kosten und Nutzen/.test(document.getElementById("decideCbaCard").textContent)`);
  await expect("the open menu is not cut off", `(() => { const r = document.querySelector(".topbar-menu-popover").getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })()`);
  await overflowCheck();
  await shot("decide-business-de");
  // A quote that happens to equal a menu word stays as it is.
  await evaluate(`(() => { const q = document.createElement("blockquote"); q.id = "wordingProbe"; q.textContent = "Settings"; document.body.append(q); const s = document.createElement("span"); s.id = "wordingProbe2"; s.textContent = "Settings"; document.body.append(s); })()`);
  await sleep(200);
  await expect("quotes are never reworded", `document.getElementById("wordingProbe").textContent === "Settings" && document.getElementById("wordingProbe2").textContent === "Einstellungen"`);
  await evaluate(`document.getElementById("wordingProbe").remove(); document.getElementById("wordingProbe2").remove(); document.getElementById("topbarMenu").open = false; document.querySelector('[data-lang-choice="en"]').click()`);
  await sleep(600);
  await expect("switching back to English restores the texts", `/Cost-benefit analysis/.test(document.getElementById("decideCbaCard").textContent) && document.querySelector('.nav-tab[data-view="settings"]').textContent.trim() === "Settings"`);
  await evaluate(`localStorage.removeItem("ct_space"); localStorage.removeItem("ct_audience")`);
}

if (part("map")) {
where = "interaction/consequence";
await evaluate(`location.hash = "#ach"`);
await sleep(800);
await evaluate(`document.querySelector('[data-subpanel="ach-consequence"]') && document.querySelector('[data-subpanel="ach-consequence"]').click()`);
await sleep(1500);
await expect("consequence graph has clickable nodes", `document.querySelectorAll("#consequenceSvg .cg-node").length > 1`);
await expect("consequence graph has a legend", `!!document.querySelector("#consequenceLegend [data-term]")`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#consequenceSvg .cg-node")].find((x) => x.dataset.cgKind === "claim"); if (g) g.dispatchEvent(new MouseEvent("click", { bubbles: true })); })()`);
await sleep(500);
await expect("clicking a claim node highlights its card", `!!document.querySelector("#consequenceDetailsBox .cg-card.is-selected")`);
await shot("interaction-consequence-selected");
where = "interaction/hypothesis-card";
await evaluate(`(() => { const t = [...document.querySelectorAll("#consequenceSvg .cg-node")].find((x) => x.dataset.cgNode === (document.getElementById("conseqTargetSelect") || {}).value); if (t) t.dispatchEvent(new MouseEvent("click", { bubbles: true })); })()`);
await sleep(1500);
await expect("clicking the central node opens the hypothesis card", `!!document.querySelector("#modalBody .hyp-card") && !document.getElementById("modalBackdrop").classList.contains("hidden")`);
await evaluate(`document.querySelector("#hcHistory") && (document.querySelector("#hcHistory").open = true)`);
await sleep(400);
await overflowCheck();
await shot("interaction-hypothesis-card");
where = "interaction/glossary";
await evaluate(`document.querySelector("#modalBody [data-term]") && document.querySelector("#modalBody [data-term]").click()`);
await sleep(400);
await expect("a term opens its explanation", `/Private|Proven|Claim|Falsification/i.test(document.getElementById("modalTitle").textContent)`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
where = "interaction/reader";
await evaluate(`(() => { const b = document.querySelector("#consequenceDetailsBox [data-open-doc]"); if (b) b.click(); })()`);
await sleep(1500);
await expect("reader numbers paragraphs for precise references", `document.querySelectorAll("#modalBody .para-num").length > 0`);
await expect("each paragraph has one menu instead of loose buttons", `(() => { const cards = document.querySelectorAll("#modalBody [data-para-idx]"); return cards.length > 0 && [...cards].every((c) => c.querySelectorAll("details.para-menu").length === 1); })()`);
await evaluate(`document.querySelector("#modalBody details.para-menu").open = true`);
await sleep(200);
await expect("the paragraph menu offers a new hypothesis, a quote, a basis and Ask AI", `(() => { const t = document.querySelector("#modalBody details.para-menu[open]").textContent; return /Start a new hypothesis here/.test(t) && /Quote it as evidence/.test(t) && /Mark as basis/.test(t) && /Ask AI/.test(t); })()`);
await shot("interaction-reader");
await evaluate(`document.querySelector("#modalBody details.para-menu[open] [data-new-hyp-para]").click()`);
await sleep(900);
await expect("Start a new hypothesis here opens the editor with the paragraph as its source", `!document.getElementById("hypEditorCard").classList.contains("hidden") && document.getElementById("modalBackdrop").classList.contains("hidden") && !!document.querySelector("#hypEditRefs .ref-row [data-ref-para]") && document.querySelector("#hypEditRefs .ref-row [data-ref-para]").value !== ""`);
await shot("interaction-reader-new-hypothesis");
await evaluate(`document.getElementById("hypEditCancelBtn").click()`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);

// File types and notes (CT-051, CT-052): the graph says what is stored, notes work on text and images.
where = "interaction/file-types";
await evaluate(`location.hash = "#constellation"`);
await sleep(1200);
await expect("every graph node can be reached with the keyboard", `(() => { const n = document.querySelectorAll("#constellationSvg .graph-node"); return n.length > 0 && [...n].every((g) => g.getAttribute("tabindex") === "0" && g.getAttribute("aria-label")); })()`);
await expect("document nodes show their file type (image = IMG, Markdown = MD)", `(() => { const tag = (id) => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === id); return g ? g.querySelector("text").textContent : ""; }; return tag("s42_lightcurve") === "IMG" && tag("vega2023") === "MD"; })()`);
await expect("the graph legend explains documents and notes", `!!document.querySelector(".graph-legend [data-term='document']") && !!document.querySelector(".graph-legend [data-term='annotation']")`);
// Graph overhaul (CT-053): nothing cut off inside nodes, legend below the map, halo selection,
// notes on and off, both arrangements, dragging remembered, second click opens the source.
where = "interaction/graph";
await expect("no node id is cut off inside its node", `[...document.querySelectorAll("#constellationSvg .graph-node")].every((g) => { const t = g.querySelector(".gn-id"); if (!t) return true; const shape = g.querySelector(".gn-shape"); const w = shape.getBBox().width; return t.getBBox().width <= w - 4; })`);
// Owner review 2026-12-06 (CT-B35): the map opens unhighlighted, one colour = one meaning,
// a neutral document icon in the legend, highlighting explained and always reversible.
await expect("the graph opens with nothing highlighted", `!document.getElementById("constellationSvg").classList.contains("has-selection") && document.getElementById("graphScopeLine").classList.contains("hidden") && !document.getElementById("inspectorEmpty").classList.contains("hidden")`);
await expect("the legend shows the document icon without a file-type tag and explains the tag", `(() => { const l = document.getElementById("graphLegend"); return !!l.querySelector(".gn-doc") && !l.querySelector(".gn-doc-tag") && /file type/.test(l.textContent); })()`);
await expect("notes are violet and nothing else on the map is", `(() => { const fill = (el) => el ? getComputedStyle(el).fill : ""; const note = fill(document.querySelector("#constellationSvg path.gn-note")); const others = [...document.querySelectorAll("#constellationSvg .gn-shape:not(.gn-note)")].map(fill); return /221, 214, 254/.test(note) && !others.some((f) => /221, 214, 254|124, 58, 237|245, 158, 11/.test(f)); })()`);
await expect("every hypothesis carries a status sign, not colour alone", `[...document.querySelectorAll("#constellationSvg .gn-hypothesis")].every((g) => !!g.querySelector(".gn-mark, .gn-untested, line"))`);
await expect("the legend is one short row; lines and marks fold out", `(() => { const l = document.getElementById("graphLegend"); const more = l.querySelector("details.legend-more"); return !!more && !more.open && l.querySelectorAll(":scope > .legend-row").length === 1; })()`);
await expect("the legend sits below the map, not on top of nodes", `(() => { const l = document.getElementById("graphLegend").getBoundingClientRect(), s = document.getElementById("constellationSvg").getBoundingClientRect(); return l.height > 0 && l.top >= s.bottom - 1; })()`);
await evaluate(`document.getElementById("graphFullscreenBtn").click()`);
await sleep(500);
await expect("full screen offers the Show menu and marks the active arrangement", `(() => { const bar = document.querySelector(".graph-fs-bar"); return !!bar.querySelector(".graph-show-menu") && bar.querySelector('[data-fs-arrange="' + (localStorage.getItem("ct-graph-arrange") || "hypotheses") + '"]').getAttribute("aria-pressed") === "true"; })()`);
await expect("Full screen fills the window with the map, its bar and the legend", `(() => { const r = document.getElementById("graphContainer").getBoundingClientRect(); const bar = document.querySelector(".graph-fs-bar").getBoundingClientRect(); return r.width >= innerWidth - 2 && r.height >= innerHeight - 2 && bar.height > 0 && document.getElementById("constellationSvg").getBoundingClientRect().height > innerHeight * 0.5; })()`);
await shot("interaction-graph-fullscreen");
await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await sleep(400);
await expect("Esc leaves full screen", `!document.getElementById("graphContainer").classList.contains("is-expanded")`);
await expect("the Show menu returns to the toolbar after full screen", `!!document.querySelector(".view-toolbar .graph-show-menu")`);
await expect("notes are drawn as nodes", `document.querySelectorAll("#constellationSvg .gn-note").length >= 3`);
await evaluate(`(() => { const t = document.getElementById("showNotesToggle"); t.checked = false; t.dispatchEvent(new Event("change")); })()`);
await sleep(300);
await expect("the Show menu hides notes", `document.querySelectorAll("#constellationSvg .gn-note").length === 0`);
await evaluate(`(() => { const t = document.getElementById("showNotesToggle"); t.checked = true; t.dispatchEvent(new Event("change")); })()`);
await sleep(300);
await expect("untested hypotheses are grey with a dashed ring", `(() => { const g = [...document.querySelectorAll("#constellationSvg .gn-hypothesis")].find((x) => x.dataset.nodeId === "H-004"); return !!g && !!g.querySelector(".gn-untested") && g.querySelector(".gn-shape").getAttribute("fill") === "#64748b"; })()`);
const centreGap = `(() => { const box = document.getElementById("constellationSvg").viewBox.baseVal; const cx = box.width / 2, cy = box.height / 2; const mean = (cls) => { const n = [...document.querySelectorAll("#constellationSvg ." + cls)].map((g) => { const m = /translate\\(([-\\d.]+), ([-\\d.]+)\\)/.exec(g.getAttribute("transform")); return Math.hypot(m[1] - cx, m[2] - cy); }); return n.reduce((a, b) => a + b, 0) / n.length; }; return mean("gn-paper") - mean("gn-hypothesis"); })()`;
await evaluate(`document.querySelector('#graphArrangeGroup [data-arrange="documents"]').click()`);
await sleep(500);
await expect("Documents in the middle puts documents nearer the centre than hypotheses", `${centreGap} < 0`);
await shot("interaction-graph-documents-middle");
await evaluate(`document.querySelector('#graphArrangeGroup [data-arrange="hypotheses"]').click()`);
await sleep(500);
await expect("Hypotheses in the middle puts hypotheses nearer the centre", `${centreGap} > 0`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-002"); const r = g.getBoundingClientRect(); const x = r.left + r.width / 2, y = r.top + r.height / 2; const svg = document.getElementById("constellationSvg"); const opt = (cx, cy) => ({ bubbles: true, clientX: cx, clientY: cy, pointerId: 7, button: 0 }); g.querySelector(".gn-shape").dispatchEvent(new PointerEvent("pointerdown", opt(x, y))); svg.dispatchEvent(new PointerEvent("pointermove", opt(x + 40, y + 30))); svg.dispatchEvent(new PointerEvent("pointermove", opt(x + 80, y + 60))); svg.dispatchEvent(new PointerEvent("pointerup", opt(x + 80, y + 60))); })()`);
await sleep(400);
await expect("a dragged node keeps its new place after reloading the data", `Object.keys(localStorage).filter((k) => k.startsWith("ct-graph-pos:") && k.endsWith(":hypotheses")).some((k) => Object.keys(JSON.parse(localStorage.getItem(k) || "{}")).includes("H-002"))`);
await evaluate(`document.getElementById("resetLayoutBtn").click()`);
await sleep(300);
await evaluate(`(() => { document.getElementById("modalBackdrop").classList.add("hidden"); const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-001"); g.focus(); if (!g.classList.contains("is-selected")) g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(400);
const themeNow = async () => (await evaluate(`document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light"`));
await expect("the selected node shows a visible halo", `(() => { const h = document.querySelector("#constellationSvg .graph-node.is-selected .gn-halo"); if (!h) return false; const st = getComputedStyle(h).stroke; return st && st !== "none" && !/rgba\\(0, 0, 0, 0\\)|transparent/.test(st); })()`);
await expect("nodes not linked to the selection step back", `document.getElementById("constellationSvg").classList.contains("has-selection") && [...document.querySelectorAll("#constellationSvg .graph-node:not(.is-near)")].length > 0`);
await shot(`interaction-graph-selected-${await themeNow()}`);
await evaluate(`(() => { const dark = document.documentElement.getAttribute("data-theme") === "dark"; document.querySelector('#themeChoice [data-theme-choice="' + (dark ? "light" : "dark") + '"]').click(); })()`);
await sleep(400);
await expect("the halo stays visible after switching the theme", `(() => { const h = document.querySelector("#constellationSvg .graph-node.is-selected .gn-halo"); const st = h && getComputedStyle(h).stroke; return !!st && st !== "none" && !/rgba\\(0, 0, 0, 0\\)|transparent|rgb\\(0, 0, 0\\)/.test(st); })()`);
await shot(`interaction-graph-selected-${await themeNow()}`);
await evaluate(`(() => { const dark = document.documentElement.getAttribute("data-theme") === "dark"; document.querySelector('#themeChoice [data-theme-choice="' + (dark ? "light" : "dark") + '"]').click(); })()`);
await sleep(300);
// Highlight is explained and reversible (CT-B35). Select H-001 again in case the theme switch re-rendered.
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-001"); if (!g.classList.contains("is-selected")) { g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); } })()`);
await sleep(300);
await expect("a line says why things are faded and offers the whole map", `(() => { const b = document.getElementById("graphScopeLine"); return !b.classList.contains("hidden") && /Highlight/.test(b.textContent) && /H-001/.test(b.textContent) && !!document.getElementById("graphShowAllBtn"); })()`);
await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await sleep(300);
await expect("Esc clears the highlight", `!document.getElementById("constellationSvg").classList.contains("has-selection") && document.getElementById("graphScopeLine").classList.contains("hidden")`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-001"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(300);
await evaluate(`(() => { const svg = document.getElementById("constellationSvg"); const r = svg.getBoundingClientRect(); let free = null; for (let y = r.top + 8; y < r.bottom - 8 && !free; y += 12) for (let x = r.left + 8; x < r.right - 8; x += 12) { if (document.elementFromPoint(x, y) === svg) { free = [x, y]; break; } } if (!free) return; const o = { bubbles: true, clientX: free[0], clientY: free[1], pointerId: 9, button: 0 }; svg.dispatchEvent(new PointerEvent("pointerdown", o)); svg.dispatchEvent(new PointerEvent("pointerup", o)); })()`);
await sleep(300);
await expect("a click on empty space clears the highlight", `!document.getElementById("constellationSvg").classList.contains("has-selection")`);
await evaluate(`(() => { const s = document.getElementById("focusHypSelect"); s.value = "H-002"; s.dispatchEvent(new Event("change")); })()`);
await sleep(300);
await expect("a filter is named as a filter, with one click back", `/Filter/.test(document.getElementById("graphScopeLine").textContent) && !/Highlight/.test(document.getElementById("graphScopeLine").textContent)`);
await shot("interaction-graph-filtered");
await evaluate(`document.getElementById("graphShowAllBtn").click()`);
await sleep(300);
await expect("Show whole map removes the filter", `document.getElementById("focusHypSelect").value === "ALL" && document.getElementById("graphScopeLine").classList.contains("hidden")`);
// Links as things of their own (CT-B38, first part) and the name "Evidence Map" (owner, 2026-12-06).
where = "interaction/links";
await expect("step 3 is called Evidence Map, in the menu and in full screen", `[...document.querySelectorAll(".nav-tab")].some((b) => b.dataset.view === "constellation" && /Evidence Map/.test(b.textContent)) && /Evidence Map/.test(document.querySelector(".graph-fs-title").textContent) && !/Explore Graph/.test(document.body.innerText)`);
await expect("every link has a wide invisible hit line", `(() => { const e = document.querySelectorAll("#constellationSvg .graph-edge"); const h = document.querySelectorAll("#constellationSvg .ge-hit"); return e.length > 0 && h.length === e.length && [...h].every((x) => parseFloat(getComputedStyle(x).strokeWidth) >= 12); })()`);
await expect("links are not keyboard stops while nothing is selected", `document.querySelectorAll("#constellationSvg .ge-hit-top").length === 0`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-001"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(300);
await expect("the selected node's links become wider and follow it for Tab", `(() => { const tops = [...document.querySelectorAll("#constellationSvg .ge-hit-top")]; const node = document.querySelector("#constellationSvg .graph-node.is-selected"); const wide = [...document.querySelectorAll("#constellationSvg .graph-edge.is-near .ge")].every((l) => parseFloat(l.getAttribute("stroke-width")) >= 2.4); return tops.length > 0 && tops.every((t) => t.getAttribute("tabindex") === "0" && /^Link: /.test(t.getAttribute("aria-label"))) && node && node.nextElementSibling && node.nextElementSibling.classList.contains("ge-hit-layer") && wide; })()`);
await expect("the based-on line from H-001 to vega2023 is reachable", `[...document.querySelectorAll("#constellationSvg .ge-hit-top")].some((t) => t.dataset.edgeKey === "based_on|H-001|vega2023")`);
// Click a quote link of H-001 with the pointer, at a point of the line that nothing covers.
const clickLink = (pattern) => `(() => { const re = new RegExp(${JSON.stringify(pattern)}); const hit = [...document.querySelectorAll("#constellationSvg .ge-hit")].find((x) => re.test(x.dataset.edgeKey)); if (!hit) return "no link"; const svg = document.getElementById("constellationSvg"); const m = svg.getScreenCTM(); const p = (t) => { const pt = svg.createSVGPoint(); pt.x = +hit.getAttribute("x1") + (hit.getAttribute("x2") - hit.getAttribute("x1")) * t; pt.y = +hit.getAttribute("y1") + (hit.getAttribute("y2") - hit.getAttribute("y1")) * t; return pt.matrixTransform(m); }; for (const t of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8]) { const q = p(t); const el = document.elementFromPoint(q.x, q.y); const link = el && el.closest && el.closest("[data-edge-key]"); if (link && link.dataset.edgeKey === hit.dataset.edgeKey) { const o = { bubbles: true, clientX: q.x, clientY: q.y, pointerId: 11, button: 0 }; el.dispatchEvent(new PointerEvent("pointerdown", o)); el.dispatchEvent(new PointerEvent("pointerup", o)); return hit.dataset.edgeKey; } } return "covered"; })()`;
const quoteLink = await evaluate(clickLink("^(supports|contradicts)\\|C-[^|]+\\|H-001$"));
await sleep(400);
await expect(`a click on the line selects the link (${quoteLink})`, `/^(supports|contradicts)\\|C-/.test(${JSON.stringify(String(quoteLink))}) && document.getElementById("constellationSvg").classList.contains("has-selection") && !!document.querySelector("#constellationSvg .graph-edge.is-selected .ge-halo") && !document.querySelector("#constellationSvg .graph-node.is-selected")`);
await expect("the link card names type, ends, basis quote with page, review and privacy", `(() => { const c = document.querySelector("#inspectorContent .relation-card"); if (!c) return false; const t = c.textContent; return /From/.test(t) && /To/.test(t) && /H-001/.test(t) && !!c.querySelector(".quote-box") && /page \\d+/.test(t) && /Reviewed/.test(t) && /Privacy/.test(t) && /TLP:/.test(t) && !!c.querySelector("[data-term='relation']") && c.querySelectorAll(".badge").length === 1; })()`);
await expect("the highlight line names the link", `/Highlight:.*link/.test(document.getElementById("graphScopeLine").textContent)`);
await shot(`interaction-graph-link-selected-${await themeNow()}`);
const linkDoc = await evaluate(`(() => { const t = [...document.querySelectorAll("#constellationSvg .ge-hit title")].find((x) => x.parentNode.dataset.edgeKey === ${JSON.stringify(String(quoteLink))}); const m = t && /· (\\S+), page \\d+/.exec(t.textContent); return m ? m[1] : ""; })()`);
const second = await evaluate(clickLink("^" + String(quoteLink).replace(/[|]/g, "\\|") + "$"));
await sleep(1500);
await expect(`a second click on the link opens the quoted page in the reader (${linkDoc}, ${second})`, `${JSON.stringify(String(second))} === ${JSON.stringify(String(quoteLink))} && !!${JSON.stringify(String(linkDoc))} && !document.getElementById("modalBackdrop").classList.contains("hidden") && document.getElementById("modalTitle").textContent.includes(${JSON.stringify(String(linkDoc))})`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await sleep(300);
await expect("Esc clears a selected link", `!document.getElementById("constellationSvg").classList.contains("has-selection") && !document.querySelector("#constellationSvg .graph-edge.is-selected") && !document.getElementById("inspectorEmpty").classList.contains("hidden")`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "H-001"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); const t = [...document.querySelectorAll("#constellationSvg .ge-hit-top")].find((x) => x.dataset.edgeKey === "based_on|H-001|vega2023"); t.focus(); t.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(400);
await expect("Enter on a focused link selects it and keeps the focus on it", `(() => { const a = document.activeElement; return !!a && a.dataset && a.dataset.edgeKey === "based_on|H-001|vega2023" && a.getAttribute("aria-pressed") === "true"; })()`);
await expect("a based-on card lists page and paragraph with the archived text", `(() => { const c = document.querySelector("#inspectorContent .relation-card"); return !!c && /page 3, paragraph 1/.test(c.textContent) && /text from the archived page/.test(c.textContent) && !!c.querySelector(".hc-excerpt"); })()`);
await shot("interaction-graph-link-based-on");
await evaluate(`document.getElementById("graphShowAllBtn").click()`);
await sleep(300);
await expect("Show whole map clears a selected link", `!document.getElementById("constellationSvg").classList.contains("has-selection") && document.getElementById("graphScopeLine").classList.contains("hidden")`);
where = "interaction/graph";
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "vega2023"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(400);
await expect("clicking a document shows its summary and the hypotheses it is used for", `/Summary|No summary yet/.test(document.getElementById("inspectorContent").textContent) && !!document.querySelector("#inspectorContent [data-hyp-card]")`);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "vega2023"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(1500);
await expect("a second click on the selected document opens it in the reader", `!document.getElementById("modalBackdrop").classList.contains("hidden") && /vega2023/.test(document.getElementById("modalTitle").textContent)`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
where = "interaction/file-types";
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "s42_lightcurve"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(400);
await expect("Enter on a focused node selects it and lists its notes", `/IMG/.test(document.getElementById("inspectorContent").textContent) && document.querySelectorAll("#inspectorContent .note-list li").length >= 2`);
await shot("interaction-graph-file-types");
// Help and About (owner decision 2026-12-06): plain "Help" label, About reached from the footer.
where = "interaction/about";
await expect("the Help tab says Help without a symbol", `[...document.querySelectorAll(".nav-tab")].some((b) => b.dataset.view === "help" && b.textContent.trim() === "Help")`);
await evaluate(`document.querySelector('.app-footer [data-goto-view="about"]').click()`);
await sleep(600);
await expect("the footer About link opens About with who we are and this project", `document.getElementById("view-about").classList.contains("active") && /Who we are/.test(document.getElementById("view-about").textContent) && /About this project/.test(document.getElementById("view-about").textContent)`);
await shot("interaction-about");
await evaluate(`location.hash = "#constellation"`);
await sleep(900);
await expect("the Tools menu always offers Restart the app when the app runs from its source folder", `!document.getElementById("appRestartMenu").classList.contains("hidden") && /Restart the app/.test(document.getElementById("appRestartMenuBtn").textContent)`);
// Newer code on disk than in the running app (CT-B27): the page says so and offers a restart.
where = "interaction/app-update";
await evaluate(`(() => { window.__realFetch = window.__realFetch || window.fetch; window.fetch = (u, o) => String(u).includes("/api/health") ? Promise.resolve(new Response(JSON.stringify({ ok: true, code: { started_at: "2026-12-05T11:35:00Z", code_outdated: true, commit_loaded: "6a083d3aaaaa", commit_on_disk: "253c763bbbbb", dev_mode: true, can_restart: true } }), { status: 200, headers: { "Content-Type": "application/json" } })) : window.__realFetch(u, o); sessionStorage.removeItem("ct-update-dismissed"); return window.ctCheckAppVersion(true); })()`);
await sleep(300);
await expect("an outdated app is named in a banner with a Restart button", `!document.getElementById("appUpdateBanner").classList.contains("hidden") && !document.getElementById("appRestartBtn").classList.contains("hidden") && /older code/.test(document.getElementById("appUpdateText").textContent)`);
await shot("interaction-app-update");
await evaluate(`(() => { window.fetch = (u, o) => String(u).includes("/api/health") ? Promise.resolve(new Response("{}", { status: 404 })) : window.__realFetch(u, o); return window.ctCheckAppVersion(true); })()`);
await sleep(300);
await expect("an app without a version check is named as older, with the terminal command instead of a button", `!document.getElementById("appUpdateBanner").classList.contains("hidden") && document.getElementById("appRestartBtn").classList.contains("hidden") && document.getElementById("appRestartHelp").open`);
await evaluate(`(() => { window.fetch = window.__realFetch; document.getElementById("appUpdateCloseBtn").click(); })()`);
await expect("the banner can be hidden", `document.getElementById("appUpdateBanner").classList.contains("hidden")`);
}

if (part("notes")) {
where = "interaction/image-notes";
await evaluate(`location.hash = "#constellation"`);
await sleep(1200);
await evaluate(`(() => { const g = [...document.querySelectorAll("#constellationSvg .graph-node")].find((x) => x.dataset.nodeId === "s42_lightcurve"); g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(400);
await evaluate(`document.querySelector("#inspectorContent [data-open-doc]").click()`);
await sleep(1500);
await expect("an image document opens as an image with its note boxes", `(() => { const img = document.querySelector("#modalBody .image-stage img"); return !!img && img.complete && img.naturalWidth > 0 && document.querySelectorAll("#modalBody .note-box").length >= 1; })()`);
await evaluate(`(() => { const o = document.querySelector("#modalBody [data-image-overlay]"); const r = o.getBoundingClientRect(); const ev = (type, fx, fy) => o.dispatchEvent(new PointerEvent(type, { bubbles: true, button: 0, pointerId: 7, clientX: r.left + r.width * fx, clientY: r.top + r.height * fy })); ev("pointerdown", 0.05, 0.05); ev("pointermove", 0.2, 0.25); ev("pointerup", 0.2, 0.25); })()`);
await sleep(400);
await expect("dragging a box on the image opens the note form for that region", `(() => { const b = document.querySelector("#modalBody [data-note-form-box]"); return !!b && !b.classList.contains("hidden") && /box you drew/.test(b.textContent) && !!document.querySelector("#modalBody .note-box.is-pending"); })()`);
await shot("interaction-image-note-form");
await evaluate(`document.querySelector("#modalBody .note-box[data-note-open]").click()`);
await sleep(400);
await expect("clicking a box shows its note", `(() => { const p = document.querySelector("#modalBody [data-note-panel]"); return !!p && !p.classList.contains("hidden") && /flat bottom/.test(p.textContent); })()`);
await overflowCheck();
await shot("interaction-image-note");
where = "interaction/text-notes";
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); location.hash = "#dms"`);
await sleep(900);
await evaluate(`document.querySelector("#dmsTable [data-open-doc='vega2023']").click()`);
await sleep(1200);
await evaluate(`(() => { const b = [...document.querySelectorAll("#modalBody [data-doc-pg]")].find((x) => x.dataset.docPg === "3"); if (b) b.click(); })()`);
await sleep(1200);
await expect("a note on a paragraph shows next to that paragraph", `!!document.querySelector("#modalBody [data-para-idx='0'] [data-note-open='A-003']")`);
await evaluate(`document.querySelector("#modalBody details.para-menu").open = true`);
await sleep(200);
await expect("the paragraph menu offers Add a note", `/Add a note/.test(document.querySelector("#modalBody details.para-menu[open]").textContent)`);
await evaluate(`document.querySelector("#modalBody details.para-menu[open] [data-note-para]").click()`);
await sleep(400);
await expect("Add a note opens the note form for that paragraph", `(() => { const b = document.querySelector("#modalBody [data-note-form-box]"); return !!b && !b.classList.contains("hidden") && /paragraph 1/.test(b.textContent); })()`);
await shot("interaction-text-note-form");
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);

// CT-B42: place a hypothesis in a document by dragging it (pointer events) or with the keyboard,
// with busy feedback while saving, Undo in the toast, and Esc cancelling without closing the reader.
where = "interaction/place-hypothesis";
const PLACE_HOLD = 1200;
const openVegaPage3 = async () => {
  await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); document.querySelector("#dmsTable [data-open-doc='vega2023']").click()`);
  await sleep(1200);
  await evaluate(`(() => { const b = [...document.querySelectorAll("#modalBody [data-doc-pg]")].find((x) => x.dataset.docPg === "3"); if (b) b.click(); })()`);
  await sleep(1200);
};
await openVegaPage3();
await expect("the reader offers a tray of hypotheses to place", `document.querySelectorAll("#modalBody [data-place-tray] [data-place-hyp]").length >= 2`);
await expect("paragraphs, the page heading and the title are places", `!!document.querySelector("#modalBody [data-place-target='paragraph']") && !!document.querySelector("#modalBody [data-place-target='page']") && !!document.querySelector("#modalBody [data-place-target='document']")`);
await expect("before placing, H-003 does not point at paragraph 1", `!document.querySelector("#modalBody [data-para-idx='0'] .ref-badge[data-hyp-card='H-003']")`);
eventHooks.push((m) => {
  if (m.method !== "Fetch.requestPaused" || !/\/api\/hypotheses\/add_ref/.test(m.params.request.url)) return;
  setTimeout(() => send("Fetch.continueRequest", { requestId: m.params.requestId }), PLACE_HOLD);
});
await send("Fetch.enable", { patterns: [{ urlPattern: "*/api/hypotheses/add_ref*" }] });
await evaluate(`document.querySelector("#modalBody [data-para-idx='0']").scrollIntoView({ block: "center" })`);
await sleep(300);
await evaluate(`(() => {
  const chip = document.querySelector("#modalBody [data-place-hyp='H-003']");
  const c = chip.getBoundingClientRect();
  const ev = (el, type, x, y) => el.dispatchEvent(new PointerEvent(type, { bubbles: true, button: 0, buttons: 1, pointerId: 9, clientX: x, clientY: y }));
  ev(chip, "pointerdown", c.left + 10, c.top + 10);
  ev(chip, "pointermove", c.left + 40, c.top + 30);
  const t = document.querySelector("#modalBody [data-para-idx='0']").getBoundingClientRect();
  ev(document.body, "pointermove", t.left + t.width / 2, t.top + t.height / 2);
  window.__ctDragState = { placing: document.getElementById("modalBody").classList.contains("is-dragging"), over: document.querySelector("#modalBody [data-para-idx='0']").classList.contains("is-drop-over"), ghost: !!document.querySelector(".place-ghost") };
})()`);
await expect("while dragging, the places are marked and the paragraph under the pointer is highlighted", `window.__ctDragState.placing && window.__ctDragState.over && window.__ctDragState.ghost`);
await shot("interaction-place-dragging");
await evaluate(`(() => { const t = document.querySelector("#modalBody [data-para-idx='0']").getBoundingClientRect(); document.body.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, button: 0, pointerId: 9, clientX: t.left + t.width / 2, clientY: t.top + t.height / 2 })); })()`);
await sleep(250);
await expect("while saving, the dragged hypothesis shows it is busy", `(() => { const c = document.querySelector("#modalBody [data-place-hyp='H-003']"); return !!c && c.getAttribute("aria-busy") === "true" && /Saving/.test(c.textContent) && !document.querySelector(".place-ghost"); })()`);
await sleep(PLACE_HOLD + 1500);
await send("Fetch.disable");
await expect("after the drop, paragraph 1 lists H-003", `!!document.querySelector("#modalBody [data-para-idx='0'] .ref-badge[data-hyp-card='H-003']")`);
await expect("the toast confirms the place and offers Undo", `(() => { const t = [...document.querySelectorAll("#toastRegion .toast")].find((x) => /H-003 now points to vega2023, page 3, paragraph 1/.test(x.textContent)); return !!t && /Undo/.test(t.querySelector("button")?.textContent || ""); })()`);
await expect("the map draws a based-on line from H-003 to the document", `[...document.querySelectorAll("#constellationSvg .ge-hit title")].some((t) => t.parentNode.dataset.edgeKey === "based_on|H-003|vega2023" && /^H-003 based on vega2023 · page 3, paragraph 1/.test(t.textContent))`);
await shot("interaction-place-dropped");
await evaluate(`[...document.querySelectorAll("#toastRegion .toast")].find((x) => /H-003 now points/.test(x.textContent)).querySelector("button").click()`);
await sleep(1800);
await expect("Undo removes the reference again", `!document.querySelector("#modalBody [data-para-idx='0'] .ref-badge[data-hyp-card='H-003']") && [...document.querySelectorAll("#toastRegion .toast")].some((x) => /Undone: H-003/.test(x.textContent))`);
// Keyboard path: Enter on a chip picks it up and moves focus to the first place; Esc cancels and
// keeps the reader open; Enter on the page heading places it there.
await evaluate(`document.querySelector("#modalBody [data-place-hyp='H-002']").focus(); document.querySelector("#modalBody [data-place-hyp='H-002']").click()`);
await sleep(200);
await expect("Enter on a hypothesis picks it up and moves focus to a place", `document.getElementById("modalBody").classList.contains("is-placing") && !!document.activeElement.closest("[data-place-target]") && /picked up/.test(document.querySelector("#modalBody [data-place-status]").textContent)`);
await shot("interaction-place-picked");
await evaluate(`document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await sleep(200);
await expect("Esc cancels placing and keeps the reader open", `!document.getElementById("modalBody").classList.contains("is-placing") && !document.getElementById("modalBackdrop").classList.contains("hidden") && document.activeElement === document.querySelector("#modalBody [data-place-hyp='H-002']")`);
await evaluate(`document.querySelector("#modalBody [data-place-hyp='H-002']").click()`);
await sleep(150);
await evaluate(`(() => { const t = document.querySelector("#modalBody [data-place-target='page']"); t.focus(); t.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`);
await sleep(1800);
await expect("Enter on the page heading bases H-002 on the whole page", `/Hypotheses based on this page/.test(document.getElementById("modalBody").textContent) && !!document.querySelector("#modalBody .reader-help .ref-badge[data-hyp-card='H-002']")`);
await evaluate(`document.querySelector("#modalBody [data-place-hyp='H-002']").click()`);
await sleep(150);
await evaluate(`document.querySelector("#modalBody [data-place-target='page']").click()`);
await sleep(1500);
await expect("placing the same hypothesis on the same place again changes nothing and says so", `[...document.querySelectorAll("#toastRegion .toast")].some((x) => /H-002 already points to vega2023, page 3. Nothing changed/.test(x.textContent))`);
await evaluate(`(() => { const t = [...document.querySelectorAll("#toastRegion .toast")].find((x) => /H-002 now points/.test(x.textContent)); if (t) t.querySelector("button").click(); })()`);
await sleep(1500);
await overflowCheck();
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);

// The demo PDF (CT-B35 item 4): a generated, fictional 14-page PDF with a text layer, so the reader
// shows the page pager and placing a hypothesis can be tried in "Split: PDF + Passages".
where = "interaction/demo-pdf";
await evaluate(`document.querySelector("#dmsTable [data-open-doc='s42_campaign2026']").click()`);
await sleep(3000);
await expect("the demo PDF opens in Split: PDF + Passages", `!!document.querySelector("#modalBody [data-rmode='split'].active") && !!document.querySelector("#modalBody [data-pdf-stage]") && !!document.querySelector("#modalBody .reader-passages-pane")`);
await expectEventually("the PDF page is drawn with a selectable text layer", `!!document.querySelector("#modalBody [data-pdf-stage] canvas") && /Fictional Demo Report|Fictional demo document/.test(document.querySelector("#modalBody [data-pdf-stage] .textLayer")?.textContent || "")`);
await expect("14 pages get the pager: Previous, Next, a gap and Go to page", `(() => { const nav = document.querySelector("#modalBody nav.doc-pager"); if (!nav) return false; const inp = nav.querySelector(".doc-page-input"); return /Previous/.test(nav.textContent) && /Next/.test(nav.textContent) && !!nav.querySelector(".doc-page-gap") && inp && inp.max === "14"; })()`);
await evaluate(`(() => { const b = [...document.querySelectorAll("#modalBody nav.doc-pager button")].find((x) => /Next/.test(x.textContent)); b.click(); })()`);
await sleep(2000);
await expect("Next goes to page 2", `/page 2/.test(document.getElementById("modalTitle").textContent) && /1\\. Why this campaign/.test(document.querySelector("#modalBody .reader-passages-pane").textContent)`);
await evaluate(`(() => { const i = document.querySelector("#modalBody .doc-page-input"); i.value = "11"; i.dispatchEvent(new Event("change")); })()`);
await sleep(2500);
await expect("Go to page 11 shows page 11 with its quoted claim", `/page 11/.test(document.getElementById("modalTitle").textContent) && /No rotational modulation larger than 0\\.05 percent/.test(document.querySelector("#modalBody .reader-passages-pane").textContent) && /C-010/.test(document.getElementById("modalBody").textContent)`);
await shot("interaction-demo-pdf-page11");
await evaluate(`(() => { const c = document.querySelector("#modalBody [data-place-hyp='H-003']"); c.focus(); c.click(); })()`);
await sleep(200);
await evaluate(`(() => { const t = document.querySelector("#modalBody [data-place-target='paragraph']"); t.click(); })()`);
await expectEventually("in Split mode, a hypothesis can be placed on a PDF page's paragraph", `[...document.querySelectorAll("#toastRegion .toast")].some((x) => /H-003 now points to s42_campaign2026, page 11, paragraph 1/.test(x.textContent))`);
await evaluate(`(() => { const t = [...document.querySelectorAll("#toastRegion .toast")].find((x) => /H-003 now points to s42_campaign2026/.test(x.textContent)); if (t) t.querySelector("button").click(); })()`);
await sleep(1500);
await overflowCheck();
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);

}

if (part("work")) {
// 2 Hypotheses (CT-B18): one scannable row per hypothesis, details only in the smart card.
where = "interaction/hypothesis-list";
await evaluate(`location.hash = "#ach"`);
await sleep(900);
await evaluate(`document.querySelector('[data-subpanel="ach-hypotheses"]').click()`);
await sleep(300);
await expect("hypotheses are listed one row each", `document.querySelectorAll("#hypTable tbody tr[data-hyp-row]").length === (window.__ctHypCount = document.querySelectorAll("#hypTable tbody tr").length) && window.__ctHypCount > 0`);
await expect("the list shows no statements or falsification text (they live in the card)", `!/Falsified if/i.test(document.getElementById("hypothesesOverviewList").textContent)`);
await expect("each row has one action menu, not loose buttons", `[...document.querySelectorAll("#hypTable tbody tr")].every((tr) => tr.querySelectorAll("details.row-menu").length === 1 && tr.querySelectorAll(":scope > td > button.btn").length === 0)`);
await evaluate(`(() => { const d = document.querySelector("#hypTable details.row-menu"); d.open = true; })()`);
await sleep(200);
await expect("the action menu offers Edit, What depends on it? and Ask AI", `(() => { const t = document.querySelector("#hypTable details.row-menu[open] .row-menu-popover").textContent; return /Edit|Copy into/.test(t) && /What depends on it/.test(t) && /Ask AI/.test(t); })()`);
await shot("interaction-hypothesis-menu");
await evaluate(`document.body.click()`);
await sleep(200);
await expect("clicking outside closes the action menu", `!document.querySelector("#hypTable details.row-menu[open]")`);
await evaluate(`document.querySelector("#hypTable tbody tr td:nth-child(2)").click()`);
await sleep(800);
await expect("clicking a row opens the hypothesis card", `!!document.querySelector("#modalBody .hyp-card") && !document.getElementById("modalBackdrop").classList.contains("hidden")`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);

// Upload is the primary action of step 1 (CLAUDE.md §4.1): visible without clicking anything.
where = "interaction/upload";
await evaluate(`location.hash = "#dms"`);
await sleep(900);
await evaluate(`window.scrollTo(0, 0)`);
await expect("drop zone is visible in 1 Collect & Read without clicking", `(() => {
  const z = document.getElementById("uploadDropZone"); if (!z) return false;
  const r = z.getBoundingClientRect();
  return r.height > 120 && r.top >= 0 && r.top < window.innerHeight * 0.6 && !z.closest("details:not([open])") && getComputedStyle(z).visibility !== "hidden";
})()`);
await expect("choose-files button is keyboard reachable", `(() => { const b = document.getElementById("chooseFilesBtn"); b.focus(); return document.activeElement === b; })()`);
await expect("allowed file types are listed next to the drop zone", `/\.bib/.test((document.getElementById("uploadTypesBox") || {}).textContent || "") && /OCR/.test(document.getElementById("uploadTypesBox").textContent)`);
await expect("privacy level is chosen before upload, private by default", `(document.querySelector('input[name="uploadTlp"]:checked') || {}).value === "TLP:RED"`);
await expect("document list is visible (not in an accordion)", `(() => { const t = document.getElementById("dmsTable"); return !!t && t.getBoundingClientRect().height > 40 && !t.closest("details:not([open])"); })()`);
await shot("interaction-upload");

// Whether the app and the local AI are running is visible before uploading.
await sleep(1200);
await expect("upload card says the app is connected", `/App: connected/.test(document.getElementById("uploadServerPill").textContent)`);
await expect("upload card shows the local AI state", `/Local AI: (ready|asleep|off)/.test(document.getElementById("uploadAiPill").textContent)`);

// A lost connection must not end the upload: the row offers "Try again" and the retry works.
where = "interaction/upload-retry";
let failUploads = true;
eventHooks.push((m) => {
  if (m.method !== "Fetch.requestPaused" || !/\/api\/ingest\/upload/.test(m.params.request.url)) return;
  if (failUploads) send("Fetch.failRequest", { requestId: m.params.requestId, errorReason: "ConnectionClosed" });
  else send("Fetch.continueRequest", { requestId: m.params.requestId });
});
await send("Fetch.enable", { patterns: [{ urlPattern: "*/api/ingest/upload*" }] });
const injected = await evaluate(`(() => { try {
  const dt = new DataTransfer();
  dt.items.add(new File(["# Retry check\\n\\nA short note written by the UI check at " + new Date().toISOString() + "."], "verify-ui-retry-note.md", { type: "text/markdown" }));
  const input = document.getElementById("multiFileInput");
  input.files = dt.files;
  input.dispatchEvent(new Event("change"));
  return "ok:" + input.files.length;
} catch (e) { return "error: " + e.message; } })()`);
if (injected !== "ok:1" && injected !== "ok:0") problems.push(`[interaction] could not hand a test file to the upload: ${injected}`);
for (let i = 0; i < 40; i++) {
  if (await evaluate(`!!document.querySelector('#uploadProgressList [data-retry-upload="0"]')`)) break;
  await sleep(250);
}
await expect("a lost connection offers Try again instead of ending the upload", `!!document.querySelector('#uploadProgressList [data-retry-upload="0"]') && !!document.querySelector('#uploadProgressList [data-retry-upload="all"]')`);
await shot("interaction-upload-retry");
failUploads = false;
await evaluate(`document.querySelector('#uploadProgressList [data-retry-upload="0"]').click()`);
for (let i = 0; i < 40; i++) {
  if (await evaluate(`!document.getElementById("uploadResultBox").classList.contains("hidden")`)) break;
  await sleep(250);
}
await send("Fetch.disable");
await expect("Try again adds the file", `/Added/.test(document.querySelector("#uploadProgressList .up-row .up-state").textContent) && /1 document added/.test(document.getElementById("uploadResultBox").textContent)`);
await shot("interaction-upload-retried");

// Search by meaning (CT-B60): the page always says how it searched. Checks run without a model, so the
// first answer is by words only, with the reason; a later one is made to look like a search by meaning.
where = "interaction/search-method";
const searchFor = (q) => evaluate(`(() => { document.getElementById("searchQueryInput").value = ${JSON.stringify(q)}; document.querySelector("#evidenceSearchForm button[type=submit]").click(); })()`);
const methodLine = `((document.querySelector("#searchResultsContainer .search-method") || {}).textContent || "")`;
await searchFor("photocenter centroid");
await sleep(60);
await expect("the search button shows that it works", `document.querySelector("#evidenceSearchForm button[type=submit]").getAttribute("aria-busy") === "true"`);
await expectEventually("a search by words only says so and why", `/by words only.*switched off/.test(${methodLine}) && /kim2025/.test(document.getElementById("searchResultsContainer").textContent)`);
await evaluate(`document.getElementById("evidenceSearchForm").scrollIntoView({ block: "center" })`);
await shot("interaction-search-words");
await sleep(700);
await searchFor("What is the capital of France?");
await expectEventually("an unrelated question finds nothing", `document.querySelectorAll("#searchResultsContainer .mini-link-item").length === 0 && /Nothing found/.test(document.getElementById("searchResultsContainer").textContent)`);
await sleep(700);
await evaluate(`(() => { window.__searchFetch = window.fetch; window.fetch = async (u, o) => {
  if (!String(u).includes("/api/search")) return window.__searchFetch(u, o);
  const data = await (await window.__searchFetch(u, o)).json();
  data.search.method = { by_meaning: true, model: "canned-model", ready: 12, total: 40, note: "" };
  return new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } });
}; })()`);
await searchFor("photocenter centroid");
await expectEventually("a search by meaning names the model, the place and what is not ready yet", `/by meaning and by words, with canned-model on this computer.*12 of 40/.test(${methodLine})`);
await sleep(700);
await evaluate(`window.fetch = (u, o) => String(u).includes("/api/search") ? Promise.reject(new Error("no answer")) : window.__searchFetch(u, o)`);
await searchFor("photocenter centroid");
await expectEventually("a failed search says so where the user looks", `/did not work: no answer/.test(document.getElementById("searchResultsContainer").textContent)`);
await evaluate(`window.fetch = window.__searchFetch`);
await sleep(700);

// Every control that waits for an answer shows it (CLAUDE.md §4.9). The answers are held back for
// 1.5 s; nothing here asks the local AI to generate text or load a model (only status pings).
where = "interaction/busy-feedback";
const HOLD_MS = 1500;
const settingsModel = "ui-check-model:latest";
let settingsModelState = "no-model";
let settingsWarmups = 0;
eventHooks.push((m) => {
  if (m.method !== "Fetch.requestPaused" || !/\/api\/(system\/check|ollama\/ps|workspace)/.test(m.params.request.url)) return;
  const { requestId, request } = m.params;
  const url = new URL(request.url);
  if (settingsModelState && url.pathname === "/api/system/check") {
    const models = settingsModelState === "no-model" ? [] : [{ name: settingsModel, size_gb: 1 }];
    const body = Buffer.from(JSON.stringify({
      ollama_reachable: true, ollama_endpoint: "http://127.0.0.1:11434", endpoint_is_local: true, ping_ms: 10, models,
    })).toString("base64");
    setTimeout(() => send("Fetch.fulfillRequest", { requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body }), HOLD_MS);
  } else if (settingsModelState && url.pathname === "/api/ollama/ps") {
    const targetModel = url.searchParams.get("model");
    const body = Buffer.from(JSON.stringify({
      reachable: true, target_model: targetModel, target_loaded: targetModel === settingsModel && settingsModelState === "ready",
    })).toString("base64");
    setTimeout(() => send("Fetch.fulfillRequest", { requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body }), HOLD_MS);
  } else {
    setTimeout(() => send("Fetch.continueRequest", { requestId }), HOLD_MS);
  }
});
// Loading a model is answered here with a canned reply after the hold; the request never reaches the app.
eventHooks.push((m) => {
  if (m.method !== "Fetch.requestPaused" || !/\/api\/ollama\/warmup/.test(m.params.request.url)) return;
  if (settingsModelState) settingsWarmups++;
  const body = Buffer.from(JSON.stringify({ ok: true, duration_sec: 1.5, runtime_status: { reachable: true, target_loaded: true, target_model: "qwen4:35b-a3b", loaded: [] } })).toString("base64");
  setTimeout(() => send("Fetch.fulfillRequest", { requestId: m.params.requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body }), HOLD_MS);
});
await send("Fetch.enable", { patterns: [{ urlPattern: "*/api/system/check*" }, { urlPattern: "*/api/ollama/ps*" }, { urlPattern: "*/api/workspace*" }, { urlPattern: "*/api/ollama/warmup*" }] });
modelLoadAnsweredHere = true;
const busyCheck = async (label, clickExpr, idExpr, textRe) => {
  await evaluate(clickExpr);
  await sleep(250);
  const st = await evaluate(`(() => { const el = ${idExpr}; return el ? { busy: el.getAttribute("aria-busy") === "true" && el.classList.contains("is-busy"), text: el.textContent.trim(), spinner: getComputedStyle(el, "::before").animationName } : null; })()`);
  if (!st || !st.busy || st.spinner !== "ct-spin") problems.push(`[${where}] ${label}: no visible busy state while waiting (${JSON.stringify(st)})`);
  else if (textRe && !textRe.test(st.text)) problems.push(`[${where}] ${label}: busy label "${st.text}" does not say what it is doing`);
  return st;
};
await evaluate(`location.hash = "#settings"`);
await sleep(900);
await busyCheck("Settings → Check connection", `document.getElementById("sysCheckBtn").click()`, `document.getElementById("sysCheckBtn")`, /Checking/);
await shot("interaction-busy-settings");
const expectCheckedModel = async (label, pillText, fabState, settingsText) => {
  await sleep(HOLD_MS * 2 + 450);
  await expect(label, `(() => {
    const byId = (id) => document.getElementById(id);
    return byId("ollamaRuntimePill").textContent.trim().startsWith(${JSON.stringify(pillText)}) &&
      byId("copilotToggleBtn").dataset.ai === ${JSON.stringify(fabState)} &&
      byId("sysCheckBadge").textContent === ${JSON.stringify(settingsText)} &&
      byId("sysCheckBtn").getAttribute("aria-busy") !== "true";
  })()`);
};
await expectCheckedModel("Ollama without an installed model does not offer a load", "Local AI: no model", "no-model", "No chat model");
settingsModelState = "asleep";
await evaluate(`document.getElementById("sysCheckBtn").click()`);
await expectCheckedModel("Check connection updates both indicators when a model is found", "Local AI: asleep", "asleep", "Model asleep");
settingsModelState = "ready";
await evaluate(`document.getElementById("sysCheckBtn").click()`);
await expectCheckedModel("Check connection updates both indicators when the selected model is loaded", "Local AI: ready", "ready", "Model ready");
if (settingsWarmups) problems.push("[interaction] Check connection must not start a model");
settingsModelState = null;
// Theme: Automatic is offered and follows the system (headless Chrome reports light).
await expect("the colour menu offers Automatic, Light and Dark", `["auto", "light", "dark"].every((k) => !!document.querySelector('#themeChoice [data-theme-choice="' + k + '"]'))`);
await expect("there is no separate Load model button next to the Local AI status", `!document.getElementById("ollamaTopWarmupBtn")`);
// Smart Local AI control: asleep → loads the model (canned reply), otherwise checks the status.
await evaluate(`(() => { const p = document.getElementById("ollamaRuntimePill"); p.dataset.wasAsleep = /asleep/.test(p.textContent) ? "1" : "0"; })()`);
await busyCheck("Top bar → Local AI (one smart control)", `document.getElementById("ollamaRuntimePill").click()`, `document.getElementById("ollamaRuntimePill")`, /checking|Loading the model/i);
await expect("while the model loads, the Ask AI button wakes up too", `document.getElementById("ollamaRuntimePill").dataset.wasAsleep !== "1" || document.getElementById("copilotToggleBtn").dataset.ai === "waking"`);
await shot("interaction-busy-topbar");
await sleep(HOLD_MS + 1000);
await expect("Local AI status pill shows a state again after the check", `/Local AI: (ready|asleep|off)/.test(document.getElementById("ollamaRuntimePill").textContent) && document.getElementById("ollamaRuntimePill").getAttribute("aria-busy") !== "true"`);
await expect("an asleep model is ready after one click on the Local AI control", `document.getElementById("ollamaRuntimePill").dataset.wasAsleep !== "1" || /Local AI: ready/.test(document.getElementById("ollamaRuntimePill").textContent)`);
// Ask AI and the Local AI pill show one state (ready · asleep · off), and the assistant always leads to AI settings.
await expect("the Ask AI button shows the same Local AI state as the top pill", `(() => { const m = (document.getElementById("ollamaRuntimePill").textContent.match(/Local AI: (ready|asleep|off)/) || [])[1]; return !m || document.getElementById("copilotToggleBtn").dataset.ai === m; })()`);
await evaluate(`document.getElementById("copilotToggleBtn").click()`);
await sleep(300);
await expect("the assistant offers AI settings", `document.getElementById("copilotSettingsBtn").offsetParent !== null`);
await evaluate(`document.getElementById("copilotSettingsBtn").click()`);
await sleep(500);
await expect("AI settings opens Settings and closes the assistant", `document.getElementById("view-settings").classList.contains("active") && document.getElementById("copilotDrawer").classList.contains("hidden")`);
// With the setting on, opening Ask AI wakes a sleeping model by itself (the wake-up gets the canned reply above).
await evaluate(`localStorage.setItem("ct-ai-autowake", "1"); document.getElementById("copilotToggleBtn").click()`);
await sleep(HOLD_MS + 600);
await expect("opening Ask AI does not leave the local AI asleep (auto wake-up on)", `document.getElementById("copilotToggleBtn").dataset.ai !== "asleep"`);
await sleep(HOLD_MS + 1000);
await evaluate(`document.getElementById("copilotCloseBtn").click(); localStorage.setItem("ct-ai-autowake", "0")`);
// Safety net: a button without its own busy code still shows it waits for the server.
await evaluate(`location.hash = "#linter"`);
await sleep(900);
await busyCheck("Check → re-run (safety net)", `document.getElementById("rerunLinterBtn").click()`, `document.getElementById("rerunLinterBtn")`, null);
await sleep(HOLD_MS + 1200);
await send("Fetch.disable");
modelLoadAnsweredHere = false;
await expect("the safety-net spinner goes away after the answer", `!document.querySelector(".is-busy")`);

// Combine hypotheses into new ones (CT-050). The AI answer is canned and held back 1.5 s: the
// check never asks a model to generate text.
where = "interaction/combine";
await evaluate(`location.hash = "#ach"`);
await sleep(900);
await evaluate(`document.getElementById("combineHypothesesBtn").click()`);
await sleep(500);
await expect("Combine opens a dialog that lists hypotheses and verified findings", `document.getElementById("modalTitle").textContent === "Combine into a new hypothesis" && document.querySelectorAll("#combineForm input[data-kind='h']").length > 0 && document.querySelectorAll("#combineForm input[data-kind='c']").length > 0`);
await evaluate(`document.querySelector("#combineForm input[data-kind='h']").click()`);
await sleep(150);
await evaluate(`document.getElementById("combineAskBtn").click()`);
await sleep(200);
await expect("asking with one item explains that two are needed", `/at least two/.test(document.getElementById("combineResult").textContent)`);
await evaluate(`document.querySelector("#combineForm input[data-kind='c']").click()`);
await sleep(150);
await expect("the dialog says how many are chosen and who reads them", `/2 chosen/.test(document.getElementById("combinePrivacy").textContent) && /AI/.test(document.getElementById("combinePrivacy").textContent)`);
const baseUrl = BASE.replace(/\/$/, "");
const currentWs = await (await fetch(`${baseUrl}/api/workspace`)).json();
const cannedProposal = {
  id: "P-901", status: "pending", title: "Canned proposal from the UI check", statement: "Two of the chosen items share one cause.",
  combines: ["H-001", "C-001"], bridging_assumption: "Both depend on the same star.", falsification_criterion: "A second star is ruled out by imaging.",
  missing_evidence: "Nobody timed both.", cited_claims: ["C-001"], check_notes: [], tlp: "TLP:CLEAR", model: "canned-check", researcher_idea: "",
};
const cannedWs = { ...currentWs, hypothesis_proposals: [cannedProposal] };
const cannedBody = (obj) => Buffer.from(JSON.stringify(obj)).toString("base64");
eventHooks.push((m) => {
  if (m.method !== "Fetch.requestPaused" || !/\/api\/synthesis\//.test(m.params.request.url)) return;
  const decide = /decide/.test(m.params.request.url);
  const body = decide
    ? { proposal: { ...cannedProposal, status: "accepted" }, saved: { id: "H-901", meta: { title: cannedProposal.title } }, workspace: currentWs }
    : { proposals: [cannedProposal], tlp: "TLP:CLEAR", model: "canned-check", seconds: 1.5, unusable_answer: false, workspace: cannedWs };
  setTimeout(() => send("Fetch.fulfillRequest", { requestId: m.params.requestId, responseCode: 200, responseHeaders: [{ name: "Content-Type", value: "application/json" }], body: cannedBody(body) }), HOLD_MS);
});
await send("Fetch.enable", { patterns: [{ urlPattern: "*/api/synthesis/*" }] });
await busyCheck("Combine → Ask AI for proposals", `document.getElementById("combineAskBtn").click()`, `document.getElementById("combineAskBtn")`, /Asking/);
await shot("interaction-combine-busy");
await sleep(HOLD_MS + 1000);
await expect("proposals appear in the dialog with Accept, Edit first and Reject", `(() => { const c = document.querySelector("#combineResult .proposal-card"); return !!c && !!c.querySelector("[data-proposal-accept]") && !!c.querySelector("[data-proposal-edit]") && !!c.querySelector("[data-proposal-reject]"); })()`);
await expect("the dialog keeps one primary button", `document.querySelectorAll("#modalBody .btn-primary").length === 1`);
await expect("proposals also wait in the Hypotheses list, one line each", `!document.getElementById("hypProposals").classList.contains("hidden") && !!document.querySelector('#hypProposals [data-open-proposal="P-901"]') && !document.querySelector("#hypProposals .proposal-card")`);
await shot("interaction-combine-proposals");
await evaluate(`document.querySelector("#combineResult [data-proposal-accept]").click()`);
await sleep(HOLD_MS + 1000);
await expect("accepting shows the new hypothesis where the user clicked", `/Saved P-901 as/.test(document.getElementById("combineResult").textContent)`);
await send("Fetch.disable");
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
await evaluate(`document.getElementById("combineHypothesesBtn").click()`);
await sleep(400);
await evaluate(`document.querySelectorAll("#combineForm input[data-kind='h']").forEach((i, n) => { if (n < 2) i.click(); })`);
await evaluate(`document.getElementById("combineOwnBtn").click()`);
await sleep(700);
await expect("Write my own opens the editor linked to the picks", `!document.getElementById("hypEditorCard").classList.contains("hidden") && /Combines H-/.test(document.getElementById("hypEditContext").value)`);
await shot("interaction-combine-own");
await evaluate(`document.getElementById("hypEditCancelBtn").click()`);
await sleep(200);
await expect("no control is left busy after combining", `!document.querySelector(".is-busy")`);

}

if (part("questions")) { // CT-B40: from an open question to a hypothesis of one's own
where = "interaction/open-questions";
await evaluate(`location.hash = "#ach"`);
await sleep(900);
const questions = (sel) => `[...document.querySelectorAll("#openQuestionsBox ${sel}")]`;
await evaluate(`document.querySelector('[data-subpanel="ach-questions"]').click()`);
await sleep(1200);
await expect("the tab lists open questions, each with quotes and their page", `${questions(".question-list > .question-card")}.length >= 3 && ${questions(".question-list > .question-card")}.every((c) => c.querySelector(".question-quote") && / p\\.\\d/.test(c.querySelector("[data-question-claim]").textContent))`);
await expect("a disagreement shows a quote from each side without a click", `(() => { const c = ${questions(".question-card")}.find((x) => /for and against/.test(x.textContent)); const rows = c.querySelectorAll(":scope > .question-quotes > li"); return rows.length === 2 && !rows[0].querySelector(".badge-warn") && !!rows[1].querySelector(".badge-warn"); })()`);
await expect("what a hypothesis already answers is named with the reason", `/H-002 is supported by both/.test(document.getElementById("openQuestionsBox").textContent)`);
await expect("the page says that it compares wording only", `/compares wording, not meaning/.test(document.getElementById("openQuestionsBox").textContent)`);
await overflowCheck();
await shot("interaction-open-questions");
await evaluate(`${questions("[data-question-claim]")}[0].click()`);
await sleep(900);
await expect("the source opens the quote marked on its page", `!!document.querySelector("#modalBody .quote-box mark")`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
if (ownsServer) { // these steps save: only on the check's own copy
  const before = await evaluate(`${questions("> .question-list > .question-card")}.length`);
  await expect("there are questions to work with", `${before} > 1`);
  await evaluate(`${questions("[data-question-aside]")}[0].click()`);
  await sleep(1200);
  await expect("a question can be set aside", `${questions("> .question-list > .question-card")}.length === ${before} - 1 && /1 set aside/.test(document.getElementById("openQuestionsBox").textContent)`);
  await evaluate(`${questions("[data-question-back]")}[0].click()`);
  await sleep(1200);
  await expect("and be brought back", `${questions("> .question-list > .question-card")}.length === ${before}`);
  await evaluate(`${questions(".question-card")}.find((x) => /transit depth.*not connected/.test(x.querySelector("strong").textContent)).querySelector("[data-question-use]").click()`);
  await sleep(500);
  await expect("its quotes are chosen and the question is written down", `(() => { const on = [...document.querySelectorAll("#combineForm input:checked")].map((i) => i.value).join(); return on === "C-002,C-005,C-009" && /transit depth/.test(document.getElementById("combineIdea").value); })()`);
  await shot("interaction-open-question-combine");
  await evaluate(`document.getElementById("combineOwnBtn").click()`);
  await sleep(500);
  await evaluate(`(() => { const set = (id, v) => { document.getElementById(id).value = v; }; set("hypEditTitle", "Two stars of the same colour"); set("hypEditStatement", "The dips come from two blended stars of equal colour."); set("hypEditFalsification", "Spectra show two different temperatures."); document.getElementById("hypEditSaveBtn").click(); })()`);
  await sleep(2500);
  await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); document.querySelector('[data-subpanel="ach-questions"]').click()`);
  await sleep(1200);
  await expect("once a hypothesis is written from it, the question is no longer open", `${questions("> .question-list > .question-card")}.length === ${before} - 1 && !${questions("> .question-list > .question-card")}.some((x) => /transit depth.*not connected/.test(x.textContent))`);
}
await expect("no control is left busy after the open questions", `!document.querySelector(".is-busy")`);

}

if (part("mcp") && ownsServer) { // CT-B101: what a connected program may read (saves: only on the check's own copy)
where = "interaction/mcp-access";
const mcpText = `document.getElementById("mcpAccessList").textContent`;
await evaluate(`location.hash = "#settings"`);
await sleep(900);
await expect("without a connection the list says what a new program gets", `/No program has connected yet.*public items only/.test(${mcpText})`);
await evaluate(`fetch("/api/mcp/access", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: "Example editor", level: "TLP:GREEN", place: "Example provider" }) })`);
await sleep(500);
await evaluate(`location.hash = "#help"`);
await sleep(400);
await evaluate(`location.hash = "#settings"`);
await sleep(900);
await expect("a decision shows level, place and person", `/Example editor.*collaborators.*Example provider.*allowed by/s.test(${mcpText})`);
await evaluate(`document.querySelector("[data-mcp-change]").click()`);
await sleep(300);
await evaluate(`(() => { const l = document.getElementById("mcpAccessLevel"); l.value = "TLP:RED"; l.dispatchEvent(new Event("change")); document.getElementById("mcpAccessPlace").value = " "; document.getElementById("mcpAccessSave").click(); })()`);
await sleep(900);
await expect("a decision without a place is not saved and the reason stands in the dialog", `/where the AI of this program runs/.test(document.getElementById("mcpAccessError").textContent) && !document.getElementById("modalBackdrop").classList.contains("hidden")`);
const refused = problems.findIndex((p) => /HTTP 400 .*\/api\/mcp\/access$/.test(p)); // this refusal is the one asked for above
if (refused >= 0) problems.splice(refused, 1);
else problems.push(`[${where}] the server accepted a decision without a place`);
await shot("interaction-mcp-access-dialog");
await evaluate(`(() => { document.getElementById("mcpAccessPlace").value = "On this computer"; document.getElementById("mcpAccessSave").click(); })()`);
await sleep(900);
await expect("the new decision is shown", `/Everything, also private items/.test(${mcpText}) && document.getElementById("modalBackdrop").classList.contains("hidden")`);
await evaluate(`document.getElementById("mcpAccessList").scrollIntoView({ block: "center" })`);
await shot("interaction-mcp-access");
await evaluate(`document.querySelector("[data-mcp-revoke]").click()`);
await sleep(900);
await expect("withdrawing leaves nothing allowed", `!/Example editor|private items/.test(${mcpText})`);
await overflowCheck();
await expect("no control is left busy after the decision", `!document.querySelector(".is-busy")`);
}

if (part("places") && ownsServer) { // CT-B22, CT-B54, CT-B84, CT-B102: where the data goes, and who decides that
where = "interaction/places";
const KEY = "sk-check-key-never-shown";
const asked = []; // what arrived at the service this check plays
let answer = "Answer from the institute.";
const service = createServer((req, res) => {
  let body = "";
  req.on("data", (c) => { body += c; });
  req.on("end", () => {
    asked.push({ path: req.url, key: req.headers.authorization, body });
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify(req.url.endsWith("/models") ? { data: [{ id: "big-model" }] }
      : { choices: [{ message: { content: answer }, finish_reason: "stop" }] }));
  });
});
await new Promise((done) => service.listen(0, "127.0.0.1", done));
service.unref();
const questions = () => asked.filter((a) => a.path.endsWith("/chat/completions")).length;
const bar = `document.getElementById("dataPathBar")`, body = `document.getElementById("modalBody")`;
const press = (sel) => evaluate(`document.querySelector(${JSON.stringify(sel)}).click()`);
const count = (label, wanted) => { if (questions() !== wanted) problems.push(`[${where}] ${label}: ${questions()} requests arrived, expected ${wanted}`); };
const ask = async () => {
  // Hard guard: a question may only go to the service played here, never to a real model on this computer.
  if (!(await evaluate(`${bar}.dataset.state === "leaves" && /Institute AI/.test(${bar}.textContent)`))) {
    problems.push(`[${where}] question not asked: the line at the top does not name the service of this check`);
    return;
  }
  await evaluate(`document.getElementById("copilotInput").value = "What is known about the dips?"; document.getElementById("copilotForm").requestSubmit()`);
  await expectEventually("the assistant answers", `!document.getElementById("copilotSubmitBtn").disabled`);
};

await expectEventually("without a choice everything stays here", `${bar}.dataset.state === "here" && /Everything on this computer/.test(${bar}.textContent)`);
await evaluate(`location.hash = "#settings"`);
await sleep(700);
await press("#aiPlaceAddBtn");
await sleep(300);
await evaluate(`(() => { const set = (id, v) => { document.getElementById("aiPlace" + id).value = v; };
  set("Name", "Institute AI"); set("Operator", "University of Example"); set("Country", "Germany"); set("Model", "big-model"); set("Key", "${KEY}");
  set("Address", "http://ai.example.org/v1"); document.getElementById("aiPlaceSave").click(); })()`);
await expectEventually("an address without encryption is refused in the dialog", `/https/.test(document.getElementById("aiPlaceError").textContent)`);
const refusedAddress = problems.findIndex((p) => /HTTP 400 .*\/api\/places\/save$/.test(p)); // asked for above
if (refusedAddress >= 0) problems.splice(refusedAddress, 1);
await expectEventually("Save can be used again", `!document.getElementById("aiPlaceSave").disabled`);
await shot("interaction-place-form");
await evaluate(`document.getElementById("aiPlaceAddress").value = "http://127.0.0.1:${service.address().port}/v1"; document.getElementById("aiPlaceSave").click()`);
await expectEventually("the new place is listed and gets public items only", `/Institute AI.*Public items only.*University of Example/s.test(document.getElementById("aiPlacesList").textContent)`);
await press("[data-place-test]");
await expectEventually("the test says that the model is there", `/Works/.test(document.getElementById("aiPlacesList").textContent)`);
await expect("adding a place changes nothing yet", `${bar}.dataset.state === "here"`);
await evaluate(`(() => { const s = document.getElementById("aiPlaceSelect"); s.value = "institute-ai"; s.dispatchEvent(new Event("change")); })()`);
await expectEventually("choosing it changes the line at once and names who runs it", `${bar}.dataset.state === "leaves" && /Institute AI \\(University of Example, Germany\\)/.test(${bar}.textContent)`);
await shot("interaction-place-settings");

// A question about a project with private items: nothing is sent until the researcher decides.
await press("#copilotToggleBtn");
await sleep(500);
await expect("the destination stands above Send", `/Institute AI/.test(document.querySelector("#copilotForm [data-ai-destination]").textContent) && !document.getElementById("copilotModelSelect").checkVisibility()`);
await ask();
count("before a decision", 0);
await expectEventually("the app says why and offers the decision", `/not allowed/.test(document.getElementById("toastRegion").textContent) && [...document.querySelectorAll("#toastRegion button")].some((b) => /Decide/.test(b.textContent))`);
await shot("interaction-place-refused");
await evaluate(`[...document.querySelectorAll("#toastRegion button")].find((b) => /Decide/.test(b.textContent)).click()`);
await sleep(700);
await expect("the terms stand above the choice", `/Run by.*University of Example, Germany.*Keeps your text.*Unknown.*Trains models on it.*Unknown/s.test(${body}.textContent) && /Your question needs: Everything, also private items/.test(${body}.textContent)`);
await expect("nothing is allowed by default", `document.getElementById("aiDecisionLevel").value === "TLP:CLEAR"`);
await shot("interaction-place-decision");
await evaluate(`document.getElementById("aiDecisionLevel").value = "TLP:RED"; document.getElementById("aiDecisionSave").click()`);
await expectEventually("the decision is saved", `document.getElementById("modalBackdrop").classList.contains("hidden")`);
await sleep(500);
await ask();
count("after the decision", 1);
await expect("the answer is shown as an answer of the AI", `/Claimthinking AI.*Answer from the institute/s.test(document.querySelector("#copilotMessagesBox .copilot-msg:last-child").textContent)`);

// CT-B120: code checks the quotes of an answer. The first one is what qwen4:35b-a3b really wrote on 2026-12-25.
const lastAnswer = `document.querySelector("#copilotMessagesBox .copilot-msg:last-child")`;
answer = `The page says "the still light centre speaks for a planet and against a blend" [s42_campaign2026 p.12]. It adds "The flat baseline speaks against starspots" [s42_campaign2026 p.12]. H-001 is only a "candidate".`;
await ask();
count("a question about quotes", 2);
await expect("an altered quote is marked and the page's own words stand next to it", `(() => { const m = ${lastAnswer}, bad = m.querySelectorAll(":scope > .reply-quote.is-unverified");
  return bad.length === 1 && /still light centre speaks/.test(bad[0].textContent) && /Not word for word/.test(bad[0].nextElementSibling.textContent) &&
    /1 of 2 quotes could not be confirmed/.test(m.textContent) && m.querySelector(".reply-page-words").textContent === "The equal depth in four filters and the still light centre speak for a planet and against a blend."; })()`);
await expect("a true quote is marked differently, a single word not at all", `(() => { const good = ${lastAnswer}.querySelectorAll(":scope > .reply-quote.is-verified");
  return good.length === 1 && /Word for word, p. 12/.test(good[0].nextElementSibling.textContent) && getComputedStyle(good[0]).textDecorationStyle !== getComputedStyle(${lastAnswer}.querySelector(":scope > .is-unverified")).textDecorationStyle &&
    !/candidate/.test([...${lastAnswer}.querySelectorAll(".reply-quote")].map((q) => q.textContent).join(" ")); })()`);
await expect("the notice above the answer is in view", `(() => { const n = ${lastAnswer}.querySelector(".is-failed").getBoundingClientRect(), b = document.getElementById("copilotMessagesBox").getBoundingClientRect(); return n.top >= b.top - 1 && n.top < b.bottom; })()`);
const drawerFits = `(() => { const d = document.getElementById("copilotMessagesBox"); return d.scrollWidth <= d.clientWidth + 1; })()`;
await expect("marked quotes fit the drawer", drawerFits);
await shot("interaction-reply-quotes");
await evaluate(`document.querySelector('#langChoice [data-lang-choice="de"]').click()`);
await sleep(300);
await expect("the marks are German in the German app, the quotes are not translated", `/1 von 2 Zitaten.*Der Wortlaut wurde verändert.*S\. 12 öffnen.*Nicht wörtlich.*Wörtlich, S\. 12/s.test(${lastAnswer}.textContent) && /The equal depth in four filters/.test(${lastAnswer}.textContent) && !/Not word for word|Do not cite/.test(${lastAnswer}.textContent)`);
await shot("interaction-reply-quotes-de");
await evaluate(`${lastAnswer}.querySelector('[data-term="quotecheck"]').click()`);
await sleep(200);
await expect("the explanation is German too", `/Zitatprüfung/.test(document.getElementById("modalTitle").textContent + ${body}.textContent)`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); document.querySelector('#langChoice [data-lang-choice="en"]').click()`);
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await sleep(300);
await expect("marked quotes fit a phone", drawerFits);
await expect("the warning is readable on a phone without scrolling", `(() => { const n = ${lastAnswer}.querySelector(".is-failed strong").getBoundingClientRect(), b = document.getElementById("copilotMessagesBox").getBoundingClientRect(); return n.top >= b.top - 1 && n.bottom <= b.bottom; })()`);
await shot("interaction-reply-quotes-phone");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await evaluate(`${lastAnswer}.querySelector("ul [data-quote-open]").click()`);
await expectEventually("a marked quote opens its page in the reader", `!document.getElementById("modalBackdrop").classList.contains("hidden") && /equal depth in four filters/.test(${body}.textContent)`);
await shot("interaction-reply-quotes-reader");
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
await press("#copilotCloseBtn");

// The line opens the details; there the decision is withdrawn.
await press("#dataPathBar");
await expectEventually("the details name every check and the decision", `/Your files.*Who can open the app.*Where AI computes.*Connected programs.*Everything, also private items/s.test(${body}.textContent)`);
await shot("interaction-data-path");
await press("[data-decision-withdraw]");
await expectEventually("the withdrawn decision is gone", `/None\\. AI outside this computer/.test(${body}.textContent)`);
await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); document.getElementById("copilotToggleBtn").click()`);
await sleep(500);
await ask();
count("after the withdrawal", 2);
await press("#copilotCloseBtn");
await expect("the key is nowhere on the page", `!document.documentElement.outerHTML.includes("${KEY}")`);
if (!asked.every((a) => a.key === `Bearer ${KEY}`)) problems.push(`[${where}] the service did not get the access key`);

// Items without a privacy level count as private until the researcher sets one.
writeFileSync(join(vault, "hypotheses", "H-900.md"), '---\nid: H-900\ntype: hypothesis\ntitle: "No level"\nstatement: "No level."\nstatus: open\n---\n');
await send("Page.navigate", { url: BASE });
await sleep(3000);
await press("#dataPathBar");
await expectEventually("the details name the item without a level", `/1 item has no privacy level/.test(${body}.textContent)`);
await press("[data-path-label]");
await sleep(300);
await expect("private is the suggestion", `document.getElementById("labelMissingLevel").value === "TLP:RED" && /H-900/.test(${body}.textContent)`);
await shot("interaction-label-missing");
await press("#labelMissingSave");
await expectEventually("the level is set", `document.getElementById("modalBackdrop").classList.contains("hidden") && /Level set for 1 item/.test(document.getElementById("toastRegion").textContent)`);

// A check that fails is never shown as safe.
await evaluate(`window.__fetch = window.fetch; window.fetch = (u, ...r) => String(u).includes("/api/privacy/path") ? Promise.reject(new Error("x")) : window.__fetch(u, ...r); document.dispatchEvent(new Event("visibilitychange"))`);
await expectEventually("a failed check says not checked", `${bar}.dataset.state === "unchecked" && /Not checked/.test(${bar}.textContent)`);
await evaluate(`window.fetch = window.__fetch`);
await overflowCheck();
await expectEventually("no control is left busy", `!document.querySelector(".is-busy")`);
service.close();
}

if (part("check")) {
where = "interaction/check-plots";
await evaluate(`location.hash = "#linter"`);
await sleep(900);
await expect("measurement plots have a labelled axis", `document.querySelectorAll("#intervalPlotsContainer .iv-axis span").length >= 3`);
await shot("interaction-check");

// Method map (CT-B85): the second tab of Check. Every method is a keyboard-reachable node; the card
// explains why it fired (with the facts) or what would make it fire; planned methods say so.
where = "interaction/method-map";
await evaluate(`location.hash = "#linter"`);
await sleep(700);
await expect("Check has a Method map tab", `!!document.querySelector('#linterSubTabs [data-subpanel="linter-methods"]')`);
await evaluate(`document.querySelector('#linterSubTabs [data-subpanel="linter-methods"]').click()`);
await sleep(500);
const mmNode = (id) => `[...document.querySelectorAll("#methodMapSvg .method-node")].find((g) => g.dataset.methodId === "${id}")`;
const mmEnter = (id) => `(() => { const g = ${mmNode(id)}; if (!g) return; g.focus(); g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); })()`;
const mmCard = `(document.getElementById("methodInspectorContent").textContent || "")`;
await expect("the method map shows 22 methods, each focusable with a label", `(() => { const n = [...document.querySelectorAll("#methodMapSvg .method-node")]; return n.length === 22 && n.every((g) => g.getAttribute("tabindex") === "0" && g.getAttribute("role") === "button" && /^Method: /.test(g.getAttribute("aria-label") || "") && g.querySelector("title")); })()`);
await expect("the method map opens in project mode and says how many fire", `document.querySelector('#methodModeGroup [data-method-mode="project"]').getAttribute("aria-pressed") === "true" && /of 17 built methods fire for this project/.test(document.getElementById("methodMapSummary").textContent)`);
await expect("the method map has a legend with explained words", `document.querySelectorAll("#methodMapLegend .leg-item").length >= 4 && !!document.querySelector('#methodMapLegend [data-term="selfrun"]') && !!document.querySelector('#methodMapLegend [data-term="guided"]') && /Esc/.test(document.querySelector("#methodMapLegend .legend-hint").textContent)`);
await expect("planned methods carry a visible Planned mark", `(() => { const p = [...document.querySelectorAll("#methodMapSvg .method-node.is-planned")]; return p.length === 5 && p.every((g) => /Planned/.test(g.querySelector(".mm-planned").textContent)); })()`);
await evaluate(mmEnter("ach-ranking"));
await sleep(300);
await expect("Enter on the ACH ranking explains why it fired, with links and one next step", `/Why it fired/.test(${mmCard}) && !!document.querySelector("#methodInspectorContent [data-hyp-card]") && document.querySelectorAll("#methodInspectorContent .btn-primary").length === 1 && document.querySelectorAll("#methodInspectorContent .badge").length === 1`);
await expect("the selected method stays focused and the others fade", `document.activeElement && document.activeElement.dataset.methodId === "ach-ranking" && document.getElementById("methodMapSvg").classList.contains("has-selection") && document.activeElement.getAttribute("aria-pressed") === "true"`);
await shot("interaction-method-map-fired");
await evaluate(mmEnter("triangulation"));
await sleep(300);
await expect("Triangulation names the one document all support comes from", `/Why it fired/.test(${mmCard}) && /one document|comes from/.test(${mmCard}) && document.querySelectorAll("#methodInspectorContent .btn-primary").length === 1`);
await evaluate(mmEnter("falsification-check"));
await sleep(300);
await expect("a method that did not fire says what would make it fire", `/What would make it fire/.test(${mmCard}) && /Not fired/.test(${mmCard}) && !document.querySelector("#methodInspectorContent .btn-primary")`);
await evaluate(mmEnter("pre-mortem"));
await sleep(300);
await expect("a planned method says it is not built yet and offers no action", `/Planned/.test(document.querySelector("#methodInspectorContent .badge").textContent) && /Not built yet/.test(${mmCard}) && !document.querySelector("#methodInspectorContent .btn-primary")`);
await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await sleep(300);
await expect("Esc clears the method selection", `!document.getElementById("methodInspectorEmpty").classList.contains("hidden") && !document.getElementById("methodMapSvg").classList.contains("has-selection")`);
await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="catalogue"]').click()`);
await sleep(300);
await evaluate(mmEnter("ach-matrix"));
await sleep(300);
await expect("All methods explains when a method helps, what it feeds into and which task it helps with", `/When it helps/.test(${mmCard}) && /Feeds into/.test(${mmCard}) && /Helps with/.test(${mmCard}) && /22 methods for 6 research tasks: 10 run by themselves, 12 are guided \\(5 planned\\)/.test(document.getElementById("methodMapSummary").textContent) && !document.querySelector("#methodMapSvg .method-node.is-fired")`);
await expect("All methods groups the methods around 6 research tasks, each focusable with a label", `(() => { const h = [...document.querySelectorAll("#methodMapSvg .method-node.is-hub")]; return h.length === 6 && h.every((g) => g.getAttribute("tabindex") === "0" && /^Research task: /.test(g.getAttribute("aria-label") || "") && g.querySelector("title") && g.querySelector(".mm-hub-caption")) && document.querySelectorAll("#methodMapSvg .method-node:not(.is-hub)").length === 22 && document.querySelectorAll("#methodMapSvg .mm-spoke").length >= 16 && !!document.querySelector("#methodMapLegend .mm-hub-shape"); })()`);
await evaluate(`document.querySelector("#methodInspectorContent .chip-link[data-method-select]").click()`);
await sleep(300);
await expect("a Feeds into chip selects that method", `document.querySelector("#methodMapSvg .method-node.is-selected") && document.querySelector("#methodMapSvg .method-node.is-selected").dataset.methodId === "ach-ranking"`);
await expect("a selected method lights up its task", `document.querySelector('#methodMapSvg .method-node.is-hub[data-method-id="task:compare"]').classList.contains("is-near")`);
await shot("interaction-method-map-catalogue");
await evaluate(`document.querySelector('#methodInspectorContent [data-method-select^="task:"]').click()`);
await sleep(300);
await expect("Helps with opens the task card: its methods as chips, one badge", `/Research task/.test(document.querySelector("#methodInspectorContent .badge").textContent) && document.querySelectorAll("#methodInspectorContent .badge").length === 1 && /Compare and weigh explanations/.test(${mmCard}) && document.querySelectorAll("#methodInspectorContent .chip-link").length === 3 && document.querySelector("#methodMapSvg .method-node.is-selected").dataset.methodId === "task:compare"`);
await evaluate(mmEnter("task:test"));
await sleep(300);
await expect("Enter on a task selects it and lights up its methods", `document.activeElement && document.activeElement.dataset.methodId === "task:test" && document.querySelectorAll("#methodInspectorContent .chip-link").length === 5 && document.querySelectorAll("#methodMapSvg .method-node.is-near:not(.is-hub)").length === 5`);
await shot("interaction-method-map-task");
await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="project"]').click()`);
await sleep(300);
await expect("a selected task does not survive the switch to This project (it has no tasks)", `!document.querySelector("#methodMapSvg .method-node.is-selected") && !document.getElementById("methodInspectorEmpty").classList.contains("hidden")`);
await evaluate(mmEnter("triangulation"));
await sleep(200);
await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="catalogue"]').click()`);
await sleep(300);
await expect("a selected method stays selected when the mode changes", `document.querySelector("#methodMapSvg .method-node.is-selected") && document.querySelector("#methodMapSvg .method-node.is-selected").dataset.methodId === "triangulation" && /When it helps/.test(${mmCard})`);
await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="project"]').click()`);
await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
await evaluate(`location.hash = "#help"`);
await sleep(700);
await evaluate(`document.querySelector("[data-open-method-catalogue]").click()`);
await sleep(600);
await expect("Help → Method map opens the method map as a catalogue", `document.getElementById("view-linter").classList.contains("active") && document.getElementById("linter-methods").classList.contains("active") && document.querySelector('#methodModeGroup [data-method-mode="catalogue"]').getAttribute("aria-pressed") === "true" && document.querySelectorAll("#methodMapSvg .method-node:not(.is-hub)").length === 22 && document.querySelectorAll("#methodMapSvg .method-node.is-hub").length === 6`);
// Narrow and wide screens, catalogue mode (task hubs): nodes stay at least 24 px and inside the map,
// and no label covers a node or another label.
for (const width of [320, 390, 720, 1280, 1440]) {
  where = `interaction/method-map@${width}`;
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 1024 });
  await evaluate(`document.getElementById("methodGraphContainer").scrollIntoView({ block: "start" })`);
  await expectEventually(`the method map has redrawn at ${width}px`, `(() => {
    const shapes = [...document.querySelectorAll("#methodMapSvg .method-node .mm-shape")];
    return shapes.length > 0 && shapes.every((shape) => shape.getBoundingClientRect().width >= 24);
  })()`);
  const crowded = await evaluate(`(() => {
    const out = [], hit = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
    const texts = [...document.querySelectorAll("#methodMapSvg .gn-label, #methodMapSvg .mm-planned, #methodMapSvg .mm-hub-caption")].map((t) => ({ r: t.getBoundingClientRect(), g: t.closest(".method-node").dataset.methodId, s: t.textContent }));
    const shapes = [...document.querySelectorAll("#methodMapSvg .mm-shape")].map((t) => ({ r: t.getBoundingClientRect(), g: t.closest(".method-node").dataset.methodId }));
    texts.forEach((t) => { if (t.s.endsWith("…")) out.push("label '" + t.s + "' is cut off"); });
    texts.forEach((a, i) => {
      shapes.forEach((b) => { if (a.g !== b.g && hit(a.r, b.r)) out.push("label '" + a.s + "' covers " + b.g); });
      texts.slice(i + 1).forEach((b) => { if (a.g !== b.g && hit(a.r, b.r)) out.push("labels '" + a.s + "' and '" + b.s + "' overlap"); });
    });
    return out;
  })()`);
  for (const b of crowded || []) problems.push(`[${where}] ${b}`);
  const bad = await evaluate(`(() => {
    const svg = document.getElementById("methodMapSvg").getBoundingClientRect(), out = [];
    document.querySelectorAll("#methodMapSvg .method-node .mm-shape").forEach((s) => {
      const r = s.getBoundingClientRect(), id = s.closest(".method-node").dataset.methodId;
      if (r.width < 24 || r.height < 24) out.push(id + " smaller than 24 px");
      if (r.left < svg.left - 1 || r.right > svg.right + 1 || r.top < svg.top - 1 || r.bottom > svg.bottom + 1) out.push(id + " outside the map");
    });
    const labels = [...document.querySelectorAll("#methodMapSvg .gn-label, #methodMapSvg .mm-hub-caption, #methodMapSvg .mm-planned")].map((l) => l.getBoundingClientRect());
    labels.forEach((r) => { if (r.left < svg.left - 1 || r.right > svg.right + 1) out.push("a label sticks out of the map"); });
    return out;
  })()`);
  for (const b of bad || []) problems.push(`[${where}] ${b}`);
  await overflowCheck();
  await evaluate(`document.getElementById("methodGraphContainer").scrollIntoView({ block: "start" })`);
  await sleep(200);
  await shot(`method-map-${width}`);
}
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="project"]').click(); document.querySelector('#linterSubTabs [data-subpanel="linter-findings"]').click()`);
await sleep(300);

// Layout at common desktop widths with long names (CLAUDE.md §4.4): nothing in the top bars may be
// pushed off-screen or clipped, and the floating Ask AI button must not cover the footer.
for (const width of [1280, 1440, 1920]) {
  where = `layout/${width}`;
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
  await evaluate(`location.hash = "#dms"`);
  await sleep(700);
  await evaluate(`(() => {
    const sel = document.getElementById("activeSpaceSelect");
    if (sel && sel.options[0]) sel.options[0].textContent = "Exoplanet S-42 Atmospheric Retrieval and Stellar Activity Cross-Check (Primary)";
    const pill = document.getElementById("ollamaRuntimePill");
    if (pill) pill.textContent = "Local AI: not loaded";
    ["jobsPill", "ollamaTopWarmupBtn"].forEach((id) => { const el = document.getElementById(id); if (el) el.classList.remove("hidden"); });
  })()`);
  await sleep(300);
  const off = await evaluate(`(() => {
    const vw = document.documentElement.clientWidth, out = [];
    document.querySelectorAll(".topbar button, .topbar summary, .topbar .badge, .space-context-bar button, .space-context-bar select, .space-context-bar .badge").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (!r.width || el.closest(".hidden") || el.closest(".topbar-menu-popover")) return;
      if (r.right > vw + 0.5 || r.left < -0.5) out.push((el.id || el.textContent.trim().slice(0, 30)) + " off-screen");
      if (el.matches(".badge, button, summary") && el.scrollWidth > el.clientWidth + 1) out.push((el.id || el.textContent.trim().slice(0, 30)) + " clipped");
    });
    return out;
  })()`);
  for (const o of off || []) problems.push(`[${where}] ${o}`);
  await overflowCheck();
  for (const [hash, height] of [["#dms", 900], ["#linter", 1400]]) {
  // A tall window makes short pages fit without scrolling: the footer then sits right under the content.
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await evaluate(`location.hash = "${hash}"`);
  await sleep(500);
  await evaluate(`window.scrollTo(0, document.documentElement.scrollHeight)`);
  await sleep(300);
  const covered = await evaluate(`(() => {
    const fab = document.getElementById("copilotToggleBtn"); if (!fab) return [];
    const f = fab.getBoundingClientRect(), hits = [];
    document.querySelectorAll(".app-footer a, .app-footer strong").forEach((el) => {
      const r = el.getBoundingClientRect();
      if (r.width && !(r.right < f.left || r.left > f.right || r.bottom < f.top || r.top > f.bottom)) hits.push(el.textContent.trim());
    });
    return hits;
  })()`);
  for (const c of covered || []) problems.push(`[${where}${hash}@${height}] Ask AI button covers footer text "${c}"`);
  }
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
  await evaluate(`window.scrollTo(0, 0)`);
  await sleep(200);
  await shot(`layout-${width}`);
}

// The example project inside a program folder (CT-B53): the page says so, and a file is added only
// after a real answer. Needs an own second app, so it is left out for a server started elsewhere.
if (ownsServer) {
  where = "interaction/example-project";
  await expect("an own folder shows no example-project note", `document.getElementById("exampleProjectBanner").classList.contains("hidden")`);
  const example = await startApp({ asExample: true });
  let answer = false;
  const asked = [];
  eventHooks.push((m) => {
    if (m.method !== "Page.javascriptDialogOpening") return;
    asked.push(m.params.message);
    send("Page.handleJavaScriptDialog", { accept: answer });
  });
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: `${example.base}#dms` });
  await sleep(3000);
  await evaluate(`localStorage.setItem("ct-ai-autowake", "0")`);
  await expect("the page says that this is the example project", `document.getElementById("exampleProjectBanner").checkVisibility() && /example project/.test(document.getElementById("exampleProjectBanner").textContent)`);
  await overflowCheck();
  await shot("interaction-example-banner");
  const addFile = `(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(["My unpublished idea."], "private-idea.txt", { type: "text/plain" }));
    const input = document.getElementById("multiFileInput");
    input.files = dt.files;
    input.dispatchEvent(new Event("change"));
  })()`;
  await evaluate(`document.getElementById("exampleProjectCloseBtn").click()`);
  await evaluate(addFile);
  await sleep(1200);
  if (asked.length !== 1 || !/published by mistake/.test(asked[0])) problems.push(`[${where}] adding a file must ask once and name the risk, got ${JSON.stringify(asked)}`);
  await expect("answering No adds nothing, says so, and shows the way out", `/Not added/.test(document.querySelector("#uploadProgressList .up-row").textContent) && document.getElementById("exampleProjectBanner").checkVisibility() && document.getElementById("exampleProjectHelp").open`);
  const papers = async () => (await (await fetch(`${example.base}api/workspace`)).json()).papers.map((p) => p.id);
  if ((await papers()).includes("private-idea")) problems.push(`[${where}] the file was stored although the answer was No`);
  await shot("interaction-example-refused");
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await sleep(400);
  await evaluate(`window.scrollTo(0, 0)`);
  await overflowCheck();
  await shot("interaction-example-390");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  answer = true;
  await evaluate(addFile);
  await sleep(3000);
  await expect("answering Yes adds the file", `/Added/.test(document.querySelector("#uploadProgressList .up-row .up-state").textContent)`);
  if (asked.length !== 2) problems.push(`[${where}] every new upload must ask again, asked ${asked.length} times`);
}
}

ws.close();
proc.kill();
if (Object.keys(wordCounts).length) console.log(`Visible words above the fold at 1440x900 (budget ${WORD_BUDGET}): ${Object.entries(wordCounts).map(([v, n]) => `${v} ${n}`).join(", ")}`);
console.log(only ? `Checked part "${only}". Screenshots: ${OUT}` : `Checked ${views.length} views x 2 themes + Copilot drawer + graph/card/glossary/reader/upload/check/method-map interactions + layout at 1280/1440/1920. Screenshots: ${OUT}`);
if (problems.length) {
  console.log(`PROBLEMS (${problems.length}):\n` + problems.join("\n"));
  process.exit(1);
}
console.log("No console errors, exceptions, HTTP errors or horizontal overflow.");
process.exit(0);
