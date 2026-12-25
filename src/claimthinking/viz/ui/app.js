/* Claimthinking Epistemic Visualization Studio (Progressive Disclosure Edition) */
(() => {
  "use strict";

  const INFO_COPY = {
    home:
      "Self-updating scrollytelling overview generated directly from docs/FEATURES.md, live benchmarks, storage metrics, and Git history.",
    constellation:
      "The Evidence Map shows your documents, quotes, hypotheses and notes, and the links between them. Click a shape or a line to see where it comes from and who recorded it; click it again to open the page that justifies it.",
    ach: [
      "One row per hypothesis: its status and how many word-for-word quotes speak against it. Click a row to see everything about it: the statement, what would prove it wrong, the quoted evidence with pages, who wrote it and all earlier versions.",
      "All hypotheses: read, edit or add hypotheses in the current project. What depends on it?: see which quotes, numbers and other hypotheses would be affected if a hypothesis changed, before you save. Compare (ACH): competing hypotheses side by side against the same evidence.",
      "Open questions: places where your own quotes disagree, are not connected yet, or where a hypothesis rests on one document. Found by fixed rules without AI, always with the quotes behind them. A question is a starting point, not a result.",
      "Generate hypotheses (combine & propose): pick two or more hypotheses or verified findings and, if you like, add your own idea. The AI proposes new hypotheses that connect them; the app checks each proposal without AI (only your items, only verified quotes, a test that could prove it wrong) and you accept, edit or reject it. Accepted proposals start as untested.",
      "Compare (ACH) follows Richards Heuer's Analysis of Competing Hypotheses: hypotheses are ranked by fewest contradictions, not by most support, because supporting evidence is easy to find for almost any idea. Untick a row there to see what happens without that piece of evidence.",
    ],
    linter:
      "Checks done by code, not AI: does every quote appear word-for-word on its page? Does every hypothesis say what would prove it wrong, and has anyone looked for counter-evidence? Do numbers with units agree once converted to the same unit? Are private items kept private?",
    benchmarks:
      "Contrasts curated reference profiles against live measured runs executed on your local Ollama instance (e.g., qwen4:35b-a3b) to show where local MoE models shine and where deterministic verifiers remain essential.",
    dms:
      "Step 1 of your research. Add documents, search them word for word, and open them in the reader to link paragraphs to hypotheses. Search shows only quotes that were found word-for-word; if nothing matches it says so instead of guessing. Every upload is logged and keeps a fingerprint (SHA-256) of the original file.",
    collab: [
      "Step 5: test your hypotheses before you rely on them.",
      "Reviews & AI challenge: send a review file to colleagues, experts or decision-makers (no account, works offline), import their answers and accept or reject each one; or let an AI play the critic of one hypothesis. The other tabs hold team tasks for AI in your code editor, research gaps and the activity log.",
    ],
    decide: [
      "Step 6: where each hypothesis stands, what is still open, and what you decided.",
      "The order follows the Hypothesis Matrix: checked quotes against a hypothesis weigh more than quotes for it. Next to it you see what reviewers said and which AI objections are still unanswered; both are opinions, not evidence. Record a decision with the hypotheses it rests on, the reasons, open risks and when to revisit it. The app keeps the status of every hypothesis at that moment, so it can tell you later when the ground under a decision has changed.",
    ],
    project: [
      "What is built, what is still missing, and what changed recently.",
      "Roadmap shows progress by topic and lets you filter the list. Select a total to see the entries behind it. Built shows which features have been verified. Original guide vs. today compares Matthias Frenzl's guide with the platform. Additional ideas from Matthias and Git changes show how the project has evolved.",
    ],
  };

  const state = {
    workspace: null,
    activeSpaceId: "default",
    selectedNodeId: null,
    selectedEdgeKey: null, // a selected link (CT-B38); a node and a link are never selected together
    graphEdges: [],
    graphTrail: [],
    activeView: "home",
    homeChapter: 0,
    workflowPlayback: null,
    submode: "graph",
    focusHyp: "ALL",
    tlpFilter: "ALL",
    showCandidates: true,
    achIncludeCandidates: true,
    achMaskedRows: new Set(),
    linterSeverity: "ALL",
    featureFilter: "ALL",
    featureCategoryFilter: "ALL",
    pdfStatusFilter: "ALL",
    roadmapLayout: "theme",
    roadmapPriority: "ALL",
    roadmapState: "ALL",
    nodePositions: new Map(),
    pinnedNodes: null,
    graphArrange: localStorage.getItem("ct-graph-arrange") === "documents" ? "documents" : "hypotheses",
    showNotes: localStorage.getItem("ct-graph-notes") !== "off",
    showLegend: localStorage.getItem("ct-graph-legend") !== "off",
    isSnapshot: false,
    benchJob: null,
    copilotTarget: null,
    copilotProposedHyp: null,
    copilotMessages: [],
    copilotSessions: [],
    activeSessionId: null,
    copilotBaselineCtx: null,
    editingHypId: null,
    consequenceResult: null,
    methodMode: null, // null: "project" when the project has hypotheses, else "catalogue" (CT-B85)
    methodSelected: null,
    ollamaStatus: null,
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // File type of a document (doc_formats.py on the server). Documents from older payloads carry
  // no format: they are Markdown records, or PDFs when the original PDF is stored.
  function docFormat(p) {
    if (p && p.format && p.format.tag) return p.format;
    return p && p.has_pdf
      ? { tag: "PDF", label: "PDF", unit: "page", kind: "text" }
      : { tag: "MD", label: "Markdown", unit: "page", kind: "text" };
  }
  // What the numbered parts of a document are called: only PDFs (and one-page notes) have pages.
  const partWord = (fmt, n = 1) => (fmt.unit === "section" ? (n === 1 ? "section" : "sections") : n === 1 ? "page" : "pages");
  const partShort = (fmt) => (fmt.unit === "section" ? "§" : "p.");
  const formatBadge = (p) => {
    const f = docFormat(p);
    return `<span class="badge badge-format" title="File type: ${esc(f.label)}">${esc(f.tag)}</span>`;
  };
  // Shared 1.6 px stroke SVG icon registry (docs/UI_GUIDELINES.md). Always aria-hidden="true" inside controls.
  const UI_ICON_BODY = {
    balance: `<path d="M6.8 15 L9 9.8 L11.2 15 Z"/><path d="M2.5 11.2 L15.5 6.8"/><circle cx="4.2" cy="7.8" r="1.7" fill="currentColor" stroke="none"/>`,
    ai_spark: `<path d="M9 1.5 L10.3 6.2 L15 7.5 L10.3 8.8 L9 13.5 L7.7 8.8 L3 7.5 L7.7 6.2 Z" fill="currentColor" stroke="none"/><path d="M14.5 11 L15.1 13.1 L17.2 13.7 L15.1 14.3 L14.5 16.4 L13.9 14.3 L11.8 13.7 L13.9 13.1 Z" fill="currentColor" stroke="none" opacity="0.78"/>`,
    pen: `<path d="M12.5 2.8 L15.2 5.5 L6.8 13.9 L3.2 14.8 L4.1 11.2 Z"/>`,
    question: `<circle cx="9" cy="9" r="6.7"/><path d="M7.1 7.2 C7.2 4.9 10.9 5 10.8 7.2 C10.7 8.6 9 8.6 9 10.2"/><path d="M9 12.6 V12.7"/>`,
    leaves: `<path d="M8 4 H4 V14 H14 V10"/><path d="M8.5 9.5 L15 3 M10.8 3 H15 V7.2"/>`,
    alert: `<path d="M9 2.5 L16 15 H2 Z"/><path d="M9 7 V10.6 M9 12.7 V12.8"/>`,
    shield_check: `<path d="M9 2 L14.5 4.3 V8.8 C14.5 12.2 12.1 14.6 9 15.6 C5.9 14.6 3.5 12.2 3.5 8.8 V4.3 Z"/><path d="M6.5 8.9 L8.3 10.7 L11.7 7.1"/>`,
  };
  function uiIconSvg(name, extraCls = "", size = 16) {
    const body = UI_ICON_BODY[name];
    if (!body) return "";
    const isFill = name === "ai_spark";
    return `<svg class="ui-icon ${extraCls}" viewBox="0 0 18 18" width="${size}" height="${size}" ${isFill ? 'fill="currentColor"' : 'fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"'} aria-hidden="true">${body}</svg>`;
  }

  // Physically accurate, colour-independent 4-state Evidence Balance (CT-B55, WCAG 1.4.1):
  // heavier evidence tips down; refuted hypotheses rest a heavy contradiction block on the triangle base.
  function balanceVisualSvg(status, opts = {}) {
    const st = String(status || "open").toLowerCase();
    const w = opts.width || (opts.compact ? 40 : 108);
    const h = opts.height || (opts.compact ? 30 : 80);
    const label = opts.ariaLabel || `Evidence balance: ${st}`;
    const hidden = opts.ariaHidden ? 'aria-hidden="true"' : `role="img" aria-label="${esc(label)}"`;
    let inner = "";
    if (st === "supported") {
      inner = `<path d="M46 72 L55 48 L64 72 Z" fill="var(--bg-surface)" stroke="var(--good)" stroke-width="2.2" stroke-linejoin="round"/>
        <line x1="20" y1="57" x2="90" y2="37" stroke="var(--ink)" stroke-width="2.6" stroke-linecap="round"/>
        <circle cx="27" cy="43" r="10.5" fill="var(--good)"/>
        <path d="M23 43.2 L25.8 46 L31.2 40.2" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="84" cy="27" r="5.5" fill="none" stroke="var(--muted)" stroke-width="1.6" stroke-dasharray="2 2"/>`;
    } else if (st === "refuted") {
      inner = `<line x1="16" y1="72" x2="98" y2="72" stroke="var(--border)" stroke-width="1.5"/>
        <path d="M46 72 L55 48 L64 72 Z" fill="var(--bg-surface)" stroke="var(--bad)" stroke-width="2.2" stroke-linejoin="round"/>
        <line x1="20" y1="28" x2="92" y2="68" stroke="var(--ink)" stroke-width="2.6" stroke-linecap="round"/>
        <circle cx="24" cy="19" r="6" fill="var(--good-soft)" stroke="var(--good)" stroke-width="1.8"/>
        <rect x="65" y="43" width="26" height="26" rx="5" fill="var(--bad)"/>
        <path d="M73 51 L83 61 M83 51 L73 61" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/>`;
    } else if (st === "contested") {
      inner = `<path d="M46 72 L55 48 L64 72 Z" fill="var(--bg-surface)" stroke="var(--warn)" stroke-width="2.2" stroke-linejoin="round"/>
        <line x1="20" y1="43" x2="90" y2="51" stroke="var(--ink)" stroke-width="2.5" stroke-linecap="round"/>
        <circle cx="26" cy="32" r="7.5" fill="var(--good-soft)" stroke="var(--good)" stroke-width="2"/>
        <path d="M23 32 H29 M26 29 V35" stroke="var(--good)" stroke-width="1.8" stroke-linecap="round"/>
        <rect x="74" y="31" width="18" height="14" rx="3" fill="var(--warn-soft)" stroke="var(--warn)" stroke-width="2"/>
        <path d="M79 38 H87" stroke="var(--warn)" stroke-width="2" stroke-linecap="round"/>`;
    } else if (st === "untested") {
      inner = `<path d="M46 72 L55 48 L64 72 Z" fill="var(--bg-surface)" stroke="var(--muted)" stroke-width="2" stroke-linejoin="round"/>
        <line x1="20" y1="46" x2="90" y2="46" stroke="var(--muted)" stroke-width="2.4" stroke-dasharray="5 3" stroke-linecap="round"/>
        <circle cx="26" cy="34" r="6.5" fill="none" stroke="var(--muted)" stroke-width="1.6" stroke-dasharray="3 2"/>
        <circle cx="84" cy="34" r="6.5" fill="none" stroke="var(--muted)" stroke-width="1.6" stroke-dasharray="3 2"/>
        <text x="55" y="24" text-anchor="middle" font-size="13" font-weight="700" fill="var(--muted)">?</text>`;
    } else {
      inner = `<path d="M46 72 L55 48 L64 72 Z" fill="var(--bg-surface)" stroke="var(--accent)" stroke-width="2.1" stroke-linejoin="round"/>
        <line x1="20" y1="46" x2="90" y2="46" stroke="var(--ink)" stroke-width="2.4" stroke-linecap="round"/>
        <circle cx="26" cy="34" r="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>
        <circle cx="84" cy="34" r="7" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>`;
    }
    return `<svg viewBox="0 0 110 80" width="${w}" height="${h}" ${hidden}>${inner}</svg>`;
  }

  // A document is drawn as a page with a folded corner; the small tag names its file type.
  // Centered on (0,0); width 34, height 42 unless a wider tag needs more room.
  function docIconSvg(tag, extraCls = "") {
    const w = Math.max(34, Math.round(String(tag || "").length * 7 + 14)), h = 42, f = 9;
    const x = -w / 2, y = -h / 2;
    return `<path class="gn-shape gn-doc ${extraCls}" d="M${x},${y} h${w - f} l${f},${f} v${h - f} h${-w} z" />`
      + `<path class="gn-doc-fold" d="M${x + w - f},${y} v${f} h${f}" />`
      + (tag ? `<text class="gn-doc-tag" y="4" text-anchor="middle">${esc(tag)}</text>` : "");
  }
  // A note is a sticky note with its lower right corner turned up (a document has the upper one).
  function noteIconSvg(w, h, extraCls = "") {
    const x = -w / 2, y = -h / 2, f = Math.min(7, h / 3);
    return `<path class="gn-shape gn-note ${extraCls}" d="M${x},${y} h${w} v${h - f} l${-f},${f} h${-(w - f)} z" />`
      + `<path class="gn-note-fold" d="M${x + w},${y + h - f} h${-f} v${f}" />`;
  }
  // A claim is a speech bubble: something a document says, quoted word for word.
  function quoteIconSvg(w, h, extraCls = "") {
    const x = -w / 2, y = -h / 2, r = 5;
    return `<path class="gn-shape gn-quote ${extraCls}" d="M${x + r},${y} h${w - 2 * r} a${r},${r} 0 0 1 ${r},${r} v${h - 2 * r} a${r},${r} 0 0 1 ${-r},${r} h${-(w - 2 * r - 10)} l-6,5 v-5 h-4 a${r},${r} 0 0 1 ${-r},${-r} v${-(h - 2 * r)} a${r},${r} 0 0 1 ${r},${-r} z" />`;
  }
  const notesFor = (paperId) => ((state.workspace && state.workspace.annotations) || []).filter((a) => a.source === paperId);

  const VALID_VIEWS = ["home", "case", "constellation", "ach", "linter", "benchmarks", "dms", "radar", "decide", "project", "settings", "help", "about"];

  // Plain-language glossary. Any element with data-term="key" opens its explanation on click.
  const GLOSSARY = {
    hypothesis: ["Hypothesis", "A testable idea that could explain your data.", "On this platform every hypothesis needs a condition that would prove it wrong (falsification condition). It stays 'untested' until someone has actively searched for counter-evidence."],
    claim: ["Claim", "A statement from a paper, backed by a word-for-word quote and its page.", "A claim only counts as evidence when its quote is found word-for-word on the cited page. The check is done by code, not by AI."],
    falsification: ["Falsification condition", "The observation that would prove a hypothesis wrong.", "Named after Karl Popper. If you cannot say what would refute an idea, it cannot really be tested. The Check step flags hypotheses without one."],
    ach: ["Hypothesis Matrix (ACH)", "A table that compares competing hypotheses against the same evidence.", "ACH (Analysis of Competing Hypotheses, Richards Heuer) ranks ideas by how much evidence contradicts them, not by how much supports them, because supporting evidence is easy to find for almost any idea."],
    tlp: ["Private / shared levels (TLP)", "How far an item may travel.", "Traffic Light Protocol: RED = private. AMBER = your lab. GREEN = trusted collaborators. CLEAR = public. AI elsewhere gets CLEAR items only, unless you allow more for a project. An item without a level counts as RED."],
    processingplace: ["Processing place", "Where a computer reads your text to answer a question.", "Three kinds: this computer, a server of yours or your institute, or a named cloud service. You choose one per project in Settings. The line at the top names it, and a question goes nowhere else."],
    vaultstatus: ["Vault status", "The line at the top: does anything leave this computer, and to whom?", "It checks where your files lie, who can open the app, where AI computes and which programs may read the project. It shows the least private answer. Green: everything stays here. Orange: something leaves, and the line says where to. Red: private items lie open although nobody decided that. Grey: a check was not possible, so do not rely on it."],
    space: ["Project", "One isolated research project with its own documents and hypotheses.", "Nothing leaks between projects. Asking the AI inside one project never changes another project."],
    bridge: ["Merged project (Bridge)", "A new project that combines two or more projects without changing them.", "Like a branch in version control: you can read the source projects' documents and hypotheses, add new hypotheses and ask questions, while the originals stay untouched. Private items can be filtered out so the merged project can be shared."],
    digest: ["Document summary (digest)", "A short summary, key points and a map of which pages cover which topics.", "Created automatically for each document. It helps the AI and the deep search find the right pages in large libraries. It is a summary, not evidence: always check the source page."],
    assistant: ["AI Assistant", "A chat that knows your project: documents, hypotheses and checks.", "By default it runs on a free local model (Ollama) on your computer. Your conversation is saved per project and survives page reloads. When a question is too hard for the local model, use 'Continue in a frontier model'."],
    quotecheck: ["Quote check in AI answers", "Code compares every passage in quotation marks with the page the answer names.", "Word for word means: the page holds exactly these words. Only line breaks, the first letter and punctuation at the end may differ. A gap shown as … is accepted if all parts stand on the page in this order. One or two words count as a term and are mostly not checked. The check does not say whether the AI's conclusion is right."],
    context: ["Context window", "How much text the AI model can consider at once.", "Measured in tokens (about 4 characters each). Every question re-sends the project overview and the chat so far. When the chat gets too long, older messages are summarized automatically so nothing important is lost."],
    "ai-synthesis": ["AI synthesis", "An idea or interpretation suggested by an AI model.", "You can compare it with verified evidence and decide whether to test it as a hypothesis."],
    sha256: ["Fingerprint (SHA-256)", "A code calculated from a file or model that identifies the exact version.", "A change to the file gives a different fingerprint. The source fingerprint helps others check they are using the same archived file."],
    localai: ["Local AI", "An AI model that runs on your own computer; nothing leaves it.", "Used for Ask AI, document summaries and suggestions. 'Asleep' (not loaded) means it is installed but not in memory: the first answer then takes about 10–25 s while it loads. Adding and reading documents never needs it."],
    ollama: ["Ollama", "Free software that runs AI models on your own computer.", "Install it from ollama.com, then download a model (for example qwen4:35b-a3b). Nothing you send to it leaves your computer."],
    accesskey: ["Local access key", "A secret that lets your Studio use an Ollama service on this computer.", "Standard Ollama works without a key. If your local service asks for one, enter it in the local Studio. The Studio keeps the key until you remove it or close the app."],
    frontier: ["Frontier model", "The most capable cloud AI models, such as Claude, GPT or Gemini.", "Stronger at long multi-paper reasoning, but your text leaves your computer. Use them only for content you are allowed to share."],
    mcp: ["MCP connection", "A standard way for AI tools in your editor to use this app.", "Model Context Protocol. With it, Claude Code, Cursor or VS Code can list your hypotheses, search your papers and complete tasks you queued here, using your own subscription. They get public items only, unless you allow more for a program in Settings."],
    ocr: ["Text recognition (OCR)", "Turning a scanned image of a page into searchable text.", "Optical character recognition. Scanned PDFs are pictures of pages without a text layer, so nothing can be searched or quoted. This app does not do OCR yet: run it first (for example with Adobe Acrobat or the free tool ocrmypdf) and upload the result. After every PDF upload you get a warning if pages have no text."],
    annotation: ["Note (annotation)", "Something you noticed at one place in a document, written next to it.", "A note points at a paragraph, a marked passage or a box you draw on an image. Unlike a hypothesis it claims nothing and is not evidence; it records what you noticed, for example 'this axis is logarithmic'. You can link it to hypotheses it concerns. A note is never less private than its document. Each note is a Markdown file in the annotations folder, in the W3C Web Annotation format when exported."],
    review: ["Review file", "One web page you send to a colleague, an expert or a decision-maker, asking for their view on some hypotheses.", "It holds only the hypotheses you chose, their quotes and the text they are based on; private items are never in it. The person opens it in any browser, without an account and without internet, says whether each hypothesis holds up, comments, may add own hypotheses, and saves an answer file for you. You import it under 5 Challenge & Team; each answer waits until you accept or reject it."],
    challenge: ["AI challenge", "An AI plays the critic of one hypothesis: the strongest objection, other explanations, and which result would settle the question.", "It is AI synthesis, not evidence. Code removes citations of findings that are not linked to the hypothesis. Write your answer next to each challenge; unanswered challenges stay on the list of open points in 6 Decide."],
    decision: ["Decision record", "What you decided, which hypotheses it rests on, why, and what would make you revisit it.", "The app keeps the status of every hypothesis at the moment of the decision. When a hypothesis it rests on changes later (for example from supported to contested), 6 Decide marks the decision for review."],
    mcda: ["Weighted comparison (MCDA)", "A transparent way to compare options across multiple criteria (monetary and non-monetary) using fixed weights.", "Multi-Criteria Decision Analysis (Nutzwertanalyse). It computes both a Weighted Sum score (0–100) and a TOPSIS closeness score, flags dominated options on the Pareto frontier, and shows how much a weight would need to shift before the winner changes."],
    topsis: ["TOPSIS", "Ranks options by how close they are to the best possible score and how far from the worst.", "Technique for Order Preference by Similarity to Ideal Solution (Hwang & Yoon, 1981). A value near 1.0 means the option sits close to the ideal across weighted criteria; near 0.0 means close to the worst."],
    pareto: ["Pareto frontier", "The options where no other option is better on every criterion at the same time.", "If option A beats option B on every criterion (or ties on some and beats on at least one), B is dominated and sits off the Pareto frontier. Picking among frontier options always involves an explicit trade-off."],
    sensitivity: ["Tipping-point sensitivity", "How much a single criterion weight must change before another option takes rank 1.", "If a small change (under 20%) flips the winner, the ranking is marked critical/fragile. Large changes (over 50%) mean the recommendation is stable."],
    "criteria-lock": ["Criteria lock", "Freezes criteria and weights with a timestamp and SHA-256 fingerprint before scoring.", "Prevents quiet post-hoc weight adjustments to force a preferred outcome. Once locked, any change to names, weights or directions requires a written reason that stays visible in the weight-change history."],
    cba: ["Cost-benefit analysis (CBA)", "Evaluates monetary costs and benefits separately from non-monetary criteria, with source checks on every figure.", "Kosten-Nutzen-Rechnung (KNR). Every line item carries low / base / high bounds and a source status (verified quote, attributed estimate, or unverified). Non-monetary criteria stay in MCDA instead of being forced into fake currency values."],
    npv: ["Net present value (NPV)", "Total discounted benefits minus total discounted costs over the chosen time horizon.", "A positive NPV means benefits outweigh costs after accounting for time value of money (discount rate). The range worst–best pairs high costs with low benefits against low costs with high benefits."],
    irr: ["Internal rate of return (IRR)", "The annual discount rate at which NPV becomes zero.", "Shows the project's effective annual return rate. Undefined when all cashflows share the same sign or never cross zero in the tested range."],
    tco: ["Total cost of ownership (TCO)", "All one-time and recurring costs over the horizon, discounted to present value.", "Includes upfront investment, operating expenses, maintenance, and exit costs — not just the purchase price."],
    tornado: ["Tornado sensitivity", "Ranks which single cost or benefit item swings NPV the most between its low and high bound.", "Bars are sorted largest swing first so decision-makers see immediately which three assumptions need the strongest evidence."],
    montecarlo: ["Monte-Carlo simulation", "Runs thousands of deterministic-seed scenarios across every item's low / base / high triangle bounds.", "Reports P10 (downside), P50 (median), P90 (upside), and the share of runs with positive NPV. Always reproducible because the seed is stored."],
    bjr: ["Business Judgment Rule (BJR)", "Legal safe-harbour requiring boards to prove a careful, conflict-free decision process.", "Under Austrian (§ 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG) and German (§ 93 Abs. 1 S. 2 AktG) law, directors carry the burden of proof in liability disputes. This checklist supports structured documentation — it is not legal advice."],
    dissent: ["Dissenting opinion", "A recorded, tamper-evident objection preserved inside the decision snapshot.", "Under § 84 Abs. 2 AktG, recording a dissenting opinion protects members who object. Each entry gets a SHA-256 hash; overriding it requires an explicit written override reason without erasing the objection."],
    "decision-debt": ["Decision debt", "Tracks open or deferred decisions with an owner, deadline, and estimated weekly delay cost.", "Prevents uncomfortable decisions from being quietly shelved. Every deferral requires a written reason preserved permanently in the deferral log."],
    "eu-ai-act": ["EU AI Act Art. 50 provenance", "Mandatory transparency metadata distinguishing verified human evidence from AI synthesis.", "In force since 2026-08-02. Every Board Dossier logs the processing place, models used, code-verified quote count, and human oversight statement."],
    lens: ["Domain lens", "Switches the 6 workflow labels between Research, Business, and Personal.", "Your files, deterministic checks, and privacy rules stay identical across all lenses — only the vocabulary adapts to your audience."],
    "game-theory": ["Game theory", "Mathematical models for strategic decisions where outcomes depend on multiple parties' choices.", "Includes Nash/Kalai-Smorodinsky bargaining, BATNA/ZOPA, Prisoner's Dilemma, Stag Hunt, Chicken, Repeated Games, Shapley, Adjusted Winner, and Knaster. Uses pure deterministic code synced with Peacethinking via shared fixtures."],
    "principal-agent": ["Principal-agent problem", "When a decision-maker or department has different incentives than the organization as a whole.", "Flags stakeholders whose preferred option differs from the organization's top choice, and highlights veto-holders who could block implementation."],
    "optimal-stopping": ["Optimal stopping (37% rule)", "Deciding when to stop searching sequential candidates and commit to the next best option.", "Explores the first k* candidates to set a benchmark (exact harmonic rule approaching N/e ≈ 36.8%), then picks the first later candidate that strictly beats that benchmark."],
    "minimax-regret": ["Minimax regret (Savage)", "Choosing the option with the smallest worst-case missed opportunity when state probabilities are unknown.", "Compares every option against the best outcome in each future state (deep uncertainty), alongside Wald Maximin, Laplace, and Hurwicz."],
    zopa: ["ZOPA (Zone of Possible Agreement)", "The overlap between every party's acceptable range in a negotiation.", "If no overlap exists, a deal cannot close until at least one party adjusts its expectations or expands the package."],
    batna: ["BATNA (Best Alternative to Negotiated Agreement)", "Each party's strongest outside option if talks fail.", "A rational party accepts a proposal only when its payoff meets or beats its BATNA."],
    shapley: ["Shapley value", "Each participant's fair share based on average marginal contribution across all coalitions.", "Exact over all permutations for up to 5 participants and deterministic Monte Carlo above 5, matching Peacethinking bit-for-bit."],
    condorcet: ["Condorcet winner", "An option that beats every other option in a head-to-head majority vote.", "If preferences form a cycle (A beats B, B beats C, C beats A), no Condorcet winner exists and committee votes can depend on agenda order."],
    irv: ["Instant runoff voting (IRV)", "Ranked-choice voting that eliminates the lowest first-choice option round by round.", "Claimthinking runs IRV alongside Condorcet pairwise checks to flag when the elimination order changes the winner."],
    "brier-score": ["Brier score", "Measures forecast accuracy from 0 (perfect) to 1 (worst) by averaging squared probability errors.", "Decomposes into Reliability (calibration error, lower is better), Resolution (discrimination, higher is better), and Uncertainty (base rate)."],
    calibration: ["Forecast calibration", "Tracks whether events predicted at 80% actually happen about 80% of the time.", "Logs open predictions and resolved outcomes with Brier score, Expected Calibration Error (ECE), and Platt scaling synced with Peacethinking."],
    "decision-playbook": ["Decision playbook", "Combines pinned mandatory workflow gates with automatic fact-based method suggestions.", "Inspired by Peacethinking's workflow editor: templates pin minimum compliance gates (e.g., KO -> MCDA lock -> quote proof -> BJR), while 9 transparent rules suggest extra tools whenever concrete risk signals appear."],
    "two-way-door": ["1-Way vs. 2-Way Door", "Distinguishes reversible low-stakes decisions from costly irreversible commitments.", "2-Way Doors should be decided quickly with light framing (10-10-10 / WRAP); 1-Way Doors trigger full MCDA, CBA, veto checks, and governance dossiers."],
    "ko-criteria": ["KO criteria (Satisficing)", "Mandatory pass/fail requirements that eliminate unsuitable options before weighted scoring.", "Keeps procurement and vendor shortlists clean by removing non-compliant options early instead of letting low price offset a broken legal requirement."],
    "case-migration": ["Case migration (ct-pt-case-v1)", "Open JSON format to move a decision case between Claimthinking and Peacethinking.", "Exports verified quotes, criteria, stakeholder roles, and objections under TLP privacy checks (with optional pseudonymization). Imports mediated options back as untested TLP:RED hypotheses."],
    document: ["Document", "A file you added: a paper, a book chapter, a Word file, your own text or an image.", "On the Evidence Map a document is drawn as a page with a folded corner. The short tag on the page (PDF, DOCX, MD, TXT, IMG …) names its file type. Click it to see its summary and the hypotheses it is used for; click it again to open it in the reader."],
    docformat: ["File type", "What kind of file a document came from: PDF, Word, Markdown, plain text, LaTeX, BibTeX or image.", "Shown as a short tag on each document on the Evidence Map, the list and the reader. Only PDFs have real pages. Word and LaTeX files are split into sections at their headings, so places are given as section numbers, never as invented page numbers. Images have no text: you work with them through notes."],
    bibtex: ["BibTeX file (.bib)", "A list of references, as exported by Zotero, JabRef, Mendeley or Overleaf.", "It contains titles, authors, years and often abstracts, but never the full paper. Each entry becomes a document with one page holding the abstract. To read and quote the paper, add its PDF afterwards (+ Add PDF in the document list)."],
    meaningsearch: ["Search by meaning", "Finds passages that say the same thing in other words, also across languages.", "A small language model on this computer compares your question with every passage. A German question finds an English page. Your texts stay on this computer. Without the model the app searches by words only and says so."],
    maxims: ["Method rules (maxims)", "Your rules for how to research, written in maxims.md, for example 'prefer measurements over simulations'.", "They steer method only, never conclusions. Because rules can also hide inconvenient evidence, search can run twice, with and without them, and show whether the ranking changes (the 'counter-probe')."],
    searchindex: ["Search index", "A fast lookup table of every word in your documents.", "Built automatically from your files and updated after every upload. It is a cache: deleting it loses nothing, it is rebuilt from the plain-text files. Update it by hand only after editing files outside this app."],
    shacl: ["Rules for the knowledge graph (SHACL)", "Machine-checkable rules every claim and hypothesis must follow.", "SHACL is a W3C standard for checking linked data, for example 'every hypothesis needs a falsification condition' or 'every claim needs a page'. The Check step runs these rules without AI."],
    hypstatus: ["Status of a hypothesis", "Where a hypothesis stands right now.", "untested = nobody has searched for counter-evidence yet. open = being worked on. supported = evidence speaks for it and none against. contested = quotes speak for and against it. refuted = its falsification condition was met. The status never becomes 'strong' without a search for counter-evidence."],
    contradiction: ["Quotes against", "How many quoted statements from papers speak against a hypothesis.", "Only quotes that were found word-for-word on their page count. In the comparison (ACH), contradictions weigh more than support: one solid contradiction can rule an idea out, while support is easy to find for almost anything."],
    evidencemap: ["Evidence Map", "A picture of your documents, quotes, hypotheses and notes and how they are linked.", "Step 3. Each shape is something you can click: a document, a quote (claim), a hypothesis or a note. Each line is a link: a quote supports or contradicts a hypothesis, a hypothesis is based on a page, a note is about a document. Click a shape or a line to see where it comes from; click it again to open the page. The map is for people; the machine-readable form behind it is called the knowledge graph."],
    relation: ["Link (relation)", "A line on the Evidence Map that joins two items, for example a quote that contradicts a hypothesis.", "Click a line to see its card: what kind of link it is, which two items it joins, the quote and page that justify it, whether a researcher has reviewed it and how private it is. Click it again to open that page. A link that no page shows says so."],
    methodmap: ["Method map", "A map of research methods and how one feeds into the next.", "Step 4 Check, second tab. Each shape is a method. A square runs by itself: code checks your files, without AI. A circle is guided: you do the thinking and the app shows you where. In 'This project' a filled shape fires: facts in your files call for it, and its card names them. 'All methods' shows the same map as a catalogue with sources. No AI and no score decide what fires: each method has one fixed rule."],
    fires: ["Fires (a method)", "Facts in your project call for this method.", "Each method has one fixed rule, for example 'two hypotheses answer the same question'. When the rule matches your files, the method fires, and its card names the hypotheses or quotes that made it fire. The rule never uses a score, so you can always check why it fired."],
    selfrun: ["Runs by itself", "Code does this method for you, without AI, each time the project is checked.", "For example the quote check compares each quote with its page word for word. You only read the result and decide what to do."],
    guided: ["Guided method", "You do the thinking; the app shows you where and keeps the result.", "For example writing a falsification condition or searching for counter-evidence. The app points at the hypothesis that needs it and opens the right place to work."],
    toulmin: ["Argument fields (Toulmin)", "The parts of an argument: claim, grounds, warrant, backing, qualifier and rebuttal.", "From Stephen Toulmin (1958). The grounds are the evidence; the warrant says why the evidence supports the claim; the rebuttal names when the claim would not hold. A hypothesis without warrant or rebuttal has a gap in its argument."],
    premortem: ["Pre-mortem", "Imagine your leading hypothesis has turned out wrong, then write down why.", "From Gary Klein (2007). Asking 'what most likely made it fail?' before you build on an idea brings up weak points that ordinary review misses."],
    processtracing: ["Process tracing", "Tests that say how strongly one piece of evidence speaks for a hypothesis.", "From Stephen Van Evera (1997) and Andrew Bennett (2010). A hoop test: the hypothesis must show this, or it fails. A smoking gun: only this hypothesis explains it, so finding it strongly supports it."],
    bayes: ["Bayes worksheet", "Update how much you believe each hypothesis, one piece of evidence at a time.", "For each quote you estimate how likely you would see it if each hypothesis were true. Evidence that is likely under one hypothesis and unlikely under the others moves your belief most. Based on Fairfield and Charman (2022)."],
    workinghyps: ["Multiple working hypotheses", "Keep several explanations in play at once, not one favourite.", "From T. C. Chamberlin (1890) and J. R. Platt's 'strong inference' (1964). With only one explanation in view, every fitting observation looks like support. With rivals, you look for the observation that tells them apart."],
    triangulation: ["Triangulation", "Support from sources that do not share the same weakness.", "If all support comes from one paper, one team or one instrument, one error can carry everything. Support from another method, team or data set is much harder to explain away."],
    steelman: ["Strongest case against it (steelman)", "Write the best argument against your own hypothesis, as its smartest critic would.", "The opposite of a straw man. Looking for cases your hypothesis cannot explain (negative case analysis) shows its limits before reviewers do."],
    causaldiagram: ["Causal diagram", "A drawing of what causes what, including other causes that could produce the same effect.", "Based on Judea Pearl's work on causality. A hypothesis that says 'X causes Y' must rule out that something else (a confounder) causes both, or causes Y alone."],
    pcheck: ["Recomputing p-values", "Check that a reported p-value fits its test statistic.", "A paper that reports 't(28) = 2.10, p = .045' gives enough to recompute p. The tool statcheck (Nuijten et al. 2016) found such mismatches in about half of the psychology papers it checked; most are typos, some change a conclusion."],
    grim: ["GRIM test", "Checks whether a reported mean is possible at all.", "From Brown and Heathers (2017). With 28 people answering in whole numbers, the mean must be a multiple of 1/28; a reported mean of 3.45 is impossible. It only applies to data made of whole numbers."],
    job: ["Background job", "Long work that runs while you continue.", "Summarizing hundreds of documents or a deep search can take minutes. Jobs show a progress bar, can be cancelled, and are still listed after a page reload."],
  };

  // ------------------------------------------------------------------ CT-B113 EN / DE (AT/DE/CH) UI language pack
  function currentLang() {
    try {
      const qs = new URLSearchParams(window.location.search || "");
      const qp = (qs.get("lang") || "").toLowerCase();
      if (qp.startsWith("de")) return "de";
      if (qp.startsWith("en")) return "en";
      const saved = (localStorage.getItem("claimthinking_lang") || "").toLowerCase();
      if (saved.startsWith("de")) return "de";
    } catch (_err) { /* ignore storage restrictions */ }
    return "en";
  }
  function activeUiPack() {
    const lang = currentLang();
    const packs = (state.workspace && state.workspace.i18n) || {};
    return packs[lang] || packs.en || null;
  }
  function applyLanguage(lang, remember = true) {
    const eff = String(lang || "en").toLowerCase().startsWith("de") ? "de" : "en";
    if (remember) { try { localStorage.setItem("claimthinking_lang", eff); } catch (_err) {} }
    document.documentElement.lang = eff;
    document.querySelectorAll("#langChoice [data-lang-choice]").forEach((b) => {
      const on = b.dataset.langChoice === eff;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
    applyActiveLens(activeLens());
    startWording();
  }

  const activeLens = () => (((state.workspace || {}).active_space) || {}).lens || "research";

  /* ---------------- CT-B119: wording by reader and language ----------------
     Screens are written once, in English, for research. For a business project the packs swap a few
     words ("hypothesis" -> "option"), and the German pack translates whole texts. Only a text that
     matches an entry completely is replaced. Quotes, pages and code are never touched: a verbatim
     quote must stay verbatim. */
  const WORDING_KEEP = "script, style, code, pre, kbd, textarea, blockquote, [contenteditable], .quote-box, .question-quote, .hc-excerpt, .reader-split, [data-verbatim], #activeSpaceSelect, #copilotMessagesBox";
  const WORDING_ATTRS = ["title", "placeholder", "aria-label"];
  let wording = null; // { exact: Map, patterns: [[RegExp, template]] } or null when nothing is replaced
  let wordingObserver = null;
  const wordingOriginals = new Map(); // node -> [original, shown]
  function buildWording() {
    const packs = (state.workspace && state.workspace.i18n) || {};
    const lensWords = ((packs.en || {}).lens_strings || {})[activeLens()] || {};
    const de = currentLang() === "de" ? ((packs.de || {}).strings || {}) : null;
    const pairs = new Map(Object.entries(lensWords));
    if (de) {
      Object.entries(de).forEach(([en, txt]) => { if (!pairs.has(en)) pairs.set(en, txt); });
      Object.entries(lensWords).forEach(([en, biz]) => pairs.set(en, de[biz] || biz));
    }
    if (!pairs.size) return null;
    const exact = new Map(), patterns = [];
    pairs.forEach((txt, en) => {
      if (!/\{[nx]\d?\}/.test(en)) { exact.set(en, txt); return; }
      const names = [];
      const source = en.split(/(\{[nx]\d?\})/).map((part) => {
        if (!/^\{[nx]\d?\}$/.test(part)) return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        names.push(part);
        return part[1] === "n" ? "([-\\d.,]+)" : "(.+?)";
      }).join("");
      patterns.push([new RegExp(`^${source}$`), txt, names]);
    });
    return { exact, patterns };
  }
  function reword(raw) {
    const text = raw.replace(/\s+/g, " ").trim();
    if (!wording || !text || !/[A-Za-z]/.test(text)) return raw;
    let out = wording.exact.get(text);
    if (out === undefined) {
      for (const [re, tpl, names] of wording.patterns) {
        const m = re.exec(text);
        if (m) { out = names.reduce((acc, name, i) => acc.split(name).join(m[i + 1]), tpl); break; }
      }
    }
    return out === undefined ? raw : raw.match(/^\s*/)[0] + out + raw.match(/\s*$/)[0];
  }
  const t = (text) => reword(text);
  function rewordTree(root) {
    if (!wording) return;
    const doText = (node) => {
      const parent = node.parentElement;
      if (!parent || parent.closest(WORDING_KEEP)) return;
      const next = reword(node.data);
      if (next !== node.data) { wordingOriginals.set(node, [node.data, next]); node.data = next; }
    };
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) doText(walker.currentNode);
    const attrSel = WORDING_ATTRS.map((a) => `[${a}]`).join(",");
    [...(root.matches(attrSel) ? [root] : []), ...root.querySelectorAll(attrSel)].forEach((el) => {
      if (el.closest("blockquote, .quote-box, .hc-excerpt, [data-verbatim]")) return;
      WORDING_ATTRS.forEach((a) => {
        const cur = el.getAttribute(a);
        const next = cur && reword(cur);
        if (next && next !== cur) { wordingOriginals.set(el.getAttributeNode(a), [cur, next]); el.setAttribute(a, next); }
      });
    });
  }
  function startWording() {
    if (wordingObserver) wordingObserver.disconnect();
    wordingOriginals.forEach(([original, shown], node) => {
      if (node.nodeType === 3 ? node.data === shown : node.value === shown) {
        if (node.nodeType === 3) node.data = original; else node.value = original;
      }
    });
    wordingOriginals.clear();
    wording = buildWording();
    if (!wording) return;
    rewordTree(document.body);
    wordingObserver = wordingObserver || new MutationObserver((records) => {
      records.forEach((r) => {
        if (r.type === "childList") r.addedNodes.forEach(rewordTree);
        else if (r.type === "characterData") rewordTree(r.target);
        else rewordTree(r.target);
      });
      wordingOriginals.forEach((_v, node) => { if (!(node.nodeType === 3 ? node.isConnected : node.ownerElement && node.ownerElement.isConnected)) wordingOriginals.delete(node); });
      wordingObserver.takeRecords(); // our own changes
    });
    wordingObserver.observe(document.body, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: WORDING_ATTRS });
  }

  function openGlossary(key) {
    const pack = activeUiPack();
    const gDe = pack && pack.lang === "de" && pack.glossary_de ? pack.glossary_de[key] : null;
    const g = gDe || GLOSSARY[key];
    if (!g) return;
    const allLabel = pack && pack.lang === "de" ? "Alle Erklärungen (Hilfe)" : "All explanations (Help → Words used here)";
    openModal(g[0], `<p style="font-size:14px;margin-top:0;"><strong>${esc(g[1])}</strong></p><p class="muted">${esc(g[2])}</p><p style="margin-top:14px;"><button type="button" class="btn btn-ghost btn-sm" data-goto-view="help">${esc(allLabel)}</button></p>`);
  }

  async function apiGet(path) {
    const res = await fetch(path);
    if (!res.ok) throw new Error(`HTTP ${res.status} on ${path}`);
    return res.json();
  }

  async function ensurePaperPages(paper) {
    // Page text is loaded per document; the workspace payload only carries page counts.
    if (!paper || !paper.pages_lazy || (paper.pages && paper.pages.length) || state.isSnapshot) return paper;
    const res = await apiGet(`/api/papers/pages?space=${encodeURIComponent(state.activeSpaceId || "default")}&id=${encodeURIComponent(paper.id)}`);
    paper.pages = res.pages || [];
    return paper;
  }

  /* ---------------- Busy feedback for every async action (CLAUDE.md §4.9) ----------------
     1. runBusy(): explicit, with a working label and a seconds counter. Use it for anything that
        can take more than a moment, above all calls to the local AI.
     2. Safety net: a click (or form submit) that starts a request marks its button busy until the
        answer arrives, so no button that waits on the server ever looks dead. */
  const BUSY_MIN_MS = 450; // long enough to be seen, short enough not to slow anyone down
  async function runBusy(el, workingText, fn) {
    if (!el) return fn();
    if (el.getAttribute("aria-busy") === "true") return undefined; // a second click while working does nothing
    const started = performance.now();
    const isButton = el.tagName === "BUTTON";
    const wasDisabled = isButton && el.disabled;
    const original = el.innerHTML;
    const label = document.createElement("span");
    label.className = "busy-label";
    label.textContent = workingText;
    el.style.minWidth = `${el.offsetWidth}px`; // no jumping layout while the label changes
    el.replaceChildren(label);
    el.setAttribute("aria-busy", "true");
    el.classList.add("is-busy");
    if (isButton) el.disabled = true;
    const tick = setInterval(() => {
      const sec = Math.round((performance.now() - started) / 1000);
      if (sec >= 2) label.textContent = `${workingText} ${sec} s`;
    }, 500);
    try {
      return await fn();
    } finally {
      const left = BUSY_MIN_MS - (performance.now() - started);
      if (left > 0) await new Promise((r) => setTimeout(r, left));
      clearInterval(tick);
      // If the action itself wrote a new label (e.g. a status pill), keep it; otherwise restore.
      if (el.contains(label)) el.innerHTML = original;
      el.style.minWidth = "";
      el.removeAttribute("aria-busy");
      el.classList.remove("is-busy");
      if (isButton) el.disabled = wasDisabled;
    }
  }

  // Status pills are re-rendered by background polls; keep the spinner while a check started by a click still runs.
  function setStatusClass(el, cls) {
    el.className = cls;
    if (el.getAttribute("aria-busy") === "true") el.classList.add("is-busy");
  }

  let busyOrigin = null;
  const autoBusyCount = new WeakMap();
  function trackActionOrigin(el) {
    busyOrigin = el;
    setTimeout(() => { if (busyOrigin === el) busyOrigin = null; }, 0);
  }
  document.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest("button, [role='button'], summary.btn, a.btn");
    if (el && !el.hasAttribute("data-no-busy")) trackActionOrigin(el);
  }, true);
  document.addEventListener("submit", (e) => {
    const el = e.submitter || (e.target.querySelector && e.target.querySelector("[type='submit'], button:not([type])"));
    if (el && !el.hasAttribute("data-no-busy")) trackActionOrigin(el);
  }, true);
  if (window.fetch) {
    const nativeFetch = window.fetch.bind(window);
    window.fetch = (...args) => {
      const origin = busyOrigin;
      const p = nativeFetch(...args);
      if (origin && origin.isConnected && origin.getAttribute("aria-busy") !== "true") {
        autoBusyCount.set(origin, (autoBusyCount.get(origin) || 0) + 1);
        origin.classList.add("is-busy", "is-auto-busy");
        origin.setAttribute("aria-busy", "true");
        const started = performance.now();
        const done = () => {
          const left = BUSY_MIN_MS - (performance.now() - started);
          setTimeout(() => {
            const n = (autoBusyCount.get(origin) || 1) - 1;
            autoBusyCount.set(origin, n);
            if (n <= 0) {
              origin.classList.remove("is-busy", "is-auto-busy");
              origin.removeAttribute("aria-busy");
            }
          }, Math.max(0, left));
        };
        p.then(done, done);
      }
      return p;
    };
  }

  async function apiPost(path, body, signal = undefined) {
    const res = await fetch(path, {
      method: "POST",
      // What the line at the top shows. If a question would go somewhere else, the server sends nothing.
      headers: { "Content-Type": "application/json", "X-Claimthinking-Place": (state.dataPath && state.dataPath.shown) || "" },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok) {
      const txt = await res.text();
      let msg = txt || `HTTP ${res.status}`;
      let code = "", level = "";
      try {
        const data = JSON.parse(txt);
        if (data && data.error) msg = String(data.error);
        code = (data && data.code) || "";
        level = (data && data.level) || "";
      } catch (_) { /* not JSON: keep the text */ }
      const err = new Error(msg);
      err.status = res.status;
      err.code = code;
      err.level = level;
      throw err;
    }
    return res.json();
  }

  async function init() {
    const snapshotText = $("claimthinking-snapshot")?.textContent.trim();
    if (snapshotText && snapshotText.startsWith("{")) {
      state.isSnapshot = true;
      state.workspace = JSON.parse(snapshotText);
    }
    if (state.workspace?.start_view === "case" && !location.hash) history.replaceState(null, "", "#case");
    initTheme();
    bindNavigation();
    $("appRestartBtn").addEventListener("click", (e) => restartAppFromPage(e.currentTarget));
    $("appRestartMenuBtn").addEventListener("click", (e) => restartAppFromPage(e.currentTarget));
    $("exampleProjectCloseBtn").addEventListener("click", () => {
      state.exampleBannerHidden = true;
      $("exampleProjectBanner").classList.add("hidden");
    });
    $("appUpdateCloseBtn").addEventListener("click", () => {
      sessionStorage.setItem("ct-update-dismissed", $("appUpdateBanner").dataset.key || "");
      $("appUpdateBanner").classList.add("hidden");
    });
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { checkAppVersion(); refreshDataPath(); } });
    window.addEventListener("focus", () => checkAppVersion());
    bindSubTabs();
    bindMethodMap();
    bindControls();

    const rawHash = (window.location.hash || "").replace(/^#/, "").trim();
    const validViews = new Set(VALID_VIEWS);
    if (validViews.has(rawHash)) {
      state.activeView = rawHash;
      applyActiveViewUI(rawHash, false);
    } else if (!window.location.hash) {
      history.replaceState(null, "", `#${state.activeView}`);
    }

    if (state.isSnapshot) {
      const demo = state.workspace.is_public_demo;
      $("homeRunLocal").classList.remove("hidden"); // the local Studio already runs on this computer
      $("settingsHeading").textContent = "Settings";
      $("settingsIntro").classList.add("hidden");
      $("liveSettings").classList.add("hidden");
      if (demo && state.workspace.local_ai_client_port) {
        $("snapshotClientPilot").classList.remove("hidden");
        bindSnapshotClientPilot(state.workspace.local_ai_client_port);
      } else {
        $("snapshotSettings").classList.remove("hidden");
        bindSnapshotAiSetup();
      }
      $("ollamaRuntimePill").textContent = demo ? "Local AI: demo" : "Local AI: preview";
      $("ollamaRuntimePill").title = "Click to see how to use local AI in the Studio.";
      $("uploadAiPill").textContent = "Local AI: available in the Studio";
      $("uploadServerPill").textContent = demo ? "Public demo" : "Read-only copy";
      $("uploadAiPill").removeAttribute("title");
      $("uploadServerPill").removeAttribute("title");
      syncAskAiFab(demo ? "demo" : "preview");
      $("runLiveBenchBtn").disabled = true;
      $("runLiveBenchBtn").textContent = "Available in the local Studio";
      $("rerunLinterBtn").disabled = true;
      $("exportHtmlBtn").textContent = "Static Demo";
      $("liveBenchStatus").textContent = "Static snapshot — showing measured local run";
      try {
        const localNotes = JSON.parse(localStorage.getItem("ct_demo_whiteboard") || "[]");
        if (localNotes.length) {
          state.workspace.whiteboard = [...localNotes, ...(state.workspace.whiteboard || [])];
        }
        const localAudit = JSON.parse(localStorage.getItem("ct_demo_audit") || "[]");
        if (localAudit.length) {
          state.workspace.collab_audit = state.workspace.collab_audit || { recent_events: [], access_modes: {} };
          state.workspace.collab_audit.recent_events = [...localAudit, ...(state.workspace.collab_audit.recent_events || [])];
        }
      } catch (_) {}
    } else {
      const qsSpace = new URLSearchParams(window.location.search).get("space") || localStorage.getItem("ct_space") || "default";
      state.activeSpaceId = qsSpace;
      checkAppVersion(true); // first, so an outdated app is named even if loading fails below
      state.workspace = await apiGet(`/api/workspace?space=${encodeURIComponent(qsSpace)}`);
      if (state.workspace && state.workspace.active_space) {
        state.activeSpaceId = state.workspace.active_space.id;
      }
    }

    renderAll();
    if (!state.isSnapshot) {
      startLocalAiSetup();
      const poll = () => { if (document.visibilityState === "visible" && !fabWake.timer) refreshOllamaRuntimeStatus(); };
      setInterval(poll, 60000);
      window.addEventListener("focus", poll);
    }
  }

  // action = { label, busy, onClick }: one button in the toast, e.g. Undo. Such a toast stays
  // 10 s instead of 3.6 s, so there is time to read it and change one's mind.
  function showToast(message, kind = "info", action = null) {
    const region = $("toastRegion");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${kind}${action ? " toast-has-action" : ""}`;
    const text = document.createElement("span");
    text.textContent = message;
    toast.appendChild(text);
    if (action) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-secondary btn-sm";
      btn.textContent = action.label;
      btn.addEventListener("click", async () => {
        try {
          await runBusy(btn, action.busy || "Working…", action.onClick);
          toast.remove();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
      toast.appendChild(btn);
    }
    region.appendChild(toast);
    const remove = () => {
      if (toast.querySelector("[aria-busy='true']")) { setTimeout(remove, 1000); return; } // never while its action runs
      toast.remove();
    };
    setTimeout(remove, action ? 10000 : 3600);
  }

  // Colours: Automatic (follows the computer or browser, also when it changes), Light or Dark.
  function initTheme() {
    const media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    const apply = () => {
      const stored = localStorage.getItem("ct_theme");
      const choice = stored === "light" || stored === "dark" ? stored : "auto";
      const effective = choice === "auto" ? (media && media.matches ? "dark" : "light") : choice;
      const changed = document.documentElement.getAttribute("data-theme") !== effective;
      document.documentElement.setAttribute("data-theme", effective);
      document.querySelectorAll("#themeChoice [data-theme-choice]").forEach((b) => {
        const on = b.dataset.themeChoice === choice;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
      });
      if (changed && state.workspace) {
        renderBenchmarksView();
        renderConstellationGraph();
      }
    };
    document.querySelectorAll("#themeChoice [data-theme-choice]").forEach((b) => {
      b.addEventListener("click", () => {
        localStorage.setItem("ct_theme", b.dataset.themeChoice);
        apply();
      });
    });
    document.querySelectorAll("#langChoice [data-lang-choice]").forEach((b) => {
      b.addEventListener("click", () => {
        // A ?lang= in the address would win over the choice made here.
        const url = new URL(window.location.href);
        if (url.searchParams.has("lang")) { url.searchParams.delete("lang"); history.replaceState(null, "", url); }
        applyLanguage(b.dataset.langChoice);
        if (state.workspace) renderAll();
        showToast(b.dataset.langChoice === "de" ? "Sprache: Deutsch (AT/DE/CH)." : "Language: English.", "info");
      });
    });
    applyLanguage(currentLang());
    if (media) {
      if (media.addEventListener) media.addEventListener("change", apply);
      else if (media.addListener) media.addListener(apply);
    }
    apply();
  }

  function applyActiveViewUI(view, syncHash = true) {
    state.activeView = view;
    if (view !== "home") state.workflowPlayback?.pause();
    document.querySelectorAll(".nav-tab").forEach((b) => {
      const match = b.dataset.view === view || (b.dataset.also || "").split(" ").includes(view);
      b.classList.toggle("active", match);
      b.setAttribute("aria-selected", match ? "true" : "false");
    });
    document.querySelectorAll(".view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `view-${view}`);
    });
    if (syncHash && window.location.hash !== `#${view}`) {
      window.location.hash = `#${view}`;
    }
    window.scrollTo({ top: 0 });
    updateScrollyProgress();
    if (view === "constellation" && state.workspace) renderConstellationGraph();
    if (view === "linter" && state.workspace && $("linter-methods").classList.contains("active")) renderMethodMap();
    if (view === "dms") refreshUploadStatus();
    if (view === "settings") renderSettingsView();
    if (view === "help") renderHelpView();
  }

  function switchView(view) {
    applyActiveViewUI(view, true);
  }

  function updateScrollyProgress() {
    const track = $("scrollyProgressTrack");
    const fill = $("scrollyProgressFill");
    if (track && fill) {
      if (state.activeView !== "home") {
        track.classList.add("hidden");
      } else {
        track.classList.remove("hidden");
        const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        const pct = Math.max(0, Math.min(100, (window.scrollY / maxScroll) * 100));
        fill.style.width = `${pct.toFixed(1)}%`;
      }
    }
    const topBtn = $("scrollTopBtn");
    if (topBtn) topBtn.classList.toggle("hidden", window.scrollY < 320);
  }

  function openQuickJumpModal() {
    const views = [
      ["home", "Home · What this platform does"],
      ["dms", "1 Collect & Read · Add PDFs, open documents, search"],
      ["ach", "2 Hypotheses · Write, change and compare"],
      ["constellation", "3 Evidence Map · See how documents, quotes and hypotheses link"],
      ["linter", "4 Check · Quotes, falsification conditions, units"],
      ["radar", "5 Challenge & Team · Reviews, AI challenge, team tasks"],
      ["decide", "6 Decide · Where hypotheses stand, decisions"],
      ["settings", "Settings · Local AI, models, jobs, editor, storage"],
      ["help", "Help · Words used here, research steps, about"],
      ["benchmarks", "AI Model Guide · Local vs. frontier models"],
      ["project", "Roadmap & Features · What is built"],
      ["about", "About · who we are and what this project is"],
    ];
    openModal(
      "Quick Navigation & Shortcuts",
      `<p class="muted" style="margin:0 0 10px;">Press <kbd>/</kbd> or <kbd>⌘K</kbd> anytime to open, <kbd>Esc</kbd> to close.</p>
       <div class="profiles-stack">${views.map(([id, lbl]) => `<button type="button" class="btn btn-secondary btn-sm" style="text-align:left;" data-quick-view="${id}">${esc(lbl)}</button>`).join("")}</div>`
    );
    $("modalBody").querySelectorAll("[data-quick-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        closeModal();
        switchView(btn.dataset.quickView);
      });
    });
  }

  function bindNavigation() {
    const menu = $("topbarMenu");
    const menuTrigger = menu.querySelector("summary");
    const mobileNav = $("topbarMobileNav");
    const mobile = window.matchMedia("(max-width: 960px)");
    const workflow = [$("topbarWorkflow"), ...document.querySelectorAll(".topbar-actions > .nav-settings")];
    const slots = workflow.map((node) => {
      const slot = document.createComment("Desktop navigation position");
      node.before(slot);
      return slot;
    });
    function syncNavigationLayout() {
      const focus = document.activeElement;
      const focusedWorkflow = workflow.some((node) => node === focus || node.contains(focus));
      menu.open = false;
      workflow.forEach((node, i) => {
        if (mobile.matches) mobileNav.append(node);
        else slots[i].after(node);
      });
      if (focusedWorkflow) (mobile.matches ? menuTrigger : focus).focus({ preventScroll: true });
    }
    syncNavigationLayout();
    if (mobile.addEventListener) mobile.addEventListener("change", syncNavigationLayout);
    else mobile.addListener(syncNavigationLayout);

    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const closeMobileMenu = mobile.matches && mobileNav.contains(btn) && menu.open;
        applyActiveViewUI(btn.dataset.view, true);
        if (closeMobileMenu) {
          menu.open = false;
          menuTrigger.focus({ preventScroll: true });
        }
      });
    });

    $("brandHomeBtn").addEventListener("click", (e) => {
      e.preventDefault();
      switchView("home");
    });

    window.addEventListener("hashchange", () => {
      const target = (window.location.hash || "").replace(/^#/, "").trim();
      const valid = new Set(VALID_VIEWS);
      if (valid.has(target) && target !== state.activeView) {
        applyActiveViewUI(target, false);
      }
    });

    window.addEventListener("scroll", updateScrollyProgress, { passive: true });
    $("scrollTopBtn").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));

    $("copyViewLinkBtn").addEventListener("click", async () => {
      $("topbarMenu").open = false;
      const url = window.location.href;
      try {
        await navigator.clipboard.writeText(url);
        showToast(`Copied link to #${state.activeView}.`, "success");
      } catch (_err) {
        showToast(url, "info");
      }
    });

    $("quickJumpBtn").addEventListener("click", () => {
      $("topbarMenu").open = false;
      openQuickJumpModal();
    });

    document.addEventListener("click", (e) => {
      const menu = $("topbarMenu");
      if (menu && menu.open && !menu.contains(e.target)) {
        menu.open = false;
      }
      document.querySelectorAll("details.row-menu[open]").forEach((d) => {
        if (!d.contains(e.target)) d.open = false;
      });
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      document.querySelectorAll("details.row-menu[open]").forEach((d) => {
        d.open = false;
        const s = d.querySelector("summary");
        if (s) s.focus();
      });
    });

    $("dataPathBar").addEventListener("click", openDataPath);
    $("aiPlaceAddBtn").addEventListener("click", () => openAiPlaceForm(null));
    $("aiPlaceSelect").addEventListener("change", (e) => chooseAiPlace(e.target));

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (menu.open && menu.contains(e.target)) {
          menu.open = false;
          menuTrigger.focus({ preventScroll: true });
          return;
        }
        menu.open = false;
        if (!$("modalBackdrop").classList.contains("hidden")) {
          closeModal();
        } else {
          $("copilotDrawer").classList.add("hidden");
        }
        return;
      }
      const tag = (e.target && e.target.tagName) || "";
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if ((e.key === "/" && !typing) || ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k")) {
        e.preventDefault();
        openQuickJumpModal();
      }
    });

    document.querySelectorAll("[data-info-key]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const copy = INFO_COPY[btn.dataset.infoKey] || "";
        const paras = Array.isArray(copy) ? copy : [copy];
        openModal("About This View", paras.map((t, i) => `<p style="margin:${i ? "10px" : "0"} 0 0;">${esc(t)}</p>`).join(""));
      });
    });
  }

  function bindSubTabs() {
    document.querySelectorAll(".sub-tabs").forEach((group) => {
      group.querySelectorAll(".sub-tab").forEach((tab) => {
        tab.addEventListener("click", () => {
          const targetId = tab.dataset.subpanel;
          const parent = group.parentElement;
          group.querySelectorAll(".sub-tab").forEach((t) => t.classList.toggle("active", t === tab));
          parent.querySelectorAll(":scope > .sub-panel").forEach((p) => {
            p.classList.toggle("active", p.id === targetId);
          });
        });
      });
    });
  }

  // ---- CT-B119: Home speaks to researchers or to people who prepare a business decision.
  function homeAudience() {
    const asked = (new URLSearchParams(window.location.search).get("for") || "").toLowerCase();
    if (state.audience) return state.audience;
    if (asked === "business" || asked === "research") return asked;
    try {
      const saved = localStorage.getItem("ct_audience");
      if (saved === "business" || saved === "research") return saved;
    } catch (_err) { /* storage may be blocked */ }
    return activeLens() === "business" ? "business" : "research";
  }
  function bindAudience() {
    document.querySelectorAll("[data-audience-choice]").forEach((b) => b.addEventListener("click", () => {
      state.audience = b.dataset.audienceChoice;
      try { localStorage.setItem("ct_audience", state.audience); } catch (_err) { /* storage may be blocked */ }
      state.homeChapter = 0;
      renderHomeView();
    }));
    document.querySelectorAll("[data-start-decision]").forEach((b) => b.addEventListener("click", () => {
      if (state.isSnapshot) {
        const install = $("homeRunLocal");
        install.scrollIntoView({ behavior: "smooth", block: "start" });
        showToast("Your own decisions need the app on your computer. Here is how to install it.", "info");
        return;
      }
      openNewSpaceModal("investment_bjr");
    }));
    document.querySelectorAll("[data-example-decision]").forEach((b) => b.addEventListener("click", async () => {
      const known = ((state.workspace || {}).spaces || []).some((s) => s.id === EXAMPLE_DECISION.space);
      if (state.isSnapshot || !known) {
        $("scrollyStepsContainer").scrollIntoView({ behavior: "smooth", block: "start" });
        return;
      }
      await switchSpace(EXAMPLE_DECISION.space);
      switchView("decide");
    }));
  }

  function bindControls() {
    bindReviewControls();
    bindAudience();
    document.addEventListener("click", (e) => {
      const termEl = e.target.closest && e.target.closest("[data-term]");
      if (termEl) {
        e.preventDefault();
        e.stopPropagation();
        openGlossary(termEl.dataset.term);
        return;
      }
      const hc = e.target.closest && e.target.closest("[data-hyp-card]");
      if (hc) {
        e.preventDefault();
        openHypothesisCard(hc.dataset.hypCard);
        return;
      }
      const go = e.target.closest && e.target.closest("[data-goto-view]");
      if (go) {
        closeModal();
        if (go.closest("#copilotDrawer")) $("copilotDrawer").classList.add("hidden");
        switchView(go.dataset.gotoView);
      }
    });
    document.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.dataset && e.target.dataset.term) {
        e.preventDefault();
        openGlossary(e.target.dataset.term);
      } else if (e.key === "Enter" && e.target.dataset && e.target.dataset.hypCard && e.target.tagName !== "BUTTON") {
        e.preventDefault();
        openHypothesisCard(e.target.dataset.hypCard);
      }
    });
    document.querySelectorAll("[data-term]").forEach((el) => {
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      el.setAttribute("title", `What is "${el.textContent.trim()}"? Click for an explanation.`);
    });
    bindJobsAndSettings();
    $("hypAddRefBtn").addEventListener("click", () => addRefRow({}));
    document.querySelectorAll("#graphSubmodeGroup .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.submode = btn.dataset.submode;
        document.querySelectorAll("#graphSubmodeGroup .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        $("graphContainer").classList.toggle("hidden", state.submode !== "graph");
        $("timelineContainer").classList.toggle("hidden", state.submode !== "timeline");
        if (state.submode === "timeline") renderTimeline();
      });
    });

    $("focusHypSelect").addEventListener("change", (e) => {
      state.focusHyp = e.target.value;
      renderConstellationGraph();
      if (state.submode === "timeline") renderTimeline();
    });

    $("tlpFilterSelect").addEventListener("change", (e) => {
      state.tlpFilter = e.target.value;
      renderConstellationGraph();
    });

    $("showCandidatesToggle").addEventListener("change", (e) => {
      state.showCandidates = e.target.checked;
      renderConstellationGraph();
    });

    $("showNotesToggle").checked = state.showNotes;
    $("showNotesToggle").addEventListener("change", (e) => {
      state.showNotes = e.target.checked;
      localStorage.setItem("ct-graph-notes", state.showNotes ? "on" : "off");
      renderConstellationGraph();
    });
    $("showLegendToggle").checked = state.showLegend;
    $("showLegendToggle").addEventListener("change", (e) => {
      state.showLegend = e.target.checked;
      localStorage.setItem("ct-graph-legend", state.showLegend ? "on" : "off");
      renderConstellationGraph();
    });

    const markArrange = () => {
      document.querySelectorAll("#graphArrangeGroup .seg-btn, [data-fs-arrange]").forEach((b) => {
        const on = (b.dataset.arrange || b.dataset.fsArrange) === state.graphArrange;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
      });
    };
    const setArrange = (mode) => {
      state.graphTrail = [];
      state.graphArrange = mode === "documents" ? "documents" : "hypotheses";
      localStorage.setItem("ct-graph-arrange", state.graphArrange);
      loadPinnedPositions();
      markArrange();
      renderConstellationGraph();
    };
    markArrange();
    document.querySelectorAll("#graphArrangeGroup .seg-btn, [data-fs-arrange]").forEach((btn) => {
      btn.addEventListener("click", () => setArrange(btn.dataset.arrange || btn.dataset.fsArrange));
    });

    $("resetLayoutBtn").addEventListener("click", () => {
      state.graphTrail = [];
      state.nodePositions.clear();
      state.pinnedNodes = new Set();
      try { localStorage.removeItem(graphPosKey()); } catch (_) { /* nothing saved */ }
      renderConstellationGraph();
    });

    // Full screen: the map fills the browser window. Not the browser's own full screen API: it
    // shows only the graph element, so the reader or a hypothesis card opened from a node would
    // stay invisible behind it (and some browsers refuse it).
    const showMenu = document.querySelector(".graph-show-menu");
    const showMenuHome = showMenu ? showMenu.parentElement : null;
    const enterGraphFull = () => {
      if (showMenu) $("graphFsShowSlot").appendChild(showMenu);
      $("graphContainer").classList.add("is-expanded");
      document.body.classList.add("graph-expanded");
      renderConstellationGraph();
      $("graphFullscreenExitBtn").focus();
    };
    const exitGraphFull = () => {
      if (showMenu && showMenuHome) { showMenu.open = false; showMenuHome.insertBefore(showMenu, showMenuHome.firstChild); }
      $("graphContainer").classList.remove("is-expanded");
      document.body.classList.remove("graph-expanded");
      renderConstellationGraph();
      $("graphFullscreenBtn").focus();
    };
    $("graphFullscreenBtn").addEventListener("click", enterGraphFull);
    $("graphFullscreenExitBtn").addEventListener("click", exitGraphFull);
    document.addEventListener("keydown", (e) => {
      // Esc closes an open dialog first, then clears a highlight, and only then leaves full screen.
      if (e.key !== "Escape" || !$("modalBackdrop").classList.contains("hidden")) return;
      if (state.activeView !== "constellation" && !$("graphContainer").classList.contains("is-expanded")) return;
      if (document.activeElement && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
      if (clearGraphSelection()) return;
      if ($("graphContainer").classList.contains("is-expanded")) exitGraphFull();
    });
    bindGraphInteractions();

    $("achIncludeCandidates").addEventListener("change", (e) => {
      state.achIncludeCandidates = e.target.checked;
      renderACHView();
    });

    $("linterSeverityFilter").addEventListener("change", (e) => {
      state.linterSeverity = e.target.value;
      renderLinterIssues();
    });

    $("featureStatusFilter").addEventListener("change", (e) => {
      state.featureFilter = e.target.value;
      renderProjectView();
    });

    $("featureCategoryFilter").addEventListener("change", (e) => {
      state.featureCategoryFilter = e.target.value;
      renderProjectView();
    });

    $("pdfStatusFilter").addEventListener("change", (e) => {
      state.pdfStatusFilter = e.target.value;
      renderProjectView();
    });

    $("projectKpiGrid").addEventListener("click", (e) => {
      const roadmap = e.target.closest("[data-roadmap-state]");
      if (!roadmap) return;
      state.roadmapPriority = "ALL";
      state.roadmapState = roadmap.dataset.roadmapState;
      document.querySelector('[data-subpanel="proj-roadmap"]').click();
      renderRoadmap();
      $("roadmapState").focus();
    });
    $("view-project").addEventListener("click", (e) => {
      const guide = e.target.closest("[data-guide-status]");
      if (!guide) return;
      state.pdfStatusFilter = guide.dataset.guideStatus;
      document.querySelector('[data-subpanel="proj-pdf"]').click();
      renderProjectView();
      $("pdfStatusFilter").focus();
    });

    [["roadmapLayout", "roadmapLayout"], ["roadmapPriority", "roadmapPriority"], ["roadmapState", "roadmapState"]].forEach(([id, key]) => {
      $(id).addEventListener("change", (e) => {
        state[key] = e.target.value;
        renderRoadmap();
      });
    });

    $("profileDetailSelect").addEventListener("change", () => {
      renderSelectedModelProfile();
    });

    $("rerunLinterBtn").addEventListener("click", async () => {
      if (state.isSnapshot) return;
      state.workspace = await apiGet(`/api/workspace?space=${encodeURIComponent(state.activeSpaceId || "default")}`);
      renderAll();
    });

    $("viewShaclBtn").addEventListener("click", () => {
      openModal("W3C SHACL Epistemic Graph Shapes", `<pre class="quote-box">${esc(state.workspace.shacl_ttl)}</pre>`);
    });

    const cancelRunningBenchmark = async () => {
      const job = state.benchJob;
      if (!job || job.cancelled) return;
      job.cancelled = true;
      $("benchProgressLabel").textContent = `Cancelling benchmark on ${job.model}…`;
      $("cancelLiveBenchBtn").disabled = true;
      job.abortController.abort();
      try {
        await fetch("/api/benchmarks/cancel", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_id: job.jobId }),
        });
      } catch (_) {}
    };

    $("cancelLiveBenchBtn").addEventListener("click", cancelRunningBenchmark);
    $("globalBenchCancelBtn").addEventListener("click", cancelRunningBenchmark);
    $("globalBenchText").addEventListener("click", () => switchView("benchmarks"));
    $("homeExploreStudioBtn").addEventListener("click", () => switchView("constellation"));
    $("homeStartBtn").addEventListener("click", () => switchView("dms"));
    $("homeLaunchBenchBtn").addEventListener("click", () => switchView("benchmarks"));
    $("homeLaunchAchBtn").addEventListener("click", () => switchView("ach"));
    $("homeLaunchDmsBtn").addEventListener("click", () => switchView("dms"));

    $("runLiveBenchBtn").addEventListener("click", async () => {
      if (state.isSnapshot || state.benchJob) return;
      const model = $("ollamaModelSelect").value;
      if (!model) {
        showToast("No chat-capable local Ollama model detected.", "warn");
        return;
      }
      const btn = $("runLiveBenchBtn");
      const progressBox = $("benchLiveProgress");
      const pill = $("globalBenchPill");
      const cases = state.workspace.benchmarks.suite_cases || [];
      const researcher = $("activeUserInput").value.trim() || "researcher";
      const jobId = `job-${Date.now()}`;
      const abortController = new AbortController();
      const started = performance.now();

      const job = { jobId, model, abortController, cancelled: false, completed: 0, total: cases.length };
      state.benchJob = job;

      btn.disabled = true;
      $("cancelLiveBenchBtn").disabled = false;
      progressBox.classList.remove("hidden");
      pill.classList.remove("hidden");

      const liveResults = [];
      let totalEvalTokens = 0;
      let totalEvalNs = 0;

      const updateProgressUI = (labelText, pct) => {
        const elapsed = ((performance.now() - started) / 1000).toFixed(1);
        const clamped = Math.max(0, Math.min(100, Math.round(pct)));
        $("benchProgressLabel").textContent = labelText;
        $("benchProgressMeta").textContent = `${clamped}% · ${elapsed}s`;
        $("benchProgressFill").style.width = `${clamped}%`;
        $("benchProgressTrack").setAttribute("aria-valuenow", String(clamped));
        $("globalBenchText").textContent = `Bench ${job.completed}/${job.total} (${clamped}%)`;
        $("liveBenchStatus").textContent = `${labelText} (${elapsed}s)`;
      };

      const timer = setInterval(() => {
        if (!state.benchJob) return;
        const pct = job.total ? ((job.completed + 0.35) / job.total) * 100 : 10;
        const elapsed = ((performance.now() - started) / 1000).toFixed(1);
        $("benchProgressMeta").textContent = `${Math.min(99, Math.round(pct))}% · ${elapsed}s`;
      }, 250);

      const buildPartialReport = () => {
        const avgScore = liveResults.length
          ? Number((liveResults.reduce((a, r) => a + r.score, 0) / liveResults.length).toFixed(3))
          : 0;
        const avgTps = totalEvalNs > 0 ? Number((totalEvalTokens / (totalEvalNs / 1e9)).toFixed(1)) : 0;
        return {
          origin: "measured_local_run",
          model,
          endpoint: "http://localhost:11434",
          timestamp: new Date().toISOString(),
          overall_score: avgScore,
          passed_cases: liveResults.filter((r) => r.passed).length,
          total_cases: cases.length,
          total_latency_ms: Math.round(performance.now() - started),
          avg_tokens_per_sec: avgTps,
          cases: [...liveResults],
        };
      };

      try {
        for (let i = 0; i < cases.length; i++) {
          if (job.cancelled) break;
          const c = cases[i];
          btn.textContent = `Running ${i + 1}/${cases.length}…`;
          updateProgressUI(`Running ${c.id} (${i + 1}/${cases.length}): ${c.title} on ${model}`, (i / cases.length) * 100);

          const res = await apiPost(
            "/api/benchmarks/run-case",
            { model, case_id: c.id, job_id: jobId },
            abortController.signal
          );
          if (job.cancelled) break;

          liveResults.push(res);
          job.completed = i + 1;
          totalEvalTokens += Number(res.eval_count || 0);
          totalEvalNs += Number(res.eval_duration_ns || 0);

          const partial = buildPartialReport();
          const others = (state.workspace.benchmarks.saved_local_runs || []).filter((r) => r.model !== model);
          state.workspace.benchmarks.saved_local_runs = [partial, ...others];
          renderLiveBenchmarkRuns();
          renderBenchmarkRadarChart(state.workspace.benchmarks.reference_profiles || []);
          updateProgressUI(`Completed ${c.id} (${i + 1}/${cases.length})`, ((i + 1) / cases.length) * 100);
        }

        if (job.cancelled) {
          updateProgressUI(
            `Cancelled after ${liveResults.length}/${cases.length} case(s) on ${model}.`,
            (liveResults.length / Math.max(1, cases.length)) * 100
          );
        } else {
          const finalReport = buildPartialReport();
          await apiPost("/api/benchmarks/save", { report: finalReport, researcher });
          renderBenchmarkRadarChart(state.workspace.benchmarks.reference_profiles || []);
          updateProgressUI(
            `Finished ${model}: ${finalReport.passed_cases}/${finalReport.total_cases} passed (${finalReport.avg_tokens_per_sec} tok/s)`,
            100
          );
        }
      } catch (err) {
        if (job.cancelled || err.name === "AbortError") {
          updateProgressUI(
            `Cancelled after ${liveResults.length}/${cases.length} case(s) on ${model}.`,
            (liveResults.length / Math.max(1, cases.length)) * 100
          );
        } else {
          updateProgressUI(`Error on ${model}: ${err.message}`, (liveResults.length / Math.max(1, cases.length)) * 100);
        }
      } finally {
        clearInterval(timer);
        state.benchJob = null;
        btn.disabled = false;
        btn.textContent = "Run Live Local Benchmark";
        $("cancelLiveBenchBtn").disabled = true;
        pill.classList.add("hidden");
      }
    });

    ["simResRange", "simPapersRange", "simTlpRange"].forEach((id) => {
      $(id).addEventListener("input", renderLabEconomistSimulator);
    });

    $("evidenceSearchForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      // New documents are prepared first, which can take a few seconds (CT-B60).
      await runBusy(e.currentTarget.querySelector("button[type=submit]"), "Searching…", async () => {
        try {
          await runSearchUI();
        } catch (err) {
          $("searchResultsContainer").innerHTML = `<div class="quote-box" role="alert">The search did not work: ${esc(err.message)}. Your documents are unchanged. Try again.</div>`;
        }
      });
    });

    document.querySelectorAll("[data-export-fmt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fmt = btn.dataset.exportFmt;
        const exportsMap = state.workspace.dms_exports || {};
        const content = fmt === "csl" ? JSON.stringify(exportsMap.csl_json || [], null, 2) : exportsMap[fmt] || "";
        openModal(`DMS Export (${fmt.toUpperCase()})`, `<pre class="quote-box">${esc(content)}</pre>`);
      });
    });

    ["tlItemsRange", "tlTlpSelect", "tlVerifierCheck", "tlFrontierCheck"].forEach((id) => {
      $(id).addEventListener("input", renderTrafficLightSimulator);
      $(id).addEventListener("change", renderTrafficLightSimulator);
    });

    $("exportHtmlBtn").addEventListener("click", () => {
      $("topbarMenu").open = false;
      if (state.isSnapshot) {
        showToast("Static demo snapshot mode — export runs on local server.", "info");
        return;
      }
      window.location.href = `/api/export/html?space=${encodeURIComponent(state.activeSpaceId || "default")}`;
    });

    $("activeUserInput").addEventListener("change", (e) => {
      localStorage.setItem("ct_user", e.target.value.trim() || "researcher");
    });

    $("copyFrontierPromptBtn").addEventListener("click", async () => {
      const text = $("frontierPromptPre").textContent || "";
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        $("copyFrontierStatus").textContent = "Copied prompt to clipboard.";
      } catch (_err) {
        $("copyFrontierStatus").textContent = "Copy failed — select and copy text below.";
      }
      setTimeout(() => {
        if ($("copyFrontierStatus")) $("copyFrontierStatus").textContent = "";
      }, 3000);
    });

    $("whiteboardForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = $("wbTextInput").value.trim();
      if (!text) return;
      const researcher = $("activeUserInput").value.trim() || "researcher";
      const target_id = $("wbTargetSelect").value;
      const note_type = $("wbTypeSelect").value;
      if (state.isSnapshot) {
        const note = {
          id: `WB-${Date.now()}`,
          timestamp: new Date().toISOString(),
          researcher,
          os_platform: "Browser Sandbox",
          target_id,
          note_type,
          text,
        };
        const ev = {
          researcher,
          os_platform: "Browser Sandbox",
          action: "whiteboard_note",
          model_id: "human",
          prompt_summary: `[${target_id}] ${text}`,
        };
        const prevNotes = JSON.parse(localStorage.getItem("ct_demo_whiteboard") || "[]");
        localStorage.setItem("ct_demo_whiteboard", JSON.stringify([note, ...prevNotes]));
        const prevAudit = JSON.parse(localStorage.getItem("ct_demo_audit") || "[]");
        localStorage.setItem("ct_demo_audit", JSON.stringify([ev, ...prevAudit]));
        state.workspace.whiteboard = [note, ...(state.workspace.whiteboard || [])];
        state.workspace.collab_audit = state.workspace.collab_audit || { recent_events: [], access_modes: {} };
        state.workspace.collab_audit.recent_events = [ev, ...(state.workspace.collab_audit.recent_events || [])];
        $("wbTextInput").value = "";
        renderCollabPanels();
        return;
      }
      const res = await apiPost("/api/collab/notes", { researcher, target_id, note_type, text });
      state.workspace.whiteboard = res.notes;
      $("wbTextInput").value = "";
      state.workspace.collab_audit = await apiGet("/api/collab/audit");
      renderCollabPanels();
    });

    bindUploadControls();

    $("recomputeThematicBtn").addEventListener("click", async () => {
      if (state.isSnapshot) return;
      const res = await apiPost("/api/graph/auto-link", {
        space_id: state.activeSpaceId || "default",
        use_ollama_embeddings: false,
      });
      state.workspace.thematic_links = res.thematic_links;
      renderDMSView();
      showToast(`Found ${(res.thematic_links.paper_links || []).length} links between documents.`);
    });

    $("inboxCreateForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const prompt = $("inboxPromptInput").value.trim();
      if (!prompt) return;
      const payload = {
        title: prompt.slice(0, 60),
        task_type: "research_query",
        target_id: $("inboxTargetSelect").value,
        execution_mode: $("inboxModeSelect").value,
        tlp: $("inboxTlpSelect").value,
        prompt,
        researcher: $("activeUserInput").value.trim() || "researcher",
      };
      if (state.isSnapshot) {
        state.workspace.mcp_inbox = [
          {
            id: `TASK-${Date.now()}`,
            status: "pending",
            ...payload,
            handoff_instruction: "Static demo mode: connect local `claimthinking mcp` for live execution.",
          },
          ...(state.workspace.mcp_inbox || []),
        ];
        $("inboxPromptInput").value = "";
        renderCollabPanels();
        return;
      }
      try {
        const res = await apiPost("/api/inbox", payload);
        state.workspace.mcp_inbox = res.tasks;
        $("inboxPromptInput").value = "";
        renderCollabPanels();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    $("closeModalBtn").addEventListener("click", closeModal);
    $("modalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("modalBackdrop")) closeModal();
    });

    $("copilotToggleBtn").addEventListener("click", () => {
      if (state.isSnapshot) {
        switchView("settings");
        $("settingsHeading").focus();
        return;
      }
      $("copilotDrawer").classList.toggle("hidden");
      if (!$("copilotDrawer").classList.contains("hidden")) {
        renderCopilotAwareness();
        onAssistantOpened();
        refreshCopilotSessions();
      }
    });
    $("copilotCloseBtn").addEventListener("click", () => $("copilotDrawer").classList.add("hidden"));
    $("copilotModelSelect").addEventListener("change", () => {
      refreshDataPath();
      renderCopilotAwareness();
      refreshOllamaRuntimeStatus();
      refreshCopilotSessions();
    });
    $("copilotSessionSelect").addEventListener("change", (e) => selectCopilotSession(e.target.value));
    $("aiAutoWakeToggle").checked = aiAutoWakeOn();
    $("aiAutoWakeToggle").addEventListener("change", (e) => {
      localStorage.setItem(AI_AUTOWAKE_KEY, e.target.checked ? "1" : "0");
      showToast(e.target.checked ? "Ask AI now wakes up the local AI when you open it." : "Ask AI no longer wakes up the local AI by itself. Use Wake up in the assistant.", "success");
    });
    $("copilotNewSessionBtn").addEventListener("click", createNewCopilotSession);
    $("copilotDeleteSessionBtn").addEventListener("click", deleteCurrentCopilotSession);
    $("copilotInput").addEventListener("input", () => renderCopilotContextMeter(null));
    $("copilotModeSelect").addEventListener("change", () => {
      $("copilotFeatureDraftBox").classList.toggle("hidden", $("copilotModeSelect").value !== "feature_gap");
      renderCopilotAwareness();
    });
    $("copilotForm").addEventListener("submit", submitCopilotChat);
    $("copilotDraftPreviewBtn").addEventListener("click", () => submitCopilotFeatureProposal(false));
    $("copilotDraftBranchBtn").addEventListener("click", () => submitCopilotFeatureProposal(true));
    $("copilotWarmupBtn").addEventListener("click", (e) => {
      const st = state.ollamaStatus;
      if (st && localAiState(st) === "asleep") return runBusy(e.currentTarget, "Waking up…", () => triggerOllamaWarmup());
      return runBusy(e.currentTarget, "Checking…", () => refreshOllamaRuntimeStatus());
    });
    // One smart control: asleep → load the model; ready or off → check again.
    $("ollamaRuntimePill").addEventListener("click", (e) => {
      if (state.isSnapshot) return switchView("settings");
      const st = state.ollamaStatus;
      if (st && localAiState(st) === "no-model") return switchView("settings");
      if (st && localAiState(st) === "asleep") return runBusy(e.currentTarget, "Loading the model…", () => triggerOllamaWarmup(true));
      return runBusy(e.currentTarget, "Local AI: checking…", () => refreshOllamaRuntimeStatus(true));
    });

    $("activeSpaceSelect").addEventListener("change", (e) => switchSpace(e.target.value));
    $("newSpaceBtn").addEventListener("click", () => openNewSpaceModal());
    $("shareSpaceBtn").addEventListener("click", () => {
      if (state.isSnapshot) {
        showToast("Static demo snapshot mode — export runs on local server.", "info");
        return;
      }
      window.location.href = `/api/export/html?space=${encodeURIComponent(state.activeSpaceId || "default")}&shareable=1`;
      showToast("Exporting shareable snapshot (private TLP:RED artifacts excluded)…", "success");
    });

    $("newHypothesisBtn").addEventListener("click", () => {
      activateAchSubTab("ach-hypotheses");
      openHypEditor(null);
    });
    $("combineHypothesesBtn").addEventListener("click", () => openCombineDialog([]));
    document.querySelector('#achSubTabs [data-subpanel="ach-questions"]').addEventListener("click", loadOpenQuestions);
    $("hypEditCancelBtn").addEventListener("click", () => {
      state.editingHypId = null;
      $("hypEditorCard").classList.add("hidden");
    });
    $("hypEditForm").addEventListener("submit", saveHypothesisFromEditor);
    $("hypEditPreviewConseqBtn").addEventListener("click", async () => {
      const payload = collectHypFormPayload();
      if (!payload.id) {
        showToast("Enter a hypothesis ID before simulating consequences.", "warn");
        return;
      }
      await runConsequenceSimulation(payload.id, payload);
      activateAchSubTab("ach-consequence");
    });
    $("hypEditReflectBtn").addEventListener("click", () => {
      const payload = collectHypFormPayload();
      state.copilotProposedHyp = payload;
      openCopilotForTarget("consequence", payload.id, 1);
      $("copilotInput").value = `Review my proposed change to ${payload.id} ('${payload.title}', status=${payload.status}). How does it affect upstream papers and downstream hypotheses? Does it make scientific sense or cause contradictions?`;
    });
    $("runConseqCheckBtn").addEventListener("click", async () => {
      const hid = $("conseqTargetSelect").value;
      if (hid) await runConsequenceSimulation(hid, null);
    });
    $("conseqReflectAiBtn").addEventListener("click", () => {
      const hid = $("conseqTargetSelect").value || (state.consequenceResult && state.consequenceResult.hypothesis_id);
      if (!hid) return;
      state.copilotProposedHyp = null;
      openCopilotForTarget("consequence", hid, 1);
      $("copilotInput").value = `Reflect on the Consequence Graph for ${hid}: what happens to linked hypotheses and paper contradictions if this hypothesis changes or fails?`;
    });
  }

  function renderSpaceBar() {
    const ws = state.workspace || {};
    const spaces = ws.spaces || [{ id: "default", name: "Primary Project", kind: "project", source_projects: [] }];
    const active = ws.active_space || spaces[0];
    state.activeSpaceId = active.id;

    const sel = $("activeSpaceSelect");
    sel.innerHTML = spaces.map((s) => {
      const tag = s.kind === "bridge" ? "Bridge" : "Project";
      // Keep the option short: a <select> is as wide as its longest option, and long names pushed the bar off-screen.
      return `<option value="${esc(s.id)}" title="${esc(s.name)} · ${tag} · ${s.hypothesis_count ?? 0} hypotheses · ${s.paper_count ?? 0} documents">${esc(s.name)}${s.kind === "bridge" ? " (merged)" : ""}</option>`;
    }).join("");
    sel.value = active.id;

    const badge = $("activeSpaceKindBadge");
    if (active.kind === "bridge") {
      const srcNames = (active.source_projects || []).join(" + ") || "linked projects";
      badge.className = "badge badge-violet";
      badge.textContent = "Merged project";
      badge.title = `Combines ${srcNames}. The original projects are never changed.`;
    } else if (active.lens === "business") {
      badge.className = "badge badge-info";
      badge.textContent = `Business · ${active.hypothesis_count ?? (ws.hypotheses || []).length} options · ${active.paper_count ?? (ws.papers || []).length} docs`;
      badge.title = "Business / Board lens: same verification engine, board-ready vocabulary.";
    } else if (active.lens === "personal") {
      badge.className = "badge badge-info";
      badge.textContent = `Personal · ${active.hypothesis_count ?? (ws.hypotheses || []).length} options · ${active.paper_count ?? (ws.papers || []).length} docs`;
      badge.title = "Personal lens: simplified vocabulary for private decisions.";
    } else {
      badge.className = "badge badge-info";
      badge.textContent = `${active.hypothesis_count ?? (ws.hypotheses || []).length} hypotheses · ${active.paper_count ?? (ws.papers || []).length} documents`;
      badge.title = "A separate project: nothing leaks to or from other projects.";
    }
    applyActiveLens(active.lens || "research");

    if (!state.isSnapshot) {
      const st = ws.ollama_status || state.ollamaStatus;
      const model = $("copilotModelSelect").value;
      if (st?.reachable && model && model !== st.target_model) refreshOllamaRuntimeStatus();
      else renderOllamaStatusPills(st);
    }
  }

  function localAiState(st) {
    if (!st.reachable) return "off";
    if (!$("copilotModelSelect").value) return "no-model";
    return st.target_loaded ? "ready" : "asleep";
  }

  function renderSystemCheckBadge(aiState) {
    const badge = $("sysCheckBadge");
    const labels = {
      ready: "Model ready", asleep: "Model asleep", "no-model": "No chat model",
      off: "Not reachable", reachable: "Ollama reachable",
    };
    const colors = { ready: "success", asleep: "warn", "no-model": "info", off: "danger", reachable: "info" };
    badge.textContent = labels[aiState];
    badge.className = `badge badge-${colors[aiState]}`;
  }

  function renderUploadAiPill(st) {
    const pill = $("uploadAiPill"), btn = $("uploadAiWarmBtn");
    if (!pill || !st) return;
    const model = st.target_model || "the local model";
    const term = (word) => `<span class="term" data-term="localai">Local AI: ${word}</span>`;
    const aiState = localAiState(st);
    if (aiState === "off") {
      setStatusClass(pill, "badge badge-muted");
      pill.innerHTML = term("off");
      pill.title = "The local AI (Ollama) is not running. Uploads still work; Ask AI and summaries need it. Settings → 1 shows how to start it.";
      btn.classList.add("hidden");
    } else if (aiState === "no-model") {
      setStatusClass(pill, "badge badge-muted");
      pill.innerHTML = term("no model");
      pill.title = "Ollama is running. Install a chat model, then check the connection in Settings.";
      btn.classList.add("hidden");
    } else if (aiState === "ready") {
      setStatusClass(pill, "badge badge-success");
      pill.innerHTML = term("ready");
      pill.title = `${model} is in memory and answers immediately.`;
      btn.classList.add("hidden");
    } else {
      setStatusClass(pill, "badge badge-warn");
      pill.innerHTML = term("asleep");
      pill.title = `${model} is installed but not in memory. Uploads do not need it; its first answer takes about 10–25 s.`;
      btn.classList.remove("hidden");
    }
    syncUploadCheckAgain();
  }

  // "Check again" is only offered when something is not fine, to keep the upload card calm.
  function syncUploadCheckAgain() {
    const app = $("uploadServerPill"), ai = $("uploadAiPill"), btn = $("uploadStatusRefreshBtn");
    if (!app || !ai || !btn) return;
    const fine = app.classList.contains("badge-success") && ai.classList.contains("badge-success");
    btn.classList.toggle("hidden", fine);
  }

  function renderOllamaStatusPills(st, fromClickedCheck = false) {
    if (!st) return;
    state.ollamaStatus = st;
    renderUploadAiPill(st);
    // While the researcher's own check runs, a status from an unrelated request must not
    // overwrite the pill's "checking…" label; the clicked check writes the result itself.
    const realPill = $("ollamaRuntimePill");
    const topPill = realPill.getAttribute("aria-busy") === "true" && !fromClickedCheck ? document.createElement("button") : realPill;
    const copPill = $("copilotOllamaStatus");
    const copBtn = $("copilotWarmupBtn");
    const hint = $("copilotOllamaHint");
    const model = ($("copilotModelSelect") && $("copilotModelSelect").value) || st.target_model || "qwen4:35b-a3b";
    // The drawer's button keeps its own busy label while it works; the answer writes it afterwards.
    const copBusy = copBtn.getAttribute("aria-busy") === "true";
    const setCop = (text, hidden) => { if (!copBusy) copBtn.textContent = text; copBtn.classList.toggle("hidden", hidden); };

    const aiState = localAiState(st);
    if (aiState === "off") {
      setStatusClass(topPill, "badge badge-btn badge-muted");
      topPill.textContent = "Local AI: off";
      topPill.title = "Ollama is not reachable on this computer. Click to check again. Settings → 1. Is local AI working? shows how to start it.";
      copPill.className = "badge badge-muted";
      copPill.textContent = "Local AI: off";
      setCop("Check again", false);
      hint.textContent = "Ollama is not running on this computer, so answers come from fixed rules only. Start Ollama, then press Check again. AI settings shows how.";
      hint.classList.remove("hidden");
    } else if (aiState === "no-model") {
      setStatusClass(topPill, "badge badge-btn badge-muted");
      topPill.textContent = "Local AI: no model";
      topPill.title = "Ollama is running. Open Settings to check for installed chat models.";
      copPill.className = "badge badge-muted";
      copPill.textContent = "Local AI: no model";
      setCop("Check again", true);
      hint.textContent = "Install a chat model in Ollama, then check the connection in Settings.";
      hint.classList.remove("hidden");
    } else if (aiState === "ready") {
      setStatusClass(topPill, "badge badge-btn badge-success");
      topPill.textContent = "Local AI: ready";
      topPill.title = `${model} is loaded in memory and answers immediately. Click to check again.`;
      copPill.className = "badge badge-success";
      copPill.textContent = `Local AI: ready · ${model}`;
      setCop("Wake up", true);
      hint.textContent = "";
      hint.classList.add("hidden");
    } else {
      setStatusClass(topPill, "badge badge-btn badge-warn");
      topPill.textContent = "Local AI: asleep · Load";
      topPill.title = `${model} is installed but not in memory (asleep). Click to load it now (about 10–25 s), so the first answer is fast.`;
      copPill.className = "badge badge-warn";
      copPill.textContent = `Local AI: asleep · ${model}`;
      setCop("Wake up", false);
      hint.textContent = "The model is installed but not loaded. Wake it up now (about 10–25 s), or just ask: then the first answer takes that long. To use another model, pick it above. AI settings can wake it up by itself whenever you open Ask AI.";
      hint.classList.remove("hidden");
    }
    syncAskAiFab(aiState, model);
    if (!$("sysCheckBtn").classList.contains("is-busy") && !$("sysHelloBtn").classList.contains("is-busy")) {
      renderSystemCheckBadge(aiState);
    }
  }

  // The floating Ask AI button shows the same state as the Local AI pill in the top bar, so a
  // sleeping model is visible wherever one asks. While a model loads it shows "waking up" with seconds.
  const fabWake = { timer: null, started: 0, lastState: null, model: "" };
  function syncAskAiFab(aiState, model) {
    const fab = $("copilotToggleBtn"), tag = $("copilotFabState");
    if (!fab || !tag) return;
    if (aiState !== "waking") fabWake.lastState = aiState;
    const elsewhere = otherPlace(); // then the state of the local AI says nothing about the answers
    if (elsewhere) {
      fab.dataset.ai = "ready";
      tag.classList.add("hidden");
      fab.title = `Ask the AI Assistant. Questions go to ${elsewhere.label}. Your chat is kept.`;
      fab.setAttribute("aria-label", "Ask AI");
      return;
    }
    if (fabWake.timer && aiState !== "waking") return; // a running wake-up writes the result when it ends
    fab.dataset.ai = aiState;
    const words = { ready: "", asleep: "asleep", off: "off", "no-model": "no model", waking: "waking up…", demo: "demo", preview: "preview" };
    tag.textContent = words[aiState] || "";
    tag.classList.toggle("hidden", !tag.textContent);
    const titles = {
      ready: `Ask the AI Assistant about your project, a document or a hypothesis. Local AI (${model}) is ready. Your chat is kept.`,
      asleep: `Ask the AI Assistant. Local AI (${model}) is asleep: open the assistant to wake it up, choose another model or open AI settings.`,
      off: "Ask the AI Assistant. Local AI is off (Ollama is not running), so answers come from fixed rules. Open the assistant to check again or go to AI settings.",
      "no-model": "Ollama is running. Install a chat model and check the connection in Settings.",
      waking: `Local AI (${model}) is waking up. Ask AI still opens the assistant.`,
      demo: "Open Settings to set up AI on this computer.",
      preview: "Open Settings to set up AI on this computer.",
    };
    fab.title = titles[aiState] || fab.title;
    fab.setAttribute("aria-label", tag.textContent ? `Ask AI (${tag.textContent.replace("…", "")})` : "Ask AI");
  }
  // Opening Ask AI wakes a sleeping local model by itself (Settings → 1, on by default): one who
  // opens the assistant is about to ask. Only Ollama on this computer is woken; nothing is ever
  // switched to a cloud model, so private (TLP:RED) text cannot leave the computer this way.
  const AI_AUTOWAKE_KEY = "ct-ai-autowake";
  function aiAutoWakeOn() { return localStorage.getItem(AI_AUTOWAKE_KEY) !== "0"; }
  async function onAssistantOpened() {
    await refreshOllamaRuntimeStatus();
    const st = state.ollamaStatus;
    if (state.isSnapshot || otherPlace() || !aiAutoWakeOn() || fabWake.timer) return;
    if (!$("copilotModelSelect").value) return;
    if (!st || !st.reachable || st.target_loaded) return;
    if ($("copilotDrawer").classList.contains("hidden")) return; // closed again while checking
    runBusy($("copilotWarmupBtn"), "Waking up…", () => triggerOllamaWarmup());
  }

  function setFabWaking(on, model = "") {
    const tag = $("copilotFabState");
    const pill = $("ollamaRuntimePill");
    if (on) {
      if (fabWake.timer) return;
      fabWake.started = performance.now();
      fabWake.model = model;
      syncAskAiFab("waking", model);
      // Started from Ask AI: the top pill says so too (a click on the pill shows its own busy label).
      if (pill && pill.getAttribute("aria-busy") !== "true") pill.textContent = "Local AI: waking up…";
      fabWake.timer = setInterval(() => {
        const sec = Math.round((performance.now() - fabWake.started) / 1000);
        if (tag && sec >= 2) tag.textContent = `waking up… ${sec} s`;
      }, 500);
    } else if (fabWake.timer) {
      clearInterval(fabWake.timer);
      fabWake.timer = null;
      // Write the newest known state into the pill, the drawer and Ask AI (also after a failed wake-up).
      if (state.ollamaStatus) renderOllamaStatusPills(state.ollamaStatus);
      else syncAskAiFab(fabWake.lastState || "asleep", fabWake.model);
    }
  }

  async function refreshOllamaRuntimeStatus(fromClickedCheck = false) {
    if (state.isSnapshot) return;
    const selection = $("copilotModelSelect").value;
    try {
      const st = await apiGet(`/api/ollama/ps?model=${encodeURIComponent(selection || "qwen4:35b-a3b")}`);
      if (selection !== $("copilotModelSelect").value) return;
      renderOllamaStatusPills(st, fromClickedCheck === true);
      return st;
    } catch (_) {}
  }

  async function triggerOllamaWarmup(fromTopPill = false) {
    if (state.isSnapshot) {
      showToast("Warm-up runs against local Ollama server.", "info");
      return;
    }
    const model = ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
    const bar = $("copilotLoadingBar");
    const label = $("copilotLoadLabel");
    const timerEl = $("copilotLoadTimer");
    const copBtn = $("copilotWarmupBtn");
    copBtn.disabled = true;
    bar.classList.remove("hidden");
    setFabWaking(true, model);
    const started = performance.now();
    label.textContent = `Waking up ${model}: loading it into memory (about 10–25 s)…`;
    const iv = setInterval(() => {
      timerEl.textContent = `${((performance.now() - started) / 1000).toFixed(1)}s`;
    }, 200);
    try {
      const res = await apiPost("/api/ollama/warmup", { model });
      // From the top pill: write the new state into it (the pill is still showing "Loading…").
      if (res.runtime_status) renderOllamaStatusPills(res.runtime_status, fromTopPill === true);
      showToast(`Local AI is awake: ${model} loaded in ${res.duration_sec} s.`, "success");
    } catch (err) {
      showToast(`Could not wake up the local AI: ${err.message}`, "error");
    } finally {
      clearInterval(iv);
      bar.classList.add("hidden");
      copBtn.disabled = false;
      setFabWaking(false);
    }
  }

  async function switchSpace(spaceId) {
    if (state.isSnapshot) {
      showToast("Switching projects needs the app installed on your computer. This online demo shows one example project.", "info");
      return;
    }
    const target = spaceId || "default";
    try {
      const ws = await apiGet(`/api/workspace?space=${encodeURIComponent(target)}`);
      state.activeSpaceId = target;
      state.workspace = ws;
      state.selectedNodeId = null;
      state.focusHyp = "ALL";
      state.achMaskedRows.clear();
      state.editingHypId = null;
      state.consequenceResult = null;
      state.pinnedNodes = null; // positions saved for the other project are loaded on the next draw
      localStorage.setItem("ct_space", target);
      if ($("hypEditorCard")) $("hypEditorCard").classList.add("hidden");
      renderAll();
      showToast(`Switched to '${ws.active_space ? ws.active_space.name : target}'.`, "success");
    } catch (err) {
      showToast(`Could not switch space: ${err.message}`, "error");
    }
  }

    const LENS_LABELS = {
      research: { dms: "Collect & Read", ach: "Hypotheses", constellation: "Evidence Map", linter: "Check", radar: "Challenge & Team", decide: "Decide" },
      business: { dms: "Documents", ach: "Options", constellation: "Proof Map", linter: "Fact Check", radar: "Objections", decide: "Decision" },
      personal: { dms: "Info & Documents", ach: "My Options", constellation: "Overview", linter: "Sanity Check", radar: "Counterarguments", decide: "Decision" },
    };
    function applyActiveLens(lens) {
      const pack = activeUiPack();
      const packLenses = (pack && pack.lenses) || LENS_LABELS;
      const labels = packLenses[lens] || packLenses.research || LENS_LABELS.research;
      document.querySelectorAll("#topbarWorkflow .nav-tab[data-view]").forEach((btn) => {
        const view = btn.dataset.view;
        const text = labels[view];
        if (!text) return;
        const step = btn.querySelector(".nav-step");
        const pill = btn.querySelector(".nav-pill");
        const nodes = Array.from(btn.childNodes);
        const textNode = nodes.find((n) => n.nodeType === 3 && n.textContent.trim().length > 0);
        if (textNode) {
          textNode.textContent = pill ? `${text} ` : text;
        } else if (step && step.nextSibling) {
          btn.insertBefore(document.createTextNode(text), step.nextSibling);
        }
        // The page title says the same as the tab that opened it (Check has its own, longer title).
        const heading = view === "linter" ? null : document.querySelector(`#view-${view} .view-toolbar h2`);
        const headingText = heading && [...heading.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
        if (headingText) headingText.textContent = text;
      });
    }

  function openNewSpaceModal(template = "") {
    if (state.isSnapshot) {
      showToast("Creating projects needs the app installed on your computer. This online demo is read-only.", "info");
      return;
    }
    const spaces = (state.workspace && state.workspace.spaces) || [];
    const projChecks = spaces.map((s) => `
      <label class="chip-check">
        <input type="checkbox" name="bridgeSrc" value="${esc(s.id)}" ${s.id === state.activeSpaceId ? "checked" : ""} />
        <span>${esc(s.name)} (${s.hypothesis_count ?? 0} hypotheses · ${s.paper_count ?? 0} papers)</span>
      </label>`).join("");

    openModal(
      "New project or merged project",
      `<form id="createSpaceForm" class="form-stack">
        <div>
          <label class="field"><span>What do you want to create?</span>
            <select id="newSpaceKind">
              <option value="project">A new, empty project</option>
              <option value="bridge">A merged project (combines projects without changing them)</option>
            </select>
          </label>
          <details class="learn-more">
          <summary>What is the difference?</summary>
          <table class="data-table" style="margin-top:6px;font-size:12px;">
            <thead><tr><th></th><th>New project</th><th>Merged project</th></tr></thead>
            <tbody>
              <tr><td>Starts with</td><td>Nothing</td><td>Read-only copies of the documents and hypotheses of the projects you pick</td></tr>
              <tr><td>Changes the originals?</td><td>–</td><td>Never. New hypotheses and questions stay in the merged project, like a branch.</td></tr>
              <tr><td>Use it for</td><td>A new research question</td><td>Asking questions across projects, or sharing a combined view with colleagues</td></tr>
              <tr><td>Private items</td><td>Your choice per item</td><td>Choose: leave them out (shareable) or include them (they stay private)</td></tr>
            </tbody>
          </table>
          <p class="muted" style="font-size:12px;margin:6px 0 0;">More: <span class="term" data-term="space">Project</span> · <span class="term" data-term="bridge">Merged project</span> · <span class="term" data-term="tlp">Private / shared levels</span></p>
          </details>
        </div>
        <label class="field"><span>Name</span><input type="text" id="newSpaceName" placeholder="e.g., Stellar flares 2026" required /></label>
        <label class="field"><span>Goal <span class="muted">(optional)</span></span>
          <input type="text" id="newSpaceDesc" placeholder="e.g., Find out what causes the dips in S-42" />
        </label>
        <div id="lensTemplateBox" class="form-stack">
          <label class="field"><span><span class="term" data-term="lens">Domain lens</span></span>
            <select id="newSpaceLens">
              <option value="research">Research (hypotheses &amp; papers)</option>
              <option value="business">Business / Board (options, CBA, BJR)</option>
              <option value="personal">Personal (private everyday decisions)</option>
            </select>
          </label>
          <label class="field"><span>Starter template</span>
            <select id="newSpaceTemplate">
              <option value="blank">Blank project</option>
              <option value="scientific_hypothesis">Scientific hypothesis test</option>
              <option value="investment_bjr">Investment &amp; Make-or-Buy (BJR AT/DE)</option>
              <option value="procurement_bvergg">Vendor selection &amp; procurement (BVergG 2026)</option>
              <option value="strategy_org">Strategy, location or org decision</option>
              <option value="personal_decision">Complex personal decision</option>
            </select>
          </label>
          <details class="learn-more">
            <summary>What is the difference?</summary>
            <p class="muted">Lenses only change the labels of the 6 steps — quote verification, privacy rules, and math engines stay identical. Business templates pre-create editable MCDA, CBA, and open-decision records marked private (TLP:RED).</p>
          </details>
        </div>
        <div id="bridgeConfigBox" class="hidden form-stack">
          <fieldset class="field"><legend>Which projects should be merged? They stay unchanged.</legend>
            <div class="chip-select-wrap">${projChecks}</div>
          </fieldset>
          <label class="field"><span>Private items</span>
            <select id="newSpaceShareMode">
              <option value="shareable_clear">Leave them out, so the merged project can be shared</option>
              <option value="private_local">Include them; they stay private in the merged project</option>
            </select>
          </label>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
          <button type="submit" class="btn btn-primary">Create and open</button>
        </div>
      </form>`,
      false,
      "form"
    );
    $("modalBody").querySelector("[data-close-modal]").addEventListener("click", closeModal);

    const spaceForm = $("modalBody").querySelector("#createSpaceForm");
    const kindSel = spaceForm.querySelector("#newSpaceKind");
    const bridgeBox = spaceForm.querySelector("#bridgeConfigBox");
    const lensBox = spaceForm.querySelector("#lensTemplateBox");
    const lensSel = spaceForm.querySelector("#newSpaceLens");
    const tmplSel = spaceForm.querySelector("#newSpaceTemplate");
    const TMPL_LENS = {
      blank: null, scientific_hypothesis: "research", investment_bjr: "business",
      procurement_bvergg: "business", strategy_org: "business", personal_decision: "personal",
    };
    const syncKind = () => {
      const isBridge = kindSel.value === "bridge";
      bridgeBox.classList.toggle("hidden", !isBridge);
      if (lensBox) lensBox.classList.toggle("hidden", isBridge);
    };
    kindSel.addEventListener("change", syncKind);
    if (tmplSel && lensSel) {
      tmplSel.addEventListener("change", () => {
        const auto = TMPL_LENS[tmplSel.value];
        if (auto) lensSel.value = auto;
      });
    }
    if (TMPL_LENS[template] !== undefined && tmplSel) {
      tmplSel.value = template;
      if (TMPL_LENS[template]) lensSel.value = TMPL_LENS[template];
    }
    syncKind();

    spaceForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const kind = kindSel.value;
      const name = spaceForm.querySelector("#newSpaceName").value.trim();
      const description = spaceForm.querySelector("#newSpaceDesc").value.trim();
      const source_projects = Array.from(spaceForm.querySelectorAll("input[name='bridgeSrc']:checked")).map((c) => c.value);
      const share_mode = spaceForm.querySelector("#newSpaceShareMode").value;
      const lens = lensSel ? lensSel.value : "research";
      const template = tmplSel ? tmplSel.value : "blank";
      try {
        const res = await apiPost("/api/spaces", {
          name,
          kind,
          description,
          source_projects,
          share_mode,
          lens,
          template,
          researcher: $("activeUserInput").value.trim() || "researcher",
        });
        state.activeSpaceId = res.space.id;
        state.workspace = res.workspace;
        state.selectedNodeId = null;
        localStorage.setItem("ct_space", res.space.id);
        closeModal();
        renderAll();
        showToast(`Opened ${kind === "bridge" ? "Cross-Project Bridge" : "Isolated Project"} '${res.space.name}'.`, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  function renderAll() {
    const ws = state.workspace;
    const env = ws.runtime_env || {};
    const osName = state.isSnapshot ? (ws.is_public_demo ? "Demo" : "Read-only") : env.os === "Darwin" ? "macOS" : (env.os || "Local");
    $("osBadge").textContent = env.in_docker ? `${osName} (Docker)` : osName;
    const savedUser = localStorage.getItem("ct_user");
    if (savedUser) $("activeUserInput").value = savedUser;
    else if (env.default_user) $("activeUserInput").value = env.default_user;

    $("exampleProjectBanner").classList.toggle("hidden", !ws.is_example_project || Boolean(state.exampleBannerHidden));
    $("vaultSummaryLine").textContent = `${ws.papers.length} papers · ${ws.claims.length} claims · ${ws.hypotheses.length} hypotheses`;
    $("linterBadge").textContent = String(ws.linter.summary.errors + ws.linter.summary.warnings);

    if (!state.isSnapshot) populateCopilotModels();
    refreshDataPath();
    renderSpaceBar();
    populateHypothesisFilter();
    renderHomeView();
    renderCase();
    renderConstellationGraph();
    // The map opens unhighlighted; a selection is only kept if it still exists (CT-B35).
    const allIds = new Set([...(ws.graph.nodes || []).map((n) => n.id), ...(ws.annotations || []).map((a) => a.id)]);
    if (state.selectedNodeId && allIds.has(state.selectedNodeId)) selectNode(state.selectedNodeId);
    else state.selectedNodeId = null;
    renderACHView();
    if ($("ach-questions").classList.contains("active")) loadOpenQuestions();
    renderLinterView();
    renderMethodMap();
    renderBenchmarksView();
    renderDMSView();
    renderRadarAndTrafficView();
    renderReviewsView();
    renderDecideView();
    renderProjectView();
    if (!state.isSnapshot) {
      restoreCopilotSessionsFromWorkspace();
      renderCopilotAwareness();
    }
    applyLanguage(currentLang(), false);
    updateScrollyProgress();
  }

  /* =====================================================================
     VIEW 0: APPLE-STYLE SCROLLYTELLING HOME OVERVIEW (LIVE DATA-DRIVEN)
     ===================================================================== */
  // The fictional example decision told on Home. tests/test_business_home.py compares every figure with
  // what the engines compute from the example project, so the story cannot drift from the product.
  const EXAMPLE_DECISION = { space: "austria-bjr-erp", company: "AlpenWerk AG", scoreA: 70, scoreB: 30, worstA: 79453, worstB: -50620, bestA: 279198, bestB: 219089, checks: 7, quotes: 4 };
  const eurK = (v) => fmtMoney(Math.round(v / 1000) * 1000, "EUR");

  function buildBusinessChapters() {
    const d = EXAMPLE_DECISION;
    const step = (view) => {
      const tab = document.querySelector(`#topbarWorkflow .nav-tab[data-view="${view}"], #topbarMobileNav .nav-tab[data-view="${view}"]`);
      const text = tab ? [...tab.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join("") : view;
      return `${text} →`;
    };
    return [
      { eyebrow: "01 · Facts", pillText: `${d.quotes} of ${d.quotes} quotes found`, pillKind: "badge-success", headline: "Check what the offer really says.", pitch: "Add offers, reports and minutes. Code finds each quote on its page or flags it.", targetView: "dms", stageKind: "biz-facts" },
      { eyebrow: "02 · Options", pillText: "Weights fixed first", pillKind: "badge-info", headline: "Compare options by the same yardstick.", pitch: "Agree on criteria and weights before anyone sees the scores.", targetView: "decide", targetPanel: "decide-compare", stageKind: "biz-options" },
      { eyebrow: "03 · Costs", pillText: "Worst case shown", pillKind: "badge-warn", headline: "See the worst case before you sign.", pitch: "Costs and benefits as a range from worst to best, not as one hopeful number.", targetView: "decide", targetPanel: "decide-compare", stageKind: "biz-costs" },
      { eyebrow: "04 · Objections", pillText: "Stays on record", pillKind: "badge-info", headline: "Keep disagreement in the file.", pitch: "An objection stays visible with its answer. Overruling it needs a written reason.", targetView: "decide", targetPanel: "decide-overview", stageKind: "biz-objections" },
      { eyebrow: "05 · Record", pillText: `${d.checks} of ${d.checks} points`, pillKind: "badge-success", headline: "Hand the board one record.", pitch: "Options, sources, costs, objections and decision in one document you can print.", targetView: "decide", targetPanel: "decide-overview", stageKind: "biz-record" },
    ].map((ch, idx) => ({ ...ch, idx, features: [], ctaLabel: step(ch.targetView) }));
  }

  function businessCostRange() {
    const d = EXAMPLE_DECISION, lo = -100000, hi = 300000, x = (v) => 20 + ((v - lo) / (hi - lo)) * 320;
    const row = (y, name, worst, best) => `
      <text x="20" y="${y - 12}" class="biz-svg-label">${esc(t(name))}</text>
      <line x1="${x(worst)}" x2="${x(best)}" y1="${y}" y2="${y}" stroke="var(--accent)" stroke-width="10" stroke-linecap="round" />
      ${worst < 0 ? `<line x1="${x(worst)}" x2="${x(0)}" y1="${y}" y2="${y}" stroke="var(--bad)" stroke-width="10" stroke-linecap="round" />` : ""}
      <text x="${x(worst)}" y="${y + 21}" text-anchor="middle" class="biz-svg-value${worst < 0 ? " is-bad" : ""}">${eurK(worst)}</text>
      <text x="${x(best)}" y="${y + 21}" text-anchor="middle" class="biz-svg-value">${eurK(best)}</text>`;
    return `<svg class="biz-svg" viewBox="0 0 360 160" role="img" aria-label="${esc(t("Value after five years from worst to best case. Own servers stay positive; the US cloud can lose money."))}">
      <line x1="${x(0)}" x2="${x(0)}" y1="8" y2="140" stroke="var(--border)" stroke-width="1.5" stroke-dasharray="4 3" />
      <text x="${x(0)}" y="155" text-anchor="middle" class="biz-svg-label">€0</text>
      ${row(38, "Own servers", d.worstA, d.bestA)}${row(104, "US cloud", d.worstB, d.bestB)}</svg>`;
  }

  function businessOptionBars() {
    const d = EXAMPLE_DECISION;
    return [["Own servers", d.scoreA, "var(--accent)"], ["US cloud", d.scoreB, "var(--muted)"]].map(([name, v, color]) => `
      <div class="scrolly-bar-row" style="margin-bottom:8px;">
        <div class="scrolly-bar-meta"><span>${name}</span><span>${v} <span>of 100 points</span></span></div>
        <div class="scrolly-bar-track"><div class="scrolly-bar-fill" style="width:${v}%;background:${color};"></div></div>
      </div>`).join("");
  }

  function renderBusinessStage(kind) {
    const note = `<p class="muted biz-note">Fictional example: ${EXAMPLE_DECISION.company} chooses new business software.</p>`;
    const card = (cls, title, badge, text) => `<div class="story-proof-card ${cls}"><div class="biz-card-head"><strong>${title}</strong>${badge}</div><div class="muted">${text}</div></div>`;
    if (kind === "biz-facts") return `<div class="profiles-stack">
      ${card("is-good", "Setup costs EUR 180,000", `<span class="badge badge-success">Found in the document</span>`, "The cost estimate says exactly this.")}
      ${card("is-bad", "A quote nobody can find", `<span class="badge badge-danger">Flagged</span>`, "It does not count until somebody corrects it.")}</div>${note}`;
    if (kind === "biz-options") return `<div>${businessOptionBars()}</div>
      <div class="profile-card"><strong>Three criteria, fixed in advance</strong><div class="muted">Data control 40% · fit with daily work 30% · setup cost 30%</div></div>${note}`;
    if (kind === "biz-costs") return `<div><div class="section-label">Value after five years, worst to best case</div>${businessCostRange()}</div>${note}`;
    if (kind === "biz-objections") return `<div class="profiles-stack">
      ${card("is-warn", "Objection from the head of IT", `<span class="badge badge-warn">On record</span>`, "6% of the workflows are missing. The first year may cost more support.")}
      ${card("is-good", "Answer from the CFO", `<span class="badge badge-success">Addressed</span>`, "EUR 40,000 set aside, fixed milestones in the contract.")}</div>${note}`;
    return `<div class="profiles-stack"><div class="profile-card biz-record">
      <strong>What the record contains</strong>
      <ul>${["Options compared", "Counter-evidence looked for", "Figures and quotes checked", "Worst case and risks named", "Conflicts of interest declared", "Objections answered", "No overdue decision left"].map((x) => `<li><span aria-hidden="true">✓</span> <span>${x}</span></li>`).join("")}</ul></div></div>
      <p class="muted biz-note">Fictional example. Helps with documentation; not legal advice.</p>`;
  }

  function buildHomeChapters(ps, ws) {
    if (homeAudience() === "business") return buildBusinessChapters();
    const categories = ps.categories && ps.categories.length ? ps.categories : [];
    const features = ps.features || [];
    const pickCat = (needle) => {
      const cat = categories.find((c) => c.toLowerCase().includes(needle)) || "";
      const list = cat ? features.filter((f) => (f.category || "") === cat) : [];
      return { cat, features: list, verifiedCount: list.filter((f) => f.status === "verified").length };
    };

    const gDoc = pickCat("document");
    const gEpi = pickCat("epistemic");
    const gBench = pickCat("benchmark");
    const gStudio = pickCat("studio");
    const gGov = pickCat("governance");

    const verifiedClaims = (ws.claims || []).filter((c) => c.verified).length;
    const totalClaims = (ws.claims || []).length;
    const redCount = countPrivateItems(ws).total;

    return [
      {
        idx: 0,
        category: gDoc.cat || "Document Management & Search",
        eyebrow: "01 · Quotes you can check",
        pillText: `${verifiedClaims}/${totalClaims} quotes verified`,
        pillKind: "badge-success",
        headline: "Check every quote against the original page.",
        pitch: "A quote only counts when code finds it word-for-word on the cited page.",
        techLabel: `What is built (${gDoc.features.length})`,
        features: gDoc.features,
        verifiedCount: gDoc.verifiedCount,
        targetView: "dms",
        ctaLabel: "1 Collect & Read →",
        stageKind: "quotes",
      },
      {
        idx: 1,
        category: gEpi.cat || "Epistemic Verification",
        eyebrow: "02 · Fair hypothesis testing",
        pillText: `${(ws.hypotheses || []).length} hypotheses weighed`,
        pillKind: "badge-info",
        headline: "Let contradictions decide, not confirmations.",
        pitch: "Each hypothesis is one card with its sources, author and every earlier version. The one with the fewest contradictions leads.",
        techLabel: `What is built (${gEpi.features.length})`,
        features: gEpi.features,
        verifiedCount: gEpi.verifiedCount,
        targetView: "ach",
        ctaLabel: "2 Hypotheses →",
        stageKind: "hypotheses",
      },
      {
        idx: 2,
        category: gBench.cat || "Local & Frontier AI",
        eyebrow: "03 · You decide what leaves",
        pillText: `${redCount} private ${redCount === 1 ? "item" : "items"}`,
        pillKind: "badge-danger",
        headline: "Your unpublished work stays with you.",
        pitch: "Free AI on your own computer reads private work. Another place gets it only if you allow it.",
        techLabel: `What is built (${gBench.features.length})`,
        features: gBench.features,
        verifiedCount: gBench.verifiedCount,
        targetView: "benchmarks",
        ctaLabel: "Which AI fits my task? →",
        stageKind: "privacy",
      },
      {
        idx: 3,
        category: gStudio.cat || "Visualization Studio & Teamwork",
        eyebrow: "04 · A map you can click",
        pillText: "Page jump + AI",
        pillKind: "badge-info",
        headline: "Jump from connections directly into your papers.",
        pitch: "Click any shape or line to see where it comes from: document, page and paragraph.",
        techLabel: `What is built (${gStudio.features.length})`,
        features: gStudio.features,
        verifiedCount: gStudio.verifiedCount,
        targetView: "constellation",
        ctaLabel: "3 Evidence Map →",
        stageKind: "graph",
      },
      {
        idx: 4,
        category: gGov.cat || "Open-Source Governance",
        eyebrow: "05 · Open and auditable",
        pillText: `${(ps.counts && ps.counts.verified) || 0} of ${features.length} features checked`,
        pillKind: "badge-muted",
        headline: "Plain files you own, open source code.",
        pitch: "Everything is plain text with full history, so reviewers can follow every step.",
        techLabel: `What is built (${gGov.features.length})`,
        features: gGov.features,
        verifiedCount: gGov.verifiedCount,
        targetView: "project",
        ctaLabel: "Roadmap →",
        stageKind: "engineering",
      },
    ];
  }

  function renderHomeStageMarkup(ch, ps, ws) {
    const pdfCov = (ps.pdf_coverage && ps.pdf_coverage.counts) || { implemented: 0, partial: 0, missing: 0, total: 0 };
    const commits = (ps.git && ps.git.commits) || [];
    const latest = commits[0] || {};
    const st = (ws.store_capabilities && ws.store_capabilities.stats) || {};
    const runs = (ws.benchmarks && ws.benchmarks.saved_local_runs) || [];
    const verifiedClaims = (ws.claims || []).filter((c) => c.verified).length;
    const totalClaims = (ws.claims || []).length;
    const redCount = countPrivateItems(ws).total;

    if (ch.stageKind.startsWith("biz-")) return renderBusinessStage(ch.stageKind);
    if (ch.stageKind === "quotes") {
      return `
        <div>
          <div class="section-label">How Quote Checking Works</div>
          <div class="profiles-stack" style="margin-top:8px;">
            <div class="story-proof-card is-good">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
                <strong>✓ Found on the page</strong>
                <span class="badge badge-success">Verified · Page 4</span>
              </div>
              <div class="muted" style="font-size:12px;">Matches the archived page letter for letter.</div>
            </div>
            <div class="story-proof-card is-bad">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
                <strong>✕ Changed or invented quote</strong>
                <span class="badge badge-danger">Flagged</span>
              </div>
              <div class="muted" style="font-size:12px;">Never counted as evidence.</div>
            </div>
          </div>
        </div>
        `;
    }

    if (ch.stageKind === "hypotheses") {
      const hyps = (ws.hypotheses || []).slice(0, 2);
      return `
        <div>
          <div class="section-label">Why Contradictions Come First</div>
          <div class="profiles-stack" style="margin-top:8px;">
            ${hyps.map((h, i) => `
              <div class="profile-card">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                  <div class="ach-rank-main">
                    <span class="ach-rank-balance">${balanceVisualSvg(h.status || (i === 0 ? "supported" : "contested"), { compact: true, ariaHidden: true })}</span>
                    <strong>${esc(h.title || h.id)}</strong>
                  </div>
                  <span class="badge ${i === 0 ? "badge-success" : "badge-warn"}">${i === 0 ? "Fewest Conflicts" : "Needs Testing"}</span>
                </div>
                <div class="muted" style="font-size:12px;margin-top:3px;">Requires a concrete observation that could disprove it before counting as strong.</div>
              </div>`).join("")}
          </div>
        </div>
        <div class="story-proof-card is-warn">
          <strong>Automatic Unit &amp; Number Check</strong>
          <div class="muted" style="font-size:12px;">Spots hidden clashes like <span class="mono">1,120 ± 45 ppm</span> vs. <span class="mono">0.091 ± 0.0025%</span>—even across different units.</div>
        </div>`;
    }

    if (ch.stageKind === "privacy") {
      const topRuns = runs.slice(0, 2);
      return `
        <div>
          <div class="section-label">Privacy &amp; Model Routing</div>
          <div class="kpi-grid" style="margin:8px 0 10px;grid-template-columns:1fr 1fr;">
            <div class="kpi-card">
              <div class="kpi-lbl">Private On-Device</div>
              <div class="kpi-val" style="color:var(--bad);">${redCount} private ${redCount === 1 ? "item" : "items"}</div>
            </div>
            <div class="kpi-card">
              <div class="kpi-lbl">Cloud API Cost (Local AI)</div>
              <div class="kpi-val" style="color:var(--good);">€0 / Free</div>
            </div>
          </div>
          ${topRuns.map((r) => {
            const pct = Math.round(Number(r.overall_score || 0) * 100);
            const isF = r.origin === "measured_frontier_run";
            return `
              <div class="scrolly-bar-row" style="margin-bottom:8px;">
                <div class="scrolly-bar-meta"><span>${esc(r.model)} <span class="muted">(${isF ? "Cloud Frontier" : "Free Local"})</span></span><span class="mono">${pct}%</span></div>
                <div class="scrolly-bar-track"><div class="scrolly-bar-fill" style="width:${pct}%;background:${isF ? "var(--violet)" : "var(--accent)"};"></div></div>
              </div>`;
          }).join("")}
        </div>
        <div class="profile-card">
          <strong>Simple Rule of Thumb</strong>
          <div class="muted" style="font-size:12px;">Use free local AI for private drafts &amp; quote checks. Switch to Frontier AI only for tricky multi-paper synthesis on public papers.</div>
        </div>`;
    }

    if (ch.stageKind === "graph") {
      return `
        <svg class="story-graph" viewBox="0 0 360 160" role="img" aria-label="Two documents point at one hypothesis: one supports it, one contradicts it. Clicking opens the quoted page or asks AI.">
          <defs>
            <marker id="sg-sup" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#059669" /></marker>
            <marker id="sg-con" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="#dc2626" /></marker>
          </defs>
          <line x1="78" y1="40" x2="146" y2="70" stroke="#059669" stroke-width="2.4" marker-end="url(#sg-sup)" />
          <line x1="78" y1="120" x2="146" y2="92" stroke="#dc2626" stroke-width="2.4" stroke-dasharray="6 4" marker-end="url(#sg-con)" />
          <line x1="226" y1="80" x2="250" y2="80" stroke="var(--muted)" stroke-width="1.6" stroke-dasharray="3 3" />
          <g transform="translate(58,40)">${docIconSvg("PDF")}</g>
          <text x="58" y="76" text-anchor="middle" class="sg-label">Supporting document</text>
          <g transform="translate(58,120)">${docIconSvg("MD")}</g>
          <text x="58" y="156" text-anchor="middle" class="sg-label">Contradicting document</text>
          <circle cx="186" cy="80" r="40" fill="#2563eb" stroke="var(--bg-sunken)" stroke-width="3" />
          <text x="186" y="80" text-anchor="middle" fill="#fff" font-size="12" font-weight="700">Hypothesis</text>
          <text x="186" y="95" text-anchor="middle" fill="#dbeafe" font-size="10">(your idea)</text>
          <rect x="252" y="60" width="96" height="40" rx="8" class="sg-action" />
          <text x="300" y="77" text-anchor="middle" class="sg-action-text" font-weight="700">Open the page</text>
          <text x="300" y="91" text-anchor="middle" class="sg-action-text">or ask AI</text>
        </svg>
        <div class="profile-card">
          <strong>Click any node to see where it comes from</strong>
          <div class="muted" style="font-size:12px;">Open the exact quoted paragraph, or think through the next test without losing your place.</div>
        </div>`;
    }

    if (ch.stageKind === "engineering") {
      // Plain words for researchers (owner, 2026-12-08): no commit hashes or index internals in the story.
      const counts = ps.counts || {};
      const featTotal = Math.max(1, (ps.features || []).length);
      const checked = counts.verified || 0;
      return `
        <div>
          <div class="section-label">What you can check yourself</div>
          <div class="scrolly-bar-row" style="margin-bottom:8px;">
            <div class="scrolly-bar-meta"><span>Features whose checks passed</span><span class="mono">${checked} of ${featTotal}</span></div>
            <div class="scrolly-bar-track"><div class="scrolly-bar-fill" style="width:${((checked / featTotal) * 100).toFixed(0)}%;background:var(--accent);"></div></div>
          </div>
        </div>
        <div class="profile-card">
          <strong>Your project is a folder of plain text files</strong>
          <div class="muted" style="font-size:12px;">Documents, quotes and hypotheses are readable files with full history. The search index is rebuilt from them at any time.</div>
        </div>
        <div class="profile-card">
          <strong>Open source code (MIT license)</strong>
          <div class="muted" style="font-size:12px;">Anyone can read how a quote is checked or where data goes.</div>
        </div>`;
    }

    return `<div><p class="muted">${esc(ch.pitch)}</p></div>`;
  }

  const REPLAY_LABELS = {
    "H-101": "Replacement falls short",
    "H-102": "Full replacement",
    "H-103": "Partial replacement",
    "C-101": "19 analyst calls",
    "C-102": "Missing market prices",
    "C-103": "Vendor questions",
    "C-104": "Smaller discount",
    "C-105": "Outside sources",
    "C-107": "Peer comparisons",
    "P-001": "Vendor selection",
    "P-002": "Consultant briefings",
    "P-003": "Negotiation risk",
    demofreight_review2026: "Year-one review",
    demofreight_survey2026: "Staff survey",
  };

  function replayTerm(key, label) {
    return `<span class="term" data-term="${key}" role="button" tabindex="0">${esc(label)}</span>`;
  }

  function replayScenes(replay) {
    const { first_round: first, ai_run: ai, second_round: last } = replay.stages;
    const review = replay.proposal_review;
    const from = (link) => ({ from: link.claim, to: link.hypothesis, relation: link.relation });
    const contradictions = last.comparison.links.filter((link) => link.relation === "contradicts");
    const againstFull = contradictions.filter((link) => link.hypothesis === "H-102").length;
    return [
      {
        stage: first, title: "Researcher A writes two rival ideas",
        sentence: "Could in-house AI and occasional consultants replace the subscription?",
        left: Object.keys(first.claims), right: Object.keys(first.hypotheses),
        edges: first.comparison.links.map(from),
      },
      {
        stage: ai, title: "Local AI spots a risk",
        sentence: "Given only the first two documents, the model predicts worse contract negotiations.",
        left: Object.keys(replay.recorded_run.proposals).filter((id) => id !== review.proposal),
        right: [review.proposal], edges: [], ai: true,
      },
      {
        stage: last, title: "Researcher B adds a year of evidence",
        sentence: "A review and a staff survey make it possible to test what happened after the switch.",
        left: Object.keys(last.papers).filter((id) => !first.papers[id]),
        right: Object.keys(last.hypotheses).filter((id) => !first.hypotheses[id]),
        edges: [],
      },
      {
        stage: last, title: "The evidence rules out full replacement",
        sentence: `${againstFull} quotes count against full replacement, and one renewal bears out the AI’s warning.`,
        left: [...new Set(contradictions.map((link) => link.claim))],
        right: Object.keys(last.hypotheses), edges: contradictions.map(from), final: true,
      },
    ];
  }

  function replayItem(replay, scene, id) {
    const { papers, claims, hypotheses } = scene.stage;
    return papers[id] || claims[id] || hypotheses[id] || replay.recorded_run.proposals[id];
  }

  function replayGraphMarkup(replay, scene) {
    const { left, right, edges, stage, ai, final } = scene;
    const label = (id) => REPLAY_LABELS[id] || replayItem(replay, scene, id).title;
    const rows = Math.max(left.length, right.length);
    const column = (ids) => `<div class="replay-nodes">${ids.map((id) => {
      const hyp = stage.hypotheses[id];
      return `<button type="button" class="btn btn-secondary replay-node" data-replay-node="${esc(id)}" aria-pressed="false">
        <span>${esc(label(id))}</span>
        ${hyp && final ? `<span class="replay-node-status" data-status="${esc(hyp.status)}">${esc(hyp.status)}</span>` : ""}
      </button>`;
    }).join("")}</div>`;
    const line = (link) => {
      const start = left.indexOf(link.from);
      const end = right.indexOf(link.to);
      return `<line class="replay-link ${link.relation}" x1="0" y1="${start * 48 + 22}" x2="100" y2="${end * 48 + 22}" vector-effect="non-scaling-stroke"/>`;
    };
    const types = [];
    if (left.some((id) => stage.claims[id])) types.push(`Left: ${replayTerm("claim", "verified quotes")}`);
    if (left.some((id) => stage.papers[id])) types.push(`Left: ${replayTerm("document", "documents")}`);
    if (right.some((id) => stage.hypotheses[id])) types.push(`Right: ${replayTerm("hypothesis", "hypotheses")}`);
    if (ai) types.push(replayTerm("ai-synthesis", "AI proposals"));
    if (edges.length) {
      types.push(edges[0].relation === "contradicts"
        ? '<span class="replay-key contradicts">Dashed line · counts against</span>'
        : '<span class="replay-key supports">Solid line · supports</span>');
    }
    const model = replay.recorded_run;
    const review = replay.proposal_review;
    const warning = final ? `
      <details class="disclosure replay-details">
        <summary>How the AI warning held up</summary>
        <div class="replay-detail-body">
          <p>One contract renewal fits the warning. The recorded proposal stayed a suggestion.</p>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" data-replay-source="${esc(review.proposal)}">Read the AI proposal</button>
            <button type="button" class="btn btn-secondary" data-replay-source="${esc(review.quote)}">Read the verified quote</button>
          </div>
        </div>
      </details>` : "";
    const stats = stage.counts;
    return `
      <div class="replay-panel-meta">
        <span>Demo · Fictional company</span>
        ${ai ? replayTerm("ai-synthesis", "AI synthesis") : ""}
      </div>
      ${ai ? `<p class="replay-run-line">${esc(model.model)} · ${esc(replayDate(model.recorded_at))} · ${esc(replayHardware(model.hardware))}</p>` : ""}
      <div class="replay-graph" role="group" aria-label="Items in this part of the demo">
        ${edges.length ? `<svg class="replay-edges" viewBox="0 0 100 ${rows * 48 - 4}" preserveAspectRatio="none" aria-hidden="true">${edges.map(line).join("")}</svg>` : ""}
        ${column(left)}${column(right)}
      </div>
      <div class="replay-legend" aria-label="Graph legend">${types.map((type) => `<span>${type}</span>`).join("")}</div>
      <div class="replay-selection" hidden>
        <span class="replay-selected-name"></span>
        <button type="button" class="btn btn-secondary" data-replay-open>Open selected item</button>
      </div>
      ${warning}
      <details class="disclosure replay-details">
        <summary>See what Claimthinking checked</summary>
        <div class="replay-detail-body">
          <p>${stats.documents} documents · ${stats.hypotheses} ${replayTerm("hypothesis", "hypotheses")} · ${stats.verified_quotes} ${replayTerm("claim", "verified quotes")}</p>
          <p>${stage.linter.summary.total_issues} ${stage.linter.summary.total_issues === 1 ? "issue" : "issues"} flagged in the project.</p>
          ${stage.linter.issues.length ? `<ul>${stage.linter.issues.map((issue) => `<li>${esc(issue.target_id)} · ${issue.code === "ECHO-UNTESTED-HYPOTHESIS" ? "No search for opposing evidence is recorded." : "Part of the early argument is missing."}</li>`).join("")}</ul>` : ""}
          <p>${replayTerm("ach", "Compare hypotheses")} by how many approved quotes count against them.</p>
          <ol>${stage.comparison.ranking.map((r) => `<li><strong>${esc(label(r.hypothesis_id))}</strong> · ${r.contradictions} against</li>`).join("")}</ol>
          <details class="disclosure replay-details">
            <summary>${stage.methods.length} suggested research methods</summary>
            <div class="replay-detail-body">
              ${stage.methods.map((method) => `<details class="disclosure replay-details">
                <summary>${esc(method.name)}${method.status === "planned" ? " (planned)" : ""}</summary>
                <div class="replay-detail-body">
                  ${method.term && GLOSSARY[method.term] ? replayTerm(method.term, "What this method means") : ""}
                  ${method.firings.map((firing) => `<p>${esc(firing.why)} ${esc(firing.found)}</p>`).join("")}
                </div>
              </details>`).join("")}
            </div>
          </details>
        </div>
      </details>`;
  }

  function replayDate(date) {
    return new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" }).format(new Date(date));
  }

  function replayHardware(hardware) {
    return hardware.split(", ").slice(-2).join(" · ");
  }

  function openReplayItem(replay, scene, id, page) {
    const { papers, claims, hypotheses } = scene.stage;
    const model = replay.recorded_run;
    const item = replayItem(replay, scene, id);
    const row = (label, text) => `<dt>${label}</dt><dd>${esc(text)}</dd>`;
    const paperInfo = (paper, key) =>
      `<dl>${row("Document key", key)}${row("Added by", paper.added_by)}${row("Date added", replayDate(paper.added_at))}${row(replayTerm("sha256", "Document fingerprint"), paper.sha256)}</dl>`;
    const pageButton = (key, number, label) =>
      `<button type="button" class="btn btn-secondary" data-replay-document="${esc(key)}" data-replay-page="${number || ""}">${esc(label)}</button>`;

    let body;
    if (papers[id]) {
      body = `${paperInfo(item, id)}${Object.entries(item.pages).filter(([number]) => !page || number === page).map(([number, text]) =>
        `<section class="replay-paper"><h3>Page ${esc(number)}</h3>${text.split(/\n\n+/).map((part) => `<p>${esc(part)}</p>`).join("")}</section>`).join("")}`;
    } else if (claims[id]) {
      const paper = papers[item.source];
      body = `<p><strong>Verified evidence</strong> · found word for word on page ${item.page}</p>
        <blockquote>${esc(item.quote)}</blockquote>
        <dl>${row("Quote ID", id)}${row("Approved by", item.approved_by)}${row("Date approved", replayDate(item.approved_at))}</dl>
        <h3>${esc(paper.title)}</h3>${paperInfo(paper, item.source)}
        ${pageButton(item.source, item.page, `Open page ${item.page}`)}`;
    } else if (hypotheses[id]) {
      const evidence = scene.stage.comparison.links.filter((link) => link.hypothesis === id);
      const earliest = replay.stages.first_round.hypotheses[id];
      body = `<p>${esc(item.statement)}</p><dl>
        ${row("Hypothesis ID", id)}
        ${row(replayTerm("hypstatus", "Status"), item.status)}
        ${row(replayTerm("falsification", "What would prove it wrong"), item.falsification_criterion)}
        ${row("Written by", item.author)}${row("Date written", replayDate(item.created_at))}
        ${row("Version", item.version)}${row("Last edited by", item.last_edited_by)}${row("Last edited", replayDate(item.updated_at))}
        ${item.change_note ? row("Change note", item.change_note) : ""}
      </dl>
      ${item.source_refs.map((source) => pageButton(source.paper_id, source.page,
        source.page ? `${source.paper_title} · page ${source.page}` : source.paper_title)).join("")}
      ${evidence.length ? `<h3>Verified evidence linked by the researchers</h3><ul>${evidence.map((link) =>
        `<li><button type="button" class="btn btn-secondary" data-replay-document="${esc(link.claim)}">${esc(link.claim)} · ${link.relation === "contradicts" ? "counts against" : "supports"}</button></li>`).join("")}</ul>` : ""}
      ${earliest && earliest.version < item.version ? `<details class="disclosure replay-details"><summary>Earlier version</summary><div class="replay-detail-body">
        <p>Version ${earliest.version} · ${esc(earliest.status)} · ${esc(replayDate(earliest.updated_at))}</p>
        <p>${esc(earliest.statement)}</p></div></details>` : ""}`;
    } else {
      body = `<p><strong>AI synthesis</strong> · recorded suggestion</p><p>${esc(item.statement)}</p>
        <dl>${row("Requested by", item.requested_by)}${row("Model", model.model)}
        ${row("Recorded on", replayDate(model.recorded_at))}${row("Computer used", model.hardware)}
        ${row("Measured run time", `${model.seconds} seconds`)}
        ${row(replayTerm("sha256", "Model fingerprint"), model.model_digest)}
        ${row(replayTerm("falsification", "What would prove it wrong"), item.falsification_criterion)}</dl>
        <h3>Quotes the model saw</h3>
        ${item.cited_claims.map((key) => `<button type="button" class="btn btn-secondary" data-replay-document="${esc(key)}">Read ${esc(key)}</button>`).join("")}`;
    }
    openModal(item.title, `<div class="replay-source"><p class="muted">Demo · Fictional company</p>${body}</div>`);
    $("closeModalBtn").focus({ preventScroll: true });
    $("modalBody").querySelectorAll("[data-replay-document]").forEach((button) => {
      button.onclick = () => openReplayItem(replay, scene, button.dataset.replayDocument, button.dataset.replayPage);
    });
  }

  function bindReplayPanel(panel, replay, scene) {
    panel.onclick = (event) => {
      const button = event.target.closest("button");
      if (!button || !button.matches("[data-replay-node], [data-replay-source], [data-replay-open]")) return;
      const selection = panel.querySelector(".replay-selection");
      const id = button.dataset.replayNode;
      if (id && button.getAttribute("aria-pressed") !== "true") {
        panel.querySelectorAll("[data-replay-node]").forEach((node) => {
          node.setAttribute("aria-pressed", String(node === button));
        });
        selection.hidden = false;
        selection.dataset.selected = id;
        selection.querySelector(".replay-selected-name").textContent = replayItem(replay, scene, id).title;
      } else {
        const selected = id || button.dataset.replaySource || selection.dataset.selected;
        if (selected) openReplayItem(replay, scene, selected);
      }
    };
  }

  const WORKFLOW_MOTION = {
    arrive: [
      { opacity: 0, transform: "translateY(12px)" },
      { opacity: 1, transform: "translateY(0)" },
    ],
    upload: [
      { opacity: 0, transform: "translate(-110%, -30px) rotate(-5deg)" },
      { opacity: 1, offset: 0.18 },
      { opacity: 1, transform: "translate(0, 0) rotate(0)" },
    ],
    scan: [
      { opacity: 0, transform: "translateX(-100%)" },
      { opacity: 1, offset: 0.1 },
      { opacity: 1, offset: 0.8 },
      { opacity: 0, transform: "translateX(310%)" },
    ],
  };

  function workflowMotion(kind, at, duration = 400) {
    return `data-workflow-motion="${kind}" data-at="${at}" data-duration="${duration}"`;
  }

  function workflowUpload(documents, added) {
    return `
      <div class="workflow-upload">
        <div>
          <p class="workflow-label">On this computer</p>
          <ul class="workflow-file-list">
            ${documents.map((title) => `<li><span aria-hidden="true">▤</span> ${esc(title)}</li>`).join("")}
          </ul>
        </div>
        <div class="workflow-dropzone">
          <p class="workflow-label">Add documents</p>
          <p class="workflow-drop-label">Drop files here</p>
          <ul class="workflow-file-list">
            ${documents.map((title, index) => `<li ${workflowMotion("upload", 1100 + index * 1900, 950)}>
              <span aria-hidden="true">✓</span> ${esc(title)}</li>`).join("")}
          </ul>
        </div>
      </div>
      <p class="workflow-confirm" ${workflowMotion("arrive", 5100)}>${added} documents added</p>`;
  }

  function workflowTypedText(value, at, duration) {
    return `<span class="sr-only">${esc(value)}</span><span aria-hidden="true" data-workflow-type="${esc(value)}"
      data-at="${at}" data-duration="${duration}"></span>`;
  }

  function workflowTypingTrack(element) {
    const letters = Array.from(element.dataset.workflowType);
    const duration = Number(element.dataset.duration);
    const pauses = letters.map((letter) => letter === "," ? 140 : letter === "." ? 240 : 0);
    const pauseTotal = pauses.reduce((sum, pause) => sum + pause, 0);
    // Keep room for the keystrokes, even when a short field contains many punctuation marks.
    const pauseBudget = Math.min(pauseTotal, duration / 2);
    const pauseScale = pauseTotal ? pauseBudget / pauseTotal : 0;
    const interval = (duration - pauseBudget) / Math.max(1, letters.length);
    let time = 0;
    const reveals = pauses.map((pause) => {
      const reveal = time + interval;
      time = reveal + pause * pauseScale;
      return reveal;
    });
    return { element, letters, reveals, duration, at: Number(element.dataset.at) };
  }

  function workflowAnimationScenes(replay) {
    const { first_round: first, second_round: last } = replay.stages;
    const model = replay.recorded_run;
    const hypothesis = first.hypotheses["H-102"];
    const firstDocs = Object.keys(first.papers);
    const laterDocs = Object.keys(last.papers).filter((id) => !first.papers[id]);
    const docName = (id) => REPLAY_LABELS[id] || { demofreight_memo2024: "Board memo", demofreight_aiplan2025: "AI rollout plan" }[id] || last.papers[id].title;
    const review = last.comparison.ranking.find((item) => item.hypothesis_id === "H-102");
    const proof = last.claims[replay.proposal_review.quote];
    return [
      {
        label: "Add documents", view: "Collect & Read", who: "Researcher A", time: 7500,
        html: workflowUpload(firstDocs.map(docName), first.counts.documents),
      },
      {
        label: "Write a hypothesis", view: "Hypotheses", who: "Researcher A", time: 13500,
        html: `
          <div class="workflow-editor">
            <h4>New ${replayTerm("hypothesis", "hypothesis")}</h4>
            <p class="workflow-label">What might be true?</p>
            <div class="workflow-field">${workflowTypedText(hypothesis.statement, 900, 4000)}</div>
            <p class="workflow-label">${replayTerm("falsification", "What would prove it wrong?")}</p>
            <div class="workflow-field">${workflowTypedText(hypothesis.falsification_criterion, 5300, 4000)}</div>
            <div class="workflow-actions">
              <span class="workflow-demo-action">Save hypothesis</span>
              <span class="workflow-confirm" ${workflowMotion("arrive", 9800)}>Saved · ${hypothesis.version === 1 ? "First version" : "Updated version"}</span>
            </div>
          </div>`,
      },
      {
        label: "Ask local AI", view: "Hypotheses", who: "Recorded local AI run", time: 6500,
        html: `
          <div class="workflow-ai-card">
            <p class="workflow-label">${replayTerm("ai-synthesis", "AI synthesis")}</p>
            <p>${esc(model.model)} · ${model.seconds} seconds when recorded</p>
            <div class="workflow-scan"><span ${workflowMotion("scan", 480, 2000)}></span></div>
            <div class="workflow-result" ${workflowMotion("arrive", 2700)}>
              <strong>Negotiation risk</strong>
              <p>The model proposed that negotiation results would get worse.</p>
            </div>
          </div>`,
      },
      {
        label: "Add later evidence", view: "Collect & Read", who: "Researcher B", time: 7500,
        html: workflowUpload(laterDocs.map(docName), last.counts.documents - first.counts.documents),
      },
      {
        label: "Check the evidence", view: "Check", who: "Researcher B", time: 10000,
        html: `
          <div class="workflow-ai-card">
            <p class="workflow-label">Verify against the archived pages</p>
            <div class="workflow-scan"><span ${workflowMotion("scan", 550, 1700)}></span></div>
            <div class="workflow-result" ${workflowMotion("arrive", 2450)}>
              <strong>${last.counts.verified_quotes} quotes verified word for word</strong>
              <p>${esc(docName(proof.source))} · page ${proof.page}</p>
              <blockquote>${esc(proof.quote)}</blockquote>
            </div>
            <div class="workflow-result" ${workflowMotion("arrive", 4100)}>
              <strong>Full replacement · ${esc(review.status)}</strong>
              <p>${review.contradictions} verified quotes count against it.</p>
            </div>
            <div class="workflow-result" ${workflowMotion("arrive", 5650)}>
              <strong>Replacement falls short · ${esc(last.hypotheses["H-101"].status)}</strong>
              <p>The sources include evidence for and against this idea.</p>
            </div>
          </div>`,
      },
    ];
  }

  function createWorkflowPlayback(replay) {
    const scenes = workflowAnimationScenes(replay);
    const starts = [];
    let total = 0;
    scenes.forEach((scene) => { starts.push(total); total += scene.time; });

    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const stage = $("workflowStage");
    const play = $("workflowPlay");
    const restart = $("workflowRestart");
    const progress = $("workflowProgress");
    const buttons = scenes.map((scene, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-secondary workflow-chapter";
      button.setAttribute("aria-controls", stage.id);
      button.textContent = scene.label;
      button.addEventListener("click", () => select(index));
      return button;
    });
    $("workflowChapters").replaceChildren(...buttons);
    progress.max = total;
    $("workflowLabel").textContent = `${total / 1000} seconds · Demo · Fictional company`;

    let current = -1;
    let elapsed = 0;
    let startedAt = 0;
    let frame = 0;
    let animations = [];
    let typing = [];

    function show(time, complete = false) {
      const index = scenes.findIndex((scene, i) => time < starts[i] + scene.time);
      const next = index === -1 ? scenes.length - 1 : index;
      const scene = scenes[next];
      if (next !== current) {
        current = next;
        stage.dataset.scene = String(next);
        stage.innerHTML = `
          <div class="workflow-stage-bar"><strong>${esc(scene.view)}</strong><span>${esc(scene.who)}</span></div>
          <div class="workflow-stage-body">${scene.html}</div>`;
        $("workflowSceneName").textContent = scene.label;
        buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === next)));
        animations.forEach(({ animation }) => animation.cancel());
        animations = [...stage.querySelectorAll("[data-workflow-motion]")].map((element) => {
          const duration = Number(element.dataset.duration);
          const animation = element.animate(WORKFLOW_MOTION[element.dataset.workflowMotion], { duration, fill: "both", easing: "ease-out" });
          animation.pause();
          return { animation, duration, at: Number(element.dataset.at) };
        });
        typing = [...stage.querySelectorAll("[data-workflow-type]")].map(workflowTypingTrack);
      }
      const localTime = complete ? scene.time : time - starts[next];
      for (const { animation, at, duration } of animations) {
        animation.currentTime = Math.max(0, Math.min(duration, localTime - at));
      }
      for (const { element, letters, reveals, at, duration } of typing) {
        const typedFor = localTime - at;
        const nextLetter = reveals.findIndex((reveal) => reveal > typedFor);
        const text = letters.slice(0, nextLetter < 0 ? letters.length : nextLetter).join("");
        if (element.textContent !== text) element.textContent = text;
        element.toggleAttribute("data-typing", typedFor > 0 && typedFor < duration);
      }
      progress.value = time;
    }

    function syncControls() {
      play.hidden = motionPreference.matches;
      play.textContent = frame ? "Pause animation" : elapsed >= total ? "Replay animation" : elapsed > 0 ? "Resume animation" : "Play animation";
      restart.hidden = motionPreference.matches || (!frame && elapsed === 0);
      progress.hidden = motionPreference.matches;
      $("workflowMotionNote").hidden = !motionPreference.matches;
    }

    function pause() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      syncControls();
    }

    function tick(now) {
      // A frame's timestamp can lie just before the click that started playback: never run backwards.
      elapsed = Math.min(total, Math.max(elapsed, now - startedAt));
      show(elapsed);
      if (elapsed < total) frame = requestAnimationFrame(tick);
      else pause();
    }

    function start() {
      if (motionPreference.matches) return;
      if (elapsed >= total) elapsed = 0;
      startedAt = performance.now() - elapsed;
      frame = requestAnimationFrame(tick);
      syncControls();
    }

    function select(index) {
      pause();
      elapsed = starts[index];
      show(elapsed, true);
      syncControls();
    }

    play.addEventListener("click", () => { if (frame) pause(); else start(); });
    restart.addEventListener("click", () => { pause(); elapsed = 0; show(elapsed); start(); });
    motionPreference.addEventListener("change", () => select(motionPreference.matches ? scenes.length - 1 : current));
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
    stage.addEventListener("focusin", pause);
    if (motionPreference.matches) select(scenes.length - 1);
    else { show(0); syncControls(); }
    return { pause };
  }

  // The recorded case is independent of the current vault and any practice uploads.
  let caseStep = 0;
  let practiceSpace = "";
  let importedSamples = false;

  function renderCase() {
    const replay = state.workspace.home_replay;
    const root = $("view-case");
    if (!replay?.recorded_review) {
      root.textContent = "The fictional case is available in the example project.";
      return;
    }
    const scenes = replayScenes(replay);
    const first = scenes[0].stage, last = scenes[3].stage;
    const review = replay.recorded_review;
    const proof = (id, label) => `<button class="btn btn-secondary" data-replay-source="${esc(id)}">${esc(label || REPLAY_LABELS[id])}</button>`;
    const model = (run) => `<p class="case-model">Recorded locally · ${esc(run.model)} · ${run.seconds} s</p>
      <details class="learn-more"><summary>About this run</summary><p>${esc(run.recorded_at)} · ${esc(run.hardware)}</p>
      <p>${replayTerm("sha256", "Model fingerprint")} · ${esc(run.model_digest)}</p></details>`;
    const steps = [
      { name: "Documents", title: "Can AI replace our analyst subscription?",
        text: "The board plans to cancel its IT analyst subscription. Staff would use an AI assistant, internal records and occasional consultants.",
        body: `<div class="form-actions">${proof("demofreight_memo2024", "Board decision")}${proof("demofreight_aiplan2025", "AI rollout plan")}</div>
          <blockquote class="hc-excerpt">${esc(first.claims["C-102"].quote)}</blockquote>${proof("C-102", "See the verified quote on page 1")}`,
        extra: state.isSnapshot ? "Read-only copy · The two documents are included." : `<div data-practice></div>` },
      { name: "Rival ideas", title: "What would rule out full replacement?",
        text: first.hypotheses["H-102"].falsification_criterion, scene: 0,
        extra: proof("H-102", "Open the original test") },
      { name: "AI proposal", title: "Qwen spots a risk in negotiations",
        text: "The local model saw two ideas and two verified quotes. It predicted worse contract terms before seeing the year-one review.",
        scene: 1, extra: model(replay.recorded_run) + proof("P-003", "Read the prediction") },
      { name: "AI check", title: "Which passages meet the test?",
        text: "Qwen picked passages from five new quotes using the original test. Claimthinking verified their wording against the pages.",
        extra: model(review),
        body: `<div class="form-actions">${proof("demofreight_review2026")}${proof("demofreight_survey2026")}</div>
        <h3>AI selection · Two counterexamples</h3>
        ${review.result.counterexamples.map(id => `<blockquote class="hc-excerpt">${esc(last.claims[id].quote)}</blockquote>${proof(id, id + " · Open proof")}`).join("")}
        <h3>Useful for a narrower task</h3>${review.result.partial_success.map(id => proof(id, id + " · " + last.claims[id].title)).join("")}` },
      { name: "Decision", title: "Keep AI for routine work. Retain outside sources.",
        text: "AI handled 18 of 23 vendor questions without outside help. One smaller discount alone cannot tell us why it fell.",
        scene: 3, extra: `<p>Researcher B marked full replacement as refuted. Three quotes count against it, including a further concern about peer comparisons.</p>
         ${proof("H-102", "Compare versions 1 and 2")}` },
    ];
    const step = steps[caseStep];
    const scene = scenes[step.scene ?? (caseStep === 0 ? 0 : 3)];
    const final = caseStep === steps.length - 1;
    const inProject = state.workspace.active_space?.id === "analyst-subscription";
    root.innerHTML = `<div class="view-toolbar"><h2>Demo Freight · Fictional case</h2>
      <div class="segmented case-nav" role="group" aria-label="Case steps">${steps.map((s, i) => `<button class="seg-btn${i === caseStep ? " active" : ""}" data-case-step="${i}" aria-pressed="${i === caseStep}">${i+1} ${s.name}</button>`).join("")}</div></div>
      <article class="card case-stage">
        <div class="case-copy"><span class="badge badge-info">Step ${caseStep+1} of ${steps.length}</span>
          <h2 tabindex="-1">${step.title}</h2><p>${esc(step.text)}</p>${step.extra}
        </div>
        <div class="case-evidence">${step.body || replayGraphMarkup(replay, scene)}</div>
      </article>
      <div class="form-actions case-actions">
        <button class="btn btn-secondary" data-case-step="${Math.max(0,caseStep-1)}" ${caseStep ? "" : "disabled"}>Back</button>
        ${final ? `${inProject ? '<button class="btn btn-secondary" data-case-map>Explore the evidence map</button>' : ""}
          <button class="btn btn-primary" data-case-save>Save decision as Markdown</button>` :
          `<button class="btn btn-primary" data-case-step="${caseStep+1}">Next · ${steps[caseStep+1].name}</button>`}
      </div>`;
    bindReplayPanel(root, replay, scene);
    root.querySelectorAll("[data-case-step]").forEach(b => b.onclick = () => {
      caseStep = Number(b.dataset.caseStep);
      renderCase();
      root.querySelector("h2[tabindex]").focus({ preventScroll: true });
      window.scrollTo(0, 0);
    });
    const practice = root.querySelector("[data-practice]");
    if (practice) {
      practice.innerHTML = `${importedSamples ? "" : '<button class="btn btn-secondary" data-upload>Upload both to a new local project</button>'}
        <p class="muted" role="status">${importedSamples ? "Both files uploaded." : "Optional practice copy. The next steps replay the prepared case."}</p>
        ${practiceSpace ? `<a class="btn btn-secondary" href="?space=${encodeURIComponent(practiceSpace)}#dms" target="_blank" rel="noopener">View uploads in a new tab</a>` : ""}`;
      const button = practice.querySelector("button");
      if (button) button.onclick = () => runBusy(button, "Uploading…", async () => {
        root.querySelectorAll("[data-case-step]").forEach(b => b.disabled = true);
        try {
          const researcher = $("activeUserInput").value.trim() || "researcher";
          if (!practiceSpace) {
            const created = await apiPost("/api/spaces", { name: "Demo Freight practice", researcher });
            practiceSpace = created.space.id;
          }
          const files = Object.entries(first.papers).map(([id, p]) => ({
            filename: id + ".txt", title: p.title, text: Object.values(p.pages).join("\n\n"),
          }));
          // Two fictional documents of the example itself, so no confirmation is needed (CT-B53).
          const res = await apiPost("/api/ingest/upload", { files, space_id: practiceSpace, tlp: "TLP:CLEAR", researcher, example_project_ok: true });
          const failed = res.results.find(r => r.status !== "ok");
          if (failed || res.results.length !== files.length) throw new Error(failed?.error || "Some files are missing.");
          importedSamples = true;
          renderCase();
        } catch (error) {
          practice.querySelector("[role=status]").textContent = error.message;
          root.querySelectorAll("[data-case-step]").forEach(b => b.disabled = false);
        }
      });
    }
    root.querySelector("[data-case-map]")?.addEventListener("click", () => {
      switchView("constellation");
      document.querySelector('[data-submode="graph"]').click();
      showWholeGraph();
      state.graphTrail = ["H-102"];
      selectNode("H-102");
    });
    root.querySelector("[data-case-save]")?.addEventListener("click", () => {
      const h = last.hypotheses["H-102"];
      const lines = ["# Demo Freight · Fictional decision record", h.statement, h.falsification_criterion,
        `Version ${h.version} · ${h.status} · ${h.last_edited_by} · ${h.updated_at}`, h.change_note,
        "## Researcher comparison", ...last.comparison.ranking.map(r => `${r.hypothesis_id} · ${r.title} · ${r.contradictions} against · ${r.status}`),
        "## AI synthesis · recorded locally", replay.recorded_run.proposals["P-003"].statement,
        "Possible counterexamples · " + review.result.counterexamples.join(", "), "Partial success · " + review.result.partial_success.join(", "),
        ...[replay.recorded_run, review].map(r => [r.model, r.model_digest, r.recorded_at, r.hardware, r.seconds + " s"].join(" · ")),
        "## Verified evidence", ...Object.entries(last.claims).map(([id,c]) =>
          `### ${id} · ${c.source} · page ${c.page}\n\n> ${c.quote}\n\nSHA-256 ${last.papers[c.source].sha256}`)];
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([lines.join("\n\n")], { type: "text/markdown" }));
      a.download = "Demo-Freight-H-102.md";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
  }

  function renderReplay(replay) {
    $("homeReplay").classList.toggle("hidden", !replay);
    if (!replay) {
      state.workflowPlayback?.pause();
      return null;
    }
    if (!state.workflowPlayback) state.workflowPlayback = createWorkflowPlayback(replay);
    const scenes = replayScenes(replay);
    const steps = $("replaySteps");
    const sticky = $("replaySticky");
    steps.innerHTML = scenes.map((scene, i) => `
      <article class="card replay-step${scene.final ? " replay-final" : ""}" data-replay-step="${i}">
        <p class="replay-step-label">Demo · Fictional company${scene.ai ? ` · ${replayTerm("ai-synthesis", "AI synthesis")}` : ""}</p>
        <h3>${esc(scene.title)}</h3>
        <p>${esc(scene.sentence)}</p>
        <div class="replay-inline">${replayGraphMarkup(replay, scene)}</div>
      </article>`).join("");
    const cards = [...steps.children];
    cards.forEach((card, i) => bindReplayPanel(card.querySelector(".replay-inline"), replay, scenes[i]));
    const show = (index) => {
      const scene = scenes[index];
      if (sticky.dataset.replayActive === String(index)) return;
      sticky.dataset.replayActive = index;
      cards.forEach((card, i) => card.classList.toggle("is-active", i === index));
      sticky.innerHTML = `<div class="card replay-stage">${replayGraphMarkup(replay, scene)}</div>`;
      bindReplayPanel(sticky.firstElementChild, replay, scene);
    };
    delete sticky.dataset.replayActive;
    show(0);
    return () => {
      if (!sticky.getClientRects().length) return;
      show(scrollStoryIndex(sticky, cards));
    };
  }

  function scrollStoryIndex(stage, cards) {
    const line = stage.getBoundingClientRect().top + 8;
    let index = 0;
    cards.forEach((card, i) => { if (card.getBoundingClientRect().top <= line) index = i; });
    const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
    if (atEnd && cards[cards.length - 1].getBoundingClientRect().top < window.innerHeight) {
      index = cards.length - 1;
    }
    return index;
  }

  // Business readers see the tools and rows that matter to them; the table itself stays one (docs/FEATURES.md).
  function businessComparison(usp, audience) {
    if (audience !== "business" || !(usp.columns || []).length) return usp;
    const tools = ["Cloverpop / 1000minds", "Sherpany / Brainloop", "NotebookLM", "OpenAI Voyager"].map((n) => usp.columns.indexOf(n)).filter((i) => i >= 0);
    const ours = usp.columns.length - 1;
    const ids = ["CT-005", "CT-049"];
    const board = usp.rows.filter((r) => /decisions/i.test(r.group || ""));
    const trust = usp.rows.filter((r) => ids.some((id) => (r.feature_ids || []).includes(id))).map((r) => ({ ...r, group: "Facts and privacy" }));
    return { ...usp, columns: [...tools, ours].map((i) => usp.columns[i]), rows: [...board, ...trust].map((r) => ({ ...r, values: [...tools, ours].map((i) => r.values[i]) })) };
  }

  function openChapterView(ch) {
    switchView(ch.targetView);
    const tab = ch.targetPanel && document.querySelector(`.sub-tab[data-subpanel="${ch.targetPanel}"]`);
    if (tab) tab.click();
  }

  function syncHomeActiveChapter(chapters, idx) {
    const safeIdx = Math.max(0, Math.min(chapters.length - 1, idx));
    state.homeChapter = safeIdx;
    const ch = chapters[safeIdx];
    const ps = state.workspace.project_status || {};
    $("scrollyStepsContainer").querySelectorAll(".scrolly-step").forEach((el, i) => {
      el.classList.toggle("is-active", i === safeIdx);
    });
    $("scrollyStageDots").querySelectorAll(".scrolly-dot-btn").forEach((dot, i) => {
      dot.classList.toggle("active", i === safeIdx);
    });
    if (!ch) return;
    $("scrollyStageBadge").textContent = ch.pillText || `${ch.verifiedCount}/${ch.features.length} verified`;
    $("scrollyStageBody").innerHTML = renderHomeStageMarkup(ch, ps, state.workspace);
    $("scrollyStageCaption").textContent = ch.eyebrow;
    $("scrollyStageJumpBtn").textContent = ch.ctaLabel;
    $("scrollyStageJumpBtn").onclick = () => openChapterView(ch);
  }

  function renderHomeView() {
    const ws = state.workspace || {};
    const ps = ws.project_status || { features: [], categories: [], counts: {}, pdf_coverage: { counts: {} }, git: { commits: [] } };
    const counts = ps.counts || {};
    const features = ps.features || [];
    const pdfCov = (ps.pdf_coverage && ps.pdf_coverage.counts) || {};
    const commits = (ps.git && ps.git.commits) || [];
    const latest = commits[0] || {};
    const pdfInfo = ps.updated_guide_pdf || {};
    const repoUrl = ps.repository_url || "https://github.com/sommeralex/claimthinking";
    const verifiedClaims = (ws.claims || []).filter((c) => c.verified).length;
    const totalClaims = (ws.claims || []).length;
    const redCount = countPrivateItems(ws).total;
    const st = (ws.store_capabilities && ws.store_capabilities.stats) || {};
    const nosqlCount = st.nosql_collections ? Object.keys(st.nosql_collections).length : 0;

    $("homePdfGuideLink").href = state.isSnapshot
      ? (pdfInfo.github_url || `${repoUrl}/blob/main/docs/assets/claimthinking-updated-guide-en.pdf`)
      : "/api/docs/updated-guide.pdf";

    // No number tiles above the story (owner, 2026-12-08): figures without context mean nothing to a newcomer;
    // each chapter shows its own figure where it is explained.

    const audience = homeAudience();
    $("view-home").dataset.audience = audience;
    document.querySelectorAll("[data-audience-choice]").forEach((b) => {
      const on = b.dataset.audienceChoice === audience;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
    if (audience === "business") {
      $("homeHeroDecision").innerHTML = `<div class="section-label">New business software: which option?</div>
        <div>${businessOptionBars()}</div>
        <div class="hero-decision-facts"><span class="badge badge-success">Sources checked</span><span class="badge badge-warn">1 objection, answered</span><span class="badge badge-danger">US cloud: loss in the worst case</span></div>
        <p class="muted biz-note">Fictional example: ${EXAMPLE_DECISION.company}</p>`;
    }

    const chapters = buildHomeChapters(ps, ws);
    $("scrollyStepsContainer").innerHTML = chapters.map((ch) => `
      <article class="scrolly-step${ch.idx === state.homeChapter ? " is-active" : ""}" data-step-idx="${ch.idx}">
        <div class="scrolly-step-head">
          <span class="scrolly-step-eyebrow">${esc(ch.eyebrow)}</span>
          <span class="badge ${esc(ch.pillKind || "badge-info")}">${esc(ch.pillText || "")}</span>
        </div>
        <h3>${esc(ch.headline)}</h3>
        <p>${esc(ch.pitch)}</p>
        <div style="margin-bottom:10px;">
          <button type="button" class="btn btn-secondary btn-sm" data-jump-view="${esc(ch.targetView)}">${esc(ch.ctaLabel)}</button>
        </div>
      </article>`).join("");

    $("scrollyStageDots").innerHTML = chapters.map((ch) => `
      <button type="button" class="scrolly-dot-btn${ch.idx === state.homeChapter ? " active" : ""}" data-dot-idx="${ch.idx}" aria-label="Show chapter ${ch.idx + 1}: ${esc(ch.eyebrow)}"></button>`).join("");

    $("scrollyStepsContainer").querySelectorAll("[data-jump-view]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        openChapterView(chapters[Number(btn.closest("[data-step-idx]").dataset.stepIdx)]);
      });
    });

    $("scrollyStepsContainer").querySelectorAll(".scrolly-step").forEach((card) => {
      card.addEventListener("click", () => {
        syncHomeActiveChapter(chapters, Number(card.dataset.stepIdx || 0));
      });
    });

    $("scrollyStageDots").querySelectorAll(".scrolly-dot-btn").forEach((dot) => {
      dot.addEventListener("click", () => {
        const idx = Number(dot.dataset.dotIdx || 0);
        syncHomeActiveChapter(chapters, idx);
        const targetCard = $("scrollyStepsContainer").querySelector(`[data-step-idx="${idx}"]`);
        if (targetCard) targetCard.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });

    const updateReplay = renderReplay(ws.home_replay);
    if (state.homeScrollHandler) window.removeEventListener("scroll", state.homeScrollHandler);
    // Deterministic rule: a card becomes active once its top edge reaches the top edge of the
    // sticky stage on the right (the old IntersectionObserver thresholds fired for several cards
    // at once, so the stage switched at seemingly random moments). At the end of the page the
    // last card wins even if it can never scroll that high.
    let ticking = false;
    state.homeScrollHandler = () => {
      if (ticking || state.activeView !== "home") return;
      ticking = true;
      requestAnimationFrame(() => {
        ticking = false;
        const stage = document.querySelector(".scrolly-sticky-wrap");
        const cards = [...$("scrollyStepsContainer").querySelectorAll(".scrolly-step")];
        if (!stage || !cards.length) return;
        const idx = scrollStoryIndex(stage, cards);
        if (updateReplay) updateReplay();
        if (state.homeChapter !== idx) syncHomeActiveChapter(chapters, idx);
      });
    };
    window.addEventListener("scroll", state.homeScrollHandler, { passive: true });
    state.homeScrollHandler();

    syncHomeActiveChapter(chapters, state.homeChapter);
    $("homeCloseSub").textContent = "Start with your own documents, then write a hypothesis that could be proven wrong.";

    $("homeTechSummaryRow").innerHTML = `
      <div class="kpi-grid" style="margin-bottom:0;">
        <div class="kpi-card"><div class="kpi-lbl">Verified Engineering Features</div><div class="kpi-val">${counts.verified || 0}/${features.length}</div></div>
        <div class="kpi-card"><div class="kpi-lbl">Original PDF Coverage</div><div class="kpi-val">${pdfCov.implemented || 0}/${pdfCov.total || 0} (${pdfCov.partial || 0} partial)</div></div>
        <div class="kpi-card"><div class="kpi-lbl">Latest Git Commit (${esc((ps.git && ps.git.branch) || "main")})</div><div class="kpi-val mono">${esc(latest.hash || "local")}</div></div>
      </div>
    `;
    $("homeTechStorageRow").innerHTML = `
      <div class="kpi-grid" style="margin-bottom:0;">
        <div class="kpi-card"><div class="kpi-lbl">SQLite FTS5 Index</div><div class="kpi-val">${st.fts_chunks ?? 0} chunks (${st.fts_db_kb ?? 0} KB)</div></div>
        <div class="kpi-card"><div class="kpi-lbl">SQLiteVectorStore</div><div class="kpi-val">${st.vector_count ?? 0} vectors (${st.vector_db_kb ?? 0} KB)</div></div>
        <div class="kpi-card"><div class="kpi-lbl">JsonFileNoSQLStore</div><div class="kpi-val">${nosqlCount} collections · Optional Qdrant REST</div></div>
      </div>
    `;

    const usp = businessComparison(ps.usp_comparison || { columns: [], rows: [] }, audience);
    if (usp.columns && usp.columns.length) {
      const others = usp.columns.slice(0, -1);
      const table = $("homeComparisonTable");
      const toolPicker = $("homeComparisonTool");
      const previousTool = toolPicker.value;
      toolPicker.innerHTML = '<option value="">Claimthinking only</option>' +
        others.map((name, i) => `<option value="${i}">${esc(name)}</option>`).join("");
      toolPicker.value = others[previousTool] === undefined ? "" : previousTool;
      toolPicker.closest(".usp-mobile-picker").classList.toggle("hidden", others.length === 0);
      const cell = (v, i) => (v === "-"
        ? `<td class="usp-cell usp-none" data-usp-tool="${i}" aria-label="not offered">–</td>`
        : `<td class="usp-cell" data-usp-tool="${i}">${esc(v)}</td>`);
      table.innerHTML = `
        <thead><tr><th scope="col" class="usp-dim usp-stick-1">Feature</th><th scope="col" class="usp-cell usp-ours usp-stick-2">Claimthinking</th>${others.map((name, i) => `<th scope="col" class="usp-cell" data-usp-tool="${i}">${esc(name)}</th>`).join("")}</tr></thead>
        <tbody>${(usp.rows || []).map((row, idx, all) => {
          // A heading row starts each group (shown in the order docs/FEATURES.md gives).
          const groupHead = row.group && (idx === 0 || all[idx - 1].group !== row.group)
            ? `<tr class="usp-group-row"><th scope="rowgroup" colspan="2" class="usp-stick-1 usp-group-name">${esc(row.group)}</th><td colspan="${others.length}" class="usp-group-fill"></td></tr>`
            : "";
          const vals = row.values || [];
          const ours = vals[vals.length - 1] || "";
          const next = row.release === "next_release";
          return `${groupHead}
          <tr class="${next ? "usp-next" : ""}">
            <td class="usp-dim usp-stick-1">
              <details class="usp-details">
                <summary>${esc(row.dimension)}</summary>
                ${row.feature_detail ? `<p>${esc(row.feature_detail)}</p>` : ""}
                <p class="mono" style="font-size:12px;">Features: ${(row.feature_ids || []).map(esc).join(", ")}</p>
              </details>
            </td>
            <td class="usp-cell usp-ours usp-stick-2">${next
              ? `<span class="badge badge-warn" title="Next release: planned and tracked in docs/FEATURES.md, not built yet">Next: ${esc(ours)}</span>`
              : `<span class="badge badge-success">${esc(ours)}</span>`}</td>
            ${vals.slice(0, -1).map(cell).join("")}
          </tr>`;
        }).join("")}</tbody>`;
      const showSelectedTool = () => {
        table.querySelectorAll("[data-usp-tool]").forEach((el) => {
          el.classList.toggle("usp-selected-tool", el.dataset.uspTool === toolPicker.value);
        });
      };
      toolPicker.onchange = showSelectedTool;
      showSelectedTool();
      const scroller = table.parentElement;
      const markScroll = () => {
        const more = scroller.scrollWidth > scroller.clientWidth + 2;
        scroller.classList.toggle("can-scroll", more);
        scroller.classList.toggle("is-scrolled", scroller.scrollLeft > 2);
        scroller.classList.toggle("at-end", scroller.scrollLeft + scroller.clientWidth >= scroller.scrollWidth - 2);
      };
      if (!scroller.dataset.scrollBound) {
        scroller.dataset.scrollBound = "1";
        scroller.addEventListener("scroll", markScroll, { passive: true });
        window.addEventListener("resize", markScroll);
      }
      requestAnimationFrame(markScroll);
      if ($("homeComparisonNote")) {
        $("homeComparisonNote").textContent = audience === "business"
          ? "The columns of the other tools are our own assessment of their usual setup."
          : `${usp.available_count ?? 0} available today · ${usp.next_release_count ?? 0} planned for the next release. Built live from docs/FEATURES.md: a row marked "Next:" switches to available as soon as its features are finished. Other tools' columns are our own assessment of their usual setup.`;
      }
    }

    const ptAll = ps.peacethinking_comparison || { columns: [], rows: [] };
    const ptCmp = currentLang() === "de" && (ptAll.rows_de || []).length ? { ...ptAll, rows: ptAll.rows_de } : ptAll;
    if ($("homePeacethinkingTable") && ptCmp.rows && ptCmp.rows.length) {
      $("homePeacethinkingTable").innerHTML = `
        <thead><tr><th scope="col">Dimension</th><th scope="col">Claimthinking</th><th scope="col">Peacethinking</th></tr></thead>
        <tbody>${ptCmp.rows.map((r) => `<tr>
          <td><strong>${esc(r.dimension)}</strong></td>
          <td>${esc(r.claimthinking)}</td>
          <td>${esc(r.peacethinking)}</td>
        </tr>`).join("")}</tbody>`;
      if ($("homePeacethinkingNote")) {
        $("homePeacethinkingNote").textContent = "A case can be handed over as a file. Peacethinking cannot read that file yet; its import is planned.";
      }
    }

    const sync = ps.home_sync_status || { commits_since_sync: 0, threshold: 20, refresh_due: false, status_label: "Home Synced", refresh_prompt: "" };
    $("homeSyncBadge").textContent = sync.refresh_due ? "Narrative Refresh Due" : "Home Synced";
    $("homeSyncBadge").className = `badge ${sync.refresh_due ? "badge-warn" : "badge-success"}`;
    $("homeSyncCounterPill").textContent = `${sync.commits_since_sync || 0}/${sync.threshold || 20} commits`;
    $("homeSyncPromptPre").textContent = sync.refresh_prompt || "";
  }

  function populateHypothesisFilter() {
    const sel = $("focusHypSelect");
    const prev = state.focusHyp;
    sel.innerHTML = `<option value="ALL">All Hypotheses (${state.workspace.hypotheses.length})</option>`;
    state.workspace.hypotheses.forEach((h) => {
      const opt = document.createElement("option");
      opt.value = h.id;
      opt.textContent = `${h.id} · ${h.title}`;
      sel.appendChild(opt);
    });
    sel.value = prev;
  }

  /* =====================================================================
     VIEW 1: CONSTELLATION GRAPH + PROGRESSIVE DISCLOSURE INSPECTOR
     ===================================================================== */
  // ---- Evidence Map (CT-053, CT-B35, CT-B38). Every colour has exactly one meaning:
  // status colours belong to hypotheses and links only (green supported, orange contested,
  // red refuted or against, blue open, grey not tested / not reviewed yet); violet means a note
  // you wrote; everything else (documents, claims, concepts, structural links) is neutral ink.
  // Shape or line style always carries the meaning as well, for colour-blind readers.
  const GRAPH_INK = "var(--graph-ink)";
  const GRAPH_NOTE = "var(--graph-note)";
  const GRAPH_EDGE_STYLE = {
    supports: { key: "sup", color: "#059669", width: 2.2, dash: "", word: "supports" },
    contradicts: { key: "con", color: "#dc2626", width: 2.2, dash: "6 4", word: "contradicts" },
    cites: { key: "cit", color: GRAPH_INK, width: 1.2, dash: "", word: "quoted from" },
    requires: { key: "req", color: GRAPH_INK, width: 1.8, dash: "8 4", word: "depends on" },
    measures: { key: "cpt", color: GRAPH_INK, width: 1.2, dash: "6 3 1 3", word: "about a concept" },
    generalizes: { key: "cpt", color: GRAPH_INK, width: 1.2, dash: "6 3 1 3", word: "about a concept" },
    qualifies: { key: "cpt", color: GRAPH_INK, width: 1.2, dash: "6 3 1 3", word: "about a concept" },
    rebuts: { key: "con", color: "#dc2626", width: 1.6, dash: "6 4", word: "contradicts" },
    note_on: { key: "non", color: GRAPH_NOTE, width: 1.4, dash: "", word: "note on" },
    concerns: { key: "nco", color: GRAPH_NOTE, width: 1.4, dash: "3 3", word: "note concerns" },
    // A hypothesis points at a document, page or paragraph (source_refs, CT-038 / CT-B42).
    based_on: { key: "bas", color: GRAPH_INK, width: 2.2, dash: "0.1 4.6", cap: "round", word: "based on" },
  };
  const UNREVIEWED_EDGE = { key: "unr", color: "#94a3b8", width: 1.4, dash: "2 4", word: "not reviewed yet" };
  const HYP_STATUS_COLOR = { supported: "#059669", contested: "#d97706", refuted: "#dc2626", untested: "#64748b", open: "#2563eb" };
  const HYP_STATUS_WORD = { supported: "supported", contested: "contested", refuted: "refuted", open: "open", untested: "not tested yet" };
  // The same status colours as badges everywhere (cards, inspector, matrix).
  const hypStatusBadgeClass = (st) => ({ supported: "badge-success", contested: "badge-warn", refuted: "badge-danger", open: "badge-info" }[st] || "badge-muted");

  let _measureCtx = null;
  function textWidth(text, px, weight = 700) {
    if (!_measureCtx) _measureCtx = document.createElement("canvas").getContext("2d");
    _measureCtx.font = `${weight} ${px}px ${getComputedStyle(document.body).fontFamily}`;
    return _measureCtx.measureText(String(text)).width;
  }

  // Size of a node so that its inner text always fits (nothing is cut off inside a node).
  function nodeGeom(n) {
    if (n.type === "hypothesis") return { shape: "circle", r: Math.max(22, textWidth(n.id, 11) / 2 + 9), font: 11 };
    if (n.type === "claim") return { shape: "quote", w: Math.max(30, textWidth(n.id, 10) + 14), h: 20, font: 10 };
    if (n.type === "paper") {
      const tag = String((n.metadata && n.metadata.format) || "MD");
      return { shape: "doc", w: Math.max(34, Math.round(tag.length * 7 + 14)), h: 42, tag };
    }
    if (n.type === "note") return { shape: "note", w: textWidth(n.id, 10) + 14, h: 22, font: 10 };
    return { shape: "diamond", r: 15 };
  }
  const geomRadius = (g) => (g.shape === "circle" || g.shape === "diamond" ? g.r : Math.max(g.w, g.h) / 2);

  // Labels under a node: up to three lines (owner, 2026-12-06); longer text ends with "…" and is
  // shown in full on hover and in the side panel.
  function wrapLabel(text, max = 24) {
    const words = String(text || "").split(/\s+/).filter(Boolean);
    const lines = [""];
    for (const w of words) {
      const cur = lines[lines.length - 1];
      if (!cur) lines[lines.length - 1] = w;
      else if ((cur + " " + w).length <= max) lines[lines.length - 1] = cur + " " + w;
      else if (lines.length < 3) lines.push(w);
      else { lines[2] = (lines[2] + " " + w); break; }
    }
    return lines.map((l) => (l.length > max ? l.slice(0, max - 1) + "…" : l)).filter(Boolean);
  }

  function graphPosKey() {
    return `ct-graph-pos:${state.activeSpaceId || "default"}:${state.graphArrange}`;
  }
  function loadPinnedPositions() {
    state.nodePositions.clear();
    state.pinnedNodes = new Set();
    try {
      const saved = JSON.parse(localStorage.getItem(graphPosKey()) || "{}");
      Object.entries(saved).forEach(([id, p]) => {
        if (p && Number.isFinite(p.x) && Number.isFinite(p.y)) {
          state.nodePositions.set(id, { x: p.x, y: p.y });
          state.pinnedNodes.add(id);
        }
      });
    } catch (_) { /* a broken entry only loses the saved layout */ }
  }
  function savePinnedPositions() {
    const out = {};
    (state.pinnedNodes || new Set()).forEach((id) => {
      const p = state.nodePositions.get(id);
      if (p) out[id] = { x: Math.round(p.x), y: Math.round(p.y) };
    });
    try { localStorage.setItem(graphPosKey(), JSON.stringify(out)); } catch (_) { /* storage full or blocked */ }
  }

  function getFilteredGraph() {
    const ws = state.workspace;
    const g = ws.graph;
    let visibleNodes = g.nodes.filter((n) => {
      if (!state.showCandidates && n.type === "claim" && n.status === "candidate") return false;
      if (state.tlpFilter !== "ALL" && n.tlp !== state.tlpFilter) return false;
      return true;
    });
    let visibleIds = new Set(visibleNodes.map((n) => n.id));
    let visibleEdges = g.edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));

    // Notes (CT-052) become nodes next to their document; they can be hidden.
    if (state.showNotes) {
      (ws.annotations || []).forEach((a) => {
        if (!visibleIds.has(a.source)) return;
        if (state.tlpFilter !== "ALL" && a.tlp !== state.tlpFilter) return;
        visibleNodes.push({ id: a.id, type: "note", label: a.note, status: "note", tlp: a.tlp, metadata: { source: a.source, links: a.links } });
        visibleEdges.push({ source: a.id, target: a.source, type: "note_on", status: "approved" });
        (a.links || []).forEach((h) => { if (visibleIds.has(h)) visibleEdges.push({ source: a.id, target: h, type: "concerns", status: "approved" }); });
      });
      visibleIds = new Set(visibleNodes.map((n) => n.id));
    }

    // Document references (a hypothesis based on a document, page or paragraph) as one line per
    // hypothesis and document, so a hypothesis placed in a document shows up on the map at once.
    (ws.hypotheses || []).forEach((h) => {
      if (!visibleIds.has(h.id)) return;
      new Set((h.source_refs || []).map((r) => r.paper_id)).forEach((pid) => {
        if (visibleIds.has(pid)) visibleEdges.push({ source: h.id, target: pid, type: "based_on", status: "approved" });
      });
    });

    if (state.focusHyp !== "ALL") {
      const keep = new Set([state.focusHyp]);
      visibleEdges.forEach((e) => {
        if (e.target === state.focusHyp) keep.add(e.source);
        if (e.source === state.focusHyp) keep.add(e.target);
      });
      visibleEdges.forEach((e) => {
        if (keep.has(e.source)) keep.add(e.target);
      });
      visibleNodes = visibleNodes.filter((n) => keep.has(n.id));
      visibleIds = new Set(visibleNodes.map((n) => n.id));
      visibleEdges = visibleEdges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));
    }
    // Every link gets a stable key, so it can be selected like a node (CT-B38).
    const seenKeys = new Map();
    visibleEdges = visibleEdges.map((e) => {
      const base = `${e.type}|${e.source}|${e.target}`;
      const n = (seenKeys.get(base) || 0) + 1;
      seenKeys.set(base, n);
      return { ...e, key: n > 1 ? `${base}|${n}` : base };
    });
    return { nodes: visibleNodes, edges: visibleEdges };
  }

  // Rings around the centre; "hypotheses" puts hypotheses in the middle, "documents" puts
  // documents there. Only new nodes are placed; dragged nodes stay where the researcher put them.
  function computeDeterministicLayout(nodes, edges, width, height) {
    const cx = width / 2, cy = height / 2;
    const fresh = new Set();
    const placeRing = (arr, rx, ry, offsetAngle) => {
      arr.forEach((n, i) => {
        if (state.nodePositions.has(n.id)) return;
        const angle = offsetAngle + (i / Math.max(1, arr.length)) * Math.PI * 2;
        state.nodePositions.set(n.id, { x: cx + Math.cos(angle) * rx, y: cy + Math.sin(angle) * ry });
        fresh.add(n.id);
      });
    };
    const ring = (k) => [Math.min(Math.min(150, width * 0.17) * k, width / 2 - 90), Math.min(Math.min(90, height * 0.16) * k, height / 2 - 50)];
    const of = (t) => nodes.filter((n) => n.type === t);
    const docsFirst = state.graphArrange === "documents";
    const [r1x, r1y] = ring(1), [r2x, r2y] = ring(2.05), [r3x, r3y] = ring(3.0);
    placeRing(of(docsFirst ? "paper" : "hypothesis"), r1x, r1y, -Math.PI / 2);
    placeRing(of("claim"), r2x, r2y, 0.25);
    placeRing(of("concept"), r2x * 0.8, r2y * 1.15, 1.1);
    placeRing(of(docsFirst ? "hypothesis" : "paper"), r3x, r3y, 0.6);
    // A note sits just outside its document.
    of("note").forEach((n, i) => {
      if (state.nodePositions.has(n.id)) return;
      const d = state.nodePositions.get(n.metadata.source) || { x: cx, y: cy };
      const ang = Math.atan2(d.y - cy, d.x - cx) + (i % 3 - 1) * 0.5;
      state.nodePositions.set(n.id, { x: d.x + Math.cos(ang) * 70, y: d.y + Math.sin(ang) * 70 });
      fresh.add(n.id);
    });
    if (!fresh.size) return; // nothing new: keep the picture still (no drift on every click)

    // Spacing uses each node's whole box, shape plus label, so labels never sit on other nodes.
    const pinned = state.pinnedNodes || new Set();
    const boxes = new Map(nodes.map((n) => [n.id, nodeBox(n)]));
    const pos = (id) => state.nodePositions.get(id);
    for (let iter = 0; iter < 220; iter++) {
      const step = iter < 160 ? 0.5 : 0.25;
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const A = boxes.get(nodes[i].id), B = boxes.get(nodes[j].id), a = pos(nodes[i].id), b = pos(nodes[j].id);
          const dx = (b.x) - (a.x), dy = (b.y + B.cy) - (a.y + A.cy);
          const ox = A.hw + B.hw + 10 - Math.abs(dx), oy = A.hh + B.hh + 8 - Math.abs(dy);
          if (ox <= 0 || oy <= 0) continue;
          const pa = pinned.has(nodes[i].id), pb = pinned.has(nodes[j].id);
          if (pa && pb) continue;
          const share = pa || pb ? 1 : 0.5;
          if (ox < oy) {
            const m = ox * step * share * (dx >= 0 ? 1 : -1) || 1;
            if (!pa) a.x -= m; if (!pb) b.x += m;
          } else {
            const m = oy * step * share * (dy >= 0 ? 1 : -1) || 1;
            if (!pa) a.y -= m; if (!pb) b.y += m;
          }
        }
      }
      if (iter < 160) edges.forEach((e) => {
        const a = pos(e.source), b = pos(e.target);
        if (!a || !b) return;
        const dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy) || 1;
        const pull = ((dist - (e.type === "note_on" ? 110 : 170)) / dist) * 0.02;
        if (!pinned.has(e.source)) { a.x += dx * pull; a.y += dy * pull; }
        if (!pinned.has(e.target)) { b.x -= dx * pull; b.y -= dy * pull; }
      });
      nodes.forEach((n) => {
        if (pinned.has(n.id)) return;
        const p = pos(n.id), bx = boxes.get(n.id);
        p.x = Math.max(bx.hw + 6, Math.min(width - bx.hw - 6, p.x));
        p.y = Math.max(bx.hh - bx.cy + 6, Math.min(height - bx.hh - bx.cy - 6, p.y));
      });
    }
  }

  // The space a node takes on the map: its shape and the label lines under it.
  function nodeLabelLines(n) {
    return wrapLabel(n.type === "paper" ? `${n.id} (${n.year || "–"})` : n.label, n.type === "note" ? 20 : 24);
  }
  function nodeBox(n) {
    const g = nodeGeom(n);
    const sh = g.shape === "circle" || g.shape === "diamond" ? g.r : g.h / 2;
    const sw = g.shape === "circle" || g.shape === "diamond" ? g.r : g.w / 2;
    const lines = nodeLabelLines(n);
    const lw = Math.max(0, ...lines.map((l) => textWidth(l, 11, 400))) / 2;
    const top = sh + 2, bottom = sh + 6 + lines.length * 13;
    return { hw: Math.max(sw, lw) + 2, hh: (top + bottom) / 2, cy: (bottom - top) / 2 };
  }

  function nodeFill(n) {
    if (n.type === "hypothesis") return HYP_STATUS_COLOR[n.status] || HYP_STATUS_COLOR.open;
    return ""; // claims, notes and concepts are drawn by CSS classes (neutral ink, violet note)
  }
  // A claim whose quote was not found on its page: red outline (red = against / failed check).
  const claimUnverified = (n) => n.type === "claim" && n.metadata && n.metadata.verified === false && n.status === "approved";

  // Small status sign on a hypothesis, so the status never depends on colour alone.
  function statusMarkSvg(n, g) {
    const at = `translate(${(g.r * 0.72).toFixed(1)},${(-g.r * 0.72).toFixed(1)})`;
    const bg = `<circle class="gn-mark-bg" r="7" stroke="${HYP_STATUS_COLOR[n.status] || HYP_STATUS_COLOR.open}" />`;
    const ink = `stroke="${HYP_STATUS_COLOR[n.status] || HYP_STATUS_COLOR.open}" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"`;
    if (n.status === "supported") return `<g transform="${at}" class="gn-mark">${bg}<path d="M-3.2,0.2 L-1,2.6 L3.4,-2.4" ${ink} /></g>`;
    if (n.status === "contested") return `<g transform="${at}" class="gn-mark">${bg}<path d="M-3.4,-1.6 h6.8 M-3.4,1.6 h6.8" ${ink} /></g>`;
    if (n.status === "open") return `<g transform="${at}" class="gn-mark">${bg}<path d="M-2.2,-1.8 a2.3,2.3 0 1 1 2.6,2.2 v1" ${ink} /><circle cy="3.6" r="0.9" fill="${HYP_STATUS_COLOR.open}" /></g>`;
    return ""; // refuted has its slash, not tested its dashed ring
  }

  function nodeShapeSvg(n, g, fill) {
    if (g.shape === "doc") return docIconSvg(g.tag);
    if (g.shape === "note") return noteIconSvg(g.w, g.h);
    if (g.shape === "quote") return quoteIconSvg(g.w, g.h, n.status === "candidate" ? "is-candidate" : claimUnverified(n) ? "is-unverified" : "");
    if (g.shape === "diamond") return `<polygon class="gn-shape gn-concept" points="0,${-g.r} ${g.r},0 0,${g.r} ${-g.r},0" />`;
    return `<circle class="gn-shape" r="${g.r.toFixed(1)}" fill="${fill}" />`;
  }

  function haloSvg(g) {
    const pad = 7;
    if (g.shape === "circle" || g.shape === "diamond") return `<circle class="gn-halo" r="${(g.r + pad).toFixed(1)}" />`;
    return `<rect class="gn-halo" x="${-g.w / 2 - pad}" y="${-g.h / 2 - pad}" width="${g.w + 2 * pad}" height="${g.h + 2 * pad}" rx="10" />`;
  }

  // Legend (CT-053, CT-B35): generated from what is on the map right now, so it never lists
  // things you cannot see. One short row; line styles and marks fold out under "Lines and marks".
  function renderGraphLegend(nodes = [], edges = []) {
    const box = $("graphLegend");
    if (!box) return;
    box.classList.toggle("hidden", !state.showLegend);
    if (!state.showLegend) return;
    const has = (t) => nodes.some((n) => n.type === t);
    const statuses = ["supported", "contested", "refuted", "open", "untested"].filter((st) => nodes.some((n) => n.type === "hypothesis" && n.status === st));
    const svgBox = (w, h, inner) => `<svg width="${w}" height="${h}" viewBox="${-w / 2} ${-h / 2} ${w} ${h}" aria-hidden="true">${inner}</svg>`;
    const hypDot = (st) => {
      let inner = `<circle r="7" fill="${HYP_STATUS_COLOR[st]}" />`;
      if (st === "refuted") inner += `<line x1="-4.5" y1="4.5" x2="4.5" y2="-4.5" stroke="#fff" stroke-width="2" />`;
      if (st === "untested") inner = `<circle r="6" fill="${HYP_STATUS_COLOR.untested}" /><circle class="gn-untested" r="9" />`;
      return svgBox(26, 26, `<g transform="translate(-2,2) scale(0.8)">${inner}${statusMarkSvg({ status: st }, { r: 7 })}</g>`);
    };
    const line = (st) => `<svg width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><line x1="1" y1="5" x2="27" y2="5" style="stroke:${st.color}" stroke-width="${Math.max(2, st.width)}" ${st.dash ? `stroke-dasharray="${st.dash}"` : ""} ${st.cap ? `stroke-linecap="${st.cap}"` : ""} /></svg>`;
    const shapes = [
      has("paper") ? `<span class="leg-item" title="The small tag on each document in the map names its file type: PDF, DOCX, MD, TXT, IMG …">${svgBox(22, 26, `<g transform="scale(0.55)">${docIconSvg("")}</g>`)}<span><span class="term" data-term="document">Document</span> <span class="muted">(tag = file type)</span></span></span>` : "",
      has("hypothesis") ? `<span class="leg-item">${svgBox(18, 18, `<circle r="7" fill="none" style="stroke:var(--graph-ink)" stroke-width="1.6" />`)}<span class="term" data-term="hypothesis">Hypothesis</span></span>` : "",
      has("claim") ? `<span class="leg-item">${svgBox(26, 20, `<g transform="scale(0.7)">${quoteIconSvg(30, 18)}</g>`)}<span><span class="term" data-term="claim">Claim</span>: a quote</span></span>` : "",
      has("note") ? `<span class="leg-item">${svgBox(24, 18, `<g transform="scale(0.8)">${noteIconSvg(24, 16)}</g>`)}<span class="term" data-term="annotation">Note</span></span>` : "",
      has("concept") ? `<span class="leg-item">${svgBox(16, 16, `<polygon class="gn-concept" points="0,-7 7,0 0,7 -7,0" />`)}Concept</span>` : "",
    ].join("");
    const statusItems = statuses.map((st) => `<span class="leg-item">${hypDot(st)}${HYP_STATUS_WORD[st]}</span>`).join("");

    const seen = new Map();
    edges.forEach((e) => {
      const st = e.status === "candidate" ? UNREVIEWED_EDGE : GRAPH_EDGE_STYLE[e.type] || GRAPH_EDGE_STYLE.requires;
      if (!seen.has(st.word)) seen.set(st.word, st);
    });
    const marks = [
      nodes.some(claimUnverified) ? `<span class="leg-item">${svgBox(26, 20, `<g transform="scale(0.7)">${quoteIconSvg(30, 18, "is-unverified")}</g>`)}red outline: quote not found on its page</span>` : "",
      nodes.some((n) => n.tlp === "TLP:RED") ? `<span class="leg-item">${svgBox(20, 20, `<circle r="5" fill="${HYP_STATUS_COLOR.untested}" /><circle class="gn-private" r="8.5" />`)}red dotted ring: <span class="term" data-term="tlp">private</span></span>` : "",
      `<span class="leg-item">${svgBox(22, 22, `<circle class="gn-legend-halo" r="9" /><circle r="5" fill="${HYP_STATUS_COLOR.open}" />`)}blue halo: what you selected</span>`,
    ].join("");
    box.innerHTML = `
      <div class="legend-row">${shapes}${statusItems ? `<span class="legend-sep" aria-hidden="true"></span>${statusItems}` : ""}</div>
      <details class="learn-more legend-more"${state.legendMoreOpen ? " open" : ""}>
        <summary>Lines and marks</summary>
        <p class="muted legend-hint">Click a <span class="term" data-term="relation">line</span> to see what justifies it; click it again to open that page.</p>
        <div class="legend-row">${[...seen.values()].map((st) => `<span class="leg-item">${line(st)}${st.word}</span>`).join("")}</div>
        <div class="legend-row">${marks}</div>
      </details>`;
    box.querySelector(".legend-more").addEventListener("toggle", (ev) => { state.legendMoreOpen = ev.target.open; });
  }

  // Follow one hop at a time without moving any of the user's pinned nodes.
  function renderLinkedItems(nodes, edges, sel) {
    const panel = $("linkedItems");
    if (!sel) state.graphTrail = [];
    const active = state.graphTrail.length > 0;
    panel.classList.toggle("hidden", !active);
    $("constellationSvg").classList.toggle("hidden", active);
    $("graphLegend").classList.toggle("hidden", active || !state.showLegend);
    if (!active) { panel.replaceChildren(); return; }
    const byId = new Map(nodes.map(n => [n.id, n]));
    state.graphTrail = state.graphTrail.filter(id => byId.has(id));
    const links = edges.filter(e => e.source === sel || e.target === sel);
    const kind = { paper: "Document", hypothesis: "Hypothesis", claim: "Quote", note: "Note", concept: "Concept" };
    const node = byId.get(sel);
    const title = n => esc(n.metadata?.title || n.label || n.id);
    const previous = state.graphTrail.at(-2);
    panel.innerHTML = `<div class="link-focus">
        <button class="btn btn-secondary" data-follow-open aria-pressed="true">
          <span>${kind[node.type]} · ${esc(sel)}</span><strong>${title(node)}</strong>
          <span>Open source</span>
        </button>
        ${previous ? `<button class="btn btn-ghost" data-follow-back>Back to ${esc(previous)}</button>` : ""}
      </div>
      <div class="link-branches">${links.map(e => {
        const other = byId.get(e.source === sel ? e.target : e.source);
        const style = edgeStyle(e);
        const label = `${e.source} ${style.word} ${e.target}`;
        return `<button class="btn btn-secondary" data-follow="${esc(other.id)}" data-kind="${style.key}">
          <span>${esc(label)}</span><strong>${title(other)}</strong></button>`;
      }).join("") || "<p>No direct links are visible.</p>"}</div>
      <div class="muted link-key">Choose a linked item to follow it. Green lines support the idea. Dashed red lines count against it. Grey lines show other links.</div>`;
    panel.onclick = event => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.hasAttribute("data-follow-open")) {
        if (node.type === "concept") openModal(node.label, esc(state.workspace.concepts.find(c => c.id === sel)?.body || ""));
        else runBusy(button, "Opening…", () => openNodeSource(sel));
        return;
      }
      if (button.hasAttribute("data-follow-back")) state.graphTrail.pop();
      selectNode(button.dataset.follow || previous);
      panel.querySelector("[data-follow-open]")?.focus({ preventScroll: true });
    };
  }

  function renderConstellationGraph() {
    const svg = $("constellationSvg");
    if (!state.graphTrail.length || !state.selectedNodeId) svg.classList.remove("hidden");
    const container = $("graphContainer");
    const full = container.classList.contains("is-expanded") || document.fullscreenElement === container;
    const rect = svg.getBoundingClientRect();
    const width = Math.max(680, rect.width || 880), height = full ? Math.max(520, rect.height || 700) : 600;
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    if (!state.pinnedNodes) loadPinnedPositions();

    const { nodes, edges } = getFilteredGraph();
    computeDeterministicLayout(nodes, edges, width, height);
    const geoms = new Map(nodes.map((n) => [n.id, nodeGeom(n)]));
    if (full && nodes.length) {
      // Full screen: zoom so that all nodes and labels fill the window.
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      nodes.forEach((n) => {
        const p = state.nodePositions.get(n.id), b = nodeBox(n);
        x0 = Math.min(x0, p.x - b.hw); x1 = Math.max(x1, p.x + b.hw);
        y0 = Math.min(y0, p.y + b.cy - b.hh); y1 = Math.max(y1, p.y + b.cy + b.hh);
      });
      const pad = 30;
      svg.setAttribute("viewBox", `${(x0 - pad).toFixed(0)} ${(y0 - pad).toFixed(0)} ${(x1 - x0 + 2 * pad).toFixed(0)} ${(y1 - y0 + 2 * pad).toFixed(0)}`);
    }

    // Selection: the chosen node (or link) and what it touches stay bright, the rest steps back.
    const selEdge = state.selectedEdgeKey ? edges.find((e) => e.key === state.selectedEdgeKey) || null : null;
    const sel = !selEdge && nodes.some((n) => n.id === state.selectedNodeId) ? state.selectedNodeId : null;
    const near = new Set(sel ? [sel] : selEdge ? [selEdge.source, selEdge.target] : []);
    if (sel) edges.forEach((e) => { if (e.source === sel) near.add(e.target); if (e.target === sel) near.add(e.source); });
    svg.classList.toggle("has-selection", Boolean(sel || selEdge));

    const markerStyles = new Map([...Object.values(GRAPH_EDGE_STYLE), UNREVIEWED_EDGE].map((st) => [st.key, st.color]));
    let markup = `<defs>${[...markerStyles].map(([k, c]) => `<marker id="ge-arrow-${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" style="fill:${c}" /></marker>`).join("")}</defs>`;

    // Links (CT-B38): a wide invisible hit line under each visible line, so a link can be
    // clicked without precision. Links of the selected node, and the selected link, get their
    // hit line in a layer above the nodes: they become keyboard reachable (Tab after the node).
    let topHits = "";
    edges.forEach((e) => {
      const a = state.nodePositions.get(e.source), b = state.nodePositions.get(e.target);
      if (!a || !b) return;
      const st = edgeStyle(e);
      const dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy) || 1;
      const ra = geomRadius(geoms.get(e.source) || { shape: "circle", r: 12 }), rb = geomRadius(geoms.get(e.target) || { shape: "circle", r: 12 }) + 5;
      const sx = a.x + (dx / dist) * ra, sy = a.y + (dy / dist) * ra, tx = b.x - (dx / dist) * rb, ty = b.y - (dy / dist) * rb;
      const isSelEdge = selEdge && e.key === selEdge.key;
      const isNear = isSelEdge || (sel && (e.source === sel || e.target === sel));
      const coords = `x1="${sx.toFixed(1)}" y1="${sy.toFixed(1)}" x2="${tx.toFixed(1)}" y2="${ty.toFixed(1)}"`;
      const words = edgeHoverText(e);
      const hit = (top) => `<line class="ge-hit${top ? " ge-hit-top" : ""}" data-edge-key="${esc(e.key)}" ${coords}${top ? ` tabindex="0" role="button" aria-pressed="${Boolean(isSelEdge)}" aria-label="${esc(`Link: ${words}`)}"` : ""}><title>${esc(words)}</title></line>`;
      markup += `<g class="graph-edge${isNear ? " is-near" : ""}${isSelEdge ? " is-selected" : ""}" data-edge-key="${esc(e.key)}">`;
      if (isSelEdge) markup += `<line class="ge-halo" ${coords} />`;
      markup += `<line class="ge${isNear ? " is-near" : ""}" ${coords} style="stroke:${st.color}" stroke-width="${(st.width + (isNear ? 1.2 : 0)).toFixed(1)}" ${st.dash ? `stroke-dasharray="${st.dash}"` : ""} ${st.cap ? `stroke-linecap="${st.cap}"` : ""} marker-end="url(#ge-arrow-${st.key})" />`;
      if (isNear) topHits += hit(true);
      else markup += hit(false);
      markup += `</g>`;
    });

    nodes.forEach((n) => {
      const p = state.nodePositions.get(n.id), g = geoms.get(n.id), fill = nodeFill(n);
      const kindWord = { hypothesis: "Hypothesis", claim: "Claim", paper: `Document, ${g.tag || ""}`, concept: "Concept", note: "Note" }[n.type] || n.type;
      const noteCount = n.type === "paper" ? notesFor(n.id).length : 0;
      const cls = `graph-node gn-${n.type}${n.id === sel ? " is-selected" : ""}${near.has(n.id) ? " is-near" : ""}`;
      const fullLabel = n.type === "paper" ? `${n.id} (${n.year || "–"})` : n.type === "note" ? n.label : n.label;
      markup += `<g class="${cls}" data-node-id="${esc(n.id)}" tabindex="0" role="button" aria-pressed="${n.id === sel}" aria-label="${esc(`${kindWord}: ${n.id}, ${fullLabel}${noteCount ? `, ${noteCount} notes` : ""}`)}" transform="translate(${p.x.toFixed(1)}, ${p.y.toFixed(1)})">`;
      markup += `<title>${esc(`${kindWord} ${n.id}: ${fullLabel}`)}</title>`;
      markup += haloSvg(g);
      markup += nodeShapeSvg(n, g, fill);
      if (n.type === "hypothesis" && n.status === "untested") markup += `<circle class="gn-untested" r="${(g.r + 4).toFixed(1)}" />`;
      if (n.type === "hypothesis") markup += statusMarkSvg(n, g);
      if (n.type === "hypothesis" && n.status === "refuted") markup += `<line x1="${(-g.r * 0.62).toFixed(1)}" y1="${(g.r * 0.62).toFixed(1)}" x2="${(g.r * 0.62).toFixed(1)}" y2="${(-g.r * 0.62).toFixed(1)}" stroke="#ffffff" stroke-width="2" stroke-opacity="0.85" />`;
      if (n.tlp === "TLP:RED") {
        markup += g.shape === "circle" || g.shape === "diamond"
          ? `<circle class="gn-private" r="${(g.r + (n.type === "hypothesis" && n.status === "untested" ? 9 : 5)).toFixed(1)}" />`
          : `<rect class="gn-private" x="${-g.w / 2 - 5}" y="${-g.h / 2 - 5}" width="${g.w + 10}" height="${g.h + 10}" rx="8" />`;
      }
      if (g.shape === "circle") {
        markup += `<text class="gn-id" y="${(g.font * 0.36).toFixed(1)}" font-size="${g.font}" fill="#ffffff" text-anchor="middle">${esc(n.id)}</text>`;
      } else if (g.shape === "note" || g.shape === "quote") {
        markup += `<text class="gn-id ${g.shape === "note" ? "gn-note-id" : "gn-quote-id"}" y="${(g.font * 0.36).toFixed(1)}" font-size="${g.font}" text-anchor="middle">${esc(n.id)}</text>`;
      }
      if (noteCount && !state.showNotes) markup += `<g transform="translate(${(g.w / 2).toFixed(1)},${(-g.h / 2).toFixed(1)})"><circle r="9" class="gn-note-count" /><text y="3.5" font-size="10" font-weight="700" class="gn-note-id" text-anchor="middle">${noteCount > 9 ? "9+" : noteCount}</text></g>`;
      const lines = nodeLabelLines(n);
      const top = (g.shape === "circle" || g.shape === "diamond" ? g.r : g.h / 2) + 14;
      lines.forEach((ln, i) => {
        markup += `<text class="gn-label" y="${(top + i * 13).toFixed(1)}" text-anchor="middle">${esc(ln)}</text>`;
      });
      markup += `</g>`;
      // The selected node's links follow it directly, so Tab moves from the node to its links.
      if (n.id === sel && topHits) { markup += `<g class="ge-hit-layer">${topHits}</g>`; topHits = ""; }
    });
    if (topHits) markup += `<g class="ge-hit-layer">${topHits}</g>`;

    svg.innerHTML = markup;
    state.graphEdges = edges;
    renderGraphLegend(nodes, edges);
    renderLinkedItems(nodes, edges, sel);
    renderGraphScope(sel, near, selEdge);
  }

  /* ---------------- Links as things of their own (CT-B38, first part) ----------------
     A link can be selected like a node. Its card is read-only and built only from data that
     exists: the claim that carries a quote link, the hypothesis references with the text read
     from the archived page, the note, or the hypothesis file for depends-on / conflicts-with. */
  const edgeStyle = (e) => (e.status === "candidate" ? UNREVIEWED_EDGE : GRAPH_EDGE_STYLE[e.type] || GRAPH_EDGE_STYLE.requires);
  const TLP_RANK = { "TLP:CLEAR": 0, "TLP:GREEN": 1, "TLP:AMBER": 2, "TLP:RED": 3 };
  // A link is as private as the most private thing it joins or rests on.
  const TLP_WORDS = { "TLP:CLEAR": "published, may be shared", "TLP:GREEN": "for collaborators", "TLP:AMBER": "for your lab only", "TLP:RED": "private, leaves only if you allow it" };

  // Everything the card needs about one link, gathered in one place.
  const _wsIndex = new WeakMap();
  function wsIndex(ws) {
    // One lookup table per workspace load, so a big map does not search lists for every link.
    if (!_wsIndex.has(ws)) {
      const by = (list) => new Map((list || []).map((x) => [x.id, x]));
      _wsIndex.set(ws, { nodes: by(ws.graph && ws.graph.nodes), claims: by(ws.claims), notes: by(ws.annotations), hyps: by(ws.hypotheses) });
    }
    return _wsIndex.get(ws);
  }
  function edgeFacts(e) {
    const ix = wsIndex(state.workspace || {});
    const nodeOf = (id) => ix.nodes.get(id) || ix.notes.get(id) || { id };
    const claim = ix.claims.get(e.source);
    const note = ix.notes.get(e.source);
    const hyp = ix.hyps.get(e.source);
    const facts = { from: nodeOf(e.source), to: nodeOf(e.target), claim: null, note: null, refs: [], hyp: null, field: "" };
    if (claim && ["supports", "contradicts", "cites", "requires", "measures", "rebuts"].includes(e.type)) facts.claim = claim;
    else if (note && (e.type === "note_on" || e.type === "concerns")) facts.note = note;
    else if (hyp && e.type === "based_on") { facts.hyp = hyp; facts.refs = (hyp.source_refs || []).filter((r) => r.paper_id === e.target); }
    else if (hyp && (e.type === "requires" || e.type === "contradicts")) { facts.hyp = hyp; facts.field = e.type === "requires" ? "Depends on" : "Conflicts with"; }
    const tlps = [facts.from.tlp, facts.to.tlp, facts.claim && facts.claim.tlp, facts.note && facts.note.tlp].filter(Boolean);
    facts.tlp = tlps.sort((x, y) => (TLP_RANK[y] || 0) - (TLP_RANK[x] || 0))[0] || "TLP:CLEAR";
    return facts;
  }

  function edgeHoverText(e) {
    const f = edgeFacts(e);
    const base = `${e.source} ${edgeStyle(e).word} ${e.target}`;
    if (f.claim) return `${base} · ${f.claim.source}, page ${f.claim.page || 1}`;
    if (f.refs.length) return `${base} · ${f.refs.map(refLocatorText).join("; ")}`;
    if (f.note && f.note.page) return `${base} · page ${f.note.page}`;
    return base;
  }

  // Plain words for what a link type means.
  const EDGE_MEANING = {
    supports: "The quote speaks for the hypothesis.",
    contradicts: "One speaks against the other.",
    rebuts: "One speaks against the other.",
    cites: "The quote was copied word for word from this document.",
    requires: "The first only holds if the second holds.",
    measures: "The quote is about this concept.",
    generalizes: "The concept groups this item.",
    qualifies: "The concept limits this item.",
    note_on: "A note you wrote on this document.",
    concerns: "The note is about this hypothesis.",
    based_on: "The hypothesis points at places in this document.",
  };

  function relationCardHtml(e) {
    const f = edgeFacts(e);
    const st = edgeStyle(e);
    const ws = state.workspace || {};
    const paperTitle = (id) => { const p = (ws.papers || []).find((x) => x.id === id); return p ? p.title : id; };
    const typeCls = e.status === "candidate" ? "badge-muted" : e.type === "supports" ? "badge-success" : e.type === "contradicts" || e.type === "rebuts" ? "badge-danger" : "badge-muted";
    const end = (n) => `<button type="button" class="link-btn" data-select-node="${esc(n.id)}">${esc(n.id)}</button> <span class="muted">${esc(n.type === "paper" ? paperTitle(n.id) : n.label || n.note || n.title || "")}</span>`;

    let basis, opener = "", reviewed, recorded;
    if (f.claim) {
      const c = f.claim;
      basis = `<div class="quote-box ${c.verified ? "" : "quote-bad"}">${esc(c.quote || "")}</div>
        <div class="muted">${esc(paperTitle(c.source))}, page ${esc(c.page || 1)} · ${c.verified ? "quote found word for word on this page" : "quote not found on this page"}</div>`;
      opener = `<button type="button" class="btn btn-primary btn-sm" data-edge-open>Open the page →</button>`;
      reviewed = c.status === "approved" ? "Yes, a researcher accepted this quote." : c.status === "rejected" ? "Rejected by a researcher." : "Not yet: the quote was found by the AI and nobody has reviewed it.";
      recorded = `the claim <button type="button" class="link-btn" data-select-node="${esc(c.id)}">${esc(c.id)}</button>`;
    } else if (f.refs.length) {
      basis = f.refs.map((r) => `<div class="hc-ref">
          <span class="badge badge-info">${esc(refLocatorText(r))}</span>
          <div class="hc-ref-body">${r.note ? `${esc(r.note)}` : ""}
            ${r.excerpt ? `<div class="hc-excerpt">${esc(r.excerpt)}<span class="muted"> (text from the archived page)</span></div>` : ""}
            ${!r.found ? `<div class="muted">This document is not in the project (anymore).</div>` : r.locator_valid === false ? `<div class="muted">This page or paragraph does not exist in the archived text.</div>` : ""}
          </div>
        </div>`).join("");
      opener = `<button type="button" class="btn btn-primary btn-sm" data-edge-open>Open the page →</button>`;
      reviewed = "Yes: a person placed this reference.";
      recorded = `the hypothesis <button type="button" class="link-btn" data-hyp-card="${esc(f.hyp.id)}">${esc(f.hyp.id)}</button> (its document references)`;
    } else if (f.note) {
      const a = f.note;
      basis = `<p style="margin:0;">${esc(a.note)}</p>${a.exact ? `<div class="quote-box">${esc(a.exact)}</div>` : ""}`;
      opener = `<button type="button" class="btn btn-primary btn-sm" data-edge-open>Show it in the document →</button>`;
      reviewed = `Written by ${esc(a.researcher || a.created_by || "unknown")}${a.created_at ? `, ${esc(String(a.created_at).slice(0, 10))}` : ""}. A note is not evidence.`;
      recorded = `the note <button type="button" class="link-btn" data-select-node="${esc(a.id)}">${esc(a.id)}</button>`;
    } else {
      basis = `<p class="muted" style="margin:0;">No quoted basis recorded yet. Nothing on a page shows this link.</p>`;
      reviewed = f.hyp ? `Written by ${esc(f.hyp.author || "unknown")} in the hypothesis.` : "Written in the concept file.";
      recorded = f.hyp ? `the hypothesis <button type="button" class="link-btn" data-hyp-card="${esc(f.hyp.id)}">${esc(f.hyp.id)}</button> (field “${esc(f.field)}”)` : `the concept ${esc(e.source)}`;
    }
    const others = (state.graphEdges || []).filter((x) => x.key !== e.key && ((x.source === e.source && x.target === e.target) || (x.source === e.target && x.target === e.source)));
    return `
      <div class="relation-card" data-relation-key="${esc(e.key)}">
        <span class="badge ${typeCls}"><span class="term" data-term="relation">Link</span>: ${esc(st.word)}</span>
        <h3 style="margin:8px 0 4px;">${esc(e.source)} ${esc(st.word)} ${esc(e.target)}</h3>
        <p class="muted" style="margin:0 0 8px;">${esc(EDGE_MEANING[e.type] || "")}</p>
        <dl class="fact-list">
          <dt>From</dt><dd>${end(f.from)}</dd>
          <dt>To</dt><dd>${end(f.to)}</dd>
          <dt>Reviewed</dt><dd>${reviewed}</dd>
          <dt>Recorded in</dt><dd>${recorded}</dd>
          <dt><span class="term" data-term="tlp">Privacy</span></dt><dd>${esc(f.tlp)} · ${esc(TLP_WORDS[f.tlp] || "")}</dd>
        </dl>
        <div class="section-label">Basis</div>
        ${basis}
        ${others.length ? `<div class="section-label">Other links between these two</div><div>${others.map((x) => `<button type="button" class="chip-link" data-select-edge="${esc(x.key)}">${esc(edgeStyle(x).word)}</button>`).join(" ")}</div>` : ""}
        ${opener ? `<div style="margin-top:12px;">${opener}</div><p class="muted" style="margin:6px 0 0;">Or click the link again.</p>` : ""}
      </div>`;
  }

  function selectEdge(key, { refocus = false } = {}) {
    const e = (state.graphEdges || []).find((x) => x.key === key);
    if (!e) return;
    state.selectedEdgeKey = key;
    state.selectedNodeId = null;
    renderConstellationGraph();
    $("inspectorEmpty").classList.add("hidden");
    const box = $("inspectorContent");
    box.classList.remove("hidden");
    box.innerHTML = relationCardHtml(e);
    box.querySelectorAll("[data-select-node]").forEach((el) => el.addEventListener("click", () => selectNode(el.dataset.selectNode)));
    box.querySelectorAll("[data-select-edge]").forEach((el) => el.addEventListener("click", () => selectEdge(el.dataset.selectEdge)));
    const open = box.querySelector("[data-edge-open]");
    if (open) open.addEventListener("click", () => openEdgeSource(key));
    if (refocus) {
      const again = [...$("constellationSvg").querySelectorAll(".ge-hit-top")].find((x) => x.dataset.edgeKey === key);
      if (again) again.focus();
    }
  }

  // Second click on a selected link: open the page that justifies it.
  function openEdgeSource(key) {
    const e = (state.graphEdges || []).find((x) => x.key === key);
    if (!e) return;
    const f = edgeFacts(e);
    if (f.claim) { openDocumentReaderModal(f.claim.source, Number(f.claim.page || 1), f.claim.quote || ""); return; }
    if (f.refs.length) { openDocumentReaderModal(e.target, Number(f.refs[0].page || 1), "", { focusHypothesis: e.source }); return; }
    if (f.note) { openDocumentReaderModal(f.note.source, f.note.page || 1, "", { openNote: f.note.id }); return; }
    showToast(`No page justifies “${e.source} ${edgeStyle(e).word} ${e.target}” yet: it was written without a quote.`, "info");
  }

  // One line above the map that says why some things are faded or missing, with one click back
  // to the full, unhighlighted map (CT-B35). Filters (what is shown) and selection (what is
  // highlighted) are worded differently so the two are never confused.
  function renderGraphScope(sel, near, selEdge = null) {
    const box = $("graphScopeLine");
    if (!box) return;
    const parts = [];
    if (state.focusHyp !== "ALL") parts.push(`<span><strong>Filter:</strong> only ${esc(state.focusHyp)} and the evidence around it are shown.</span>`);
    if (state.tlpFilter !== "ALL") parts.push(`<span><strong>Filter:</strong> only ${esc(state.tlpFilter)} items are shown.</span>`);
    if (sel && state.graphTrail.length) {
      parts.push(`<span><strong>${esc(sel)}</strong> · ${near.size-1} directly linked</span>`);
    } else if (sel) parts.push(`<span><strong>Highlight:</strong> ${esc(sel)} and the ${near.size - 1} ${near.size - 1 === 1 ? "item" : "items"} directly linked to it; the rest is faded.</span>`);
    if (selEdge) parts.push(`<span><strong>Highlight:</strong> the link “${esc(selEdge.source)} ${esc(edgeStyle(selEdge).word)} ${esc(selEdge.target)}” and its two ends; the rest is faded.</span>`);
    box.classList.toggle("hidden", !parts.length);
    if (!parts.length) { box.innerHTML = ""; return; }
    const follow = sel && !state.graphTrail.length && near.size > 1
      ? '<button class="btn btn-secondary" data-follow-start>Follow links</button>' : "";
    box.innerHTML = `${parts.join(" ")}${follow}<button type="button" class="btn btn-secondary btn-sm" id="graphShowAllBtn">Show whole map</button>`;
    box.querySelector("[data-follow-start]")?.addEventListener("click", () => {
      state.graphTrail = [sel];
      renderConstellationGraph();
      $("linkedItems").querySelector("[data-follow-open]").focus({ preventScroll: true });
    });
    box.querySelector("#graphShowAllBtn").addEventListener("click", showWholeGraph); // created here, so not via $() (that is for ids in index.html)
  }

  function clearGraphSelection() {
    if (!state.selectedNodeId && !state.selectedEdgeKey) return false;
    state.selectedNodeId = null;
    state.selectedEdgeKey = null;
    $("inspectorContent").classList.add("hidden");
    $("inspectorContent").innerHTML = "";
    $("inspectorEmpty").classList.remove("hidden");
    renderConstellationGraph();
    return true;
  }

  function showWholeGraph() {
    state.focusHyp = "ALL";
    state.tlpFilter = "ALL";
    if ($("focusHypSelect")) $("focusHypSelect").value = "ALL";
    if ($("tlpFilterSelect")) $("tlpFilterSelect").value = "ALL";
    if (!clearGraphSelection()) renderConstellationGraph();
    if (state.submode === "timeline") renderTimeline();
  }

  // Click selects, drag moves (and remembers the place), Enter or Space selects from the keyboard.
  function bindGraphInteractions() {
    const svg = $("constellationSvg");
    let drag = null;
    const toSvg = (ev) => {
      const pt = svg.createSVGPoint();
      pt.x = ev.clientX; pt.y = ev.clientY;
      const m = svg.getScreenCTM();
      return m ? pt.matrixTransform(m.inverse()) : { x: ev.clientX, y: ev.clientY };
    };
    let emptyDown = null, edgeDown = null;
    svg.addEventListener("pointerdown", (ev) => {
      const g = ev.target.closest(".graph-node");
      const link = !g && ev.target.closest("[data-edge-key]");
      if (link && ev.button === 0) { edgeDown = { key: link.dataset.edgeKey, x: ev.clientX, y: ev.clientY }; return; }
      if (!g && ev.button === 0) { emptyDown = { x: ev.clientX, y: ev.clientY }; return; }
      if (!g || ev.button !== 0) return;
      const p = toSvg(ev), pos = state.nodePositions.get(g.dataset.nodeId);
      if (!pos) return;
      drag = { id: g.dataset.nodeId, dx: pos.x - p.x, dy: pos.y - p.y, sx: ev.clientX, sy: ev.clientY, moved: false };
      try { svg.setPointerCapture(ev.pointerId); } catch (_) { /* synthetic pointer */ }
    });
    let frame = 0;
    svg.addEventListener("pointermove", (ev) => {
      if (!drag) return;
      if (!drag.moved && Math.hypot(ev.clientX - drag.sx, ev.clientY - drag.sy) < 5) return;
      drag.moved = true;
      const p = toSvg(ev);
      state.nodePositions.set(drag.id, { x: p.x + drag.dx, y: p.y + drag.dy });
      state.pinnedNodes.add(drag.id);
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; renderConstellationGraph(); });
    });
    const end = (ev) => {
      if (edgeDown) {
        const d = edgeDown;
        edgeDown = null;
        if (!ev || Math.hypot(ev.clientX - d.x, ev.clientY - d.y) >= 5) return;
        if (d.key === state.selectedEdgeKey) openEdgeSource(d.key);
        else selectEdge(d.key);
        return;
      }
      if (emptyDown) {
        const still = ev && Math.hypot(ev.clientX - emptyDown.x, ev.clientY - emptyDown.y) < 5;
        emptyDown = null;
        if (still) clearGraphSelection();
        return;
      }
      if (!drag) return;
      const d = drag;
      drag = null;
      if (d.moved) savePinnedPositions();
      else if (d.id === state.selectedNodeId) openNodeSource(d.id);
      else selectNode(d.id);
    };
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", () => { drag = null; emptyDown = null; edgeDown = null; });
    svg.addEventListener("keydown", (ev) => {
      const link = ev.target.closest && ev.target.closest(".ge-hit-top");
      if (link && (ev.key === "Enter" || ev.key === " ")) {
        ev.preventDefault();
        if (link.dataset.edgeKey === state.selectedEdgeKey) openEdgeSource(link.dataset.edgeKey);
        else selectEdge(link.dataset.edgeKey, { refocus: true });
        return;
      }
      const g = ev.target.closest && ev.target.closest(".graph-node");
      if (!g || (ev.key !== "Enter" && ev.key !== " ")) return;
      ev.preventDefault();
      const id = g.dataset.nodeId;
      if (id === state.selectedNodeId) { openNodeSource(id); return; }
      selectNode(id);
      const again = [...svg.querySelectorAll(".graph-node")].find((x) => x.dataset.nodeId === id);
      if (again) again.focus();
    });
  }

  function selectNode(nodeId) {
    if (state.graphTrail.length && state.graphTrail.at(-1) !== nodeId) state.graphTrail.push(nodeId);
    state.selectedNodeId = nodeId;
    state.selectedEdgeKey = null;
    renderConstellationGraph();
    const ws = state.workspace;
    const hyp = ws.hypotheses.find((h) => h.id === nodeId);
    const claim = ws.claims.find((c) => c.id === nodeId);
    const paper = ws.papers.find((p) => p.id === nodeId);
    const concept = ws.concepts.find((c) => c.id === nodeId);
    const note = (ws.annotations || []).find((a) => a.id === nodeId);

    $("inspectorEmpty").classList.add("hidden");
    const box = $("inspectorContent");
    box.classList.remove("hidden");

    if (hyp) {
      box.innerHTML = renderHypothesisInspector(hyp);
      box.querySelectorAll("[data-inspect-claim]").forEach((el) => el.addEventListener("click", () => openClaimProofModal(el.dataset.inspectClaim)));
      box.querySelectorAll("[data-edit-hyp]").forEach((el) => {
        el.addEventListener("click", async () => {
          const hid = el.dataset.editHyp;
          switchView("ach");
          activateAchSubTab("ach-hypotheses");
          openHypEditor(hid);
          await runConsequenceSimulation(hid, null);
        });
      });
    } else if (claim) {
      box.innerHTML = renderClaimInspector(claim);
      const btn = box.querySelector("#openProofFromInspector");
      if (btn) btn.addEventListener("click", () => openClaimProofModal(claim.id));
      box.querySelectorAll("[data-set-claim-status]").forEach((b) => {
        b.addEventListener("click", async () => {
          if (state.isSnapshot) return;
          const res = await apiPost("/api/claims/status", {
            claim_id: claim.id,
            space_id: state.activeSpaceId || "default",
            status: b.dataset.setClaimStatus,
            researcher: $("activeUserInput").value.trim() || "researcher",
          });
          state.workspace = res.workspace;
          renderAll();
          selectNode(claim.id);
        });
      });
    } else if (paper) {
      box.innerHTML = renderPaperInspector(paper);
    } else if (concept) {
      box.innerHTML = `<span class="badge badge-info">Concept</span><h3>${esc(concept.title)}</h3><div class="quote-box">${esc(concept.body)}</div>`;
    } else if (note) {
      box.innerHTML = renderNoteInspector(note);
    }

    box.querySelectorAll("[data-open-doc]").forEach((el) => {
      el.addEventListener("click", () => {
        openDocumentReaderModal(el.dataset.openDoc, Number(el.dataset.docPage || 1), el.dataset.docQuote || "", el.dataset.docNote ? { openNote: el.dataset.docNote } : {});
      });
    });
    box.querySelectorAll("[data-reflect-type]").forEach((el) => {
      el.addEventListener("click", () => {
        openCopilotForTarget(el.dataset.reflectType, el.dataset.reflectId, Number(el.dataset.reflectPage || 1));
      });
    });
  }

  // Second click on a selected node, or its main button: open the full source.
  function openNodeSource(nodeId) {
    const ws = state.workspace;
    if (ws.hypotheses.some((h) => h.id === nodeId)) { const b = document.querySelector(`#inspectorContent [data-hyp-card="${CSS.escape(nodeId)}"]`); if (b) b.click(); return; }
    if (ws.claims.some((c) => c.id === nodeId)) return openClaimProofModal(nodeId);
    if (ws.papers.some((p) => p.id === nodeId)) return openDocumentReaderModal(nodeId, 1, "");
    const a = (ws.annotations || []).find((x) => x.id === nodeId);
    if (a) return openDocumentReaderModal(a.source, a.page || 1, "", { openNote: a.id });
  }

  function renderNoteInspector(a) {
    const paper = state.workspace.papers.find((p) => p.id === a.source);
    const fmt = paper ? docFormat(paper) : null;
    const where = a.region ? "a box on the image" : a.page ? `${fmt ? partWord(fmt) : "page"} ${a.page}${a.paragraph ? `, paragraph ${a.paragraph}` : ""}` : "the whole document";
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <span class="badge badge-note"><span class="term" data-term="annotation">Note</span></span>
        <span class="badge ${a.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(a.tlp)}</span>
      </div>
      <h3 style="margin:8px 0 4px;">${esc(a.id)} on ${esc(a.source)}</h3>
      <p>${esc(a.note)}</p>
      ${a.exact ? `<div class="quote-box">${esc(a.exact)}</div>` : ""}
      <div class="muted">On ${esc(where)} · by ${esc(a.researcher || a.created_by || "unknown")}${a.created_at ? `, ${esc(String(a.created_at).slice(0, 10))}` : ""}</div>
      ${(a.links || []).length ? `<div class="muted">About ${a.links.map((h) => `<button type="button" class="link-btn" data-hyp-card="${esc(h)}">${esc(h)}</button>`).join(", ")}</div>` : ""}
      <div style="margin-top:12px;"><button type="button" class="btn btn-primary btn-sm" data-open-doc="${esc(a.source)}" data-doc-page="${a.page || 1}" data-doc-note="${esc(a.id)}">Show it in the document →</button></div>`;
  }

  // What a document says, in short: verbatim sentences with their page, or an AI summary that
  // is marked as not checked. Shown only when a summary exists; never written here.
  function renderDigestBlock(p) {
    const d = p.digest;
    if (!d || !(d.summary || (d.key_points || []).length)) {
      return `<div class="muted" style="font-size:var(--fs-2);margin:6px 0;">No summary yet. ${p.abstract ? "Abstract below." : ""}</div>`;
    }
    const kind = d.extractive
      ? `<span class="badge badge-success" title="Sentences copied word for word from the document">Quoted sentences</span>`
      : `<span class="badge badge-warn" title="Written by an AI; not checked against the pages">AI summary, not checked</span>`;
    const pts = (d.key_points || []).map((k) => {
      const text = typeof k === "string" ? k : k.text || "";
      const pg = typeof k === "object" && k ? k.page : null;
      return `<li>${esc(text)}${pg ? ` <button type="button" class="link-btn" data-open-doc="${esc(p.id)}" data-doc-page="${pg}">p.${esc(pg)}</button>` : ""}</li>`;
    }).join("");
    return `<div class="section-label">Summary ${kind}${d.stale ? ` <span class="badge badge-muted" title="The document changed after this summary was made">out of date</span>` : ""}</div>
      ${d.summary ? `<p style="font-size:var(--fs-2);">${esc(d.summary)}</p>` : ""}
      ${pts ? `<ul class="note-list">${pts}</ul>` : ""}`;
  }

  function renderHypothesisInspector(hyp) {
    const hood = state.workspace.neighborhoods[hyp.id];
    const t = hyp.toulmin;
    const statusBadge = hypStatusBadgeClass(hyp.status);
    const renderCards = (arr, pol) => arr.length
      ? arr.map((item) => `
          <div class="mini-link-item" data-inspect-claim="${esc(item.claim_id)}">
            <div style="display:flex;justify-content:space-between;gap:6px;">
              <strong>${esc(item.claim_id)} · ${esc(item.title)}</strong>
              <span class="badge ${pol === "contradicts" ? "badge-danger" : "badge-success"}">${esc(item.source)} p.${esc(item.page)}</span>
            </div>
          </div>`).join("")
      : `<div class="muted">None recorded.</div>`;

    const originBadge = hyp.origin_project && state.workspace.active_space && hyp.origin_project !== state.workspace.active_space.id
      ? `<span class="badge badge-info">From ${esc(hyp.origin_project)}${hyp.readonly_ref ? " · Read-Only" : ""}</span>`
      : "";
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <span class="badge ${statusBadge}">${esc(hyp.status.toUpperCase())}</span>
        <span class="badge ${hyp.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(hyp.tlp)}</span>
        ${originBadge}
      </div>
      <h3 style="margin:8px 0 4px;">${esc(hyp.id)} · ${esc(hyp.title)}</h3>
      <p style="margin:0 0 8px;">${esc(hyp.statement)}</p>
      ${(hyp.depends_on || []).length ? `<div class="muted" style="font-size:12px;margin-bottom:4px;"><strong>Depends on:</strong> ${hyp.depends_on.map(esc).join(", ")}</div>` : ""}
      ${(hyp.conflicts_with || []).length ? `<div class="muted" style="font-size:12px;margin-bottom:6px;"><strong>Conflicts with:</strong> ${hyp.conflicts_with.map(esc).join(", ")}</div>` : ""}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        <button type="button" class="btn btn-secondary btn-sm" data-hyp-card="${esc(hyp.id)}">Open full card</button>
        <button type="button" class="btn btn-primary btn-sm" data-edit-hyp="${esc(hyp.id)}">Edit / Consequence Check →</button>
        <button type="button" class="btn btn-ai btn-sm" data-reflect-type="hypothesis" data-reflect-id="${esc(hyp.id)}">${uiIconSvg("ai_spark", "ui-icon-ai", 15)}<span>Reflect / Challenge (Local AI)</span></button>
      </div>
      ${!hyp.counter_evidence_checked ? `<div class="quote-box quote-bad"><strong>UNTESTED:</strong> No counter-evidence check yet.</div>` : ""}

      <details class="disclosure" ${hood.contradicting.length ? "open" : ""}>
        <summary><span>Contradicting Evidence</span><span class="badge badge-danger">${hood.contradicting.length}</span></summary>
        ${renderCards(hood.contradicting, "contradicts")}
      </details>

      <details class="disclosure">
        <summary><span>Popper Falsification &amp; Toulmin Tree</span></summary>
        <div class="quote-box"><strong>Falsified if:</strong> ${esc(hyp.falsification_criterion || "MISSING")}</div>
        <div class="toulmin-grid">
          <div class="toulmin-card"><div class="toulmin-role">Warrant</div>${esc(t.warrant || "Missing")}</div>
          <div class="toulmin-card"><div class="toulmin-role">Backing</div>${esc(t.backing || "Missing")}</div>
          <div class="toulmin-card span-2"><div class="toulmin-role">Rebuttal</div>${esc(t.rebuttal || "Missing")}</div>
        </div>
      </details>

      <details class="disclosure">
        <summary><span>Supporting Evidence</span><span class="badge badge-success">${hood.supporting.length}</span></summary>
        ${renderCards(hood.supporting, "supports")}
      </details>

      <details class="disclosure">
        <summary><span>Pending Candidates</span><span class="badge badge-warn">${hood.candidates.length}</span></summary>
        ${renderCards(hood.candidates, "candidate")}
      </details>
    `;
  }

  function renderClaimInspector(c) {
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <span class="badge ${c.verified ? "badge-success" : "badge-danger"}">${esc(c.verification_status.toUpperCase())}</span>
        <span class="badge badge-muted">${esc(c.status)}</span>
        <span class="badge ${c.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(c.tlp)}</span>
      </div>
      <h3 style="margin:8px 0 4px;">${esc(c.id)} · ${esc(c.title)}</h3>
      <p>${esc(c.statement)}</p>
      <div class="quote-box ${c.verified ? "" : "quote-bad"}">${esc(c.quote)}</div>
      <div class="muted">${esc(c.source)}, p. ${esc(c.page)} · ${esc(c.verification_reason)}</div>
      <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" id="openProofFromInspector">Source Spotlight</button>
        <button type="button" class="btn btn-secondary btn-sm" data-open-doc="${esc(c.source)}" data-doc-page="${esc(c.page)}" data-doc-quote="${esc(c.quote)}">Open Full Document →</button>
        <button type="button" class="btn btn-ghost btn-sm" data-reflect-type="claim" data-reflect-id="${esc(c.id)}">Ask AI about this</button>
        ${!state.isSnapshot && c.status !== "approved" ? `<button class="btn btn-secondary btn-sm" data-set-claim-status="approved">Approve</button>` : ""}
        ${!state.isSnapshot && c.status !== "rejected" ? `<button class="btn btn-ghost btn-sm" data-set-claim-status="rejected">Reject</button>` : ""}
      </div>
    `;
  }

  function renderPaperInspector(p) {
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        ${formatBadge(p)}
        <span class="badge ${p.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(p.tlp)}</span>
      </div>
      <h3 style="margin:8px 0 4px;">${esc(p.title)}</h3>
      <div class="muted">${esc(p.authors.join(", "))} (${esc(p.year)})</div>
      ${renderDigestBlock(p)}
      ${(() => {
        const hyps = new Map();
        state.workspace.claims.filter((c) => c.source === p.id).forEach((c) => {
          (c.supports || []).forEach((h) => hyps.set(h, hyps.get(h) === "contradicts" ? "both" : "supports"));
          (c.contradicts || []).forEach((h) => hyps.set(h, hyps.get(h) === "supports" ? "both" : "contradicts"));
        });
        if (!hyps.size) return "";
        const word = { supports: "badge-success", contradicts: "badge-danger", both: "badge-warn" };
        return `<div class="section-label">Used for <span class="term" data-term="hypothesis">hypotheses</span></div><div style="display:flex;gap:6px;flex-wrap:wrap;">${[...hyps].map(([h, k]) => `<button type="button" class="badge ${word[k]}" data-hyp-card="${esc(h)}" title="${esc(k === "both" ? "supports and contradicts" : k)}">${k === "contradicts" ? "−" : k === "both" ? "±" : "+"} ${esc(h)}</button>`).join("")}</div>`;
      })()}
      ${p.abstract ? `<details class="disclosure"><summary><span>Abstract</span></summary><p style="font-size:var(--fs-2);">${esc(p.abstract)}</p></details>` : ""}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 10px;">
        <button type="button" class="btn btn-primary btn-sm" data-open-doc="${esc(p.id)}" data-doc-page="1">Open in the reader →</button>
        <button type="button" class="btn btn-secondary btn-sm" data-reflect-type="paper" data-reflect-id="${esc(p.id)}" data-reflect-page="1">Generate Hypotheses (Local AI)</button>
      </div>
      ${(() => {
        const notes = notesFor(p.id);
        if (!notes.length) return "";
        const fmt = docFormat(p);
        return `<div class="section-label">${notes.length} <span class="term" data-term="annotation">note${notes.length === 1 ? "" : "s"}</span></div>
          <ul class="note-list">${notes.slice(0, 6).map((a) => `<li><button type="button" class="link-btn" data-open-doc="${esc(p.id)}" data-doc-page="${a.page || 1}" data-doc-note="${esc(a.id)}">${esc(a.id)}</button> <span class="muted">${a.region ? "box on the image" : a.page ? `${partShort(fmt)}${a.page}${a.paragraph ? ` ¶${a.paragraph}` : ""}` : "whole document"}</span> · ${esc(a.note.slice(0, 90))}${a.note.length > 90 ? "…" : ""}</li>`).join("")}</ul>`;
      })()}
      <details class="disclosure">
        <summary><span>Archived Pages &amp; SHA-256 Fixity</span><span class="badge badge-muted">${p.page_count ?? p.pages.length}p</span></summary>
        <div class="mono" style="margin-bottom:8px;">SHA-256: ${esc(p.sha256.slice(0, 24))}…</div>
        ${p.pages.length ? p.pages.map((pg) => `<div class="toulmin-card" style="margin-bottom:6px;"><div class="toulmin-role">Page ${pg.page}</div>${esc(pg.text)}</div>`).join("") : `<div class="muted" style="font-size:12px;">Open the Document Reader to read the pages.</div>`}
      </details>
    `;
  }

  function renderTimeline() {
    const entries = state.workspace.timeline.filter((e) => state.focusHyp === "ALL" || e.supports.includes(state.focusHyp) || e.contradicts.includes(state.focusHyp));
    $("timelineContainer").innerHTML = entries.length
      ? entries.map((e) => `
          <div class="timeline-item">
            <div class="timeline-year">${esc(e.year || "—")}</div>
            <div>
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                <strong>${esc(e.claim_id)} · ${esc(e.claim_title)}</strong>
                <span class="badge badge-muted">${esc(e.paper_id)} p.${esc(e.page)}</span>
                ${e.supports.map((h) => `<span class="badge badge-success">+ ${esc(h)}</span>`).join("")}
                ${e.contradicts.map((h) => `<span class="badge badge-danger">− ${esc(h)}</span>`).join("")}
              </div>
            </div>
          </div>`).join("")
      : `<p class="muted">No chronological entries.</p>`;
  }

  /* =====================================================================
     VIEW 2: HYPOTHESES WORKBENCH, CONSEQUENCE GRAPH & ACH MATRIX
     ===================================================================== */
  function activateAchSubTab(subpanelId) {
    const group = $("achSubTabs");
    if (!group) return;
    group.querySelectorAll(".sub-tab").forEach((t) => t.classList.toggle("active", t.dataset.subpanel === subpanelId));
    group.parentElement.querySelectorAll(":scope > .sub-panel").forEach((p) => {
      p.classList.toggle("active", p.id === subpanelId);
    });
  }

  function nextLocalHypothesisId() {
    const ws = state.workspace || { hypotheses: [], active_space: {} };
    const prefix = ws.active_space && ws.active_space.kind === "bridge" ? "BX" : "H";
    let maxN = 0;
    const rx = new RegExp(`^${prefix}-(\\d+)$`, "i");
    (ws.hypotheses || []).forEach((h) => {
      const m = rx.exec(h.id || "");
      if (m) maxN = Math.max(maxN, Number(m[1]));
    });
    return `${prefix}-${String(maxN + 1).padStart(3, "0")}`;
  }

  function renderHypRelationPickers(targetId, selectedDeps = [], selectedConfs = []) {
    const hyps = (state.workspace && state.workspace.hypotheses) || [];
    const others = hyps.filter((h) => h.id !== targetId);
    if (!others.length) {
      $("hypDependsChips").innerHTML = `<span class="muted">No other hypotheses in this space yet.</span>`;
      $("hypConflictsChips").innerHTML = `<span class="muted">No other hypotheses in this space yet.</span>`;
      return;
    }
    $("hypDependsChips").innerHTML = others.map((h) => `
      <label class="chip-check"><input type="checkbox" name="hypDepChk" value="${esc(h.id)}" ${selectedDeps.includes(h.id) ? "checked" : ""} /> <span>${esc(h.id)} · ${esc(h.title.slice(0, 26))}</span></label>`).join("");
    $("hypConflictsChips").innerHTML = others.map((h) => `
      <label class="chip-check"><input type="checkbox" name="hypConfChk" value="${esc(h.id)}" ${selectedConfs.includes(h.id) ? "checked" : ""} /> <span>${esc(h.id)} · ${esc(h.title.slice(0, 26))}</span></label>`).join("");
  }

  function openHypEditor(hypId) {
    const ws = state.workspace || { hypotheses: [], active_space: {} };
    const card = $("hypEditorCard");
    card.classList.remove("hidden");
    const existing = hypId ? (ws.hypotheses || []).find((h) => h.id === hypId) : null;
    if (existing && existing.readonly_ref) {
      // Non-destructive guard: inside a Bridge, prefill clone ID so source Project stays clean
      const cloneId = nextLocalHypothesisId();
      state.editingHypId = null;
      $("hypEditorHeading").textContent = `Clone & Reflect Read-Only Reference (${existing.id} -> ${cloneId})`;
      $("hypEditId").value = cloneId;
      $("hypEditTitle").value = `${existing.title} (Bridge Synthesis)`;
      $("hypEditStatus").value = existing.declared_status || existing.status || "open";
      $("hypEditTlp").value = existing.tlp || "TLP:CLEAR";
      $("hypEditStatement").value = existing.statement || "";
      $("hypEditFalsification").value = existing.falsification_criterion || "";
      $("hypEditGroup").value = existing.competing_group || "";
      $("hypEditCounterChecked").checked = Boolean(existing.counter_evidence_checked);
      renderHypRelationPickers(cloneId, [existing.id, ...(existing.depends_on || [])], existing.conflicts_with || []);
      $("hypEditStatusMsg").textContent = `Cloned from '${existing.origin_project}' without modifying the original project.`;
    } else if (existing) {
      state.editingHypId = existing.id;
      $("hypEditorHeading").textContent = `Edit Hypothesis ${existing.id}`;
      $("hypEditId").value = existing.id;
      $("hypEditTitle").value = existing.title || "";
      $("hypEditStatus").value = existing.declared_status || existing.status || "open";
      $("hypEditTlp").value = existing.tlp || "TLP:CLEAR";
      $("hypEditStatement").value = existing.statement || "";
      $("hypEditFalsification").value = existing.falsification_criterion || "";
      $("hypEditGroup").value = existing.competing_group || "";
      $("hypEditCounterChecked").checked = Boolean(existing.counter_evidence_checked);
      renderHypRelationPickers(existing.id, existing.depends_on || [], existing.conflicts_with || []);
      $("hypEditStatusMsg").textContent = "";
    } else {
      const nextId = nextLocalHypothesisId();
      state.editingHypId = null;
      $("hypEditorHeading").textContent = `Create New Hypothesis (${nextId})`;
      $("hypEditId").value = nextId;
      $("hypEditTitle").value = "";
      $("hypEditStatus").value = "open";
      $("hypEditTlp").value = "TLP:CLEAR";
      $("hypEditStatement").value = "";
      $("hypEditFalsification").value = "";
      $("hypEditGroup").value = "";
      $("hypEditCounterChecked").checked = false;
      renderHypRelationPickers(nextId, [], []);
      $("hypEditStatusMsg").textContent = "";
    }
    $("hypEditContext").value = existing ? existing.author_context || "" : "";
    $("hypEditChangeNote").value = existing && existing.readonly_ref ? `Cloned from ${existing.id} (${existing.origin_project})` : "";
    renderRefRows(existing ? existing.source_refs || [] : []);
    state.hypDerivedFrom = existing ? (existing.readonly_ref ? [existing.id] : existing.derived_from || []) : [];
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function collectHypFormPayload() {
    const depends_on = Array.from($("hypDependsChips").querySelectorAll("input[name='hypDepChk']:checked")).map((c) => c.value);
    const conflicts_with = Array.from($("hypConflictsChips").querySelectorAll("input[name='hypConfChk']:checked")).map((c) => c.value);
    return {
      space_id: state.activeSpaceId || "default",
      id: $("hypEditId").value.trim() || nextLocalHypothesisId(),
      title: $("hypEditTitle").value.trim(),
      status: $("hypEditStatus").value,
      tlp: $("hypEditTlp").value,
      statement: $("hypEditStatement").value.trim(),
      falsification_criterion: $("hypEditFalsification").value.trim(),
      competing_group: $("hypEditGroup").value.trim(),
      counter_evidence_checked: $("hypEditCounterChecked").checked,
      depends_on,
      conflicts_with,
      author_context: $("hypEditContext").value.trim(),
      change_note: $("hypEditChangeNote").value.trim(),
      source_refs: collectRefRows(),
      derived_from: state.hypDerivedFrom || [],
      researcher: $("activeUserInput").value.trim() || "researcher",
    };
  }

  async function saveHypothesisFromEditor(e) {
    e.preventDefault();
    if (state.isSnapshot) {
      showToast("Saving needs the app installed on your computer. This online demo is read-only.", "info");
      return;
    }
    const payload = collectHypFormPayload();
    try {
      const res = await apiPost("/api/hypotheses/save", payload);
      state.workspace = res.workspace;
      state.consequenceResult = res.consequence;
      state.editingHypId = res.saved.id;
      renderAll();
      renderConsequenceView(res.consequence);
      $("hypEditStatusMsg").textContent = `Saved ${res.saved.id} (${res.consequence.verdict}).`;
      showToast(`Saved ${res.saved.id} to '${state.workspace.active_space.name}'.`, "success");
    } catch (err) {
      $("hypEditStatusMsg").textContent = err.message;
      showToast(err.message, "error");
    }
  }

  async function runConsequenceSimulation(hypId, proposed) {
    if (state.isSnapshot) {
      // Offline snapshot fallback computes clean consequence summary client-side
      const ws = state.workspace || { hypotheses: [], claims: [] };
      const orig = (ws.hypotheses || []).find((h) => h.id === hypId) || {};
      const sim = { ...orig, ...(proposed || {}), id: hypId };
      const deps = sim.depends_on || [];
      const confs = sim.conflicts_with || [];
      const downstream = (ws.hypotheses || [])
        .filter((h) => h.id !== hypId && ((h.depends_on || []).includes(hypId) || confs.includes(h.id) || (sim.competing_group && h.competing_group === sim.competing_group)))
        .map((h) => ({
          id: h.id,
          title: h.title,
          status: h.status,
          impact: (h.depends_on || []).includes(hypId) && (sim.status === "refuted" || sim.status === "contested") ? "invalidated_premise" : "competing_shift",
          reason: (h.depends_on || []).includes(hypId) ? `Depends on ${hypId}` : "Competing/conflicting hypothesis",
          origin_project: h.origin_project || "default",
        }));
      const upstream = (ws.claims || [])
        .filter((c) => (c.supports || []).includes(hypId) || (c.contradicts || []).includes(hypId))
        .map((c) => ({
          id: c.id,
          kind: "claim",
          title: c.title,
          relation: (c.contradicts || []).includes(hypId) ? "contradicts" : "supports",
          status: c.status,
        }));
      const contraCnt = upstream.filter((u) => u.relation === "contradicts").length;
      const verdict = (sim.status === "supported" && contraCnt > 0) || downstream.some((d) => d.impact === "invalidated_premise") ? "contradictory" : "coherent";
      const out = {
        hypothesis_id: hypId,
        title: sim.title || hypId,
        simulated_status: sim.status || "open",
        verdict,
        headline: verdict === "contradictory" ? "Contradiction / Premise Break Detected" : "Consistent with snapshot structure",
        warnings: [],
        upstream,
        downstream,
        unit_conflicts: [],
        leader_changed: false,
        consequence_graph: {
          nodes: [
            { id: hypId, label: sim.title || hypId, role: "target", status: sim.status || "open", impact: verdict },
            ...upstream.map((u) => ({ id: u.id, label: u.title, role: "upstream_claim", impact: u.relation === "contradicts" ? "contradictory" : "coherent" })),
            ...downstream.map((d) => ({ id: d.id, label: d.title, role: "downstream_hypothesis", impact: d.impact })),
          ],
          edges: [
            ...upstream.map((u) => ({ source: u.id, target: hypId, relation: u.relation })),
            ...downstream.map((d) => ({ source: hypId, target: d.id, relation: d.impact })),
          ],
        },
      };
      renderConsequenceView(out);
      return;
    }
    try {
      const res = await apiPost("/api/hypotheses/consequence", {
        space_id: state.activeSpaceId || "default",
        hypothesis_id: hypId,
        proposed,
      });
      renderConsequenceView(res.consequence);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderConsequenceView(conseq) {
    if (!conseq) return;
    state.consequenceResult = conseq;
    if ($("conseqTargetSelect") && Array.from($("conseqTargetSelect").options).some((o) => o.value === conseq.hypothesis_id)) {
      $("conseqTargetSelect").value = conseq.hypothesis_id;
    }

    const vCls = conseq.verdict === "contradictory" ? "badge-danger" : conseq.verdict === "caution" ? "badge-warn" : "badge-success";
    $("conseqVerdictBanner").innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <div>
          <strong>${esc(conseq.hypothesis_id)} · ${esc(conseq.title)}</strong>
          <span class="badge badge-muted" style="margin-left:6px;">status: ${esc(conseq.simulated_status)}</span>
        </div>
        <span class="badge ${vCls}">${esc(conseq.headline)}</span>
      </div>
      ${conseq.leader_changed ? `<div class="muted" style="font-size:12px;margin-top:4px;">ACH Leading Hypothesis shifts: <strong>${esc(conseq.leader_before)}</strong> → <strong>${esc(conseq.leader_after)}</strong></div>` : ""}
    `;

    // Render left (upstream) -> center (target) -> right (downstream) SVG Consequence Graph
    const svg = $("consequenceSvg");
    const cg = conseq.consequence_graph || { nodes: [], edges: [] };
    const ups = cg.nodes.filter((n) => String(n.role).startsWith("upstream"));
    const downs = cg.nodes.filter((n) => n.role === "downstream_hypothesis");
    const target = cg.nodes.find((n) => n.role === "target") || { id: conseq.hypothesis_id, label: conseq.title, impact: conseq.verdict };

    const pos = new Map();
    pos.set(target.id, { x: 340, y: 150 });
    ups.forEach((n, idx) => {
      const y = ((idx + 1) * 300) / (ups.length + 1);
      pos.set(n.id, { x: 110, y });
    });
    downs.forEach((n, idx) => {
      const y = ((idx + 1) * 300) / (downs.length + 1);
      pos.set(n.id, { x: 570, y });
    });

    const edgeColor = (rel) => {
      if (rel === "contradicts" || rel === "invalidated_premise" || rel === "mutual_contradiction" || rel === "weak_premise") return "#dc2626";
      if (rel === "ripple_review") return "#d97706";
      if (rel === "competing_shift") return "#2563eb";
      return "#059669";
    };
    const nodeFill = (n) => {
      if (n.role === "target") return n.impact === "contradictory" ? "#dc2626" : n.impact === "caution" ? "#d97706" : "#2563eb";
      if (n.impact === "contradictory" || n.impact === "invalidated_premise" || n.impact === "mutual_contradiction") return "#dc2626";
      if (n.impact === "ripple_review") return "#d97706";
      return n.role.startsWith("upstream") ? "#059669" : "#4f46e5";
    };

    const edgesMarkup = cg.edges.map((e) => {
      const a = pos.get(e.source), b = pos.get(e.target);
      if (!a || !b) return "";
      const col = edgeColor(e.relation);
      const mx = (a.x + b.x) / 2;
      const my = (a.y + b.y) / 2 - 6;
      return `
        <line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${col}" stroke-width="2.2" ${col === "#dc2626" ? 'stroke-dasharray="5 3"' : ""} />
        <text x="${mx}" y="${my}" text-anchor="middle" fill="var(--muted)" font-size="9" pointer-events="none">${esc(plainRelation(e.relation))}</text>`;
    }).join("");

    const selected = state.conseqSelected && cg.nodes.some((n) => n.id === state.conseqSelected) ? state.conseqSelected : null;
    const nodesMarkup = cg.nodes.map((n) => {
      const p = pos.get(n.id);
      if (!p) return "";
      const r = n.role === "target" ? 28 : 20;
      const kind = n.role === "target" || n.role === "downstream_hypothesis" || n.role === "upstream_hypothesis" ? "hypothesis" : "claim";
      const kindWord = kind === "claim" ? "Claim (quoted from a paper)" : "Hypothesis";
      const isSel = selected === n.id;
      return `
        <g class="cg-node${isSel ? " is-selected" : ""}" data-cg-node="${esc(n.id)}" data-cg-kind="${kind}" tabindex="0" role="button" aria-label="${esc(n.id)} ${esc(kindWord)}: ${esc(n.label || "")}. Click for details.">
          <title>${esc(n.id)} · ${esc(kindWord)} — ${esc(n.label || "")}. Click for details.</title>
          <circle cx="${p.x}" cy="${p.y}" r="${r}" fill="${nodeFill(n)}" stroke="#fff" stroke-width="2" />
          <text x="${p.x}" y="${p.y + 4}" text-anchor="middle" fill="#fff" font-size="${n.role === "target" ? 11 : 9.5}" font-weight="700" pointer-events="none">${esc(n.id)}</text>
          <text x="${p.x}" y="${p.y + r + 13}" text-anchor="middle" fill="var(--ink)" font-size="10" pointer-events="none">${esc((n.label || "").slice(0, 26))}</text>
        </g>`;
    }).join("");

    svg.innerHTML = edgesMarkup + nodesMarkup;

    const warnHtml = (conseq.warnings || []).length
      ? conseq.warnings.map((w) => `<div class="story-proof-card ${w.severity === "contradictory" ? "is-bad" : "is-warn"}"><strong>${esc(w.code)}</strong><div class="muted" style="font-size:12px;">${esc(w.message)}</div></div>`).join("")
      : `<div class="story-proof-card is-good"><strong>No contradictions found</strong><div class="muted" style="font-size:12px;">The linked evidence and the follow-on hypotheses do not contradict each other.</div></div>`;

    const ws = state.workspace || { claims: [], papers: [] };
    const upHtml = (conseq.upstream || []).map((u) => {
      const isClaim = u.kind === "claim";
      const relCls = String(u.relation).includes("contradict") || String(u.relation).includes("weak") || String(u.relation).includes("missing") ? "badge-danger" : "badge-success";
      const paper = isClaim ? (ws.papers || []).find((p) => p.id === u.source) : null;
      return `
      <div class="profile-card cg-card" data-cg-card="${esc(u.id)}" tabindex="0">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <strong>${esc(u.id)} · ${esc(u.title)}</strong>
          <span class="badge ${relCls}">${esc(plainRelation(u.relation))}</span>
        </div>
        <div class="muted" style="font-size:12px;margin-top:3px;">
          ${isClaim
            ? `<span class="term" data-term="claim">Claim</span> from <strong>${esc(paper ? paper.title : u.source)}</strong>${u.page ? `, page ${esc(u.page)}` : ""} · ${u.verified ? "✅ quote found word-for-word" : "⚠️ quote not yet verified"} · ${esc(u.status)}`
            : `Prerequisite <span class="term" data-term="hypothesis">hypothesis</span> · status ${esc(u.status)}`}
        </div>
        <div class="toolbar-group" style="margin-top:6px;">
          ${isClaim
            ? `<button type="button" class="btn btn-ghost btn-sm" data-cg-open-claim="${esc(u.id)}">See the quote</button>${u.source ? `<button type="button" class="btn btn-ghost btn-sm" data-open-doc="${esc(u.source)}" data-doc-page="${esc(u.page || 1)}">Open page ${esc(u.page || 1)}</button>` : ""}`
            : `<button type="button" class="btn btn-ghost btn-sm" data-hyp-card="${esc(u.id)}">Open hypothesis card</button>`}
        </div>
      </div>`;
    }).join("") || `<div class="muted" style="font-size:12px;">No evidence linked yet. Attach a paragraph from a document to this hypothesis in the reader.</div>`;

    const downHtml = (conseq.downstream || []).map((d) => `
      <div class="profile-card cg-card" data-cg-card="${esc(d.id)}" tabindex="0">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <strong>${esc(d.id)} · ${esc(d.title)}</strong>
          <span class="badge ${d.impact === "invalidated_premise" || d.impact === "mutual_contradiction" ? "badge-danger" : d.impact === "ripple_review" ? "badge-warn" : "badge-info"}">${esc(plainRelation(d.impact))}</span>
        </div>
        <div class="muted" style="font-size:12px;margin-top:3px;">${esc(d.reason)}</div>
        <div class="toolbar-group" style="margin-top:6px;"><button type="button" class="btn btn-ghost btn-sm" data-hyp-card="${esc(d.id)}">Open hypothesis card</button></div>
      </div>`).join("") || `<div class="muted" style="font-size:12px;">No other hypothesis is affected. Link them with 'Depends on' or 'Conflicts with' in the editor.</div>`;

    $("consequenceDetailsBox").innerHTML = `
      <div><div class="section-label" style="margin-top:0;">Contradictions and unit problems</div><div class="profiles-stack" style="margin-top:6px;">${warnHtml}</div></div>
      <details class="disclosure" open><summary><span>What this hypothesis rests on (left side, ${(conseq.upstream || []).length})</span></summary><div class="profiles-stack" style="margin-top:6px;">${upHtml}</div></details>
      <details class="disclosure" open><summary><span>Hypotheses affected if it changes (right side, ${(conseq.downstream || []).length})</span></summary><div class="profiles-stack" style="margin-top:6px;">${downHtml}</div></details>
    `;

    const selectCg = (id, scroll) => {
      state.conseqSelected = id;
      svg.querySelectorAll(".cg-node").forEach((g) => g.classList.toggle("is-selected", g.dataset.cgNode === id));
      svg.querySelectorAll(".cg-sel-ring").forEach((el) => el.remove());
      const g = svg.querySelector(`.cg-node[data-cg-node="${CSS.escape(id)}"]`);
      if (g) {
        const c = g.querySelectorAll("circle");
        const base = c[c.length - 1];
        const ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        ring.setAttribute("class", "cg-sel-ring");
        ring.setAttribute("cx", base.getAttribute("cx"));
        ring.setAttribute("cy", base.getAttribute("cy"));
        ring.setAttribute("r", Number(base.getAttribute("r")) + 7);
        ring.setAttribute("fill", "none");
        ring.setAttribute("stroke", "var(--accent)");
        ring.setAttribute("stroke-width", "3");
        g.insertBefore(ring, g.firstChild);
      }
      $("consequenceDetailsBox").querySelectorAll(".cg-card").forEach((c) => c.classList.toggle("is-selected", c.dataset.cgCard === id));
      const card = $("consequenceDetailsBox").querySelector(`.cg-card[data-cg-card="${CSS.escape(id)}"]`);
      if (card && scroll) {
        const det = card.closest("details");
        if (det) det.open = true;
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    };
    svg.querySelectorAll(".cg-node").forEach((g) => {
      const activate = () => {
        const id = g.dataset.cgNode;
        if (id === conseq.hypothesis_id) {
          openHypothesisCard(id);
          return;
        }
        if (state.conseqSelected === id) {
          // Second click on the same circle opens the full source.
          if (g.dataset.cgKind === "claim") openClaimProofModal(id);
          else openHypothesisCard(id);
          return;
        }
        selectCg(id, true);
      };
      g.addEventListener("click", activate);
      g.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          activate();
        }
      });
    });
    $("consequenceDetailsBox").querySelectorAll(".cg-card").forEach((c) => {
      c.addEventListener("click", (e) => {
        if (e.target.closest("button, [data-term]")) return;
        selectCg(c.dataset.cgCard, false);
      });
    });
    $("consequenceDetailsBox").querySelectorAll("[data-cg-open-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.cgOpenClaim)));
    $("consequenceDetailsBox").querySelectorAll("[data-open-doc]").forEach((b) => b.addEventListener("click", () => openDocumentReaderModal(b.dataset.openDoc, Number(b.dataset.docPage || 1), "")));
    if (selected) selectCg(selected, false);
  }

  function plainRelation(rel) {
    const r = String(rel || "");
    const map = {
      supports: "supports",
      contradicts: "contradicts",
      competing_shift: "competitor",
      ripple_review: "needs a second look",
      invalidated_premise: "loses its basis",
      mutual_contradiction: "both cannot be true",
      coherent: "still consistent",
    };
    if (map[r]) return map[r];
    if (r.startsWith("premise")) return `prerequisite ${r.replace(/^premise\s*/, "")}`.trim();
    return r.replace(/_/g, " ");
  }

  /* ---------------- Hypothesis smart card ---------------- */
  function fmtDate(iso) {
    if (!iso) return "unknown";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? esc(iso) : d.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function refLocatorText(r) {
    if (r.level === "paragraph") return `page ${r.page}, paragraph ${r.paragraph}`;
    if (r.level === "page") return `page ${r.page}`;
    return "whole document";
  }

  /* ---------------- CT-B99: reviews by people, AI challenge, decisions ----------------
     Review files go out as one offline web page; answers come back as a file and wait in a
     quarantine until the researcher accepts or rejects each item. AI challenges are AI synthesis,
     never evidence. Decisions keep the status of every hypothesis at that moment. */
  const VERDICT_TEXT = { holds: "Holds up", doubtful: "Doubtful", fails: "Does not hold up", cannot_judge: "Cannot judge" };
  const VERDICT_BADGE = { holds: "badge-success", doubtful: "badge-warn", fails: "badge-danger", cannot_judge: "badge-muted" };
  const POINT_TEXT = { objection: "Strongest objection", alternative: "Other explanation", change_mind: "What would settle it", weak_point: "Weak point", question: "Question for reviewers" };
  const reviewsOf = () => (state.workspace && state.workspace.reviews) || { challenges: [], invitations: [], responses: [], decisions: [] };
  const me = () => ($("activeUserInput") && $("activeUserInput").value.trim()) || "researcher";
  const spaceId = () => state.activeSpaceId || "default";
  const hypTitle = (hid) => { const h = ((state.workspace || {}).hypotheses || []).find((x) => x.id === hid); return h ? h.title : hid; };

  // Accepted reviewer views and challenges for one hypothesis.
  function reviewFacts(hid) {
    const r = reviewsOf();
    const views = [];
    let pending = 0;
    (r.responses || []).forEach((rsp) => (rsp.items || []).forEach((it) => {
      if (it.kind !== "assessment" || it.hypothesis_id !== hid) return;
      if (it.status === "accepted") views.push({ ...it, reviewer: rsp.reviewer_name, role: rsp.reviewer_role, rsp: rsp.id });
      if (it.status === "pending") pending++;
    }));
    const challenges = (r.challenges || []).filter((c) => c.hypothesis_id === hid).sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
    return { views, pending, challenges, openChallenges: challenges.filter((c) => c.status !== "answered") };
  }

  // Finding IDs in an AI challenge open the quote itself, so every point can be checked at its source.
  function challengePointHtml(p) {
    const known = new Set((state.workspace.claims || []).map((c) => c.id));
    const link = (id) => known.has(id) ? `<button type="button" class="link-btn" data-challenge-claim="${esc(id)}" title="Open the quote">${esc(id)}</button>` : esc(id);
    const more = (p.cited_claims || []).filter((id) => !new RegExp(`\\b${id}\\b`).test(p.text));
    return `<li><span class="challenge-kind">${esc(POINT_TEXT[p.kind] || p.kind)}:</span> ${esc(p.text).replace(/\bC-\d{3,}\b/g, link)}${more.length ? ` <span class="muted">(${more.map(link).join(", ")})</span>` : ""}</li>`;
  }

  function challengeHtml(ch, withAnswer = true) {
    return `<div class="challenge" data-challenge="${esc(ch.id)}">
      <div class="challenge-head">
        <strong>${esc(ch.id)}</strong> <span class="muted">on ${esc(ch.hypothesis_id)} · ${fmtDate(ch.created_at)} · ${esc(ch.model || "AI")}${ch.model_on_this_computer ? " on this computer" : ""}</span>
        <span class="badge ${ch.status === "answered" ? "badge-success" : "badge-warn"}">${ch.status === "answered" ? "answered" : "open"}</span>
      </div>
      <ul class="challenge-points">${(ch.points || []).map(challengePointHtml).join("")}</ul>
      ${(ch.check_notes || []).length ? `<details class="learn-more"><summary>Checked by code: ${ch.check_notes.length} correction${ch.check_notes.length === 1 ? "" : "s"}</summary><ul>${ch.check_notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></details>` : ""}
      ${ch.answer ? `<div class="challenge-answer"><span class="muted">Answer by ${esc(ch.answered_by)} · ${fmtDate(ch.answered_at)}</span><div>${esc(ch.answer)}</div></div>` : ""}
      ${withAnswer && !state.isSnapshot ? `<details class="learn-more challenge-reply"><summary>${ch.answer ? "Change your answer" : "Answer this challenge"}</summary>
        <form class="form-stack" data-challenge-answer="${esc(ch.id)}">
          <label class="field"><span>Your answer</span><textarea rows="3" maxlength="4000" placeholder="e.g., We checked the blue filter: same depth within 1 sigma (C-001).">${esc(ch.answer || "")}</textarea></label>
          <div class="form-actions"><button type="submit" class="btn btn-primary btn-sm">Save answer</button></div>
        </form></details>` : ""}
    </div>`;
  }
  function bindChallengeAnswers(root, after) {
    root.querySelectorAll("[data-challenge-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.challengeClaim)));
    root.querySelectorAll("[data-challenge-answer]").forEach((f) => f.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const btn = f.querySelector("button[type=submit]");
      await runBusy(btn, "Saving…", async () => {
        try {
          const res = await apiPost("/api/reviews/challenge/answer", { space_id: spaceId(), id: f.dataset.challengeAnswer, answer: f.querySelector("textarea").value, researcher: me() });
          state.workspace = res.workspace;
          renderAll();
          showToast(`Saved your answer to ${f.dataset.challengeAnswer}.`, "success");
          if (after) after();
        } catch (err) { showToast(err.message, "error"); }
      });
    }));
  }

  async function runChallenge(hid, btn, after, statusEl = null) {
    if (state.isSnapshot) { showToast("The AI challenge needs the app on your own computer.", "info"); return; }
    const out = statusEl || $("challengeList")?.querySelector("[data-challenge-status]") || null;
    await runBusy(btn, "Asking the model…", async () => {
      try {
        const res = await apiPost("/api/reviews/challenge", { space_id: spaceId(), hypothesis_id: hid, model: chosenModel(), researcher: me() });
        state.workspace = res.workspace;
        renderAll();
        if (res.unusable_answer) {
          const msg = `The model (${res.model}) gave no usable challenge after ${res.seconds} s. Nothing was saved. Try again or choose another model in Ask AI.`;
          if (out) out.textContent = msg;
          showToast(msg, "warn");
        } else {
          showToast(`${res.challenge.id}: ${res.challenge.points.length} points from ${res.model} in ${res.seconds} s. Checked by code; it is not evidence.`, "success");
          if (after) after(res.challenge);
        }
      } catch (err) {
        if (out) out.textContent = err.message;
        showAiError(err);
      }
    });
  }

  // The part of the hypothesis card that shows how others and the AI tested it.
  function hypothesisReviewSectionHtml(h) {
    const f = reviewFacts(h.id);
    const views = f.views.map((v) => `<div class="hc-ref"><span class="badge ${VERDICT_BADGE[v.verdict] || "badge-muted"}">${esc(VERDICT_TEXT[v.verdict] || "Comment")}</span>
        <div class="hc-ref-body"><strong>${esc(v.reviewer)}</strong>${v.role ? ` <span class="muted">· ${esc(v.role)}</span>` : ""}${v.comment ? `<div>${esc(v.comment)}</div>` : ""}${v.source_hint ? `<div class="muted" style="font-size:12px;">Suggested source: ${esc(v.source_hint)}</div>` : ""}</div></div>`).join("");
    const latest = f.challenges[0];
    return `<div class="hc-section"><div class="section-label">Tested by others</div>
        ${views || `<p class="muted" style="font-size:12px;margin:0;">No reviewer's view accepted yet.</p>`}
        ${f.pending ? `<p style="font-size:12px;margin:6px 0 0;"><button type="button" class="link-btn" data-goto-view="radar">${f.pending} answer${f.pending === 1 ? "" : "s"} from reviewers wait for your decision</button></p>` : ""}
      </div>
      <div class="hc-section"><div class="section-label"><span class="term" data-term="challenge">AI challenge</span> <span class="badge badge-violet">not evidence</span></div>
        ${latest ? challengeHtml(latest) : `<p class="muted" style="font-size:12px;margin:0;">Not challenged yet.</p>`}
        ${f.challenges.length > 1 ? `<p class="muted" style="font-size:12px;">${f.challenges.length - 1} earlier challenge${f.challenges.length === 2 ? "" : "s"} in 5 Challenge &amp; Team.</p>` : ""}
      </div>`;
  }

  function renderReviewsView() {
    if (!$("reviewInvitationsList")) return;
    const r = reviewsOf();
    const ws = state.workspace || {};
    const snap = state.isSnapshot;
    $("reviewDrop").classList.toggle("hidden", snap);
    // Invitations
    const invs = [...(r.invitations || [])].reverse();
    $("reviewInvitationsList").innerHTML = snap
      ? `<p class="muted">Reviews are kept only in the app on your own computer; this read-only copy does not show who was asked.</p>`
      : invs.length
        ? invs.map((inv) => {
            const answers = (r.responses || []).filter((x) => x.invitation_id === inv.id).length;
            return `<div class="review-row">
              <div class="review-row-main"><strong>${esc(inv.reviewer_name)}</strong>${inv.reviewer_role ? ` <span class="muted">· ${esc(inv.reviewer_role)}</span>` : ""}
                <div class="muted" style="font-size:12px;">${esc(inv.id)} · ${(inv.hypothesis_ids || []).map(esc).join(", ")} · ${fmtDate(inv.created_at)} · ${answers} answer file${answers === 1 ? "" : "s"}${(inv.private_left_out || []).length ? ` · left out as private: ${inv.private_left_out.map(esc).join(", ")}` : ""}</div></div>
              <span class="badge ${inv.status === "open" ? "badge-info" : "badge-muted"}">${inv.status === "open" ? "open" : "closed"}</span>
              ${inv.status === "open" ? `${inv.file_available ? `<a class="btn btn-secondary btn-sm" href="/api/reviews/file?space=${encodeURIComponent(spaceId())}&id=${encodeURIComponent(inv.id)}" download>Review file</a>` : ""}
                <button type="button" class="btn btn-ghost btn-sm" data-inv-close="${esc(inv.id)}" title="No more answers are taken in for this invitation">Close</button>` : ""}
            </div>`;
          }).join("")
        : `<p class="muted">Nobody invited yet. A reviewer can be a colleague, an outside expert or the person who has to decide.</p>`;
    $("reviewInvitationsList").querySelectorAll("[data-inv-close]").forEach((b) => b.addEventListener("click", async () => {
      if (!window.confirm(`Close ${b.dataset.invClose}? Answer files for it can no longer be imported.`)) return;
      await runBusy(b, "Closing…", async () => {
        try {
          const res = await apiPost("/api/reviews/close", { space_id: spaceId(), id: b.dataset.invClose, researcher: me() });
          state.workspace = res.workspace; renderAll(); showToast(`Closed ${b.dataset.invClose}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    }));
    // Answers
    const resps = [...(r.responses || [])].reverse();
    const waiting = resps.reduce((n, x) => n + (x.items || []).filter((i) => i.status === "pending").length, 0);
    $("reviewPendingBadge").textContent = `${waiting} waiting`;
    $("reviewPendingBadge").className = `badge ${waiting ? "badge-warn" : "badge-muted"}`;
    $("reviewResponsesList").innerHTML = resps.length ? resps.map((rsp) => `
      <div class="review-response">
        <div class="review-row-main"><strong>${esc(rsp.reviewer_name)}</strong>${rsp.reviewer_role ? ` <span class="muted">· ${esc(rsp.reviewer_role)}</span>` : ""}
          <div class="muted" style="font-size:12px;">${esc(rsp.id)} for ${esc(rsp.invitation_id)} · answered ${fmtDate(rsp.submitted_at || rsp.imported_at)}${rsp.reviewer_name !== rsp.invited_name && rsp.invited_name ? ` · invited as ${esc(rsp.invited_name)}` : ""}</div></div>
        ${rsp.general_comment ? `<div class="quote-box">${esc(rsp.general_comment)}</div>` : ""}
        ${(rsp.check_notes || []).length ? `<details class="learn-more"><summary>Left out by the check: ${rsp.check_notes.length}</summary><ul>${rsp.check_notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></details>` : ""}
        ${(rsp.items || []).map((it) => `<div class="review-item" data-item-row="${esc(rsp.id)}:${it.n}">
          ${it.kind === "assessment"
            ? `<div><span class="badge ${VERDICT_BADGE[it.verdict] || "badge-muted"}">${esc(VERDICT_TEXT[it.verdict] || "Comment")}</span> <button type="button" class="chip-link" data-hyp-card="${esc(it.hypothesis_id)}">${esc(it.hypothesis_id)}</button> ${esc(hypTitle(it.hypothesis_id))}
                ${it.comment ? `<div>${esc(it.comment)}</div>` : ""}${it.source_hint ? `<div class="muted" style="font-size:12px;">Suggested source: ${esc(it.source_hint)}</div>` : ""}</div>`
            : `<div><span class="badge badge-info">New hypothesis</span> <strong>${esc(it.title)}</strong><div>${esc(it.statement)}</div>
                <div class="muted" style="font-size:12px;">Proven wrong if: ${it.falsification_criterion ? esc(it.falsification_criterion) : "<em>not given: you add it before accepting</em>"}${it.why ? ` · Why: ${esc(it.why)}` : ""}</div>
                ${it.hypothesis_id ? `<button type="button" class="chip-link" data-hyp-card="${esc(it.hypothesis_id)}">now ${esc(it.hypothesis_id)}</button>` : ""}</div>`}
          <div class="review-item-actions">${it.status === "pending" && !snap
            ? `<button type="button" class="btn btn-ghost btn-sm" data-item-decide="reject" data-rsp="${esc(rsp.id)}" data-n="${it.n}">Reject</button><button type="button" class="btn btn-primary btn-sm" data-item-decide="accept" data-rsp="${esc(rsp.id)}" data-n="${it.n}" data-kind="${esc(it.kind)}" data-has-test="${it.falsification_criterion ? "1" : ""}">Accept</button>`
            : `<span class="badge ${it.status === "accepted" ? "badge-success" : it.status === "rejected" ? "badge-muted" : "badge-warn"}">${esc(it.status)}</span>`}</div>
        </div>`).join("")}
      </div>`).join("") : `<p class="muted">No answers yet.</p>`;
    $("reviewResponsesList").querySelectorAll("[data-item-decide]").forEach((b) => b.addEventListener("click", () => decideReviewItem(b)));
    // AI challenge
    const sel = $("challengeHypSelect");
    const prev = sel.value;
    sel.innerHTML = (ws.hypotheses || []).map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}${h.tlp === "TLP:RED" ? " (private)" : ""}</option>`).join("");
    if (prev) sel.value = prev;
    const chs = [...(r.challenges || [])].sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
    $("challengeList").innerHTML = `<div class="muted" data-challenge-status aria-live="polite"></div>` + (chs.length ? chs.map((c) => challengeHtml(c)).join("") : `<p class="muted">No AI challenge yet.</p>`);
    bindChallengeAnswers($("challengeList"));
  }

  async function decideReviewItem(b) {
    const decision = b.dataset.itemDecide;
    const body = { space_id: spaceId(), response_id: b.dataset.rsp, item: Number(b.dataset.n), decision, researcher: me() };
    if (decision === "accept" && b.dataset.kind === "new_hypothesis" && !b.dataset.hasTest) {
      const test = window.prompt("What would prove this hypothesis wrong? A hypothesis can only be accepted with a falsification condition.");
      if (!test || !test.trim()) return;
      body.edits = { falsification_criterion: test.trim() };
    }
    await runBusy(b, decision === "accept" ? "Accepting…" : "Rejecting…", async () => {
      try {
        const res = await apiPost("/api/reviews/decide", body);
        state.workspace = res.workspace;
        renderAll();
        showToast(res.hypothesis ? `Accepted as ${res.hypothesis.id} (untested), credited to the reviewer.` : `${decision === "accept" ? "Accepted" : "Rejected"} item ${body.item} of ${body.response_id}.`, "success");
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  async function importReviewAnswers(file) {
    if (!file) return;
    const drop = $("reviewDrop");
    let answers;
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error("This file is too large for an answer file (more than 2 MB).");
      answers = JSON.parse(await file.text());
    } catch (err) {
      showToast(err instanceof SyntaxError ? `${file.name} is not an answer file (it is not readable JSON).` : err.message, "error");
      return;
    }
    await runBusy(drop, "Checking the answers…", async () => {
      try {
        const res = await apiPost("/api/reviews/import", { space_id: spaceId(), answers, researcher: me() });
        state.workspace = res.workspace;
        renderAll();
        const n = (res.response.items || []).length;
        showToast(`Imported ${res.response.id} from ${res.response.reviewer_name}: ${n} answer${n === 1 ? "" : "s"} wait for your decision.${(res.response.check_notes || []).length ? ` ${res.response.check_notes.length} left out by the check.` : ""}`, "success");
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  function openInviteDialog(preselect = []) {
    if (state.isSnapshot) { showToast("Invitations need the app on your own computer.", "info"); return; }
    const hyps = ((state.workspace || {}).hypotheses || []);
    const pre = new Set(preselect.length ? preselect : hyps.filter((h) => h.tlp !== "TLP:RED").map((h) => h.id));
    openModal("Invite someone to review", `
      <form id="inviteForm" class="form-stack">
        <div class="two-col-grid">
          <label class="field"><span>Name</span><input type="text" name="name" maxlength="120" required placeholder="e.g., Dr. Maria Rivera" /></label>
          <label class="field"><span>Role or field <span class="muted">(optional)</span></span><input type="text" name="role" maxlength="160" placeholder="e.g., Head of procurement" /></label>
        </div>
        <fieldset class="field"><legend>Which <span class="term" data-term="hypothesis">hypotheses</span>?</legend>
          <div class="pick-list">${hyps.map((h) => `<label class="pick-row"><input type="checkbox" name="hyp" value="${esc(h.id)}" data-tlp="${esc(h.tlp)}" ${h.tlp === "TLP:RED" ? "disabled" : pre.has(h.id) ? "checked" : ""} />
            <span><span class="mono">${esc(h.id)}</span> ${esc(h.title)}${h.tlp === "TLP:RED" ? ` <span class="badge badge-danger">Private · never in a review file</span>` : h.tlp === "TLP:AMBER" ? ` <span class="badge badge-warn">My lab</span>` : ""}</span></label>`).join("")}</div>
        </fieldset>
        <fieldset class="field"><legend>What may they do?</legend>
          <label class="checkbox-inline"><input type="checkbox" name="allow" value="assess" checked /> Say whether each hypothesis holds up</label>
          <label class="checkbox-inline"><input type="checkbox" name="allow" value="comment" checked /> Comment and suggest sources</label>
          <label class="checkbox-inline"><input type="checkbox" name="allow" value="propose" checked /> Add their own hypotheses</label>
        </fieldset>
        <label class="field"><span>Your name, as they will see it</span><input type="text" name="sender" maxlength="120" required value="${esc(me() === "researcher" ? "" : me())}" placeholder="e.g., Anna Berg, Strategy team" /></label>
        <label class="field"><span>Message <span class="muted">(optional, shown at the top)</span></span><textarea name="message" rows="3" maxlength="2000" placeholder="e.g., We decide next month whether to renew. Where do you see the weakest point?"></textarea></label>
        <label class="checkbox-inline hidden" data-amber-confirm><input type="checkbox" name="amber" /> <span>I decide that this person may see the items marked <strong>My lab</strong>. This is recorded in the invitation.</span></label>
        <details class="learn-more"><summary>What goes into the review file?</summary>
          <p>The chosen hypotheses with what would prove them wrong, their quotes (marked checked or not checked) and the text of the pages and paragraphs they are based on. Never: private items, quotes or text from private documents, your notes, other hypotheses, or the PDF files. The file works offline and sends nothing anywhere.</p>
        </details>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-invite-cancel>Cancel</button><button type="submit" class="btn btn-primary">Create the review file</button></div>
      </form>`, false, "form");
    const mb = $("modalBody");
    const form = mb.querySelector("#inviteForm");
    const amber = mb.querySelector("[data-amber-confirm]");
    const sync = () => amber.classList.toggle("hidden", !Array.from(form.querySelectorAll("input[name=hyp]:checked")).some((i) => i.dataset.tlp === "TLP:AMBER"));
    form.querySelectorAll("input[name=hyp]").forEach((i) => i.addEventListener("change", sync));
    sync();
    mb.querySelector("[data-invite-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const btn = form.querySelector("button[type=submit]");
      await runBusy(btn, "Creating…", async () => {
        try {
          const res = await apiPost("/api/reviews/invite", {
            space_id: spaceId(), researcher: String(fd.get("sender") || "").trim() || me(),
            reviewer_name: String(fd.get("name") || ""), reviewer_role: String(fd.get("role") || ""),
            message: String(fd.get("message") || ""), hypothesis_ids: fd.getAll("hyp").map(String),
            allow: fd.getAll("allow").map(String), lab_level_ok: fd.get("amber") === "on",
          });
          state.workspace = res.workspace;
          renderAll();
          const inv = res.invitation;
          $("modalTitle").textContent = `Review file for ${inv.reviewer_name} is ready`;
          mb.innerHTML = `<div class="form-stack">
            <p><strong>1.</strong> Download the review file and send it to ${esc(inv.reviewer_name)} by email or chat.</p>
            <p><a class="btn btn-primary" href="${esc(res.file_url)}" download>Download the review file</a></p>
            <p><strong>2.</strong> ${esc(inv.reviewer_name)} opens it in a browser, answers and sends back an answer file.</p>
            <p><strong>3.</strong> Import that file in <em>5 Challenge &amp; Team → Reviews &amp; AI challenge</em>. You decide about each answer.</p>
            ${(inv.private_left_out || []).length ? `<p class="muted">Left out because private: ${inv.private_left_out.map(esc).join(", ")}.</p>` : ""}
            <div class="form-actions"><button type="button" class="btn btn-secondary" data-invite-done>Done</button></div></div>`;
          mb.querySelector("[data-invite-done]").addEventListener("click", closeModal);
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }

  /* ---------------- 6 Decide ---------------- */
  function decideRows() {
    const ws = state.workspace || {};
    const claims = new Map((ws.claims || []).map((c) => [c.id, c]));
    const counts = (ids) => (ids || []).map((id) => claims.get(id)).filter((c) => c && c.verified && c.status !== "rejected").length;
    return (ws.hypotheses || []).map((h) => {
      const f = reviewFacts(h.id);
      const tally = {};
      f.views.forEach((v) => { if (v.verdict) tally[v.verdict] = (tally[v.verdict] || 0) + 1; });
      return { h, against: counts(h.contradicting_claims), forr: counts(h.supporting_claims), tally, f };
    }).sort((a, b) => (a.against - b.against) || (b.forr - a.forr) || a.h.id.localeCompare(b.h.id));
  }
  function decideOpenPoints(rows) {
    const out = [];
    rows.forEach(({ h, f }) => {
      if (!h.falsification_criterion) out.push({ hid: h.id, text: "says nothing about what would prove it wrong" });
      if (h.status === "untested") out.push({ hid: h.id, text: "nobody has searched for evidence against it yet (untested)" });
      if (f.openChallenges.length) out.push({ hid: h.id, text: `${f.openChallenges.length} AI challenge${f.openChallenges.length === 1 ? "" : "s"} not answered` });
      if (f.pending) out.push({ hid: h.id, text: `${f.pending} reviewer answer${f.pending === 1 ? "" : "s"} wait for your decision` });
    });
    (state.workspace.claims || []).filter((c) => !c.verified && c.status !== "rejected" && ((c.supports || []).length || (c.contradicts || []).length))
      .forEach((c) => out.push({ hid: (c.supports || [])[0] || (c.contradicts || [])[0], text: `quote ${c.id} is not verified word for word` }));
    cbaList().forEach((c) => {
      ((c.analysis && c.analysis.findings) || [])
        .filter((f) => f.code === "CBA-UNVERIFIED-CLAIM-REF" || f.code === "CBA-MAJORITY-UNSOURCED")
        .forEach((f) => out.push({ hid: c.id, text: f.message }));
    });
    const gov = govOf();
    (gov.dissents || []).filter((d) => d.status === "open").forEach((d) => {
      out.push({ hid: d.id, text: `open dissenting opinion by ${d.author}: ${d.summary}` });
    });
    (gov.debt || []).filter((d) => d.is_overdue).forEach((d) => {
      out.push({ hid: d.id, text: `overdue decision (${d.days_overdue} d): ${d.question}` });
    });
    return out;
  }
  function changedSince(d) {
    const now = new Map(((state.workspace || {}).hypotheses || []).map((h) => [h.id, h.status]));
    return (d.rests_on || []).filter((hid) => d.status_snapshot && d.status_snapshot[hid] && now.get(hid) !== d.status_snapshot[hid])
      .map((hid) => `${hid}: ${d.status_snapshot[hid]} → ${now.get(hid) || "removed"}`);
  }
  function renderDecideView() {
    if (!$("decideStandings")) return;
    const rows = decideRows();
    $("decideCountBadge").textContent = `${rows.length} hypotheses`;
    $("decideStandings").innerHTML = rows.length ? `<div class="table-scroll"><table class="decide-table">
      <thead><tr><th>Hypothesis</th><th>Status</th><th title="Quotes verified word for word">For</th><th title="Quotes verified word for word">Against</th><th>Reviewers</th><th>AI challenge</th></tr></thead>
      <tbody>${rows.map(({ h, against, forr, tally, f }) => `<tr>
        <td><button type="button" class="chip-link" data-hyp-card="${esc(h.id)}">${esc(h.id)}</button> ${esc(h.title)}${h.tlp === "TLP:RED" ? ` <span class="badge badge-danger">Private</span>` : ""}</td>
        <td><span class="badge ${hypStatusBadgeClass(h.status)}">${esc(h.status)}</span></td>
        <td>${forr}</td><td>${against ? `<strong class="text-bad">${against}</strong>` : "0"}</td>
        <td>${Object.keys(tally).length ? Object.entries(tally).map(([v, n]) => `<span class="badge ${VERDICT_BADGE[v]}">${n} ${esc(VERDICT_TEXT[v])}</span>`).join(" ") : `<span class="muted">none yet</span>`}${f.pending ? ` <span class="muted">(${f.pending} waiting)</span>` : ""}</td>
        <td>${f.challenges.length ? (f.openChallenges.length ? `<span class="badge badge-warn">${f.openChallenges.length} open</span>` : `<span class="badge badge-success">answered</span>`) : `<span class="muted">not yet</span>`}</td>
      </tr>`).join("")}</tbody></table></div>` : `<p class="muted">No hypotheses yet. Write them in 2 Hypotheses.</p>`;
    const open = decideOpenPoints(rows);
    $("decideOpenBadge").textContent = `${open.length}`;
    $("decideOpenList").innerHTML = open.length ? open.map((o) => `<li><button type="button" class="chip-link" data-hyp-card="${esc(o.hid)}">${esc(o.hid)}</button> ${esc(o.text)}</li>`).join("") : `<li class="muted">Nothing open that the app can see.</li>`;
    const decs = [...(reviewsOf().decisions || [])].reverse();
    $("decideHistory").innerHTML = state.isSnapshot ? `<p class="muted">Decisions are kept only in the app on your own computer.</p>` : decs.length ? decs.map((d) => {
      const changed = changedSince(d);
      return `<div class="review-response">
        <div class="muted" style="font-size:12px;">${esc(d.id)} · ${fmtDate(d.decided_at)} · ${esc(d.decided_by)}</div>
        <div><strong>${esc(d.question)}</strong></div><div>${esc(d.decision)}</div>
        ${(d.rests_on || []).length ? `<div style="font-size:12px;">Rests on ${d.rests_on.map((x) => `<button type="button" class="chip-link" data-hyp-card="${esc(x)}">${esc(x)}</button>`).join(" ")}</div>` : ""}
        ${changed.length ? `<div class="decide-alert">The ground has changed since this decision: ${changed.map(esc).join("; ")}. Revisit it.</div>` : ""}
        <details class="learn-more"><summary>Reasons, risks, next steps</summary>
          ${d.rationale ? `<p><strong>Why:</strong> ${esc(d.rationale)}</p>` : ""}${d.open_risks ? `<p><strong>Open risks:</strong> ${esc(d.open_risks)}</p>` : ""}
          ${d.next_steps ? `<p><strong>Next steps:</strong> ${esc(d.next_steps)}</p>` : ""}${d.revisit_if ? `<p><strong>Revisit if:</strong> ${esc(d.revisit_if)}</p>` : ""}</details>
      </div>`;
    }).join("") : `<p class="muted">No decision recorded yet.</p>`;
    renderDecideMcda();
    renderDecideCba();
    renderDecideGovernance();
    renderDecideGameTheory();
    renderDecideVoteCal();
    renderDecidePlaybook();
  }

  // ------------------------------------------------------------------ CT-B104 MCDA
  let activeMcdaId = "";
  let mcdaPreview = null; // { matrixId, overrides, analysis }

  function mcdaList() {
    return (state.workspace && Array.isArray(state.workspace.mcda)) ? state.workspace.mcda : [];
  }
  function activeMcda() {
    const list = mcdaList();
    if (!list.length) return null;
    const found = list.find((m) => m.id === activeMcdaId);
    if (found) return found;
    activeMcdaId = list[0].id;
    return list[0];
  }
  function renderDecideMcda() {
    const body = $("decideMcdaBody");
    const selWrap = $("decideMcdaSelector");
    const badge = $("mcdaStatusBadge");
    const newBtn = $("mcdaNewBtn");
    if (!body || !badge) return;
    if (state.isSnapshot) {
      badge.className = "badge badge-muted";
      badge.textContent = "Local only";
      if (newBtn) newBtn.classList.add("hidden");
      if (selWrap) selWrap.classList.add("hidden");
      body.innerHTML = `<p class="muted">Weighted comparisons are kept only in the app on your own computer.</p>`;
      return;
    }
    if (newBtn) newBtn.classList.remove("hidden");
    const list = mcdaList();
    if (!list.length) {
      badge.className = "badge badge-muted";
      badge.textContent = "None yet";
      if (selWrap) { selWrap.classList.add("hidden"); selWrap.innerHTML = ""; }
      body.innerHTML = `<p class="muted">Weigh options with a <span class="term" data-term="criteria-lock">criteria lock</span> and <span class="term" data-term="sensitivity">sensitivity</span>.</p>`;
      return;
    }
    const m = activeMcda();
    const analysis = (mcdaPreview && mcdaPreview.matrixId === m.id) ? mcdaPreview.analysis : m.analysis;
    const isPreview = Boolean(mcdaPreview && mcdaPreview.matrixId === m.id);
    const lock = m.criteria_lock || {};
    const overall = (analysis && analysis.sensitivity && analysis.sensitivity.overall_stability) || "robust";
    badge.className = m.post_lock_changes
      ? "badge badge-warn"
      : (overall === "fragile" ? "badge badge-warn" : "badge badge-success");
    badge.textContent = m.post_lock_changes
      ? `Weights edited after lock (${(m.weight_history || []).length})`
      : `${lock.locked ? "Locked" : "Unlocked"} · ${overall}`;

    if (list.length > 1 && selWrap) {
      selWrap.classList.remove("hidden");
      selWrap.innerHTML = `<label class="toolbar-field"><span class="muted">Comparison:</span><select id="mcdaSelect">${list.map((x) => `<option value="${esc(x.id)}"${x.id === m.id ? " selected" : ""}>${esc(x.id)} · ${esc(x.title)}</option>`).join("")}</select></label>`;
      selWrap.querySelector("#mcdaSelect").addEventListener("change", (ev) => {
        activeMcdaId = ev.target.value;
        mcdaPreview = null;
        renderDecideMcda();
      });
    } else if (selWrap) {
      selWrap.classList.add("hidden");
      selWrap.innerHTML = "";
    }

    const optLabel = new Map((m.options || []).map((o) => [o.id, o]));
    const wsMap = new Map(((analysis && analysis.weighted_sum && analysis.weighted_sum.ranking) || []).map((r) => [r.option_id, r]));
    const frontier = new Set((analysis && analysis.pareto && analysis.pareto.frontier_option_ids) || []);
    const topsisRows = (analysis && analysis.topsis && analysis.topsis.ranking) || [];
    const sensRows = (analysis && analysis.sensitivity && analysis.sensitivity.criterion_sensitivities) || [];
    const hist = m.weight_history || [];

    const lockText = lock.locked
      ? `<span class="badge badge-success">Criteria locked · ${esc(String(lock.locked_at || "").slice(0, 10))}</span>`
      : `<span class="badge badge-muted">Criteria unlocked</span>`;
    const histBadge = m.post_lock_changes
      ? ` <span class="badge badge-warn">Changed after lock (${hist.length})</span>`
      : "";

    body.innerHTML = `
      <div class="mcda-meta-row">
        <div>
          <strong>${esc(m.title)}</strong>${m.question ? ` <span class="muted">— ${esc(m.question)}</span>` : ""}
          <div style="margin-top:4px;">${lockText}${histBadge} ${m.tlp === "TLP:RED" ? `<span class="badge badge-muted">Private</span>` : ""}</div>
        </div>
        <div class="mcda-actions">
          ${!lock.locked ? `<button type="button" class="btn btn-secondary btn-sm" id="mcdaLockBtn">Lock criteria &amp; weights</button>` : ""}
          <button type="button" class="btn btn-secondary btn-sm" id="mcdaEditBtn">Edit scores &amp; weights…</button>
        </div>
      </div>
      ${isPreview ? `<div class="decide-alert">Preview only — saved weights are not changed. <button type="button" class="btn btn-ghost btn-sm" id="mcdaResetPreviewBtn">Reset to saved weights</button></div>` : ""}
      <div class="table-scroll">
        <table class="decide-table">
          <thead>
            <tr>
              <th>Option</th>
              <th>Weighted score</th>
              <th><span class="term" data-term="topsis">TOPSIS</span></th>
              <th><span class="term" data-term="pareto">Pareto</span></th>
              <th>Rank</th>
            </tr>
          </thead>
          <tbody>
            ${topsisRows.map((r) => {
              const o = optLabel.get(r.option_id) || { label: r.option_id, hypothesis_id: "" };
              const w = wsMap.get(r.option_id);
              const onFrontier = frontier.has(r.option_id);
              return `<tr>
                <td>${o.hypothesis_id ? `<button type="button" class="chip-link" data-hyp-card="${esc(o.hypothesis_id)}">${esc(o.hypothesis_id)}</button> ` : ""}<strong>${esc(o.label)}</strong></td>
                <td>${w ? `${w.weighted_score.toFixed(1)} / 100` : "–"}</td>
                <td>${r.closeness_coefficient.toFixed(3)}</td>
                <td>${onFrontier ? `<span class="badge badge-success">Optimal</span>` : `<span class="badge badge-muted">Dominated</span>`}</td>
                <td>${r.is_winner ? `<strong>#${r.rank}</strong>` : `#${r.rank}`}</td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
      <details class="learn-more">
        <summary><span class="term" data-term="sensitivity">Tipping-point sensitivity</span> &amp; what-if sliders (${esc(overall)})</summary>
        <p class="muted">Shows how much each criterion weight must change before rank #1 flips. Move a slider to preview the effect without altering saved weights.</p>
        <div class="mcda-slider-list">
          ${(m.criteria || []).map((c) => {
            const s = sensRows.find((x) => x.criterion_id === c.id) || {};
            const curVal = (isPreview && mcdaPreview.overrides[c.id] !== undefined) ? mcdaPreview.overrides[c.id] : c.weight;
            const maxSlider = Math.max(1, Math.ceil(c.weight * 3 * 10) / 10);
            const tipText = s.tipping_pct !== null && s.tipping_pct !== undefined
              ? `${s.tipping_pct >= 0 ? "+" : ""}${s.tipping_pct}% → ${esc(s.new_winner_id || "")}`
              : "No flip in range";
            const stabCls = s.stability === "critical" ? "badge-warn" : (s.stability === "sensitive" ? "badge-info" : "badge-muted");
            return `<div class="mcda-slider-row">
              <div><strong>${esc(c.name)}</strong> <span class="muted">(${c.is_benefit ? "higher better" : "lower better"})</span></div>
              <input type="range" min="0" max="${maxSlider}" step="0.05" value="${curVal}" data-mcda-slider="${esc(c.id)}" aria-label="Simulate weight for ${esc(c.name)}" />
              <div><span class="mono" data-mcda-val="${esc(c.id)}">${Number(curVal).toFixed(2)}</span> · <span class="badge ${stabCls}">${esc(tipText)}</span></div>
            </div>`;
          }).join("")}
        </div>
        <div class="mcda-preview-note">Preview only — saved weights are not changed. <button type="button" class="btn btn-secondary btn-sm" id="mcdaApplySimBtn">Preview these weights</button></div>
      </details>
      ${hist.length ? `<details class="learn-more">
        <summary>Weight change log (${hist.length} edit${hist.length === 1 ? "" : "s"} after lock)</summary>
        ${hist.slice().reverse().map((h) => `<div class="mcda-history-item">
          <div class="muted">${fmtDate(h.changed_at)} · ${esc(h.changed_by)}</div>
          <div><strong>Reason:</strong> ${esc(h.reason)}</div>
          <ul>${(h.changes || []).map((ch) => `<li>${esc(ch.criterion_id)} · ${esc(ch.field)}: ${esc(String(ch.before ?? "none"))} → ${esc(String(ch.after ?? "none"))}</li>`).join("")}</ul>
        </div>`).join("")}
      </details>` : ""}
    `;

    const lockBtn = body.querySelector("#mcdaLockBtn");
    if (lockBtn) lockBtn.addEventListener("click", () => lockActiveMcda(lockBtn, m.id));
    const editBtn = body.querySelector("#mcdaEditBtn");
    if (editBtn) editBtn.addEventListener("click", () => openMcdaEditorDialog(m));
    const resetBtn = body.querySelector("#mcdaResetPreviewBtn");
    if (resetBtn) resetBtn.addEventListener("click", () => { mcdaPreview = null; renderDecideMcda(); });
    const simBtn = body.querySelector("#mcdaApplySimBtn");
    if (simBtn) simBtn.addEventListener("click", () => runMcdaSimulation(simBtn, m.id));
    body.querySelectorAll("[data-mcda-slider]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const lbl = body.querySelector(`[data-mcda-val="${inp.dataset.mcdaSlider}"]`);
        if (lbl) lbl.textContent = Number(inp.value).toFixed(2);
      });
    });
  }

  async function lockActiveMcda(btn, matrixId) {
    await runBusy(btn, "Locking…", async () => {
      try {
        const res = await apiPost("/api/mcda/lock", { space_id: spaceId(), id: matrixId, researcher: me() });
        state.workspace = res.workspace;
        mcdaPreview = null;
        renderDecideMcda();
        showToast("Criteria and weights are now locked with a SHA-256 fingerprint.", "success");
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  async function runMcdaSimulation(btn, matrixId) {
    const overrides = {};
    $("decideMcdaBody").querySelectorAll("[data-mcda-slider]").forEach((inp) => {
      overrides[inp.dataset.mcdaSlider] = Number(inp.value);
    });
    await runBusy(btn, "Calculating…", async () => {
      try {
        const res = await apiPost("/api/mcda/simulate", { space_id: spaceId(), id: matrixId, weight_overrides: overrides });
        mcdaPreview = { matrixId, overrides, analysis: res.analysis };
        renderDecideMcda();
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  function openMcdaEditorDialog(existing = null) {
    if (state.isSnapshot) {
      showToast("Weighted comparisons run only in the app on your own computer.", "info");
      return;
    }
    const hyps = (state.workspace && state.workspace.hypotheses) || [];
    const options = existing
      ? (existing.options || []).map((o) => ({ ...o }))
      : (hyps.length
        ? hyps.slice(0, 5).map((h) => ({ id: h.id, label: h.title, hypothesis_id: h.id }))
        : [{ id: "opt-a", label: "Option A", hypothesis_id: "" }, { id: "opt-b", label: "Option B", hypothesis_id: "" }]);
    const criteria = existing
      ? (existing.criteria || []).map((c) => ({ ...c }))
      : [
        { id: "impact", name: "Impact", weight: 0.6, is_benefit: true },
        { id: "cost", name: "Cost / effort", weight: 0.4, is_benefit: false },
      ];
    const scoreMap = new Map();
    if (existing) (existing.cells || []).forEach((c) => scoreMap.set(`${c.option_id}::${c.criterion_id}`, c.score));
    const locked = Boolean(existing && existing.criteria_lock && existing.criteria_lock.locked);

    openModal(existing ? `Edit ${existing.id}` : "New weighted comparison", `
      <form id="mcdaForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" name="title" required maxlength="200" value="${esc(existing ? existing.title : "")}" placeholder="e.g., ERP vendor comparison" /></label>
        <label class="field"><span>Question <span class="muted">(optional)</span></span><input type="text" name="question" maxlength="500" value="${esc(existing ? existing.question : "")}" placeholder="e.g., Which option best balances cost and reliability?" /></label>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            ${["TLP:RED", "TLP:AMBER", "TLP:GREEN", "TLP:CLEAR"].map((lvl) => `<option value="${lvl}"${((existing && existing.tlp) || "TLP:RED") === lvl ? " selected" : ""}>${lvl}</option>`).join("")}
          </select>
        </label>
        <div class="field">
          <span>Options</span>
          <div id="mcdaOptionsWrap" class="mcda-editor-grid"></div>
          <button type="button" class="btn btn-ghost btn-sm" id="mcdaAddOptBtn">+ Add option</button>
        </div>
        <div class="field">
          <span>Criteria &amp; weights</span>
          <div id="mcdaCriteriaWrap" class="mcda-editor-grid"></div>
          <button type="button" class="btn btn-ghost btn-sm" id="mcdaAddCritBtn">+ Add criterion</button>
        </div>
        <div class="field">
          <span>Scores</span>
          <div id="mcdaScoresWrap" class="table-scroll"></div>
        </div>
        ${locked ? `<label class="field"><span>Reason for changing locked criteria <span class="muted">(required if names, weights or directions change)</span></span><textarea name="change_reason" rows="2" maxlength="2000" placeholder="e.g., Board increased compliance weight after audit review"></textarea></label>` : ""}
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-mcda-cancel>Cancel</button>
          <button type="submit" class="btn btn-primary">${existing ? "Save changes" : "Create comparison"}</button>
        </div>
      </form>`, true, "");

    const form = $("modalBody").querySelector("#mcdaForm");
    const optWrap = form.querySelector("#mcdaOptionsWrap");
    const critWrap = form.querySelector("#mcdaCriteriaWrap");
    const scoreWrap = form.querySelector("#mcdaScoresWrap");

    function snapshotScores() {
      scoreWrap.querySelectorAll("[data-sc-key]").forEach((inp) => {
        scoreMap.set(inp.dataset.scKey, Number(inp.value || 0));
      });
    }
    function renderEditorRows() {
      optWrap.innerHTML = options.map((o, idx) => `<div class="mcda-row-inline mcda-opt-row">
        <input type="text" data-opt-id="${idx}" value="${esc(o.id)}" placeholder="ID" aria-label="Option ${idx + 1} ID" />
        <input type="text" data-opt-label="${idx}" value="${esc(o.label)}" placeholder="Option name" aria-label="Option ${idx + 1} name" />
        <button type="button" class="btn btn-ghost btn-sm" data-opt-del="${idx}" aria-label="Remove option ${idx + 1}">Remove</button>
      </div>`).join("");
      critWrap.innerHTML = criteria.map((c, idx) => `<div class="mcda-row-inline mcda-crit-row">
        <input type="text" data-crit-name="${idx}" value="${esc(c.name)}" placeholder="Criterion" aria-label="Criterion ${idx + 1} name" />
        <input type="number" step="0.05" min="0" data-crit-weight="${idx}" value="${c.weight}" aria-label="Criterion ${idx + 1} weight" />
        <select data-crit-dir="${idx}" aria-label="Criterion ${idx + 1} direction">
          <option value="benefit"${c.is_benefit ? " selected" : ""}>Higher is better</option>
          <option value="cost"${!c.is_benefit ? " selected" : ""}>Lower is better</option>
        </select>
        <button type="button" class="btn btn-ghost btn-sm" data-crit-del="${idx}" aria-label="Remove criterion ${idx + 1}">Remove</button>
      </div>`).join("");
      scoreWrap.innerHTML = `<table class="mcda-score-table">
        <thead><tr><th>Option</th>${criteria.map((c) => `<th>${esc(c.name || c.id)}</th>`).join("")}</tr></thead>
        <tbody>${options.map((o) => `<tr><td><strong>${esc(o.label || o.id)}</strong></td>${criteria.map((c) => {
          const key = `${o.id}::${c.id}`;
          const val = scoreMap.has(key) ? scoreMap.get(key) : 0;
          return `<td><input type="number" step="any" data-sc-key="${esc(key)}" value="${val}" aria-label="${esc(o.label || o.id)} on ${esc(c.name || c.id)}" /></td>`;
        }).join("")}</tr>`).join("")}</tbody></table>`;

      optWrap.querySelectorAll("[data-opt-id]").forEach((el) => el.addEventListener("change", () => { options[Number(el.dataset.optId)].id = el.value.trim(); renderEditorRows(); }));
      optWrap.querySelectorAll("[data-opt-label]").forEach((el) => el.addEventListener("change", () => { options[Number(el.dataset.optLabel)].label = el.value.trim(); renderEditorRows(); }));
      optWrap.querySelectorAll("[data-opt-del]").forEach((el) => el.addEventListener("click", () => { if (options.length > 1) { snapshotScores(); options.splice(Number(el.dataset.optDel), 1); renderEditorRows(); } }));
      critWrap.querySelectorAll("[data-crit-name]").forEach((el) => el.addEventListener("change", () => { criteria[Number(el.dataset.critName)].name = el.value.trim(); renderEditorRows(); }));
      critWrap.querySelectorAll("[data-crit-weight]").forEach((el) => el.addEventListener("change", () => { criteria[Number(el.dataset.critWeight)].weight = Number(el.value || 0); }));
      critWrap.querySelectorAll("[data-crit-dir]").forEach((el) => el.addEventListener("change", () => { criteria[Number(el.dataset.critDir)].is_benefit = el.value === "benefit"; }));
      critWrap.querySelectorAll("[data-crit-del]").forEach((el) => el.addEventListener("click", () => { if (criteria.length > 1) { snapshotScores(); criteria.splice(Number(el.dataset.critDel), 1); renderEditorRows(); } }));
    }
    renderEditorRows();
    form.querySelector("#mcdaAddOptBtn").addEventListener("click", () => {
      snapshotScores();
      options.push({ id: `opt-${options.length + 1}`, label: `Option ${options.length + 1}`, hypothesis_id: "" });
      renderEditorRows();
    });
    form.querySelector("#mcdaAddCritBtn").addEventListener("click", () => {
      snapshotScores();
      criteria.push({ id: `crit-${criteria.length + 1}`, name: `Criterion ${criteria.length + 1}`, weight: 0.25, is_benefit: true });
      renderEditorRows();
    });
    form.querySelector("[data-mcda-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      snapshotScores();
      const fd = new FormData(form);
      const cells = [];
      options.forEach((o) => criteria.forEach((c) => cells.push({ option_id: o.id, criterion_id: c.id, score: Number(scoreMap.get(`${o.id}::${c.id}`) || 0) })));
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/mcda/save", {
            space_id: spaceId(),
            researcher: me(),
            id: existing ? existing.id : "",
            title: fd.get("title"),
            question: fd.get("question"),
            tlp: fd.get("tlp"),
            options,
            criteria,
            cells,
            change_reason: fd.get("change_reason") || "",
          });
          state.workspace = res.workspace;
          activeMcdaId = res.matrix.id;
          mcdaPreview = null;
          closeModal();
          renderDecideMcda();
          showToast(`Saved ${res.matrix.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openDecisionDialog() {
    if (state.isSnapshot) { showToast("Decisions are recorded in the app on your own computer; this online demo is read-only.", "info"); return; }
    const rows = decideRows();
    const last = (reviewsOf().decisions || []).slice(-1)[0];
    openModal("Record a decision", `
      <form id="decisionForm" class="form-stack">
        <label class="field"><span>Question</span><input type="text" name="question" maxlength="500" required value="${esc(last ? last.question : "")}" placeholder="e.g., Do we renew the analyst subscription?" /></label>
        <label class="field"><span>What you decided</span><textarea name="decision" rows="2" maxlength="2000" required></textarea></label>
        <fieldset class="field"><legend>Which hypotheses does it rest on?</legend><div class="pick-list">${rows.map(({ h }) => `<label class="pick-row"><input type="checkbox" name="rests" value="${esc(h.id)}" /><span><span class="mono">${esc(h.id)}</span> ${esc(h.title)} <span class="badge ${hypStatusBadgeClass(h.status)}">${esc(h.status)}</span></span></label>`).join("")}</div></fieldset>
        <label class="field"><span>Why <span class="muted">(optional)</span></span><textarea name="rationale" rows="2" maxlength="4000"></textarea></label>
        <label class="field"><span>Open risks <span class="muted">(optional)</span></span><textarea name="risks" rows="2" maxlength="4000"></textarea></label>
        <label class="field"><span>Next steps <span class="muted">(optional)</span></span><textarea name="next" rows="2" maxlength="4000"></textarea></label>
        <label class="field"><span>Revisit if <span class="muted">(optional)</span></span><input type="text" name="revisit" maxlength="1000" placeholder="e.g., H-002 becomes contested, or by 1 June" /></label>
        <label class="pick-row"><input type="checkbox" name="coi_declared" value="1" /><span>I declare that no extraneous personal interests affect this decision (BJR)</span></label>
        <label class="field"><span>Conflict-of-interest note <span class="muted">(optional)</span></span><input type="text" name="coi_note" maxlength="1000" placeholder="e.g., No board member holds shares in any bidder" /></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-dec-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save the decision</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#decisionForm");
    $("modalBody").querySelector("[data-dec-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/reviews/decision", { space_id: spaceId(), researcher: me(), question: fd.get("question"), decision: fd.get("decision"),
            rests_on: fd.getAll("rests"), rationale: fd.get("rationale"), open_risks: fd.get("risks"), next_steps: fd.get("next"), revisit_if: fd.get("revisit"),
            conflict_of_interest_declared: Boolean(fd.get("coi_declared")), conflict_of_interest_note: fd.get("coi_note") || "" });
          state.workspace = res.workspace;
          closeModal();
          renderAll();
          showToast(`Saved ${res.decision.id}. The status of every hypothesis at this moment is kept with it.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function downloadDecisionBrief() {
    const ws = state.workspace || {};
    const rows = decideRows();
    const last = (reviewsOf().decisions || []).slice(-1)[0];
    const claims = new Map((ws.claims || []).map((c) => [c.id, c]));
    const L = [`# Decision brief: ${(ws.active_space && ws.active_space.name) || "project"}`, "", `Made with Claimthinking on ${new Date().toISOString().slice(0, 10)}.`, ""];
    if (last) L.push(`## Last decision (${last.id}, ${String(last.decided_at).slice(0, 10)})`, "", `**Question:** ${last.question}`, "", `**Decision:** ${last.decision}`, "", ...(last.rationale ? [`**Why:** ${last.rationale}`, ""] : []), ...(last.open_risks ? [`**Open risks:** ${last.open_risks}`, ""] : []), ...(last.next_steps ? [`**Next steps:** ${last.next_steps}`, ""] : []));
    L.push("## Verified evidence", "", "Quotes found word for word on the cited page by code.", "");
    rows.forEach(({ h }) => {
      L.push(`### ${h.id} · ${h.title} (${h.status})`, "", h.statement, "", `Proven wrong if: ${h.falsification_criterion || "(not stated)"}`, "");
      [["for", h.supporting_claims], ["against", h.contradicting_claims]].forEach(([rel, ids]) => (ids || []).forEach((id) => {
        const c = claims.get(id);
        if (c && c.verified) L.push(`- ${rel}: “${c.quote}” (${c.source}, p. ${c.page || 1}, ${c.id})`);
      }));
      L.push("");
    });
    L.push("## Opinions and AI synthesis (not evidence)", "");
    rows.forEach(({ h, f }) => {
      f.views.forEach((v) => L.push(`- ${h.id}, ${v.reviewer}: ${VERDICT_TEXT[v.verdict] || "comment"}${v.comment ? ` — ${v.comment}` : ""}`));
      f.challenges.slice(0, 1).forEach((c) => (c.points || []).forEach((p) => L.push(`- ${h.id}, AI (${c.model}) · ${POINT_TEXT[p.kind] || p.kind}: ${p.text}`)));
    });
    L.push("", "## Still open", "", ...decideOpenPoints(rows).map((o) => `- ${o.hid}: ${o.text}`), "");
    const mcda = mcdaList();
    if (mcda.length) {
      L.push("## Weighted comparison (MCDA)", "");
      mcda.forEach((m) => {
        const lock = m.criteria_lock || {};
        const sens = (m.analysis && m.analysis.sensitivity) || {};
        L.push(`### ${m.id} · ${m.title}`, "");
        L.push(`Criteria lock: ${lock.locked ? `locked (${lock.locked_at}, SHA-256 ${String(lock.criteria_sha256 || "").slice(0, 12)}…)` : "unlocked"} · Stability: ${sens.overall_stability || "unknown"}`);
        if ((m.weight_history || []).length) L.push(`Post-lock weight edits: ${m.weight_history.length}`);
        ((m.analysis && m.analysis.topsis && m.analysis.topsis.ranking) || []).forEach((r) => {
          L.push(`- #${r.rank} ${r.option_id}: TOPSIS ${r.closeness_coefficient.toFixed(3)}`);
        });
        L.push("");
      });
    }
    const cbas = cbaList();
    if (cbas.length) {
      L.push("## Cost-benefit analysis (CBA)", "");
      cbas.forEach((c) => {
        const an = c.analysis || {};
        L.push(`### ${c.id} · ${c.title} (${an.currency}, ${an.horizon_years} yrs, discount ${(Number(an.discount_rate || 0) * 100).toFixed(1)}%)`, "");
        (an.options || []).forEach((o) => {
          const s = o.scenarios || {};
          L.push(`- **${o.label}**: TCO ${s.base.pv_cost} · Base NPV ${s.base.npv} (worst–best ${s.worst.npv} to ${s.best.npv}) · P(NPV>0) ${o.monte_carlo.prob_positive_npv}% · Verified quotes ${o.evidence.verified_share_pct}%`);
        });
        (an.findings || []).forEach((f) => L.push(`  - [${f.severity}] ${f.code}: ${f.message}`));
        L.push("");
      });
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([L.join("\n")], { type: "text/markdown" }));
    a.download = `decision-brief-${spaceId()}.md`;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    showToast(`Downloaded ${a.download}. Private items are included: check it before you share it.`, "info");
  }
  function bindReviewControls() {
    if (!$("reviewInviteBtn")) return;
    $("reviewInviteBtn").addEventListener("click", () => openInviteDialog([]));
    $("reviewImportInput").addEventListener("change", (e) => { importReviewAnswers(e.target.files[0]); e.target.value = ""; });
    const drop = $("reviewDrop");
    drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("is-over"); });
    drop.addEventListener("dragleave", () => drop.classList.remove("is-over"));
    drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("is-over"); importReviewAnswers(e.dataTransfer.files[0]); });
    $("challengeRunBtn").addEventListener("click", (e) => runChallenge($("challengeHypSelect").value, e.currentTarget));
    $("decideRecordBtn").addEventListener("click", openDecisionDialog);
    $("decideDownloadBtn").addEventListener("click", downloadDecisionBrief);
    if ($("mcdaNewBtn")) $("mcdaNewBtn").addEventListener("click", () => openMcdaEditorDialog(null));
    if ($("cbaNewBtn")) $("cbaNewBtn").addEventListener("click", () => openCbaEditorDialog(null));
    if ($("govDissentBtn")) $("govDissentBtn").addEventListener("click", () => openDissentDialog());
    if ($("govDebtBtn")) $("govDebtBtn").addEventListener("click", () => openDebtDialog(null));
    if ($("govDossierBtn")) $("govDossierBtn").addEventListener("click", () => downloadBoardDossier());
    if ($("gameQuickBtn")) $("gameQuickBtn").addEventListener("click", () => openGameQuickDialog());
    if ($("gameNewBtn")) $("gameNewBtn").addEventListener("click", () => openGameEditorDialog());
    if ($("voteNewBtn")) $("voteNewBtn").addEventListener("click", () => openVoteEditorDialog());
    if ($("calNewBtn")) $("calNewBtn").addEventListener("click", () => openForecastDialog());
    if ($("triageNewBtn")) $("triageNewBtn").addEventListener("click", () => openTriageDialog());
    if ($("playbookEditBtn")) $("playbookEditBtn").addEventListener("click", () => openPlaybookDialog());
  }

  // ------------------------------------------------------------------ CT-B106 / CT-B107 Governance
  function govOf() {
    return (state.workspace && state.workspace.governance) || { local_only: true, debt: [], dissents: [], bjr: null, ai_provenance: null };
  }
  function renderDecideGovernance() {
    const body = $("decideGovBody");
    const badge = $("govStatusBadge");
    if (!body || !badge) return;
    const hideBtns = (hide) => {
      ["govDissentBtn", "govDebtBtn", "govDossierBtn"].forEach((id) => {
        const el = $(id);
        if (el) el.classList.toggle("hidden", hide);
      });
    };
    const gov = govOf();
    if (state.isSnapshot || gov.local_only) {
      badge.className = "badge badge-muted";
      badge.textContent = "Local only";
      hideBtns(true);
      body.innerHTML = `<p class="muted">Board governance and decision debt are kept only in the app on your own computer.</p>`;
      return;
    }
    hideBtns(false);
    const bjr = gov.bjr || { passed_count: 0, total_checks: 7, ready: false, errors: 0, warnings: 0, checks: [], info_notes: [], disclaimer: "" };
    const debt = gov.debt || [];
    const dissents = gov.dissents || [];
    const aiProv = gov.ai_provenance || {};

    badge.className = bjr.errors ? "badge badge-danger" : (bjr.warnings ? "badge badge-warn" : "badge badge-success");
    badge.textContent = `BJR ${bjr.passed_count}/${bjr.total_checks}`;

    body.innerHTML = `
      <p class="muted" style="margin:0;">${bjr.ready ? "Nothing essential is missing." : `Still missing before the decision: ${bjr.errors}`}</p>
      <details class="learn-more">
        <summary>BJR checklist (${bjr.passed_count}/${bjr.total_checks}) &amp; <span class="term" data-term="eu-ai-act">EU AI Act Art. 50</span> provenance</summary>
        <div class="table-scroll"><table class="gov-check-table">
          <thead><tr><th>Check</th><th>Status</th><th>Detail</th></tr></thead>
          <tbody>${(bjr.checks || []).map((c) => `<tr>
            <td title="${esc(c.code)}">${esc(c.label)}</td>
            <td><span class="badge ${c.passed ? "badge-success" : (c.severity === "error" ? "badge-danger" : "badge-warn")}">${c.passed ? "Pass" : esc(c.severity)}</span></td>
            <td>${esc(c.detail)}</td></tr>`).join("")}</tbody>
        </table></div>
        ${(bjr.info_notes || []).map((n) => `<div class="decide-alert"><strong>${esc(n.code)}:</strong> ${esc(n.message)}</div>`).join("")}
        <p class="muted">${esc(bjr.disclaimer || "")}</p>
        <p class="muted"><strong>EU AI Act Art. 50:</strong> ${esc(aiProv.processing_place || "local")} · ${aiProv.verified_quote_count || 0}/${aiProv.total_quote_count || 0} quotes verified by code · models: ${esc((aiProv.models_used || []).join(", ") || "none")}.</p>
      </details>
      <details class="learn-more">
        <summary><span class="term" data-term="dissent">Dissenting opinions</span> (${dissents.length})</summary>
        ${dissents.length ? `<div class="gov-list">${dissents.map((d) => `<div class="gov-item">
          <div class="gov-item-head">
            <div><strong>${esc(d.id)}</strong> · ${esc(d.author)}${d.role ? ` (${esc(d.role)})` : ""} — ${esc(d.summary)}</div>
            <div class="mcda-actions">
              <span class="badge ${d.integrity_ok ? "badge-success" : "badge-danger"}">${d.integrity_ok ? "SHA-256 OK" : "Hash mismatch"}</span>
              <span class="badge ${d.status === "open" ? "badge-warn" : (d.status === "overridden" ? "badge-danger" : "badge-success")}">${esc(d.status)}</span>
              ${d.status === "open" ? `<button type="button" class="btn btn-secondary btn-sm" data-dis-resolve="${esc(d.id)}">Resolve…</button>` : ""}
            </div>
          </div>
          ${d.rationale ? `<div class="muted">${esc(d.rationale)}</div>` : ""}
          ${d.resolution && d.resolution.action ? `<div class="decide-alert"><strong>${esc(d.resolution.action)}</strong> by ${esc(d.resolution.decided_by)}: ${esc(d.resolution.override_reason || "(no reason)")}</div>` : ""}
        </div>`).join("")}</div>` : `<p class="muted">No dissenting opinions recorded yet.</p>`}
      </details>
      <details class="learn-more">
        <summary><span class="term" data-term="decision-debt">Open decisions &amp; delay cost</span> (${debt.length})</summary>
        ${debt.length ? `<div class="gov-list">${debt.map((d) => `<div class="gov-item">
          <div class="gov-item-head">
            <div><strong>${esc(d.id)}</strong> · ${esc(d.question)} <span class="muted">(${esc(d.owner)} · due ${esc(d.due_date)})</span></div>
            <div class="mcda-actions">
              ${d.is_overdue ? `<span class="badge badge-danger">${d.days_overdue}d overdue · ${fmtMoney(d.estimated_delay_cost, d.currency)}</span>` : `<span class="badge badge-muted">${esc(d.status)}</span>`}
              ${d.status !== "decided" ? `<button type="button" class="btn btn-secondary btn-sm" data-debt-defer="${esc(d.id)}">Defer…</button>` : ""}
            </div>
          </div>
          ${(d.deferral_history || []).length ? `<div class="muted">Deferred ${d.deferral_count}×: ${d.deferral_history.map((h) => `${esc(h.previous_due_date)} → ${esc(h.new_due_date)} (${esc(h.reason)})`).join("; ")}</div>` : ""}
        </div>`).join("")}</div>` : `<p class="muted">No open decisions tracked yet.</p>`}
      </details>
    `;
    body.querySelectorAll("[data-dis-resolve]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = dissents.find((x) => x.id === btn.dataset.disResolve);
        if (d) openResolveDissentDialog(d);
      });
    });
    body.querySelectorAll("[data-debt-defer]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = debt.find((x) => x.id === btn.dataset.debtDefer);
        if (d) openDeferDialog(d);
      });
    });
  }
  function openDissentDialog() {
    if (state.isSnapshot) return;
    openModal("Record dissenting opinion", `
      <form id="dissentForm" class="form-stack">
        <label class="field"><span>Summary</span><input type="text" name="summary" required maxlength="300" placeholder="e.g., Security audit risk not addressed" /></label>
        <label class="field"><span>Author</span><input type="text" name="author" required maxlength="120" value="${esc(me())}" /></label>
        <label class="field"><span>Role <span class="muted">(optional)</span></span><input type="text" name="role" maxlength="120" placeholder="e.g., Head of Engineering" /></label>
        <label class="field"><span>Target ID <span class="muted">(optional, e.g. H-001 or MCDA-001)</span></span><input type="text" name="target_id" maxlength="64" /></label>
        <label class="field"><span>Evidence / Claim IDs <span class="muted">(optional, comma-separated)</span></span><input type="text" name="claim_ids" maxlength="200" placeholder="e.g., C-001, C-004" /></label>
        <label class="field"><span>Rationale</span><textarea name="rationale" rows="3" maxlength="3000"></textarea></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-gov-cancel>Cancel</button><button type="submit" class="btn btn-primary">Record objection</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#dissentForm");
    form.querySelector("[data-gov-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Recording…", async () => {
        try {
          const res = await apiPost("/api/governance/dissent/add", {
            space_id: spaceId(), researcher: me(),
            summary: fd.get("summary"), author: fd.get("author"), role: fd.get("role"),
            target_id: fd.get("target_id"), claim_ids: fd.get("claim_ids"), rationale: fd.get("rationale"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Recorded ${res.dissent.id} with SHA-256 fingerprint.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openResolveDissentDialog(d) {
    openModal(`Resolve ${d.id}`, `
      <form id="resolveDissentForm" class="form-stack">
        <p class="muted">${esc(d.author)}: ${esc(d.summary)}</p>
        <label class="field"><span>Resolution</span>
          <select name="action">
            <option value="addressed">Addressed (mitigated)</option>
            <option value="overridden">Overridden (requires written reason)</option>
          </select>
        </label>
        <label class="field"><span>Reason / override justification</span><textarea name="override_reason" rows="3" maxlength="3000" placeholder="Required when overriding a documented objection"></textarea></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-gov-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save resolution</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#resolveDissentForm");
    form.querySelector("[data-gov-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/governance/dissent/resolve", {
            space_id: spaceId(), researcher: me(), id: d.id,
            action: fd.get("action"), override_reason: fd.get("override_reason"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Updated ${d.id}. Original objection hash remains intact.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openDebtDialog(existing = null) {
    if (state.isSnapshot) return;
    const defDue = new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10);
    openModal(existing ? `Edit ${existing.id}` : "Track open decision", `
      <form id="debtForm" class="form-stack">
        <label class="field"><span>Open decision question</span><input type="text" name="question" required maxlength="300" value="${esc(existing ? existing.question : "")}" placeholder="e.g., Approve 2027 supplier switch?" /></label>
        <label class="field"><span>Owner</span><input type="text" name="owner" required maxlength="120" value="${esc(existing ? existing.owner : me())}" /></label>
        <label class="field"><span>Due date</span><input type="date" name="due_date" required value="${esc(existing ? existing.due_date : defDue)}" /></label>
        <label class="field"><span>Estimated weekly delay cost (EUR)</span><input type="number" name="weekly_delay_cost" min="0" step="any" value="${existing ? existing.weekly_delay_cost : 0}" /></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-gov-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#debtForm");
    form.querySelector("[data-gov-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/governance/debt/save", {
            space_id: spaceId(), researcher: me(), id: existing ? existing.id : "",
            question: fd.get("question"), owner: fd.get("owner"), due_date: fd.get("due_date"),
            weekly_delay_cost: Number(fd.get("weekly_delay_cost") || 0),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Tracking ${res.debt.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openDeferDialog(d) {
    openModal(`Defer ${d.id}`, `
      <form id="deferForm" class="form-stack">
        <p class="muted">${esc(d.question)} (currently due ${esc(d.due_date)})</p>
        <label class="field"><span>New due date</span><input type="date" name="new_due_date" required value="${esc(d.due_date)}" /></label>
        <label class="field"><span>Reason for deferring</span><textarea name="reason" rows="3" required maxlength="3000" placeholder="Required — stored permanently in the deferral log"></textarea></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-gov-cancel>Cancel</button><button type="submit" class="btn btn-primary">Record deferral</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#deferForm");
    form.querySelector("[data-gov-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/governance/debt/defer", {
            space_id: spaceId(), researcher: me(), id: d.id,
            new_due_date: fd.get("new_due_date"), reason: fd.get("reason"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Deferred ${d.id} with recorded reason.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function downloadBoardDossier() {
    if (state.isSnapshot) { showToast("Board dossiers are generated locally on your computer.", "info"); return; }
    const lang = currentLang();
    window.location.href = `/api/governance/dossier?space=${encodeURIComponent(spaceId())}&lang=${encodeURIComponent(lang)}`;
    showToast(lang === "de" ? "Vorstands-Dossier (HTML + SHA-256) wird geladen." : "Downloading Board Decision Dossier (HTML + SHA-256). Check classification before sharing.", "info");
  }

  // ------------------------------------------------------------------ CT-B108 Game Theory & Strategic Models
  function gameAnalyses() {
    return (state.workspace && Array.isArray(state.workspace.game_theory)) ? state.workspace.game_theory : [];
  }
  function renderDecideGameTheory() {
    const body = $("decideGameBody");
    const badge = $("gameStatusBadge");
    if (!body || !badge) return;
    const hideBtns = (hide) => {
      ["gameQuickBtn", "gameNewBtn"].forEach((id) => {
        const el = $(id);
        if (el) el.classList.toggle("hidden", hide);
      });
    };
    const items = gameAnalyses();
    hideBtns(Boolean(state.isSnapshot));
    if (!items.length) {
      badge.className = "badge badge-muted";
      badge.textContent = "None yet";
      body.innerHTML = `<p class="muted" style="margin:0;">${state.isSnapshot ? "No public strategic checks in this snapshot." : "No strategic checks saved yet."}</p>`;
      return;
    }
    const highRisk = items.filter((g) => g.evaluation && g.evaluation.implementation_risk === "high").length;
    badge.className = highRisk ? "badge badge-danger" : "badge badge-success";
    badge.textContent = `${items.length} saved`;
    body.innerHTML = items.map((g) => {
      const ev = g.evaluation || {};
      let summary = "";
      if (g.kind === "principal_agent" && !ev.error) {
        const divCount = (ev.divergent_agents || []).length;
        const vetoCount = (ev.veto_risks || []).length;
        summary = `Org top choice: <strong>${esc(ev.best_org_option_name || "")}</strong> · Risk: <span class="badge ${ev.implementation_risk === "high" ? "badge-danger" : (ev.implementation_risk === "medium" ? "badge-warn" : "badge-success")}">${esc(ev.implementation_risk || "low")}</span> · ${divCount} divergent, ${vetoCount} veto risk(s).`;
      } else if (g.kind === "optimal_stopping" && !ev.error) {
        summary = `Explore first <strong>${ev.explore_count}/${ev.total_candidates}</strong> (${Math.round((ev.explore_ratio || 0) * 100)}%) · Success odds: ${Math.round((ev.success_probability || 0) * 100)}%.`;
      } else if (g.kind === "deep_uncertainty" && !ev.error) {
        const w = ev.winners || {};
        summary = `Wald Maximin: <strong>${esc(w.wald_maximin || "-")}</strong> · Minimax Regret: <strong>${esc(w.savage_minimax_regret || "-")}</strong> · Hurwicz: <strong>${esc(w.hurwicz || "-")}</strong>.`;
      } else if (ev.error) {
        summary = `<span class="badge badge-danger">${esc(ev.error)}</span>`;
      } else {
        summary = `Model: <code>${esc(g.kind)}</code>`;
      }
      const findingsHtml = (ev.findings || []).map((f) =>
        `<div class="decide-alert"><strong>${esc(f.code)}:</strong> ${esc(f.message)}</div>`
      ).join("");
      const deleteBtn = state.isSnapshot ? "" : `<button type="button" class="btn btn-ghost btn-sm" data-gt-del="${esc(g.id)}">Delete</button>`;
      return `<details class="learn-more">
        <summary><strong>${esc(g.id)}</strong> · ${esc(g.title)} <span class="badge badge-muted">${esc(g.tlp || "TLP:RED")}</span></summary>
        <p>${summary}</p>
        ${g.notes ? `<p class="muted">${esc(g.notes)}</p>` : ""}
        ${findingsHtml}
        ${deleteBtn ? `<div class="form-actions">${deleteBtn}</div>` : ""}
      </details>`;
    }).join("");
    body.querySelectorAll("[data-gt-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.gtDel;
        await runBusy(btn, "Deleting…", async () => {
          try {
            const res = await apiPost("/api/gametheory/delete", { space_id: spaceId(), id });
            state.workspace = res.workspace;
            renderDecideView();
            showToast(`Deleted ${id}.`, "info");
          } catch (err) { showToast(err.message, "error"); }
        });
      });
    });
  }
  function openGameEditorDialog() {
    if (state.isSnapshot) return;
    openModal("New principal-agent check", `
      <form id="gamePaForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" name="title" required maxlength="200" placeholder="e.g., Supplier switch — incentive &amp; veto check" /></label>
        <label class="field"><span>Option A name</span><input type="text" name="opt_a" required value="Option A" /></label>
        <label class="field"><span>Option B name</span><input type="text" name="opt_b" required value="Option B" /></label>
        <label class="field"><span>Stakeholders (one per line: Name | Principal? yes/no | Veto? yes/no | Payoff A | Payoff B | Status quo)</span>
          <textarea name="rows" rows="4" required>Executive Board | yes | no | 8 | 3 | 0
Department Lead | no | yes | -1 | 6 | 1
Controlling | yes | no | 5 | 4 | 0</textarea>
        </label>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            <option value="TLP:RED">TLP:RED (private, local only)</option>
            <option value="TLP:AMBER">TLP:AMBER (team/lab)</option>
            <option value="TLP:CLEAR">TLP:CLEAR (public/demo)</option>
          </select>
        </label>
        <label class="field"><span>Notes <span class="muted">(optional mitigation plan)</span></span><textarea name="notes" rows="2" maxlength="2000"></textarea></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-gt-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save strategic check</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#gamePaForm");
    form.querySelector("[data-gt-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const optA = String(fd.get("opt_a") || "Option A").trim();
      const optB = String(fd.get("opt_b") || "Option B").trim();
      const stakeholders = [];
      const payoffs = {};
      String(fd.get("rows") || "").split("\n").map((l) => l.trim()).filter(Boolean).forEach((line, idx) => {
        const parts = line.split("|").map((p) => p.trim());
        const sid = `s${idx + 1}`;
        stakeholders.push({
          id: sid,
          name: parts[0] || `Stakeholder ${idx + 1}`,
          is_principal: (parts[1] || "").toLowerCase().startsWith("y"),
          has_veto: (parts[2] || "").toLowerCase().startsWith("y"),
          status_quo_payoff: Number(parts[5] || 0),
        });
        payoffs[sid] = { opt_a: Number(parts[3] || 0), opt_b: Number(parts[4] || 0) };
      });
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/gametheory/save", {
            space_id: spaceId(), researcher: me(),
            title: fd.get("title"), kind: "principal_agent", tlp: fd.get("tlp"), notes: fd.get("notes"),
            params: { options: [{ id: "opt_a", name: optA }, { id: "opt_b", name: optB }], stakeholders, payoffs },
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Saved ${res.analysis.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openGameQuickDialog() {
    if (state.isSnapshot) return;
    openModal("Optimal stopping & deep uncertainty", `
      <form id="gameQuickForm" class="form-stack">
        <label class="field"><span>Calculator</span>
          <select name="kind" id="gameQuickKind">
            <option value="optimal_stopping">Optimal stopping (37% / exact harmonic rule)</option>
            <option value="deep_uncertainty">Deep uncertainty (Wald Maximin &amp; Savage Minimax Regret)</option>
          </select>
        </label>
        <div id="gameQuickStopFields">
          <label class="field"><span>Total candidates (N)</span><input type="number" name="total_candidates" min="1" max="10000" value="12" /></label>
          <label class="field"><span>Already reviewed</span><input type="number" name="explored_so_far" min="0" max="10000" value="2" /></label>
          <label class="field"><span>Best score seen so far <span class="muted">(optional)</span></span><input type="number" name="best_observed_score" step="any" placeholder="e.g., 7.5" /></label>
        </div>
        <div id="gameQuickUncFields" class="hidden">
          <label class="field"><span>Future states (comma-separated)</span><input type="text" name="states" value="Boom, Base, Recession" /></label>
          <label class="field"><span>Options (one per line: Name | state payoffs comma-separated)</span>
            <textarea name="opt_rows" rows="3">Expand | 100, 40, -30
Pilot | 55, 35, 5
Hold | 10, 10, 10</textarea>
          </label>
          <label class="field"><span>Hurwicz optimism (0 = pessimistic, 1 = optimistic)</span><input type="number" name="hurwicz_alpha" min="0" max="1" step="0.1" value="0.5" /></label>
        </div>
        <div id="gameQuickResult" class="muted"></div>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-gt-cancel>Close</button>
          <button type="button" class="btn btn-secondary" id="gameQuickSaveBtn">Save to project</button>
          <button type="submit" class="btn btn-primary">Calculate</button>
        </div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#gameQuickForm");
    const kindSel = form.querySelector("#gameQuickKind");
    const stopBox = form.querySelector("#gameQuickStopFields");
    const uncBox = form.querySelector("#gameQuickUncFields");
    const outBox = form.querySelector("#gameQuickResult");
    kindSel.addEventListener("change", () => {
      const isStop = kindSel.value === "optimal_stopping";
      stopBox.classList.toggle("hidden", !isStop);
      uncBox.classList.toggle("hidden", isStop);
      outBox.innerHTML = "";
    });
    const buildPayload = () => {
      const fd = new FormData(form);
      const kind = String(fd.get("kind"));
      if (kind === "optimal_stopping") {
        const bestRaw = String(fd.get("best_observed_score") || "").trim();
        return {
          kind,
          title: `Optimal stopping (N=${fd.get("total_candidates")})`,
          params: {
            total_candidates: Number(fd.get("total_candidates") || 1),
            explored_so_far: Number(fd.get("explored_so_far") || 0),
            best_observed_score: bestRaw === "" ? null : Number(bestRaw),
          },
        };
      }
      const states = String(fd.get("states") || "").split(",").map((s) => s.trim()).filter(Boolean).map((name, i) => ({ id: `st_${i + 1}`, name }));
      const options = [];
      const payoffs = {};
      String(fd.get("opt_rows") || "").split("\n").map((l) => l.trim()).filter(Boolean).forEach((line, i) => {
        const [name, valsRaw] = line.split("|").map((p) => p.trim());
        const oid = name || `opt_${i + 1}`;
        options.push({ id: oid, name: oid });
        const vals = String(valsRaw || "").split(",").map((v) => Number(v.trim() || 0));
        payoffs[oid] = {};
        states.forEach((st, j) => { payoffs[oid][st.id] = Number.isFinite(vals[j]) ? vals[j] : 0; });
      });
      return {
        kind,
        title: "Deep uncertainty comparison",
        params: { options, states, payoffs, hurwicz_alpha: Number(fd.get("hurwicz_alpha") || 0.5) },
      };
    };
    form.querySelector("[data-gt-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const payload = buildPayload();
      await runBusy(form.querySelector("button[type=submit]"), "Calculating…", async () => {
        try {
          const res = await apiPost("/api/gametheory/evaluate", { space_id: spaceId(), kind: payload.kind, params: payload.params });
          const r = res.evaluation || {};
          if (payload.kind === "optimal_stopping") {
            outBox.innerHTML = `<div class="decide-alert"><strong>Explore first ${r.explore_count} of ${r.total_candidates}</strong> (${Math.round((r.explore_ratio || 0) * 100)}%, success odds ${Math.round((r.success_probability || 0) * 100)}%).<br/>${esc(r.recommendation || "")}</div>`;
          } else {
            const w = r.winners || {};
            outBox.innerHTML = `<div class="decide-alert"><strong>Wald Maximin:</strong> ${esc(w.wald_maximin || "-")} · <strong>Savage Minimax Regret:</strong> ${esc(w.savage_minimax_regret || "-")} · <strong>Laplace:</strong> ${esc(w.laplace || "-")} · <strong>Hurwicz:</strong> ${esc(w.hurwicz || "-")}</div>`;
          }
        } catch (err) { outBox.textContent = err.message; }
      });
    });
    form.querySelector("#gameQuickSaveBtn").addEventListener("click", async (ev) => {
      const payload = buildPayload();
      await runBusy(ev.currentTarget, "Saving…", async () => {
        try {
          const res = await apiPost("/api/gametheory/save", { space_id: spaceId(), researcher: me(), tlp: "TLP:RED", ...payload });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Saved ${res.analysis.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }

  // ------------------------------------------------------------------ CT-B109 Committee Voting & Forecast Calibration
  function votesList() {
    return (state.workspace && Array.isArray(state.workspace.voting)) ? state.workspace.voting : [];
  }
  function calibrationData() {
    return (state.workspace && state.workspace.calibration) || { forecasts: [], open_count: 0, resolved_count: 0, brier: null, ece: null, platt: null };
  }
  function renderDecideVoteCal() {
    const body = $("decideVoteCalBody");
    const badge = $("voteCalStatusBadge");
    if (!body || !badge) return;
    const hideBtns = (hide) => {
      ["voteNewBtn", "calNewBtn"].forEach((id) => {
        const el = $(id);
        if (el) el.classList.toggle("hidden", hide);
      });
    };
    hideBtns(Boolean(state.isSnapshot));
    const votes = votesList();
    const cal = calibrationData();
    const forecasts = cal.forecasts || [];
    if (!votes.length && !forecasts.length) {
      badge.className = "badge badge-muted";
      badge.textContent = "None yet";
      body.innerHTML = `<p class="muted" style="margin:0;">${state.isSnapshot ? "No public votes or forecasts in this snapshot." : "No committee votes or forecasts recorded yet."}</p>`;
      return;
    }
    const alerts = votes.reduce((n, v) => n + ((v.evaluation && v.evaluation.findings) ? v.evaluation.findings.length : 0), 0);
    badge.className = alerts ? "badge badge-warn" : "badge badge-success";
    badge.textContent = `${votes.length} vote${votes.length === 1 ? "" : "s"} · ${forecasts.length} forecast${forecasts.length === 1 ? "" : "s"}`;

    const votesHtml = votes.length ? votes.map((v) => {
      const ev = v.evaluation || {};
      const findings = (ev.findings || []).map((f) => `<div class="decide-alert"><strong>${esc(f.code)}:</strong> ${esc(f.message)}</div>`).join("");
      const delBtn = state.isSnapshot ? "" : `<div class="form-actions"><button type="button" class="btn btn-ghost btn-sm" data-vote-del="${esc(v.id)}">Delete</button></div>`;
      const condNote = v.method === "ranked"
        ? ` · <span class="term" data-term="condorcet">Condorcet</span>: <strong>${esc(ev.condorcet_winner || "cycle / none")}</strong>`
        : "";
      return `<div class="gov-item">
        <div class="gov-item-head">
          <div><strong>${esc(v.id)}</strong> · ${esc(v.title)} <span class="badge badge-muted">${esc(v.method)}</span> <span class="badge badge-muted">${esc(v.tlp || "TLP:RED")}</span></div>
          <div>Winner: <strong>${esc(ev.winner || "-")}</strong>${condNote}</div>
        </div>
        ${v.notes ? `<div class="muted">${esc(v.notes)}</div>` : ""}
        ${findings}
        ${delBtn}
      </div>`;
    }).join("") : `<p class="muted">No committee votes recorded yet.</p>`;

    const brier = cal.brier || { brierScore: 0, reliability: 0, resolution: 0, uncertainty: 0 };
    const ece = cal.ece || { ece: 0, n: 0, interpretation: "well_calibrated" };
    const calSummary = cal.resolved_count
      ? `<p class="muted"><span class="term" data-term="brier-score">Brier</span>: <strong>${brier.brierScore}</strong> · ECE: <strong>${ece.ece}</strong> (${esc(ece.interpretation.replace(/_/g, " "))}) · ${cal.resolved_count} resolved, ${cal.open_count} open.</p>`
      : `<p class="muted">${cal.open_count} open forecast${cal.open_count === 1 ? "" : "s"}; resolve predictions to compute Brier score and ECE.</p>`;
    const fcHtml = forecasts.length ? forecasts.map((f) => {
      const pct = Math.round((Number(f.probability) || 0) * 100);
      const statusBadge = f.status === "resolved"
        ? `<span class="badge ${f.actual_outcome ? "badge-success" : "badge-danger"}">Outcome: ${f.actual_outcome ? "Yes" : "No"}</span>`
        : `<span class="badge badge-warn">Open</span>`;
      const actions = state.isSnapshot ? "" : `
        ${f.status !== "resolved" ? `<button type="button" class="btn btn-secondary btn-sm" data-cal-resolve="${esc(f.id)}">Resolve…</button>` : ""}
        <button type="button" class="btn btn-ghost btn-sm" data-cal-del="${esc(f.id)}">Delete</button>`;
      return `<div class="gov-item">
        <div class="gov-item-head">
          <div><strong>${esc(f.id)}</strong> · ${esc(f.statement)} <span class="badge badge-muted">${pct}%</span></div>
          <div class="mcda-actions">${statusBadge}${actions}</div>
        </div>
        ${f.due_date ? `<div class="muted">Due ${esc(f.due_date)}${f.target_id ? ` · ${esc(f.target_id)}` : ""}</div>` : ""}
        ${f.resolution_note ? `<div class="muted">${esc(f.resolution_note)}</div>` : ""}
      </div>`;
    }).join("") : `<p class="muted">No forecasts tracked yet.</p>`;

    body.innerHTML = `
      <details class="learn-more">
        <summary>Committee votes (${votes.length}) · <span class="term" data-term="irv">IRV</span>, <span class="term" data-term="condorcet">Condorcet</span>, approval &amp; weighted</summary>
        <div class="gov-list">${votesHtml}</div>
      </details>
      <details class="learn-more">
        <summary><span class="term" data-term="brier-score">Forecast calibration</span> (${forecasts.length})</summary>
        ${calSummary}
        <div class="gov-list">${fcHtml}</div>
      </details>
    `;
    body.querySelectorAll("[data-vote-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.voteDel;
        await runBusy(btn, "Deleting…", async () => {
          try {
            const res = await apiPost("/api/voting/delete", { space_id: spaceId(), id });
            state.workspace = res.workspace;
            renderDecideView();
            showToast(`Deleted ${id}.`, "info");
          } catch (err) { showToast(err.message, "error"); }
        });
      });
    });
    body.querySelectorAll("[data-cal-resolve]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const f = forecasts.find((x) => x.id === btn.dataset.calResolve);
        if (f) openResolveForecastDialog(f);
      });
    });
    body.querySelectorAll("[data-cal-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.calDel;
        await runBusy(btn, "Deleting…", async () => {
          try {
            const res = await apiPost("/api/calibration/delete", { space_id: spaceId(), id });
            state.workspace = res.workspace;
            renderDecideView();
            showToast(`Deleted ${id}.`, "info");
          } catch (err) { showToast(err.message, "error"); }
        });
      });
    });
  }
  function openVoteEditorDialog() {
    if (state.isSnapshot) return;
    openModal("New committee vote", `
      <form id="voteForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" name="title" required maxlength="200" placeholder="e.g., Board selection for Q1 supplier" /></label>
        <label class="field"><span>Method</span>
          <select name="method" id="voteMethodSel">
            <option value="ranked">Ranked (IRV + Condorcet cycle check)</option>
            <option value="approval">Approval (pick any acceptable options)</option>
            <option value="weighted">Weighted (distribute 100 points)</option>
          </select>
        </label>
        <label class="field"><span>Options (comma-separated)</span><input type="text" name="options" required value="Option A, Option B, Option C" /></label>
        <label class="field"><span id="voteBallotsLabel">Ballots (one per line: Voter | Option A > Option B > Option C)</span>
          <textarea name="ballots" rows="4" required>Member 1 | Option A > Option B > Option C
Member 2 | Option B > Option A > Option C
Member 3 | Option C > Option B > Option A</textarea>
        </label>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            <option value="TLP:RED">TLP:RED (private, local only)</option>
            <option value="TLP:AMBER">TLP:AMBER (team/lab)</option>
            <option value="TLP:CLEAR">TLP:CLEAR (public/demo)</option>
          </select>
        </label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-vc-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save vote</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#voteForm");
    const methodSel = form.querySelector("#voteMethodSel");
    const labelEl = form.querySelector("#voteBallotsLabel");
    methodSel.addEventListener("change", () => {
      if (methodSel.value === "ranked") labelEl.textContent = "Ballots (one per line: Voter | Option A > Option B > Option C)";
      else if (methodSel.value === "approval") labelEl.textContent = "Ballots (one per line: Voter | Option A, Option B)";
      else labelEl.textContent = "Ballots (one per line: Voter | Option A=50, Option B=30, Option C=20)";
    });
    form.querySelector("[data-vc-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const method = String(fd.get("method"));
      const optionIds = String(fd.get("options") || "").split(",").map((s) => s.trim()).filter(Boolean);
      const lines = String(fd.get("ballots") || "").split("\n").map((l) => l.trim()).filter(Boolean);
      const ballots = lines.map((line, i) => {
        const [voterRaw, specRaw] = line.split("|").map((p) => p.trim());
        const participantId = voterRaw || `Member ${i + 1}`;
        const spec = specRaw || "";
        if (method === "ranked") {
          return { participantId, rankings: spec.split(">").map((o) => o.trim()).filter(Boolean).map((optionId, idx) => ({ optionId, rank: idx + 1 })) };
        }
        if (method === "approval") {
          return { participantId, approvedOptionIds: spec.split(",").map((o) => o.trim()).filter(Boolean) };
        }
        return {
          participantId,
          allocations: spec.split(",").map((p) => p.trim()).filter(Boolean).map((pair) => {
            const [optionId, pts] = pair.split("=").map((x) => x.trim());
            return { optionId, points: Number(pts || 0) };
          }),
        };
      });
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/voting/save", {
            space_id: spaceId(), researcher: me(), title: fd.get("title"),
            method, option_ids: optionIds, point_budget: 100, ballots, tlp: fd.get("tlp"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Saved ${res.vote.id}. Winner: ${res.vote.evaluation.winner || "-"}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openForecastDialog() {
    if (state.isSnapshot) return;
    const defDue = new Date(Date.now() + 90 * 86400000).toISOString().slice(0, 10);
    openModal("Track a forecast", `
      <form id="calForm" class="form-stack">
        <label class="field"><span>Testable forecast statement</span><input type="text" name="statement" required maxlength="400" placeholder="e.g., Phase 1 launches on or before June 30" /></label>
        <label class="field"><span>Estimated probability (%)</span><input type="number" name="probability_pct" min="0" max="100" step="1" required value="70" /></label>
        <label class="field"><span>Due date</span><input type="date" name="due_date" value="${esc(defDue)}" /></label>
        <label class="field"><span>Linked record ID <span class="muted">(optional, e.g. D-001 or CBA-001)</span></span><input type="text" name="target_id" maxlength="64" /></label>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            <option value="TLP:RED">TLP:RED (private, local only)</option>
            <option value="TLP:AMBER">TLP:AMBER (team/lab)</option>
            <option value="TLP:CLEAR">TLP:CLEAR (public/demo)</option>
          </select>
        </label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-vc-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save forecast</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#calForm");
    form.querySelector("[data-vc-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/calibration/save", {
            space_id: spaceId(), researcher: me(),
            statement: fd.get("statement"),
            probability: Number(fd.get("probability_pct") || 0) / 100,
            due_date: fd.get("due_date"),
            target_id: fd.get("target_id"),
            tlp: fd.get("tlp"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Tracking ${res.forecast.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openResolveForecastDialog(f) {
    openModal(`Resolve ${f.id}`, `
      <form id="calResolveForm" class="form-stack">
        <p class="muted">${esc(f.statement)} (predicted ${Math.round((Number(f.probability) || 0) * 100)}%)</p>
        <label class="field"><span>Actual outcome</span>
          <select name="actual_outcome">
            <option value="true">Yes — occurred</option>
            <option value="false">No — did not occur</option>
          </select>
        </label>
        <label class="field"><span>Resolution note <span class="muted">(optional)</span></span><textarea name="note" rows="2" maxlength="2000"></textarea></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-vc-cancel>Cancel</button><button type="submit" class="btn btn-primary">Record outcome</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#calResolveForm");
    form.querySelector("[data-vc-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/calibration/resolve", {
            space_id: spaceId(), researcher: me(), id: f.id,
            actual_outcome: String(fd.get("actual_outcome")) === "true",
            note: fd.get("note"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Resolved ${f.id}. Brier score updated.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }

  // ------------------------------------------------------------------ CT-B116 & CT-B118 Triage & Hybrid Playbooks
  function triageList() {
    return (state.workspace && Array.isArray(state.workspace.triage)) ? state.workspace.triage : [];
  }
  function playbookData() {
    return (state.workspace && state.workspace.playbook) || { preset_id: "research", pinned_gates: [], pinned_done: 0, pinned_total: 0, triggered_recommendations: [], presets: [], catalog: [] };
  }
  function renderDecidePlaybook() {
    const body = $("decidePlaybookBody");
    const badge = $("playbookStatusBadge");
    if (!body || !badge) return;
    ["triageNewBtn", "playbookEditBtn"].forEach((id) => {
      const el = $(id);
      if (el) el.classList.toggle("hidden", Boolean(state.isSnapshot));
    });
    const pb = playbookData();
    const triages = triageList();
    const gates = pb.pinned_gates || [];
    const triggers = pb.triggered_recommendations || [];
    const allDone = pb.pinned_total > 0 && pb.pinned_done === pb.pinned_total;
    badge.className = allDone ? "badge badge-success" : (pb.pinned_total ? "badge badge-warn" : "badge badge-muted");
    badge.textContent = `${pb.pinned_done || 0}/${pb.pinned_total || 0} steps`;

    const gatesHtml = gates.length ? gates.map((g) => `<div class="gov-item">
      <div class="gov-item-head">
        <div><strong>${esc(g.name)}</strong></div>
        <div><span class="badge ${g.status === "done" ? "badge-success" : "badge-warn"}">${g.status === "done" ? "Done" : "Pending"}</span> <span class="muted">${esc(g.detail || "")}</span></div>
      </div>
    </div>`).join("") : `<p class="muted">No gates pinned yet.</p>`;

    const trigHtml = triggers.length ? triggers.map((tr) => `<div class="decide-alert">
      <strong title="${esc(tr.code)}">${esc(tr.method_name)}</strong>${tr.already_pinned ? ` <span class="badge badge-muted">pinned</span>` : ""}<br/>
      ${esc(tr.reason)}
    </div>`).join("") : `<p class="muted">Nothing extra needed right now.</p>`;

    const triHtml = triages.length ? triages.map((t) => {
      const ev = t.evaluation || {};
      let sum = ev.summary || ev.guidance || "";
      if (t.kind === "door_triage" && ev.tier_label) sum = `${ev.tier_label} — ${ev.guidance || ""}`;
      const delBtn = state.isSnapshot ? "" : `<button type="button" class="btn btn-ghost btn-sm" data-tri-del="${esc(t.id)}">Delete</button>`;
      return `<div class="gov-item">
        <div class="gov-item-head">
          <div><strong>${esc(t.id)}</strong> · ${esc(t.title)} <span class="badge badge-muted">${esc(t.kind)}</span> <span class="badge badge-muted">${esc(t.tlp || "TLP:RED")}</span></div>
          ${delBtn}
        </div>
        <div class="muted">${esc(sum)}</div>
      </div>`;
    }).join("") : `<p class="muted">No triage or KO checks saved yet.</p>`;

    body.innerHTML = `
      <p class="muted" style="margin:0;">${pb.pinned_done || 0} of ${pb.pinned_total || 0} steps done.</p>
      <details class="learn-more">
        <summary>Chosen steps (${pb.pinned_done || 0}/${pb.pinned_total || 0})</summary>
        <div class="gov-list">${gatesHtml}</div>
      </details>
      <details class="learn-more">
        <summary>What your facts also call for (${triggers.length})</summary>
        <div class="gov-list">${trigHtml}</div>
      </details>
      <details class="learn-more">
        <summary>Saved <span class="term" data-term="two-way-door">triage</span>, <span class="term" data-term="ko-criteria">KO</span> &amp; WRAP checks (${triages.length})</summary>
        <div class="gov-list">${triHtml}</div>
      </details>
      <details class="learn-more">
        <summary><span class="term" data-term="case-migration">Peacethinking handoff</span> (${(state.workspace && Array.isArray(state.workspace.migrations)) ? state.workspace.migrations.length : 0})</summary>
        <p class="muted">Hand this case over as a file when people are stuck in conflict. Private items are left out unless you decide otherwise. Peacethinking cannot read the file yet; its import is planned.</p>
        ${state.isSnapshot ? "" : `<div class="form-actions">
          <button type="button" class="btn btn-secondary btn-sm" data-mig-export>Export to Peacethinking…</button>
          <button type="button" class="btn btn-secondary btn-sm" data-mig-import>Import from Peacethinking…</button>
        </div>`}
        ${((state.workspace && state.workspace.migrations) || []).length ? `<div class="gov-list">${state.workspace.migrations.map((m) => `<div class="gov-item"><div class="gov-item-head"><div><strong>${esc(m.id)}</strong> · ${esc(m.direction)} <span class="badge badge-muted">${esc(m.tlp || "TLP:RED")}</span></div><div class="muted mono">${esc(String(m.content_sha256 || "").slice(0, 12))}…</div></div></div>`).join("")}</div>` : ""}
      </details>
    `;
    body.querySelectorAll("[data-mig-export]").forEach((btn) => btn.addEventListener("click", () => openMigrationExportDialog()));
    body.querySelectorAll("[data-mig-import]").forEach((btn) => btn.addEventListener("click", () => openMigrationImportDialog()));
    body.querySelectorAll("[data-tri-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.triDel;
        await runBusy(btn, "Deleting…", async () => {
          try {
            const res = await apiPost("/api/triage/delete", { space_id: spaceId(), id });
            state.workspace = res.workspace;
            renderDecideView();
            showToast(`Deleted ${id}.`, "info");
          } catch (err) { showToast(err.message, "error"); }
        });
      });
    });
  }
  function openTriageDialog() {
    if (state.isSnapshot) return;
    openModal("Quick triage, KO rules & WRAP", `
      <form id="triageForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" name="title" required maxlength="200" placeholder="e.g., Vendor shortlist or reversible pilot" /></label>
        <label class="field"><span>Check type</span>
          <select name="kind" id="triageKindSel">
            <option value="door_triage">1-Way vs. 2-Way Door (reversibility &amp; stakes)</option>
            <option value="ko_satisficing">KO criteria filter (pass/fail elimination)</option>
            <option value="wrap_10_10_10">10-10-10 / WRAP framing check</option>
          </select>
        </label>
        <div id="triageDoorFields">
          <label class="field"><span>Reversibility</span>
            <select name="reversibility">
              <option value="two_way">2-Way Door (reversible)</option>
              <option value="one_way">1-Way Door (hard to reverse)</option>
            </select>
          </label>
          <label class="field"><span>Stakes</span>
            <select name="stakes">
              <option value="low">Low</option>
              <option value="medium" selected>Medium</option>
              <option value="high">High</option>
            </select>
          </label>
          <label class="field"><span>Notes <span class="muted">(optional)</span></span><textarea name="door_notes" rows="2"></textarea></label>
        </div>
        <div id="triageKoFields" class="hidden">
          <label class="field"><span>KO rules (comma-separated)</span><input type="text" name="ko_rules" value="GDPR compliant, Local AI ready" /></label>
          <label class="field"><span>Options &amp; pass/fail (one per line: Name | yes, no)</span>
            <textarea name="ko_rows" rows="3">Option A | yes, yes
Option B | yes, no
Option C | no, no</textarea>
          </label>
        </div>
        <div id="triageWrapFields" class="hidden">
          <label class="field"><span>Number of genuine options considered</span><input type="number" name="options_count" min="0" max="50" value="3" /></label>
          <label class="field"><span>In 10 minutes</span><input type="text" name="ten_minutes" placeholder="Short-term reaction or friction" /></label>
          <label class="field"><span>In 10 months</span><input type="text" name="ten_months" placeholder="Operational consequence" /></label>
          <label class="field"><span>In 10 years</span><input type="text" name="ten_years" placeholder="Long-term impact" /></label>
          <label class="field"><span>Reality test <span class="muted">(optional)</span></span><input type="text" name="reality_test" placeholder="e.g., Small 2-week pilot" /></label>
          <label class="field"><span>Tripwire <span class="muted">(optional: when to stop/revisit)</span></span><input type="text" name="tripwire" placeholder="e.g., Abort if error rate > 2%" /></label>
        </div>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            <option value="TLP:RED">TLP:RED (private, local only)</option>
            <option value="TLP:AMBER">TLP:AMBER (team/lab)</option>
            <option value="TLP:CLEAR">TLP:CLEAR (public/demo)</option>
          </select>
        </label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-tp-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save triage</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#triageForm");
    const kindSel = form.querySelector("#triageKindSel");
    const sync = () => {
      form.querySelector("#triageDoorFields").classList.toggle("hidden", kindSel.value !== "door_triage");
      form.querySelector("#triageKoFields").classList.toggle("hidden", kindSel.value !== "ko_satisficing");
      form.querySelector("#triageWrapFields").classList.toggle("hidden", kindSel.value !== "wrap_10_10_10");
    };
    kindSel.addEventListener("change", sync);
    sync();
    form.querySelector("[data-tp-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const kind = String(fd.get("kind"));
      let params = {};
      if (kind === "door_triage") {
        params = { reversibility: fd.get("reversibility"), stakes: fd.get("stakes"), notes: fd.get("door_notes") };
      } else if (kind === "ko_satisficing") {
        const koRules = String(fd.get("ko_rules") || "").split(",").map((s) => s.trim()).filter(Boolean).map((label, i) => ({ id: `r${i + 1}`, label, type: "boolean" }));
        const options = [];
        const evaluations = {};
        String(fd.get("ko_rows") || "").split("\n").map((l) => l.trim()).filter(Boolean).forEach((line, i) => {
          const [name, valsRaw] = line.split("|").map((p) => p.trim());
          const oid = `opt_${i + 1}`;
          options.push({ id: oid, name: name || oid });
          const vals = String(valsRaw || "").split(",").map((v) => v.trim());
          evaluations[oid] = {};
          koRules.forEach((r, j) => { evaluations[oid][r.id] = vals[j] || "no"; });
        });
        params = { options, ko_rules: koRules, evaluations };
      } else {
        params = {
          options_count: Number(fd.get("options_count") || 0),
          ten_minutes: fd.get("ten_minutes"),
          ten_months: fd.get("ten_months"),
          ten_years: fd.get("ten_years"),
          reality_test: fd.get("reality_test"),
          tripwire: fd.get("tripwire"),
        };
      }
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/triage/save", {
            space_id: spaceId(), researcher: me(), title: fd.get("title"), kind, tlp: fd.get("tlp"), params,
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Saved ${res.triage.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openPlaybookDialog() {
    if (state.isSnapshot) return;
    const pb = playbookData();
    const presets = pb.presets || [];
    const catalog = pb.catalog || [];
    const currentSet = new Set((pb.pinned_gates || []).map((g) => g.method_id));
    openModal("Pin decision playbook gates", `
      <form id="playbookForm" class="form-stack">
        <label class="field"><span>Preset template</span>
          <select name="preset_id" id="playbookPresetSel">
            ${presets.map((p) => `<option value="${esc(p.id)}" ${p.id === pb.preset_id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
            <option value="custom" ${pb.preset_id === "custom" ? "selected" : ""}>Custom</option>
          </select>
        </label>
        <div class="field"><span>Pinned mandatory gates</span>
          <div id="playbookGatesBox">
            ${catalog.map((m) => `<label class="checkbox-inline"><input type="checkbox" name="gate" value="${esc(m.id)}" ${currentSet.has(m.id) ? "checked" : ""} /> <span>${esc(m.name)} (Tier ${m.tier})</span></label>`).join("")}
          </div>
        </div>
        <label class="field"><span>Privacy level</span>
          <select name="tlp">
            <option value="TLP:RED">TLP:RED (private, local only)</option>
            <option value="TLP:AMBER">TLP:AMBER (team/lab)</option>
            <option value="TLP:CLEAR">TLP:CLEAR (public/demo)</option>
          </select>
        </label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-tp-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save playbook</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#playbookForm");
    const presetSel = form.querySelector("#playbookPresetSel");
    presetSel.addEventListener("change", () => {
      const pr = presets.find((p) => p.id === presetSel.value);
      if (!pr) return;
      const set = new Set(pr.pinned_gates || []);
      form.querySelectorAll('input[name="gate"]').forEach((cb) => { cb.checked = set.has(cb.value); });
    });
    form.querySelector("[data-tp-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const pinnedGates = Array.from(form.querySelectorAll('input[name="gate"]:checked')).map((cb) => cb.value);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/playbook/save", {
            space_id: spaceId(), researcher: me(),
            preset_id: fd.get("preset_id"), pinned_gates: pinnedGates, tlp: fd.get("tlp"),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          showToast(`Saved playbook (${pinnedGates.length} pinned gates).`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openMigrationExportDialog() {
    if (state.isSnapshot) return;
    openModal("Export case for Peacethinking", `
      <form id="migExportForm" class="form-stack">
        <label class="field"><span>Destination</span>
          <select name="destination_kind" id="migDestSel">
            <option value="local_file">Download local JSON file (recommended)</option>
            <option value="local_peacethinking">Local Peacethinking instance (loopback only)</option>
            <option value="external_peacethinking">External Peacethinking service</option>
          </select>
        </label>
        <label class="field hidden" id="migUrlField"><span>Destination URL</span><input type="text" name="destination_url" placeholder="http://127.0.0.1:3000" /></label>
        <label class="checkbox-inline hidden" id="migLocalConfField"><input type="checkbox" name="local_compute_confirmed" /> <span>Local instance confirmed all compute stays on this computer (CT-B82)</span></label>
        <label class="checkbox-inline"><input type="checkbox" name="pseudonymize" checked /> <span>Pseudonymize stakeholder &amp; dissent names</span></label>
        <label class="checkbox-inline"><input type="checkbox" name="include_private" id="migIncPriv" /> <span>Include TLP:AMBER / TLP:RED items</span></label>
        <div id="migConsentBox" class="hidden form-stack">
          <label class="field"><span>Approved by (recorded consent for external export)</span><input type="text" name="approved_by" value="${esc(me())}" /></label>
          <label class="checkbox-inline"><input type="checkbox" name="terms_shown" /> <span>I reviewed the destination operator, storage &amp; training terms (CT-B84)</span></label>
        </div>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-mig-cancel>Cancel</button><button type="submit" class="btn btn-primary">Export JSON bundle</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#migExportForm");
    const destSel = form.querySelector("#migDestSel");
    const incPriv = form.querySelector("#migIncPriv");
    const sync = () => {
      form.querySelector("#migUrlField").classList.toggle("hidden", destSel.value === "local_file");
      form.querySelector("#migLocalConfField").classList.toggle("hidden", destSel.value !== "local_peacethinking");
      form.querySelector("#migConsentBox").classList.toggle("hidden", !(destSel.value === "external_peacethinking" && incPriv.checked));
    };
    destSel.addEventListener("change", sync);
    incPriv.addEventListener("change", sync);
    sync();
    form.querySelector("[data-mig-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      const dest = String(fd.get("destination_kind"));
      const inc = Boolean(fd.get("include_private"));
      const consent = (dest === "external_peacethinking" && inc) ? {
        approved_by: fd.get("approved_by"),
        destination_label: fd.get("destination_url") || "peacethinking.ai",
        terms_shown: Boolean(fd.get("terms_shown")),
        allow_tlp: "TLP:RED",
      } : null;
      await runBusy(form.querySelector("button[type=submit]"), "Exporting…", async () => {
        try {
          const res = await apiPost("/api/migration/export", {
            space_id: spaceId(), researcher: me(),
            destination_kind: dest,
            destination_url: fd.get("destination_url"),
            local_compute_confirmed: Boolean(fd.get("local_compute_confirmed")),
            include_private: inc,
            pseudonymize: Boolean(fd.get("pseudonymize")),
            consent,
          });
          state.workspace = res.workspace;
          const blob = new Blob([JSON.stringify(res.bundle, null, 2)], { type: "application/json" });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = `${res.bundle.case_meta.case_id}-ct-pt-case-v1.json`;
          document.body.appendChild(a); a.click();
          setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
          closeModal();
          renderDecideView();
          showToast(`Exported ${res.migration.id} (${res.bundle.case_meta.omitted_private_count} private omitted).`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }
  function openMigrationImportDialog() {
    if (state.isSnapshot) return;
    openModal("Import case from Peacethinking", `
      <form id="migImportForm" class="form-stack">
        <label class="field"><span>Paste ct-pt-case-v1 JSON</span>
          <textarea name="bundle_json" rows="7" required placeholder='{"schema":"ct-pt-case-v1","case_meta":{"title":"..."},"options":[{"title":"Option A"}]}'></textarea>
        </label>
        <label class="checkbox-inline"><input type="checkbox" name="create_mcda_draft" checked /> <span>Seed draft MCDA matrix when criteria are included</span></label>
        <div class="form-actions"><button type="button" class="btn btn-ghost" data-mig-cancel>Cancel</button><button type="submit" class="btn btn-primary">Import as untested (TLP:RED)</button></div>
      </form>`, false, "form");
    const form = $("modalBody").querySelector("#migImportForm");
    form.querySelector("[data-mig-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      let parsed;
      try { parsed = JSON.parse(String(fd.get("bundle_json") || "")); }
      catch (e) { showToast("Invalid JSON — please check the pasted bundle.", "error"); return; }
      await runBusy(form.querySelector("button[type=submit]"), "Importing…", async () => {
        try {
          const res = await apiPost("/api/migration/import", {
            space_id: spaceId(), researcher: me(),
            bundle: parsed,
            default_tlp: "TLP:RED",
            create_mcda_draft: Boolean(fd.get("create_mcda_draft")),
          });
          state.workspace = res.workspace;
          closeModal();
          renderDecideView();
          const ids = ((res.imported || {}).imported_hypotheses || []).map((h) => h.id).join(", ");
          showToast(`Imported ${ids || "case"} as untested TLP:RED.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }

  // ------------------------------------------------------------------ CT-B105 CBA / KNR
  let activeCbaId = "";

  function cbaList() {
    return (state.workspace && Array.isArray(state.workspace.cba)) ? state.workspace.cba : [];
  }
  function activeCba() {
    const list = cbaList();
    if (!list.length) return null;
    const found = list.find((c) => c.id === activeCbaId);
    if (found) return found;
    activeCbaId = list[0].id;
    return list[0];
  }
  function fmtMoney(val, currency) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "–";
    return `${Number(val).toLocaleString(currentLang() === "de" ? "de-DE" : "en-US", { maximumFractionDigits: 0 })} ${currency || "EUR"}`;
  }
  function renderDecideCba() {
    const body = $("decideCbaBody");
    const selWrap = $("decideCbaSelector");
    const badge = $("cbaStatusBadge");
    const newBtn = $("cbaNewBtn");
    if (!body || !badge) return;
    if (state.isSnapshot) {
      badge.className = "badge badge-muted";
      badge.textContent = "Local only";
      if (newBtn) newBtn.classList.add("hidden");
      if (selWrap) selWrap.classList.add("hidden");
      body.innerHTML = `<p class="muted">Cost-benefit analyses are kept only in the app on your own computer.</p>`;
      return;
    }
    if (newBtn) newBtn.classList.remove("hidden");
    const list = cbaList();
    if (!list.length) {
      badge.className = "badge badge-muted";
      badge.textContent = "None yet";
      if (selWrap) { selWrap.classList.add("hidden"); selWrap.innerHTML = ""; }
      body.innerHTML = `<p class="muted">Monetary <span class="term" data-term="npv">NPV</span>, <span class="term" data-term="tco">TCO</span> and <span class="term" data-term="irr">IRR</span> with source checks.</p>`;
      return;
    }
    const c = activeCba();
    const an = c.analysis || {};
    const cur = an.currency || c.currency || "EUR";
    const opts = an.options || [];
    const findings = an.findings || [];
    const errCount = findings.filter((f) => f.severity === "error").length;
    const warnCount = findings.filter((f) => f.severity === "warning").length;
    badge.className = errCount ? "badge badge-danger" : (warnCount ? "badge badge-warn" : "badge badge-success");
    badge.textContent = errCount
      ? `${errCount} source error${errCount === 1 ? "" : "s"}`
      : (warnCount ? `${warnCount} warning${warnCount === 1 ? "" : "s"}` : `${cur} · ${an.horizon_years}y`);

    if (list.length > 1 && selWrap) {
      selWrap.classList.remove("hidden");
      selWrap.innerHTML = `<label class="toolbar-field"><span class="muted">Analysis:</span><select id="cbaSelect">${list.map((x) => `<option value="${esc(x.id)}"${x.id === c.id ? " selected" : ""}>${esc(x.id)} · ${esc(x.title)}</option>`).join("")}</select></label>`;
      selWrap.querySelector("#cbaSelect").addEventListener("change", (ev) => { activeCbaId = ev.target.value; renderDecideCba(); });
    } else if (selWrap) {
      selWrap.classList.add("hidden");
      selWrap.innerHTML = "";
    }

    const alerts = findings.filter((f) => f.severity === "error" || f.severity === "warning");
    const evLabel = {
      verified_quote: ["badge-success", "Verified quote"],
      claim_linked_unchecked: ["badge-info", "Claim linked"],
      attributed_estimate: ["badge-muted", "Attributed estimate"],
      unverified: ["badge-warn", "Unverified"],
      broken_claim_ref: ["badge-danger", "Broken quote ref"],
    };
    const topOpt = opts.find((o) => o.id === an.winner_option_id) || opts[0];
    const maxSwing = topOpt && topOpt.tornado && topOpt.tornado.length ? topOpt.tornado[0].swing : 0;
    const nonMonRows = an.monetary_vs_non_monetary || [];

    body.innerHTML = `
      <div class="mcda-meta-row">
        <div>
          <strong>${esc(c.title)}</strong>${c.question ? ` <span class="muted">— ${esc(c.question)}</span>` : ""}
          <div class="muted">${an.horizon_years} yrs · discount ${(Number(an.discount_rate || 0) * 100).toFixed(1)}% · seed ${esc(String(c.mc_seed ?? 42))} ${c.tlp === "TLP:RED" ? `<span class="badge badge-muted">Private</span>` : ""}</div>
        </div>
        <div class="mcda-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cbaEditBtn">Edit figures &amp; sources…</button>
        </div>
      </div>
      ${alerts.length ? `<div class="decide-alert">${alerts.map((f) => `<div title="${esc(f.code)}">${esc(f.message)}</div>`).join("")}</div>` : ""}
      <div class="table-scroll">
        <table class="decide-table">
          <thead>
            <tr>
              <th>Option</th>
              <th><span class="term" data-term="tco">TCO (PV)</span></th>
              <th><span class="term" data-term="npv">Base NPV</span></th>
              <th>Worst – Best NPV</th>
              <th><span class="term" data-term="irr">IRR</span></th>
              <th>Payback</th>
              <th>P(NPV &gt; 0)</th>
              <th>Verified quotes</th>
            </tr>
          </thead>
          <tbody>
            ${opts.map((o) => {
              const s = o.scenarios || {};
              const base = s.base || {};
              const worst = s.worst || {};
              const best = s.best || {};
              const mc = o.monte_carlo || {};
              const vShare = (o.evidence && o.evidence.verified_share_pct) ?? 0;
              const vCls = vShare >= 50 ? "badge-success" : "badge-warn";
              return `<tr>
                <td>${o.hypothesis_id ? `<button type="button" class="chip-link" data-hyp-card="${esc(o.hypothesis_id)}">${esc(o.hypothesis_id)}</button> ` : ""}<strong>${esc(o.label)}</strong></td>
                <td>${fmtMoney(base.pv_cost, cur)}</td>
                <td><strong>${fmtMoney(base.npv, cur)}</strong></td>
                <td>${fmtMoney(worst.npv, cur)} – ${fmtMoney(best.npv, cur)}</td>
                <td>${base.irr !== null && base.irr !== undefined ? `${(base.irr * 100).toFixed(1)}%` : "–"}</td>
                <td>${base.payback_years !== null && base.payback_years !== undefined ? `${base.payback_years} y` : "–"}</td>
                <td>${mc.prob_positive_npv !== undefined ? `${mc.prob_positive_npv}%` : "–"}</td>
                <td><span class="badge ${vCls}">${vShare}%</span></td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
      ${topOpt ? `<details class="learn-more">
        <summary><span class="term" data-term="tornado">Tornado sensitivity</span> &amp; <span class="term" data-term="montecarlo">Monte-Carlo</span> (${esc(topOpt.label)})</summary>
        <div class="cba-mc-grid">
          <div class="cba-mc-stat"><strong>P10:</strong> ${fmtMoney(topOpt.monte_carlo.p10_npv, cur)}</div>
          <div class="cba-mc-stat"><strong>P50 (median):</strong> ${fmtMoney(topOpt.monte_carlo.p50_npv, cur)}</div>
          <div class="cba-mc-stat"><strong>P90:</strong> ${fmtMoney(topOpt.monte_carlo.p90_npv, cur)}</div>
          <div class="cba-mc-stat"><strong>Mean:</strong> ${fmtMoney(topOpt.monte_carlo.mean_npv, cur)}</div>
          <div class="cba-mc-stat"><strong>Runs:</strong> ${topOpt.monte_carlo.iterations} (seed ${topOpt.monte_carlo.seed})</div>
        </div>
        ${(topOpt.tornado || []).length ? `<div class="cba-tornado-list">${topOpt.tornado.slice(0, 6).map((t) => {
          const pct = maxSwing > 0 ? Math.max(4, Math.round((t.swing / maxSwing) * 100)) : 4;
          return `<div class="cba-tornado-row">
            <div><strong>${esc(t.label)}</strong> <span class="muted">(${esc(t.direction)})</span></div>
            <div class="cba-bar-track"><div class="cba-bar-fill" style="width:${pct}%"></div></div>
            <div>± ${fmtMoney(t.swing / 2, cur)}</div>
          </div>`;
        }).join("")}</div>` : `<p class="muted">Set low &lt; high on at least one item to see sensitivity swings.</p>`}
      </details>` : ""}
      <details class="learn-more">
        <summary>Line items &amp; source status</summary>
        ${opts.map((o) => `<div style="margin-top:8px;"><strong>${esc(o.label)}</strong>
          <div class="table-scroll"><table class="decide-table">
            <thead><tr><th>Item</th><th>Type</th><th>Years</th><th>Low / Base / High</th><th>Source status</th></tr></thead>
            <tbody>${(o.items || []).map((it) => {
              const [cls, txt] = evLabel[it.evidence_status] || ["badge-muted", it.evidence_status];
              const yrs = it.recurrence === "one_time" ? `Y${it.start_year}` : `Y${it.start_year}–Y${it.end_year}`;
              const refText = (it.claim_ids || []).length ? ` (${it.claim_ids.map(esc).join(", ")})` : (it.source_author ? ` (${esc(it.source_author)})` : "");
              return `<tr><td>${esc(it.label)}</td><td>${esc(it.direction)}</td><td>${yrs}</td><td>${fmtMoney(it.low, cur)} / <strong>${fmtMoney(it.base, cur)}</strong> / ${fmtMoney(it.high, cur)}</td><td><span class="badge ${cls}">${esc(txt)}</span>${refText}</td></tr>`;
            }).join("")}</tbody>
          </table></div></div>`).join("")}
      </details>
      ${((c.non_monetary && (c.non_monetary.linked_mcda_id || c.non_monetary.notes)) || nonMonRows.some((r) => r.mcda_score !== null)) ? `<details class="learn-more">
        <summary>Monetary vs. non-monetary comparison${an.linked_mcda_title ? ` (${esc(an.linked_mcda_title)})` : ""}</summary>
        ${c.non_monetary && c.non_monetary.notes ? `<p class="muted">${esc(c.non_monetary.notes)}</p>` : ""}
        <div class="table-scroll"><table class="decide-table">
          <thead><tr><th>Option</th><th>Base NPV</th><th>MCDA score</th><th>Pareto</th></tr></thead>
          <tbody>${nonMonRows.map((r) => `<tr><td><strong>${esc(r.label)}</strong></td><td>${fmtMoney(r.base_npv, cur)}</td><td>${r.mcda_score !== null ? `${Number(r.mcda_score).toFixed(1)} / 100` : "–"}</td><td>${r.pareto_optimal === true ? `<span class="badge badge-success">Optimal</span>` : (r.pareto_optimal === false ? `<span class="badge badge-muted">Dominated</span>` : "–")}</td></tr>`).join("")}</tbody>
        </table></div>
      </details>` : ""}
    `;
    const editBtn = body.querySelector("#cbaEditBtn");
    if (editBtn) editBtn.addEventListener("click", () => openCbaEditorDialog(c));
  }

  function openCbaEditorDialog(existing = null) {
    if (state.isSnapshot) {
      showToast("Cost-benefit analyses run only in the app on your own computer.", "info");
      return;
    }
    const mcdaOpts = mcdaList();
    const options = existing
      ? (existing.options || []).map((o) => ({ ...o, items: (o.items || []).map((it) => ({ ...it })) }))
      : [{
        id: "opt-a",
        label: "Option A",
        hypothesis_id: "",
        items: [
          { id: "capex", label: "Setup cost", direction: "cost", recurrence: "one_time", start_year: 0, end_year: 0, low: 50000, base: 60000, high: 80000, claim_ids: [], source_author: "", source_note: "" },
          { id: "saving", label: "Annual benefit", direction: "benefit", recurrence: "annual", start_year: 1, end_year: 5, low: 20000, base: 30000, high: 40000, claim_ids: [], source_author: "", source_note: "" },
        ],
      }];
    const linkedMcda = (existing && existing.non_monetary && existing.non_monetary.linked_mcda_id) || "";
    const nonMonNotes = (existing && existing.non_monetary && existing.non_monetary.notes) || "";

    openModal(existing ? `Edit ${existing.id}` : "New cost-benefit analysis", `
      <form id="cbaForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" name="title" required maxlength="200" value="${esc(existing ? existing.title : "")}" placeholder="e.g., Automation investment 2027" /></label>
        <label class="field"><span>Question <span class="muted">(optional)</span></span><input type="text" name="question" maxlength="500" value="${esc(existing ? existing.question : "")}" placeholder="e.g., Does the investment pay back within 5 years?" /></label>
        <div class="mcda-row-inline" style="grid-template-columns:1fr 1fr 1fr 1fr;">
          <label class="field"><span>Currency</span><input type="text" name="currency" maxlength="8" value="${esc((existing && existing.currency) || "EUR")}" /></label>
          <label class="field"><span>Horizon (yrs)</span><input type="number" name="horizon_years" min="1" max="30" value="${(existing && existing.horizon_years) || 5}" /></label>
          <label class="field"><span>Discount rate</span><input type="number" name="discount_rate" step="0.01" min="0" max="1" value="${(existing && existing.discount_rate) ?? 0.08}" /></label>
          <label class="field"><span>Privacy level</span>
            <select name="tlp">${["TLP:RED", "TLP:AMBER", "TLP:GREEN", "TLP:CLEAR"].map((lvl) => `<option value="${lvl}"${((existing && existing.tlp) || "TLP:RED") === lvl ? " selected" : ""}>${lvl}</option>`).join("")}</select>
          </label>
        </div>
        <div class="field">
          <span>Options &amp; monetary items <span class="muted">(low / base / high, comma-separated claim IDs or source)</span></span>
          <div id="cbaOptionsWrap" class="mcda-editor-grid"></div>
          <button type="button" class="btn btn-ghost btn-sm" id="cbaAddOptBtn">+ Add option</button>
        </div>
        <label class="field"><span>Linked MCDA (non-monetary criteria)</span>
          <select name="linked_mcda_id">
            <option value="">None</option>
            ${mcdaOpts.map((m) => `<option value="${esc(m.id)}"${linkedMcda === m.id ? " selected" : ""}>${esc(m.id)} · ${esc(m.title)}</option>`).join("")}
          </select>
        </label>
        <label class="field"><span>Non-monetary notes <span class="muted">(optional)</span></span><textarea name="non_monetary_notes" rows="2" maxlength="2000" placeholder="e.g., Strategic resilience, compliance, staff retention">${esc(nonMonNotes)}</textarea></label>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-cba-cancel>Cancel</button>
          <button type="submit" class="btn btn-primary">${existing ? "Save changes" : "Create analysis"}</button>
        </div>
      </form>`, true, "");

    const form = $("modalBody").querySelector("#cbaForm");
    const optWrap = form.querySelector("#cbaOptionsWrap");
    function renderOpts() {
      optWrap.innerHTML = options.map((o, oi) => `<div class="card">
        <div class="mcda-row-inline mcda-opt-row">
          <input type="text" data-co-id="${oi}" value="${esc(o.id)}" placeholder="Option ID" aria-label="Option ${oi + 1} ID" />
          <input type="text" data-co-label="${oi}" value="${esc(o.label)}" placeholder="Option name" aria-label="Option ${oi + 1} name" />
          <button type="button" class="btn btn-ghost btn-sm" data-co-del="${oi}">Remove</button>
        </div>
        <div class="mcda-editor-grid" style="margin-top:8px;">
          ${(o.items || []).map((it, ii) => `<div class="cba-item-row">
            <input type="text" data-ci-label="${oi}:${ii}" value="${esc(it.label)}" placeholder="Label" aria-label="Item label" />
            <select data-ci-dir="${oi}:${ii}" aria-label="Direction"><option value="cost"${it.direction === "cost" ? " selected" : ""}>Cost</option><option value="benefit"${it.direction === "benefit" ? " selected" : ""}>Benefit</option></select>
            <select data-ci-rec="${oi}:${ii}" aria-label="Recurrence"><option value="one_time"${it.recurrence === "one_time" ? " selected" : ""}>One-time</option><option value="annual"${it.recurrence === "annual" ? " selected" : ""}>Annual</option></select>
            <input type="number" step="any" min="0" data-ci-low="${oi}:${ii}" value="${it.low}" placeholder="Low" aria-label="Low value" />
            <input type="number" step="any" min="0" data-ci-base="${oi}:${ii}" value="${it.base}" placeholder="Base" aria-label="Base value" />
            <input type="number" step="any" min="0" data-ci-high="${oi}:${ii}" value="${it.high}" placeholder="High" aria-label="High value" />
            <input type="text" data-ci-src="${oi}:${ii}" value="${esc((it.claim_ids || []).length ? it.claim_ids.join(", ") : (it.source_author || ""))}" placeholder="C-001 or source" aria-label="Claim ID or source" />
            <button type="button" class="btn btn-ghost btn-sm" data-ci-del="${oi}:${ii}" aria-label="Remove item">✕</button>
          </div>`).join("")}
        </div>
        <button type="button" class="btn btn-ghost btn-sm" data-ci-add="${oi}" style="margin-top:6px;">+ Add item</button>
      </div>`).join("");

      const parseKey = (el, attr) => el.getAttribute(attr).split(":").map(Number);
      optWrap.querySelectorAll("[data-co-id]").forEach((el) => el.addEventListener("change", () => { options[Number(el.dataset.coId)].id = el.value.trim(); }));
      optWrap.querySelectorAll("[data-co-label]").forEach((el) => el.addEventListener("change", () => { options[Number(el.dataset.coLabel)].label = el.value.trim(); }));
      optWrap.querySelectorAll("[data-co-del]").forEach((el) => el.addEventListener("click", () => { if (options.length > 1) { options.splice(Number(el.dataset.coDel), 1); renderOpts(); } }));
      optWrap.querySelectorAll("[data-ci-add]").forEach((el) => el.addEventListener("click", () => {
        const oi = Number(el.dataset.ciAdd);
        options[oi].items.push({ id: `item-${options[oi].items.length + 1}`, label: "New item", direction: "cost", recurrence: "annual", start_year: 1, end_year: Number(form.horizon_years.value || 5), low: 0, base: 0, high: 0, claim_ids: [], source_author: "", source_note: "" });
        renderOpts();
      }));
      optWrap.querySelectorAll("[data-ci-del]").forEach((el) => el.addEventListener("click", () => {
        const [oi, ii] = parseKey(el, "data-ci-del");
        if (options[oi].items.length > 1) { options[oi].items.splice(ii, 1); renderOpts(); }
      }));
      optWrap.querySelectorAll("[data-ci-label]").forEach((el) => el.addEventListener("change", () => { const [oi, ii] = parseKey(el, "data-ci-label"); options[oi].items[ii].label = el.value.trim(); }));
      optWrap.querySelectorAll("[data-ci-dir]").forEach((el) => el.addEventListener("change", () => { const [oi, ii] = parseKey(el, "data-ci-dir"); options[oi].items[ii].direction = el.value; }));
      optWrap.querySelectorAll("[data-ci-rec]").forEach((el) => el.addEventListener("change", () => {
        const [oi, ii] = parseKey(el, "data-ci-rec");
        options[oi].items[ii].recurrence = el.value;
        options[oi].items[ii].start_year = el.value === "one_time" ? 0 : 1;
        options[oi].items[ii].end_year = el.value === "one_time" ? 0 : Number(form.horizon_years.value || 5);
      }));
      optWrap.querySelectorAll("[data-ci-low]").forEach((el) => el.addEventListener("change", () => { const [oi, ii] = parseKey(el, "data-ci-low"); options[oi].items[ii].low = Number(el.value || 0); }));
      optWrap.querySelectorAll("[data-ci-base]").forEach((el) => el.addEventListener("change", () => { const [oi, ii] = parseKey(el, "data-ci-base"); options[oi].items[ii].base = Number(el.value || 0); }));
      optWrap.querySelectorAll("[data-ci-high]").forEach((el) => el.addEventListener("change", () => { const [oi, ii] = parseKey(el, "data-ci-high"); options[oi].items[ii].high = Number(el.value || 0); }));
      optWrap.querySelectorAll("[data-ci-src]").forEach((el) => el.addEventListener("change", () => {
        const [oi, ii] = parseKey(el, "data-ci-src");
        const val = el.value.trim();
        if (/^C-\d+/i.test(val)) {
          options[oi].items[ii].claim_ids = val.split(",").map((s) => s.trim()).filter(Boolean);
          options[oi].items[ii].source_author = "";
        } else {
          options[oi].items[ii].claim_ids = [];
          options[oi].items[ii].source_author = val;
        }
      }));
    }
    renderOpts();
    form.querySelector("#cbaAddOptBtn").addEventListener("click", () => {
      options.push({
        id: `opt-${options.length + 1}`,
        label: `Option ${options.length + 1}`,
        hypothesis_id: "",
        items: [{ id: "cost-1", label: "Setup cost", direction: "cost", recurrence: "one_time", start_year: 0, end_year: 0, low: 0, base: 0, high: 0, claim_ids: [], source_author: "", source_note: "" }],
      });
      renderOpts();
    });
    form.querySelector("[data-cba-cancel]").addEventListener("click", closeModal);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = new FormData(form);
      await runBusy(form.querySelector("button[type=submit]"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/cba/save", {
            space_id: spaceId(),
            researcher: me(),
            id: existing ? existing.id : "",
            title: fd.get("title"),
            question: fd.get("question"),
            currency: fd.get("currency"),
            horizon_years: Number(fd.get("horizon_years") || 5),
            discount_rate: Number(fd.get("discount_rate") ?? 0.08),
            tlp: fd.get("tlp"),
            options,
            non_monetary: { linked_mcda_id: fd.get("linked_mcda_id") || "", notes: fd.get("non_monetary_notes") || "" },
          });
          state.workspace = res.workspace;
          activeCbaId = res.cba.id;
          closeModal();
          renderDecideView();
          showToast(`Saved ${res.cba.id}.`, "success");
        } catch (err) { showToast(err.message, "error"); }
      });
    });
  }

  function openHypothesisCard(hid, versionIdx = null) {
    const ws = state.workspace || { hypotheses: [], claims: [], papers: [] };
    const h = (ws.hypotheses || []).find((x) => x.id === hid);
    if (!h) {
      showToast(`Hypothesis '${hid}' is not in this project.`, "warn");
      return;
    }
    const claimById = new Map((ws.claims || []).map((c) => [c.id, c]));
    const paperById = new Map((ws.papers || []).map((p) => [p.id, p]));
    const stCls = hypStatusBadgeClass(h.status);
    const claimRow = (cid, pol) => {
      const c = claimById.get(cid);
      const paper = c ? paperById.get(c.source) : null;
      return `<div class="hc-ref">
        <span class="badge ${pol === "contradicts" ? "badge-danger" : "badge-success"}">${pol === "contradicts" ? "− contradicts" : "+ supports"}</span>
        <div class="hc-ref-body">
          <strong>${esc(cid)}</strong> ${c ? esc(c.title || c.statement || "") : ""}
          <div class="muted" style="font-size:12px;">${c ? `${esc(paper ? paper.title : c.source)}, page ${esc(c.page || 1)} · ${c.verified ? "✅ quote verified" : "⚠️ quote not verified"}` : "Claim not found in this project"}</div>
        </div>
        <div class="hc-ref-actions">
          ${c ? `<button type="button" class="btn btn-ghost btn-sm" data-hc-claim="${esc(cid)}">Quote</button><button type="button" class="btn btn-ghost btn-sm" data-hc-doc="${esc(c.source)}" data-hc-page="${esc(c.page || 1)}">Open page</button>` : ""}
        </div>
      </div>`;
    };
    const evidence = [
      ...(h.supporting_claims || []).map((c) => claimRow(c, "supports")),
      ...(h.contradicting_claims || []).map((c) => claimRow(c, "contradicts")),
    ].join("") || `<p class="muted" style="font-size:12px;">No quoted evidence yet.</p>`;
    const refs = (h.source_refs || []).map((r) => `<div class="hc-ref">
        <span class="badge badge-info">${esc(refLocatorText(r))}</span>
        <div class="hc-ref-body">
          <strong>${esc(r.paper_title || r.paper_id)}</strong>${r.note ? ` — ${esc(r.note)}` : ""}
          ${r.excerpt ? `<div class="hc-excerpt">${esc(r.excerpt)}<span class="muted"> (text from the archived page)</span></div>` : ""}
          ${!r.found ? `<div class="muted" style="font-size:12px;">⚠️ This document is not in the project (anymore).</div>` : !r.locator_valid ? `<div class="muted" style="font-size:12px;">⚠️ This page or paragraph does not exist in the archived text.</div>` : ""}
        </div>
        <div class="hc-ref-actions">${r.found ? `<button type="button" class="btn btn-ghost btn-sm" data-hc-doc="${esc(r.paper_id)}" data-hc-page="${esc(r.page || 1)}" data-hc-para="${esc(r.paragraph || "")}"${r.page ? " data-hc-flash" : ""} title="Open the document at this place">Show in document</button>` : ""}</div>
      </div>`).join("") || `<p class="muted" style="font-size:12px;">No document references. Add them in the editor or with <em>Reference</em> in the reader.</p>`;
    const relChips = (ids) => (ids || []).map((x) => `<button type="button" class="chip-link" data-hyp-card="${esc(x)}">${esc(x)}</button>`).join(" ") || `<span class="muted">none</span>`;
    const t = h.toulmin || {};
    const isOwn = !h.readonly_ref;
    const origin = h.origin_project && ws.active_space && h.origin_project !== ws.active_space.id ? `project <strong>${esc(h.origin_project)}</strong> (read-only here)` : `this project`;

    openModal(`${h.id} · ${h.title}`, `
      <div class="hyp-card">
        <div class="hyp-card-top">
          <div class="hyp-card-top-text">
            <div class="hc-badges">
              <span class="badge ${stCls}">${esc(h.status)}</span>
              <span class="badge ${h.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}"><span class="term" data-term="tlp">${esc(h.tlp)}</span></span>
              <span class="badge badge-muted">version ${esc(h.version || 1)}</span>
              ${h.competing_group ? `<span class="badge badge-info">competes in “${esc(h.competing_group)}”</span>` : ""}
            </div>
            <p class="hc-statement">${esc(h.statement)}</p>
          </div>
          <div class="hyp-card-balance" title="Evidence balance: ${esc(h.status)}">
            ${balanceVisualSvg(h.status, { width: 102, height: 74, ariaHidden: true })}
          </div>
        </div>
        <div class="hc-provenance">
          <div><span class="muted">Created by</span> <strong>${esc(h.author || "unknown")}</strong> · ${h.created_at ? fmtDate(h.created_at) : "before history tracking"}</div>
          ${h.updated_at || h.last_edited_by ? `<div><span class="muted">Last change</span> <strong>${esc(h.last_edited_by || h.author || "unknown")}</strong> · ${fmtDate(h.updated_at)}${h.change_note ? ` — “${esc(h.change_note)}”` : ""}</div>` : ""}
          <div><span class="muted">Lives in</span> ${origin}${(h.derived_from || []).length ? ` · <span class="muted">derived from</span> ${relChips(h.derived_from)}` : ""}</div>
        </div>
        ${h.author_context ? `<div class="hc-context"><div class="section-label" style="margin-top:0;">Author's context</div>${esc(h.author_context)}</div>` : ""}
        <div class="hc-section"><div class="section-label"><span class="term" data-term="falsification">Proven wrong if</span></div>${h.falsification_criterion ? esc(h.falsification_criterion) : `<span class="badge badge-danger">missing</span> <span class="muted">Without it the idea cannot be tested.</span>`}</div>
        <div class="hc-section"><div class="section-label">Evidence (quoted claims)</div>${evidence}</div>
        <div class="hc-section"><div class="section-label">Based on these documents</div>${refs}</div>
        ${hypothesisReviewSectionHtml(h)}
        <div class="hc-section hc-rel"><div><span class="muted">Depends on</span> ${relChips(h.depends_on)}</div><div><span class="muted">Conflicts with</span> ${relChips(h.conflicts_with)}</div></div>
        <details class="disclosure"><summary><span>Argument structure (Toulmin)</span></summary>
          <dl class="hc-toulmin">
            <dt>Grounds</dt><dd>${(t.grounds || []).map(esc).join("<br>") || "–"}</dd>
            <dt>Warrant</dt><dd>${esc(t.warrant || "–")}</dd><dt>Backing</dt><dd>${esc(t.backing || "–")}</dd>
            <dt>Qualifier</dt><dd>${esc(t.qualifier || "–")}</dd><dt>Rebuttal</dt><dd>${esc(t.rebuttal || "–")}</dd>
          </dl>
        </details>
        <details class="disclosure" id="hcHistory"${versionIdx !== null ? " open" : ""}><summary><span>History: all versions</span></summary><div id="hcHistoryBody" data-hc-for="${esc(h.id)}" class="muted" style="font-size:12px;">${state.isSnapshot ? "History needs the local app." : "Loading…"}</div></details>
        <div class="toolbar-group hc-actions">
          <button type="button" class="btn btn-primary btn-sm" data-hc-edit="${esc(h.id)}">${isOwn ? "Edit" : "Clone into this project"}</button>
          <button type="button" class="btn btn-secondary btn-sm" data-hc-conseq="${esc(h.id)}">What depends on it?</button>
          <button type="button" class="btn btn-ai btn-sm" data-hc-ai="${esc(h.id)}">${uiIconSvg("ai_spark", "ui-icon-ai", 15)}<span>Ask AI about it</span></button>
          ${state.isSnapshot ? "" : `<button type="button" class="btn btn-ai btn-sm" data-hc-challenge="${esc(h.id)}">${uiIconSvg("ai_spark", "ui-icon-ai", 15)}<span>Challenge with AI</span></button>
          <button type="button" class="btn btn-secondary btn-sm" data-hc-invite="${esc(h.id)}"${h.tlp === "TLP:RED" ? ' disabled title="Private hypotheses are never put into a review file"' : ""}>Invite a reviewer…</button>`}
        </div>
        <div class="muted hc-challenge-status" data-challenge-status aria-live="polite">${esc(aiDestination())}</div>
      </div>`, true);

    const mb = $("modalBody");
    mb.querySelectorAll("[data-hc-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.hcClaim)));
    mb.querySelectorAll("[data-hc-doc]").forEach((b) => b.addEventListener("click", () => openDocumentReaderModal(b.dataset.hcDoc, Number(b.dataset.hcPage || 1), "",
      b.hasAttribute("data-hc-flash") ? { focusHypothesis: h.id, flashRef: { page: Number(b.dataset.hcPage), paragraph: b.dataset.hcPara ? Number(b.dataset.hcPara) : null } } : {})));
    mb.querySelector("[data-hc-edit]").addEventListener("click", () => {
      closeModal();
      switchView("ach");
      activateAchSubTab("ach-hypotheses");
      openHypEditor(h.id);
    });
    mb.querySelector("[data-hc-conseq]").addEventListener("click", async () => {
      closeModal();
      switchView("ach");
      await runConsequenceSimulation(h.id, null);
      activateAchSubTab("ach-consequence");
    });
    mb.querySelector("[data-hc-ai]").addEventListener("click", () => {
      closeModal();
      openCopilotForTarget("hypothesis", h.id, 1);
    });
    const chBtn = mb.querySelector("[data-hc-challenge]");
    if (chBtn) chBtn.addEventListener("click", () => runChallenge(h.id, chBtn, () => openHypothesisCard(h.id), mb.querySelector(".hc-challenge-status")));
    const invBtn = mb.querySelector("[data-hc-invite]");
    if (invBtn) invBtn.addEventListener("click", () => openInviteDialog([h.id]));
    bindChallengeAnswers(mb, () => openHypothesisCard(h.id));
    if (!state.isSnapshot) loadHypothesisHistory(h.id, versionIdx);
  }

  async function loadHypothesisHistory(hid, versionIdx) {
    const box = $("modalBody").querySelector("#hcHistoryBody");
    let versions = [];
    try {
      versions = (await apiGet(`/api/hypotheses/history?space=${encodeURIComponent(state.activeSpaceId || "default")}&id=${encodeURIComponent(hid)}`)).versions || [];
    } catch (err) {
      if (box) box.textContent = `Could not load history: ${err.message}`;
      return;
    }
    // The user may have opened another card while the history was loading.
    const liveBox = $("modalBody").querySelector("#hcHistoryBody");
    if (!liveBox || liveBox !== box || box.dataset.hcFor !== hid) return;
    if (versions.length <= 1) {
      box.innerHTML = `Only one version so far. Every save keeps the previous version here.`;
      return;
    }
    let idx = versionIdx === null ? versions.length - 1 : Math.max(0, Math.min(versionIdx, versions.length - 1));
    const draw = () => {
      const v = versions[idx];
      const changed = new Set(v.changed || []);
      const field = (key, label, val) => `<dt${changed.has(key) ? ' class="is-changed"' : ""}>${label}${changed.has(key) ? " <span class=\"badge badge-warn\">changed</span>" : ""}</dt><dd>${val || "–"}</dd>`;
      box.innerHTML = `
        <ol class="hc-timeline">
          ${versions.map((x, i) => `<li><button type="button" class="chip-link${i === idx ? " is-active" : ""}" data-hc-ver="${i}">v${esc(x.version)}${x.file === "current" ? " (current)" : ""}</button> <span class="muted">${fmtDate(x.updated_at)} · ${esc(x.last_edited_by || x.author || "unknown")}${x.change_note ? ` — ${esc(x.change_note)}` : ""}</span></li>`).join("")}
        </ol>
        <div class="hc-version">
          <div class="toolbar-group" style="justify-content:space-between;">
            <button type="button" class="btn btn-ghost btn-sm" data-hc-step="-1" ${idx === 0 ? "disabled" : ""}>← Older</button>
            <strong>Version ${esc(v.version)} of ${versions.length}</strong>
            <button type="button" class="btn btn-ghost btn-sm" data-hc-step="1" ${idx === versions.length - 1 ? "disabled" : ""}>Newer →</button>
          </div>
          <dl class="hc-toulmin">
            ${field("title", "Title", esc(v.title))}
            ${field("statement", "Statement", esc(v.statement))}
            ${field("status", "Status", esc(v.status))}
            ${field("falsification_criterion", "Proven wrong if", esc(v.falsification_criterion))}
            ${field("author_context", "Author's context", esc(v.author_context))}
            ${field("source_refs", "Document references", (v.source_refs || []).map(esc).join("<br>"))}
            ${field("depends_on", "Depends on", (v.depends_on || []).map(esc).join(", "))}
            ${field("conflicts_with", "Conflicts with", (v.conflicts_with || []).map(esc).join(", "))}
          </dl>
        </div>`;
      box.querySelectorAll("[data-hc-ver]").forEach((b) => b.addEventListener("click", () => { idx = Number(b.dataset.hcVer); draw(); }));
      box.querySelectorAll("[data-hc-step]").forEach((b) => b.addEventListener("click", () => { idx += Number(b.dataset.hcStep); draw(); }));
    };
    box.classList.remove("muted");
    draw();
  }

  /* ---------------- Document references in the editor ---------------- */
  function renderRefRows(refs) {
    const box = $("hypEditRefs");
    if (!box) return;
    box.innerHTML = "";
    (refs || []).forEach((r) => addRefRow(r));
  }

  function addRefRow(r = {}) {
    const papers = (state.workspace && state.workspace.papers) || [];
    const row = document.createElement("div");
    row.className = "ref-row";
    row.innerHTML = `
      <select data-ref-paper aria-label="Document">
        <option value="">Choose a document…</option>
        ${papers.map((p) => `<option value="${esc(p.id)}" ${p.id === r.paper_id ? "selected" : ""}>${esc(p.id)} · ${esc((p.title || "").slice(0, 60))}</option>`).join("")}
      </select>
      <input type="number" min="1" data-ref-page placeholder="page" aria-label="Page (optional)" value="${r.page ? esc(r.page) : ""}" />
      <input type="number" min="1" data-ref-para placeholder="¶" aria-label="Paragraph (optional)" value="${r.paragraph ? esc(r.paragraph) : ""}" title="Paragraph number on that page, as numbered in the reader" />
      <input type="text" data-ref-note placeholder="note (optional)" aria-label="Note (optional)" value="${esc(r.note || "")}" />
      <button type="button" class="icon-btn" data-ref-remove aria-label="Remove reference" title="Remove reference">×</button>`;
    row.querySelector("[data-ref-remove]").addEventListener("click", () => row.remove());
    $("hypEditRefs").appendChild(row);
  }

  function collectRefRows() {
    return Array.from(document.querySelectorAll("#hypEditRefs .ref-row"))
      .map((row) => ({
        paper_id: row.querySelector("[data-ref-paper]").value,
        page: row.querySelector("[data-ref-page]").value || null,
        paragraph: row.querySelector("[data-ref-para]").value || null,
        note: row.querySelector("[data-ref-note]").value.trim(),
      }))
      .filter((r) => r.paper_id);
  }

  /* ---------------- Combine hypotheses and findings into new ones (CT-050) ----------------
     The researcher picks two or more items and may add an idea; the AI proposes, deterministic
     code checks each proposal on the server, and the researcher accepts, edits or rejects. */
  const TLP_STRICT_ORDER = ["TLP:RED", "TLP:AMBER", "TLP:GREEN", "TLP:CLEAR"];
  const strictestTlp = (levels) => TLP_STRICT_ORDER.find((l) => levels.includes(l)) || "TLP:CLEAR";
  const chosenModel = () => (otherPlace() || {}).model || ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
  // Elements of a dialog are created on demand, so they are looked up inside the open dialog.
  const inModal = (id) => $("modalBody").querySelector(`#${id}`);

  function combinePicks(root) {
    const picked = Array.from(root.querySelectorAll("input[name='combinePick']:checked"));
    return {
      h: picked.filter((i) => i.dataset.kind === "h").map((i) => i.value),
      c: picked.filter((i) => i.dataset.kind === "c").map((i) => i.value),
      tlp: strictestTlp(picked.map((i) => i.dataset.tlp)),
      n: picked.length,
    };
  }

  function openCombineDialog(preselect = [], idea = "") {
    const ws = state.workspace || {};
    const pre = new Set(preselect);
    const chosenFirst = (items) => [...items].sort((a, b) => pre.has(b.id) - pre.has(a.id)); // visible without scrolling
    const hyps = chosenFirst(ws.hypotheses || []);
    const findings = chosenFirst((ws.claims || []).filter((c) => c.verified && c.status !== "rejected"));
    const pick = (kind, id, label, sub, tlp) => `
      <label class="pick-row"><input type="checkbox" name="combinePick" data-kind="${kind}" value="${esc(id)}" data-tlp="${esc(tlp)}" ${pre.has(id) ? "checked" : ""} />
        <span><span class="mono">${esc(id)}</span> ${esc(label)}${sub ? ` <span class="muted">· ${esc(sub)}</span>` : ""}</span></label>`;
    openModal("Combine into a new hypothesis", `
      <form id="combineForm" class="form-stack">
        <p class="muted" style="margin:0;">Pick two or more. The AI proposes new <span class="term" data-term="hypothesis" role="button" tabindex="0">hypotheses</span> that connect them. You decide what to keep.</p>
        <fieldset class="field"><legend>Hypotheses</legend>
          <div class="pick-list">${hyps.map((h) => pick("h", h.id, h.title, "", h.tlp)).join("") || `<span class="muted">No hypotheses yet.</span>`}</div>
        </fieldset>
        <fieldset class="field"><legend>Findings from papers <span class="muted">(optional, quote verified word for word)</span></legend>
          <div class="pick-list">${findings.map((c) => pick("c", c.id, c.statement || c.title, `${c.source}${c.page ? ` p.${c.page}` : ""}`, c.tlp)).join("") || `<span class="muted">No verified findings yet.</span>`}</div>
        </fieldset>
        <label class="field"><span>Your idea or question <span class="muted">(optional)</span></span>
          <textarea id="combineIdea" rows="2" placeholder="e.g., Could the flares and the dips have the same cause?">${esc(idea)}</textarea>
        </label>
        <details class="learn-more"><summary>What happens with my choice?</summary>
          <p>The AI reads only the items you pick and your idea, and proposes up to three new hypotheses. Before you see them, the app checks each one without AI: it may only combine items you picked, may only cite findings whose quote was found word for word, and must say what would prove it wrong. Problems are listed on the proposal.</p>
          <p>Nothing is saved as a hypothesis until you accept it. An accepted proposal starts as <em>untested</em>, names the AI as its author and you as the person who accepted it. Rejected proposals stay on record in the project's <span class="mono">proposals</span> folder.</p>
          <p><em>Write my own</em> opens the editor with your picks already linked, if you prefer to formulate it yourself.</p>
        </details>
        <p id="combinePrivacy" class="muted" style="margin:0;"></p>
        <div id="combineResult" aria-live="polite"></div>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost btn-sm" id="combineCancelBtn">Cancel</button>
          <button type="button" class="btn btn-secondary btn-sm" id="combineOwnBtn">${uiIconSvg("pen", "", 15)}<span>Write my own</span></button>
          <button type="submit" class="btn btn-primary btn-ai btn-sm" id="combineAskBtn">${uiIconSvg("ai_spark", "ui-icon-ai", 15)}<span>Generate AI proposals</span></button>
        </div>
      </form>`, false, "form");
    const form = inModal("combineForm");
    const out = inModal("combineResult");
    const showPrivacy = () => {
      const sel = combinePicks(form);
      inModal("combinePrivacy").innerHTML = sel.n
        ? `${sel.n} chosen. Strictest <span class="term" data-term="tlp" role="button" tabindex="0">privacy level</span>: ${esc(TLP_PLAIN[sel.tlp] || sel.tlp)}. ${esc(aiDestination())}`
        : "Nothing chosen yet.";
    };
    form.addEventListener("change", showPrivacy);
    showPrivacy();
    inModal("combineCancelBtn").addEventListener("click", closeModal);
    inModal("combineOwnBtn").addEventListener("click", () => {
      const sel = combinePicks(form);
      const claims = (ws.claims || []).filter((c) => sel.c.includes(c.id));
      const inModalIdea = inModal("combineIdea").value; // read before the dialog closes
      closeModal();
      switchView("ach");
      activateAchSubTab("ach-hypotheses");
      openHypEditor(null);
      state.hypDerivedFrom = sel.h;
      $("hypEditTlp").value = sel.tlp === "TLP:AMBER" ? "TLP:RED" : sel.tlp;
      const parts = [...sel.h, ...sel.c];
      const ownIdea = inModalIdea.trim();
      $("hypEditContext").value = [parts.length ? `Combines ${parts.join(", ")}.` : "", ownIdea].filter(Boolean).join(" ");
      renderRefRows(claims.filter((c) => c.source).map((c) => ({ paper_id: c.source, page: c.page, note: c.id })));
      $("hypEditStatusMsg").textContent = parts.length ? `Linked to ${parts.join(", ")}. Write the new statement and what would prove it wrong.` : "";
      $("hypEditTitle").focus();
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const sel = combinePicks(form);
      if (sel.n < 2) {
        out.innerHTML = `<p class="form-error">Choose at least two items to combine.</p>`;
        return;
      }
      if (state.isSnapshot) {
        out.innerHTML = `<p class="muted">Asking the AI needs the app installed on your computer. This online demo is read-only. <em>Write my own</em> shows how a combined hypothesis is linked.</p>`;
        showToast("Asking the AI needs the app installed on your computer. This online demo is read-only.", "info");
        return;
      }
      await runBusy(inModal("combineAskBtn"), "Asking the AI…", async () => {
        out.innerHTML = "";
        try {
          const res = await apiPost("/api/synthesis/propose", {
            space_id: state.activeSpaceId || "default",
            hypothesis_ids: sel.h,
            claim_ids: sel.c,
            idea: inModal("combineIdea").value.trim(),
            model: chosenModel(),
            researcher: $("activeUserInput").value.trim() || "researcher",
          });
          state.workspace = res.workspace;
          renderAll();
          out.innerHTML = res.proposals.length
            ? `<p class="muted" style="margin:0 0 8px;">${res.proposals.length} proposal${res.proposals.length === 1 ? "" : "s"} from ${esc(res.model)} in ${res.seconds} s. They also wait in the Hypotheses list until you decide.</p>${res.proposals.map((p) => proposalCardHtml(p, false)).join("")}`
            : `<p class="form-error">The AI gave no usable proposal. Try again, add your own idea, or choose another model in the AI Assistant.</p>`;
          bindProposalActions(out);
        } catch (err) {
          out.innerHTML = `<p class="form-error">${esc(err.message)}</p>`;
          if (err.code) showAiError(err);
        }
        out.scrollIntoView({ block: "nearest", behavior: "smooth" });
      });
    });
  }

  /* ---------------- Open questions: where a new hypothesis is missing (CT-B40) ----------------
     The server finds them with fixed rules, no AI (open_questions.py). "Turn into a hypothesis" hands
     the basis to the Combine dialog, where the researcher writes it or asks the AI for proposals. */
  const QUOTES_SHOWN = 2;
  let _questionsSeq = 0;

  async function loadOpenQuestions() {
    const box = $("openQuestionsBox");
    const ws = state.workspace;
    if (!box || !ws) return;
    if (state.isSnapshot) { renderOpenQuestions(ws.open_questions); return; }
    const seq = ++_questionsSeq; // an answer that arrives after a newer request (or project) is dropped
    const space = state.activeSpaceId || "default";
    if (box.dataset.space !== space) box.innerHTML = `<p class="muted" role="status">Reading your quotes and pages…</p>`;
    try {
      const found = await apiGet(`/api/hypotheses/open-questions?space=${encodeURIComponent(space)}`);
      if (seq !== _questionsSeq) return;
      box.dataset.space = space; // cards of another project are never left standing while this one loads
      renderOpenQuestions(found);
    } catch (err) {
      if (seq !== _questionsSeq) return;
      box.dataset.space = "";
      box.innerHTML = `<p class="form-error">The open questions could not be read: ${esc(err.message)}</p><button type="button" class="btn btn-secondary btn-sm" data-questions-retry>Try again</button>`;
      box.querySelector("[data-questions-retry]").addEventListener("click", (e) => runBusy(e.currentTarget, "Reading…", loadOpenQuestions));
    }
  }

  function questionQuotesHtml(q) {
    const claims = state.workspace.claims || [];
    const against = new Set(q.against);
    // One quote from each side first, so that a disagreement shows at a glance.
    const pro = q.claims.filter((c) => !against.has(c));
    const con = q.claims.filter((c) => against.has(c));
    const ids = [...pro.slice(0, 1), ...con.slice(0, 1), ...pro.slice(1), ...con.slice(1)];
    const row = (id) => {
      const c = claims.find((x) => x.id === id);
      if (!c) return "";
      return `<li><span class="question-quote">“${esc(c.quote)}”</span>
        <span class="question-source"><button type="button" class="link-btn" data-question-claim="${esc(id)}" title="See the quote on its page">${esc(id)} · ${esc(c.source)}${c.page ? ` p.${esc(c.page)}` : ""}</button>${against.has(id) ? ` <span class="badge badge-warn">speaks against</span>` : ""}</span></li>`;
    };
    const rest = ids.slice(QUOTES_SHOWN);
    return `<ul class="question-quotes">${ids.slice(0, QUOTES_SHOWN).map(row).join("")}</ul>
      ${rest.length ? `<details class="learn-more"><summary>${rest.length} more quote${rest.length === 1 ? "" : "s"}</summary><ul class="question-quotes">${rest.map(row).join("")}</ul></details>` : ""}`;
  }

  function questionCardHtml(q, aside = false) {
    return `
      <article class="question-card" data-question="${esc(q.id)}">
        <div class="proposal-head"><strong>${esc(q.title)}</strong>${q.tlp !== "TLP:CLEAR" ? ` <span class="badge badge-muted">${esc(TLP_PLAIN[q.tlp] || q.tlp)}</span>` : ""}</div>
        <p class="proposal-statement">${esc(q.question)}</p>
        ${questionQuotesHtml(q)}
        <p class="proposal-meta">${esc(q.found)}</p>
        <div class="form-actions">
          ${aside
            ? `<button type="button" class="btn btn-ghost btn-sm" data-question-back="${esc(q.id)}">Show again</button>`
            : `<button type="button" class="btn btn-ghost btn-sm" data-question-aside="${esc(q.id)}">Set aside</button>
          <button type="button" class="btn btn-secondary btn-sm" data-question-use="${esc(q.id)}">Turn into a hypothesis</button>`}
        </div>
      </article>`;
  }

  function renderOpenQuestions(found) {
    const box = $("openQuestionsBox");
    if (!found) { box.innerHTML = `<p class="muted">This copy was made without open questions.</p>`; return; }
    const n = found.open.length;
    const nQuotes = `${found.checked_quotes} checked quote${found.checked_quotes === 1 ? "" : "s"} from ${found.documents} document${found.documents === 1 ? "" : "s"}`;
    const empty = found.checked_quotes < 2
      ? "There is nothing to compare yet. Mark at least two sentences in your documents and link them to a hypothesis."
      : `No open questions in ${nQuotes}. New ones can appear when you add quotes or links.`;
    const more = (title, items) => items.length ? `<details class="learn-more"><summary>${title}</summary>${items.join("")}</details>` : "";
    box.innerHTML = `
      ${n ? `<p class="muted question-intro">${n} starting point${n === 1 ? "" : "s"} for a new <span class="term" data-term="hypothesis" role="button" tabindex="0">hypothesis</span>, found in ${nQuotes} without AI.</p>` : ""}
      ${n ? `<div class="question-list">${found.open.map((q) => questionCardHtml(q)).join("")}</div>`
          : `<div class="profile-card empty-state-box"><div class="muted">${empty}</div></div>`}
      ${more(`${found.connected.length} already answered by your hypotheses or documents`, found.connected.map((q) => `<p><strong>${esc(q.title)}</strong> (${esc(q.claims.join(", "))}). ${esc(q.connected)}</p>`))}
      ${more(`${found.set_aside.length} set aside`, found.set_aside.length ? [`<div class="question-list">${found.set_aside.map((q) => questionCardHtml(q, true)).join("")}</div>`] : [])}
      <details class="learn-more"><summary>How are these found?</summary>
        <ul>
          <li>Two documents give numbers for the same quantity that cannot both be right.</li>
          <li>Quotes speak for and against a hypothesis, and no other hypothesis accounts for both sides.</li>
          <li>Quotes from different documents share a phrase, but no hypothesis deals with them together and no page uses the wording of both.</li>
          <li>All support for a hypothesis comes from one document.</li>
        </ul>
        <p>The app compares wording, not meaning: a shared phrase can be a coincidence, and a link in other words is missed. Set aside what does not help; it comes back only when its quotes change.</p>
        ${found.left_out_quotes ? `<p>${found.left_out_quotes} quote${found.left_out_quotes === 1 ? " was" : "s were"} left out: rejected, or not found word for word on the page.</p>` : ""}
        ${found.too_common.length ? `<p>Too common in your quotes to be a hint: ${esc(found.too_common.slice(0, 8).join(", "))}${found.too_common.length > 8 ? " …" : ""}.</p>` : ""}
      </details>`;
    box.querySelectorAll("[data-question-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.questionClaim)));
    box.querySelectorAll("[data-question-use]").forEach((b) => b.addEventListener("click", () => {
      const q = found.open.find((x) => x.id === b.dataset.questionUse);
      openCombineDialog([...q.hypotheses, ...q.claims], `${q.title}. ${q.question}`);
    }));
    const move = (btn, id, undo) => {
      if (state.isSnapshot) {
        showToast("Saving needs the app installed on your computer. This online demo is read-only.", "info");
        return;
      }
      runBusy(btn, "Saving…", async () => {
        try {
          const seq = ++_questionsSeq;
          const next = await apiPost("/api/hypotheses/open-questions/set-aside", {
            space_id: state.activeSpaceId || "default", id, undo, researcher: $("activeUserInput").value.trim() || "researcher",
          });
          if (seq === _questionsSeq) {
            renderOpenQuestions(next);
            $("openQuestionsBox").focus({ preventScroll: true }); // the clicked button is gone
          }
          showToast(undo ? "The question is back in the list." : "Set aside. You find it below the list.", "success");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    };
    box.querySelectorAll("[data-question-aside]").forEach((b) => b.addEventListener("click", () => move(b, b.dataset.questionAside, false)));
    box.querySelectorAll("[data-question-back]").forEach((b) => b.addEventListener("click", () => move(b, b.dataset.questionBack, true)));
  }

  function proposalCardHtml(p, primary = true) {
    const fact = (label, value) => (value ? `<dt>${label}</dt><dd>${value}</dd>` : "");
    const notes = p.check_notes || [];
    return `
      <article class="proposal-card" data-proposal="${esc(p.id)}">
        <div class="proposal-head"><strong>${esc(p.title)}</strong> <span class="badge badge-violet" title="Proposed by ${esc(p.model || "an AI")}. Not evidence.">AI proposal</span></div>
        <p class="proposal-statement">${esc(p.statement)}</p>
        <dl class="proposal-facts">
          ${fact("Combines", esc((p.combines || []).join(" + ")))}
          ${fact("Connecting idea", esc(p.bridging_assumption))}
          ${fact(`Would be wrong if (<span class="term" data-term="falsification" role="button" tabindex="0">test</span>)`, p.falsification_criterion ? esc(p.falsification_criterion) : `<span class="badge badge-warn">no test given</span>`)}
          ${fact("Not yet checked", esc(p.missing_evidence))}
          ${fact("Cites", esc((p.cited_claims || []).join(", ")))}
          ${p.researcher_idea ? fact("Your idea", esc(p.researcher_idea)) : ""}
        </dl>
        ${notes.length
          ? `<ul class="check-notes">${notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`
          : `<p class="check-ok">✓ Checked by the app: combines only your items and cites only verified findings.</p>`}
        <p class="proposal-meta">${esc(p.id)} · proposed by ${esc(p.model || "an AI")} · ${esc(TLP_PLAIN[p.tlp] || p.tlp || "")}</p>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost btn-sm" data-proposal-reject="${esc(p.id)}">Reject</button>
          <button type="button" class="btn btn-secondary btn-sm" data-proposal-edit="${esc(p.id)}">Edit first</button>
          <button type="button" class="btn ${primary ? "btn-primary" : "btn-secondary"} btn-sm" data-proposal-accept="${esc(p.id)}" ${p.falsification_criterion ? "" : `disabled title="Write what would prove it wrong first: use Edit first"`}>Accept as hypothesis</button>
        </div>
      </article>`;
  }

  function findProposal(pid) {
    return ((state.workspace && state.workspace.hypothesis_proposals) || []).find((p) => p.id === pid);
  }

  async function decideProposal(btn, pid, decision, edits = null) {
    if (state.isSnapshot) {
      showToast("Saving needs the app installed on your computer. This online demo is read-only.", "info");
      return null;
    }
    return runBusy(btn, decision === "accept" ? "Saving…" : "Rejecting…", async () => {
      try {
        const res = await apiPost("/api/synthesis/decide", {
          space_id: state.activeSpaceId || "default",
          id: pid,
          decision,
          edits,
          researcher: $("activeUserInput").value.trim() || "researcher",
        });
        state.workspace = res.workspace;
        renderAll();
        const card = btn.isConnected ? btn.closest(".proposal-card") : null;
        if (decision === "accept") {
          const hid = res.saved.id;
          if (card) card.outerHTML = `<p class="check-ok proposal-done">✓ Saved ${esc(pid)} as <button type="button" class="link-title" data-hyp-card="${esc(hid)}">${esc(hid)} ${esc(res.saved.meta.title)}</button>. It stays untested until someone searches for counter-evidence.</p>`;
          showToast(`Saved as ${hid}. It stays untested until someone searches for counter-evidence.`, "success");
        } else {
          if (card) card.outerHTML = `<p class="muted proposal-done">Rejected ${esc(pid)}. The record stays in the proposals folder.</p>`;
          showToast(`Rejected ${pid}. The record stays in the proposals folder.`, "info");
        }
        return res;
      } catch (err) {
        const card = btn.isConnected ? btn.closest(".proposal-card") : null;
        if (card) {
          let errEl = card.querySelector(".form-error");
          if (!errEl) {
            errEl = document.createElement("p");
            errEl.className = "form-error";
            card.querySelector(".form-actions").before(errEl);
          }
          errEl.textContent = err.message;
        }
        showToast(err.message, "error");
        return null;
      }
    });
  }

  function openProposalEditor(pid) {
    const p = findProposal(pid);
    if (!p) {
      showToast(`Proposal ${pid} is no longer waiting for a decision.`, "info");
      return;
    }
    openModal(`Edit ${pid} before accepting`, `
      <form id="proposalEditForm" class="form-stack">
        <label class="field"><span>Title</span><input type="text" id="propEditTitle" value="${esc(p.title)}" required /></label>
        <label class="field"><span>Statement</span><textarea id="propEditStatement" rows="3" required>${esc(p.statement)}</textarea></label>
        <label class="field"><span>What would prove it wrong? (<span class="term" data-term="falsification" role="button" tabindex="0">falsification condition</span>)</span>
          <textarea id="propEditFalsification" rows="2" placeholder="e.g., Speckle imaging finds no companion within 2 arcsec." required>${esc(p.falsification_criterion || "")}</textarea></label>
        <p class="muted" style="margin:0;">Combines ${esc((p.combines || []).join(" + ") || "your picks")}. The links to those items and the cited findings are kept.</p>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost btn-sm" id="propEditCancelBtn">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm" id="propEditSaveBtn">Accept as hypothesis</button>
        </div>
      </form>`, false, "form");
    inModal("propEditCancelBtn").addEventListener("click", closeModal);
    inModal("proposalEditForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await decideProposal(inModal("propEditSaveBtn"), pid, "accept", {
        title: inModal("propEditTitle").value.trim(),
        statement: inModal("propEditStatement").value.trim(),
        falsification_criterion: inModal("propEditFalsification").value.trim(),
      });
      if (res) {
        closeModal();
        openHypothesisCard(res.saved.id);
      }
    });
  }

  function bindProposalActions(root) {
    root.querySelectorAll("[data-proposal-accept]").forEach((b) => b.addEventListener("click", () => decideProposal(b, b.dataset.proposalAccept, "accept")));
    root.querySelectorAll("[data-proposal-reject]").forEach((b) => b.addEventListener("click", () => decideProposal(b, b.dataset.proposalReject, "reject")));
    root.querySelectorAll("[data-proposal-edit]").forEach((b) => b.addEventListener("click", () => openProposalEditor(b.dataset.proposalEdit)));
  }

  // The list shows one line per waiting proposal; the full card (with Accept / Edit first / Reject)
  // opens in a dialog, like a hypothesis (CLAUDE.md §4.3).
  function openProposalCard(pid) {
    const p = findProposal(pid);
    if (!p) {
      showToast(`Proposal ${pid} is no longer waiting for a decision.`, "info");
      return;
    }
    openModal(`Proposal ${p.id}`, proposalCardHtml(p, true));
    bindProposalActions($("modalBody"));
  }

  function renderProposalsBox() {
    const box = $("hypProposals");
    if (!box) return;
    const pending = (state.workspace && state.workspace.hypothesis_proposals) || [];
    box.classList.toggle("hidden", !pending.length);
    box.innerHTML = pending.length
      ? `<p class="proposals-title">${pending.length} AI proposal${pending.length === 1 ? " waits" : "s wait"} for your decision</p>
         <ul class="proposal-rows">${pending.map((p) => `<li><button type="button" class="link-title" data-open-proposal="${esc(p.id)}" title="Read it, then accept, edit or reject it"><span class="mono">${esc(p.id)}</span> ${esc(p.title)}</button></li>`).join("")}</ul>`
      : "";
    box.querySelectorAll("[data-open-proposal]").forEach((b) => b.addEventListener("click", () => openProposalCard(b.dataset.openProposal)));
  }


  function renderACHView() {
    const ws = state.workspace || { hypotheses: [], ach: { hypotheses: [], rows: [] } };
    const ach = ws.ach, hyps = ach.hypotheses;
    const rows = ach.rows.filter((r) => state.achIncludeCandidates || r.status !== "candidate");
    const liveCounts = {};
    hyps.forEach((h) => (liveCounts[h.id] = { contradictions: 0, supports: 0 }));
    rows.forEach((r) => {
      if (state.achMaskedRows.has(r.claim_id) || r.status !== "approved" || !r.verified) return;
      hyps.forEach((h) => {
        if (r.cells[h.id] === "contradicts") liveCounts[h.id].contradictions++;
        if (r.cells[h.id] === "supports") liveCounts[h.id].supports++;
      });
    });

    const ranked = [...hyps].sort((a, b) => liveCounts[a.id].contradictions - liveCounts[b.id].contradictions || liveCounts[b.id].supports - liveCounts[a.id].supports);
    const minContra = ranked.length ? liveCounts[ranked[0].id].contradictions : 0;
    const againstLabel = (n) => `${n} against`;
    $("achRankingStrip").innerHTML = ranked.length
      ? ranked.map((h, idx) => {
          const c = liveCounts[h.id];
          const cls = c.contradictions > minContra ? "eliminated" : idx === 0 ? "leading" : "";
          const fullHyp = (ws.hypotheses || []).find((x) => x.id === h.id);
          const balState = (fullHyp && fullHyp.status) || (c.contradictions > minContra ? "refuted" : c.contradictions > 0 ? "contested" : c.supports > 0 ? "supported" : "open");
          return `
            <div class="ach-rank-card ${cls}" data-hyp-card="${esc(h.id)}" role="button" tabindex="0" title="Open the full card">
              <div class="ach-rank-main">
                <span class="ach-rank-balance">${balanceVisualSvg(balState, { compact: true, ariaHidden: true })}</span>
                <strong>${esc(h.id)} · ${esc(h.title)}</strong>
              </div>
              <span class="badge ${c.contradictions === 0 ? "badge-success" : "badge-danger"}" title="${c.contradictions} verified quote(s) speak against it">${againstLabel(c.contradictions)}</span>
            </div>`;
        }).join("")
      : "";

    // Sub-tab 1: one scannable row per hypothesis; everything else opens in the smart card (CLAUDE.md §4.3, §4.7).
    const fullHyps = ws.hypotheses || [];
    const activeId = (ws.active_space && ws.active_space.id) || state.activeSpaceId || "default";
    // Contradictions as ACH counts them (approved, verified quotes), independent of what-if toggles in the matrix.
    const contraFor = (h) => {
      if (!hyps.some((x) => x.id === h.id)) return (h.contradicting_claims || []).length;
      return ach.rows.filter((r) => r.status === "approved" && r.verified && r.cells[h.id] === "contradicts").length;
    };
    // The project's usual privacy level is the most common one; only hypotheses that differ get a badge.
    const tlpCount = {};
    fullHyps.forEach((h) => (tlpCount[h.tlp] = (tlpCount[h.tlp] || 0) + 1));
    const defaultTlp = Object.keys(tlpCount).sort((a, b) => tlpCount[b] - tlpCount[a])[0] || "";
    $("hypDefaultNote").innerHTML = fullHyps.length
      ? `${fullHyps.length} hypothes${fullHyps.length === 1 ? "is" : "es"}. Click one to see everything about it. Who may read them: <span class="term" data-term="tlp" role="button" tabindex="0">${esc(TLP_PLAIN[defaultTlp] || defaultTlp)}</span>${Object.keys(tlpCount).length > 1 ? ", unless marked" : ""}.`
      : "";
    const stBadge = (st) => {
      const cls = hypStatusBadgeClass(st);
      return `<span class="badge ${cls}">${esc(st)}</span>`;
    };
    const rowHtml = (h) => {
      const isRef = Boolean(h.readonly_ref);
      const foreign = h.origin_project && h.origin_project !== activeId;
      const n = contraFor(h);
      const extra = [
        h.tlp !== defaultTlp ? `<span class="badge ${h.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}" title="${esc(h.tlp)}">${esc(TLP_PLAIN[h.tlp] || h.tlp)}</span>` : "",
        foreign ? `<span class="badge badge-info" title="Comes from another project${isRef ? " and is read-only here" : ""}">from ${esc(h.origin_project)}</span>` : "",
      ].join("");
      return `<tr class="hyp-row" data-hyp-row="${esc(h.id)}">
        <td><button type="button" class="link-title" data-hyp-card="${esc(h.id)}" title="Open everything about ${esc(h.id)}: statement, evidence, sources, history"><span class="mono">${esc(h.id)}</span> ${esc(h.title)}</button>${extra ? ` <span class="hyp-row-extra">${extra}</span>` : ""}</td>
        <td>${stBadge(h.status)}</td>
        <td class="num"><span class="badge ${n ? "badge-danger" : "badge-muted"} nowrap" title="${n} verified quote(s) speak against it">${n}</span></td>
        <td class="num">
          <details class="row-menu">
            <summary class="btn btn-ghost btn-sm" aria-label="Actions for ${esc(h.id)}">Actions ▾</summary>
            <div class="row-menu-popover">
              <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-hyp-edit="${esc(h.id)}">${isRef ? "Copy into this project and edit" : "Edit"}</button>
              <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-hyp-conseq="${esc(h.id)}">What depends on it?</button>
              <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-hyp-combine="${esc(h.id)}">Combine with others…</button>
              <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-hyp-reflect="${esc(h.id)}">Ask AI about it</button>
            </div>
          </details>
        </td>
      </tr>`;
    };
    $("hypothesesOverviewList").innerHTML = fullHyps.length
      ? `<table class="data-table hyp-table" id="hypTable"><thead><tr>
          <th><span class="term" data-term="hypothesis" role="button" tabindex="0">Hypothesis</span></th>
          <th><span class="term" data-term="hypstatus" role="button" tabindex="0">Status</span></th>
          <th class="num"><span class="term" data-term="contradiction" role="button" tabindex="0">Quotes against</span></th>
          <th class="num"><span class="visually-hidden">Actions</span></th>
        </tr></thead><tbody>${fullHyps.map(rowHtml).join("")}</tbody></table>`
      : `<div class="profile-card empty-state-box">${balanceVisualSvg("untested", { width: 92, height: 68, ariaHidden: true })}<div class="muted">This project has no hypotheses yet. Click <strong>Add my hypothesis</strong> to write your first testable idea, or <strong>Generate hypotheses</strong> to ask AI.</div></div>`;

    const list = $("hypothesesOverviewList");
    const closeMenus = () => list.querySelectorAll("details.row-menu[open]").forEach((d) => (d.open = false));
    list.querySelectorAll("details.row-menu").forEach((d) => {
      d.addEventListener("toggle", () => {
        if (d.open) list.querySelectorAll("details.row-menu[open]").forEach((o) => o !== d && (o.open = false));
      });
    });
    // A click anywhere on a row (outside the menu) opens the smart card, like clicking the title.
    list.querySelectorAll("tr[data-hyp-row]").forEach((tr) => {
      tr.addEventListener("click", (e) => {
        if (e.target.closest("details.row-menu, button, [data-term]")) return;
        openHypothesisCard(tr.dataset.hypRow);
      });
    });
    list.querySelectorAll("[data-hyp-edit]").forEach((b) => {
      b.addEventListener("click", () => { closeMenus(); openHypEditor(b.dataset.hypEdit); });
    });
    list.querySelectorAll("[data-hyp-conseq]").forEach((b) => {
      b.addEventListener("click", async () => {
        closeMenus();
        await runConsequenceSimulation(b.dataset.hypConseq, null);
        activateAchSubTab("ach-consequence");
      });
    });
    list.querySelectorAll("[data-hyp-combine]").forEach((b) => {
      b.addEventListener("click", () => { closeMenus(); openCombineDialog([b.dataset.hypCombine]); });
    });
    renderProposalsBox();
    list.querySelectorAll("[data-hyp-reflect]").forEach((b) => {
      b.addEventListener("click", () => {
        closeMenus();
        state.copilotProposedHyp = null;
        openCopilotForTarget("hypothesis", b.dataset.hypReflect, 1);
      });
    });

    // Populate Consequence target selector
    if ($("conseqTargetSelect")) {
      const prevC = $("conseqTargetSelect").value;
      $("conseqTargetSelect").innerHTML = fullHyps.map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("");
      if (prevC && fullHyps.some((h) => h.id === prevC)) $("conseqTargetSelect").value = prevC;
      if (state.consequenceResult && fullHyps.some((h) => h.id === state.consequenceResult.hypothesis_id)) {
        renderConsequenceView(state.consequenceResult);
      } else if (fullHyps.length) {
        runConsequenceSimulation(fullHyps[0].id, null);
      } else {
        $("conseqVerdictBanner").innerHTML = `<span class="muted">Create a hypothesis first to inspect its Consequence Graph.</span>`;
        $("consequenceSvg").innerHTML = "";
        $("consequenceDetailsBox").innerHTML = "";
      }
    }

    const headCols = hyps.map((h) => `<th>${esc(h.id)}</th>`).join("");
    const bodyRows = rows.map((r) => {
      const masked = state.achMaskedRows.has(r.claim_id);
      const cellsHtml = hyps.map((h) => {
        const val = r.cells[h.id];
        const cls = val === "supports" ? "ach-supports" : val === "contradicts" ? "ach-contradicts" : "ach-neutral";
        const label = val === "supports" ? "+" : val === "contradicts" ? "−" : "0";
        return `<td><span class="ach-cell ${cls}" data-ach-claim="${esc(r.claim_id)}">${label}</span></td>`;
      }).join("");
      return `<tr style="${masked ? "opacity:0.42;" : ""}"><td><label class="checkbox-inline"><input type="checkbox" data-mask-row="${esc(r.claim_id)}" ${masked ? "" : "checked"} /><strong>${esc(r.claim_id)}</strong></label> ${esc(r.title)} <span class="badge badge-muted">${esc(r.citation)}</span></td>${cellsHtml}</tr>`;
    }).join("");

    $("achTable").innerHTML = `<thead><tr><th>Evidence (Toggle for What-If)</th>${headCols}</tr></thead><tbody>${bodyRows}</tbody>`;
    $("achTable").querySelectorAll("[data-ach-claim]").forEach((el) => el.addEventListener("click", () => openClaimProofModal(el.dataset.achClaim)));
    $("achTable").querySelectorAll("[data-mask-row]").forEach((chk) => {
      chk.addEventListener("change", () => {
        if (chk.checked) state.achMaskedRows.delete(chk.dataset.maskRow);
        else state.achMaskedRows.add(chk.dataset.maskRow);
        renderACHView();
      });
    });
  }

  /* =====================================================================
     VIEW 3: LINTER
     ===================================================================== */
  /* =====================================================================
     METHOD MAP (CT-B85): which research methods fire for this project, and why.
     One graph, two modes. "This project" fills the methods whose fixed rule matches facts in
     the vault and explains each firing; "All methods" shows the same map as a catalogue.
     The layout is deterministic (layers from the "feeds into" links), so the same catalogue
     always gives the same picture. No AI, no score: the data comes from methods.py.
     ===================================================================== */
  const METHOD_STEP_WORDS = { collect: "1 Collect & Read", hypotheses: "2 Hypotheses", evidence: "3 Evidence Map", check: "4 Check", challenge: "5 Challenge & Team" };
  const METHOD_KIND_WORDS = {
    runs_by_itself: { term: "selfrun", title: "Runs by itself", lower: "runs by itself" },
    guided: { term: "guided", title: "Guided", lower: "guided" },
  };
  const METHOD_NODE = 17; // half the side of a square, radius of a circle: a 34 px target
  const METHOD_VERTICAL_BELOW = 600; // narrower than this, layers become rows
  const HUB_R = 22; // a research task's circle: a 44 px target
  const HUB_RING = 90; // distance from a task's circle to its methods
  const HUB_CELL_MIN = 248; // narrowest cell that holds one task with five methods and their labels

  const methodMapData = () => (state.workspace && state.workspace.methods) || null;
  function methodMode() {
    if (state.methodMode) return state.methodMode;
    return state.workspace && (state.workspace.hypotheses || []).length ? "project" : "catalogue";
  }

  // Layers from the links: a method sits one layer after everything that feeds into it (longest
  // path); a method nothing feeds into sits one layer before its earliest target. Inside a layer
  // the order follows the neighbours in the layer before and after (barycentre), tie by id.
  function methodLayout(methods, edges) {
    const ids = methods.map((m) => m.id).sort();
    const preds = new Map(ids.map((id) => [id, []]));
    const succs = new Map(ids.map((id) => [id, []]));
    edges.forEach((e) => {
      if (preds.has(e.target) && succs.has(e.source)) {
        preds.get(e.target).push(e.source);
        succs.get(e.source).push(e.target);
      }
    });
    const layer = new Map();
    const depth = (id) => {
      if (!layer.has(id)) {
        const p = preds.get(id);
        layer.set(id, p.length ? Math.max(...p.map(depth)) + 1 : 0);
      }
      return layer.get(id);
    };
    ids.forEach(depth);
    ids.forEach((id) => {
      if (!preds.get(id).length && succs.get(id).length) layer.set(id, Math.min(...succs.get(id).map((t) => layer.get(t))) - 1);
    });
    const count = Math.max(0, ...layer.values()) + 1;
    const cols = Array.from({ length: count }, () => []);
    ids.forEach((id) => cols[layer.get(id)].push(id));
    const pos = new Map();
    const index = () => cols.forEach((col) => col.forEach((id, i) => pos.set(id, i - (col.length - 1) / 2)));
    const sortBy = (col, nbrs) => {
      const key = new Map(col.map((id) => {
        const n = nbrs.get(id);
        return [id, n.length ? n.reduce((s, x) => s + pos.get(x), 0) / n.length : pos.get(id)];
      }));
      col.sort((a, b) => key.get(a) - key.get(b) || (a < b ? -1 : a > b ? 1 : 0));
    };
    index();
    for (let round = 0; round < 3; round += 1) {
      for (let l = count - 2; l >= 0; l -= 1) { sortBy(cols[l], succs); index(); }
      for (let l = 1; l < count; l += 1) { sortBy(cols[l], preds); index(); }
    }
    return { cols, layer, rows: Math.max(1, ...cols.map((c) => c.length)) };
  }

  function wrapWords(text, maxChars, maxLines = 3) {
    const lines = [];
    String(text || "").split(/\s+/).filter(Boolean).forEach((w) => {
      const last = lines[lines.length - 1];
      if (last && (last + " " + w).length <= maxChars) lines[lines.length - 1] = `${last} ${w}`;
      else lines.push(w);
    });
    if (lines.length > maxLines) {
      lines.length = maxLines;
      lines[maxLines - 1] = `${lines[maxLines - 1].replace(/.$/, "")}…`;
    }
    return lines;
  }

  function methodNodeLabel(m, mode) {
    const kind = (METHOD_KIND_WORDS[m.kind] || { lower: m.kind }).lower;
    if (mode === "catalogue") return `Method: ${m.name}, ${kind}${m.status === "planned" ? ", planned" : ""}`;
    if (m.status === "planned") return `Method: ${m.name}, ${kind}, planned${m.fired ? `, would apply ${m.fire_count} ${m.fire_count === 1 ? "time" : "times"}` : ""}`;
    return `Method: ${m.name}, ${kind}, ${m.fired ? `fired ${m.fire_count} ${m.fire_count === 1 ? "time" : "times"}` : "not fired"}`;
  }

  function renderMethodMap() {
    const data = methodMapData();
    const mode = methodMode();
    document.querySelectorAll("#methodModeGroup [data-method-mode]").forEach((b) => {
      const on = b.dataset.methodMode === mode;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    });
    const summary = $("methodMapSummary");
    const svg = $("methodMapSvg");
    if (!data || !data.methods || !data.methods.length) {
      summary.textContent = "The method map is not available for this project.";
      svg.innerHTML = "";
      $("methodMapLegend").innerHTML = "";
      return;
    }
    const methods = data.methods;
    const byId = new Map(methods.map((m) => [m.id, m]));
    // "All methods" groups the methods by research task (one hub per task); "This project" keeps the
    // flow from one method to the next, because there the order is the message.
    const hubMode = mode === "catalogue" && (data.tasks || []).length > 0;
    const sel0 = state.methodSelected;
    if (sel0 && !byId.has(sel0) && !(hubMode && methodTaskOf(sel0))) state.methodSelected = null;
    const nSelf = methods.filter((m) => m.kind === "runs_by_itself").length;
    const nGuided = methods.filter((m) => m.kind === "guided").length;
    const nPlanned = methods.filter((m) => m.status === "planned").length;
    const built = methods.filter((m) => m.status !== "planned");
    const builtFired = built.filter((m) => m.fired).length;
    const plannedFired = methods.filter((m) => m.status === "planned" && m.fired).length;
    // Planned methods are not counted as firing: they cannot run yet, they would only apply.
    summary.textContent = mode === "project"
      ? `${builtFired} of ${built.length} built methods fire for this project.${plannedFired ? ` ${plannedFired} planned ${plannedFired === 1 ? "method" : "methods"} would also apply.` : ""}`
      : `${methods.length} methods${hubMode ? ` for ${data.tasks.length} research tasks` : ""}: ${nSelf} run by themselves, ${nGuided} are guided (${nPlanned} planned).`;
    renderMethodLegend(mode);
    renderMethodInspector();

    // A hidden SVG has no width: draw it when its tab is shown.
    const container = $("methodGraphContainer");
    const width = Math.round(container.getBoundingClientRect().width);
    if (!width) return;
    const vertical = width < METHOD_VERTICAL_BELOW;
    svg.classList.toggle("is-vertical", vertical);
    if (hubMode) { renderMethodHubs(svg, data, width, vertical); return; }

    const { cols, rows } = methodLayout(methods, data.edges || []);
    const S = METHOD_NODE;
    const pad = 12;
    const layers = cols.length;
    // Horizontal: layers are columns, methods of one layer stacked. Vertical (narrow screens): layers
    // are rows of at most three methods side by side; a fuller layer wraps onto a second row.
    // The height follows from the rows, so a larger catalogue never squeezes the nodes.
    const PER_ROW = 3;
    const ROW_H = vertical ? 118 : 96;
    const across = vertical ? Math.min(rows, PER_ROW) : layers;
    const cellW = (width - 2 * pad) / across;
    const maxChars = Math.max(8, Math.floor((cellW - 8) / 6.2));
    const labelLines = new Map(methods.map((m) => [m.id, wrapWords(m.short, maxChars)]));
    const at = new Map();
    let height;
    if (vertical) {
      let y = pad + S + 6;
      cols.forEach((col) => {
        for (let r = 0; r < col.length; r += PER_ROW) {
          const chunk = col.slice(r, r + PER_ROW);
          chunk.forEach((id, i) => at.set(id, { x: width / 2 + (i - (chunk.length - 1) / 2) * cellW, y }));
          y += ROW_H;
        }
      });
      height = Math.round(y - ROW_H + S + 64);
    } else {
      height = rows * ROW_H + 40;
      cols.forEach((col, l) => {
        col.forEach((id, i) => at.set(id, { x: pad + cellW * (l + 0.5), y: (height - 30) / 2 + (i - (col.length - 1) / 2) * ROW_H }));
      });
    }
    svg.setAttribute("height", String(height));
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const sel = state.methodSelected;
    const near = new Set(sel ? [sel] : []);
    (data.edges || []).forEach((e) => {
      if (e.source === sel) near.add(e.target);
      if (e.target === sel) near.add(e.source);
    });
    svg.classList.toggle("has-selection", Boolean(sel));

    let markup = `<defs><marker id="mm-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="mm-arrow-head" d="M 0 1 L 10 5 L 0 9 z" /></marker>
      <marker id="mm-arrow-near" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="mm-arrow-head is-near" d="M 0 1 L 10 5 L 0 9 z" /></marker></defs>`;
    (data.edges || []).forEach((e) => {
      const a = at.get(e.source), b = at.get(e.target);
      if (!a || !b) return;
      const isNear = Boolean(sel) && (e.source === sel || e.target === sel);
      let d;
      if (vertical) {
        const sy = a.y + S + 4 + labelLines.get(e.source).length * 13 + (byId.get(e.source).status === "planned" ? 13 : 0);
        const ty = b.y - S - 4;
        const my = (sy + ty) / 2;
        d = `M${a.x.toFixed(1)},${sy.toFixed(1)} C${a.x.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${ty.toFixed(1)}`;
      } else {
        const sx = a.x + S + 3, tx = b.x - S - 4;
        const mx = (sx + tx) / 2;
        d = `M${sx.toFixed(1)},${a.y.toFixed(1)} C${mx.toFixed(1)},${a.y.toFixed(1)} ${mx.toFixed(1)},${b.y.toFixed(1)} ${tx.toFixed(1)},${b.y.toFixed(1)}`;
      }
      markup += `<path class="mm-edge${isNear ? " is-near" : ""}" d="${d}" marker-end="url(#${isNear ? "mm-arrow-near" : "mm-arrow"})"><title>${esc(`${byId.get(e.source).short} feeds into ${byId.get(e.target).short}`)}</title></path>`;
    });

    methods.forEach((m) => {
      const p = at.get(m.id);
      if (p) markup += methodNodeMarkup(m, p, labelLines.get(m.id), mode, sel, near);
    });
    svg.innerHTML = markup;
  }

  // A selected research task is stored as "task:<id>", so one selection serves methods and tasks.
  function methodTaskOf(key) {
    const data = methodMapData();
    if (!data || !key || !key.startsWith("task:")) return null;
    return (data.tasks || []).find((t) => `task:${t.id}` === key) || null;
  }

  // Hub layout (like Peacethinking's CORA core graph): one circle per research task with its methods
  // around it at fixed angles, starting at the top, in id order. Same catalogue, same picture.
  // Wide: tasks in a grid of two or three cells. Narrow: one task per row, its methods in rows of
  // three below. Every label is wrapped to the room it has, so nothing leaves the map.
  function methodHubLayout(tasks, width, vertical) {
    const S = METHOD_NODE;
    const pad = 12;
    const at = new Map();
    const hubs = new Map();
    const maxChars = new Map();
    const maxLines = new Map();
    const LABEL_BELOW = S + 14 + 4 * 13; // up to three label lines plus "Planned"
    let height;
    if (!vertical) {
      const cols = Math.max(1, Math.min(3, Math.floor((width - 2 * pad) / HUB_CELL_MIN)));
      const cellW = (width - 2 * pad) / cols;
      const CAPTION = 24;
      const above = HUB_RING + S + 8;
      const cellH = CAPTION + above + HUB_RING + LABEL_BELOW + 16;
      tasks.forEach((t, i) => {
        const top = pad + Math.floor(i / cols) * cellH;
        const hub = { x: pad + cellW * ((i % cols) + 0.5), y: top + CAPTION + above };
        hub.caption = { x: 0, y: top + 14 - hub.y, anchor: "middle", lines: wrapWords(t.name, Math.floor((cellW - 12) / 7.2), 1) };
        hubs.set(t.id, hub);
        const n = t.methods.length;
        const angles = n === 1 ? [180] : n === 2 ? [270, 90] : t.methods.map((_, k) => (360 * k) / n);
        const chord = n >= 3 ? 2 * HUB_RING * Math.sin(Math.PI / n) : 2 * HUB_RING;
        t.methods.forEach((id, k) => {
          const a = (angles[k] * Math.PI) / 180;
          const dx = HUB_RING * Math.sin(a);
          at.set(id, { x: hub.x + dx, y: hub.y - HUB_RING * Math.cos(a) });
          // A label is as wide as the gap to its neighbours and, at the sides, to the cell's edge.
          const room = Math.min(chord - 12, 96, 2 * (cellW / 2 - Math.abs(dx)) - 6);
          maxChars.set(id, Math.max(8, Math.floor(room / 6.2)));
          maxLines.set(id, Math.abs(dx) < 12 && angles[k] < 90 ? 2 : 3); // above the circle: room for two
        });
      });
      height = Math.round(pad + Math.ceil(tasks.length / cols) * cellH);
    } else {
      const PER_ROW = 3;
      const cellW = (width - 2 * pad) / PER_ROW;
      const ROW_H = S + LABEL_BELOW + 12;
      let top = pad;
      tasks.forEach((t) => {
        const hub = { x: pad + HUB_R + 2, y: top + HUB_R + 2 };
        const captionX = HUB_R + 10;
        hub.caption = { x: captionX, y: 5, anchor: "start", lines: wrapWords(t.name, Math.floor((width - pad - hub.x - captionX) / 7.2), 2) };
        if (hub.caption.lines.length > 1) hub.caption.y = -2;
        hubs.set(t.id, hub);
        t.methods.forEach((id) => maxChars.set(id, Math.max(8, Math.floor((cellW - 8) / 6.2))));
        let y = hub.y + HUB_R + 16 + S;
        for (let r = 0; r < t.methods.length; r += PER_ROW) {
          t.methods.slice(r, r + PER_ROW).forEach((id, i) => at.set(id, { x: pad + cellW * (i + 0.5), y }));
          y += ROW_H;
        }
        top = y - ROW_H + LABEL_BELOW + 18;
      });
      height = Math.round(top);
    }
    return { at, hubs, maxChars, maxLines, height };
  }

  function renderMethodHubs(svg, data, width, vertical) {
    const S = METHOD_NODE;
    const tasks = data.tasks;
    const byId = new Map(data.methods.map((m) => [m.id, m]));
    const { at, hubs, maxChars, maxLines, height } = methodHubLayout(tasks, width, vertical);
    const lines = new Map(data.methods.map((m) => [m.id, wrapWords(m.short, maxChars.get(m.id) || 12, maxLines.get(m.id) || 3)]));
    svg.setAttribute("height", String(height));
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const sel = state.methodSelected;
    const selTask = methodTaskOf(sel);
    const near = new Set(sel ? [sel] : []);
    if (selTask) selTask.methods.forEach((id) => near.add(id));
    if (byId.has(sel)) {
      near.add(`task:${byId.get(sel).task}`);
      (data.edges || []).forEach((e) => {
        if (e.source === sel) near.add(e.target);
        if (e.target === sel) near.add(e.source);
      });
    }
    svg.classList.toggle("has-selection", Boolean(sel));

    let markup = `<defs><marker id="mm-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="mm-arrow-head" d="M 0 1 L 10 5 L 0 9 z" /></marker>
      <marker id="mm-arrow-near" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="mm-arrow-head is-near" d="M 0 1 L 10 5 L 0 9 z" /></marker></defs>`;
    // Spokes: a task and its methods (wide layout only; narrow rows are grouped by their place).
    if (!vertical) {
      tasks.forEach((t) => {
        const h = hubs.get(t.id);
        t.methods.forEach((id) => {
          const p = at.get(id);
          const dx = p.x - h.x, dy = p.y - h.y, len = Math.hypot(dx, dy) || 1;
          const isNear = Boolean(sel) && (sel === `task:${t.id}` || sel === id);
          // A method straight above its task has its label on the spoke: stop the spoke below it.
          const m = byId.get(id);
          const labelH = 14 + (lines.get(id).length + (m.status === "planned" ? 1 : 0)) * 13 - 6;
          const endGap = Math.abs(dx) < 12 && dy < 0 ? S + labelH : S + 3;
          if (len - endGap < HUB_R + 6) return; // the label fills the gap to the task's circle
          markup += `<line class="mm-spoke${isNear ? " is-near" : ""}" x1="${(h.x + (dx / len) * (HUB_R + 2)).toFixed(1)}" y1="${(h.y + (dy / len) * (HUB_R + 2)).toFixed(1)}" x2="${(p.x - (dx / len) * endGap).toFixed(1)}" y2="${(p.y - (dy / len) * endGap).toFixed(1)}" />`;
        });
      });
    }
    // "Feeds into" only for the selected method: drawn for all 22 methods, the curves cross the whole
    // map and hide the groups. The card lists them too ("Feeds into", "Fed by").
    (data.edges || []).forEach((e) => {
      const a = at.get(e.source), b = at.get(e.target);
      if (!a || !b || !sel || (e.source !== sel && e.target !== sel)) return;
      const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
      const ux = dx / len, uy = dy / len;
      const sx = a.x + ux * (S + 3), sy = a.y + uy * (S + 3);
      const tx = b.x - ux * (S + 5), ty = b.y - uy * (S + 5);
      const bend = Math.min(60, len * 0.18);
      const cx = (sx + tx) / 2 - uy * bend, cy = (sy + ty) / 2 + ux * bend;
      markup += `<path class="mm-edge is-near" d="M${sx.toFixed(1)},${sy.toFixed(1)} Q${cx.toFixed(1)},${cy.toFixed(1)} ${tx.toFixed(1)},${ty.toFixed(1)}" marker-end="url(#mm-arrow-near)"><title>${esc(`${byId.get(e.source).short} feeds into ${byId.get(e.target).short}`)}</title></path>`;
    });
    // Each task's circle first, then its methods, so the keyboard walks task by task.
    tasks.forEach((t) => {
      const h = hubs.get(t.id);
      const key = `task:${t.id}`;
      const nPlanned = t.methods.filter((id) => byId.get(id).status === "planned").length;
      const label = `Research task: ${t.name}, ${t.methods.length} ${t.methods.length === 1 ? "method" : "methods"}${nPlanned ? `, ${nPlanned} planned` : ""}`;
      markup += `<g class="graph-node method-node is-hub${key === sel ? " is-selected" : ""}${near.has(key) ? " is-near" : ""}" data-method-id="${esc(key)}" tabindex="0" role="button" aria-pressed="${key === sel}" aria-label="${esc(label)}" transform="translate(${h.x.toFixed(1)}, ${h.y.toFixed(1)})">`;
      markup += `<title>${esc(`${t.name}: ${t.purpose}`)}</title>`;
      markup += `<circle class="gn-halo" r="${HUB_R + 7}" /><circle class="mm-shape mm-hub-shape" r="${HUB_R}" />`;
      markup += `<text class="mm-hub-count" y="4.5" text-anchor="middle">${t.methods.length}</text>`;
      h.caption.lines.forEach((ln, i) => {
        markup += `<text class="mm-hub-caption" x="${h.caption.x}" y="${(h.caption.y + i * 15).toFixed(1)}" text-anchor="${h.caption.anchor}">${esc(ln)}</text>`;
      });
      markup += `</g>`;
      t.methods.forEach((id) => {
        const m = byId.get(id);
        if (m) markup += methodNodeMarkup(m, at.get(id), lines.get(id), "catalogue", sel, near);
      });
    });
    svg.innerHTML = markup;
  }

  // One method node: square = runs by itself, circle = guided; filled with its count when it fires.
  function methodNodeMarkup(m, p, lines, mode, sel, near) {
    const S = METHOD_NODE;
    const square = m.kind === "runs_by_itself";
    const fired = mode === "project" && m.fired;
    const planned = m.status === "planned";
    const cls = `graph-node method-node${square ? " is-square" : " is-round"}${fired ? " is-fired" : ""}${planned ? " is-planned" : ""}${m.id === sel ? " is-selected" : ""}${near.has(m.id) ? " is-near" : ""}`;
    let markup = `<g class="${cls}" data-method-id="${esc(m.id)}" tabindex="0" role="button" aria-pressed="${m.id === sel}" aria-label="${esc(methodNodeLabel(m, mode))}" transform="translate(${p.x.toFixed(1)}, ${p.y.toFixed(1)})">`;
    markup += `<title>${esc(`${m.name}: ${m.purpose}`)}</title>`;
    markup += square
      ? `<rect class="gn-halo" x="${-S - 7}" y="${-S - 7}" width="${2 * S + 14}" height="${2 * S + 14}" rx="12" /><rect class="mm-shape" x="${-S}" y="${-S}" width="${2 * S}" height="${2 * S}" rx="8" />`
      : `<circle class="gn-halo" r="${S + 7}" /><circle class="mm-shape" r="${S}" />`;
    if (fired) markup += `<text class="mm-count" y="4.5" text-anchor="middle">${m.fire_count > 99 ? "99+" : m.fire_count}</text>`;
    lines.forEach((ln, i) => {
      markup += `<text class="gn-label" y="${(S + 14 + i * 13).toFixed(1)}" text-anchor="middle">${esc(ln)}</text>`;
    });
    if (planned) markup += `<text class="mm-planned" y="${(S + 14 + lines.length * 13).toFixed(1)}" text-anchor="middle">Planned</text>`;
    return markup + `</g>`;
  }

  function renderMethodLegend(mode) {
    const box = $("methodMapLegend");
    const icon = (inner) => `<svg width="22" height="22" viewBox="-11 -11 22 22" aria-hidden="true">${inner}</svg>`;
    const sq = (cls) => icon(`<rect class="mm-shape" x="-8" y="-8" width="16" height="16" rx="4" />`).replace("<svg", `<svg class="method-leg ${cls}"`);
    const ci = (cls) => icon(`<circle class="mm-shape" r="8" />`).replace("<svg", `<svg class="method-leg ${cls}"`);
    const hubs = mode === "catalogue" && ((methodMapData() || {}).tasks || []).length > 0;
    box.innerHTML = `<div class="legend-row">
      ${hubs ? `<span class="leg-item">${icon(`<circle class="mm-shape mm-hub-shape" r="9" />`)}<span>Large circle: a research task, with the number of methods around it that help with it</span></span>` : ""}
      <span class="leg-item">${sq("")}<span class="term" data-term="selfrun">Runs by itself</span></span>
      <span class="leg-item">${ci("")}<span class="term" data-term="guided">Guided</span></span>
      ${mode === "project" ? `<span class="leg-item">${ci("is-fired")}<span>Filled, with a count: <span class="term" data-term="fires">fires</span> for this project</span></span>` : ""}
      <span class="leg-item">${ci("is-planned")}<span>Dashed: planned, not built yet</span></span>
      <span class="leg-item"><svg width="28" height="10" viewBox="0 0 28 10" aria-hidden="true"><line class="mm-edge" x1="1" y1="5" x2="22" y2="5" /><path class="mm-arrow-head" d="M21 1.5 L27 5 L21 8.5 z" /></svg><span>Feeds into${hubs ? " (shown for the method you select)" : ""}</span></span>
      <span class="leg-item">${icon(`<circle class="gn-legend-halo" r="9" /><circle class="mm-shape" r="5" />`)}<span>Blue halo: what you selected</span></span>
    </div>
    <p class="muted legend-hint">Click a ${hubs ? "task or a method" : "method"} to see its card. Click empty space or press Esc to see the whole map again.</p>`;
  }

  const reEscape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  // The ids named in a firing become buttons: a hypothesis opens its card, a claim its quote.
  function methodLinkIds(text, targets) {
    const ws = state.workspace || {};
    const hyps = new Set((ws.hypotheses || []).map((h) => h.id));
    const claims = new Set((ws.claims || []).map((c) => c.id));
    const known = [...new Set(targets)].filter((id) => hyps.has(id) || claims.has(id)).sort((a, b) => b.length - a.length);
    const html = esc(text);
    if (!known.length) return html;
    const alternatives = known.map((id) => reEscape(esc(id))).join("|");
    const re = new RegExp(`(^|[^\\w-])(${alternatives})(?![\\w-])`, "g");
    return html.replace(re, (_all, pre, id) => pre + (hyps.has(id)
      ? `<button type="button" class="link-btn" data-hyp-card="${id}">${id}</button>`
      : `<button type="button" class="link-btn" data-method-claim="${id}">${id}</button>`));
  }

  function methodFiringsHtml(m) {
    const item = (f) => `<li>${methodLinkIds(f.why, f.targets)}<div class="muted">${esc(f.found)}</div></li>`;
    const first = m.firings.slice(0, 4).map(item).join("");
    const rest = m.firings.slice(4);
    return `<ul class="method-firings">${first}</ul>${rest.length ? `<details class="learn-more"><summary>Show ${rest.length} more</summary><ul class="method-firings">${rest.map(item).join("")}</ul></details>` : ""}`;
  }

  function methodCardHtml(m, mode, data) {
    const kind = METHOD_KIND_WORDS[m.kind] || { term: "", title: m.kind, lower: m.kind };
    const planned = m.status === "planned";
    let badge;
    if (planned) badge = `<span class="badge badge-warn">Planned</span>`;
    else if (mode === "project") badge = m.fired ? `<span class="badge badge-success">Fired</span>` : `<span class="badge badge-muted">Not fired</span>`;
    else badge = `<span class="badge badge-muted">Built</span>`;
    const demo = data.demo && data.demo.counts && data.demo.counts[m.id];
    const demoWord = data.demo && data.demo.vaults && data.demo.vaults.length > 1 ? "Demo projects" : "Demo project";
    const task = (data.tasks || []).find((t) => t.id === m.task);
    const glossary = m.term && GLOSSARY[m.term] ? `<dt>Key word</dt><dd><span class="term" data-term="${esc(m.term)}">${esc(GLOSSARY[m.term][0])}</span></dd>` : "";
    const facts = `<dl class="fact-list">
        <dt>Kind</dt><dd><span class="term" data-term="${esc(kind.term)}">${esc(kind.title)}</span></dd>
        <dt>Research step</dt><dd>${esc(METHOD_STEP_WORDS[m.step] || m.step)}</dd>
        ${task ? `<dt>Helps with</dt><dd>${mode === "catalogue" ? `<button type="button" class="link-btn" data-method-select="task:${esc(task.id)}">${esc(task.name)}</button>` : esc(task.name)}</dd>` : ""}
        ${glossary}
        <dt>Source</dt><dd>${esc(m.source)}${m.source_checked ? "" : ` <span class="muted">(reference not yet checked against the original)</span>`}</dd>
        <dt>Roadmap item</dt><dd><button type="button" class="link-btn" data-goto-view="project" title="Open the roadmap, where this item is listed">${esc(m.feature)}</button></dd>
        ${demo ? `<dt>${demoWord}</dt><dd>${demo.firings ? `fired ${demo.firings} ${demo.firings === 1 ? "time" : "times"}` : "never fired"}</dd>` : ""}
      </dl>`;
    const chips = (ids) => ids.map((id) => {
      const t = data.methods.find((x) => x.id === id);
      return `<button type="button" class="chip-link" data-method-select="${esc(id)}">${esc(t ? t.short : id)}</button>`;
    }).join(" ");
    const fedBy = data.methods.filter((x) => (x.feeds_into || []).includes(m.id)).map((x) => x.id);

    let body = "";
    if (mode === "catalogue") {
      body += `<div class="section-label">When it helps</div><p>${esc(m.when_to_use)}</p>`;
      if (planned && m.planned_note) body += `<div class="section-label">Not built yet</div><p class="muted">${esc(m.planned_note)}</p>`;
      if ((m.feeds_into || []).length) body += `<div class="section-label">Feeds into</div><div class="method-chips">${chips(m.feeds_into)}</div>`;
      if (fedBy.length) body += `<div class="section-label">Fed by</div><div class="method-chips">${chips(fedBy)}</div>`;
    } else if (planned) {
      body += `<div class="section-label">Not built yet</div><p class="muted">${esc(m.planned_note || "This method is planned.")}</p>`;
      body += m.fired
        ? `<div class="section-label">Where it would help in this project</div>${methodFiringsHtml(m)}`
        : `<div class="section-label">What would make it fire</div><p>It fires when ${esc(m.fires_when)}</p>`;
    } else if (m.fired) {
      body += `<div class="section-label">Why it fired</div>${methodFiringsHtml(m)}`;
      body += `<div class="section-label">Next step</div><button type="button" class="btn btn-primary btn-sm" data-method-next>${esc(m.next_step.label)}</button>`;
    } else {
      body += `<div class="section-label">What would make it fire</div><p>It fires when ${esc(m.fires_when)}</p>`;
    }
    return `<div class="method-card" data-method-card="${esc(m.id)}">
        ${badge}
        <h3>${esc(m.name)}</h3>
        <p class="muted">${esc(m.purpose)}</p>
        ${facts}
        ${body}
      </div>`;
  }

  function methodTaskCardHtml(t, data) {
    const byId = new Map(data.methods.map((m) => [m.id, m]));
    const nPlanned = t.methods.filter((id) => (byId.get(id) || {}).status === "planned").length;
    const chips = t.methods.map((id) => `<button type="button" class="chip-link" data-method-select="${esc(id)}">${esc((byId.get(id) || { short: id }).short)}</button>`).join(" ");
    return `<div class="method-card" data-method-card="task:${esc(t.id)}">
        <span class="badge badge-muted">Research task</span>
        <h3>${esc(t.name)}</h3>
        <p class="muted">${esc(t.purpose)}</p>
        <div class="section-label">Methods for this task</div>
        <div class="method-chips">${chips}</div>
        <p class="muted">${t.methods.length - nPlanned} built${nPlanned ? `, ${nPlanned} planned` : ""}. Click a method to see when it helps.</p>
      </div>`;
  }

  function renderMethodInspector() {
    const data = methodMapData();
    const m = data && state.methodSelected ? data.methods.find((x) => x.id === state.methodSelected) : null;
    const t = !m && methodMode() === "catalogue" ? methodTaskOf(state.methodSelected) : null;
    const box = $("methodInspectorContent");
    $("methodInspectorEmpty").classList.toggle("hidden", Boolean(m || t));
    $("methodInspectorHint").textContent = methodMode() === "catalogue"
      ? "Click a research task or a method on the map to see what it is for and when it helps."
      : "Click a method on the map to see what it does and why it fired for this project, or what would make it fire.";
    box.classList.toggle("hidden", !(m || t));
    if (!m && !t) { box.innerHTML = ""; return; }
    box.innerHTML = m ? methodCardHtml(m, methodMode(), data) : methodTaskCardHtml(t, data);
    box.querySelectorAll("[data-method-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.methodClaim)));
    box.querySelectorAll("[data-method-select]").forEach((b) => b.addEventListener("click", () => selectMethod(b.dataset.methodSelect)));
    const next = m && box.querySelector("[data-method-next]");
    if (next) next.addEventListener("click", () => runMethodNextStep(m));
  }

  // The next step of a fired method opens the place where the researcher does the work.
  function runMethodNextStep(m) {
    const ws = state.workspace || {};
    const hyps = new Set((ws.hypotheses || []).map((h) => h.id));
    const claims = new Set((ws.claims || []).map((c) => c.id));
    const targets = (m.firings[0] && m.firings[0].targets) || [];
    const hyp = targets.find((id) => hyps.has(id));
    const claim = targets.find((id) => claims.has(id));
    switch (m.next_step.action) {
      case "edit_hypothesis":
        switchView("ach");
        activateAchSubTab("ach-hypotheses");
        openHypEditor(hyp || null);
        break;
      case "open_hypothesis":
        if (hyp) openHypothesisCard(hyp);
        break;
      case "open_claim":
        if (claim) openClaimProofModal(claim);
        break;
      case "open_ach":
        switchView("ach");
        activateAchSubTab("ach-matrix");
        break;
      case "open_consequence":
        switchView("ach");
        activateAchSubTab("ach-consequence");
        break;
      case "combine":
        openCombineDialog(targets.filter((id) => hyps.has(id)));
        break;
      case "show_findings":
        activateLinterSubTab("linter-findings");
        break;
      case "new_rival_hypothesis": {
        // A new hypothesis in the same competing group, so the two are compared from the start.
        const h = (ws.hypotheses || []).find((x) => x.id === hyp);
        switchView("ach");
        activateAchSubTab("ach-hypotheses");
        openHypEditor(null);
        if (h) {
          $("hypEditGroup").value = h.competing_group || "";
          $("hypEditContext").value = h.competing_group
            ? `A rival to ${h.id}: another explanation for the same question.`
            : `A rival to ${h.id}. Give ${h.id} and this hypothesis the same competing group, so they are compared.`;
        }
        break;
      }
      default:
        break;
    }
  }

  function activateLinterSubTab(subpanelId) {
    const group = $("linterSubTabs");
    group.querySelectorAll(".sub-tab").forEach((t) => t.classList.toggle("active", t.dataset.subpanel === subpanelId));
    group.parentElement.querySelectorAll(":scope > .sub-panel").forEach((p) => p.classList.toggle("active", p.id === subpanelId));
    if (subpanelId === "linter-methods") renderMethodMap();
  }

  const methodMapShown = () => state.activeView === "linter" && $("linter-methods").classList.contains("active");

  function selectMethod(id, { refocus = false } = {}) {
    state.methodSelected = id;
    renderMethodMap();
    if (refocus) {
      const g = [...$("methodMapSvg").querySelectorAll(".method-node")].find((x) => x.dataset.methodId === id);
      if (g) g.focus();
    }
  }

  function clearMethodSelection() {
    if (!state.methodSelected) return false;
    state.methodSelected = null;
    renderMethodMap();
    return true;
  }

  function setMethodMode(mode) {
    state.methodMode = mode;
    renderMethodMap();
  }

  function bindMethodMap() {
    const svg = $("methodMapSvg");
    svg.addEventListener("click", (ev) => {
      const g = ev.target.closest(".method-node");
      if (!g) { clearMethodSelection(); return; }
      selectMethod(g.dataset.methodId);
      // One column (phones, narrow windows): the card sits below the map, so bring it into view.
      const panel = $("methodInspector");
      if (panel.getBoundingClientRect().top >= window.innerHeight - 40) {
        const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        panel.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
      }
    });
    svg.addEventListener("keydown", (ev) => {
      const g = ev.target.closest && ev.target.closest(".method-node");
      if (!g || (ev.key !== "Enter" && ev.key !== " ")) return;
      ev.preventDefault();
      selectMethod(g.dataset.methodId, { refocus: true });
    });
    document.querySelectorAll("#methodModeGroup [data-method-mode]").forEach((b) => {
      b.addEventListener("click", () => setMethodMode(b.dataset.methodMode));
    });
    // The generic sub-tab handler has already switched the panel when this runs.
    document.querySelector('#linterSubTabs [data-subpanel="linter-methods"]').addEventListener("click", () => renderMethodMap());
    document.querySelectorAll("[data-open-method-catalogue]").forEach((b) => {
      b.addEventListener("click", () => {
        state.methodMode = "catalogue";
        switchView("linter");
        activateLinterSubTab("linter-methods");
      });
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !$("modalBackdrop").classList.contains("hidden") || !methodMapShown()) return;
      if (document.activeElement && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
      clearMethodSelection();
    });
    // Redraw when the width changes enough to switch between the wide and the narrow layout.
    let frame = 0;
    window.addEventListener("resize", () => {
      if (frame || !methodMapShown()) return;
      frame = requestAnimationFrame(() => { frame = 0; renderMethodMap(); });
    }, { passive: true });
  }

  function renderLinterView() {
    const l = state.workspace.linter, s = l.summary;
    $("linterKpiGrid").innerHTML = `
      <div class="kpi-card" title="100 = no findings. Each finding lowers it: must fix −18, should check −6, note −2."><div class="kpi-lbl">Overall score</div><div class="kpi-val" style="color:${l.healthy ? "var(--good)" : "var(--bad)"}">${l.score}/100</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Must fix</div><div class="kpi-val" style="color:var(--bad)">${s.errors}</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Should check</div><div class="kpi-val" style="color:var(--warn)">${s.warnings}</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Notes</div><div class="kpi-val" style="color:var(--accent)">${s.info}</div></div>
    `;
    renderIntervalPlots();
    renderLinterIssues();
  }

  const humanizeQty = (q) => String(q || "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  const fmtNum = (v) => {
    const a = Math.abs(v);
    if (a === 0) return "0";
    if (a >= 1000) return Math.round(v).toLocaleString("en-US");
    if (a < 0.01) return v.toExponential(1);
    return String(Number(v.toPrecision(3)));
  };

  function renderIntervalPlots() {
    const groups = state.workspace.linter.quantity_intervals || {}, keys = Object.keys(groups);
    if (!keys.length) { $("intervalPlotsContainer").innerHTML = `<p class="muted">No numbers with units found in your claims yet.</p>`; return; }
    $("intervalPlotsContainer").innerHTML = keys.map((qty) => {
      const g = groups[qty], ms = g.measurements || [];
      if (!ms.length) return "";
      // Bars are drawn on one shared scale, in the unit of the first measurement.
      const ref = ms.find((m) => m.canonical_value) || ms[0];
      const factor = ref.canonical_value ? ref.raw_value / ref.canonical_value : 1;
      const unit = ref.raw_unit || "";
      const lo = (m) => (m.low === null ? m.canonical_value : m.low);
      const hi = (m) => (m.high === null ? m.canonical_value : m.high);
      const minV = Math.min(...ms.map(lo)), maxV = Math.max(...ms.map(hi));
      const span = maxV - minV || Math.abs(maxV) * 0.2 || 1;
      const x0 = minV - span * 0.15, x1 = maxV + span * 0.15;
      const pct = (v) => ((v - x0) / (x1 - x0)) * 100;
      const color = g.compatible ? "var(--good)" : "var(--bad)";
      const rows = ms.map((m) => {
        const l = pct(lo(m)), w = Math.max(1.5, pct(hi(m)) - l), c = pct(m.canonical_value);
        return `
          <div class="iv-label"><button type="button" class="btn btn-ghost btn-sm mono iv-claim" data-open-claim="${esc(m.claim_id)}" title="Open the quote">${esc(m.claim_id)}</button><span class="muted">${esc(m.source)}</span></div>
          <div class="iv-track" role="img" aria-label="${esc(m.claim_id)}: ${esc(m.raw_value)} ± ${esc(m.raw_uncertainty)} ${esc(m.raw_unit)}">
            <div class="iv-bar" style="left:${l.toFixed(1)}%;width:${w.toFixed(1)}%;background:${color};"></div>
            <div class="iv-dot" style="left:${c.toFixed(1)}%;"></div>
          </div>
          <div class="iv-value mono">${esc(m.raw_value)} ± ${esc(m.raw_uncertainty)} ${esc(m.raw_unit)}</div>`;
      }).join("");
      const ticks = [x0 + (x1 - x0) * 0.1, (x0 + x1) / 2, x1 - (x1 - x0) * 0.1];
      const axis = `
          <div></div>
          <div class="iv-axis">${ticks.map((t) => `<span style="left:${pct(t).toFixed(1)}%;">${esc(fmtNum(t * factor))}</span>`).join("")}</div>
          <div class="iv-value muted">${esc(unit)}</div>`;
      return `<div class="interval-group">
        <div class="iv-head"><strong>${esc(humanizeQty(qty))}</strong><span class="badge ${g.compatible ? "badge-success" : "badge-danger"}">${g.compatible ? "Can all be true" : "Contradict each other"}</span></div>
        <div class="iv-grid">${rows}${axis}</div>
      </div>`;
    }).join("");
    $("intervalPlotsContainer").querySelectorAll("[data-open-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.openClaim)));
  }

  // Plain-language titles for checker codes (the code stays visible in the details for experts).
  const FINDING_TITLES = {
    "SHACL-PENDING-CANDIDATE": "Claim waiting for your approval",
    "PROV-QUOTE-MISMATCH": "Quote not found word-for-word on the cited page",
    "ECHO-UNTESTED-HYPOTHESIS": "Hypothesis never tested against counter-evidence",
    "TOULMIN-INCOMPLETE": "Argument is missing parts (reason, backing or limits)",
    "Z3-INTERVAL-CONTRADICTION": "Measurements contradict each other",
  };
  const findingTitle = (code) => FINDING_TITLES[code] || String(code || "").toLowerCase().replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase());
  const SEVERITY_LABEL = { error: "Must fix", warning: "Should check", info: "Note" };

  function renderLinterIssues() {
    const issues = state.workspace.linter.issues.filter((i) => state.linterSeverity === "ALL" || i.severity === state.linterSeverity);
    const sevBadge = (s) => (s === "error" ? "badge-danger" : s === "warning" ? "badge-warn" : "badge-info");
    $("linterIssuesList").innerHTML = issues.length
      ? issues.map((i) => {
          const tid = String(i.target_id || "");
          const open = /^H-/.test(tid)
            ? `<button type="button" class="btn btn-secondary btn-sm" data-hyp-card="${esc(tid)}">Open ${esc(tid)}</button>`
            : /^C-/.test(tid) ? `<button type="button" class="btn btn-secondary btn-sm" data-open-claim="${esc(tid)}">Open ${esc(tid)}</button>` : "";
          return `
          <details class="disclosure finding sev-${esc(i.severity)}">
            <summary><span class="finding-title">${esc(findingTitle(i.code))} <span class="muted mono finding-target">${esc(tid)}</span></span><span class="badge ${sevBadge(i.severity)}">${esc(SEVERITY_LABEL[i.severity] || i.severity)}</span></summary>
            <p style="margin:0 0 8px;">${esc(i.message)}</p>
            <div class="finding-foot">${open}<span class="muted mono" style="font-size:12px;">Rule: ${esc(i.code)}</span></div>
          </details>`;
        }).join("")
      : `<div class="empty-state-box">${uiIconSvg("shield_check", "view-heading-icon", 30)}<div class="muted">No findings in this filter.</div></div>`;
    $("linterIssuesList").querySelectorAll("[data-open-claim]").forEach((b) => b.addEventListener("click", () => openClaimProofModal(b.dataset.openClaim)));
  }

  /* =====================================================================
     VIEW 4: BENCHMARKS (PROGRESSIVE DISCLOSURE SUB-PANELS)
     ===================================================================== */
  function renderBenchmarksView() {
    const bm = state.workspace.benchmarks;
    const sel = $("ollamaModelSelect");
    const installed = (bm.ollama_models || []).filter((m) => !(m.capabilities || []).includes("embedding") || (m.capabilities || []).includes("completion"));
    const prevVal = sel.value;
    sel.innerHTML = installed.length ? installed.map((m) => `<option value="${esc(m.name)}">${esc(m.name)} (${m.size_gb} GB)</option>`).join("") : `<option value="">No local Ollama chat model</option>`;
    if (prevVal && installed.some((m) => m.name === prevVal)) sel.value = prevVal;
    else if (installed.some((m) => m.name === "qwen4:35b-a3b")) sel.value = "qwen4:35b-a3b";

    const pSel = $("profileDetailSelect");
    const prevProf = pSel.value;
    pSel.innerHTML = (bm.reference_profiles || []).map((p) => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("");
    if (prevProf) pSel.value = prevProf;

    renderBenchmarkRadarChart(bm.reference_profiles);
    renderBenchmarkScatterChart(bm.reference_profiles);
    renderResearcherDecisionGuide();
    renderSelectedModelProfile();
    renderLabEconomistSimulator();
    renderLiveBenchmarkRuns();
  }

  function renderResearcherDecisionGuide() {
    const guide = (state.workspace.benchmarks && state.workspace.benchmarks.researcher_guide) || {};
    const loc = guide.local_summary || { model: "qwen4:35b-a3b", score_text: "Measured Local", best_for: [] };
    const fr = guide.frontier_summary || { model: "Frontier Cloud", score_text: "Measured Frontier", best_for: [] };

    $("benchSummaryPlaybook").innerHTML = `
      <div class="profile-card" style="border-left:4px solid var(--good);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
          <strong>Use Local Model (${esc(loc.model)})</strong>
          <span class="badge badge-success">Measured ${esc(loc.score_text)} · €0</span>
        </div>
        <ul style="margin:0;padding-left:18px;font-size:13px;">${(loc.best_for || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      </div>
      <div class="profile-card" style="border-left:4px solid var(--violet);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
          <strong>Switch to Frontier (${esc(fr.model)})</strong>
          <span class="badge badge-info">Measured ${esc(fr.score_text)} · TLP:CLEAR Only</span>
        </div>
        <ul style="margin:0;padding-left:18px;font-size:13px;">${(fr.best_for || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      </div>`;

    $("benchDeterministicRule").innerHTML = `<strong>Safety Net:</strong> <span class="muted">${esc(guide.deterministic_rule || "")}</span>`;

    const tierBadge = (tier) => {
      if (tier === "strictly_local") return "badge-danger";
      if (tier === "local") return "badge-success";
      if (tier === "hybrid_frontier") return "badge-warn";
      if (tier === "frontier") return "badge-info";
      return "badge-info";
    };
    const fmtRunPill = (label, obj, caseId) => {
      if (!obj) return `<span class="badge badge-muted">${esc(label)}: ${caseId ? "Not run yet" : "Privacy Firewall"}</span>`;
      const cls = obj.passed ? "badge-success" : "badge-danger";
      return `<span class="badge ${cls}">${esc(label)}: ${obj.passed ? "PASS" : "FAIL"} (${Math.round(Number(obj.score || 0) * 100)}%)</span>`;
    };

    const scenarios = guide.scenarios || [];
    $("benchUseCaseGuide").innerHTML = scenarios.map((sc, idx) => `
      <details class="disclosure" style="margin-bottom:8px;"${idx < 2 ? " open" : ""}>
        <summary>
          <span><strong>${esc(sc.task)}</strong></span>
          <span class="badge ${tierBadge(sc.recommended_tier)}">${esc(sc.verdict_label)}</span>
        </summary>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0;">
          ${fmtRunPill("Local", sc.local_result, sc.case_id)}
          ${fmtRunPill("Frontier", sc.frontier_result, sc.case_id)}
        </div>
        <div class="quote-box" style="margin:6px 0;font-size:12px;"><strong>Concrete Example:</strong> ${esc(sc.example_question)}</div>
        <p class="muted" style="margin:4px 0 0;font-size:12px;"><strong>Why this matters in practice:</strong> ${esc(sc.why_plain)}</p>
      </details>`).join("");
  }

  function renderSelectedModelProfile() {
    const bm = state.workspace.benchmarks;
    const p = (bm.reference_profiles || []).find((x) => x.id === $("profileDetailSelect").value) || (bm.reference_profiles || [])[0];
    if (!p) return;
    $("modelProfilesContainer").innerHTML = `
      <div class="profile-card">
        <strong>${esc(p.label)}</strong>
        <div class="muted">${esc(p.active_params)} · ${esc(p.privacy)} · €${p.marginal_cost_eur_per_1m_tokens}/1M tok</div>
        <div class="profile-cols">
          <div><strong style="color:var(--good);">Strengths</strong><ul>${p.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
          <div><strong style="color:var(--warn);">Limitations</strong><ul>${p.limitations.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
        </div>
      </div>`;
  }

  function renderBenchmarkRadarChart(profiles) {
    const axes = [
      { key: "verbatim_quote_fidelity", label: "Quote Fidelity" },
      { key: "zero_hit_abstention", label: "Zero-Hit Refusal" },
      { key: "counter_evidence_steelman", label: "Counter-Evidence" },
      { key: "toulmin_ach_extraction", label: "Toulmin / ACH" },
      { key: "unit_equation_formalization", label: "Unit Formalize" },
      { key: "deep_formal_proof", label: "Formal Proofs" },
    ];
    const colors = { "qwen4:35b-a3b": "#2563eb", "edge-small-7b": "#d97706", "frontier-cloud": "#7c3aed", "hybrid-claimthinking-mesh": "#059669" };
    const suiteCases = (state.workspace.benchmarks && state.workspace.benchmarks.suite_cases) || [];
    const measuredRuns = (state.workspace.benchmarks && state.workspace.benchmarks.saved_local_runs) || [];
    const measuredOverlays = measuredRuns.map((r, mIdx) => {
      const scores = {};
      axes.forEach((ax, axIdx) => {
        const expectedId = `BM-0${axIdx + 1}`;
        const suiteDim = (suiteCases[axIdx] || {}).dimension;
        const found = (r.cases || []).find((c) => c.case_id === expectedId || c.dimension === ax.key || (suiteDim && c.dimension === suiteDim));
        scores[ax.key] = found ? Number(found.score || 0) : Number(r.overall_score || 0);
      });
      const isFrontier = r.origin === "measured_frontier_run";
      return {
        id: `${r.model} (${isFrontier ? "frontier" : "measured"})`,
        scores,
        color: isFrontier ? "#db2777" : (mIdx === 0 ? "#0891b2" : "#0ea5e9"),
        isMeasured: true,
      };
    });
    const series = [
      ...profiles.map((p) => ({
        id: `${p.id} (ref)`,
        scores: p.scores || {},
        color: colors[p.id] || "#2563eb",
        isMeasured: false,
      })),
      ...measuredOverlays,
    ];
    const cx = 230, cy = 180, rMax = 104;
    let svg = "";
    [0.25, 0.5, 0.75, 1.0].forEach((lvl) => {
      const pts = axes.map((_, i) => { const a = -Math.PI / 2 + (i / axes.length) * Math.PI * 2; return `${(cx + Math.cos(a) * rMax * lvl).toFixed(1)},${(cy + Math.sin(a) * rMax * lvl).toFixed(1)}`; }).join(" ");
      svg += `<polygon points="${pts}" fill="none" stroke="currentColor" stroke-opacity="0.16" />`;
    });
    axes.forEach((ax, i) => {
      const a = -Math.PI / 2 + (i / axes.length) * Math.PI * 2;
      const cosA = Math.cos(a), sinA = Math.sin(a);
      svg += `<line x1="${cx}" y1="${cy}" x2="${(cx + cosA * rMax).toFixed(1)}" y2="${(cy + sinA * rMax).toFixed(1)}" stroke="currentColor" stroke-opacity="0.2" />`;
      const lx = cx + cosA * (rMax + 26);
      const ly = cy + sinA * (rMax + 20) + (Math.abs(sinA) < 0.2 ? 4 : sinA > 0 ? 6 : -2);
      const anchor = Math.abs(cosA) < 0.25 ? "middle" : cosA > 0 ? "start" : "end";
      svg += `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" font-size="11" font-weight="600" fill="currentColor" text-anchor="${anchor}">${esc(ax.label)}</text>`;
    });
    series.forEach((p) => {
      const pts = axes.map((ax, i) => { const a = -Math.PI / 2 + (i / axes.length) * Math.PI * 2; return `${(cx + Math.cos(a) * rMax * (p.scores[ax.key] || 0)).toFixed(1)},${(cy + Math.sin(a) * rMax * (p.scores[ax.key] || 0)).toFixed(1)}`; }).join(" ");
      const dash = p.isMeasured || !measuredOverlays.length ? "" : ' stroke-dasharray="4 3"';
      const fillOp = p.isMeasured ? "0.18" : (measuredOverlays.length ? "0.05" : "0.14");
      const strokeW = p.isMeasured ? "2.8" : (measuredOverlays.length ? "1.5" : "2.2");
      svg += `<polygon points="${pts}" fill="${p.color}" fill-opacity="${fillOp}" stroke="${p.color}" stroke-width="${strokeW}"${dash} />`;
    });
    $("benchmarkRadarSvg").innerHTML = svg;
    $("radarLegend").innerHTML = series.map((p) => `<span class="leg-item"><span class="swatch" style="background:${p.color}"></span>${esc(p.id)}</span>`).join("");
  }

  function renderBenchmarkScatterChart(profiles) {
    const padL = 56, padB = 45, w = 460, h = 320, plotW = w - padL - 25, plotH = h - padB - 30;
    let svg = `<line x1="${padL}" y1="22" x2="${padL}" y2="${h - padB}" stroke="currentColor" stroke-opacity="0.4" /><line x1="${padL}" y1="${h - padB}" x2="${w - 20}" y2="${h - padB}" stroke="currentColor" stroke-opacity="0.4" />`;
    svg += `<text x="${padL}" y="${h - 16}" font-size="10.5" fill="currentColor" opacity="0.65">€0 (Local Free)</text>`;
    svg += `<text x="${w - 22}" y="${h - 16}" font-size="10.5" fill="currentColor" opacity="0.65" text-anchor="end">€12+ / 1M Tokens (Cloud)</text>`;
    const cols = { "qwen4:35b-a3b": "#2563eb", "edge-small-7b": "#d97706", "frontier-cloud": "#7c3aed", "hybrid-claimthinking-mesh": "#059669" };
    profiles.forEach((p) => {
      const vals = Object.values(p.scores), avg = vals.reduce((a, b) => a + b, 0) / vals.length;
      const x = padL + Math.min(1, p.marginal_cost_eur_per_1m_tokens / 14) * plotW, y = 26 + (1 - avg) * plotH;
      const dy = p.id === "hybrid-claimthinking-mesh" ? 18 : 4;
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="8" fill="${cols[p.id] || "#2563eb"}" stroke="#fff" stroke-width="2" />`;
      svg += `<text x="${(x + (x > w - 150 ? -12 : 12)).toFixed(1)}" y="${(y + dy).toFixed(1)}" font-size="11" font-weight="600" fill="currentColor" text-anchor="${x > w - 150 ? "end" : "start"}">${esc(p.id)} (${Math.round(avg * 100)}%)</text>`;
    });
    $("benchmarkScatterSvg").innerHTML = svg;
  }

  function renderLabEconomistSimulator() {
    const res = Number($("simResRange").value), papers = Number($("simPapersRange").value), tlpPct = Number($("simTlpRange").value);
    $("simResVal").textContent = String(res); $("simPapersVal").textContent = String(papers); $("simTlpVal").textContent = `${tlpPct}%`;
    const total = res * papers, redPapers = Math.round(total * (tlpPct / 100)), localHandled = redPapers + Math.round((total - redPapers) * 0.85);
    $("simResultsBox").innerHTML = `
      <div class="kpi-card"><div class="kpi-lbl">Naive Cloud Seats</div><div class="kpi-val" style="color:var(--bad)">€${res * 100}/mo</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Hybrid Pooled Seat</div><div class="kpi-val" style="color:var(--good)">€100/mo</div><div class="muted">€${(100 / res).toFixed(2)}/person</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Local qwen4:35b-a3b</div><div class="kpi-val">${localHandled} papers</div><div class="muted">${redPapers} air-gapped</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Frontier Escalations</div><div class="kpi-val">${total - localHandled} tasks</div></div>
    `;
  }

  function renderLiveBenchmarkRuns() {
    const bm = state.workspace.benchmarks || {};
    $("frontierPromptPre").textContent = bm.frontier_prompt || "";
    const runs = bm.saved_local_runs || [];
    if (!runs.length) {
      $("benchHeadToHead").innerHTML = "";
      $("liveBenchmarkResults").innerHTML = `<p class="muted">No live runs yet. Run Ollama locally above or use the Frontier Self-Benchmark prompt below.</p>`;
      return;
    }
    $("benchHeadToHead").innerHTML = `
      <div class="table-scroll" style="margin-bottom:10px;">
        <table class="data-table">
          <thead><tr><th>Model</th><th>Origin</th><th>Score</th><th>Passed</th><th>Throughput / Client</th></tr></thead>
          <tbody>${runs.map((r) => {
            const isFrontier = r.origin === "measured_frontier_run";
            const badgeCls = isFrontier ? "badge-info" : "badge-success";
            const metricText = Number(r.avg_tokens_per_sec || 0) > 0
              ? `${r.avg_tokens_per_sec} tok/s · ${(Number(r.total_latency_ms || 0) / 1000).toFixed(1)}s`
              : `${esc(r.agent_client || "subscription-cli")} · ${(Number(r.total_latency_ms || 0) / 1000).toFixed(1)}s`;
            return `<tr>
              <td><strong>${esc(r.model)}</strong></td>
              <td><span class="badge ${badgeCls}">${esc(r.origin || "measured_local_run")}</span></td>
              <td class="mono"><strong>${Math.round(Number(r.overall_score || 0) * 100)}%</strong></td>
              <td class="mono">${r.passed_cases}/${r.total_cases}</td>
              <td class="mono">${metricText}</td>
            </tr>`;
          }).join("")}</tbody>
        </table>
      </div>`;
    $("liveBenchmarkResults").innerHTML = runs.map((r, idx) => {
      const isFrontier = r.origin === "measured_frontier_run";
      const pillCls = isFrontier ? "badge-info" : "badge-success";
      const pillLabel = isFrontier ? `${r.agent_client || "frontier"}` : `${r.avg_tokens_per_sec || 0} tok/s`;
      return `
      <details class="disclosure" style="margin-bottom:8px;"${idx < 2 ? " open" : ""}>
        <summary>
          <span><strong>${esc(r.model)}</strong> · ${r.passed_cases}/${r.total_cases} (${Math.round(Number(r.overall_score || 0) * 100)}%)</span>
          <span class="badge ${pillCls}">${esc(r.origin || "measured_local_run")} · ${esc(pillLabel)}</span>
        </summary>
        <div class="table-scroll" style="margin-top:6px;">
          <table class="data-table grid-table">
            <colgroup><col style="width:200px" /><col style="width:96px" /><col style="width:120px" /><col /></colgroup>
            <thead><tr><th>Case</th><th>Result</th><th>Latency</th><th>Detail</th></tr></thead>
            <tbody>${(r.cases || []).map((c) => `<tr><td class="mono">${esc(c.case_id)}</td><td><span class="badge ${c.passed ? "badge-success" : "badge-danger"}">${c.passed ? "PASS" : "FAIL"}</span></td><td class="mono">${c.latency_ms} ms</td><td>${esc(c.detail)}</td></tr>`).join("")}</tbody>
          </table>
        </div>
      </details>`;
    }).join("");
  }

  /* =====================================================================
     VIEW 5: SEARCH & DMS
     ===================================================================== */
  async function runSearchUI() {
    const q = $("searchQueryInput").value.trim(), probe = $("counterProbeToggle").checked;
    if (state.isSnapshot) {
      const tokens = q.toLowerCase().split(/\s+/).filter((t) => t.length >= 2);
      const runClient = (useMaxims) => {
        const hits = [];
        state.workspace.claims.forEach((c) => {
          const low = `${c.title} ${c.statement} ${c.quote}`.toLowerCase();
          const sc = (tokens.length ? tokens.filter((t) => low.includes(t)).length / tokens.length : 0) + (useMaxims && c.kind === "empirical" ? 0.08 : 0);
          if (sc >= 0.25) hits.push({ doc_id: c.id, citation_key: c.source, page: c.page, quote: c.quote, verified: c.verified, score: Number(sc.toFixed(3)) });
        });
        return hits.sort((a, b) => b.score - a.score);
      };
      const withM = runClient(true), withoutM = runClient(false);
      renderSearchPayload({
        search: { found: withM.length > 0, evidenced_hits: withM.filter((h) => h.verified), unverified_hits: withM.filter((h) => !h.verified), synthesis: withM.length ? `Matched ${withM.filter((h) => h.verified).length} verified claim(s).` : "Nothing found above the evidence threshold." },
        counter_probe: probe ? { order_changed: JSON.stringify(withM.map((x) => x.doc_id)) !== JSON.stringify(withoutM.map((x) => x.doc_id)), with_maxims_top: withM.slice(0, 5).map((x) => ({ id: x.doc_id, citation: `${x.citation_key} p.${x.page}`, score: x.score })), without_maxims_top: withoutM.slice(0, 5).map((x) => ({ id: x.doc_id, citation: `${x.citation_key} p.${x.page}`, score: x.score })) } : null,
      });
      return;
    }
    const res = await apiGet(`/api/search?q=${encodeURIComponent(q)}&probe=${probe ? "1" : "0"}&space=${encodeURIComponent(state.activeSpaceId || "default")}&user=${encodeURIComponent($("activeUserInput").value.trim() || "researcher")}`);
    if (res.collab_audit) { state.workspace.collab_audit = res.collab_audit; renderCollabPanels(); }
    renderSearchPayload(res);
    const m = res.search.method;
    if (m && m.model && m.ready < m.total) refreshJobs(); // the rest is prepared in the background: show it
  }

  // How the search worked (CT-B60): never fall back to words without saying so.
  function searchMethodLine(m) {
    if (!m) return "";
    const term = `<span class="term" data-term="meaningsearch">by meaning</span>`;
    if (!m.by_meaning) return `<p class="muted search-method">Searched by words only, not ${term}. ${esc(m.note || "The pages are still being prepared for it.")}</p>`;
    const rest = m.ready < m.total ? ` ${m.ready} of ${m.total} pages and claims are ready for this; the rest was searched by words and is being prepared now.` : "";
    return `<p class="muted search-method">Searched ${term} and by words, with ${esc(m.model)} on this computer.${rest}</p>`;
  }

  function renderSearchPayload(res) {
    const r = res.search;
    const renderHits = (arr) => arr.length
      ? arr.map((h) => `<div class="mini-link-item"><strong>${esc(h.doc_id)} · ${esc(h.citation_key)} p.${esc(h.page)}</strong> <span class="badge ${h.verified ? "badge-success" : "badge-danger"}" title="${h.verified ? "The quote was found word-for-word on this page" : "The quote was NOT found word-for-word on this page"}">${h.verified ? "Quote verified" : "Quote not verified"}</span><div class="quote-box">${esc(h.quote)}</div></div>`).join("")
      : `<div class="quote-box">Nothing found above the evidence threshold.</div>`;
    let html = `${searchMethodLine(r.method)}<div class="two-col-grid"><div><div class="section-label">Verified evidence (word-for-word quotes)</div>${renderHits(r.evidenced_hits)}</div><div><div class="section-label">Summary of the results (not evidence)</div><div class="quote-box">${esc(r.synthesis)}</div></div></div>`;
    if (res.counter_probe) {
      const cp = res.counter_probe;
      html += `<details class="disclosure"><summary><span>With vs. without your <span class="term" data-term="maxims">method rules</span></span><span class="badge ${cp.order_changed ? "badge-warn" : "badge-info"}">${cp.order_changed ? "Ranking changed" : "Same ranking"}</span></summary><p class="muted" style="font-size:12px;margin:0 0 8px;">${cp.order_changed ? "Your method rules change which results come first. Check that they do not hide inconvenient evidence." : "Your method rules do not change the order of results."}</p><div class="search-split"><div class="toulmin-card"><div class="toulmin-role">With method rules</div>${cp.with_maxims_top.map((x) => `<div>${esc(x.id)} (${esc(x.citation)})</div>`).join("") || "None"}</div><div class="toulmin-card"><div class="toulmin-role">Without method rules</div>${cp.without_maxims_top.map((x) => `<div>${esc(x.id)} (${esc(x.citation)})</div>`).join("") || "None"}</div></div></details>`;
    }
    $("searchResultsContainer").innerHTML = html;
  }

  /* =====================================================================
     UPLOAD: drop zone, per-file progress, results, "Add the PDF" (CT-042)
     Rules mirror src/claimthinking/uploads.py; tests/test_uploads.py keeps them in sync.
     ===================================================================== */
  const UPLOAD_RULES = {
    allowed: [".pdf", ".docx", ".tex", ".md", ".txt", ".bib", ".png", ".jpg", ".jpeg", ".webp"],
    labels: { ".pdf": "PDF", ".docx": "Word", ".tex": "LaTeX", ".md": "Markdown", ".txt": "Plain text", ".bib": "BibTeX", ".png": "Image", ".jpg": "Image", ".jpeg": "Image", ".webp": "Image" },
    maxBytes: 100 * 1024 * 1024,
  };
  const TLP_PLAIN = { "TLP:RED": "Private", "TLP:AMBER": "My lab", "TLP:GREEN": "Collaborators", "TLP:CLEAR": "Public" };
  const fileSuffix = (name) => { const m = /\.[^.]+$/.exec(String(name || "")); return m ? m[0].toLowerCase() : ""; };
  const humanSize = (n) => (n >= 1024 * 1024 ? `${(n / (1024 * 1024)).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

  function clientCheckFile(f, onlyPdf = false) {
    const suf = fileSuffix(f.name);
    const allowed = onlyPdf ? [".pdf"] : UPLOAD_RULES.allowed;
    if (!allowed.includes(suf)) return `${suf || "Files without an extension"} ${suf ? "files are" : "are"} not supported. Allowed: ${allowed.join(", ")}.`;
    if (!f.size) return "The file is empty.";
    if (f.size > UPLOAD_RULES.maxBytes) return `${humanSize(f.size)} is larger than the limit of 100 MB per file.`;
    return "";
  }

  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
      reader.onerror = () => reject(new Error("The file could not be read from your disk."));
      reader.readAsDataURL(file);
    });
  }

  // XMLHttpRequest instead of fetch: only XHR reports upload progress.
  // A rejected promise always means "no answer at all" (err.network === true): the request may
  // or may not have reached the app. Retrying is safe because the server recognises files it
  // already has (same SHA-256) and never stores them twice.
  function postJsonWithProgress(path, body, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", path);
      xhr.setRequestHeader("Content-Type", "application/json");
      xhr.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      xhr.upload.onload = () => onProgress && onProgress(1);
      xhr.onload = () => {
        let json = null;
        try { json = JSON.parse(xhr.responseText || "{}"); } catch (_) { json = { error: xhr.responseText }; }
        resolve({ status: xhr.status, json });
      };
      xhr.onerror = () => {
        const err = new Error("The app on your computer did not answer.");
        err.network = true;
        reject(err);
      };
      xhr.send(JSON.stringify(body));
    });
  }

  async function checkAppReachable(timeoutMs = 3000) {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const res = await fetch("/api/health", { cache: "no-store", signal: ctrl ? ctrl.signal : undefined });
      // 404: an app from before /api/health answered. It is running, only older (CT-B27).
      if (res.status === 404) { renderAppUpdateBanner(true, null); return true; }
      return res.ok;
    } catch (_) {
      return false;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  // ---- Newer code on disk than in the running app (CT-B27) ----
  let lastCodeCheck = 0;
  async function checkAppVersion(force = false) {
    if (state.isSnapshot) return;
    if (!force && Date.now() - lastCodeCheck < 15000) return;
    lastCodeCheck = Date.now();
    let res;
    try { res = await fetch("/api/health", { cache: "no-store" }); } catch (_) { return; } // "not reachable" is shown elsewhere
    if (res.status === 404) { renderAppUpdateBanner(true, null); return; }
    if (!res.ok) return;
    const data = await res.json().catch(() => ({}));
    state.appCode = data.code || null;
    // A restart from the Tools menu is always offered in dev mode, not only when code changed.
    if ($("appRestartMenu")) $("appRestartMenu").classList.toggle("hidden", !(state.appCode && state.appCode.can_restart));
    renderAppUpdateBanner(!state.appCode || Boolean(state.appCode.code_outdated), state.appCode);
  }
  window.ctCheckAppVersion = checkAppVersion; // used by the browser check

  function renderAppUpdateBanner(outdated, info) {
    const box = $("appUpdateBanner");
    if (!box) return;
    const key = info ? `${info.started_at}|${info.commit_on_disk}` : "no-version";
    if (!outdated || sessionStorage.getItem("ct-update-dismissed") === key) { box.classList.add("hidden"); return; }
    box.dataset.key = key;
    const started = info && info.started_at ? new Date(info.started_at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
    const commits = info && info.commit_on_disk && info.commit_loaded && info.commit_on_disk !== info.commit_loaded
      ? ` (app: ${info.commit_loaded.slice(0, 7)}, on disk: ${info.commit_on_disk.slice(0, 7)})` : "";
    $("appUpdateText").textContent = info
      ? `The app on your computer still runs older code${started ? `, started ${started}` : ""}. Newer code is on disk${commits}. Restart the app to use it.`
      : "The app on your computer runs an older version than this page, so some buttons may fail. Restart it to use the new code.";
    const canRestart = Boolean(info && info.can_restart);
    $("appRestartBtn").classList.toggle("hidden", !canRestart);
    $("appRestartHelp").open = !canRestart;
    box.classList.remove("hidden");
  }

  async function restartAppFromPage(btn) {
    const jobs = $("jobsPill");
    if (jobs && !jobs.classList.contains("hidden") && !window.confirm("A background job is running. Restarting the app stops it. Restart anyway?")) return;
    await runBusy(btn, "Restarting…", async () => {
      const before = state.appCode && state.appCode.started_at;
      try {
        await apiPost("/api/dev/restart", {});
      } catch (err) {
        showToast(`Could not restart the app: ${err.message}`, "error");
        return;
      }
      const t0 = Date.now();
      while (Date.now() - t0 < 30000) {
        await new Promise((r) => setTimeout(r, 700));
        try {
          const r = await fetch("/api/health", { cache: "no-store" });
          if (r.ok) {
            const j = await r.json();
            if (j.code && j.code.started_at !== before) { location.reload(); return; }
          }
        } catch (_) { /* still starting */ }
      }
      showToast("The app did not come back within 30 seconds. Start it in the terminal: python3 scripts/restart_app.py", "error");
    });
  }

  function renderAppPill(ok) {
    const pill = $("uploadServerPill");
    if (!pill) return;
    setStatusClass(pill, `badge ${ok ? "badge-success" : "badge-danger"}`);
    pill.textContent = ok ? "App: connected" : "App: not reachable";
    pill.title = ok
      ? "This page is connected to the app running on your computer."
      : "This page cannot reach the app on your computer. Start it again in the terminal (claimthinking serve), then press Check again.";
    syncUploadCheckAgain();
  }

  async function refreshUploadStatus() {
    if (state.isSnapshot) return;
    renderAppPill(await checkAppReachable());
    refreshOllamaRuntimeStatus();
  }

  // Wait until the app answers again (it may be restarting). Shows a countdown on the row.
  async function waitForApp(row, rows, maxMs = 30000) {
    const started = Date.now();
    while (Date.now() - started < maxMs) {
      if (await checkAppReachable(2500)) { renderAppPill(true); return true; }
      renderAppPill(false);
      row.note = `No answer from the app on your computer. Waiting for it… (${Math.round((maxMs - (Date.now() - started)) / 1000)} s left)`;
      renderUploadProgress(rows);
      await new Promise((r) => setTimeout(r, 2000));
    }
    return false;
  }

  function selectedUploadTlp() {
    const r = document.querySelector('input[name="uploadTlp"]:checked');
    return r ? r.value : "TLP:RED";
  }

  const UP_STATE_TEXT = { waiting: "Waiting", reading: "Reading file", sending: "Sending", processing: "Reading the text…", done: "Added", warn: "Added, with a warning", known: "Already here", rejected: "Not added", error: "Failed" };
  const UP_FINISHED = ["done", "warn", "known", "rejected", "error"];

  function renderUploadProgress(rows) {
    const failed = rows.filter((r) => r.state === "error" && r.retryable).length;
    const busy = !!state.uploadBusy;
    $("uploadProgressList").innerHTML = (rows.length && (failed || state.uploadFinalizePending) && !busy ? `
      <div class="up-retry-bar">
        <span>${failed ? `${failed} file${failed === 1 ? "" : "s"} could not be sent.` : "The documents were added, but the search index was not updated."}</span>
        <button type="button" class="btn btn-primary btn-sm" data-retry-upload="all">${failed ? "Try again for all failed" : "Update search index"}</button>
      </div>` : "") + rows.map((r, i) => {
      const pct = r.state === "sending" ? Math.round((r.pct || 0) * 100) : UP_FINISHED.includes(r.state) || r.state === "processing" ? 100 : r.state === "reading" ? 5 : 0;
      const label = r.state === "sending" ? `Sending ${pct} %` : UP_STATE_TEXT[r.state] || r.state;
      const retry = r.state === "error" && r.retryable && !busy ? `<button type="button" class="btn btn-secondary btn-sm" data-retry-upload="${i}">Try again</button>` : "";
      return `<div class="up-row up-${esc(r.state)}">
        <div class="up-name"><strong>${esc(r.file.name)}</strong> <span class="muted">${esc(humanSize(r.file.size))} · ${esc(UPLOAD_RULES.labels[fileSuffix(r.file.name)] || "unsupported type")}</span></div>
        <div class="up-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="${esc(r.file.name)}"><div style="width:${pct}%;"></div></div>
        <div class="up-state">${esc(label)}${retry}</div>
        ${r.note ? `<div class="up-note">${esc(r.note)}</div>` : ""}
      </div>`;
    }).join("");
  }

  function renderUploadResult(added, refused) {
    const box = $("uploadResultBox");
    if (!added.length && !refused.length) { box.classList.add("hidden"); return; }
    const first = added[0];
    const fresh = added.filter((d) => !d.already_present).length;
    const known = added.length - fresh;
    const head = added.length
      ? [fresh ? `${fresh} document${fresh === 1 ? "" : "s"} added` : "", known ? `${known} already in this project` : ""].filter(Boolean).join(" · ")
      : "Nothing was added";
    box.innerHTML = `
      <div class="up-result-head"><strong>${esc(head)}</strong>${refused.length ? ` · <span class="text-bad">${refused.length} file${refused.length === 1 ? "" : "s"} not added</span>` : ""}</div>
      ${added.length ? `<ul class="up-added">${added.map((d) => `
        <li>
          <div class="up-added-main">
            <div><strong>${esc(d.title)}</strong> <span class="muted mono">${esc(d.id)}</span>
              <div class="muted" style="font-size:12px;">${esc(d.kind)} · ${d.pages} page${d.pages === 1 ? "" : "s"}${d.pages_without_text && d.pages_without_text.length ? ` · ${d.pages_without_text.length} without text` : ""}${d.has_pdf ? " · original PDF kept" : ""}</div>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" data-open-doc="${esc(d.id)}">Open</button>
          </div>
          ${(d.warnings || []).map((w) => `<div class="up-warning">⚠ ${esc(w)}</div>`).join("")}
        </li>`).join("")}</ul>` : ""}
      ${added.length ? `<div class="next-step">
        <div><strong>Next step: attach paragraphs to a hypothesis.</strong> Open a document, then choose <em>Use this paragraph</em> next to a paragraph: start a new hypothesis there, or quote it word for word as evidence.</div>
        <div class="next-step-actions">
          <button type="button" class="btn btn-primary btn-sm" data-open-doc="${esc(first.id)}">Open “${esc(String(first.title).slice(0, 40))}”</button>
          <button type="button" class="btn btn-ghost btn-sm" data-goto-view="ach">Go to 2 Hypotheses</button>
        </div>
      </div>` : ""}`;
    box.classList.remove("hidden");
    box.querySelectorAll("[data-open-doc]").forEach((b) => b.addEventListener("click", () => openDocumentReaderModal(b.dataset.openDoc, 1, "")));
  }

  // CT-B53: files added to the example project land inside the program folder. The server refuses
  // them without this confirmation; asking first saves sending a large file for nothing.
  function confirmExampleUpload() {
    state.exampleUploadConfirmed = false; // true only after a real answer, so an old page cannot claim one
    if (!(state.workspace && state.workspace.is_example_project)) return true;
    state.exampleUploadConfirmed = window.confirm(
      "This is the example project inside the program folder. Files you add here lie next to the public program code and could be published by mistake.\n\nAdd them here anyway?"
    );
    return state.exampleUploadConfirmed;
  }
  const EXAMPLE_NOT_ADDED = "Not added: this is the example project. Open your own folder first (see the note at the top of the page).";

  // Send one file. On "no answer" wait for the app (up to 30 s) and try once more by itself;
  // after that the row offers "Try again".
  async function sendUploadRow(r, rows, tlp) {
    r.retryable = false;
    r.note = "";
    r.state = "reading"; renderUploadProgress(rows);
    if (!r.b64) r.b64 = await readFileBase64(r.file);
    for (let attempt = 1; attempt <= 2; attempt += 1) {
      r.state = "sending"; r.pct = 0; renderUploadProgress(rows);
      try {
        const { status, json } = await postJsonWithProgress("/api/ingest/upload", {
          files: [{ filename: r.file.name, content_base64: r.b64 }],
          space_id: state.activeSpaceId || "default",
          tlp,
          refresh: false,
          example_project_ok: Boolean(state.exampleUploadConfirmed),
          researcher: $("activeUserInput").value.trim() || "researcher",
        }, (f) => {
          r.pct = f;
          if (f >= 1) r.state = "processing";
          renderUploadProgress(rows);
        });
        const results = (json && json.results) || [];
        const ok = results.filter((x) => x.status === "ok");
        if (status >= 400 || !ok.length) {
          r.state = status >= 500 ? "error" : "rejected";
          r.retryable = status >= 500;
          r.note = (results[0] && results[0].error) || (json && json.error) || `The app answered with error ${status}.`;
        } else {
          r.added = ok;
          r.b64 = "";
          const allKnown = ok.every((x) => x.already_present);
          r.state = allKnown ? "known" : ok.some((x) => (x.warnings || []).length) ? "warn" : "done";
          r.note = ok.length > 1 ? `${ok.length} references imported.` : "";
        }
        renderAppPill(true);
        return;
      } catch (err) {
        if (!err.network) { r.state = "error"; r.note = err.message; return; }
        r.state = "error";
        const back = attempt === 1 && (await waitForApp(r, rows));
        if (!back) {
          r.retryable = true;
          r.note = "The app on your computer did not answer, so it is unclear whether this file arrived. "
            + "Check that the app is still running (terminal: claimthinking serve), then press Try again. "
            + "A file that did arrive is recognised and not stored twice.";
          return;
        }
        r.note = "The app is reachable again. Trying once more…";
      }
    }
  }

  async function runUploadRows(rows, indices) {
    if (state.uploadBusy) { showToast("An upload is still running. Please wait until it has finished.", "warn"); return; }
    state.uploadBusy = true;
    state.uploadRows = rows;
    $("uploadResultBox").classList.add("hidden");
    const tlp = state.uploadTlp || selectedUploadTlp();
    try {
      for (const i of indices) {
        const r = rows[i];
        try {
          await sendUploadRow(r, rows, tlp);
        } catch (err) {
          r.state = "error"; r.retryable = false; r.note = err.message;
        }
        renderUploadProgress(rows);
      }
      const added = rows.flatMap((r) => r.added || []);
      if (added.some((d) => !d.already_present) || state.uploadFinalizePending) {
        try {
          const res = await apiPost("/api/ingest/finalize", { space_id: state.activeSpaceId || "default" });
          state.workspace = res.workspace;
          state.uploadFinalizePending = false;
          renderAll();
        } catch (err) {
          state.uploadFinalizePending = true;
          showToast(`Documents were added, but the search index could not be updated: ${err.message}`, "warn");
        }
      }
      // Failed sends are listed above with "Try again"; the summary names only final outcomes.
      renderUploadResult(added, rows.filter((r) => r.state === "rejected" || (r.state === "error" && !r.retryable)));
    } finally {
      state.uploadBusy = false;
      renderUploadProgress(rows);
    }
    $("uploadResultBox").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    if (state.isSnapshot) {
      showToast("This is a read-only snapshot. Start the app on your computer (claimthinking serve) to add documents.", "warn");
      return;
    }
    if (state.uploadBusy) { showToast("An upload is still running. Please wait until it has finished.", "warn"); return; }
    switchView("dms");
    state.uploadTlp = selectedUploadTlp();
    state.uploadFinalizePending = false;
    const rows = files.map((file) => ({ file, state: "waiting", pct: 0, note: "", added: [], retryable: false, b64: "" }));
    const toSend = [];
    rows.forEach((r, i) => {
      const problem = clientCheckFile(r.file);
      if (problem) { r.state = "rejected"; r.note = problem; } else toSend.push(i);
    });
    if (toSend.length && !confirmExampleUpload()) {
      toSend.forEach((i) => { rows[i].state = "rejected"; rows[i].note = EXAMPLE_NOT_ADDED; });
      $("uploadResultBox").classList.add("hidden");
      state.exampleBannerHidden = false; // the note names the way out, so show it again
      $("exampleProjectBanner").classList.remove("hidden");
      $("exampleProjectHelp").open = true;
      renderUploadProgress(rows);
      return;
    }
    renderUploadProgress(rows);
    await runUploadRows(rows, toSend);
  }

  function retryUploads(which) {
    const rows = state.uploadRows || [];
    const indices = which === "all"
      ? rows.map((r, i) => (r.state === "error" && r.retryable ? i : -1)).filter((i) => i >= 0)
      : [Number(which)].filter((i) => rows[i] && rows[i].state === "error" && rows[i].retryable);
    runUploadRows(rows, indices);
  }

  function bindUploadControls() {
    const zone = $("uploadDropZone"), input = $("multiFileInput");
    $("chooseFilesBtn").addEventListener("click", (e) => { e.stopPropagation(); input.click(); });
    $("uploadProgressList").addEventListener("click", (e) => {
      const b = e.target.closest("[data-retry-upload]");
      if (b) retryUploads(b.dataset.retryUpload);
    });
    $("uploadStatusRefreshBtn").addEventListener("click", (e) => runBusy(e.currentTarget, "Checking…", refreshUploadStatus));
    $("uploadAiWarmBtn").addEventListener("click", (e) => runBusy(e.currentTarget, "Waking up…", triggerOllamaWarmup));
    zone.addEventListener("click", (e) => { if (e.target !== input) input.click(); });
    // The drop zone "swallows" what it is given (decorative; CSS turns it off for reduced motion).
    const absorb = () => {
      zone.classList.remove("is-absorbing");
      void zone.offsetWidth; // restart the animation when files come in quick succession
      zone.classList.add("is-absorbing");
      clearTimeout(zone._absorbTimer);
      zone._absorbTimer = setTimeout(() => zone.classList.remove("is-absorbing"), 1400);
    };
    input.addEventListener("change", () => { const fs = Array.from(input.files || []); input.value = ""; if (fs.length) absorb(); uploadFiles(fs); });
    const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
    // Global drag & drop: files dropped anywhere in the app go to the upload of the active project.
    let depth = 0;
    window.addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth += 1; document.body.classList.add("is-dragging-files"); });
    window.addEventListener("dragover", (e) => { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; zone.classList.toggle("is-over", zone.contains(e.target)); });
    window.addEventListener("dragleave", (e) => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) { document.body.classList.remove("is-dragging-files"); zone.classList.remove("is-over"); } });
    window.addEventListener("drop", (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth = 0;
      document.body.classList.remove("is-dragging-files");
      zone.classList.remove("is-over");
      closeModal();
      if (e.dataTransfer.files && e.dataTransfer.files.length) absorb();
      uploadFiles(e.dataTransfer.files);
    });
    $("attachPdfInput").addEventListener("change", async () => {
      const input2 = $("attachPdfInput");
      const f = (input2.files || [])[0];
      input2.value = "";
      const target = state.attachPdfTarget;
      if (!f || !target) return;
      await attachPdfToDocument(target.id, f, target.reopenReader);
    });
  }

  function startAttachPdf(paperId, reopenReader = false) {
    if (state.isSnapshot) { showToast("Adding a PDF needs the app running on your computer.", "warn"); return; }
    state.attachPdfTarget = { id: paperId, reopenReader };
    $("attachPdfInput").click();
  }

  async function attachPdfToDocument(paperId, file, reopenReader) {
    const problem = clientCheckFile(file, true);
    if (problem) { showToast(`Not added: ${problem}`, "error"); return; }
    if (!confirmExampleUpload()) { showToast(EXAMPLE_NOT_ADDED, "warn"); return; }
    showToast(`Adding ${file.name} to ${paperId}…`);
    try {
      const b64 = await readFileBase64(file);
      const { status, json } = await postJsonWithProgress("/api/papers/attach_pdf", {
        space_id: state.activeSpaceId || "default",
        id: paperId,
        filename: file.name,
        content_base64: b64,
        example_project_ok: Boolean(state.exampleUploadConfirmed),
        researcher: $("activeUserInput").value.trim() || "researcher",
      });
      if (status >= 400) { showToast(`PDF not added: ${(json && json.error) || status}`, "error"); return; }
      state.workspace = json.workspace;
      renderAll();
      const quoteLine = json.quotes_checked ? `${json.quotes_found} of ${json.quotes_checked} quotes of this document were found in the PDF.` : "";
      if ((json.warnings || []).length) {
        openModal(`PDF added to ${paperId}, please check`, `
          <p>The PDF is stored and shown in the reader. The document's text and its verified quotes stay unchanged.</p>
          ${quoteLine ? `<p class="muted">${esc(quoteLine)}</p>` : ""}
          ${json.warnings.map((w) => `<div class="up-warning">⚠ ${esc(w)}</div>`).join("")}
          <p style="margin-top:12px;"><button type="button" class="btn btn-primary btn-sm" data-open-doc="${esc(paperId)}">Open in the reader</button></p>`);
        $("modalBody").querySelectorAll("[data-open-doc]").forEach((b) => b.addEventListener("click", () => openDocumentReaderModal(paperId, 1, "", { mode: "split" })));
      } else {
        showToast(`PDF added to ${paperId}. ${quoteLine}`, "success");
        if (reopenReader) openDocumentReaderModal(paperId, 1, "", { mode: "split" });
      }
    } catch (err) {
      showToast(`PDF not added: ${err.message}`, "error");
    }
  }

  function renderDMSView() {
    const ws = state.workspace;
    const papers = ws.papers || [];
    const view = $("view-dms");
    const empty = !papers.length;
    view.classList.toggle("dms-empty", empty);
    $("uploadEmptyHint").textContent = empty
      ? "This project has no documents yet. Start with the papers you work with: several files at once are fine, up to 100 MB each."
      : "Several files at once are fine. Up to 100 MB per file.";

    const tl = ws.thematic_links || { paper_links: [], hypothesis_affinities: [] };
    $("thematicSummaryPill").textContent = `${(tl.paper_links || []).length} links`;
    $("thematicLinksBox").innerHTML = `
      <div><div class="section-label">Documents on similar topics</div>${(tl.paper_links || []).slice(0, 5).map((l) => `<div class="mini-link-item"><strong>${esc(l.source)} ↔ ${esc(l.target)}</strong> <span class="badge badge-info" title="Similarity from 0 to 1">${l.score}</span></div>`).join("") || `<p class="muted">None yet.</p>`}</div>
      <div><div class="section-label">Documents that may fit a hypothesis</div>${(tl.hypothesis_affinities || []).slice(0, 5).map((a) => `<div class="mini-link-item"><strong>${esc(a.paper_id)} → ${esc(a.hypothesis_id)}</strong> <span class="badge ${a.already_linked_via_claim ? "badge-success" : "badge-warn"}" title="${a.already_linked_via_claim ? "Already linked through a quoted claim" : "Not linked yet: worth a look"}">${a.score}</span></div>`).join("") || `<p class="muted">None yet.</p>`}</div>
    `;

    const activeId = state.activeSpaceId || "default";
    $("dmsCountPill").textContent = `${papers.length} document${papers.length === 1 ? "" : "s"}`;
    const limit = state.showAllDocs ? papers.length : 50;
    const row = (p) => {
      const own = !p.origin_project || p.origin_project === activeId;
      const noText = p.pages_without_text || 0;
      const fmt = docFormat(p);
      // "+ Add PDF" only where a PDF can still help: text records without one, not images or Word files.
      const canAddPdf = !p.has_pdf && fmt.unit === "page" && fmt.kind !== "image" && own && !state.isSnapshot;
      const pdfCell = `${formatBadge(p)}${canAddPdf ? ` <button type="button" class="btn btn-ghost btn-sm" data-attach-pdf="${esc(p.id)}" title="Add the PDF for this document. Its text and quotes stay unchanged.">+ Add PDF</button>` : ""}`;
      const partsCell = fmt.kind === "image" ? `<span class="muted" title="An image has no text pages">–</span>` : `${esc(p.page_count ?? 0)}${fmt.unit === "section" ? ` <span class="muted">${partWord(fmt, p.page_count)}</span>` : ""}`;
      return `<tr>
        <td><button type="button" class="link-btn" data-open-doc="${esc(p.id)}" title="SHA-256 ${esc(String(p.sha256 || "").slice(0, 16))}…">${esc(p.title)}</button><div class="muted mono" style="font-size:12px;">${esc(p.id)}${own ? "" : ` · from ${esc(p.origin_project)}`}</div></td>
        <td class="mono">${p.year ? esc(p.year) : "–"}</td>
        <td><span class="badge ${p.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}" title="${esc(p.tlp)}">${esc(TLP_PLAIN[p.tlp] || p.tlp)}</span></td>
        <td class="num">${partsCell}${noText && fmt.kind !== "image" ? ` <span class="badge badge-warn" title="Pages without a text layer (scans or images) cannot be searched or quoted">${noText} without text</span>` : ""}</td>
        <td>${pdfCell}</td>
        <td class="num"><button type="button" class="btn btn-secondary btn-sm" data-open-doc="${esc(p.id)}">Open</button></td>
      </tr>`;
    };
    $("dmsTable").innerHTML = `<thead><tr><th>Document</th><th>Year</th><th>Who may read it</th><th class="num">Pages</th><th><span class="term" data-term="docformat">File type</span></th><th class="num"><span class="visually-hidden">Open</span></th></tr></thead><tbody>${papers.slice(0, limit).map(row).join("")}</tbody>`;
    $("dmsTableMore").innerHTML = papers.length > limit ? `<button type="button" class="btn btn-ghost btn-sm" data-show-all-docs>Show all ${papers.length} documents</button>` : "";
    const moreBtn = $("dmsTableMore").querySelector("[data-show-all-docs]");
    if (moreBtn) moreBtn.addEventListener("click", () => { state.showAllDocs = true; renderDMSView(); });
    $("dmsTable").querySelectorAll("[data-open-doc]").forEach((btn) => btn.addEventListener("click", () => openDocumentReaderModal(btn.dataset.openDoc, 1, "")));
    $("dmsTable").querySelectorAll("[data-attach-pdf]").forEach((btn) => btn.addEventListener("click", () => startAttachPdf(btn.dataset.attachPdf)));

    renderStorageDetails();
  }

  // Settings → "Where your data is stored" (moved out of Collect & Read: it is for technical users).
  function renderStorageDetails() {
    const stores = state.workspace.store_capabilities || {};
    const st = stores.stats || {};
    const nosqlCols = Array.isArray(st.nosql_collections)
      ? st.nosql_collections
      : Object.entries(st.nosql_collections || {}).map(([k, v]) => `${k} (${v})`);
    if ($("dbSummaryPill")) $("dbSummaryPill").textContent = `${st.fts_chunks ?? 0} text pieces indexed`;
    if (!$("dbInspectorBox")) return;
    const inUse = `<span class="badge badge-success">In use</span>`;
    const row = (name, engine, purpose, size, where) => `<tr>
        <td><strong>${esc(name)}</strong><div class="muted mono" style="font-size:12px;">${esc(engine)}</div></td>
        <td>${esc(purpose)}</td>
        <td>${inUse}</td>
        <td class="mono nowrap">${esc(size)}</td>
        <td class="mono path-cell" title="${esc(where)}">${esc(where)}</td>
      </tr>`;
    const optional = Object.entries(stores.pluggable_adapters || {}).map(([name, info]) => {
      // "ready" only means the adapter code is present; it does not mean a server is running.
      const ok = typeof info === "boolean" ? info : Boolean(info && (info.ready || info.available || info.configured || info.reachable || info.sdk_installed || info.installed));
      const url = typeof info === "object" && info !== null ? (info.default_url || info.url || "") : "";
      const note = typeof info === "object" && info !== null
        ? (url ? `Needs its own server at ${url}` : info.note || (info.sdk_installed ? "Software installed" : "Software not installed"))
        : String(info);
      return `<tr>
        <td><strong>${esc(name)}</strong><div class="muted" style="font-size:12px;">optional, for very large libraries</div></td>
        <td class="muted">Alternative to the built-in store</td>
        <td><span class="badge ${ok ? "badge-info" : "badge-muted"}" title="${ok ? "Supported by this app; not checked whether the server is running" : "The required software is not installed"}">${ok ? "Can be connected" : "Not set up"}</span></td>
        <td></td>
        <td class="mono path-cell" title="${esc(note)}">${esc(note)}</td>
      </tr>`;
    }).join("");
    $("dbInspectorBox").innerHTML = `
      <div class="table-scroll">
        <table class="data-table storage-table">
          <thead><tr><th>Store</th><th>What it is for</th><th>Status</th><th>Size</th><th>Where</th></tr></thead>
          <tbody>
            ${row("Search index", stores.active_fts_backend || "SQLite FTS5", "Finds words in your documents", `${st.fts_chunks ?? 0} text pieces · ${st.fts_db_kb ?? 0} KB`, st.fts_db_path || ".claimthinking/index.sqlite")}
            ${row("Similarity index", stores.active_vector_backend || "SQLite vectors", "Finds passages with a similar meaning", `${st.vector_count ?? 0} entries · ${st.vector_db_kb ?? 0} KB`, st.vector_db_path || ".claimthinking/vectors.sqlite")}
            ${row("Extra data", "JSON files", "Related-document links and cached results", `${nosqlCols.length} collections`, `${st.nosql_dir || ".claimthinking/nosql"}${nosqlCols.length ? ` (${nosqlCols.join(", ")})` : ""}`)}
            ${optional}
          </tbody>
        </table>
      </div>`;
  }

  /* =====================================================================
     VIEW 6: COLLAB, RADAR & TRAFFIC LIGHT
     ===================================================================== */
  function renderRadarAndTrafficView() {
    $("potentialRadarList").innerHTML = state.workspace.radar.opportunities.map((op) => `
      <details class="disclosure" style="margin-top:6px;">
        <summary><span>${esc(op.id)} · ${esc(op.problem.slice(0, 62))}${op.problem.length > 62 ? "…" : ""}</span><span class="badge badge-info">Fit ${Math.round(op.composite_score * 100)}% · ${op.criteria.effort_weeks}w</span></summary>
        <div class="muted" style="margin-bottom:6px;">Verifier: ${esc(op.criteria.machine_verifier)}</div>
        <div class="quote-box">${esc(op.smallest_verifiable_contribution)}</div>
      </details>`).join("");
    renderTrafficLightSimulator();
    $("ecosystemBridgesBox").innerHTML = `
      <div class="profile-card"><strong>Peacethinking.ai</strong> <span class="badge badge-info">TLP:CLEAR</span><div class="mono">/api/v1/analyze/argument-strength · /provenance/verify</div></div>
      <div class="profile-card"><strong>Quotethinking</strong> <span class="badge badge-info">TLP:CLEAR</span><div class="mono">/api/v1/verify · /api/v1/debates</div></div>`;
    renderCollabPanels();
  }

  function renderCollabPanels() {
    const ws = state.workspace;
    const optsHtml = `<option value="general">General</option>` + ws.hypotheses.map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("");
    $("wbTargetSelect").innerHTML = optsHtml;
    $("inboxTargetSelect").innerHTML = optsHtml;

    const tasks = ws.mcp_inbox || [];
    $("inboxTasksList").innerHTML = tasks.length
      ? tasks.map((t) => `
          <details class="disclosure" style="margin-top:6px;" ${t.status === "pending" ? "open" : ""}>
            <summary><span>${esc(t.id)} · ${esc(t.title)}</span><span class="badge ${t.status === "completed" ? "badge-success" : "badge-warn"}">${esc(t.status)}</span></summary>
            <div style="margin-bottom:6px;">${esc(t.prompt)}</div>
            ${t.result ? `<div class="quote-box">${esc(t.result.text)}</div>` : `<div class="muted">${esc(t.handoff_instruction)}</div>`}
            ${!state.isSnapshot && t.status === "pending" ? `<button class="btn btn-secondary btn-sm" style="margin-top:6px;" data-run-local-task="${esc(t.id)}" title="${esc(aiDestination())}">Run with AI</button>` : ""}
          </details>`).join("")
      : `<p class="muted">No tasks queued yet.</p>`;

    $("inboxTasksList").querySelectorAll("[data-run-local-task]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await runBusy(btn, "Asking the AI…", async () => {
          try {
            const res = await apiPost("/api/inbox/run-local", { task_id: btn.dataset.runLocalTask, space_id: state.activeSpaceId || "default", model: chosenModel() });
            state.workspace.mcp_inbox = res.tasks; renderCollabPanels();
          } catch (err) { showAiError(err); }
        });
      });
    });

    const notes = ws.whiteboard || [];
    $("whiteboardList").innerHTML = notes.length
      ? notes.map((n) => `<div class="mini-link-item"><strong>${esc(n.researcher)} · ${esc(n.target_id)}</strong> <span class="badge badge-muted">${esc(n.note_type)}</span><div style="margin-top:4px;">${esc(n.text)}</div></div>`).join("")
      : `<p class="muted">No whiteboard notes yet.</p>`;

    const audit = ws.collab_audit || { recent_events: [], access_modes: {} };
    $("accessPolicyBox").innerHTML = Object.entries(audit.access_modes || {}).map(([k, info]) => `
      <div class="profile-card"><strong>${esc(k)}</strong> <span class="badge ${info.legal_tos ? "badge-success" : "badge-danger"}">${info.legal_tos ? "Compliant" : "Blocked"}</span><div class="muted" style="font-size:12px;">${esc(info.summary)}</div></div>`).join("");
    const rows = audit.recent_events || [];
    $("collabAuditBox").innerHTML = rows.length
      ? `<table class="data-table"><thead><tr><th>User</th><th>OS</th><th>Action</th><th>Summary</th></tr></thead><tbody>${rows.slice(0, 10).map((ev) => `<tr><td><strong>${esc(ev.researcher)}</strong></td><td class="mono">${esc(ev.os_platform)}</td><td class="mono">${esc(ev.action)}</td><td>${esc(ev.prompt_summary)}</td></tr>`).join("")}</tbody></table>`
      : `<p class="muted">No events logged yet.</p>`;
  }

  function renderTrafficLightSimulator() {
    const n = Number($("tlItemsRange").value), tlp = $("tlTlpSelect").value, verifier = $("tlVerifierCheck").checked, frontier = $("tlFrontierCheck").checked;
    $("tlItemsVal").textContent = String(n);
    let level = n > 15 ? "RED" : n > 3 ? "AMBER" : "GREEN";
    const blocked = level === "RED" && !verifier ? "HARD BLOCK: Agent Fleets require a machine verifier." : "";
    const model = tlp !== "TLP:CLEAR" ? "ollama:qwen4:35b-a3b (this computer)" : frontier ? "shared-seat:claude-frontier" : "ollama:qwen4:35b-a3b";
    const out = $("trafficLightOutput");
    out.className = `traffic-output traffic-${level}`;
    out.innerHTML = `<strong>${level}</strong> · <span class="mono">${esc(model)}</span>${blocked ? `<div style="color:var(--bad);margin-top:4px;">${esc(blocked)}</div>` : ""}`;
  }

  /* =====================================================================
     VIEW 7: PROJECT PROGRESS, PDF COVERAGE & GIT HISTORY
     ===================================================================== */
  /* ---------------- Roadmap: planned features by topic or as one list (CT-061) ---------------- */
  const ROADMAP_STATE = {
    done: { word: "Done", badge: "badge-success" },
    in_progress: { word: "In progress", badge: "badge-info" },
    backlog: { word: "Planned", badge: "badge-muted" },
  };
  const PRIORITY_WORD = { P1: "Next", P2: "Soon", P3: "Later" };
  const GUIDE_STATUS = {
    implemented: { word: "Done", badge: "badge-success" },
    partial: { word: "Partly done", badge: "badge-warn" },
    missing: { word: "Not built yet", badge: "badge-muted" },
    not_planned: { word: "Left out on purpose", badge: "badge-muted" },
  };
  // Most important first: priority, then work already started, then the order in FEATURES.md.
  const roadmapSort = (a, b) =>
    ((a.priority || "P9").localeCompare(b.priority || "P9")) ||
    (["in_progress", "backlog", "done"].indexOf(a.state) - ["in_progress", "backlog", "done"].indexOf(b.state)) ||
    (a.order - b.order);

  function renderRoadmap() {
    const ps = state.workspace.project_status || {};
    const rm = ps.roadmap || { items: [], themes: [] };
    ["roadmapLayout", "roadmapPriority", "roadmapState"].forEach((id) => { if ($(id).value !== state[id]) $(id).value = state[id]; });
    const stateOk = (i) => state.roadmapState === "ALL" || (state.roadmapState === "open" ? i.state !== "done" : i.state === state.roadmapState);
    const prioOk = (i) => state.roadmapPriority === "ALL" || i.priority === state.roadmapPriority;
    const items = (rm.items || []).filter((i) => stateOk(i) && prioOk(i)).sort(roadmapSort);
    $("roadmapCountBadge").textContent = `${items.length} ${items.length === 1 ? "feature" : "features"}`;
    const prioCell = (i) => i.priority ? `<span class="prio-tag prio-${esc(i.priority.toLowerCase())}">${esc(PRIORITY_WORD[i.priority] || i.priority)}</span>` : `<span class="muted">–</span>`;
    const stateCell = (i) => `<span class="badge ${ROADMAP_STATE[i.state].badge}">${ROADMAP_STATE[i.state].word}</span>`;
    const titleCell = (i) => `<button type="button" class="link-title" data-feature-id="${esc(i.id)}">${esc(i.feature)}</button>`;
    if (!items.length) {
      $("roadmapList").innerHTML = `<p class="muted">Nothing matches these choices.</p>`;
      return;
    }
    if (state.roadmapLayout === "list") {
      $("roadmapList").innerHTML = `
        <div class="table-scroll">
          <table class="data-table grid-table">
            <colgroup><col style="width:96px" /><col /><col style="width:176px" /><col style="width:96px" /><col style="width:128px" /></colgroup>
            <thead><tr><th>ID</th><th>Feature</th><th>Topic</th><th>Priority</th><th>Progress</th></tr></thead>
            <tbody>${items.map((i) => `<tr><td class="mono">${esc(i.id)}</td><td>${titleCell(i)}</td><td class="muted">${esc(i.theme)}</td><td>${prioCell(i)}</td><td>${stateCell(i)}</td></tr>`).join("")}</tbody>
          </table>
        </div>`;
      return;
    }
    const filtered = state.roadmapState !== "ALL" || state.roadmapPriority !== "ALL";
    $("roadmapList").innerHTML = (rm.themes || []).map((theme) => {
      const rows = items.filter((i) => i.theme === theme);
      if (!rows.length) return "";
      const all = rm.per_theme?.[theme] || { done: 0, in_progress: 0, backlog: 0 };
      const { done, in_progress: prog, backlog: plan } = all;
      const total = done + prog + plan || 1;
      const bar = `<span class="progress-strip" role="img" aria-label="${esc(`${done} done, ${prog} in progress, ${plan} planned`)}">
          <span class="ps-done" style="width:${(done / total) * 100}%"></span><span class="ps-prog" style="width:${(prog / total) * 100}%"></span>
        </span>`;
      return `
        <details class="disclosure"${filtered ? " open" : ""}>
          <summary>
            <span><strong>${esc(theme)}</strong></span>
            <span class="roadmap-summary">${bar}<span class="muted">${done} done · ${prog} in progress · ${plan} planned</span></span>
          </summary>
          <div class="table-scroll" style="margin-top:8px;">
            <table class="data-table grid-table">
              <colgroup><col style="width:96px" /><col /><col style="width:96px" /><col style="width:128px" /></colgroup>
              <thead><tr><th>ID</th><th>Feature</th><th>Priority</th><th>Progress</th></tr></thead>
              <tbody>${rows.map((i) => `<tr><td class="mono">${esc(i.id)}</td><td>${titleCell(i)}</td><td>${prioCell(i)}</td><td>${stateCell(i)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </details>`;
    }).join("");
  }

  /* ---------------- Additional ideas from Matthias (CT-B66 to CT-B68) ---------------- */
  function renderGuideIdeas(ideas) {
    state.ideaIndex = new Map(ideas.map((i) => [i.ref, i]));
    $("guideIdeasTable").innerHTML = `
      <colgroup><col style="width:72px" /><col /><col style="width:240px" /><col style="width:128px" /></colgroup>
      <thead><tr><th>Ref</th><th>Idea</th><th>Carried by</th><th>Progress</th></tr></thead>
      <tbody>${ideas.length ? ideas.map((i) => `
        <tr>
          <td class="mono">${esc(i.ref)}</td>
          <td><button type="button" class="link-title" data-idea-ref="${esc(i.ref)}">${esc(i.idea)}</button></td>
          <td>${(i.features || []).map((f) => `<button type="button" class="link-btn mono" data-feature-id="${esc(f.id)}">${esc(f.id)}</button>`).join(" · ")}</td>
          <td><span class="badge ${ROADMAP_STATE[i.state].badge}">${ROADMAP_STATE[i.state].word}</span></td>
        </tr>`).join("") : `<tr><td colspan="4" class="muted">No additional ideas recorded yet.</td></tr>`}
      </tbody>`;
  }

  /* ---------------- Original guide vs. today (CT-062) ----------------
     Two bars on one scale: one block per entry, so the lengths can be compared honestly. */
  function renderGuideComparison(cmp) {
    const g = cmp.guide_counts || {}, nw = cmp.new_counts || {};
    const max = Math.max(g.total || 0, nw.total || 0, 1);
    const seg = (n, cls, word) => n ? `<span class="cc-seg ${cls}" style="width:${(n / max) * 100}%" title="${esc(`${n} ${word}`)}"></span>` : "";
    const key = (n, cls, word, status) => {
      const label = `<span class="cc-dot ${cls}" aria-hidden="true"></span>${n} ${esc(word)}`;
      return status
        ? `<button type="button" class="link-btn cc-key" data-guide-status="${status}" aria-controls="pdfCoverageTable">${label}</button>`
        : `<span class="cc-key">${label}</span>`;
    };
    const row = (title, total, segs, keys) => `
      <div class="cc-row">
        <div class="cc-head"><strong>${esc(title)}</strong><span class="muted">${total} entries</span></div>
        <div class="cc-bar" role="img" aria-label="${esc(`${title}: ${keys.map((k) => `${k[0]} ${k[2]}`).join(", ")}`)}">${segs.map((s) => seg(...s)).join("")}</div>
        <div class="cc-keys">${keys.map((k) => key(...k)).join("")}</div>
      </div>`;
    const guideKeys = [
      [g.implemented || 0, "cc-done", "done", "implemented"],
      [g.partial || 0, "cc-partial", "partly done", "partial"],
      [g.missing || 0, "cc-open", "not built yet", "missing"],
      [g.not_planned || 0, "cc-skip", "left out on purpose", "not_planned"],
    ];
    const newKeys = [[nw.done || 0, "cc-done", "done"], [nw.in_progress || 0, "cc-prog", "in progress"], [nw.backlog || 0, "cc-open", "planned"]];
    $("guideCompareChart").innerHTML =
      row("From the original guide", g.total || 0, guideKeys, guideKeys) +
      row("Added beyond the guide", nw.total || 0, newKeys, newKeys) +
      (cmp.not_counted_project_items ? `<p class="muted">Not counted: ${cmp.not_counted_project_items} entries about this project's website and documents.</p>` : "");
    const themes = cmp.new_done_by_theme || [];
    const tmax = Math.max(1, ...themes.map((t) => t.count));
    $("guideCompareThemes").innerHTML = themes.length
      ? themes.map((t) => `
          <div class="ct-row">
            <span class="ct-label">${esc(t.theme)}</span>
            <span class="ct-track"><span class="cc-seg cc-done" style="width:${(t.count / tmax) * 100}%"></span></span>
            <span class="ct-num">${t.count}</span>
          </div>`).join("")
      : `<p class="muted">No features beyond the guide are built yet.</p>`;
  }

  function renderProjectView() {
    const ps = state.workspace.project_status || { features: [], categories: [], counts: {}, pdf_coverage: { items: [], counts: {} }, ideas: [], git: { available: false, commits: [] } };
    const git = ps.git || {};
    const pdfCov = ps.pdf_coverage || { items: [], counts: {} };
    const pdfCounts = pdfCov.counts || {};
    const repoUrl = ps.repository_url || "https://github.com/sommeralex/claimthinking";
    const pdfInfo = ps.updated_guide_pdf || {};
    const pdfHref = state.isSnapshot ? (pdfInfo.github_url || `${repoUrl}/blob/main/docs/assets/claimthinking-updated-guide-en.pdf`) : "/api/docs/updated-guide.pdf";
    const authors = ps.authors || [
      { name: "Alexander Sommer", role: "Architect and Developer", linkedin: "https://www.linkedin.com/in/sommeralex/" },
      { name: "Matthias Frenzl", role: "Research Concept & Physics Domain", linkedin: "https://www.linkedin.com/in/matthiasfrenzl/" },
    ];
    if ($("projectMetaStrip")) {
      $("projectMetaStrip").innerHTML = `
        <div>
          <strong>Repository:</strong>
          <a class="ext-link mono" href="${esc(repoUrl)}" target="_blank" rel="noopener noreferrer">${esc(ps.repository_label || "sommeralex/claimthinking")}</a>
          ${pdfInfo.available ? ` · <a class="ext-link" href="${esc(pdfHref)}" target="_blank" rel="noopener noreferrer"><strong>Updated English PDF (${esc(pdfInfo.size_kb || "")} KB)</strong></a>` : ""}
        </div>
        <div class="footer-links">
          <strong>Authors:</strong>
          ${authors.map((a) => `<a class="ext-link" href="${esc(a.linkedin)}" target="_blank" rel="noopener noreferrer">${esc(a.name)}</a> <span class="muted">(${esc(a.role)})</span>`).join(" · ")}
        </div>
      `;
    }
    const rm = ps.roadmap || { items: [] };
    const kpi = (k, label, subtitle) => `
      <button type="button" class="kpi-card project-kpi" data-roadmap-state="${k}" aria-controls="proj-roadmap">
        <span class="kpi-lbl">${label}</span>
        <span class="kpi-val">${(rm.items || []).filter((item) => item.state === k).length}</span>
        <span class="muted">${subtitle}</span>
      </button>`;
    $("projectKpiGrid").innerHTML = `
      ${kpi("done", "Done", "features built")}
      ${kpi("in_progress", "In progress", "features being built")}
      ${kpi("backlog", "Planned", `${(rm.items || []).filter((item) => item.state === "backlog" && item.priority === "P1").length} of them next`)}
      <button type="button" class="kpi-card project-kpi" data-guide-status="implemented" aria-controls="proj-pdf">
        <span class="kpi-lbl">Original guide</span>
        <span class="kpi-val">${pdfCounts.implemented || 0} of ${pdfCounts.total || 0}</span>
        <span class="muted">done, ${pdfCounts.partial || 0} partly done</span>
      </button>
    `;
    renderRoadmap();
    renderGuideComparison(ps.guide_comparison || {});
    renderGuideIdeas(ps.guide_ideas || []);

    const catSelect = $("featureCategoryFilter");
    const prevCat = state.featureCategoryFilter;
    const cats = ps.categories || [];
    catSelect.innerHTML = `<option value="ALL">All Thematic Areas (${cats.length})</option>` + cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    catSelect.value = cats.includes(prevCat) ? prevCat : "ALL";
    state.featureCategoryFilter = catSelect.value;

    const features = (ps.features || []).filter((f) => {
      const stOk = state.featureFilter === "ALL" || f.status === state.featureFilter;
      const catOk = state.featureCategoryFilter === "ALL" || (f.category || "General") === state.featureCategoryFilter;
      return stOk && catOk;
    });
    const featTotal = (ps.features || []).length;
    $("featureCountBadge").textContent = features.length === featTotal ? `${featTotal} features` : `${features.length} of ${featTotal} features`;

    const byCat = new Map();
    features.forEach((f) => {
      const cat = f.category || "General";
      if (!byCat.has(cat)) byCat.set(cat, []);
      byCat.get(cat).push(f);
    });
    const catEntries = Array.from(byCat.entries());
    state.featureIndex = new Map([...(rm.items || []), ...(ps.features || [])].map((f) => [f.id, f]));
    $("featuresGroupedList").innerHTML = catEntries.length
      ? catEntries.map(([cat, rows], idx) => {
          const verN = rows.filter((r) => r.status === "verified").length;
          const openAttr = idx === 0 || state.featureCategoryFilter !== "ALL" || state.featureFilter !== "ALL" ? " open" : "";
          return `
            <details class="disclosure"${openAttr}>
              <summary>
                <span><strong>${esc(cat)}</strong></span>
                <span class="badge ${verN === rows.length ? "badge-success" : "badge-info"}">${verN}/${rows.length} verified</span>
              </summary>
              <div class="table-scroll" style="margin-top:8px;">
                <table class="data-table grid-table">
                  <colgroup><col style="width:112px" /><col /><col style="width:136px" /></colgroup>
                  <thead><tr><th>ID</th><th>Capability</th><th>Status</th></tr></thead>
                  <tbody>
                    ${rows.map((f) => `
                      <tr>
                        <td class="mono">${esc(f.id)}</td>
                        <td><button type="button" class="link-title" data-feature-id="${esc(f.id)}">${esc(f.feature)}</button></td>
                        <td><span class="badge ${f.status === "verified" ? "badge-success" : f.status === "built_local" ? "badge-info" : "badge-warn"}">${esc(f.status)}</span></td>
                      </tr>`).join("")}
                  </tbody>
                </table>
              </div>
            </details>`;
        }).join("")
      : `<p class="muted">No features match the active filter.</p>`;

    $("pdfStatusFilter").value = state.pdfStatusFilter;
    const pdfItems = (pdfCov.items || []).filter((it) => state.pdfStatusFilter === "ALL" || it.status === state.pdfStatusFilter);
    $("pdfCoverageBadge").textContent = `${pdfItems.length} / ${pdfCounts.total || (pdfCov.items || []).length}`;
    state.pdfIndex = new Map((pdfCov.items || []).map((it) => [String(it.ref), it]));
    $("pdfCoverageTable").innerHTML = `
      <colgroup><col style="width:88px" /><col /><col style="width:200px" /><col style="width:168px" /></colgroup>
      <thead><tr><th>Item</th><th>What the guide asked for</th><th>Topic in the guide</th><th>Status</th></tr></thead>
      <tbody>
        ${pdfItems.map((it) => {
          const g = GUIDE_STATUS[it.status] || { word: it.status, badge: "badge-muted" };
          return `
            <tr>
              <td class="mono">${esc(it.ref)}</td>
              <td><button type="button" class="link-title" data-pdf-ref="${esc(it.ref)}">${esc(String(it.requirement || "").replace(/`/g, ""))}</button></td>
              <td><span class="badge badge-muted">${esc(it.theme)}</span></td>
              <td><span class="badge ${g.badge}">${esc(g.word)}</span></td>
            </tr>`;
        }).join("")}
      </tbody>
    `;

    $("gitSyncBadge").textContent = git.available ? `${git.branch} (${git.dirty_files && git.dirty_files.length ? git.dirty_files.length + " uncommitted" : "clean"})` : "Static Snapshot";
    $("gitCommitsList").innerHTML = (git.commits || []).length
      ? git.commits.map((c) => `
          <div class="commit-item">
            <div class="mono"><a class="ext-link" href="${esc(repoUrl)}/commit/${esc(c.hash)}" target="_blank" rel="noopener noreferrer"><strong>${esc(c.hash)}</strong></a><div class="muted">${esc(c.date)}</div></div>
            <div>
              <div><strong>${esc(c.subject)}</strong></div>
              <div class="muted" style="font-size:12px;">${esc(c.author)}${c.stat ? " · " + esc(c.stat) : ""}</div>
            </div>
          </div>`).join("")
      : `<p class="muted">No Git history available.</p>`;

    $("ideaLogList").innerHTML = (ps.ideas || []).map((id) => `
      <div class="profile-card"><strong>${esc(id.date)} · ${esc(id.title)}</strong><div class="muted" style="font-size:12px;">${esc(id.model)} · ${esc(id.tags)}</div></div>`).join("");
  }

  /* =====================================================================
     MODAL
     ===================================================================== */
  async function openClaimProofModal(claimId) {
    const c = state.workspace.claims.find((x) => x.id === claimId);
    if (!c) return;
    const paper = state.workspace.papers.find((p) => p.id === c.source);
    try { await ensurePaperPages(paper); } catch (err) { showToast(err.message, "error"); }
    const pageObj = paper ? paper.pages.find((pg) => pg.page === c.page) : null;
    let pageHtml = pageObj ? esc(pageObj.text) : "Source page not found.";
    if (pageObj && c.verified) {
      const idx = pageObj.text.indexOf(c.quote);
      if (idx !== -1) pageHtml = esc(pageObj.text.slice(0, idx)) + `<mark>${esc(pageObj.text.slice(idx, idx + c.quote.length))}</mark>` + esc(pageObj.text.slice(idx + c.quote.length));
    }
    openModal(`Source Proof — ${c.id}`, `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
        <span class="badge ${c.verified ? "badge-success" : "badge-danger"}">${esc(c.verification_status.toUpperCase())}</span>
        <span class="badge badge-muted">${esc(c.source)} · Page ${esc(c.page)}</span>
      </div>
      <p><strong>Claim:</strong> ${esc(c.statement)}</p>
      <div class="quote-box ${c.verified ? "" : "quote-bad"}">${esc(c.quote)}</div>
      <div class="section-label">Archived Page Context</div>
      <div class="quote-box">${pageHtml}</div>
      <div class="toolbar-group" style="margin-top:10px;">
        <button type="button" class="btn btn-primary btn-sm" data-proof-open-doc="${esc(c.source)}" data-proof-page="${esc(c.page)}" data-proof-quote="${esc(c.quote)}">Open Full Document Reader →</button>
      </div>`);
    const docBtn = $("modalBody").querySelector("[data-proof-open-doc]");
    if (docBtn) {
      docBtn.addEventListener("click", () => openDocumentReaderModal(docBtn.dataset.proofOpenDoc, Number(docBtn.dataset.proofPage || 1), docBtn.dataset.proofQuote || ""));
    }
  }

  /* =====================================================================
     OPEN-SOURCE PDF.JS & HYPOTHESIS-ANNOTATED DOCUMENT READER
     ===================================================================== */
  let _pdfDocCache = new Map();
  let _pdfRenderSeq = 0;

  async function ensurePdfJs() {
    if (!state.isSnapshot && !document.getElementById("ctPdfjsCss")) {
      const link = document.createElement("link");
      link.id = "ctPdfjsCss";
      link.rel = "stylesheet";
      link.href = "/vendor/pdfjs/pdf_viewer.css";
      document.head.appendChild(link);
    }
    if (!window._ctPdfJsLib) {
      const mod = await import("/vendor/pdfjs/pdf.min.mjs");
      mod.GlobalWorkerOptions.workerSrc = "/vendor/pdfjs/pdf.worker.min.mjs";
      window._ctPdfJsLib = mod;
    }
    return window._ctPdfJsLib;
  }

  function normPdfMatch(text) {
    return String(text || "")
      .toLowerCase()
      .replace(/[\u2018\u2019]/g, "'")
      .replace(/[\u201c\u201d]/g, '"')
      .replace(/[\u2013\u2014]/g, "-")
      .replace(/\s+/g, " ")
      .trim();
  }

  function collectPaperHypLinks(paper, ws) {
    if (paper.hypothesis_links && paper.hypothesis_links.length) return paper.hypothesis_links;
    const links = [];
    const hypsById = new Map((ws.hypotheses || []).map((h) => [h.id, h]));
    (ws.claims || []).filter((c) => c.source === paper.id).forEach((c) => {
      (c.supports || []).forEach((hid) => {
        const h = hypsById.get(hid);
        links.push({
          hypothesis_id: hid,
          hypothesis_title: h ? h.title : hid,
          hypothesis_status: h ? h.status : "open",
          relation: "supports",
          claim_id: c.id,
          page: c.page || 1,
          quote: c.quote,
          statement: c.statement,
          verified: Boolean(c.verified),
          status: c.status,
        });
      });
      (c.contradicts || []).forEach((hid) => {
        const h = hypsById.get(hid);
        links.push({
          hypothesis_id: hid,
          hypothesis_title: h ? h.title : hid,
          hypothesis_status: h ? h.status : "open",
          relation: "contradicts",
          claim_id: c.id,
          page: c.page || 1,
          quote: c.quote,
          statement: c.statement,
          verified: Boolean(c.verified),
          status: c.status,
        });
      });
    });
    return links;
  }

  function highlightParagraphHtml(paragraphText, pageClaims) {
    const matches = [];
    const pLow = paragraphText.toLowerCase();
    pageClaims.forEach((c) => {
      const q = String(c.quote || "").trim();
      if (!q) return;
      let start = paragraphText.indexOf(q);
      let len = q.length;
      if (start === -1) {
        start = pLow.indexOf(q.toLowerCase());
      }
      if (start === -1 && q.length > 36) {
        const prefix = q.slice(0, 36).toLowerCase();
        const pIdx = pLow.indexOf(prefix);
        if (pIdx !== -1) {
          start = pIdx;
          len = Math.min(paragraphText.length - pIdx, q.length);
        }
      }
      if (start !== -1) {
        const hasCon = (c.contradicts || []).length > 0;
        const hasSup = (c.supports || []).length > 0;
        const cls = !c.verified && c.status === "candidate" ? "hl-cand" : hasCon && !hasSup ? "hl-con" : "hl-sup";
        matches.push({ start, end: start + len, cls, claim: c });
      }
    });
    if (!matches.length) return { html: esc(paragraphText), matchedClaims: [] };

    matches.sort((a, b) => a.start - b.start);
    const nonOverlapping = [];
    let cursor = 0;
    matches.forEach((m) => {
      if (m.start >= cursor) {
        nonOverlapping.push(m);
        cursor = m.end;
      }
    });
    let out = "";
    let pos = 0;
    const matchedClaims = [];
    nonOverlapping.forEach((m) => {
      out += esc(paragraphText.slice(pos, m.start));
      out += `<mark class="${m.cls}" data-doc-jump-claim="${esc(m.claim.id)}" title="${esc(m.claim.id)}: ${esc(m.claim.statement)}">${esc(paragraphText.slice(m.start, m.end))}</mark>`;
      pos = m.end;
      matchedClaims.push(m.claim);
    });
    out += esc(paragraphText.slice(pos));
    return { html: out, matchedClaims };
  }

  /* ---------------- CT-B99: hypotheses visible on the PDF page ----------------
     The reader numbers paragraphs from the archived text (¶1, ¶2 …). Here each paragraph is found
     again in the PDF's text layer (letters only, so line breaks and spacing do not matter) and gets
     a box on the page. A box is drawn when a hypothesis points at that paragraph, with a flag that
     opens the hypothesis; while a hypothesis is being placed, every box is a place to drop it.
     A hypothesis that points at the whole page gets a flag at the top of the page and a frame. */
  const squash = (t) => normPdfMatch(t).replace(/[^a-z0-9]/g, "");
  // All letters of the page in the order of the PDF's text layer, and the span each one belongs to.
  function spanIndex(spans) {
    let full = "";
    const owner = [];
    spans.forEach((sp) => {
      const s = squash(sp.textContent);
      for (let i = 0; i < s.length; i++) owner.push(sp);
      full += s;
    });
    return { full, owner, taken: new Set(), cursor: 0 };
  }
  // The spans that hold `text`, or [] if it is not on the page. Called in reading order: the same
  // words twice on a page (a table header) are two places, so a place is given out only once.
  function locateInSpans(index, text) {
    const { full, owner, taken } = index;
    const want = squash(text);
    if (want.length < 4) return [];
    const places = (needle) => {
      const out = [];
      for (let i = full.indexOf(needle); i !== -1; i = full.indexOf(needle, i + 1)) if (!taken.has(i)) out.push(i);
      return out;
    };
    const next = (found) => found.find((i) => i >= index.cursor) ?? found[0] ?? -1;
    let start = next(places(want));
    let end = start === -1 ? -1 : start + want.length;
    if (start === -1 && want.length > 60) {
      // Hyphenation or a stray character can break a long paragraph: match its head and tail.
      const head = want.slice(0, 40), tail = want.slice(-40);
      start = next(places(head));
      const t = start === -1 ? -1 : full.indexOf(tail, start + head.length);
      end = t === -1 ? -1 : t + tail.length;
      if (end === -1 || end - start > want.length * 1.6) start = -1;
    }
    if (start !== -1) {
      for (let i = start; i < end; i++) taken.add(i);
      index.cursor = end;
      return [...new Set(owner.slice(start, end))];
    }
    // Some PDFs store a page row by row across its columns. The archived text keeps the line
    // breaks, so the paragraph is found line by line; most of it must be there.
    const lines = String(text).split("\n").map(squash).filter((l) => l.length >= 4);
    if (lines.length < 2) return [];
    const total = lines.reduce((n, l) => n + l.length, 0);
    const hit = [], used = [];
    let got = 0;
    lines.forEach((l) => {
      const at = places(l);
      if (at.length !== 1) return; // not there, or not clear which one
      for (let i = at[0]; i < at[0] + l.length; i++) { hit.push(owner[i]); used.push(i); }
      got += l.length;
    });
    if (got < total * 0.8) return [];
    used.forEach((i) => taken.add(i));
    return [...new Set(hit)];
  }
  function drawPdfAnchors(pageWrap, spans, anchors) {
    const base = pageWrap.getBoundingClientRect();
    const zoom = base.width / (pageWrap.offsetWidth || base.width || 1);
    const flagRow = (items, cls) => items.map(({ h, r }) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `pdf-ref-flag ${cls}`;
      b.dataset.hypCard = h.id;
      b.dataset.noBusy = "";
      b.textContent = h.id;
      b.title = `${h.id} · ${h.title}${r.note ? ` — ${r.note}` : ""}. Click to open the hypothesis.`;
      b.setAttribute("aria-label", `${h.id} points here: ${h.title}. Open the hypothesis.`);
      return b; // the document-wide click handler opens [data-hyp-card]
    });
    const flash = anchors.flash || null;
    // Whole page
    if (anchors.canWrite) {
      pageWrap.dataset.placeTarget = "page";
      pageWrap.dataset.dropHint = `Whole ${anchors.part || "page"}`;
    }
    if ((anchors.pageRefs || []).length) {
      pageWrap.classList.add("has-page-ref");
      const bar = document.createElement("div");
      bar.className = "pdf-page-flags";
      const label = document.createElement("span");
      label.textContent = "Whole page:";
      bar.appendChild(label);
      flagRow(anchors.pageRefs, "is-page").forEach((b) => bar.appendChild(b));
      pageWrap.appendChild(bar);
    }
    if (flash && flash.page && !flash.paragraph) {
      pageWrap.classList.add("is-just-placed");
      setTimeout(() => pageWrap.classList.remove("is-just-placed"), 2400);
    }
    // Paragraphs
    let flashed = null;
    const index = spanIndex(spans);
    const textBoxes = spans.map((sp) => sp.getBoundingClientRect());
    const hits = (anchors.paragraphs || []).map((pText) => locateInSpans(index, pText));
    (anchors.paragraphs || []).forEach((pText, pIdx) => {
      const refs = anchors.refsByPara.get(pIdx) || [];
      if (!refs.length && !anchors.canWrite) return;
      const hit = hits[pIdx];
      if (!hit.length) return;
      let l = Infinity, t = Infinity, r = -Infinity, btm = -Infinity;
      hit.forEach((sp) => {
        const q = sp.getBoundingClientRect();
        if (!q.width && !q.height) return;
        l = Math.min(l, q.left); t = Math.min(t, q.top); r = Math.max(r, q.right); btm = Math.max(btm, q.bottom);
      });
      if (!Number.isFinite(l)) return;
      const pad = 4;
      const zone = document.createElement("div");
      // Flags sit in the margin, left if it is free, else right (the right column of a page); where
      // both are narrow or hold text they go inside the box.
      const room = 64 * zoom;
      const free = (from, to) => from >= base.left && to <= base.right && !textBoxes.some((q) => q.left < to && q.right > from && q.top < btm && q.bottom > t);
      const side = !refs.length || free(l - room, l - 1) ? "" : free(r + 1, r + 52 * zoom) ? " flags-right" : " flags-inside";
      zone.className = `pdf-para-zone${refs.length ? " has-ref" : ""}${side}`;
      zone.dataset.paraIdx = String(pIdx);
      zone.style.left = `${(l - base.left) / zoom - pad}px`;
      zone.style.top = `${(t - base.top) / zoom - pad}px`;
      zone.style.width = `${(r - l) / zoom + pad * 2}px`;
      zone.style.height = `${(btm - t) / zoom + pad * 2}px`;
      if (anchors.canWrite) {
        zone.dataset.placeTarget = "paragraph";
        zone.dataset.dropHint = `Paragraph ${pIdx + 1}`;
      }
      if (refs.length) {
        zone.title = refs.map(({ h, r: ref }) => `${h.id} · ${h.title}${ref.note ? ` — ${ref.note}` : ""}`).join("\n");
        const flags = document.createElement("div");
        flags.className = "pdf-para-flags";
        const num = document.createElement("span");
        num.className = "pdf-para-num";
        num.textContent = `¶${pIdx + 1}`;
        flags.appendChild(num);
        flagRow(refs, "").forEach((b) => flags.appendChild(b));
        zone.appendChild(flags);
      }
      pageWrap.appendChild(zone);
      if (flash && flash.paragraph === pIdx + 1) flashed = zone;
    });
    if (flashed) {
      flashed.classList.add("is-just-placed");
      flashed.scrollIntoView({ block: "center" });
      setTimeout(() => flashed.classList.remove("is-just-placed"), 2400);
    }
  }
  // The paragraph of the page that holds a passage marked in the PDF (index), or -1.
  function paragraphOfSelection(paragraphs, text) {
    const want = squash(text);
    if (want.length < 4) return -1;
    const head = want.slice(0, 40);
    return paragraphs.findIndex((p) => squash(p).includes(head));
  }

  async function renderPdfJsStage(stageHost, paper, pageNum, scale, pageClaims, onSelectPdfText, anchors = null) {
    const seq = ++_pdfRenderSeq;
    stageHost.innerHTML = `<div class="muted" style="color:#e5e7eb;padding:24px;">Loading open-source Mozilla PDF.js viewer…</div>`;
    try {
      const pdfjsLib = await ensurePdfJs();
      if (seq !== _pdfRenderSeq) return;
      let doc = _pdfDocCache.get(paper.pdf_url);
      if (!doc) {
        doc = await pdfjsLib.getDocument({ url: paper.pdf_url }).promise;
        _pdfDocCache.set(paper.pdf_url, doc);
      }
      if (seq !== _pdfRenderSeq) return;
      const safePg = Math.max(1, Math.min(doc.numPages || 1, pageNum));
      const pdfPage = await doc.getPage(safePg);
      if (seq !== _pdfRenderSeq) return;

      const viewport = pdfPage.getViewport({ scale });
      const dpr = window.devicePixelRatio || 1;
      const pageWrap = document.createElement("div");
      pageWrap.className = "pdf-page-stage";
      pageWrap.style.width = `${Math.floor(viewport.width)}px`;
      pageWrap.style.height = `${Math.floor(viewport.height)}px`;

      const canvas = document.createElement("canvas");
      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      canvas.style.width = `${Math.floor(viewport.width)}px`;
      canvas.style.height = `${Math.floor(viewport.height)}px`;

      const textDiv = document.createElement("div");
      textDiv.className = "textLayer";
      textDiv.style.width = `${Math.floor(viewport.width)}px`;
      textDiv.style.height = `${Math.floor(viewport.height)}px`;
      textDiv.style.setProperty("--scale-factor", String(viewport.scale));

      pageWrap.appendChild(canvas);
      pageWrap.appendChild(textDiv);
      stageHost.innerHTML = "";
      stageHost.appendChild(pageWrap);

      const ctx = canvas.getContext("2d");
      await pdfPage.render({
        canvasContext: ctx,
        viewport,
        transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null,
      }).promise;
      if (seq !== _pdfRenderSeq) return;

      const textLayer = new pdfjsLib.TextLayer({
        textContentSource: await pdfPage.getTextContent(),
        container: textDiv,
        viewport,
      });
      await textLayer.render();
      if (seq !== _pdfRenderSeq) return;

      // Overlay direct hypothesis/claim highlights + margin callout pins on PDF spans
      const spans = Array.from(textDiv.querySelectorAll("span")).filter((sp) => (sp.textContent || "").trim().length > 0);
      const spanRanges = [];
      let fullNorm = "";
      spans.forEach((sp, sIdx) => {
        const n = normPdfMatch(sp.textContent);
        if (!n) return;
        if (fullNorm) fullNorm += " ";
        const start = fullNorm.length;
        fullNorm += n;
        spanRanges.push({ sIdx, sp, start, end: fullNorm.length });
      });

      const usedPinYs = [];
      pageClaims.forEach((c) => {
        const qNorm = normPdfMatch(c.quote);
        if (!qNorm) return;
        let idx = fullNorm.indexOf(qNorm);
        let matchLen = qNorm.length;
        if (idx === -1 && qNorm.length > 36) {
          idx = fullNorm.indexOf(qNorm.slice(0, 36));
          matchLen = Math.min(qNorm.length, 60);
        }
        if (idx === -1) return;
        const mEnd = idx + matchLen;
        const isCon = (c.contradicts || []).length > 0 && !(c.supports || []).length;
        const isSup = (c.supports || []).length > 0;
        const hlCls = !c.verified && c.status === "candidate" ? "ct-pdf-hl-cand" : isCon ? "ct-pdf-hl-con" : "ct-pdf-hl-sup";

        let firstSpan = null;
        spanRanges.forEach((sr) => {
          if (sr.end >= idx && sr.start <= mEnd) {
            sr.sp.classList.add(hlCls);
            sr.sp.title = `${c.id}: ${c.statement}`;
            sr.sp.addEventListener("click", () => openClaimProofModal(c.id));
            if (!firstSpan) firstSpan = sr.sp;
          }
        });

        if (firstSpan) {
          let pinTop = Math.max(6, firstSpan.offsetTop);
          while (usedPinYs.some((y) => Math.abs(y - pinTop) < 22)) pinTop += 22;
          usedPinYs.push(pinTop);
          const labels = [
            ...(c.supports || []).map((h) => `+ ${h}`),
            ...(c.contradicts || []).map((h) => `- ${h}`),
          ];
          const pin = document.createElement("button");
          pin.type = "button";
          pin.className = `pdf-margin-pin ${isCon ? "con" : isSup ? "sup" : "sup"}`;
          pin.style.top = `${pinTop}px`;
          pin.textContent = labels.length ? labels.join(" ") : c.id;
          pin.title = `${c.id} (p.${c.page}): ${c.statement}`;
          pin.addEventListener("click", () => openClaimProofModal(c.id));
          pageWrap.appendChild(pin);
        }
      });

      if (anchors) drawPdfAnchors(pageWrap, spans, anchors);

      pageWrap.addEventListener("mouseup", () => {
        const selText = (window.getSelection() ? window.getSelection().toString() : "").trim();
        if (selText.length >= 12 && onSelectPdfText) {
          onSelectPdfText(selText, safePg);
        }
      });
    } catch (err) {
      if (seq === _pdfRenderSeq) {
        stageHost.innerHTML = `<div class="profile-card" style="background:var(--bg-surface);color:var(--ink);">PDF.js viewer unavailable (${esc(err.message)}). Switch to <strong>Annotated Passages</strong> to read &amp; annotate extracted pages.</div>`;
      }
    }
  }

  // Page choice in the reader. A short document shows one button per page; a long one (a book
  // with hundreds of pages) shows Previous / Next, the first, nearby and last pages, and a field to
  // jump to any page, instead of a wall of buttons (owner, 2026-12-06).
  function readerPagerHtml(pages, cur, PART) {
    const pill = (n) => `<button type="button" class="doc-page-pill${n === cur ? " active" : ""}" data-doc-pg="${n}"${n === cur ? ' aria-current="page"' : ""}>${PART} ${n}</button>`;
    if (pages.length <= 12) return `<div class="doc-page-pills" style="margin:0;">${pages.map((pg) => pill(pg.page)).join("")}</div>`;
    const nums = pages.map((pg) => pg.page);
    const i = Math.max(0, nums.indexOf(cur));
    const show = [...new Set([0, i - 2, i - 1, i, i + 1, i + 2, nums.length - 1])].filter((k) => k >= 0 && k < nums.length).sort((a, b) => a - b);
    let items = "", last = -1;
    show.forEach((k) => { if (last >= 0 && k > last + 1) items += `<span class="doc-page-gap" aria-hidden="true">…</span>`; items += pill(nums[k]); last = k; });
    const prev = i > 0 ? nums[i - 1] : null, next = i < nums.length - 1 ? nums[i + 1] : null;
    return `<nav class="doc-pager" aria-label="${PART}s">
        <button type="button" class="btn btn-secondary btn-sm"${prev === null ? " disabled" : ` data-doc-pg="${prev}"`}>Previous</button>
        <div class="doc-page-pills" style="margin:0;">${items}</div>
        <button type="button" class="btn btn-secondary btn-sm"${next === null ? " disabled" : ` data-doc-pg="${next}"`}>Next</button>
        <label class="toolbar-field doc-page-jump"><span>Go to ${PART.toLowerCase()}</span>
          <input type="number" class="doc-page-input" min="${nums[0]}" max="${nums[nums.length - 1]}" value="${cur}" aria-label="Go to ${PART.toLowerCase()} (${nums[0]} to ${nums[nums.length - 1]})" />
        </label>
        <span class="muted doc-page-count">of ${nums[nums.length - 1]}</span>
      </nav>`;
  }

  /* ---------------- CT-B42: place a hypothesis in a document ----------------
     A hypothesis chip in the reader's tray is dragged (pointer events: mouse, pen and touch) onto a
     paragraph, the page heading or the document title, or picked up with a click / Enter and then
     put down with a click / Enter on the place. Esc cancels. Saving shows the chip busy; the toast
     offers Undo, which removes exactly that reference as a new version. */
  let placeState = null; // { mb, hid, chip, mode: "pick" | "drag", over, ghost, x, y, raf }
  let placeCtx = null; // { paperId, page, part, reopen } of the reader that is open
  let placeHandlersInstalled = false;

  function placeStatus(text) {
    const el = $("modalBody").querySelector("[data-place-status]");
    if (el) el.textContent = text;
  }
  function endPlacing() {
    if (!placeState) return;
    const s = placeState;
    placeState = null;
    if (s.raf) cancelAnimationFrame(s.raf);
    if (s.ghost) s.ghost.remove();
    if (s.over) s.over.classList.remove("is-drop-over");
    s.mb.classList.remove("is-placing", "is-dragging");
    s.chip.classList.remove("is-picked");
    s.chip.setAttribute("aria-pressed", "false");
    s.mb.querySelectorAll("[data-place-target]").forEach((t) => {
      t.removeAttribute("tabindex");
      t.removeAttribute("role");
      t.removeAttribute("aria-label");
    });
  }
  function startPlacing(chip, mode) {
    endPlacing();
    const mb = $("modalBody");
    placeState = { mb, hid: chip.dataset.placeHyp, chip, mode, over: null, ghost: null, x: 0, y: 0, raf: 0 };
    mb.classList.add("is-placing");
    chip.classList.add("is-picked");
    chip.setAttribute("aria-pressed", "true");
    mb.querySelectorAll("[data-place-target]").forEach((t) => {
      t.setAttribute("tabindex", "0");
      t.setAttribute("role", "button");
      t.setAttribute("aria-label", `Place ${placeState.hid} here: ${t.dataset.dropHint}`);
    });
    placeStatus(mode === "drag"
      ? `Drop ${placeState.hid} on a highlighted place.`
      : `${placeState.hid} is picked up. Click a highlighted place, or press Tab to reach it and Enter. Esc cancels.`);
  }
  function placeRefFor(target) {
    const level = target.dataset.placeTarget;
    return {
      paper_id: placeCtx.paperId,
      page: level === "document" ? null : placeCtx.page,
      paragraph: level === "paragraph" ? Number(target.dataset.paraIdx) + 1 : null,
      note: "",
    };
  }
  function describeRefPlace(ref, part = "page") {
    if (!ref.page) return `the whole document ${ref.paper_id}`;
    return `${ref.paper_id}, ${part} ${ref.page}${ref.paragraph ? `, paragraph ${ref.paragraph}` : ""}`;
  }
  // The shared save path for dropping and for the paragraph menu: busy feedback on the control,
  // the map and the card update, the reader stays on its page, and the toast offers Undo.
  async function saveHypothesisRef(hid, ref, busyEl, ctx) {
    const where = describeRefPlace(ref, ctx.part);
    const researcher = $("activeUserInput").value.trim() || "researcher";
    const spaceId = state.activeSpaceId || "default";
    let res;
    try {
      res = await runBusy(busyEl, "Saving…", () => apiPost("/api/hypotheses/add_ref", { space_id: spaceId, id: hid, ref, researcher }));
    } catch (err) {
      showToast(err.message, "error");
      return false;
    }
    if (!res) return false; // already saving
    if (res.already) {
      showToast(`${hid} already points to ${where}. Nothing changed.`, "info");
      return false;
    }
    state.workspace = res.workspace;
    renderAll();
    await ctx.reopen({ flashRef: { page: ref.page, paragraph: ref.paragraph } });
    const mb = $("modalBody");
    const placed = ref.paragraph
      ? mb.querySelector(`[data-place-target="paragraph"][data-para-idx="${ref.paragraph - 1}"]`)
      : mb.querySelector(`[data-place-target="${ref.page ? "page" : "document"}"]`);
    if (placed) {
      placed.classList.add("is-just-placed");
      placed.scrollIntoView({ block: "nearest" });
      setTimeout(() => placed.classList.remove("is-just-placed"), 2400);
    }
    showToast(`${hid} now points to ${where}. Saved as a new version.`, "success", {
      label: "Undo",
      busy: "Undoing…",
      onClick: async () => {
        const back = await apiPost("/api/hypotheses/remove_ref", { space_id: spaceId, id: hid, ref: res.ref, researcher });
        state.workspace = back.workspace;
        renderAll();
        const tray = $("modalBody").querySelector("[data-place-tray]");
        if (!$("modalBackdrop").classList.contains("hidden") && tray && tray.dataset.paperId === ref.paper_id) await ctx.reopen();
        showToast(`Undone: ${hid} no longer points to ${where}.`, "info");
      },
    });
    return true;
  }
  function placeOn(target) {
    const s = placeState;
    if (!s || !placeCtx || !target.isConnected) return;
    const ref = placeRefFor(target);
    const chip = s.chip, hid = s.hid;
    endPlacing();
    target.classList.add("is-saving");
    saveHypothesisRef(hid, ref, chip, placeCtx).finally(() => target.classList.remove("is-saving"));
  }
  // While dragging near the top or bottom edge of a scrolling box, scroll it.
  function placeAutoScroll() {
    const s = placeState;
    if (!s || s.mode !== "drag") return;
    let el = document.elementFromPoint(s.x, s.y);
    while (el && el !== document.body) {
      const cs = getComputedStyle(el);
      if (/(auto|scroll)/.test(cs.overflowY) && el.scrollHeight > el.clientHeight + 2) {
        const r = el.getBoundingClientRect();
        if (s.y < r.top + 48) el.scrollTop -= 14;
        else if (s.y > r.bottom - 48) el.scrollTop += 14;
        break;
      }
      el = el.parentElement;
    }
    s.raf = requestAnimationFrame(placeAutoScroll);
  }
  function installPlaceHandlers() {
    if (placeHandlersInstalled) return;
    placeHandlersInstalled = true;
    // Pick-up mode: a click on a place puts the hypothesis down there (before the place's own buttons react).
    document.addEventListener("click", (e) => {
      const s = placeState;
      if (!s || s.mode !== "pick") return;
      if (!s.chip.isConnected) { endPlacing(); return; }
      if (e.target.closest("[data-place-hyp]")) return;
      const t = e.target.closest("[data-place-target]");
      if (!t || !s.mb.contains(t)) return;
      e.preventDefault();
      e.stopPropagation();
      placeOn(t);
    }, true);
    document.addEventListener("keydown", (e) => {
      const s = placeState;
      if (!s) return;
      if (!s.chip.isConnected) { endPlacing(); return; }
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopImmediatePropagation(); // Esc cancels placing; it does not close the reader
        const chip = s.chip;
        endPlacing();
        placeStatus("Cancelled. Nothing was saved.");
        chip.focus();
        return;
      }
      const t = e.target.closest && e.target.closest("[data-place-target]");
      if ((e.key === "Enter" || e.key === " ") && t && e.target === t) {
        e.preventDefault();
        placeOn(t);
      }
    }, true);
  }
  function bindPlaceTray(mb, ctx) {
    installPlaceHandlers();
    placeCtx = ctx;
    const tray = mb.querySelector("[data-place-tray]");
    if (!tray) return;
    const filter = tray.querySelector("[data-place-filter]");
    if (filter) {
      filter.addEventListener("input", () => {
        const q = filter.value.trim().toLowerCase();
        tray.querySelectorAll("[data-place-hyp]").forEach((c) => c.classList.toggle("hidden", Boolean(q) && !c.title.toLowerCase().includes(q)));
      });
    }
    tray.querySelectorAll("[data-place-hyp]").forEach((chip) => {
      let suppressClick = false;
      chip.addEventListener("click", (e) => {
        if (suppressClick) { suppressClick = false; return; }
        if (placeState && placeState.chip === chip) {
          endPlacing();
          placeStatus("Cancelled. Nothing was saved.");
          return;
        }
        startPlacing(chip, "pick");
        if (e.detail === 0) { // keyboard: go straight to the first place
          const first = mb.querySelector("[data-place-target]");
          if (first) first.focus();
        }
      });
      chip.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0 || chip.getAttribute("aria-busy") === "true") return;
        const sx = ev.clientX, sy = ev.clientY;
        let dragging = false;
        const move = (e) => {
          if (!dragging) {
            if (Math.hypot(e.clientX - sx, e.clientY - sy) < 6) return;
            dragging = true;
            startPlacing(chip, "drag");
            const ghost = document.createElement("div");
            ghost.className = "place-ghost";
            ghost.textContent = chip.dataset.placeHyp;
            document.body.appendChild(ghost);
            placeState.ghost = ghost;
            mb.classList.add("is-dragging");
            placeState.raf = requestAnimationFrame(placeAutoScroll);
          }
          const st = placeState;
          if (!st) return;
          e.preventDefault();
          st.x = e.clientX;
          st.y = e.clientY;
          st.ghost.style.transform = `translate(${e.clientX + 14}px, ${e.clientY + 10}px)`;
          const under = document.elementFromPoint(e.clientX, e.clientY);
          const t = under && under.closest("[data-place-target]");
          const over = t && mb.contains(t) ? t : null;
          if (over !== st.over) {
            if (st.over) st.over.classList.remove("is-drop-over");
            if (over) over.classList.add("is-drop-over");
            st.over = over;
          }
        };
        const up = (e) => {
          window.removeEventListener("pointermove", move);
          window.removeEventListener("pointerup", up);
          window.removeEventListener("pointercancel", up);
          if (!dragging) return; // a plain click: the click handler picks the hypothesis up
          suppressClick = true;
          setTimeout(() => { suppressClick = false; }, 0);
          const target = placeState && placeState.over;
          if (target && e.type === "pointerup") placeOn(target);
          else {
            endPlacing();
            placeStatus("Not placed: drop it on a highlighted place.");
          }
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", up);
        window.addEventListener("pointercancel", up);
      });
    });
  }

  async function openDocumentReaderModal(paperId, activePage = 1, highlightQuote = "", opts = {}) {
    const ws = state.workspace || { papers: [], claims: [], hypotheses: [] };
    const paper = (ws.papers || []).find((p) => p.id === paperId);
    if (!paper) {
      showToast(`Document '${paperId}' not found in vault.`, "warn");
      return;
    }
    try {
      await ensurePaperPages(paper);
    } catch (err) {
      showToast(`Could not load pages: ${err.message}`, "error");
    }

    const pages = paper.pages || [];
    const curPgObj = pages.find((pg) => pg.page === activePage) || pages[0] || { page: 1, text: "No text extracted." };
    const fmt = docFormat(paper);
    const isImage = fmt.kind === "image";
    // Live app: the stored original from the server. Static demo and snapshots: embedded copy.
    const imgSrc = isImage ? (state.isSnapshot ? paper.original_data_url : paper.original_url || paper.original_data_url) || "" : "";
    const PART = fmt.unit === "section" ? "Section" : "Page";
    const part = PART.toLowerCase();
    const docNotes = notesFor(paper.id);
    const canWrite = !state.isSnapshot;
    const hasPdf = Boolean(paper.has_pdf && paper.pdf_url && !state.isSnapshot);
    const canAttachPdf = !hasPdf && !isImage && fmt.unit === "page" && !state.isSnapshot && (!paper.origin_project || paper.origin_project === (state.activeSpaceId || "default"));
    const readerMode = isImage ? "image" : opts.mode || (hasPdf ? "split" : "passages");
    const pdfScale = Number(opts.scale || 1.15);
    const focusHyp = opts.focusHypothesis || "ALL";

    const hypLinks = collectPaperHypLinks(paper, ws);
    const refHypIds = (ws.hypotheses || []).filter((h) => (h.source_refs || []).some((r) => r.paper_id === paper.id)).map((h) => h.id);
    const allLinkedHypIds = [...new Set([...hypLinks.map((l) => l.hypothesis_id), ...refHypIds])].sort();
    const linkedClaimsAll = (ws.claims || []).filter((c) => c.source === paper.id);
    const pageClaims = linkedClaimsAll.filter((c) => {
      if ((c.page || 1) !== curPgObj.page) return false;
      if (focusHyp === "ALL") return true;
      return (c.supports || []).includes(focusHyp) || (c.contradicts || []).includes(focusHyp);
    });

    // Build Document-Level Hypothesis Origin Map (Supports vs. Contradicts grouped cleanly)
    const groupedHyps = new Map();
    hypLinks.forEach((l) => {
      const k = `${l.relation}:${l.hypothesis_id}`;
      if (!groupedHyps.has(k)) {
        groupedHyps.set(k, {
          hypothesis_id: l.hypothesis_id,
          hypothesis_title: l.hypothesis_title,
          relation: l.relation,
          pages: new Set([l.page || 1]),
          firstPage: l.page || 1,
          firstQuote: l.quote || "",
        });
      } else {
        groupedHyps.get(k).pages.add(l.page || 1);
      }
    });
    const supOrigin = [...groupedHyps.values()].filter((g) => g.relation === "supports");
    const conOrigin = [...groupedHyps.values()].filter((g) => g.relation === "contradicts");

    // Hypotheses that point at a place in this document (CT-056 references), for the ribbon.
    const ribbonRefs = (ws.hypotheses || []).flatMap((h) => (h.source_refs || []).filter((r) => r.paper_id === paper.id && r.page).map((r) => ({ h, r })))
      .sort((a, b) => (a.r.page - b.r.page) || ((a.r.paragraph || 0) - (b.r.paragraph || 0)));
    const originRibbonHtml = `
      <div class="reader-hyp-ribbon">
        <div class="reader-hyp-row">
          <span style="font-size:12px;font-weight:700;">Hypotheses in this document:</span>
          ${!supOrigin.length && !conOrigin.length && !ribbonRefs.length ? `<span class="muted" style="font-size:12px;">None yet. Drag a hypothesis from the row below onto a paragraph, or mark text in the PDF.</span>` : ""}
          ${ribbonRefs.map(({ h, r }) => `<button type="button" class="badge badge-info ref-jump" style="border:none;cursor:pointer;" data-jump-ref-pg="${esc(r.page)}" data-jump-ref-para="${esc(r.paragraph || "")}" title="${esc(`${h.id} · ${h.title} is based on ${PART.toLowerCase()} ${r.page}${r.paragraph ? `, paragraph ${r.paragraph}` : ""}${r.note ? ` — ${r.note}` : ""}`)}">${esc(h.id)} · ${PART === "Section" ? "§" : "p."}${esc(r.page)}${r.paragraph ? ` ¶${esc(r.paragraph)}` : ""}</button>`).join("")}
          ${supOrigin.map((g) => `<button type="button" class="badge badge-success" style="border:none;cursor:pointer;" data-jump-hyp="${esc(g.hypothesis_id)}" data-jump-pg="${g.firstPage}" data-jump-q="${esc(g.firstQuote)}" title="Jump to supporting passage on p.${g.firstPage}">+ ${esc(g.hypothesis_id)} · ${esc(g.hypothesis_title.slice(0, 26))} (p.${[...g.pages].sort((a,b)=>a-b).join(",")})</button>`).join("")}
          ${conOrigin.map((g) => `<button type="button" class="badge badge-danger" style="border:none;cursor:pointer;" data-jump-hyp="${esc(g.hypothesis_id)}" data-jump-pg="${g.firstPage}" data-jump-q="${esc(g.firstQuote)}" title="Jump to contradicting passage on p.${g.firstPage}">− ${esc(g.hypothesis_id)} · ${esc(g.hypothesis_title.slice(0, 26))} (p.${[...g.pages].sort((a,b)=>a-b).join(",")})</button>`).join("")}
        </div>
      </div>
    `;

    // Build paragraph-level annotated blocks
    const rawParas = curPgObj.text.split(/\n{2,}/).map((p) => p.trim()).filter(Boolean);
    const paragraphs = rawParas.length ? rawParas : [curPgObj.text || "No text extracted on this page."];
    const extraSearchClaims = highlightQuote && !pageClaims.some((c) => normPdfMatch(c.quote) === normPdfMatch(highlightQuote))
      ? [{ id: "FOCUS", title: "Focused Quote", statement: "Jumped from Hypothesis / Proof Link", quote: highlightQuote, supports: [], contradicts: [], verified: true, status: "approved" }, ...pageClaims]
      : pageClaims;

    // Hypotheses that point at this document, page or paragraph (W3C-style locators, see hypothesis_provenance.py)
    const refsHere = (ws.hypotheses || []).flatMap((h) => (h.source_refs || []).filter((r) => r.paper_id === paper.id).map((r) => ({ h, r })));
    const refBadge = ({ h, r }) => `<span class="badge badge-muted ref-badge" data-hyp-card="${esc(h.id)}" style="cursor:pointer;" title="${esc(h.title)}${r.note ? ` — ${esc(r.note)}` : ""}">📌 ${esc(h.id)}</span>`;
    const docLevelRefs = refsHere.filter(({ r }) => !r.page || (r.page === curPgObj.page && !r.paragraph));
    const noteChip = (a) => `<button type="button" class="note-chip" data-note-open="${esc(a.id)}" title="${esc(a.note.slice(0, 160))}">Note ${esc(a.id)}</button>`;
    // Notes on the whole document, or on this page/section without a paragraph.
    const looseNotes = docNotes.filter((a) => !a.region && (a.page === null || (a.page === curPgObj.page && !a.paragraph)));
    const passagesHtml = paragraphs.map((pText, pIdx) => {
      const { html, matchedClaims } = highlightParagraphHtml(pText, extraSearchClaims);
      const paraRefs = refsHere.filter(({ r }) => r.page === curPgObj.page && r.paragraph === pIdx + 1);
      const paraNotes = docNotes.filter((a) => a.page === curPgObj.page && a.paragraph === pIdx + 1);
      const isFocused = highlightQuote && pText.toLowerCase().includes(highlightQuote.slice(0, 28).toLowerCase());
      const hasSup = matchedClaims.some((c) => (c.supports || []).length > 0);
      const hasCon = matchedClaims.some((c) => (c.contradicts || []).length > 0);
      const cardCls = `reader-passage-card${hasSup ? " has-sup" : ""}${hasCon ? " has-con" : ""}${paraRefs.length ? " has-ref" : ""}`;
      const badgeLinks = matchedClaims
        .filter((c) => c.id !== "FOCUS")
        .map((c) => {
          const hTags = [
            ...(c.supports || []).map((h) => `<span class="badge badge-success" data-hyp-card="${esc(h)}" style="cursor:pointer;" title="Open hypothesis card">+ ${esc(h)}</span>`),
            ...(c.contradicts || []).map((h) => `<span class="badge badge-danger" data-hyp-card="${esc(h)}" style="cursor:pointer;" title="Open hypothesis card">− ${esc(h)}</span>`),
          ].join(" ");
          return `<button type="button" class="btn btn-ghost btn-sm" data-doc-jump-claim="${esc(c.id)}"><strong>${esc(c.id)}</strong></button> ${hTags}`;
        })
        .join(" ");

      return `
        <div class="${cardCls}" data-para-idx="${pIdx}" ${canWrite ? `data-place-target="paragraph" data-drop-hint="Paragraph ${pIdx + 1}"` : ""} ${isFocused ? 'data-para-focused="1"' : ""}>
          <span class="para-num" title="Paragraph ${pIdx + 1} in ${part} ${curPgObj.page}. Hypotheses and notes can point exactly here.">¶${pIdx + 1}</span>
          <div style="white-space:pre-wrap;">${html}</div>
          <div class="reader-passage-footer">
            <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;">
              ${paraRefs.map(refBadge).join(" ")}
              ${paraNotes.map(noteChip).join(" ")}
              ${badgeLinks || (paraRefs.length || paraNotes.length ? "" : `<span class="muted" style="font-size:12px;">No hypothesis points here yet</span>`)}
            </div>
            ${state.isSnapshot
              ? `<button type="button" class="btn btn-ghost btn-sm" data-para-copilot="${pIdx}">Ask AI</button>`
              : `<details class="row-menu para-menu">
                  <summary class="btn btn-ghost btn-sm" aria-label="Use paragraph ${pIdx + 1} for a hypothesis">Use this paragraph ▾</summary>
                  <div class="row-menu-popover">
                    <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-new-hyp-para="${pIdx}" title="Open the hypothesis editor with this paragraph as its first source">Start a new hypothesis here</button>
                    <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-pin-para="${pIdx}" title="Save a word-for-word quote from this paragraph as evidence for or against a hypothesis">Quote it as evidence…</button>
                    <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-ref-para="${pIdx}" title="Note that a hypothesis is based on this paragraph, page or document (no quote needed)">Mark as basis of a hypothesis…</button>
                    <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-note-para="${pIdx}" title="Write down what you noticed here. A note is not evidence and changes no hypothesis.">Add a note…</button>
                    <button type="button" class="btn btn-ghost btn-sm menu-item-btn" data-para-copilot="${pIdx}">Ask AI about it</button>
                  </div>
                </details>`}
          </div>
        </div>`;
    }).join("");

    const hypOpts = `<option value="">-- Link Existing Hypothesis (Optional) --</option>` + (ws.hypotheses || []).map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("");
    const pinFormHtml = `
      <div class="profile-card hidden" data-pin-form-box style="margin-top:8px;border-left:4px solid var(--accent);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <strong>Anchor Passage to Claim / Hypothesis (${PART} ${curPgObj.page})</strong>
          <button type="button" class="btn btn-ghost btn-sm" data-pin-cancel>Cancel</button>
        </div>
        <form data-pin-form style="display:flex;flex-direction:column;gap:6px;">
          <textarea name="quote" rows="2" placeholder="Verbatim quote on ${part} ${curPgObj.page}…" required></textarea>
          <input type="text" name="statement" placeholder="Concise claim summary / scientific takeaway…" required />
          <div class="two-col-grid">
            <select name="hypothesis_id">${hypOpts}</select>
            <select name="polarity">
              <option value="supports">Supports Hypothesis (+)</option>
              <option value="contradicts">Contradicts Hypothesis (−)</option>
            </select>
          </div>
          <input type="text" name="new_hypothesis_title" placeholder="Or create brand-new hypothesis title anchored here (optional)…" />
          <button type="submit" class="btn btn-primary btn-sm">Verify Quote &amp; Pin to Space</button>
        </form>
      </div>
    `;

    const hypLinkOpts = `<option value="">No, just a note</option>` + (ws.hypotheses || []).filter((h) => !h.readonly_ref).map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("");
    const noteFormHtml = canWrite ? `
      <div class="profile-card hidden note-form-box" data-note-form-box>
        <div class="note-form-head"><strong>Add a note</strong><button type="button" class="icon-btn" data-note-cancel aria-label="Close" title="Close">×</button></div>
        <form data-note-form class="form-stack">
          <div class="muted" data-note-target></div>
          <label class="field"><span>Note</span><textarea name="note" rows="3" maxlength="5000" required placeholder="e.g., The y-axis is logarithmic, so the dip is smaller than it looks."></textarea></label>
          <label class="field"><span>Does it concern a hypothesis? <span class="muted">(optional)</span></span><select name="link">${hypLinkOpts}</select></label>
          <div class="form-actions"><button type="button" class="btn btn-ghost" data-note-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save note</button></div>
        </form>
      </div>` : "";
    const notePanelHtml = `<div class="profile-card hidden note-panel" data-note-panel aria-live="polite"></div>`;
    const selectionBarHtml = canWrite ? `
      <div class="selection-bar hidden" data-selection-bar>
        <span class="muted" data-selection-preview></span>
        <button type="button" class="btn btn-secondary btn-sm" data-sel-link>Link to a hypothesis…</button>
        <button type="button" class="btn btn-secondary btn-sm" data-sel-newhyp>New hypothesis from this</button>
        <button type="button" class="btn btn-secondary btn-sm" data-sel-quote>Quote it as evidence…</button>
        <button type="button" class="btn btn-secondary btn-sm" data-sel-note>Add a note…</button>
        <div class="selection-link-form hidden" data-sel-link-box></div>
      </div>` : "";
    const imagePaneHtml = isImage ? `
      <div class="image-reader">
        ${imgSrc
          ? `<div class="image-stage${canWrite ? " can-draw" : ""}" data-image-stage>
              <img src="${esc(imgSrc)}" alt="${esc(paper.title)}" draggable="false" />
              <div class="image-overlay" data-image-overlay>
                ${docNotes.filter((a) => a.region).map((a) => {
                  const m = /^xywh=percent:([0-9.]+),([0-9.]+),([0-9.]+),([0-9.]+)$/.exec(a.region);
                  if (!m) return "";
                  return `<button type="button" class="note-box" data-note-open="${esc(a.id)}" style="left:${m[1]}%;top:${m[2]}%;width:${m[3]}%;height:${m[4]}%;" aria-label="Note ${esc(a.id)}: ${esc(a.note.slice(0, 80))}"><span class="note-box-num">${docNotes.indexOf(a) + 1}</span></button>`;
                }).join("")}
              </div>
            </div>`
          : `<div class="profile-card">This image is not part of this export. Open the project in the app to see it.</div>`}
        <div class="image-notes">
          <div class="section-label" style="margin-top:0;">Notes on this image (${docNotes.length})</div>
          ${docNotes.length
            ? `<ol class="note-list">${docNotes.map((a) => `<li><button type="button" class="link-btn" data-note-open="${esc(a.id)}">${esc(a.id)}</button> <span class="muted">${a.region ? "box" : "whole image"}</span> · ${esc(a.note.slice(0, 120))}${a.note.length > 120 ? "…" : ""}</li>`).join("")}</ol>`
            : `<p class="muted">No notes yet.${canWrite ? " Drag a box on the image to add one." : ""}</p>`}
          ${canWrite ? `<button type="button" class="btn btn-secondary btn-sm" data-note-whole>Add a note to the whole image…</button>` : ""}
          ${notePanelHtml}
          ${noteFormHtml}
        </div>
      </div>` : "";

    const pdfPaneHtml = `
      <div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:6px;flex-wrap:wrap;">
          <span class="badge badge-info">Open-Source Mozilla PDF.js (Apache-2.0 · Local)</span>
          <div style="display:flex;gap:4px;align-items:center;">
            <button type="button" class="btn btn-secondary btn-sm" data-pdf-zoom="out">−</button>
            <span class="mono" style="font-size:12px;">${Math.round(pdfScale * 100)}%</span>
            <button type="button" class="btn btn-secondary btn-sm" data-pdf-zoom="in">+</button>
            <a class="btn btn-ghost btn-sm" href="${esc(paper.pdf_url)}" target="_blank" rel="noopener noreferrer">Raw PDF ↗</a>
          </div>
        </div>
        <div class="pdf-viewer-shell" data-pdf-stage></div>
        ${selectionBarHtml}
        <div class="muted" style="font-size:12px;margin-top:4px;">Tip: mark a passage in the PDF to link it to a hypothesis, start a new one, quote it as evidence or add a note.</div>
      </div>`;

    // CT-B42: a heading for the page shown, which is also where a hypothesis is dropped to point at
    // the whole page, and a tray of hypotheses to drag onto a paragraph, the page or the title.
    const pageHeadHtml = `<div class="reader-page-head" ${canWrite ? `data-place-target="page" data-drop-hint="Whole ${part}"` : ""}>${PART} ${curPgObj.page}</div>`;
    const placeable = canWrite ? (ws.hypotheses || []).filter((h) => !h.readonly_ref) : [];
    const placeWhere = isImage ? "the document title (the whole image)" : "a paragraph, the page heading or the document title";
    const placeTrayHtml = !canWrite ? "" : `
      <div class="place-tray" data-place-tray data-paper-id="${esc(paper.id)}">
        <div class="place-tray-head">
          <strong>Place a <span class="term" data-term="hypothesis">hypothesis</span> in this document</strong>
          ${placeable.length > 8 ? `<input type="search" class="place-filter" data-place-filter aria-label="Find a hypothesis to place" placeholder="e.g., H-002 or centroid" />` : ""}
          <details class="learn-more"><summary>How does this work?</summary>
            <p>Drag a hypothesis onto ${placeWhere}. It then points at exactly that place: the hypothesis card lists it, the reader shows it next to the place, and the map draws a dotted “based on” line to this document. It is saved as a new version, and Undo takes it back.</p>
            <p>Without a mouse: click a hypothesis (or press Enter on it), then click the place (or press Tab to reach it and Enter). Esc cancels. The menu <em>Use this paragraph</em> → <em>Mark as basis of a hypothesis…</em> does the same with a short note.</p>
          </details>
        </div>
        ${placeable.length
          ? `<div class="place-chips">${placeable.map((h) => `<button type="button" class="place-chip" data-place-hyp="${esc(h.id)}" data-no-busy aria-pressed="false" title="${esc(`${h.id} · ${h.title}`)}" aria-label="${esc(`${h.id}: ${h.title}. Drag it onto ${placeWhere}, or press Enter and then choose the place.`)}"><span class="place-dot" style="background:${HYP_STATUS_COLOR[h.status] || HYP_STATUS_COLOR.untested}" aria-hidden="true"></span><span class="place-chip-id">${esc(h.id)}</span><span class="place-chip-title">${esc(h.title)}</span></button>`).join("")}</div>`
          : `<p class="muted place-empty">There is no hypothesis yet. ${isImage ? "Write one in 2 Hypotheses first." : "Choose <em>Use this paragraph</em> → <em>Start a new hypothesis here</em> next to a paragraph."}</p>`}
        <div class="muted place-status" data-place-status aria-live="polite"></div>
      </div>`;
    const notesStripHtml = looseNotes.length ? `<div class="reader-help"><strong>Notes on this ${looseNotes.some((a) => a.page === null) ? "document" : part}:</strong> ${looseNotes.map(noteChip).join(" ")}</div>` : "";
    const sideForms = isImage ? "" : `${notePanelHtml}${noteFormHtml}`;
    const bodyLayoutHtml = isImage
      ? imagePaneHtml
      : readerMode === "split" && hasPdf
        ? `<div class="reader-split">${pdfPaneHtml}<div>${pageHeadHtml}<div class="reader-passages-pane">${passagesHtml}</div>${pinFormHtml}${sideForms}</div></div>`
        : readerMode === "pdf" && hasPdf
          ? `${pageHeadHtml}${pdfPaneHtml}${pinFormHtml}${sideForms}`
          : `${pageHeadHtml}<div class="reader-passages-pane">${passagesHtml}</div>${pinFormHtml}${sideForms}`;

    const modeButtons = hasPdf
      ? `<div class="segmented" data-reader-modes>
           <button type="button" class="seg-btn${readerMode === "split" ? " active" : ""}" data-rmode="split">Split: PDF + Passages</button>
           <button type="button" class="seg-btn${readerMode === "pdf" ? " active" : ""}" data-rmode="pdf">Original PDF (PDF.js)</button>
           <button type="button" class="seg-btn${readerMode === "passages" ? " active" : ""}" data-rmode="passages">Annotated Passages</button>
         </div>`
      : canAttachPdf ? `<button type="button" class="btn btn-secondary btn-sm" data-reader-attach-pdf="${esc(paper.id)}">+ Add the PDF for this document</button>` : "";
    const readerHelpHtml = isImage
      ? `<div class="reader-help"><strong>An image has no text to quote.</strong> ${canWrite ? "Drag a box on the image to write a <span class=\"term\" data-term=\"annotation\">note</span> about that region, or add a note to the whole image. A note can name the hypothesis it concerns." : "Click a box to read its note."}</div>`
      : fmt.unit === "section"
        ? `<div class="reader-help"><strong>This ${esc(fmt.label)} has no fixed pages,</strong> so it is split into sections at its headings and places are given as section numbers (§). <em>Use this paragraph</em> starts a hypothesis, quotes it as evidence, marks it as a basis or adds a note.</div>`
        : hasPdf
      ? `<div class="reader-help"><strong>Link this document to a hypothesis:</strong> drag a hypothesis onto a paragraph in the PDF, or mark text in the PDF and choose <em>Link to a hypothesis</em>. Blue boxes and flags in the PDF show where hypotheses point; a blue frame means the whole page.</div>`
      : paper.has_pdf && state.isSnapshot
        ? `<div class="reader-help"><strong>You are reading the text taken from the PDF.</strong> The PDF itself opens only in the app on your own computer; this online demo shows its text, page by page, with the same quotes.</div>`
      : `<div class="reader-help"><strong>You are reading the extracted text</strong> because no PDF file is attached to this document. <em>Use this paragraph</em> next to each paragraph starts a new hypothesis there, saves a word-for-word quote as evidence, or marks the paragraph, page or document as a basis. ${canAttachPdf ? "To see the original layout, use <em>+ Add the PDF for this document</em> above: the text and its verified quotes stay unchanged." : ""}</div>`;

    openModal(
      isImage ? `Document Reader — ${paper.id} · image` : `Document Reader — ${paper.id} · ${part} ${curPgObj.page}${pages.length > 1 ? ` (${pages.length} ${partWord(fmt, pages.length)}${fmt.unit === "page" ? " with text" : ""})` : ""}`,
      `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <span class="badge ${paper.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(paper.tlp)}</span>
            ${formatBadge(paper)}
            ${!isImage && paper.original_url && fmt.tag === "DOCX" && canWrite ? `<a class="link-btn" href="${esc(paper.original_url)}" download>Download the Word file</a>` : ""}
            <span class="muted" style="font-size:12px;">${esc((paper.authors || []).join(", "))} (${esc(paper.year)})</span>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            ${isImage ? "" : `<select data-reader-hyp-filter aria-label="Filter highlighted hypothesis" style="padding:3px 8px;font-size:12px;">
              <option value="ALL">Highlight: All Hypotheses (${allLinkedHypIds.length})</option>
              ${allLinkedHypIds.map((hid) => `<option value="${esc(hid)}" ${focusHyp === hid ? "selected" : ""}>Focus: ${esc(hid)}</option>`).join("")}
            </select>`}
            ${modeButtons}
          </div>
        </div>
        <h3 class="reader-doc-title" ${canWrite ? `data-place-target="document" data-drop-hint="Whole document"` : ""}>${esc(paper.title)}</h3>
        ${isImage ? "" : originRibbonHtml}
        ${placeTrayHtml}
        ${isImage ? "" : `<div class="reader-toolbar">
          ${readerPagerHtml(pages, curPgObj.page, PART)}
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" data-doc-copilot="reflect">Reflect ${PART} ${curPgObj.page} (AI)</button>
            <button type="button" class="btn btn-secondary btn-sm" data-doc-ach="1">Hypothesis Matrix →</button>
          </div>
        </div>`}
        ${readerHelpHtml}
        ${isImage ? "" : notesStripHtml}
        ${docLevelRefs.length ? `<div class="reader-help"><strong>Hypotheses based on this ${docLevelRefs.some(({ r }) => !r.page) ? "document" : "page"}:</strong> ${docLevelRefs.map(refBadge).join(" ")}</div>` : ""}
        ${bodyLayoutHtml}
      `,
      true
    );

    const mb = $("modalBody");
    const openPinWithText = (quoteText) => {
      const box = mb.querySelector("[data-pin-form-box]");
      if (!box) return;
      box.classList.remove("hidden");
      box.querySelector("textarea[name='quote']").value = quoteText;
      box.querySelector("input[name='statement']").value = quoteText.slice(0, 140);
      box.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };

    // ---- Notes (CT-052): one form for paragraph, passage, image box and whole document.
    const reopenReader = (extra = {}) => openDocumentReaderModal(paper.id, curPgObj.page, "", { ...opts, flashRef: null, mode: readerMode === "image" ? undefined : readerMode, scale: pdfScale, focusHypothesis: focusHyp, ...extra });
    const placeContext = { paperId: paper.id, page: curPgObj.page, part, reopen: reopenReader };
    bindPlaceTray(mb, placeContext);
    let pendingNote = null;
    const describeNoteTarget = (t) => {
      if (t.region) return "A note on the box you drew.";
      if (isImage) return "A note on the whole image.";
      const where = t.page ? `${part} ${t.page}${t.paragraph ? `, paragraph ${t.paragraph}` : ""}` : "the whole document";
      return t.exact ? `A note on the passage “${t.exact.slice(0, 120)}${t.exact.length > 120 ? "…" : ""}” (${where}).` : `A note on ${where}.`;
    };
    const openNoteForm = (target) => {
      const box = mb.querySelector("[data-note-form-box]");
      if (!box) return;
      pendingNote = target;
      mb.querySelector("[data-note-panel]")?.classList.add("hidden");
      box.querySelector("[data-note-target]").textContent = describeNoteTarget(target);
      box.classList.remove("hidden");
      box.scrollIntoView({ behavior: "smooth", block: "nearest" });
      box.querySelector("textarea").focus();
    };
    const closeNoteForm = () => {
      const box = mb.querySelector("[data-note-form-box]");
      if (box) box.classList.add("hidden");
      mb.querySelector("[data-drawing-box]")?.remove();
      pendingNote = null;
    };
    mb.querySelectorAll("[data-note-cancel]").forEach((b) => b.addEventListener("click", closeNoteForm));
    const noteForm = mb.querySelector("[data-note-form]");
    if (noteForm) {
      noteForm.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        if (!pendingNote) return;
        const fd = new FormData(noteForm);
        const submitBtn = noteForm.querySelector("button[type=submit]");
        await runBusy(submitBtn, "Saving…", async () => {
          try {
            const res = await apiPost("/api/annotations/create", {
              space_id: state.activeSpaceId || "default",
              source: paper.id,
              ...pendingNote,
              note: String(fd.get("note") || ""),
              links: fd.get("link") ? [String(fd.get("link"))] : [],
              researcher: $("activeUserInput").value.trim() || "researcher",
            });
            state.workspace = res.workspace;
            renderAll();
            const a = res.annotation;
            showToast(a.exact && a.quote_found === false
              ? `Saved ${a.id}. The marked passage was not found word for word in the archived text; the note shows this.`
              : `Saved ${a.id}.`, a.exact && a.quote_found === false ? "warn" : "success");
            reopenReader();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    }
    // Text marked inside a paragraph is remembered, so "Add a note…" can point at that passage.
    let lastParaSelection = null;
    mb.querySelectorAll(".reader-passage-card").forEach((cardEl) => cardEl.addEventListener("mouseup", () => {
      const txt = (window.getSelection() ? window.getSelection().toString() : "").trim();
      lastParaSelection = txt.length >= 3 ? { idx: Number(cardEl.dataset.paraIdx), text: txt } : null;
    }));
    mb.querySelectorAll("[data-note-para]").forEach((btn) => btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.notePara || 0);
      const exact = lastParaSelection && lastParaSelection.idx === idx ? lastParaSelection.text : "";
      openNoteForm({ page: curPgObj.page, paragraph: idx + 1, exact });
    }));
    mb.querySelectorAll("[data-note-whole]").forEach((btn) => btn.addEventListener("click", () => openNoteForm({})));

    // A passage marked in the PDF: quote it as evidence or write a note about it.
    let pendingSelection = "";
    const selBar = mb.querySelector("[data-selection-bar]");
    const showSelectionChoice = (text) => {
      if (!selBar) return;
      pendingSelection = text;
      const idx = paragraphOfSelection(paragraphs, text);
      selBar.querySelector("[data-selection-preview]").textContent = `Marked in ${part} ${curPgObj.page}${idx >= 0 ? `, paragraph ${idx + 1}` : ""}: “${text.slice(0, 80)}${text.length > 80 ? "…" : ""}”`;
      const box = selBar.querySelector("[data-sel-link-box]");
      box.classList.add("hidden");
      box.innerHTML = "";
      selBar.classList.remove("hidden");
    };
    if (selBar) {
      // The marked passage is matched to its paragraph in the archived text, so the reference
      // points at page and paragraph like everywhere else; if no paragraph matches, at the page.
      selBar.querySelector("[data-sel-link]").addEventListener("click", () => {
        const idx = paragraphOfSelection(paragraphs, pendingSelection);
        openRefForm(selBar.querySelector("[data-sel-link-box]"), idx >= 0 ? idx : null);
      });
      selBar.querySelector("[data-sel-newhyp]").addEventListener("click", () => {
        const idx = paragraphOfSelection(paragraphs, pendingSelection);
        startHypothesisAt(idx >= 0 ? idx : null);
      });
      selBar.querySelector("[data-sel-quote]").addEventListener("click", () => { selBar.classList.add("hidden"); openPinWithText(pendingSelection); });
      selBar.querySelector("[data-sel-note]").addEventListener("click", () => { selBar.classList.add("hidden"); openNoteForm({ page: curPgObj.page, exact: pendingSelection }); });
    }

    // Draw a box on an image: press, drag, release. Coordinates are stored in percent of the
    // image, so the box stays in place at any zoom or window size.
    const overlay = mb.querySelector("[data-image-overlay]");
    if (overlay && canWrite) {
      let start = null, boxEl = null;
      const pct = (ev) => {
        const r = overlay.getBoundingClientRect();
        return { x: Math.max(0, Math.min(100, ((ev.clientX - r.left) / r.width) * 100)), y: Math.max(0, Math.min(100, ((ev.clientY - r.top) / r.height) * 100)) };
      };
      const rectOf = (a, b) => ({ x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y) });
      overlay.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0 || ev.target.closest(".note-box")) return;
        ev.preventDefault();
        closeNoteForm();
        start = pct(ev);
        boxEl = document.createElement("div");
        boxEl.className = "note-box is-drawing";
        boxEl.dataset.drawingBox = "1";
        overlay.appendChild(boxEl);
        try { overlay.setPointerCapture(ev.pointerId); } catch (_) { /* synthetic or finished pointer */ }
      });
      overlay.addEventListener("pointermove", (ev) => {
        if (!start || !boxEl) return;
        const r = rectOf(start, pct(ev));
        Object.assign(boxEl.style, { left: `${r.x}%`, top: `${r.y}%`, width: `${r.w}%`, height: `${r.h}%` });
      });
      const finish = (ev) => {
        if (!start || !boxEl) return;
        const r = rectOf(start, pct(ev));
        start = null;
        if (r.w < 1 || r.h < 1) {
          boxEl.remove();
          boxEl = null;
          showToast("Drag a larger box to mark a region.", "info");
          return;
        }
        const f = (v) => Math.round(v * 100) / 100;
        const keep = boxEl;
        boxEl = null;
        openNoteForm({ region: `xywh=percent:${f(r.x)},${f(r.y)},${f(r.w)},${f(r.h)}` });
        keep.classList.add("is-pending"); // stays visible until the note is saved or cancelled
      };
      overlay.addEventListener("pointerup", finish);
      overlay.addEventListener("pointercancel", () => { start = null; boxEl?.remove(); boxEl = null; });
    }

    // Read, change or remove one note.
    const showNote = (id) => {
      const a = docNotes.find((x) => x.id === id);
      const panel = mb.querySelector("[data-note-panel]");
      if (!a || !panel) return;
      closeNoteForm();
      mb.querySelectorAll(".note-box").forEach((b) => b.classList.toggle("is-active", b.dataset.noteOpen === id));
      const where = a.region ? "box on the image" : a.page === null ? (isImage ? "whole image" : "whole document") : `${PART} ${a.page}${a.paragraph ? `, paragraph ${a.paragraph}` : ""}`;
      const when = (a.updated_at || a.created_at || "").slice(0, 10);
      panel.innerHTML = `
        <div class="note-form-head"><strong>Note ${esc(a.id)}</strong><button type="button" class="icon-btn" data-note-panel-close aria-label="Close" title="Close">×</button></div>
        <div class="muted">${esc(where)} · ${esc(a.updated_by || a.created_by)}${when ? ` · ${esc(when)}` : ""}${a.tlp !== paper.tlp ? ` · ${esc(TLP_PLAIN[a.tlp] || a.tlp)}` : ""}</div>
        ${a.exact ? `<div class="quote-box">“${esc(a.exact)}”${a.quote_found === false ? ` <span class="badge badge-warn" title="This passage was not found word for word in the archived text of this ${esc(part)}">not found in the text</span>` : ""}</div>` : ""}
        <div class="note-text" data-note-text>${esc(a.note)}</div>
        ${a.links.length ? `<div>Concerns ${a.links.map((h) => `<span class="badge badge-muted" data-hyp-card="${esc(h)}" style="cursor:pointer;">${esc(h)}</span>`).join(" ")}</div>` : ""}
        ${canWrite ? `<div class="form-actions"><button type="button" class="btn btn-ghost" data-note-delete>Remove</button><button type="button" class="btn btn-secondary" data-note-edit>Change the text</button></div>` : ""}`;
      panel.classList.remove("hidden");
      panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
      panel.querySelector("[data-note-panel-close]").addEventListener("click", () => {
        panel.classList.add("hidden");
        mb.querySelectorAll(".note-box.is-active").forEach((b) => b.classList.remove("is-active"));
      });
      const del = panel.querySelector("[data-note-delete]");
      if (del) del.addEventListener("click", async () => {
        if (!window.confirm(`Remove note ${a.id}? Its file is deleted; Git keeps the old version.`)) return;
        await runBusy(del, "Removing…", async () => {
          try {
            const res = await apiPost("/api/annotations/delete", { space_id: state.activeSpaceId || "default", id: a.id, researcher: $("activeUserInput").value.trim() || "researcher" });
            state.workspace = res.workspace;
            renderAll();
            showToast(`Removed ${a.id}.`, "success");
            reopenReader();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
      const edit = panel.querySelector("[data-note-edit]");
      if (edit) edit.addEventListener("click", () => {
        const holder = panel.querySelector("[data-note-text]");
        holder.innerHTML = `<form class="form-stack" data-note-edit-form><label class="field"><span>Note</span><textarea rows="3" maxlength="5000" required>${esc(a.note)}</textarea></label><div class="form-actions"><button type="button" class="btn btn-ghost" data-edit-cancel>Cancel</button><button type="submit" class="btn btn-primary">Save the change</button></div></form>`;
        edit.closest(".form-actions").classList.add("hidden");
        const f = holder.querySelector("form");
        f.querySelector("textarea").focus();
        f.querySelector("[data-edit-cancel]").addEventListener("click", () => showNote(a.id));
        f.addEventListener("submit", async (ev) => {
          ev.preventDefault();
          await runBusy(f.querySelector("button[type=submit]"), "Saving…", async () => {
            try {
              const res = await apiPost("/api/annotations/update", { space_id: state.activeSpaceId || "default", id: a.id, note: f.querySelector("textarea").value, researcher: $("activeUserInput").value.trim() || "researcher" });
              state.workspace = res.workspace;
              renderAll();
              showToast(`Changed ${a.id}.`, "success");
              reopenReader();
            } catch (err) {
              showToast(err.message, "error");
            }
          });
        });
      });
    };
    mb.querySelectorAll("[data-note-open]").forEach((b) => b.addEventListener("click", () => showNote(b.dataset.noteOpen)));
    if (opts.openNote) showNote(opts.openNote);

    if (hasPdf && (readerMode === "split" || readerMode === "pdf")) {
      const stageHost = mb.querySelector("[data-pdf-stage]");
      if (stageHost) {
        const refsByPara = new Map();
        refsHere.filter(({ h, r }) => r.page === curPgObj.page && r.paragraph && (focusHyp === "ALL" || h.id === focusHyp))
          .forEach((x) => refsByPara.set(x.r.paragraph - 1, [...(refsByPara.get(x.r.paragraph - 1) || []), x]));
        renderPdfJsStage(stageHost, paper, curPgObj.page, pdfScale, pageClaims, (selQuote) => showSelectionChoice(selQuote), {
          paragraphs,
          refsByPara,
          pageRefs: refsHere.filter(({ h, r }) => r.page === curPgObj.page && !r.paragraph && (focusHyp === "ALL" || h.id === focusHyp)),
          canWrite,
          part,
          flash: opts.flashRef || null,
        });
      }
      mb.querySelectorAll("[data-pdf-zoom]").forEach((zb) => {
        zb.addEventListener("click", () => {
          const nextScale = zb.dataset.pdfZoom === "in" ? Math.min(2.2, pdfScale + 0.2) : Math.max(0.7, pdfScale - 0.2);
          openDocumentReaderModal(paper.id, curPgObj.page, highlightQuote, { ...opts, mode: readerMode, scale: nextScale, focusHypothesis: focusHyp });
        });
      });
    }

    mb.querySelectorAll("[data-reader-attach-pdf]").forEach((btn) => {
      btn.addEventListener("click", () => startAttachPdf(btn.dataset.readerAttachPdf, true));
    });

    mb.querySelectorAll("[data-rmode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        openDocumentReaderModal(paper.id, curPgObj.page, highlightQuote, { ...opts, mode: btn.dataset.rmode, scale: pdfScale, focusHypothesis: focusHyp });
      });
    });

    const hypFilterSel = mb.querySelector("[data-reader-hyp-filter]");
    if (hypFilterSel) {
      hypFilterSel.addEventListener("change", () => {
        openDocumentReaderModal(paper.id, curPgObj.page, "", { ...opts, mode: readerMode, scale: pdfScale, focusHypothesis: hypFilterSel.value });
      });
    }

    mb.querySelectorAll("[data-jump-ref-pg]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pg = Number(btn.dataset.jumpRefPg || 1);
        const para = btn.dataset.jumpRefPara ? Number(btn.dataset.jumpRefPara) : null;
        openDocumentReaderModal(paper.id, pg, "", { ...opts, mode: readerMode, scale: pdfScale, focusHypothesis: focusHyp, flashRef: { page: pg, paragraph: para } });
      });
    });
    mb.querySelectorAll("[data-jump-hyp]").forEach((btn) => {
      btn.addEventListener("click", () => {
        openDocumentReaderModal(paper.id, Number(btn.dataset.jumpPg || 1), btn.dataset.jumpQ || "", {
          ...opts,
          mode: readerMode,
          scale: pdfScale,
          focusHypothesis: btn.dataset.jumpHyp,
        });
      });
    });

    mb.querySelectorAll("[data-doc-pg]").forEach((btn) => {
      btn.addEventListener("click", () => openDocumentReaderModal(paper.id, Number(btn.dataset.docPg || 1), "", { ...opts, mode: readerMode, scale: pdfScale, focusHypothesis: focusHyp }));
    });
    const pageInput = mb.querySelector(".doc-page-input");
    if (pageInput) {
      const go = () => {
        const want = Number(pageInput.value);
        if (!Number.isFinite(want)) return;
        // Pages without text are not in the list: go to the nearest page that has text.
        const target = pages.reduce((best, pg) => (Math.abs(pg.page - want) < Math.abs(best - want) ? pg.page : best), pages[0].page);
        if (target !== curPgObj.page) openDocumentReaderModal(paper.id, target, "", { ...opts, mode: readerMode, scale: pdfScale, focusHypothesis: focusHyp });
        else pageInput.value = String(target);
      };
      pageInput.addEventListener("change", go);
      pageInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } });
    }
    mb.querySelectorAll("[data-doc-jump-claim]").forEach((btn) => {
      btn.addEventListener("click", () => openClaimProofModal(btn.dataset.docJumpClaim));
    });
    mb.querySelectorAll("[data-open-hyp-editor]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const hid = btn.dataset.openHypEditor;
        closeModal();
        switchView("ach");
        activateAchSubTab("ach-hypotheses");
        openHypEditor(hid);
        await runConsequenceSimulation(hid, null);
      });
    });
    // One menu per paragraph; opening one closes the others, choosing an item closes it.
    const paraMenus = mb.querySelectorAll("details.para-menu");
    // The paragraph list scrolls inside the dialog, which would cut off a menu near its edges, so
    // the menu is placed relative to the window (below its button, or above if there is no room)
    // and closes as soon as anything scrolls.
    const placeParaMenu = (d) => {
      const pop = d.querySelector(".row-menu-popover");
      const r = d.querySelector("summary").getBoundingClientRect();
      pop.classList.add("is-floating");
      const w = pop.offsetWidth, h = pop.offsetHeight;
      const roomBelow = r.bottom + 4 + h <= window.innerHeight - 8;
      pop.style.left = `${Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8))}px`;
      pop.style.top = `${roomBelow ? r.bottom + 4 : Math.max(8, r.top - 4 - h)}px`;
    };
    paraMenus.forEach((d) => d.addEventListener("toggle", () => {
      if (!d.open) return;
      paraMenus.forEach((o) => o !== d && (o.open = false));
      placeParaMenu(d);
      document.addEventListener("scroll", () => { d.open = false; }, { capture: true, once: true });
    }));
    mb.querySelectorAll("details.para-menu .menu-item-btn").forEach((b) => b.addEventListener("click", () => {
      const d = b.closest("details");
      if (d) d.open = false;
    }));
    function startHypothesisAt(idx) {
      const ref = { paper_id: paper.id, page: curPgObj.page, paragraph: idx === null ? null : idx + 1, note: "" };
      closeModal();
      switchView("ach");
      activateAchSubTab("ach-hypotheses");
      openHypEditor(null);
      if (paper.tlp) $("hypEditTlp").value = paper.tlp === "TLP:AMBER" ? "TLP:RED" : paper.tlp;
      renderRefRows([ref]);
      $("hypEditStatusMsg").textContent = `Based on ${paper.id} p.${curPgObj.page}${idx === null ? "" : ` ¶${idx + 1}`}. Write the statement and what would prove it wrong.`;
      $("hypEditTitle").focus();
    }
    mb.querySelectorAll("[data-new-hyp-para]").forEach((btn) => {
      btn.addEventListener("click", () => startHypothesisAt(Number(btn.dataset.newHypPara || 0)));
    });
    mb.querySelectorAll("[data-pin-para]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.pinPara || 0);
        openPinWithText(paragraphs[idx] || curPgObj.text);
      });
    });
    // One small form to make a hypothesis point at a paragraph (idx), or at the page when idx is null.
    function openRefForm(host, idx) {
      if (!host || host.querySelector(".ref-inline-form")) return;
      const own = (ws.hypotheses || []).filter((h) => !h.readonly_ref);
      if (!own.length) {
        showToast("There is no hypothesis yet. Choose 'New hypothesis from this' or 'Start a new hypothesis here' first.", "info");
        return;
      }
      const form = document.createElement("form");
      form.className = "ref-inline-form";
      form.innerHTML = `
        <span class="muted" style="font-size:12px;">${idx === null ? `${PART} ${curPgObj.page}` : `${PART} ${curPgObj.page}, paragraph ${idx + 1}`} is a basis of:</span>
        <select required aria-label="Hypothesis">${own.map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("")}</select>
        <input type="text" placeholder="why? (optional note)" aria-label="Note" />
        <label class="checkbox-inline" title="Point at the page or the whole document instead"><select aria-label="Precision">${idx === null ? "" : `<option value="paragraph">this paragraph</option>`}<option value="page">whole ${part}</option><option value="document">whole document</option></select></label>
        <button type="submit" class="btn btn-primary btn-sm">Save</button>
        <button type="button" class="btn btn-ghost btn-sm" data-ref-cancel>Cancel</button>`;
      host.appendChild(form);
      host.classList.remove("hidden");
      form.querySelector("[data-ref-cancel]").addEventListener("click", () => form.remove());
      form.querySelector("select").focus();
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const [hypSel, precSel] = form.querySelectorAll("select");
        const level = precSel.value;
        const ref = {
          paper_id: paper.id,
          page: level === "document" ? null : curPgObj.page,
          paragraph: level === "paragraph" && idx !== null ? idx + 1 : null,
          note: form.querySelector("input[type=text]").value.trim(),
        };
        await saveHypothesisRef(hypSel.value, ref, form.querySelector("button[type=submit]"), placeContext);
      });
    }
    mb.querySelectorAll("[data-ref-para]").forEach((btn) => {
      btn.addEventListener("click", () => openRefForm(btn.closest(".reader-passage-card"), Number(btn.dataset.refPara)));
    });
    mb.querySelectorAll("[data-para-copilot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.paraCopilot || 0);
        const snippet = (paragraphs[idx] || "").slice(0, 320);
        closeModal();
        openCopilotForTarget("paper", paper.id, curPgObj.page);
        $("copilotInput").value = `Analyze this paragraph from ${paper.id} p.${curPgObj.page}: "${snippet}". Which hypothesis does it support or contradict, or what new hypothesis emerges?`;
      });
    });
    const pinCancel = mb.querySelector("[data-pin-cancel]");
    if (pinCancel) {
      pinCancel.addEventListener("click", () => mb.querySelector("[data-pin-form-box]").classList.add("hidden"));
    }
    const pinForm = mb.querySelector("[data-pin-form]");
    if (pinForm) {
      pinForm.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const fd = new FormData(pinForm);
        try {
          const res = await apiPost("/api/claims/create", {
            space_id: state.activeSpaceId || "default",
            source: paper.id,
            page: curPgObj.page,
            quote: String(fd.get("quote") || ""),
            statement: String(fd.get("statement") || ""),
            hypothesis_id: String(fd.get("hypothesis_id") || ""),
            polarity: String(fd.get("polarity") || "supports"),
            new_hypothesis_title: String(fd.get("new_hypothesis_title") || ""),
            researcher: $("activeUserInput").value.trim() || "researcher",
          });
          state.workspace = res.workspace;
          renderAll();
          showToast(
            `Pinned ${res.created.id} (${res.created.verification.status})${res.created.hypothesis_created ? ` + created ${res.created.hypothesis_created}` : ""}`,
            res.created.verification.verified ? "success" : "warn"
          );
          openDocumentReaderModal(paper.id, curPgObj.page, String(fd.get("quote") || ""), { ...opts, mode: readerMode, scale: pdfScale, focusHypothesis: focusHyp });
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    const copBtn = mb.querySelector("[data-doc-copilot]");
    if (copBtn) {
      copBtn.addEventListener("click", () => {
        closeModal();
        openCopilotForTarget("paper", paper.id, curPgObj.page);
      });
    }
    const achBtn = mb.querySelector("[data-doc-ach]");
    if (achBtn) {
      achBtn.addEventListener("click", () => {
        closeModal();
        switchView("ach");
      });
    }

    const focusedCard = mb.querySelector("[data-para-focused='1']");
    if (focusedCard) focusedCard.scrollIntoView({ behavior: "smooth", block: "center" });
    if (opts.flashRef && opts.flashRef.paragraph) {
      const card = mb.querySelector(`.reader-passage-card[data-para-idx="${opts.flashRef.paragraph - 1}"]`);
      if (card) {
        card.classList.add("is-just-placed");
        card.scrollIntoView({ block: "nearest" });
        setTimeout(() => card.classList.remove("is-just-placed"), 2400);
      }
    }
  }

  function populateCopilotModels() {
    const bm = (state.workspace && state.workspace.benchmarks) || {};
    const installed = (bm.ollama_models || []).filter((m) => !(m.capabilities || []).includes("embedding") || (m.capabilities || []).includes("completion"));
    const sel = $("copilotModelSelect");
    const prev = sel.value;
    sel.innerHTML = installed.length
      ? installed.map(({name}) => `<option value="${esc(name)}">${esc(name)}</option>`).join("")
      : '<option value="">No local model found</option>';
    if (installed.some((m) => m.name === prev)) sel.value = prev;
    else if (installed.some((m) => m.name === "qwen4:35b-a3b")) sel.value = "qwen4:35b-a3b";
  }

  function openCopilotForTarget(targetType, targetId, page = 1) {
    if (state.isSnapshot) return switchView("settings");
    $("copilotDrawer").classList.remove("hidden");
    state.copilotTarget = { type: targetType, id: targetId, page };
    $("copilotContextBadge").textContent = `${targetType}: ${targetId}${targetType === "paper" ? ` (p.${page})` : ""}`;
    $("copilotModeSelect").value = "reflect";
    $("copilotFeatureDraftBox").classList.add("hidden");
    if (!$("copilotInput").value.trim()) {
      $("copilotInput").value = targetType === "paper"
        ? `Propose one testable hypothesis and one falsification check from ${targetId} page ${page}, noting whether local or Frontier is safer.`
        : targetType === "consequence"
          ? `Review the consequence graph for ${targetId}: what breaks downstream or conflicts with existing papers?`
          : `Challenge ${targetId} with strongest counter-evidence and verify model suitability.`;
    }
    renderCopilotAwareness();
    onAssistantOpened();
  }

  function renderCopilotAwareness() {
    const model = ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
    const ws = state.workspace || { papers: [], hypotheses: [], claims: [], benchmarks: {}, active_space: {} };
    const tgt = state.copilotTarget;
    if (!tgt && $("copilotContextBadge")) {
      const spName = (ws.active_space && ws.active_space.name) || "Primary Project";
      $("copilotContextBadge").textContent = `Knows: ${spName} · ${(ws.hypotheses || []).length} hypotheses · ${(ws.papers || []).length} papers · code`;
    }
    let tlp = "TLP:CLEAR";
    if (tgt && tgt.type === "paper") {
      const p = (ws.papers || []).find((x) => x.id === tgt.id);
      if (p) tlp = p.tlp;
    } else if (tgt && tgt.type === "hypothesis") {
      const h = (ws.hypotheses || []).find((x) => x.id === tgt.id);
      if (h) tlp = h.tlp;
    } else if (tgt && tgt.type === "claim") {
      const c = (ws.claims || []).find((x) => x.id === tgt.id);
      if (c) tlp = c.tlp;
    } else if (countPrivateItems(ws).total) {
      tlp = "TLP:RED";
    }
    const runs = (ws.benchmarks && ws.benchmarks.saved_local_runs) || [];
    const loc = runs.find((r) => r.model === model) || runs.find((r) => !String(r.origin || "").includes("frontier"));
    const isEdge = /7b|8b|3b|4b|edge|mini/i.test(model) && !/35b/i.test(model);
    const localText = isEdge ? "small model, est. 50–65% of test tasks" : (loc ? `passed ${loc.passed_cases} of ${loc.total_cases} test tasks` : "not benchmarked yet");
    const policy = tlp !== "TLP:CLEAR"
      ? `<span class="badge badge-muted" title="${esc(tlp)}">Includes: ${esc(TLP_PLAIN[tlp] || tlp)}</span>`
      : `<span class="badge badge-muted" title="${esc(tlp)}">Public</span>`;
    const elsewhere = otherPlace();
    const advice = elsewhere
      ? (TLP_RANK[tlp] <= TLP_RANK[elsewhere.allowed] ? `You allowed this for ${elsewhere.name}.` : `${elsewhere.name} may not read this yet. If your question needs it, nothing is sent and you can decide.`)
      : tlp !== "TLP:CLEAR"
      ? "Read by the AI on this computer. It goes nowhere else unless you allow another place."
      : isEdge
        ? "Good for fast tagging/screening; escalate deep hypothesis falsification to qwen4:35b-a3b or Frontier."
        : "Good for verbatim triage & reflection; escalate multi-paper formal schema extraction to Frontier.";
    $("copilotAwarenessBox").innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
        ${elsewhere ? `<strong>${esc(elsewhere.model)} <span class="muted" style="font-weight:400;">· ${esc(elsewhere.name)}</span></strong>` : `<strong title="Result of the AI Model Guide benchmark on this machine">${esc(model)} <span class="muted" style="font-weight:400;">· ${esc(localText)}</span></strong>`}
        ${policy}
      </div>
      <div class="muted">${esc(advice)}</div>
    `;
  }

  /* ---------------- Background jobs ---------------- */
  function bindJobsAndSettings() {
    document.querySelectorAll("[data-job-kind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const params = {};
        if (btn.dataset.jobMode) {
          params.mode = btn.dataset.jobMode;
          params.model = ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
        }
        startJob(btn.dataset.jobKind, params);
      });
    });
    $("deepSearchForm").addEventListener("submit", (e) => {
      e.preventDefault();
      const q = $("deepSearchInput").value.trim();
      if (q) startJob("deep_search", { query: q });
    });
    $("jobsPill").addEventListener("click", () => switchView("settings"));
    $("sysCheckBtn").addEventListener("click", (e) => runBusy(e.currentTarget, "Checking…", () => runSystemCheck(false)));
    $("sysHelloBtn").addEventListener("click", (e) => runBusy(e.currentTarget, "Asking the model…", () => runSystemCheck(true)));
    $("localAiKeyForm").addEventListener("submit", (e) => {
      e.preventDefault();
      updateLocalAiKey($("testLocalAiKeyBtn"), false);
    });
    $("removeLocalAiKeyBtn").addEventListener("click", (e) => updateLocalAiKey(e.currentTarget, true));
    $("homeRunLocalCopy").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("homeRunLocalCommands").textContent);
        showToast("Commands copied. Paste them into a terminal.", "success");
      } catch (_) {
        showToast("Select the text and copy it manually.", "info");
      }
    });
    $("copyMcpConfigBtn").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("mcpConfigSnippet").textContent);
        showToast("MCP configuration copied.", "success");
      } catch (_) {
        showToast("Select the text and copy it manually.", "info");
      }
    });
    $("copilotHandoffBtn").addEventListener("click", openFrontierHandoff);
    if (!state.isSnapshot) refreshJobs();
  }

  async function startJob(kind, params = {}) {
    if (state.isSnapshot) {
      showToast("Background jobs need the local app (claimthinking serve).", "info");
      return;
    }
    try {
      const res = await apiPost("/api/jobs", { kind, space_id: state.activeSpaceId || "default", params });
      showToast(`Started: ${res.job.title}. Progress is shown below and in the top bar.`, "success");
      refreshJobs();
    } catch (err) {
      showAiError(err);
    }
  }

  async function refreshJobs() {
    if (state.isSnapshot) return;
    let jobs = [];
    try {
      jobs = (await apiGet(`/api/jobs?space=${encodeURIComponent(state.activeSpaceId || "default")}`)).jobs || [];
    } catch (_) {
      return;
    }
    const prevRunning = new Set((state.jobs || []).filter((j) => j.status === "running" || j.status === "queued").map((j) => j.id));
    state.jobs = jobs;
    renderJobs();
    const running = jobs.filter((j) => j.status === "running" || j.status === "queued");
    const justFinished = jobs.filter((j) => prevRunning.has(j.id) && !(j.status === "running" || j.status === "queued"));
    for (const j of justFinished) {
      showToast(`${j.title}: ${j.status === "done" ? "finished" : j.status}.`, j.status === "done" ? "success" : "warn");
      if (j.kind === "deep_search" && j.status === "done") showDeepSearchResult(j.id);
    }
    if (justFinished.some((j) => j.kind !== "deep_search")) {
      try {
        state.workspace = await apiGet(`/api/workspace?space=${encodeURIComponent(state.activeSpaceId || "default")}`);
        renderAll();
      } catch (_) {}
    }
    clearTimeout(state.jobsTimer);
    if (running.length) state.jobsTimer = setTimeout(refreshJobs, 1000);
  }

  function renderJobs() {
    const jobs = state.jobs || [];
    const running = jobs.filter((j) => j.status === "running" || j.status === "queued");
    const pill = $("jobsPill");
    if (running.length) {
      const pct = running[0].total ? Math.round((running[0].done / running[0].total) * 100) : 0;
      $("jobsPillText").textContent = `${running.length} job${running.length === 1 ? "" : "s"} running · ${pct}%`;
      pill.classList.remove("hidden");
    } else {
      pill.classList.add("hidden");
    }
    const html = jobs.length
      ? jobs.slice(0, 8).map((j) => {
          const pct = j.total ? Math.round((j.done / j.total) * 100) : (j.status === "done" ? 100 : 0);
          const active = j.status === "running" || j.status === "queued";
          const badge = { done: "badge-success", failed: "badge-danger", cancelled: "badge-muted", interrupted: "badge-warn" }[j.status] || "badge-info";
          return `<div class="job-row">
            <div class="job-row-head">
              <strong>${esc(j.title)}</strong>
              <span class="badge ${badge}">${esc(j.status)}</span>
            </div>
            <div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><div class="progress-fill" style="width:${Math.max(2, pct)}%;"></div></div>
            <div class="job-row-meta muted">
              <span>${j.total ? `${j.done} / ${j.total}` : ""} ${esc(j.error || j.message || "")}</span>
              ${active ? `<button type="button" class="btn btn-ghost btn-sm" data-cancel-job="${esc(j.id)}">Cancel</button>` : ""}
              ${j.kind === "deep_search" && j.status === "done" ? `<button type="button" class="btn btn-ghost btn-sm" data-show-job="${esc(j.id)}">Show results</button>` : ""}
            </div>
          </div>`;
        }).join("")
      : `<p class="muted" style="font-size:13px;">No background jobs yet.</p>`;
    ["jobsListCollect", "jobsListSettings"].forEach((id) => {
      const box = $(id);
      if (!box) return;
      box.innerHTML = html;
      box.querySelectorAll("[data-cancel-job]").forEach((b) => b.addEventListener("click", async () => {
        try { await apiPost(`/api/jobs/${encodeURIComponent(b.dataset.cancelJob)}/cancel`, {}); } catch (_) {}
        refreshJobs();
      }));
      box.querySelectorAll("[data-show-job]").forEach((b) => b.addEventListener("click", () => showDeepSearchResult(b.dataset.showJob)));
    });
    const ds = (state.workspace && state.workspace.digest_status) || null;
    if (ds && $("digestStatusPill")) {
      $("digestStatusPill").textContent = ds.digests
        ? `${ds.digests} of ${ds.papers} documents summarized${ds.stale ? ` · ${ds.stale} outdated` : ""}`
        : "No summaries yet";
    }
  }

  async function showDeepSearchResult(jobId) {
    let job;
    try { job = (await apiGet(`/api/jobs/${encodeURIComponent(jobId)}`)).job; } catch (err) { showToast(err.message, "error"); return; }
    const r = job.result || {};
    const direct = (r.direct_hits || []).map((h) => `<div class="toulmin-card"><div class="toulmin-role">${esc(h.doc_id)} · p.${esc(h.page)}</div>${esc(h.excerpt)}</div>`).join("");
    const drill = (r.drilldown || []).map((d) => d.passages.map((q) => `<div class="toulmin-card"><div class="toulmin-role">${esc(d.paper_id)} · p.${esc(q.page)} <span class="badge badge-info">found via summary</span></div>“${esc(q.quote)}”<div class="muted" style="font-size:12px;">More on pp. ${d.pages[0]}–${d.pages[1]} · <button type="button" class="btn btn-ghost btn-sm" data-open-doc="${esc(d.paper_id)}" data-doc-page="${q.page}">Open page</button></div></div>`).join("")).join("");
    openModal(`Deep search: ${r.query || ""}`, `
      <p class="muted">${esc(r.message || "")} · Searched ${r.papers ?? "?"} documents, ${r.digests_available ?? 0} with summaries.</p>
      ${direct ? `<div class="section-label">Direct matches</div>${direct}` : ""}
      ${drill ? `<div class="section-label">Found by following document summaries</div>${drill}` : ""}
      ${!direct && !drill ? `<p><strong>Nothing found above the evidence threshold.</strong></p>` : ""}`);
    $("modalBody").querySelectorAll("[data-open-doc]").forEach((b) => b.addEventListener("click", () => openDocumentReaderModal(b.dataset.openDoc, Number(b.dataset.docPage || 1), "")));
  }

  /* ---------------- Where does my data go? (CT-B54, CT-B84, CT-B22) ----------------
     The server computes the answer with the code that sends (processing_place.py). apiPost() repeats
     what was shown (state.dataPath.shown); if a question would go elsewhere, nothing is sent. */
  const DATA_PATH_ICON = { here: "shield_check", leaves: "leaves", exposed: "alert", unchecked: "question" };
  const DATA_PATH_BADGE = {
    here: ["badge-success", "On this computer"], leaves: ["badge-warn", "Leaves this computer"],
    exposed: ["badge-danger", "Lies open"], unchecked: ["badge-muted", "Not checked"],
  };
  const DATA_PATH_CHECKS = { storage: "Your files", access: "Who can open the app", ai: "Where AI computes", programs: "Connected programs" };
  const PLACE_KINDS = {
    own_server: "A server of mine or my institute", cloud: "A cloud service", this_computer: "Another AI program on this computer",
  };
  const PLACE_ANSWERS = { unknown: "I don't know", no: "No", yes: "Yes" };
  let _dataPathSeq = 0;

  // The place outside Ollama that this project uses, or null.
  const otherPlace = () => { const p = state.dataPath && state.dataPath.place; return p && !p.built_in ? p : null; };
  const placeUser = () => $("activeUserInput").value.trim() || "researcher";

  // Stands next to every button that asks an AI.
  function aiDestination() {
    const ai = state.dataPath && (state.dataPath.checks || []).find((c) => c.check === "ai");
    if (!ai) return "";
    return ai.state === "here" ? (ai.fact.startsWith("No AI") ? ai.fact : "AI runs on this computer.") : `${ai.bar}.`;
  }

  async function refreshDataPath() {
    if (state.isSnapshot) {
      const demo = state.workspace && state.workspace.is_public_demo;
      state.dataPath = { state: "here", text: demo ? "Demo: nothing of yours is processed" : "Read-only copy: nothing is sent", checks: [], more: 0, place: null };
      renderDataPath();
      return;
    }
    const seq = ++_dataPathSeq; // only the newest answer counts
    let found;
    try {
      found = await apiGet(`/api/privacy/path?space=${encodeURIComponent(state.activeSpaceId || "default")}&model=${encodeURIComponent($("copilotModelSelect").value)}`);
    } catch (_) {
      found = { state: "unchecked", text: "Not checked: the app does not answer", checks: [], more: 0, shown: "", place: state.dataPath && state.dataPath.place };
    }
    if (seq !== _dataPathSeq) return;
    state.dataPath = found;
    renderDataPath();
  }

  function renderDataPath() {
    const d = state.dataPath, bar = $("dataPathBar"), elsewhere = otherPlace();
    bar.dataset.state = d.state;
    $("dataPathIcon").innerHTML = uiIconSvg(DATA_PATH_ICON[d.state] || "question", "", 15);
    $("dataPathText").textContent = d.text + (d.more ? ` · ${d.more} more to look at` : "");
    document.querySelectorAll("[data-ai-destination]").forEach((el) => { el.textContent = aiDestination(); });
    // The model of another place is fixed in Settings; the state of Ollama does not matter then.
    $("copilotModelSelect").classList.toggle("hidden", Boolean(elsewhere));
    $("copilotOllamaBar").classList.toggle("hidden", Boolean(elsewhere));
    if (!state.isSnapshot && state.ollamaStatus) syncAskAiFab(localAiState(state.ollamaStatus), $("copilotModelSelect").value);
    if (!state.isSnapshot && !$("copilotDrawer").classList.contains("hidden")) renderCopilotAwareness();
  }

  // For every request to an AI: says what happened and, where the researcher can allow it, offers the decision.
  function showAiError(err) {
    if (err.code === "place_changed") refreshDataPath();
    const place = otherPlace();
    showToast(err.message, "error", err.code === "decision_needed" && place
      ? { label: "Decide…", busy: "Opening…", onClick: async () => openAiDecision(place, place.allowed, err.level) } : null);
  }

  async function openDataPath() {
    const ws = state.workspace || {}, priv = countPrivateItems(ws), unlabelled = ws.unlabelled || [];
    if (state.isSnapshot) {
      openModal("Where does my data go?", `<p>${esc(state.dataPath.text)}. This page is a finished file: it holds no documents of yours and asks no AI service.</p>
        <p class="muted">In the app on your own computer this line shows where your files lie, who can open the app and where AI computes.</p>`);
      return;
    }
    await refreshDataPath();
    let decisions = [];
    try { decisions = (await apiGet(`/api/places?space=${encodeURIComponent(state.activeSpaceId || "default")}`)).decisions; } catch (_) { /* the checks still help */ }
    const d = state.dataPath;
    openModal("Where does my data go?", `
      <div class="jobs-list">${d.checks.map((c) => `<div class="job-row">
        <div class="job-row-head"><strong>${esc(DATA_PATH_CHECKS[c.check] || c.check)}</strong><span class="badge ${DATA_PATH_BADGE[c.state][0]}">${esc(DATA_PATH_BADGE[c.state][1])}</span></div>
        <div class="job-row-meta muted"><span class="data-path-fact">${esc(c.fact)}</span></div>
      </div>`).join("") || `<p class="muted">${esc(d.text)}.</p>`}</div>
      <div class="section-label">Your decisions</div>
      ${decisionsHtml(decisions)}
      <div class="section-label">Private items</div>
      <p class="muted" style="margin:0;">${priv.total ? `${priv.total} in this project: ${esc(priv.breakdown)}.` : "None in this project."}${unlabelled.length ? ` ${unlabelled.length} item${unlabelled.length === 1 ? " has" : "s have"} no privacy level and count${unlabelled.length === 1 ? "s" : ""} as private.` : ""}</p>
      <div class="form-actions">
        ${priv.total ? `<button type="button" class="btn btn-ghost btn-sm" data-path-private>Show private items on the map</button>` : ""}
        ${unlabelled.length ? `<button type="button" class="btn btn-secondary btn-sm" data-path-label>Set the missing levels…</button>` : ""}
        <button type="button" class="btn btn-secondary btn-sm" data-path-settings>Choose where AI computes</button>
      </div>`);
    const body = $("modalBody"), on = (sel, fn) => { const b = body.querySelector(sel); if (b) b.addEventListener("click", fn); };
    bindDecisions(body, decisions, openDataPath);
    on("[data-path-label]", openLabelMissing);
    on("[data-path-settings]", () => { closeModal(); switchView("settings"); $("aiPlaceSelect").closest(".card").scrollIntoView({ block: "center" }); });
    on("[data-path-private]", () => {
      closeModal();
      state.tlpFilter = "TLP:RED";
      if ($("tlpFilterSelect")) $("tlpFilterSelect").value = "TLP:RED";
      switchView("constellation");
      renderConstellationGraph();
    });
  }

  const spaceName = (id) => ((((state.workspace || {}).spaces) || []).find((s) => s.id === id) || {}).name || id;

  function decisionsHtml(decisions) {
    if (!decisions.length) return `<p class="muted" style="margin:0;">None. AI outside this computer gets public items only.</p>`;
    return `<div class="jobs-list">${decisions.map((x, n) => `<div class="job-row">
      <div class="job-row-head"><strong>${esc(x.place)}</strong><span class="badge ${x.in_force ? "badge-warn" : "badge-muted"}">${esc(x.in_force ? MCP_LEVELS[x.level] || x.level : "Ended: the place has changed")}</span></div>
      <div class="job-row-meta muted"><span>Project ${esc(spaceName(x.space_id))} · allowed by ${esc(x.allowed_by)}, ${esc(fmtDate(x.allowed_at))}</span>
        <button type="button" class="btn btn-ghost btn-sm" data-decision-withdraw="${n}">${x.in_force ? "Withdraw" : "Remove"}</button></div>
    </div>`).join("")}</div>`;
  }

  function bindDecisions(root, decisions, after) {
    root.querySelectorAll("[data-decision-withdraw]").forEach((b) => b.addEventListener("click", () => runBusy(b, "Withdrawing…", async () => {
      const x = decisions[Number(b.dataset.decisionWithdraw)];
      try {
        await apiPost("/api/places/decide", { space_id: x.space_id, place_id: x.place_id, level: "TLP:CLEAR", researcher: placeUser() });
        showToast(`${x.place} gets public items only. What was already sent cannot be taken back.`, "success");
        await refreshDataPath();
        after();
      } catch (err) { showToast(err.message, "error"); }
    })));
  }

  // Everything the researcher must know stands above the choice (AGENTS.md §2.4).
  function openAiDecision(place, current = "TLP:CLEAR", needed = "") {
    const answer = (v) => ({ yes: "Yes", no: "No" })[v] || "Unknown";
    openModal(`What may go to ${place.name}?`, `
      <form class="form-stack" id="aiDecisionForm">
        <dl class="fact-list">
          <dt>Kind</dt><dd>${esc(PLACE_KINDS[place.kind] || place.kind)}</dd>
          ${place.kind === "this_computer" ? "" : `<dt>Run by</dt><dd>${esc(place.operator)}, ${esc(place.country)}</dd>`}
          <dt>Address</dt><dd class="data-path-fact">${esc(place.address)}</dd>
          <dt>Model</dt><dd>${esc(place.model)}</dd>
          <dt>Keeps your text</dt><dd>${answer(place.stores)}</dd>
          <dt>Trains models on it</dt><dd>${answer(place.trains)}</dd>
        </dl>
        ${needed ? `<p style="margin:0;">Your question needs: <strong>${esc(MCP_LEVELS[needed])}</strong>.</p>` : ""}
        <label class="field"><span>AI there may read</span>
          <select id="aiDecisionLevel">${Object.entries(MCP_LEVELS).map(([k, v]) => `<option value="${k}" ${k === current ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
        </label>
        <p class="muted" style="margin:0;">Applies to the project ${esc(spaceName(state.activeSpaceId || "default"))} only, until you withdraw it. It ends if this place changes. What was sent cannot be taken back. Your decision is recorded with your name and the date.</p>
        <p id="aiDecisionError" class="form-error" role="alert"></p>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
          <button type="submit" class="btn btn-primary" id="aiDecisionSave">Save decision</button>
        </div>
      </form>`, false, "form");
    const form = document.getElementById("aiDecisionForm");
    form.querySelector("[data-close-modal]").addEventListener("click", closeModal);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      runBusy(form.querySelector("#aiDecisionSave"), "Saving…", async () => {
        try {
          const chosen = form.querySelector("#aiDecisionLevel").value;
          renderAiPlaces(await apiPost("/api/places/decide", {
            space_id: state.activeSpaceId || "default", place_id: place.id, fingerprint: place.fingerprint, level: chosen, researcher: placeUser(),
          }));
          closeModal();
          showToast(`Saved. ${place.name} may read: ${MCP_LEVELS[chosen].toLowerCase()}.`, "success");
          refreshDataPath();
        } catch (err) { form.querySelector("#aiDecisionError").textContent = err.message; }
      });
    });
  }

  async function refreshAiPlaces() {
    try {
      renderAiPlaces(await apiGet(`/api/places?space=${encodeURIComponent(state.activeSpaceId || "default")}`));
    } catch (err) {
      $("aiPlacesList").innerHTML = `<p class="muted">Could not be checked: ${esc(err.message)}</p>`;
    }
  }

  function renderAiPlaces(data) {
    const space = state.activeSpaceId || "default", box = $("aiPlacesList");
    const own = data.places.filter((p) => !p.built_in);
    $("aiPlaceSelect").innerHTML = data.places.map((p) => `<option value="${esc(p.id)}" ${p.id === data.chosen ? "selected" : ""}>${esc(p.built_in ? `${p.name} (Ollama)` : p.label)}</option>`).join("");
    box.innerHTML = own.map((p, n) => {
      const d = data.decisions.find((x) => x.space_id === space && x.place_id === p.id && x.in_force);
      return `<div class="job-row">
        <div class="job-row-head"><strong>${esc(p.name)}</strong><span class="badge ${d ? "badge-warn" : "badge-muted"}">${esc(d ? MCP_LEVELS[d.level] || d.level : MCP_LEVELS["TLP:CLEAR"])}</span></div>
        <div class="job-row-meta muted"><span class="data-path-fact" data-place-status="${n}">${esc([p.operator, p.country, p.model].filter(Boolean).join(" · "))}${p.has_key ? "" : " · no access key"}</span>
          <span class="toolbar-group">
            <button type="button" class="btn btn-ghost btn-sm" data-place-test="${n}" title="Asks the service for its list of models. No text of yours is sent.">Test</button>
            <button type="button" class="btn btn-ghost btn-sm" data-place-edit="${n}">Edit…</button>
            <button type="button" class="btn btn-ghost btn-sm" data-place-decide="${n}">Decide what it may read…</button>
          </span></div>
      </div>`;
    }).join("");
    const bind = (name, fn) => box.querySelectorAll(`[data-place-${name}]`).forEach((b) => b.addEventListener("click", () => fn(own[Number(b.getAttribute(`data-place-${name}`))], b)));
    bind("edit", (p) => openAiPlaceForm(p));
    bind("decide", (p) => openAiDecision(p, (data.decisions.find((x) => x.space_id === space && x.place_id === p.id && x.in_force) || {}).level || "TLP:CLEAR"));
    bind("test", (p, b) => runBusy(b, "Asking…", async () => {
      const line = b.closest(".job-row").querySelector("[data-place-status]");
      try {
        const { models } = await apiPost("/api/places/models", { space_id: space, place_id: p.id });
        line.textContent = models.includes(p.model) ? `Works. The model ${p.model} is available.`
          : `The service answers, but does not list ${p.model}. It offers: ${models.slice(0, 12).join(", ") || "no model"}.`;
      } catch (err) { line.textContent = err.message; }
    }));
  }

  async function chooseAiPlace(select) {
    try {
      renderAiPlaces(await apiPost("/api/places/choose", { space_id: state.activeSpaceId || "default", place_id: select.value, researcher: placeUser() }));
    } catch (err) {
      showToast(err.message, "error");
      refreshAiPlaces(); // shows the choice that still counts
    }
    refreshDataPath();
  }

  function openAiPlaceForm(place) {
    const p = place || { kind: "own_server", stores: "unknown", trains: "unknown" };
    const options = (all, now) => Object.entries(all).map(([k, v]) => `<option value="${k}" ${k === now ? "selected" : ""}>${esc(v)}</option>`).join("");
    const text = (id, label, value, example, extra = "") => `<label class="field"><span>${label}</span><input type="text" id="${id}" value="${esc(value || "")}" placeholder="e.g., ${esc(example)}" ${extra} /></label>`;
    openModal(place ? `Edit ${place.name}` : "Add a server or service", `
      <form class="form-stack" id="aiPlaceForm" autocomplete="off">
        <label class="field"><span>Where does it compute?</span><select id="aiPlaceKind">${options(PLACE_KINDS, p.kind)}</select></label>
        ${text("aiPlaceName", "Name", p.name, "Institute AI", 'maxlength="80" required')}
        ${text("aiPlaceOperator", "Who runs it?", p.operator, "University of Example", 'maxlength="80"')}
        ${text("aiPlaceCountry", "In which country?", p.country, "Germany", 'maxlength="80"')}
        ${text("aiPlaceAddress", "Address", p.address, "https://ai.example.org/v1", 'required spellcheck="false"')}
        ${text("aiPlaceModel", "Model", p.model, "the name the service uses", 'maxlength="160" required spellcheck="false"')}
        <label class="field"><span>Access key <span class="muted">(optional)</span></span>
          <input type="password" id="aiPlaceKey" maxlength="4096" autocomplete="new-password" placeholder="${p.has_key ? "Saved. Leave empty to keep it" : ""}" /></label>
        <label class="field"><span>Does it keep your text?</span><select id="aiPlaceStores">${options(PLACE_ANSWERS, p.stores)}</select></label>
        <label class="field"><span>Does it train models on your text?</span><select id="aiPlaceTrains">${options(PLACE_ANSWERS, p.trains)}</select></label>
        ${place ? `<p class="muted" style="margin:0;">If you change who runs it, where, or the model, your decisions for this place end.</p>` : ""}
        <p id="aiPlaceError" class="form-error" role="alert"></p>
        <div class="form-actions">
          ${place ? `<button type="button" class="btn btn-ghost" id="aiPlaceDelete">Delete</button>` : ""}
          <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
          <button type="submit" class="btn btn-primary" id="aiPlaceSave">Save</button>
        </div>
      </form>`, false, "form");
    const form = document.getElementById("aiPlaceForm"), field = (id) => form.querySelector(`#aiPlace${id}`);
    const sync = () => ["Operator", "Country"].forEach((id) => {
      const here = field("Kind").value === "this_computer";
      field(id).closest(".field").classList.toggle("hidden", here);
      field(id).required = !here;
    });
    field("Kind").addEventListener("change", sync);
    sync();
    form.querySelector("[data-close-modal]").addEventListener("click", closeModal);
    const send = (button, working, path, body) => runBusy(button, working, async () => {
      try {
        renderAiPlaces(await apiPost(path, { space_id: state.activeSpaceId || "default", researcher: placeUser(), ...body }));
        closeModal();
        refreshDataPath();
      } catch (err) { field("Error").textContent = err.message; }
    });
    if (place) field("Delete").addEventListener("click", (e) => send(e.currentTarget, "Deleting…", "/api/places/delete", { place_id: place.id }));
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const here = field("Kind").value === "this_computer";
      send(field("Save"), "Saving…", "/api/places/save", { place: {
        id: place ? place.id : "", kind: field("Kind").value, name: field("Name").value,
        operator: here ? "" : field("Operator").value, country: here ? "" : field("Country").value,
        address: field("Address").value, model: field("Model").value, key: field("Key").value,
        stores: field("Stores").value, trains: field("Trains").value, context_tokens: p.context_tokens,
      } });
    });
  }

  // CT-B102: items without a privacy level count as private until the researcher sets one.
  function openLabelMissing() {
    const items = (state.workspace && state.workspace.unlabelled) || [];
    openModal("Set the missing privacy levels", `
      <form class="form-stack" id="labelMissingForm">
        <p class="muted" style="margin:0;">${items.length} item${items.length === 1 ? "" : "s"} without a level: ${esc(items.slice(0, 8).map((i) => i.id).join(", "))}${items.length > 8 ? ", …" : ""}. Levels that are already set stay as they are.</p>
        <label class="field"><span>Who may read ${items.length === 1 ? "it" : "them"}?</span>
          <select id="labelMissingLevel">${["TLP:RED", "TLP:AMBER", "TLP:GREEN", "TLP:CLEAR"].map((k) => `<option value="${k}">${esc(TLP_PLAIN[k])}: ${esc(LEVEL_MEANS[k])}</option>`).join("")}</select>
        </label>
        <p id="labelMissingError" class="form-error" role="alert"></p>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
          <button type="submit" class="btn btn-primary" id="labelMissingSave">Set level</button>
        </div>
      </form>`, false, "form");
    const form = document.getElementById("labelMissingForm");
    form.querySelector("[data-close-modal]").addEventListener("click", closeModal);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      runBusy(form.querySelector("#labelMissingSave"), "Saving…", async () => {
        try {
          const res = await apiPost("/api/privacy/label-missing", { space_id: state.activeSpaceId || "default", level: form.querySelector("#labelMissingLevel").value, researcher: placeUser() });
          state.workspace = res.workspace;
          closeModal();
          renderAll();
          showToast(`Level set for ${res.labelled} item${res.labelled === 1 ? "" : "s"}.`, "success");
        } catch (err) { form.querySelector("#labelMissingError").textContent = err.message; }
      });
    });
  }
  const LEVEL_MEANS = { "TLP:RED": "only you", "TLP:AMBER": "people in your lab", "TLP:GREEN": "people you work with", "TLP:CLEAR": "everyone, also AI services" };

  /* ---------------- Settings ---------------- */
  function renderHelpView() {
    const entries = Object.entries(GLOSSARY).sort((x, y) => x[1][0].localeCompare(y[1][0]));
    $("glossaryList").innerHTML = entries.map(([k, g]) => `<details class="disclosure" id="term-${esc(k)}"><summary><span>${esc(g[0])}</span></summary><p style="margin:6px 0 2px;"><strong>${esc(g[1])}</strong></p><p class="muted" style="margin:0;">${esc(g[2])}</p></details>`).join("");
  }

  // What a program connected over MCP may read (CT-B101). The level is decided per program.
  const MCP_LEVELS = {
    "TLP:CLEAR": "Public items only",
    "TLP:GREEN": "Public items and items for collaborators",
    "TLP:AMBER": "Also items for my lab",
    "TLP:RED": "Everything, also private items",
  };

  async function refreshMcpAccess() {
    const box = $("mcpAccessList");
    try {
      renderMcpAccess((await apiGet("/api/mcp/access")).programs);
    } catch (err) {
      box.innerHTML = `<p class="muted">Could not be checked: ${esc(err.message)}</p>`;
    }
  }

  function renderMcpAccess(programs) {
    const box = $("mcpAccessList");
    box.innerHTML = programs.length
      ? programs.map((p, n) => {
          const more = p.level !== "TLP:CLEAR";
          return `<div class="job-row">
            <div class="job-row-head"><strong>${esc(p.client)}</strong><span class="badge ${more ? "badge-warn" : "badge-success"}">${esc(MCP_LEVELS[p.level] || p.level)}</span></div>
            <div class="job-row-meta muted">
              <span>${more ? `Its AI runs: ${esc(p.place)} · allowed by ${esc(p.allowed_by)}, ${esc(fmtDate(p.allowed_at))}` : `Last connected: ${esc(fmtDate(p.last_connected))}`}</span>
              <span class="toolbar-group">
                ${more ? `<button type="button" class="btn btn-ghost btn-sm" data-mcp-revoke="${n}">Withdraw</button>` : ""}
                <button type="button" class="btn btn-ghost btn-sm" data-mcp-change="${n}">Change…</button>
              </span>
            </div>
          </div>`;
        }).join("")
      : `<p class="muted">No program has connected yet. A new one gets public items only.</p>`;
    box.querySelectorAll("[data-mcp-change]").forEach((b) => b.addEventListener("click", () => openMcpAccessDialog(programs[Number(b.dataset.mcpChange)])));
    box.querySelectorAll("[data-mcp-revoke]").forEach((b) => b.addEventListener("click", () => runBusy(b, "Withdrawing…", async () => {
      const client = programs[Number(b.dataset.mcpRevoke)].client;
      try {
        renderMcpAccess(await saveMcpAccess(client, "TLP:CLEAR", ""));
        refreshDataPath();
        showToast(`${client} may read public items only. What it has already read cannot be taken back.`, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    })));
  }

  async function saveMcpAccess(client, level, place) {
    const researcher = $("activeUserInput").value.trim() || "researcher";
    return (await apiPost("/api/mcp/access", { client, level, place, researcher })).programs;
  }

  function openMcpAccessDialog(program) {
    openModal(
      `What may ${program.client} read?`,
      `<form class="form-stack" id="mcpAccessForm">
        <label class="field"><span>It may read</span>
          <select id="mcpAccessLevel">${Object.entries(MCP_LEVELS).map(([k, v]) => `<option value="${k}" ${k === program.level ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
        </label>
        <label class="field"><span>Where does its AI run?</span>
          <input type="text" id="mcpAccessPlace" maxlength="80" placeholder="e.g., on this computer, or the name of the provider" value="${esc(program.place)}" />
        </label>
        <p class="muted" style="margin:0;">If its AI runs in the cloud, everything it reads leaves this computer. Check with the provider whether your text is stored or used for training. Your decision is recorded with your name and the date.</p>
        <p id="mcpAccessError" class="form-error" role="alert"></p>
        <div class="form-actions">
          <button type="button" class="btn btn-ghost" data-close-modal>Cancel</button>
          <button type="submit" class="btn btn-primary" id="mcpAccessSave">Save decision</button>
        </div>
      </form>`,
      false,
      "form"
    );
    const form = document.getElementById("mcpAccessForm"), level = form.querySelector("#mcpAccessLevel"), place = form.querySelector("#mcpAccessPlace");
    const sync = () => {
      place.closest(".field").classList.toggle("hidden", level.value === "TLP:CLEAR");
      place.required = level.value !== "TLP:CLEAR";
    };
    level.addEventListener("change", sync);
    sync();
    form.querySelector("[data-close-modal]").addEventListener("click", closeModal);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      runBusy(form.querySelector("#mcpAccessSave"), "Saving…", async () => {
        try {
          renderMcpAccess(await saveMcpAccess(program.client, level.value, place.value.trim()));
          refreshDataPath();
          closeModal();
        } catch (err) {
          form.querySelector("#mcpAccessError").textContent = err.message;
        }
      });
    });
  }

  function renderSettingsView() {
    if (state.isSnapshot) return;
    refreshMcpAccess();
    refreshAiPlaces();
    const drawMcp = (rt) => {
      const vault = (rt && rt.vault_root) || (state.workspace && state.workspace.vault_root) || "/path/to/your/vault";
      const server = { command: (rt && rt.python) || "python3", args: ["-m", "claimthinking", "--vault", vault, "mcp"] };
      if (rt && rt.package_src) server.env = { PYTHONPATH: rt.package_src };
      $("mcpConfigSnippet").textContent = JSON.stringify({ mcpServers: { claimthinking: server } }, null, 2);
    };
    drawMcp(state.sysRuntime);
    if (!state.isSnapshot && !state.sysRuntime) {
      apiGet("/api/system/runtime").then((rt) => { state.sysRuntime = rt; drawMcp(rt); }).catch(() => {});
    }
    renderJobs();
    refreshJobs();
  }

  function bindSnapshotClientPilot(port) {
    const origin = `http://127.0.0.1:${port}`;
    const connect = $("clientPilotConnect"), status = $("clientPilotStatus");
    const answerPanel = $("clientPilotResponse"), reply = $("clientPilotReply");
    const model = $("clientPilotModel"), question = $("clientPilotQuestion");
    let popup = null, session = null, finish = null, watch = null;
    const send = (type, data = {}) => popup?.postMessage({ type, session, ...data }, origin);
    const reset = (message) => {
      finish?.();
      clearInterval(watch);
      popup = null;
      session = null;
      connect.classList.remove("hidden");
      question.classList.add("hidden");
      answerPanel.classList.add("hidden");
      model.replaceChildren();
      reply.textContent = "";
      status.textContent = message;
    };
    const waitForReply = (ms, timeoutMessage) => new Promise((resolve) => {
      const timer = setTimeout(() => reset(timeoutMessage), ms);
      finish = () => {
        clearTimeout(timer);
        finish = null;
        resolve();
      };
    });
    connect.addEventListener("click", () => runBusy(connect, "Waiting for approval…", async () => {
      session = crypto.randomUUID();
      popup = window.open(`${origin}/`, "_blank", "popup,width=520,height=420");
      if (!popup) {
        reset("Allow the client window to open, then try again.");
        return;
      }
      status.textContent = "Approve the connection in the client window. Start the client first if the window cannot open it.";
      watch = setInterval(() => {
        if (popup?.closed) reset("The client window closed. Connect again to continue.");
      }, 500);
      await waitForReply(60000, "The connection timed out. Start the local client, then try again.");
    }));
    window.addEventListener("message", (event) => {
      if (event.origin !== origin || event.source !== popup) return;
      const data = event.data;
      if (data?.type === "ct-client-ready") {
        send("ct-client-pair");
        return;
      }
      if (data?.session !== session) return;
      if (data.type === "ct-client-connected" && Array.isArray(data.models) && data.models.every((name) => typeof name === "string")) {
        model.replaceChildren(...data.models.map((name) => new Option(name, name)));
        connect.classList.add("hidden");
        question.classList.remove("hidden");
        status.textContent = "Connected to local Ollama.";
        finish?.();
      } else if (data.type === "ct-client-answer" && typeof data.answer === "string") {
        reply.textContent = data.answer;
        answerPanel.classList.remove("hidden");
        status.textContent = "Local model answered.";
        finish?.();
      } else if (data.type === "ct-client-error" && typeof data.error === "string") {
        if (data.status === 403) reset(data.error);
        else {
          status.textContent = data.error;
          finish?.();
        }
      } else if (data.type === "ct-client-pair-error" && typeof data.error === "string") {
        status.textContent = data.error;
      } else if (data.type === "ct-client-disconnected") {
        reset("Disconnected.");
      }
    });
    $("clientPilotAsk").addEventListener("click", (event) => runBusy(event.currentTarget, "Asking Ollama…", async () => {
      answerPanel.classList.add("hidden");
      status.textContent = "Waiting for the local model.";
      send("ct-client-ask", { model: model.value, question: "observation" });
      await waitForReply(95000, "The model took too long to answer. Connect again to retry.");
    }));
    $("clientPilotDisconnect").addEventListener("click", (event) => runBusy(event.currentTarget, "Disconnecting…", async () => {
      finish?.();
      send("ct-client-disconnect");
      await waitForReply(4000, "Disconnected from this tab.");
    }));
  }

  function bindSnapshotAiSetup() {
    const cookieName = "ct_ai_setup";
    const mode = $("snapshotAiMode");
    const launch = $("snapshotAiLaunch");
    const draw = () => {
      const needsKey = mode.value === "key";
      launch.href = `http://127.0.0.1:8765/?ai-setup=${needsKey ? "key" : "ollama"}#settings`;
      launch.textContent = needsKey ? "Open Studio to enter key" : "Open Studio and check connection";
      $("snapshotAiHint").textContent = needsKey
        ? "The link opens the running Studio in a new tab. Enter the key there."
        : "The link opens the running Studio in a new tab and checks which models Ollama can use.";
    };
    const hasCookieOrigin = location.protocol === "https:" || location.protocol === "http:";
    const stored = hasCookieOrigin && document.cookie.split("; ").find((cookie) => cookie.startsWith(`${cookieName}=`));
    mode.value = stored === `${cookieName}=key` ? "key" : "ollama";
    mode.addEventListener("change", () => {
      const secure = location.protocol === "https:" ? "; Secure" : "";
      if (hasCookieOrigin) {
        document.cookie = `${cookieName}=${mode.value === "key" ? "key" : "ollama"}; Max-Age=7776000; Path=/; SameSite=Strict${secure}`;
      }
      draw();
    });
    draw();
  }

  function startLocalAiSetup() {
    const url = new URL(location.href);
    const mode = url.searchParams.get("ai-setup");
    if (state.activeView !== "settings" || (mode !== "ollama" && mode !== "key")) return;
    url.searchParams.delete("ai-setup");
    history.replaceState(null, "", url);
    if (mode === "key") {
      $("localAiKeyDetails").open = true;
      $("localAiKeyInput").focus();
    }
    const check = $("sysCheckBtn");
    runBusy(check, "Checking…", () => runSystemCheck(false));
  }

  async function updateLocalAiKey(button, remove) {
    const form = $("localAiKeyForm");
    if (state.isSnapshot || form.getAttribute("aria-busy") === "true") return;
    const field = $("localAiKeyInput");
    const key = field.value.trim();
    field.value = "";
    const status = $("localAiKeyStatus");
    let configured;
    form.setAttribute("aria-busy", "true");
    try {
      await runBusy(button, remove ? "Removing key…" : "Testing key…", async () => {
        status.textContent = remove ? "Removing the key…" : "Checking the key with local Ollama…";
        const result = await apiPost("/api/system/ollama-key", remove ? { remove: true } : { key });
        configured = result.configured;
        status.textContent = configured ? "Key accepted by local Ollama." : "Key removed.";
        await runBusy($("sysCheckBtn"), "Checking…", () => runSystemCheck(false));
      });
    } catch (err) {
      status.textContent = err.message;
    } finally {
      if (configured !== undefined) $("removeLocalAiKeyBtn").disabled = !configured;
      form.removeAttribute("aria-busy");
    }
  }

  async function runSystemCheck(hello) {
    if (state.isSnapshot) {
      $("sysCheckResult").innerHTML = `<p class="muted">The system check needs the local app (<code>claimthinking serve</code>).</p>`;
      return;
    }
    const model = $("sysHelloModel").value;
    $("sysCheckBadge").textContent = hello ? "Asking the model…" : "Checking…";
    $("sysCheckBadge").className = "badge badge-info";
    try {
      const r = await apiGet(`/api/system/check?hello=${hello ? 1 : 0}&model=${encodeURIComponent(model)}`);
      const ok = r.ollama_reachable;
      const models = r.models || [];
      $("sysHelloModel").innerHTML = models.length
        ? models.map((m) => `<option value="${esc(m.name)}">${esc(m.name)} (${m.size_gb} GB)</option>`).join("")
        : '<option value="">No model available</option>';
      if (models.some((m) => m.name === model)) $("sysHelloModel").value = model;
      $("sysHelloBtn").disabled = !models.length;
      $("testLocalAiKeyBtn").disabled = r.local_key_allowed === false;
      $("removeLocalAiKeyBtn").disabled = !r.local_key_configured;
      if (r.local_key_allowed === false) {
        $("localAiKeyStatus").textContent = "Access keys are available when the Studio and Ollama both run on this computer.";
      } else if (r.local_key_configured && !$("localAiKeyStatus").textContent) {
        $("localAiKeyStatus").textContent = "A key is active in this running Studio.";
      }
      if (state.workspace?.benchmarks) {
        state.workspace.benchmarks.ollama_models = models;
        populateCopilotModels();
        renderBenchmarksView();
      }
      const runtime = await refreshOllamaRuntimeStatus();
      renderSystemCheckBadge(runtime?.reachable ? localAiState(runtime) : (ok ? "reachable" : "off"));
      const hw = r.hello_world;
      $("sysCheckResult").innerHTML = `
        <ul class="check-list">
          <li>${ok ? "✅" : "❌"} Ollama at <code>${esc(r.ollama_endpoint)}</code> ${ok ? `answered in ${r.ping_ms} ms` : "did not answer. Install it from ollama.com and start it with <code>ollama serve</code>."}</li>
          <li>${r.endpoint_is_local ? "✅ Runs on this computer: private items may be used." : "⚠️ Not on this computer: only public items will be sent there."}</li>
          <li>${models.length ? `✅ ${models.length} model(s) installed: ${models.map((m) => esc(m.name)).join(", ")}` : "❌ No models installed. Example: <code>ollama pull qwen4:35b-a3b</code>"}</li>
          ${hw ? `<li>${hw.ok ? `✅ ${esc(hw.model)} replied “${esc(hw.reply)}” in ${hw.seconds} s${hw.load_seconds ? ` (${hw.load_seconds} s of that was loading the model into memory)` : ""}` : `❌ ${esc(hw.model)} failed: ${esc(hw.error)}`}</li>` : ""}
        </ul>`;
    } catch (err) {
      $("sysCheckBadge").textContent = "Check failed";
      $("sysCheckBadge").className = "badge badge-danger";
      $("sysCheckResult").innerHTML = `<p class="muted">${esc(err.message)}</p>`;
    }
  }

  /* ---------------- Roadmap rows open their details ---------------- */
  document.addEventListener("click", (e) => {
    const feat = e.target.closest("[data-feature-id]");
    if (feat && state.featureIndex) {
      const f = state.featureIndex.get(feat.dataset.featureId);
      if (!f) return;
      openModal(`${f.id} · ${f.feature}`, `
        <p><span class="badge ${ROADMAP_STATE[f.state || "backlog"].badge}">${esc(ROADMAP_STATE[f.state || "backlog"].word)}</span>${f.priority ? ` <span class="badge badge-muted">Priority: ${esc(PRIORITY_WORD[f.priority] || f.priority)}</span>` : ""} <span class="muted">${esc(f.theme || f.category || "")}</span></p>
        <p>${esc(f.notes || "")}</p>
        ${(f.modules || []).length ? `<div class="section-label">Where in the code</div><p class="mono">${esc(f.modules.join(", "))}</p>` : ""}`);
      return;
    }
    const idea = e.target.closest("[data-idea-ref]");
    if (idea && state.ideaIndex) {
      const it = state.ideaIndex.get(idea.dataset.ideaRef);
      if (!it) return;
      const clean = (s) => esc(String(s || "").replace(/`/g, ""));
      openModal(`${it.ref} · ${it.idea}`, `
        <p><span class="badge ${ROADMAP_STATE[it.state].badge}">${ROADMAP_STATE[it.state].word}</span></p>
        <div class="section-label">What Matthias wants</div><p>${clean(it.wish)}</p>
        <div class="section-label">What we build</div><p>${clean(it.build)}</p>
        <div class="section-label">What we do not build, and why</div><p>${clean(it.not_build)}</p>
        <div class="section-label">Carried by</div>
        <p>${(it.features || []).map((f) => `<button type="button" class="link-btn mono" data-feature-id="${esc(f.id)}">${esc(f.id)}</button> <span class="muted">${esc(f.feature)}</span>`).join("<br />")}</p>`);
      return;
    }
    const pdf = e.target.closest("[data-pdf-ref]");
    if (pdf && state.pdfIndex) {
      const it = state.pdfIndex.get(pdf.dataset.pdfRef);
      if (!it) return;
      openModal(`${it.ref} · ${String(it.requirement || "").replace(/`/g, "")}`, `
        <p><span class="badge badge-muted">${esc(it.theme || "")}</span> <span class="badge ${(GUIDE_STATUS[it.status] || {}).badge || "badge-muted"}">${esc((GUIDE_STATUS[it.status] || {}).word || it.status || "")}</span></p>
        <p>${esc(it.detail || "")}</p>
        ${(it.features || []).length ? `<div class="section-label">Carried by</div><p>${it.features.map((fid) => `<button type="button" class="link-btn mono" data-feature-id="${esc(fid)}">${esc(fid)}</button>`).join(" · ")}</p>` : ""}`);
    }
  });

  /* ---------------- Frontier hand-off ---------------- */
  function unconfirmedQuotes(m) {
    const bad = ((m.quoteCheck && m.quoteCheck.quotes) || []).filter((q) => q.status === "unverified");
    return bad.length ? `\n[Checked by code: these quotes are not confirmed by the cited page: ${bad.map((q) => q.text).join("; ")}]` : "";
  }
  function openFrontierHandoff() {
    const msgs = (state.copilotMessages || []).filter((m) => m.text);
    if (!msgs.length) {
      showToast("Ask the assistant something first; then you can hand the chat over.", "info");
      return;
    }
    const priv = countPrivateItems(state.workspace || {});
    const sp = (state.workspace && state.workspace.active_space && state.workspace.active_space.name) || "my project";
    const transcript = msgs.slice(-12).map((m) => `${m.role === "user" ? "Me" : m.sourceSearch && m.sourceSearch.status === "failed" ? "Local model (answered without my documents, the search failed)" : "Local model"}: ${m.text.replace(/\n\n\[Time:[^\]]*\]$/, "")}${unconfirmedQuotes(m)}`).join("\n\n");
    const prompt = `I am working on a research project ("${sp}"). A local AI model helped me so far, but I need deeper reasoning.\n\nPlease: (1) check the local model's answers for errors, (2) answer my last question more thoroughly, (3) say clearly what you are unsure about. Do not invent quotes or citations; ask me for the source text instead.\n\nConversation so far:\n\n${transcript}`;
    openModal("Continue in a frontier model", `
      <p class="muted" style="margin-top:0;">This copies your recent chat as a ready-to-paste prompt for Claude, ChatGPT, Gemini or similar. Nothing is sent automatically.</p>
      ${priv.total ? `<div class="profile-card" style="border-left:4px solid var(--bad);margin-bottom:8px;"><strong>This project contains ${priv.total} private item(s).</strong> The chat may quote unpublished work. Cloud models are outside your computer. Read the text below and remove anything unpublished before copying.<label class="checkbox-inline" style="margin-top:6px;"><input type="checkbox" id="handoffConfirm" /> <span>I checked it: the text contains nothing I may not share.</span></label></div>` : ""}
      <textarea id="handoffText" rows="12" style="width:100%;">${esc(prompt)}</textarea>
      <div class="toolbar-group" style="margin-top:8px;"><button type="button" class="btn btn-primary btn-sm" id="handoffCopyBtn" ${priv.total ? "disabled" : ""}>Copy prompt</button></div>`);
    const confirm = $("modalBody").querySelector("#handoffConfirm");
    const btn = $("modalBody").querySelector("#handoffCopyBtn");
    if (confirm) confirm.addEventListener("change", () => { btn.disabled = !confirm.checked; });
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($("modalBody").querySelector("#handoffText").value);
        showToast("Prompt copied. Paste it into your frontier model.", "success");
      } catch (_) {
        showToast("Select the text and copy it manually.", "info");
      }
    });
  }

  function countPrivateItems(ws) {
    const isRed = (x) => x && x.tlp === "TLP:RED";
    const papers = ((ws && ws.papers) || []).filter(isRed).length;
    const claims = ((ws && ws.claims) || []).filter(isRed).length;
    const hypotheses = ((ws && ws.hypotheses) || []).filter(isRed).length;
    const parts = [];
    if (papers) parts.push(`${papers} paper${papers === 1 ? "" : "s"}`);
    if (claims) parts.push(`${claims} claim${claims === 1 ? "" : "s"}`);
    if (hypotheses) parts.push(`${hypotheses} hypothes${hypotheses === 1 ? "is" : "es"}`);
    return { total: papers + claims + hypotheses, papers, claims, hypotheses, breakdown: parts.join(", ") || "none" };
  }

  function copilotStorageKey() {
    return `ct_copilot_sess_${state.activeSpaceId || "default"}`;
  }

  function restoreCopilotSessionsFromWorkspace() {
    const ws = state.workspace || {};
    const sessions = ws.copilot_sessions || [];
    state.copilotSessions = sessions;
    const savedId = localStorage.getItem(copilotStorageKey());
    const chosen = sessions.find((s) => s.id === savedId) || sessions[0] || null;
    if (chosen) {
      state.activeSessionId = chosen.id;
      localStorage.setItem(copilotStorageKey(), chosen.id);
      state.copilotMessages = (chosen.messages || []).map((m) => ({
        role: m.role,
        text: m.content || m.text || "",
        source: m.source || "",
        timing: m.timing,
        context_window: m.context_window,
        sourceSearch: m.source_search,
        quoteCheck: m.quote_check,
      }));
    } else {
      state.activeSessionId = null;
      state.copilotMessages = [];
    }
    renderCopilotSessionBar();
    renderCopilotMessages();
    renderCopilotContextMeter((chosen && chosen.last_context_metrics) || null);
  }

  async function refreshCopilotSessions() {
    if (state.isSnapshot) {
      restoreCopilotSessionsFromWorkspace();
      return;
    }
    const model = ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
    try {
      const res = await apiGet(`/api/copilot/sessions?space=${encodeURIComponent(state.activeSpaceId || "default")}&model=${encodeURIComponent(model)}`);
      state.workspace.copilot_sessions = res.sessions || [];
      state.copilotBaselineCtx = res.baseline_context || null;
      restoreCopilotSessionsFromWorkspace();
    } catch (_) {}
  }

  function renderCopilotSessionBar() {
    const sel = $("copilotSessionSelect");
    const sessions = state.copilotSessions || [];
    if (!sessions.length) {
      sel.innerHTML = `<option value="">New Research Chat (Unsaved yet)</option>`;
      sel.value = "";
      $("copilotDeleteSessionBtn").disabled = true;
      return;
    }
    sel.innerHTML = sessions.map((s) => {
      const cnt = (s.messages || []).length;
      const lbl = `${(s.title || "Research Chat").slice(0, 34)} (${cnt} msgs)`;
      return `<option value="${esc(s.id)}">${esc(lbl)}</option>`;
    }).join("");
    if (state.activeSessionId && sessions.some((s) => s.id === state.activeSessionId)) {
      sel.value = state.activeSessionId;
    } else {
      sel.value = sessions[0].id;
    }
    $("copilotDeleteSessionBtn").disabled = false;
  }

  function selectCopilotSession(sessionId) {
    const sess = (state.copilotSessions || []).find((s) => s.id === sessionId);
    if (!sess) {
      state.activeSessionId = null;
      state.copilotMessages = [];
      renderCopilotMessages();
      renderCopilotContextMeter(null);
      return;
    }
    state.activeSessionId = sess.id;
    localStorage.setItem(copilotStorageKey(), sess.id);
    state.copilotMessages = (sess.messages || []).map((m) => ({
      role: m.role,
      text: m.content || m.text || "",
      source: m.source || "",
      timing: m.timing,
      context_window: m.context_window,
      sourceSearch: m.source_search,
      quoteCheck: m.quote_check,
    }));
    renderCopilotMessages();
    renderCopilotContextMeter(sess.last_context_metrics || null);
  }

  async function createNewCopilotSession() {
    if (state.isSnapshot) return;
    const model = ($("copilotModelSelect") && $("copilotModelSelect").value) || "qwen4:35b-a3b";
    try {
      const res = await apiPost("/api/copilot/sessions", {
        space_id: state.activeSpaceId || "default",
        action: "create",
        model,
      });
      state.workspace.copilot_sessions = res.sessions || [];
      localStorage.setItem(copilotStorageKey(), res.session.id);
      restoreCopilotSessionsFromWorkspace();
      showToast("Started fresh persistent chat session.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function deleteCurrentCopilotSession() {
    const sid = state.activeSessionId;
    if (!sid || state.isSnapshot) return;
    try {
      const res = await apiPost("/api/copilot/sessions", {
        space_id: state.activeSpaceId || "default",
        action: "delete",
        session_id: sid,
      });
      state.workspace.copilot_sessions = res.sessions || [];
      localStorage.removeItem(copilotStorageKey());
      restoreCopilotSessionsFromWorkspace();
      showToast("Deleted chat session.", "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderCopilotContextMeter(explicitMetrics) {
    const ws = state.workspace || { ollama_status: {} };
    const limit = Number(
      (explicitMetrics && explicitMetrics.ctx_limit) ||
      (state.copilotBaselineCtx && state.copilotBaselineCtx.ctx_limit) ||
      (state.ollamaStatus && state.ollamaStatus.context_window_limit) ||
      (ws.ollama_status && ws.ollama_status.context_window_limit) ||
      32768
    );
    const draftChars = ($("copilotInput") && $("copilotInput").value.length) || 0;
    const draftTokens = draftChars ? Math.ceil(draftChars / 4) : 0;

    let used = 0;
    let measured = false;
    let sent = true;
    let overflow = false;
    let histTok = 0;
    let wsTok = state.copilotBaselineCtx ? Number(state.copilotBaselineCtx.used_tokens || 0) : 0;
    let turnsCount = (state.copilotMessages || []).length;
    let trimmed = 0;
    let compacted = 0;

    if (explicitMetrics && explicitMetrics.used_tokens) {
      used = Number(explicitMetrics.used_tokens) + draftTokens;
      measured = Boolean(explicitMetrics.measured);
      sent = explicitMetrics.sent_to_model !== false;
      overflow = Boolean(explicitMetrics.overflow);
      const bd = explicitMetrics.breakdown || {};
      wsTok = Number(bd.workspace_tokens_est || wsTok);
      histTok = Number(bd.history_tokens_est || 0);
      trimmed = Number(explicitMetrics.trimmed_turns || 0);
      compacted = Number(explicitMetrics.compacted_turns || 0);
      turnsCount = Math.max(0, Number(explicitMetrics.turns_in_window || 0) - 2);
    } else {
      histTok = (state.copilotMessages || []).reduce((acc, m) => acc + Math.ceil(String(m.text || "").length / 4) + 4, 0);
      used = wsTok + histTok + draftTokens;
    }

    const pct = Math.min(100, (used / Math.max(1024, limit)) * 100);
    $("copilotCtxLabel").textContent = `${used.toLocaleString()} / ${limit.toLocaleString()} tokens`;
    const pctEl = $("copilotCtxPct");
    const kind = !sent ? "projected" : measured ? "measured" : "estimated";
    pctEl.textContent = `${pct.toFixed(0)}% · ${kind}`;
    pctEl.title = !sent
      ? "The last answer did not come from a model, so nothing was sent. This shows what the next request would use."
      : measured
        ? "Exact token count reported by the local model."
        : "Rough estimate (about 4 characters per token).";
    pctEl.className = `mono badge ${overflow || pct > 85 ? "badge-danger" : pct > 65 ? "badge-warn" : "badge-muted"}`;
    const fill = $("copilotCtxFill");
    fill.style.width = `${Math.max(2, pct).toFixed(1)}%`;
    fill.style.background = overflow || pct > 85 ? "var(--bad)" : pct > 65 ? "var(--warn)" : "var(--accent)";
    const notes = explicitMetrics
      ? [`Last request: project data ~${wsTok.toLocaleString()} tok`, `${turnsCount} earlier msgs ~${histTok.toLocaleString()} tok`]
      : [`Next request (estimate): project data ~${wsTok.toLocaleString()} tok`, `chat ~${histTok.toLocaleString()} tok`];
    if (compacted) notes.push(`${compacted} older msgs summarized`);
    if (trimmed) notes.push(`${trimmed} oldest msgs left out`);
    if (overflow) notes.push("Too full: the model cuts off the start. Start a new chat.");
    $("copilotCtxDetail").textContent = notes.join(" · ");
  }

  /* An answer without its sources says so, at the answer itself, and offers the way back. */
  function sourceSearchNote(msgs, i) {
    const m = msgs[i];
    const ss = m.role === "user" ? null : m.sourceSearch;
    if (!ss) return "";
    const wordsOnly = ss.words_only ? ` Searched by words only, so other wordings may be missed. ${esc(ss.words_only)}` : "";
    if (ss.status === "nothing_found") {
      return `<p class="copilot-source-note muted">Your documents were searched: nothing in them matched this question.${wordsOnly}</p>`;
    }
    if (ss.status !== "failed") return wordsOnly ? `<p class="copilot-source-note muted">${wordsOnly.trim()}</p>` : "";
    const question = i > 0 && msgs[i - 1].role === "user" ? msgs[i - 1].text : "";
    const retry = i === msgs.length - 1 && question && !state.isSnapshot
      ? `<button type="button" class="btn btn-sm" data-ask-again="${esc(question)}">Ask again</button>` : "";
    return `<div class="copilot-source-note is-failed" role="status"><strong>Your documents were not searched for this answer.</strong> ${esc(ss.reason || "")} They may still say something about your question.${retry}</div>`;
  }

  /* Quotes in an answer, checked by code against the pages (CT-B120, reply_quotes.py). The words
     come from the language pack directly: nothing inside the chat is reworded afterwards. */
  function quoteWords(key, values = {}) {
    const packs = (state.workspace && state.workspace.i18n) || {};
    const text = ((activeUiPack() || {}).reply_quotes || {})[key] || ((packs.en || {}).reply_quotes || {})[key] || "";
    return text.replace(/\{(\w+)\}/g, (_all, name) => String(values[name] ?? ""));
  }
  function quoteTag(q) {
    const at = { page: q.page, source: q.source };
    if (q.status === "project") return `<span class="badge badge-muted">${esc(quoteWords("tag_project"))}</span>`;
    if (q.status === "verified") {
      const key = q.elided ? "tag_verified_gaps" : q.cited_source ? "tag_verified" : "tag_verified_source";
      return `<button type="button" class="badge badge-success badge-btn" ${quoteOpenAttrs(q)}>✓ ${esc(quoteWords(key, at))}</button>`;
    }
    return `<span class="badge badge-danger">✗ ${esc(quoteWords(`tag_${q.reason}`))}</span>`;
  }
  const quoteOpenAttrs = (q) =>
    `data-quote-open="${esc(q.source)}" data-quote-page="${esc(q.page)}" data-quote-text="${esc(q.page_text || "")}" title="${esc(quoteWords("open_title"))}"`;
  const isModelReply = (m) => m.role !== "user" && (!m.source || /^(ollama|ai):/.test(String(m.source)));
  function replyWithQuotes(m) {
    const quotes = (m.quoteCheck && m.quoteCheck.quotes) || [];
    let html = "", pos = 0;
    quotes.forEach((q) => {
      if (m.text.slice(q.start, q.end) !== q.text) return; // named in the notice above the answer anyway
      html += `${esc(m.text.slice(pos, q.start))}<span class="reply-quote is-${esc(q.status)}" data-verbatim>${esc(q.text)}</span> ${quoteTag(q)}`;
      pos = q.end;
    });
    return html + esc(m.text.slice(pos));
  }
  function quoteCheckNote(m) {
    if (!isModelReply(m)) return "";
    const how = `<button type="button" class="link-btn" data-term="quotecheck">${esc(quoteWords("how"))}</button>`;
    const check = m.quoteCheck;
    if (!check || check.failed) {
      if (!check && !/["“„«][^"“”„«»\n]*\s[^"“”„«»\n]*\s[^"“”„«»\n]*["”“»]/.test(m.text)) return ""; // no quote of three words or more
      return `<div class="copilot-source-note is-failed" role="status">${esc(quoteWords(check ? "failed" : "unchecked"))}</div>`;
    }
    const total = check.verified + check.unverified;
    if (!total) return "";
    if (!check.unverified) return `<p class="copilot-source-note muted">${esc(quoteWords(total === 1 ? "one_right" : "none_wrong", { n: total }))} ${how}</p>`;
    const items = check.quotes.filter((q) => q.status === "unverified").map((q) => {
      const source = q.source || q.cited_source || (q.ref === "question" ? "" : q.ref) || "";
      const why = quoteWords(`why_${q.reason}`, { source: q.reason === "project_text" ? q.ref : source, page: q.page });
      const open = q.source ? ` <button type="button" class="link-btn" ${quoteOpenAttrs(q)}>${esc(quoteWords("open_page", { page: q.page }))}</button>` : "";
      return `<li><span class="reply-quote is-unverified" data-verbatim>${esc(q.text)}</span><br />${esc(why)}${q.reason === "altered" ? ` <q class="reply-page-words" data-verbatim>${esc(q.page_text)}</q>` : ""}${open}</li>`;
    }).join("");
    return `<div class="copilot-source-note is-failed" role="status"><strong>${esc(quoteWords(total === 1 ? "one_wrong" : "some_wrong", { n: check.unverified, total }))}</strong><ul>${items}</ul>${how}</div>`;
  }

  function renderCopilotMessages() {
    const msgs = state.copilotMessages || [];
    $("copilotMessagesBox").innerHTML = msgs.length
      ? msgs.map((m, i) => {
          const offline = m.role !== "user" && m.source && !/^(ollama|ai):/.test(String(m.source));
          const who = m.role === "user" ? "You" : offline ? "Offline summary (no AI model reached)" : "Claimthinking AI";
          return `<div class="copilot-msg ${m.role === "user" ? "user" : "assistant"}${offline ? " is-offline" : ""}"><strong>${who}:</strong>\n${quoteCheckNote(m)}${sourceSearchNote(msgs, i)}${replyWithQuotes(m)}</div>`;
        }).join("")
      : `<div class="muted" style="font-size:13px;padding:6px;">Start asking about hypotheses, papers, PDFs, consequences, or code — your multi-turn session persists automatically across page reloads.</div>`;
    const box = $("copilotMessagesBox");
    box.scrollTop = box.scrollHeight;
    // The notice stands above the answer: scrolling to the end would hide it in a long answer.
    const note = box.querySelector(".copilot-msg:last-child > .copilot-source-note.is-failed");
    if (note) box.scrollTop += note.parentElement.getBoundingClientRect().top - box.getBoundingClientRect().top;
  }

  function appendCopilotMessage(role, text, source, sourceSearch, quoteCheck) {
    state.copilotMessages.push({ role, text, source: source || "", sourceSearch, quoteCheck });
    renderCopilotMessages();
  }

  document.addEventListener("click", (e) => {
    const open = e.target.closest("[data-quote-open]");
    if (open) openDocumentReaderModal(open.dataset.quoteOpen, Number(open.dataset.quotePage) || 1, open.dataset.quoteText);
    // The language button's own handler has run by now: the words for checked quotes follow it.
    if (e.target.closest("[data-lang-choice]")) renderCopilotMessages();
  });

  document.addEventListener("click", (e) => {
    const again = e.target.closest("[data-ask-again]");
    if (!again || $("copilotSubmitBtn").disabled) return;
    $("copilotInput").value = again.dataset.askAgain;
    $("copilotInput").form.requestSubmit();
  });

  async function submitCopilotChat(e) {
    e.preventDefault();
    if (state.isSnapshot) return;
    const message = $("copilotInput").value.trim();
    if (!message) return;
    const mode = $("copilotModeSelect").value;
    const model = $("copilotModelSelect").value || "qwen4:35b-a3b";
    const tgt = state.copilotTarget || {};
    appendCopilotMessage("user", message);
    $("copilotInput").value = "";

    const bar = $("copilotLoadingBar");
    const label = $("copilotLoadLabel");
    const timerEl = $("copilotLoadTimer");
    const btn = $("copilotSubmitBtn");
    const wasCold = !otherPlace() && state.ollamaStatus && state.ollamaStatus.cold_load_likely;
    const started = performance.now();
    bar.classList.remove("hidden");
    btn.disabled = true;
    btn.textContent = "Thinking…";
    label.textContent = wasCold
      ? `Loading ${model} weights into VRAM (~10–25s on first call)…`
      : `Analyzing ${(state.workspace && state.workspace.active_space && state.workspace.active_space.name) || "project"}, hypotheses & session history…`;
    const timer = setInterval(() => {
      const sec = (performance.now() - started) / 1000;
      timerEl.textContent = `${sec.toFixed(1)}s`;
      if (wasCold && sec > 8) {
        label.textContent = `Generating grounded answer with ${model} (model load complete/finishing)…`;
      }
    }, 200);

    try {
      const res = await apiPost("/api/assistant/chat", {
        message,
        mode,
        model,
        space_id: state.activeSpaceId || "default",
        session_id: state.activeSessionId || "",
        target_type: tgt.type || "",
        target_id: tgt.id || "",
        page: tgt.page || 1,
        proposed_hypothesis: state.copilotProposedHyp || null,
        researcher: $("activeUserInput").value.trim() || "researcher",
      });
      state.copilotProposedHyp = null;
      const ctxW = res.context_window || {};
      const tokNote = ctxW.used_tokens ? ` · Ctx: ${ctxW.used_tokens}/${ctxW.ctx_limit} (${ctxW.pct_used}%)` : "";
      const timingNote = res.timing && res.timing.total_sec
        ? `\n\n[Time: ${res.timing.total_sec}s total${res.timing.load_sec ? ` · ${res.timing.load_sec}s load` : " (warm)"}${tokNote}]`
        : tokNote ? `\n\n[${tokNote.replace(/^ · /, "")}]` : "";
      if (res.session) {
        state.activeSessionId = res.session.id;
        localStorage.setItem(copilotStorageKey(), res.session.id);
      }
      if (res.sessions) {
        state.workspace.copilot_sessions = res.sessions;
        state.copilotSessions = res.sessions;
      }
      appendCopilotMessage("assistant", `${res.reply}${timingNote}`, res.source || "", res.source_search, res.quote_check);
      if (res.refused && res.refused.code !== "privacy_refused") showAiError({ message: res.refused.error, code: res.refused.code, level: res.refused.level });
      renderCopilotSessionBar();
      renderCopilotContextMeter(res.context_window || null);
      if (res.ollama_status) renderOllamaStatusPills(res.ollama_status);
      if (res.feature_gap_detected || mode === "feature_gap") {
        $("copilotFeatureDraftBox").classList.remove("hidden");
        if (!$("copilotDraftTitle").value.trim()) {
          $("copilotDraftTitle").value = res.suggested_proposal_title || message.slice(0, 64);
        }
      }
    } catch (err) {
      appendCopilotMessage("assistant", `Error: ${err.message}`);
      showToast(err.message, "error");
    } finally {
      clearInterval(timer);
      bar.classList.add("hidden");
      btn.disabled = false;
      btn.textContent = "Send";
    }
  }

  async function submitCopilotFeatureProposal(createBranch) {
    const title = $("copilotDraftTitle").value.trim() || "New Research Capability";
    const lastUser = [...state.copilotMessages].reverse().find((m) => m.role === "user");
    const rationale = (lastUser && lastUser.text) || title;
    if (state.isSnapshot) {
      showToast("Creating a branch needs the app installed on your computer.", "warn");
      return;
    }
    try {
      const res = await apiPost("/api/assistant/propose-feature", {
        title,
        rationale,
        detected_by: $("copilotModelSelect").value || "local_copilot",
        create_branch: createBranch,
        researcher: $("activeUserInput").value.trim() || "researcher",
      });
      $("copilotDraftOutput").innerHTML = `<strong>${esc(res.branch)}</strong> · ${esc(res.note)}<pre class="quote-box mono" style="margin-top:6px;white-space:pre-wrap;font-size:12px;">${esc(res.markdown)}</pre>`;
      showToast(res.branch_created ? `Created isolated branch ${res.branch}` : `Generated preview for ${res.branch}`, "success");
    } catch (err) {
      $("copilotDraftOutput").textContent = err.message;
      showToast(err.message, "error");
    }
  }

  // size: "form" for dialogs that ask for input (560 px), default for reading (780 px); wide for the reader.
  function openModal(title, html, wide = false, size = "") {
    endPlacing();
    $("modalTitle").textContent = title;
    $("modalBody").innerHTML = html;
    const dlg = $("modalBackdrop").querySelector(".modal-dialog");
    if (dlg) {
      dlg.classList.toggle("is-reader-wide", Boolean(wide));
      dlg.classList.toggle("is-form", size === "form");
    }
    $("modalBackdrop").classList.remove("hidden");
  }
  function closeModal() {
    endPlacing();
    $("modalBackdrop").classList.add("hidden");
    const dlg = $("modalBackdrop").querySelector(".modal-dialog");
    if (dlg) dlg.classList.remove("is-reader-wide", "is-form");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
