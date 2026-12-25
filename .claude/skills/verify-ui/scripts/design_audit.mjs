// Design-guideline audit for the Claimthinking Web Visualization Studio (docs/UI_GUIDELINES.md).
// Usage: node design_audit.mjs [--demo] <out-dir>  (own server, see own_server.mjs; or: <base-url> <out-dir>)
// Visits every nav view in light and dark theme with all accordions open, plus the menus, dialogs and
// the assistant drawer, and checks the measurable rules of the guideline on what is actually rendered.
// Exit code 1 if any rule is broken. Needs Node >= 22 and Chrome/Chromium (same as check_ui.mjs).
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { connectToChrome, serverFromArgs } from "./own_server.mjs";

const { base: BASE, vault: VAULT, out: OUT, only, part } = await serverFromArgs("design_audit.mjs", { demo: true, parts: ["light-views", "light-dialogs", "dark-views", "dark-dialogs", "phone"] });
mkdirSync(OUT, { recursive: true });
if (VAULT) { // a saved chat with one quote of each kind (CT-B120), so that the drawer is measured with them
  const quotes = [
    { text: '"The light centre speaks for a planet"', status: "unverified", reason: "altered", source: "s42_campaign2026", page: 12, page_text: "The equal depth in four filters and the still light centre speak for a planet and against a blend." },
    { text: '"The flat baseline speaks against starspots"', status: "verified", source: "s42_campaign2026", page: 12, cited_source: "s42_campaign2026", page_text: "The flat baseline speaks against starspots", elided: false },
    { text: '"Planet or background blend"', status: "project", ref: "H-001" },
  ];
  const content = `The report says ${quotes.map((q) => q.text).join(" and ")}.`;
  quotes.forEach((q) => { q.start = content.indexOf(q.text); q.end = q.start + q.text.length; });
  const older = 'An older answer: "never compared with any page".';
  mkdirSync(join(VAULT, ".claimthinking", "sessions"), { recursive: true });
  writeFileSync(join(VAULT, ".claimthinking", "sessions", "audit-quotes.json"), JSON.stringify({
    id: "audit-quotes", space_id: "default", title: "Quotes", updated_at: "2099-01-01T00:00:00+00:00",
    messages: [{ role: "user", content: "What does the report say?" }, { role: "assistant", source: "ollama:example", content: older },
      { role: "user", content: "And now?" }, { role: "assistant", source: "ollama:example", content, quote_check: { quotes, verified: 1, unverified: 1 } }],
  }));
}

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
const proc = spawn(chrome, ["--headless=new", "--disable-gpu", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--window-size=1440,900", "about:blank"], { stdio: "ignore" });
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
ws.addEventListener("message", (event) => {
  const m = JSON.parse(event.data);
  if (m.id && pending.has(m.id)) {
    pending.get(m.id)(m);
    pending.delete(m.id);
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

// The rules, measured on the rendered page. Keep in step with docs/UI_GUIDELINES.md.
const AUDIT = String.raw`((scopeSel, where) => {
  const FONT_SIZES = [12, 13, 14, 16, 20];         // type scale (px); hero text is marked data-ds="hero"
  const RADII = [0, 8, 12];                        // controls 8, containers 12; pills and circles are fully round
  const MIN_CONTROL = 38;                          // buttons and form fields (CLAUDE.md section 4.4)
  const MIN_TARGET = 24;                           // other clickable things (WCAG 2.2, 2.5.8)
  const JARGON = /\b(corpus|space|TLP|ACH|SHACL|MCP|num_ctx|MoE|VRAM|bridge instance)\b/i;
  const LEARN_MORE = /what is the difference|learn more|what happens|is ai needed|what do these|why\b.*\?/i;
  const EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u;
  const out = [];
  const roots = [...document.querySelectorAll(scopeSel)];
  const visible = (el) => {
    if (!el.isConnected || el.closest(".hidden, [hidden], details:not([open]) > :not(summary)")) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    return el.checkVisibility ? el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) : true;
  };
  const name = (el) => {
    const id = el.id ? "#" + el.id : "";
    const cls = typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".") : "";
    const txt = (el.getAttribute("aria-label") || el.textContent || el.placeholder || "").trim().replace(/\s+/g, " ").slice(0, 36);
    return el.tagName.toLowerCase() + id + cls + (txt ? ' "' + txt + '"' : "");
  };
  const add = (rule, el, detail) => out.push({ rule, where, el: name(el), detail });
  for (const root of roots) {
    root.querySelectorAll(".project-kpi").forEach((el) => {
      if (!visible(el)) return;
      if (el.tagName !== "BUTTON" || !document.getElementById(el.getAttribute("aria-controls"))) {
        add("metric-drill-down", el, "needs a button and a matching panel");
      }
      if (el.getBoundingClientRect().height < MIN_CONTROL) add("control-height", el, "metric is below 38px");
    });
  }
  const all = roots.flatMap((r) => [r, ...r.querySelectorAll("*")]).filter((el) => !el.closest("svg, .vendor, .pdf-page, .textLayer, canvas"));

  for (const el of all) {
    if (!visible(el)) continue;
    const cs = getComputedStyle(el);
    // Type scale: every element that renders its own text uses one of the five sizes.
    const ownText = [...el.childNodes].some((n) => n.nodeType === 3 && /[A-Za-z0-9]/.test(n.textContent));
    if (ownText && !el.closest('[data-ds="hero"]')) {
      const fs = Math.round(parseFloat(cs.fontSize) * 10) / 10;
      if (!FONT_SIZES.includes(fs)) add("type-scale", el, fs + "px");
      if (cs.textTransform === "uppercase") add("no-all-caps", el, "text-transform: uppercase");
      if (parseFloat(cs.letterSpacing) > 0.5) add("no-wide-tracking", el, cs.letterSpacing);
    }
    // Radii: 8 for controls, 12 for containers, fully round for pills and dots. Decorative,
    // animated artwork (aria-hidden) is neither a control nor a box; its projected size changes per frame.
    const rad = el.closest('[aria-hidden="true"]') ? 0 : parseFloat(cs.borderTopLeftRadius);
    const r = el.getBoundingClientRect();
    const round = rad >= Math.min(r.width, r.height) / 2 - 1;
    if (rad && !round && cs.display !== "inline" && !RADII.includes(Math.round(rad)) && r.width >= 16 && r.height >= 16) add("radius", el, Math.round(rad) + "px");
  }

  // Controls: hit targets.
  for (const root of roots) {
    root.querySelectorAll(".btn, select, input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=file]):not([type=range]), textarea").forEach((el) => {
      if (!visible(el)) return;
      const h = el.getBoundingClientRect().height;
      if (h < MIN_CONTROL - 0.5) add("control-height", el, Math.round(h) + "px < " + MIN_CONTROL);
    });
    root.querySelectorAll("button:not(.btn), [role=button], summary, a[href]").forEach((el) => {
      if (!visible(el) || getComputedStyle(el).display === "inline" || el.matches(".term")) return; // links and glossary words inside text are exempt (WCAG 2.5.8)
      const b = el.getBoundingClientRect();
      if (b.height < MIN_TARGET - 0.5) add("target-size", el, Math.round(b.height) + "px < " + MIN_TARGET);
    });
    // Forms: every field has a label; a visible label sits above its field, never beside it.
    root.querySelectorAll("input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=file]), select, textarea").forEach((el) => {
      if (!visible(el)) return;
      const lab = (el.id && document.querySelector('label[for="' + el.id + '"]')) || el.closest("label");
      const aria = el.getAttribute("aria-label") || el.getAttribute("aria-labelledby");
      if (!lab && !aria) { add("field-label", el, "no label"); return; }
      if (lab) {
        const textNode = [...lab.querySelectorAll("span, strong")].find((s) => !s.contains(el) && s.textContent.trim()) || null;
        if (textNode && visible(textNode)) {
          const t = textNode.getBoundingClientRect(), f = el.getBoundingClientRect();
          if (t.bottom > f.top + 2 && t.right <= f.left + 2 && !el.closest(".toolbar-field")) add("label-above-field", el, 'label "' + textNode.textContent.trim().slice(0, 30) + '" is beside the field');
        }
      }
      // Every field label looks the same: 13 px, semi-bold (the shared .field pattern).
      const labelText = lab && [...lab.children].find((c) => !c.contains(el) && c.matches("span, strong, legend") && c.textContent.trim());
      if (labelText && visible(labelText) && !lab.matches(".checkbox-inline, .toolbar-field, .seg-radio")) {
        const ls = getComputedStyle(labelText);
        if (Math.round(parseFloat(ls.fontSize)) !== 13 || Number(ls.fontWeight) < 600) add("label-style", el, 'label "' + labelText.textContent.trim().slice(0, 30) + '" is ' + ls.fontSize + "/" + ls.fontWeight);
      }
      if (el.placeholder && JARGON.test(el.placeholder)) add("plain-placeholder", el, el.placeholder.slice(0, 50));
    });
    // "Learn more" explanations look like links, not like content boxes.
    root.querySelectorAll("details").forEach((d) => {
      const s = d.querySelector(":scope > summary");
      if (!s || !visible(s)) return;
      if (LEARN_MORE.test(s.textContent) && !d.classList.contains("learn-more")) add("learn-more-style", s, "explanation styled as a box");
    });
    // One primary action per card, drawer and dialog.
    root.querySelectorAll(".card, .modal-dialog, .copilot-drawer, .profile-card").forEach((box) => {
      if (!visible(box)) return;
      const own = [...box.querySelectorAll(".btn-primary")].filter((b) => visible(b) && b.closest(".card, .modal-dialog, .copilot-drawer, .profile-card") === box);
      if (own.length > 1) add("one-primary", box, own.length + " primary buttons: " + own.map((b) => b.textContent.trim().slice(0, 20)).join(" | "));
    });
    // Primary buttons have their natural width (no full-width bars) on desktop.
    root.querySelectorAll(".btn-primary").forEach((b) => {
      if (!visible(b)) return;
      const box = b.closest(".modal-dialog, .card, .profile-card") || b.parentElement;
      const bw = b.getBoundingClientRect().width, cw = box.getBoundingClientRect().width;
      if (cw > 400 && bw > cw * 0.6) add("button-width", b, Math.round(bw) + "px of " + Math.round(cw) + "px");
    });
    // No emoji in headings and buttons (status marks inside result text are fine).
    root.querySelectorAll("h1, h2, h3, h4, .btn, .sub-tab, .nav-tab, summary").forEach((el) => {
      if (visible(el) && EMOJI.test(el.textContent)) add("no-emoji-in-controls", el, el.textContent.trim().slice(0, 30));
    });
    // Shared SVG icons inside controls stay decorative so screen readers read only the label.
    root.querySelectorAll("h1 svg.ui-icon, h2 svg.ui-icon, h3 svg.ui-icon, h4 svg.ui-icon, .btn svg.ui-icon, .nav-tab svg.ui-icon, .sub-tab svg.ui-icon, summary svg.ui-icon").forEach((svg) => {
      if (visible(svg) && svg.getAttribute("aria-hidden") !== "true") add("icon-aria-hidden", svg.parentElement || svg, "ui-icon missing aria-hidden=\"true\"");
    });
    // Stacked cards keep one gap (16 px).
    root.querySelectorAll(".card").forEach((c) => {
      const n = c.nextElementSibling;
      if (!n || !n.classList.contains("card") || !visible(c) || !visible(n)) return;
      const a = c.getBoundingClientRect(), b = n.getBoundingClientRect();
      if (Math.abs(a.left - b.left) > 1) return; // side by side, not stacked
      const gap = Math.round(b.top - a.bottom);
      if (gap !== 16) add("card-gap", n, gap + "px instead of 16");
    });
  }
  // Dialog close control: an icon button with a label.
  if (scopeSel.includes("modal")) {
    const c = document.getElementById("closeModalBtn");
    if (c && visible(c) && !(c.getAttribute("aria-label") && c.textContent.trim().length <= 1)) add("dialog-close", c, "close is not an icon button with aria-label");
  }
  // Column alignment: wide top-level blocks of a view share their left and right edges.
  for (const root of roots) {
    if (!root.matches(".view")) continue;
    const blocks = [...root.querySelectorAll(":scope > *")].filter((el) => visible(el) && el.getBoundingClientRect().width > root.getBoundingClientRect().width * 0.5);
    if (blocks.length < 2) continue;
    const L = Math.round(blocks[0].getBoundingClientRect().left), R = Math.round(blocks[0].getBoundingClientRect().right);
    // Home is one centered column; every other view spans the full stage width.
    for (const b of blocks.slice(1)) {
      const r = b.getBoundingClientRect();
      if (Math.abs(r.left - L) > 1 || Math.abs(r.right - R) > 1) add("column-alignment", b, Math.round(r.left) + "-" + Math.round(r.right) + " vs " + L + "-" + R);
    }
  }
  // Stacked tables with the same columns line their columns up (one grid, not one per table).
  for (const root of roots) {
    const groups = new Map();
    root.querySelectorAll("table").forEach((t) => {
      const ths = [...t.querySelectorAll("thead th")];
      if (ths.length < 2 || !visible(t)) return;
      const key = Math.round(t.getBoundingClientRect().left) + "|" + ths.map((th) => th.textContent.trim()).join("|");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(ths.map((th) => Math.round(th.getBoundingClientRect().left)));
    });
    for (const [key, lefts] of groups) {
      if (lefts.length < 2) continue;
      const first = lefts[0];
      const off = lefts.find((l) => l.some((x, i) => Math.abs(x - first[i]) > 2));
      if (off) add("table-columns-align", root, key.split("|").slice(1).join("/") + ": columns at " + off.join(",") + " vs " + first.join(","));
    }
  }
  // Cells of one table row share their middle line: single-line contents are centered at the same height.
  for (const root of roots) {
    root.querySelectorAll("tbody tr").forEach((tr) => {
      if (!visible(tr)) return;
      const mids = [];
      tr.querySelectorAll(":scope > td").forEach((td) => {
        const range = document.createRange();
        range.selectNodeContents(td);
        const rects = [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0);
        if (!rects.length) return;
        const top = Math.min(...rects.map((r) => r.top)), bottom = Math.max(...rects.map((r) => r.bottom));
        const lh = parseFloat(getComputedStyle(td).lineHeight) || parseFloat(getComputedStyle(td).fontSize) * 1.4;
        if (bottom - top <= Math.max(lh * 1.6, 40)) mids.push((top + bottom) / 2); // single-line content only
      });
      if (mids.length >= 2 && Math.max(...mids) - Math.min(...mids) > 4) add("row-alignment", tr, "cell middles differ by " + Math.round(Math.max(...mids) - Math.min(...mids)) + "px");
    });
  }
  // Disclosures look the same everywhere: no browser-default triangle next to custom markers.
  for (const root of roots) {
    root.querySelectorAll("summary").forEach((s) => {
      if (visible(s) && getComputedStyle(s).display === "list-item") add("disclosure-marker", s, "browser-default triangle");
    });
  }
  return out;
})`;

const findings = [];
const notOpened = new Set();
const run = async (scope, where) => {
  const res = (await evaluate(`${AUDIT}(${JSON.stringify(scope)}, ${JSON.stringify(where)})`)) || [];
  findings.push(...res);
};

await send("Runtime.enable");
await send("Page.enable");
await send("Page.navigate", { url: BASE });
await sleep(4000);
// The audit opens Ask AI; with auto wake-up on, that would load a sleeping local model (many GB). Never here.
await evaluate(`localStorage.setItem("ct-ai-autowake", "0")`);
const views = (await evaluate(`[...document.querySelectorAll("section.view[id^='view-']")].map((s) => s.id.slice(5))`)) || []; // every view, also those only reachable from the Tools menu
// An audit that saw nothing must not pass: no app, no verdict.
if (views.length < 5) {
  console.error(`DESIGN AUDIT FAILED: only ${views.length} views found at ${BASE}. Is the app running there?`);
  process.exit(2);
}
for (const theme of ["light", "dark"].filter((t) => part(`${t}-views`) || part(`${t}-dialogs`))) {
  await evaluate(`document.querySelector('#themeChoice [data-theme-choice="${theme}"]').click()`);
  await sleep(400);
  if (part(`${theme}-views`)) { // block not indented on purpose, as below
  for (const view of views) {
    await evaluate(`location.hash = "#${view}"`);
    await sleep(900);
    // Every sub-tab of the view, with every accordion open.
    const tabs = (await evaluate(`[...document.querySelectorAll(".view.active .sub-tab")].map((t, i) => i)`)) || [null];
    for (const t of tabs.length ? tabs : [null]) {
      if (t !== null) {
        await evaluate(`document.querySelectorAll(".view.active .sub-tab")[${t}].click()`);
        await sleep(500);
      }
      await evaluate(`document.querySelectorAll(".view.active details:not(.row-menu)").forEach((d) => (d.open = true))`);
      await sleep(250);
      await run(".topbar, .space-context-bar, .view.active, .app-footer", `${theme}/${view}${t !== null ? "/tab" + (t + 1) : ""}`);
    }
    if (theme === "light") await shot(`audit-${view}`);
  }
  // CT-B97: walk the recorded case without creating any uploads or downloading a file.
  await evaluate('location.hash = "#case"');
  await sleep(220);
  for (const step of [0, 1, 2, 3, 4, 0]) {
    const ready = await evaluate(`(() => {
      const button = document.querySelector('.case-nav [data-case-step="${step}"]');
      if (!button) return false;
      button.click();
      return document.querySelector('.case-nav [aria-pressed=true]')?.dataset.caseStep === "${step}" &&
        !!document.querySelector("#view-case.active .case-evidence");
    })()`);
    if (!ready) findings.push({ rule: "case-steps", el: "Case", where: theme, detail: "Missing step " + step });
    await run("#view-case", theme + "/case-" + step);
  }
  await evaluate('location.hash = "#constellation"');
  await sleep(220);
  const followed = await evaluate(`(() => {
    const key = () => new KeyboardEvent("keydown", {key:"Enter", bubbles:true});
    document.querySelector('#constellationSvg [data-node-id="H-001"]')?.dispatchEvent(key());
    document.querySelector("[data-follow-start]")?.click();
    const item = document.querySelector("#linkedItems [data-follow]");
    if (!item || !item.checkVisibility() || item.getBoundingClientRect().height < 38) return false;
    item.click();
    document.querySelector("[data-follow-back]")?.click();
    return document.querySelector("#linkedItems [data-follow-open]")?.textContent.includes("H-001");
  })()`);
  if (!followed) findings.push({rule: "follow-links", el: "Evidence Map", where: theme, detail: "Follow a link and return"});
  await run("#linkedItems", theme + "/follow-links");
  await shot(theme + "-follow-links");
  await evaluate('document.querySelector("#graphShowAllBtn")?.click()');
  }
  if (!part(`${theme}-dialogs`)) continue;
  // Forms that only appear on demand: the hypothesis editor.
  await evaluate(`location.hash = "#ach"`);
  await sleep(800);
  await evaluate(`document.querySelector('[data-subpanel="ach-hypotheses"]').click(); document.getElementById("newHypothesisBtn").click(); document.getElementById("hypAddRefBtn").click()`);
  await sleep(600);
  await run("#hypEditorCard", `${theme}/hypothesis-editor`);
  if (theme === "light") {
    await evaluate(`document.getElementById("hypEditorCard").scrollIntoView()`);
    await sleep(300);
    await shot("audit-hypothesis-editor");
  }
  await evaluate(`document.getElementById("hypEditCancelBtn").click()`);
  // Link cards on the Evidence Map (CT-B38): a quote link and a based-on link, in the side panel.
  for (const [label, pattern] of [["link-card-quote", "^(supports|contradicts)\\|C-"], ["link-card-based-on", "^based_on\\|"]]) {
    await evaluate(`location.hash = "#constellation"`);
    await sleep(800);
    const picked = await evaluate(`(() => { const svg = document.getElementById("constellationSvg"); const g = [...svg.querySelectorAll(".graph-node")].find((x) => x.dataset.nodeId === "H-001"); if (!g) return false; if (!g.classList.contains("is-selected")) g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); const t = [...svg.querySelectorAll(".ge-hit-top")].find((x) => new RegExp(${JSON.stringify(pattern)}).test(x.dataset.edgeKey)); if (!t) return false; t.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); return !!document.querySelector("#inspectorContent .relation-card"); })()`);
    await sleep(400);
    if (!picked) { findings.push({ rule: "link-card", el: label, where: `${theme}/${label}`, detail: "the link card did not open" }); continue; }
    await run("#inspectorPanel", `${theme}/${label}`);
    if (theme === "light") await shot(`audit-${label}`);
    await evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
  }
  // Method cards (CT-B85) in the Check view's Method map: a fired, a not fired and a planned method in
  // "This project", and one method in "All methods".
  for (const [label, mode, id] of [["method-card-fired", "project", "ach-ranking"], ["method-card-not-fired", "project", "falsification-check"], ["method-card-planned", "project", "pre-mortem"], ["method-card-catalogue", "catalogue", "ach-matrix"]]) {
    await evaluate(`location.hash = "#linter"`);
    await sleep(700);
    const picked = await evaluate(`(() => { document.querySelector('#linterSubTabs [data-subpanel="linter-methods"]').click(); document.querySelector('#methodModeGroup [data-method-mode="${mode}"]').click(); const g = [...document.querySelectorAll("#methodMapSvg .method-node")].find((x) => x.dataset.methodId === "${id}"); if (!g) return false; g.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); return !!document.querySelector("#methodInspectorContent .method-card"); })()`);
    await sleep(400);
    if (!picked) { findings.push({ rule: "method-card", el: label, where: `${theme}/${label}`, detail: "the method card did not open" }); continue; }
    await evaluate(`document.querySelectorAll("#methodInspectorContent details").forEach((d) => (d.open = true))`);
    await run("#linter-methods", `${theme}/${label}`);
    if (theme === "light") await shot(`audit-${label}`);
  }
  await evaluate(`document.querySelector('#methodModeGroup [data-method-mode="project"]').click(); document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); document.querySelector('#linterSubTabs [data-subpanel="linter-findings"]').click()`);
  // Menus, drawer and dialogs.
  await evaluate(`document.getElementById("topbarMenu").open = true`);
  await sleep(250);
  await run(".topbar-menu-popover", `${theme}/tools-menu`);
  await evaluate(`document.getElementById("topbarMenu").open = false`);
  await evaluate(`document.getElementById("copilotToggleBtn").click()`);
  await sleep(1000);
  if (await evaluate(`document.getElementById("claimthinking-snapshot").textContent.trim().startsWith("{")`)) {
    const routed = await evaluate(`(() => {
      const byId = (id) => document.getElementById(id);
      return location.hash === "#settings" && byId("snapshotSettings").checkVisibility() &&
        !byId("localAiKeyInput").checkVisibility() && !byId("copilotDrawer").checkVisibility() &&
        !byId("copilotToggleBtn").checkVisibility();
    })()`);
    if (!routed) findings.push({ rule: "snapshot-ai", el: "Ask AI", where: `${theme}/settings`, detail: "Ask AI must open Settings with the local setup guide" });
    if (theme === "light") await shot("audit-snapshot-ai-setup");
  } else {
    if (VAULT && !(await evaluate(`document.querySelectorAll("#copilotMessagesBox .reply-quote").length >= 4 && document.querySelectorAll("#copilotMessagesBox .is-failed").length === 2`))) {
      findings.push({ rule: "reply-quotes", el: "Ask AI", where: `${theme}/assistant`, detail: "the saved chat must show its marked quotes and the older answer its notice" });
    }
    await run("#copilotDrawer", `${theme}/assistant`);
    await shot(`audit-${theme}-assistant-quotes`);
    await evaluate(`document.getElementById("copilotCloseBtn").click()`);
  }
  const dialogs = [
    ["new-project", `location.hash = "#dms"; document.getElementById("newSpaceBtn").click()`],
    ["new-merged-project", `document.getElementById("newSpaceBtn").click(); setTimeout(() => { const k = document.getElementById("newSpaceKind"); k.value = "bridge"; k.dispatchEvent(new Event("change")); }, 200)`],
    ["about-view", `document.querySelector(".view.active .info-btn").click()`],
    ["glossary", `document.querySelector("[data-term='tlp']").click()`],
    ["privacy", `document.getElementById("dataPathBar").click()`],
    ["quick-jump", `document.getElementById("quickJumpBtn").click()`],
    ["hypothesis-card", `location.hash = "#ach"; setTimeout(() => document.querySelector("#hypTable [data-hyp-card]").click(), 600)`],
    ["reader", `location.hash = "#dms"; setTimeout(() => document.querySelector("#dmsTable [data-open-doc]").click(), 600)`],
    // The 14-page demo PDF (CT-B35 item 4): Split view with the page pager in the app, page text in the static demo.
    ["pdf-reader", `location.hash = "#dms"; setTimeout(() => document.querySelector("#dmsTable [data-open-doc='s42_campaign2026']").click(), 600)`],
    ["image-reader", `location.hash = "#dms"; setTimeout(() => { document.querySelector("#dmsTable [data-open-doc='s42_lightcurve']").click(); setTimeout(() => document.querySelector("#modalBody .note-box[data-note-open]").click(), 400); }, 600)`],
    ["note-form", `location.hash = "#dms"; setTimeout(() => { document.querySelector("#dmsTable [data-open-doc='vega2023']").click(); setTimeout(() => { const b = document.querySelector("#modalBody [data-note-para]"); if (b) b.click(); }, 400); }, 600)`],
    ["combine", `location.hash = "#ach"; setTimeout(() => document.getElementById("combineHypothesesBtn").click(), 600)`],
    ["proposal", `location.hash = "#ach"; setTimeout(() => document.querySelector("#hypProposals [data-open-proposal]").click(), 600)`],
    ["edit-proposal", `location.hash = "#ach"; setTimeout(() => { document.querySelector("#hypProposals [data-open-proposal]").click(); setTimeout(() => document.querySelector("#modalBody [data-proposal-edit]").click(), 300); }, 600)`],
    // CT-B99: review invitation and decision record (the static demo says why it cannot open them).
    ["invite-reviewer", `location.hash = "#radar"; setTimeout(() => document.getElementById("reviewInviteBtn").click(), 600)`],
    ["record-decision", `location.hash = "#decide"; setTimeout(() => document.getElementById("decideRecordBtn").click(), 600)`],
    // CT-B101: what a program connected over MCP may read. The static demo has no such connections.
    ...(await evaluate(`document.getElementById("liveSettings").classList.contains("hidden")`) ? [] : [["mcp-access", `fetch("/api/mcp/access", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ client: "Example editor", level: "TLP:GREEN", place: "Example provider" }) })
      .then(() => { location.hash = "#help"; setTimeout(() => { location.hash = "#settings"; }, 100); setTimeout(() => document.querySelector("#mcpAccessList [data-mcp-change]").click(), 900); })`],
      // CT-B84: the form for another place, and the decision about it.
      ["ai-place", `location.hash = "#settings"; setTimeout(() => document.getElementById("aiPlaceAddBtn").click(), 600)`],
      ["ai-decision", `fetch("/api/places/save", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ place: { kind: "cloud", name: "Example provider", operator: "Example Inc.", country: "USA", address: "https://ai.example.org/v1", model: "big-model", stores: "yes" } }) })
      .then(() => { location.hash = "#help"; setTimeout(() => { location.hash = "#settings"; }, 100); setTimeout(() => document.querySelector("#aiPlacesList [data-place-decide]").click(), 900); })`]]),
  ];
  for (const [label, open] of dialogs) {
    await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden"); document.getElementById("toastRegion").replaceChildren()`);
    await evaluate(open);
    await sleep(1600);
    // A dialog that did not open was not checked. That is fine only where the app says why
    // (e.g., the static demo cannot create projects); a silent click is a failure.
    const state = await evaluate(`({ open: !document.getElementById("modalBackdrop").classList.contains("hidden"),
      toast: (document.getElementById("toastRegion").textContent || "").trim() })`);
    if (!state?.open) {
      if (state?.toast) notOpened.add(`${label} ("${state.toast.slice(0, 70)}")`);
      else findings.push({ rule: "dialog-opens", where: `${theme}/dialog:${label}`, el: label, detail: "click opened nothing and said nothing" });
      continue;
    }
    await evaluate(`document.querySelectorAll("#modalBody details").forEach((d) => (d.open = true))`);
    await sleep(200);
    await run(".modal-dialog", `${theme}/dialog:${label}`);
    if (theme === "light") await shot(`audit-dialog-${label}`);
  }
  await evaluate(`document.getElementById("modalBackdrop").classList.add("hidden")`);
}
// Project overview, narrow screens and the public page's setup guide (block not indented on purpose).
if (part("phone")) {
await evaluate(`document.querySelector('#themeChoice [data-theme-choice="dark"]').click()`);
await evaluate(`location.hash = "#project"`);
await sleep(700);
const projectFailures = await evaluate(`(() => {
  const failures = [];
  const byId = (id) => document.getElementById(id);
  const click = (sel) => document.querySelector(sel)?.click();
  for (const status of ["done", "in_progress", "backlog"]) {
    const metric = document.querySelector('[data-roadmap-state="' + status + '"]');
    const count = Number(metric?.querySelector(".kpi-val").textContent);
    metric?.click();
    if (byId("roadmapState").value !== status || !byId("proj-roadmap").classList.contains("active") ||
        count !== byId("roadmapList").querySelectorAll("[data-feature-id]").length) failures.push(status);
  }
  const guideMetric = document.querySelector("#projectKpiGrid [data-guide-status]");
  const done = parseInt(guideMetric?.querySelector(".kpi-val").textContent, 10);
  guideMetric?.click();
  if (byId("pdfStatusFilter").value !== "implemented" || !byId("proj-pdf").classList.contains("active") ||
      done !== byId("pdfCoverageTable").querySelectorAll("[data-pdf-ref]").length) failures.push("original guide");
  const partial = document.querySelector('#guideCompareChart [data-guide-status="partial"]');
  const partlyDone = parseInt(partial?.textContent, 10);
  partial?.click();
  if (byId("pdfStatusFilter").value !== "partial" ||
      partlyDone !== byId("pdfCoverageTable").querySelectorAll("[data-pdf-ref]").length) failures.push("partly done guide items");
  click('[data-subpanel="proj-roadmap"]');
  const filter = byId("roadmapState");
  filter.value = "ALL";
  filter.dispatchEvent(new Event("change"));
  const themes = [...byId("roadmapList").querySelectorAll(":scope > details")];
  if (themes.length < 2 || themes.some((t) => t.open || !t.querySelector(".progress-strip[aria-label]"))) failures.push("topic progress");
  themes[0]?.querySelector("summary").click();
  if (!themes[0]?.open || !themes[0]?.querySelector("[data-feature-id]")) failures.push("topic list");
  return failures;
})()`);
for (const el of projectFailures || ["project overview"]) {
  findings.push({ rule: "metric-drill-down", el, where: "project", detail: "the displayed total and its list must match" });
}
await shot("audit-project-progress");
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await sleep(300);
if (await evaluate(`document.documentElement.scrollWidth > document.documentElement.clientWidth + 1`)) {
  findings.push({ rule: "overflow", el: "Project overview", where: "project/mobile", detail: "the roadmap must fit a 390px viewport" });
}
await shot("audit-project-mobile");
for (const width of [320, 390, 720]) {
  await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: true });
  await evaluate(`location.hash = "#home"; window.scrollTo(0, 0)`);
  await sleep(350);
  if (width === 390) await shot("audit-home-navigation-390");
  const issues = await evaluate(`(() => {
    const issues = [];
    const viewport = document.documentElement.clientWidth;
    const fits = (el) => {
      const box = el.getBoundingClientRect();
      return box.width > 0 && box.left >= -1 && box.right <= viewport + 1;
    };
    const menu = document.getElementById("topbarMenu");
    const trigger = menu.querySelector("summary");
    const nav = document.getElementById("topbarWorkflow");
    const tabs = [...nav.querySelectorAll("button")];
    if (!fits(trigger) || trigger.offsetHeight < 44 || nav.checkVisibility()) issues.push("the collapsed menu has a touch-size trigger");
    trigger.click();
    if (!menu.open || !fits(menu.querySelector(".topbar-menu-popover"))) issues.push("the open menu fits");
    if (nav.scrollWidth > nav.clientWidth + 1 ||
        tabs.some((tab) => !fits(tab) || tab.offsetHeight < 44)) issues.push("workflow tabs fit and can be tapped");
    tabs.at(-1).click();
    if (location.hash !== "#decide" || menu.open || document.activeElement !== trigger) issues.push("choosing a workflow tab navigates, closes the menu and restores focus");
    trigger.click();
    tabs[0].click();
    if (location.hash !== "#home") issues.push("Home is reachable from the mobile menu");
    const table = document.getElementById("homeComparisonTable");
    table.querySelectorAll("details[open]").forEach((detail) => { detail.open = false; });
    const heading = () => [...table.querySelectorAll("thead th")].filter((el) => el.checkVisibility());
    const fillsTable = (headers) => Math.abs(headers.at(-1)?.getBoundingClientRect().right -
      table.getBoundingClientRect().right) < 2;
    const picker = document.getElementById("homeComparisonTool");
    const choose = (value) => {
      picker.value = value;
      picker.dispatchEvent(new Event("change"));
    };
    if (!fits(picker) || heading().length !== 2 || !fillsTable(heading())) issues.push("Claimthinking fits by default");
    for (const option of [...picker.options].slice(1)) {
      choose(option.value);
      const headers = heading();
      if (headers.length !== 3 || headers.at(-1)?.textContent !== option.textContent || !fillsTable(headers) ||
          table.parentElement.scrollWidth > table.parentElement.clientWidth + 1) {
        issues.push("comparison fits with " + option.textContent);
      }
    }
    const summary = table.querySelector("summary");
    summary.click();
    if (!summary.parentElement.open || table.parentElement.scrollWidth > table.parentElement.clientWidth + 1) {
      issues.push("feature details open and fit");
    }
    summary.click();
    if (document.documentElement.scrollWidth > viewport + 1) issues.push("page fits the viewport");
    return issues;
  })()`);
  for (const detail of issues || ["comparison unavailable"]) {
    findings.push({ rule: "mobile-layout", el: "Home", where: `home/${width}`, detail });
  }
  await evaluate(`document.querySelector(".usp-section").scrollIntoView()`);
  await sleep(300);
  if (await evaluate(`(() => {
    const top = document.getElementById("scrollTopBtn").getBoundingClientRect();
    const ai = document.getElementById("copilotToggleBtn").getBoundingClientRect();
    return top.width && top.left < ai.right && top.right > ai.left && top.top < ai.bottom && top.bottom > ai.top;
  })()`)) findings.push({ rule: "mobile-layout", el: "Floating buttons", where: `home/${width}`, detail: "Back to top and Ask AI must not overlap" });
  await shot(`audit-home-comparison-${width}`);
  await evaluate(`(() => {
    const picker = document.getElementById("homeComparisonTool");
    picker.value = "";
    picker.dispatchEvent(new Event("change"));
  })()`);
}
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
const snapshot = await evaluate(`document.getElementById("claimthinking-snapshot").textContent.trim().startsWith("{")`);
const settingsUrl = new URL(BASE);
settingsUrl.searchParams.set("verify-ui", "settings");
settingsUrl.hash = "#settings";
if (snapshot) {
  await send("Page.navigate", { url: settingsUrl.href });
  await sleep(800);
  const setup = await evaluate(`(() => {
    const card = document.getElementById("snapshotSettings");
    const requestedApi = performance.getEntriesByType("resource").some((r) => new URL(r.name).pathname.startsWith("/api/"));
    return card.checkVisibility() && !document.getElementById("liveSettings").checkVisibility() &&
      document.getElementById("snapshotStudioRequired").checkVisibility() &&
      document.getElementById("snapshotAiLaunch").href === "http://127.0.0.1:8765/?ai-setup=ollama#settings" && !requestedApi;
  })()`);
  if (!setup) findings.push({ rule: "snapshot-ai", el: "Settings", where: "settings/deep-link", detail: "an exported page must present local setup without a backend request" });
  await evaluate(`(() => {
    const mode = document.getElementById("snapshotAiMode");
    mode.value = "key";
    mode.dispatchEvent(new Event("change"));
  })()`);
  settingsUrl.searchParams.set("verify-ui", "reload");
  await send("Page.navigate", { url: settingsUrl.href });
  await sleep(800);
  const remembered = await evaluate(`(() => {
    const mode = document.getElementById("snapshotAiMode");
    return mode.value === "key" && document.cookie.includes("ct_ai_setup=key") &&
      document.getElementById("snapshotAiLaunch").href === "http://127.0.0.1:8765/?ai-setup=key#settings" &&
      !document.getElementById("localAiKeyInput").checkVisibility();
  })()`);
  if (!remembered) findings.push({ rule: "snapshot-ai", el: "Setup choice", where: "settings/reload", detail: "remember the guest's choice in the cookie and keep key entry local" });
} else {
  settingsUrl.searchParams.set("ai-setup", "key");
  await send("Page.navigate", { url: settingsUrl.href });
  await sleep(2000);
  const handedOff = await evaluate(`(() => {
    const requests = performance.getEntriesByType("resource").map((r) => new URL(r.name));
    const firstCheck = requests.find((url) => url.pathname === "/api/system/check");
    return document.getElementById("localAiKeyDetails").open && document.getElementById("localAiKeyInput").type === "password" &&
      firstCheck?.searchParams.get("hello") === "0" && !new URL(location.href).searchParams.has("ai-setup");
  })()`);
  if (!handedOff) findings.push({ rule: "snapshot-ai", el: "Local key setup", where: "settings/handoff", detail: "the local handoff must open key entry and check models without generating text" });
}
// "Download and run it on your computer" (CT-B91): only on the public website, with the one install way
// and the guide link; at 390 px the commands scroll inside their box, never the page.
await evaluate(`location.hash = "#home"`);
await sleep(700);
const runLocal = await evaluate(`(() => {
  const block = document.getElementById("homeRunLocal");
  const cmds = document.getElementById("homeRunLocalCommands").textContent;
  return { visible: block.checkVisibility(),
    guide: document.getElementById("homeRunLocalGuide").href,
    oneWay: cmds.includes('pip install -e ".[pdf]"') && cmds.includes(".venv/bin/claimthinking serve"),
    pageOverflow: document.documentElement.scrollWidth > window.innerWidth };
})()`);
if (snapshot) {
  if (!runLocal.visible) findings.push({ rule: "run-local", el: "Home download block", where: "home/390", detail: "the public website must say how to download and start the app" });
  if (!runLocal.guide.endsWith("/docs/OFFLINE_GUIDE.md") || !runLocal.oneWay) findings.push({ rule: "run-local", el: "Home download block", where: "home/390", detail: "commands must be the one install way and link docs/OFFLINE_GUIDE.md" });
  if (runLocal.pageOverflow) findings.push({ rule: "run-local", el: "Home download block", where: "home/390", detail: "the page scrolls sideways" });
  await evaluate(`document.getElementById("homeRunLocal").scrollIntoView({ block: "center" })`);
  await sleep(300);
  await shot("audit-home-run-local-390");
} else if (runLocal.visible) {
  findings.push({ rule: "run-local", el: "Home download block", where: "home/390", detail: "the local Studio already runs on this computer; hide the download block" });
}
const replayFits = await evaluate(`(() => {
  const replay = document.getElementById("homeReplay");
  return replay.checkVisibility() && [...replay.querySelectorAll(".replay-inline .replay-node")].every((node) =>
    node.getBoundingClientRect().height >= 38 && node.scrollHeight <= node.clientHeight + 1 &&
    node.scrollWidth <= node.clientWidth + 1 && node.closest(".replay-graph").scrollWidth <=
      node.closest(".replay-graph").clientWidth + 1
  );
})()`);
if (!replayFits) findings.push({ rule: "replay-targets", el: "Replay graph", where: "home/390", detail: "every mobile node must fit its label, be at least 38px tall and stay inside the graph" });
await evaluate(`document.querySelector(".replay-final")?.scrollIntoView({ block: "center" })`);
await sleep(250);
await shot("audit-home-replay-390");
const workflowFits = await evaluate(`(() => {
  const player = document.querySelector(".workflow-player");
  const stage = document.getElementById("workflowStage");
  document.querySelector("#workflowChapters button:nth-child(2)")?.click();
  const fields = [...stage.querySelectorAll(".workflow-field")];
  const buttons = [...player.querySelectorAll("button:not([hidden])")];
  player.scrollIntoView({block: "start"});
  return player.checkVisibility() && player.scrollWidth <= player.clientWidth + 1 &&
    fields.length === 2 && fields.every((field) => field.scrollWidth <= field.clientWidth + 1) &&
    buttons.length >= 5 && buttons.every((button) => button.getBoundingClientRect().height >= 38);
})()`);
if (!workflowFits) findings.push({ rule: "workflow-player", el: "Animated walkthrough", where: "home/390", detail: "the stage and its controls must fit, including a completed form" });
await sleep(250);
await shot("audit-home-workflow-390");
}
ws.close();
proc.kill();

// Report: one line per rule and element, counted over themes and views.
const byKey = new Map();
for (const f of findings) {
  const k = `${f.rule} | ${f.el} | ${f.detail}`;
  if (!byKey.has(k)) byKey.set(k, new Set());
  byKey.get(k).add(f.where.replace(/^(light|dark)\//, ""));
}
const byRule = {};
for (const k of byKey.keys()) {
  const r = k.split(" | ")[0];
  byRule[r] = (byRule[r] || 0) + 1;
}
writeFileSync(join(OUT, "design-audit.txt"), [...byKey.entries()].map(([k, w]) => `${k} | ${[...w].join(", ")}`).join("\n") + "\n");
console.log(only ? `Design audit, part "${only}". Full list: ${join(OUT, "design-audit.txt")}` : `Design audit: ${views.length} views x 2 themes (all sub-tabs, accordions open) + Tools menu + assistant + hypothesis editor + 4 method cards + 13 dialogs. Full list: ${join(OUT, "design-audit.txt")}`);
if (notOpened.size) console.log(`Dialogs not available here, so not checked: ${[...notOpened].join("; ")}`);
if (byKey.size) {
  console.log(`GUIDELINE VIOLATIONS (${byKey.size} distinct): ` + Object.entries(byRule).map(([r, n]) => `${r} ${n}`).join(", "));
  console.log([...byKey.entries()].slice(0, 40).map(([k, w]) => `  ${k} | ${[...w].slice(0, 3).join(", ")}`).join("\n"));
  process.exit(1);
}
console.log("All measurable guideline rules hold.");
process.exit(0);
