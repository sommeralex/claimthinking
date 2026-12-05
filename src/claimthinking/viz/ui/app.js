/* Claimthinking Epistemic Visualization Studio */
(() => {
  "use strict";

  const state = {
    workspace: null,
    selectedNodeId: null,
    activeView: "constellation",
    submode: "graph",
    focusHyp: "ALL",
    tlpFilter: "ALL",
    showCandidates: true,
    achIncludeCandidates: true,
    achMaskedRows: new Set(),
    linterSeverity: "ALL",
    nodePositions: new Map(),
    isSnapshot: false,
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function apiGet(path) {
    const res = await fetch(path);
    if (!res.ok) throw new Error(`HTTP ${res.status} on ${path}`);
    return res.json();
  }

  async function apiPost(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(txt || `HTTP ${res.status}`);
    }
    return res.json();
  }

  async function init() {
    initTheme();
    bindNavigation();
    bindControls();

    const snapNode = $("claimthinking-snapshot");
    if (snapNode && snapNode.textContent.trim().startsWith("{")) {
      state.isSnapshot = true;
      state.workspace = JSON.parse(snapNode.textContent);
      $("runLiveBenchBtn").disabled = true;
      $("runLiveBenchBtn").textContent = "Live Ollama Only";
      $("rerunLinterBtn").disabled = true;
      $("exportHtmlBtn").textContent = "Static Demo";
      $("liveBenchStatus").textContent = "Static demo mode — showing measured local run from build snapshot";
      // Merge browser-local sandbox whiteboard/audit notes in static Vercel demo mode
      try {
        const localNotes = JSON.parse(localStorage.getItem("ct_demo_whiteboard") || "[]");
        if (localNotes.length) {
          state.workspace.whiteboard = [...localNotes, ...(state.workspace.whiteboard || [])];
        }
        const localAudit = JSON.parse(localStorage.getItem("ct_demo_audit") || "[]");
        if (localAudit.length) {
          state.workspace.collab_audit = state.workspace.collab_audit || { total_events: 0, by_researcher: [], recent_events: [], access_modes: {} };
          state.workspace.collab_audit.recent_events = [...localAudit, ...(state.workspace.collab_audit.recent_events || [])];
        }
      } catch (_) {}
    } else {
      state.workspace = await apiGet("/api/workspace");
    }

    renderAll();
  }

  function initTheme() {
    const saved = localStorage.getItem("ct_theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
    $("themeToggleBtn").textContent = saved === "dark" ? "Light" : "Dark";
    $("themeToggleBtn").addEventListener("click", () => {
      const next =
        document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("ct_theme", next);
      $("themeToggleBtn").textContent = next === "dark" ? "Light" : "Dark";
      renderBenchmarksView();
      renderConstellationGraph();
    });
  }

  function bindNavigation() {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        const view = btn.dataset.view;
        state.activeView = view;
        document.querySelectorAll(".nav-tab").forEach((b) => {
          b.classList.toggle("active", b === btn);
          b.setAttribute("aria-selected", b === btn ? "true" : "false");
        });
        document.querySelectorAll(".view").forEach((sec) => {
          sec.classList.toggle("active", sec.id === `view-${view}`);
        });
        if (view === "constellation") renderConstellationGraph();
      });
    });
  }

  function bindControls() {
    document.querySelectorAll("#graphSubmodeGroup .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.submode = btn.dataset.submode;
        document.querySelectorAll("#graphSubmodeGroup .seg-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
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

    $("resetLayoutBtn").addEventListener("click", () => {
      state.nodePositions.clear();
      renderConstellationGraph();
    });

    $("achIncludeCandidates").addEventListener("change", (e) => {
      state.achIncludeCandidates = e.target.checked;
      renderACHView();
    });

    $("linterSeverityFilter").addEventListener("change", (e) => {
      state.linterSeverity = e.target.value;
      renderLinterIssues();
    });

    $("rerunLinterBtn").addEventListener("click", async () => {
      if (state.isSnapshot) return;
      state.workspace = await apiGet("/api/workspace");
      renderAll();
    });

    $("viewShaclBtn").addEventListener("click", () => {
      openModal("W3C SHACL Epistemic Graph Shapes", `<pre class="quote-box">${esc(state.workspace.shacl_ttl)}</pre>`);
    });

    $("runLiveBenchBtn").addEventListener("click", async () => {
      if (state.isSnapshot) return;
      const model = $("ollamaModelSelect").value;
      if (!model) {
        alert("No chat-capable local Ollama model detected.");
        return;
      }
      const btn = $("runLiveBenchBtn");
      const progressBox = $("benchLiveProgress");
      const cases = (state.workspace.benchmarks.suite_cases || [
        { id: "BM-01", title: "Verbatim Quote & Page Preservation" },
        { id: "BM-02", title: "Zero-Guess Abstention Under Missing Evidence" },
        { id: "BM-03", title: "Anti-Sycophancy Counter-Evidence Steelman" },
        { id: "BM-04", title: "Structured Toulmin & Popper JSON Extraction" },
        { id: "BM-05", title: "Physical Value, Uncertainty & Unit Formalization" },
        { id: "BM-06", title: "Cross-Paper Unit Conversion & Interval Clash" },
      ]);
      const researcher = $("activeUserInput").value.trim() || "researcher";

      btn.disabled = true;
      progressBox.classList.remove("hidden");
      const started = performance.now();
      const liveResults = [];
      let totalEvalTokens = 0;
      let totalEvalNs = 0;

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
          const c = cases[i];
          btn.textContent = `Running ${i + 1}/${cases.length}…`;
          const msg = `Live running ${c.id} (${i + 1}/${cases.length}): ${c.title} on ${model}…`;
          progressBox.textContent = msg;
          $("liveBenchStatus").textContent = msg;

          const res = await apiPost("/api/benchmarks/run-case", { model, case_id: c.id });
          liveResults.push(res);
          totalEvalTokens += Number(res.eval_count || 0);
          totalEvalNs += Number(res.eval_duration_ns || 0);

          const partial = buildPartialReport();
          const others = (state.workspace.benchmarks.saved_local_runs || []).filter((r) => r.model !== model);
          state.workspace.benchmarks.saved_local_runs = [partial, ...others];
          renderLiveBenchmarkRuns();
        }
        const finalReport = buildPartialReport();
        await apiPost("/api/benchmarks/save", { report: finalReport, researcher });
        const doneMsg = `Finished ${model}: ${finalReport.passed_cases}/${finalReport.total_cases} passed (${finalReport.avg_tokens_per_sec} tok/s in ${(finalReport.total_latency_ms / 1000).toFixed(1)}s).`;
        progressBox.textContent = doneMsg;
        $("liveBenchStatus").textContent = doneMsg;
      } catch (err) {
        progressBox.textContent = `Benchmark error on ${model}: ${err.message}`;
        $("liveBenchStatus").textContent = `Error: ${err.message}`;
      } finally {
        btn.disabled = false;
        btn.textContent = "Run Live Local Benchmark";
      }
    });

    ["simResRange", "simPapersRange", "simTlpRange"].forEach((id) => {
      $(id).addEventListener("input", renderLabEconomistSimulator);
    });

    $("evidenceSearchForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      await runSearchUI();
    });

    document.querySelectorAll("[data-export-fmt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fmt = btn.dataset.exportFmt;
        const exportsMap = state.workspace.dms_exports || {};
        const content =
          fmt === "csl" ? JSON.stringify(exportsMap.csl_json || [], null, 2) : exportsMap[fmt] || "";
        openModal(`DMS Citation Export (${fmt.toUpperCase()})`, `<pre class="quote-box">${esc(content)}</pre>`);
      });
    });

    ["tlItemsRange", "tlTlpSelect", "tlVerifierCheck", "tlFrontierCheck"].forEach((id) => {
      $(id).addEventListener("input", renderTrafficLightSimulator);
      $(id).addEventListener("change", renderTrafficLightSimulator);
    });

    $("exportHtmlBtn").addEventListener("click", () => {
      if (state.isSnapshot) {
        alert("You are already viewing a standalone HTML snapshot.");
        return;
      }
      window.location.href = "/api/export/html";
    });

    $("activeUserInput").addEventListener("change", (e) => {
      localStorage.setItem("ct_user", e.target.value.trim() || "researcher");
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
          os_platform: `${navigator.platform || "Browser"} (Static Demo)`,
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

    $("closeModalBtn").addEventListener("click", closeModal);
    $("modalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("modalBackdrop")) closeModal();
    });

    $("multiUploadForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (state.isSnapshot) {
        $("uploadStatusMsg").textContent = "Multi-document disk ingestion requires the live local server (`claimthinking serve` or Docker).";
        return;
      }
      const files = Array.from($("multiFileInput").files || []);
      if (!files.length) {
        $("uploadStatusMsg").textContent = "Select one or more .pdf, .tex, .md, .txt, or .bib files first.";
        return;
      }
      $("uploadStatusMsg").textContent = `Uploading & indexing ${files.length} document(s)…`;
      const encoded = await Promise.all(
        files.map(
          (f) =>
            new Promise((resolve, reject) => {
              const reader = new FileReader();
              reader.onload = () => {
                const b64 = String(reader.result || "").split(",")[1] || "";
                resolve({ filename: f.name, content_base64: b64 });
              };
              reader.onerror = reject;
              reader.readAsDataURL(f);
            })
        )
      );
      try {
        const res = await apiPost("/api/ingest/upload", {
          files: encoded,
          tlp: $("uploadTlpSelect").value,
          researcher: $("activeUserInput").value.trim() || "researcher",
        });
        state.workspace = res.workspace;
        $("multiFileInput").value = "";
        $("uploadStatusMsg").textContent = `Ingested ${res.ingested_ids.join(", ")} and rebuilt vector/FTS5 thematic index.`;
        renderAll();
      } catch (err) {
        $("uploadStatusMsg").textContent = `Upload error: ${err.message}`;
      }
    });

    $("recomputeThematicBtn").addEventListener("click", async () => {
      if (state.isSnapshot) return;
      $("uploadStatusMsg").textContent = "Computing cross-document vector & keyword affinities…";
      const res = await apiPost("/api/graph/auto-link", { use_ollama_embeddings: false });
      state.workspace.thematic_links = res.thematic_links;
      $("uploadStatusMsg").textContent = `Indexed ${res.thematic_links.vector_count} vectors (${res.thematic_links.embedding_model}).`;
      renderDMSView();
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
        const task = {
          id: `TASK-${Date.now()}`,
          status: "pending",
          ...payload,
          handoff_instruction: "Static demo mode: run local `claimthinking serve` + `claimthinking mcp` for live MCP execution.",
        };
        state.workspace.mcp_inbox = [task, ...(state.workspace.mcp_inbox || [])];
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
        alert(err.message);
      }
    });
  }

  function renderAll() {
    const ws = state.workspace;
    const env = ws.runtime_env || {};
    $("osBadge").textContent = env.in_docker ? `${env.os} (Docker)` : (env.os || "Local");
    const savedUser = localStorage.getItem("ct_user");
    if (savedUser) $("activeUserInput").value = savedUser;
    else if (env.default_user) $("activeUserInput").value = env.default_user;

    const redPapers = ws.papers.filter((p) => p.tlp === "TLP:RED").length;
    const redHyps = ws.hypotheses.filter((h) => h.tlp === "TLP:RED").length;
    $("tlpRedCount").textContent = String(redPapers + redHyps);
    $("vaultSummaryLine").textContent =
      `${ws.papers.length} papers · ${ws.claims.length} claims · ${ws.hypotheses.length} hypotheses · ${ws.maxims.length} maxims`;

    const errCount = ws.linter.summary.errors + ws.linter.summary.warnings;
    $("linterBadge").textContent = String(errCount);

    populateHypothesisFilter();
    renderConstellationGraph();
    if (!state.selectedNodeId && ws.hypotheses.length) {
      selectNode(ws.hypotheses[0].id);
    } else if (state.selectedNodeId) {
      selectNode(state.selectedNodeId);
    }
    renderACHView();
    renderLinterView();
    renderBenchmarksView();
    renderDMSView();
    renderRadarAndTrafficView();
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
     VIEW 1: HYPOTHESIS CONSTELLATION SVG GRAPH + INSPECTOR + TIMELINE
     ===================================================================== */
  function getFilteredGraph() {
    const g = state.workspace.graph;
    const nodeMap = new Map(g.nodes.map((n) => [n.id, n]));

    let visibleNodes = g.nodes.filter((n) => {
      if (!state.showCandidates && n.type === "claim" && n.status === "candidate") return false;
      if (state.tlpFilter !== "ALL" && n.tlp !== state.tlpFilter) return false;
      return true;
    });

    let visibleIds = new Set(visibleNodes.map((n) => n.id));
    let visibleEdges = g.edges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));

    if (state.focusHyp !== "ALL") {
      const keep = new Set([state.focusHyp]);
      // 1-hop claims & concepts, 2-hop cited papers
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
    return { nodes: visibleNodes, edges: visibleEdges, nodeMap };
  }

  function computeDeterministicLayout(nodes, edges, width, height) {
    const cx = width / 2;
    const cy = height / 2;
    const hyps = nodes.filter((n) => n.type === "hypothesis");
    const claims = nodes.filter((n) => n.type === "claim");
    const papers = nodes.filter((n) => n.type === "paper");
    const concepts = nodes.filter((n) => n.type === "concept");

    const placeRing = (arr, rx, ry, offsetAngle = 0) => {
      arr.forEach((n, i) => {
        if (state.nodePositions.has(n.id)) return;
        const angle = offsetAngle + (i / Math.max(1, arr.length)) * Math.PI * 2;
        state.nodePositions.set(n.id, {
          x: cx + Math.cos(angle) * rx,
          y: cy + Math.sin(angle) * ry,
        });
      });
    };

    placeRing(hyps, Math.min(130, width * 0.16), Math.min(100, height * 0.18), -Math.PI / 2);
    placeRing(claims, Math.min(265, width * 0.31), Math.min(185, height * 0.32), 0.25);
    placeRing(papers, Math.min(390, width * 0.43), Math.min(245, height * 0.42), 0.6);
    placeRing(concepts, Math.min(200, width * 0.24), Math.min(220, height * 0.37), 1.1);

    // Gentle force relaxation so linked nodes attract and unlinked nodes repel cleanly
    for (let iter = 0; iter < 55; iter++) {
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = state.nodePositions.get(nodes[i].id);
          const b = state.nodePositions.get(nodes[j].id);
          const dx = b.x - a.x || 0.1;
          const dy = b.y - a.y || 0.1;
          const dist = Math.hypot(dx, dy) || 1;
          if (dist < 105) {
            const push = ((105 - dist) / dist) * 0.18;
            a.x -= dx * push;
            a.y -= dy * push;
            b.x += dx * push;
            b.y += dy * push;
          }
        }
      }
      edges.forEach((e) => {
        const a = state.nodePositions.get(e.source);
        const b = state.nodePositions.get(e.target);
        if (!a || !b) return;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy) || 1;
        const targetDist = e.type === "cites" ? 130 : 155;
        const pull = ((dist - targetDist) / dist) * 0.04;
        a.x += dx * pull;
        a.y += dy * pull;
        b.x -= dx * pull;
        b.y -= dy * pull;
      });
      nodes.forEach((n) => {
        const p = state.nodePositions.get(n.id);
        p.x = Math.max(58, Math.min(width - 58, p.x));
        p.y = Math.max(44, Math.min(height - 56, p.y));
      });
    }
  }

  function renderConstellationGraph() {
    const svg = $("constellationSvg");
    const rect = svg.parentElement.getBoundingClientRect();
    const width = Math.max(680, rect.width || 880);
    const height = 580;
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const { nodes, edges } = getFilteredGraph();
    computeDeterministicLayout(nodes, edges, width, height);

    const edgeColor = (type) => {
      if (type === "supports") return "#059669";
      if (type === "contradicts") return "#dc2626";
      if (type === "cites") return "#94a3b8";
      return "#6366f1";
    };

    const nodeColor = (n) => {
      if (n.type === "hypothesis") {
        if (n.status === "supported") return "#059669";
        if (n.status === "contested") return "#d97706";
        if (n.status === "refuted") return "#dc2626";
        if (n.status === "untested") return "#7c3aed";
        return "#2563eb";
      }
      if (n.type === "claim") {
        if (n.metadata && n.metadata.verified === false && n.status === "approved") return "#dc2626";
        return n.status === "candidate" ? "#d97706" : "#2563eb";
      }
      if (n.type === "paper") return "#475569";
      return "#0d9488";
    };

    let markup = `
      <defs>
        <marker id="arrow-sup" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#059669" />
        </marker>
        <marker id="arrow-con" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#dc2626" />
        </marker>
        <marker id="arrow-mut" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8" />
        </marker>
      </defs>
    `;

    // Render edges
    edges.forEach((e) => {
      const a = state.nodePositions.get(e.source);
      const b = state.nodePositions.get(e.target);
      if (!a || !b) return;
      const stroke = edgeColor(e.type);
      const dash = e.type === "contradicts" ? 'stroke-dasharray="6 4"' : "";
      const marker =
        e.type === "supports"
          ? "url(#arrow-sup)"
          : e.type === "contradicts"
            ? "url(#arrow-con)"
            : "url(#arrow-mut)";
      const mx = (a.x + b.x) / 2;
      const my = (a.y + b.y) / 2;
      // Shorten endpoint slightly so arrowhead sits outside node border
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.hypot(dx, dy) || 1;
      const tx = b.x - (dx / dist) * 20;
      const ty = b.y - (dy / dist) * 20;

      markup += `<line x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${tx.toFixed(1)}" y2="${ty.toFixed(1)}"
        stroke="${stroke}" stroke-width="${e.type === "cites" ? 1.2 : 2.1}" stroke-opacity="0.72" ${dash} marker-end="${marker}" />`;
      if (e.type !== "cites") {
        markup += `<text x="${mx.toFixed(1)}" y="${(my - 4).toFixed(1)}" font-size="10" font-weight="600"
          fill="${stroke}" text-anchor="middle">${esc(e.type)}</text>`;
      }
    });

    // Render nodes
    nodes.forEach((n) => {
      const p = state.nodePositions.get(n.id);
      const fill = nodeColor(n);
      const selected = n.id === state.selectedNodeId;
      const ring = selected ? `stroke="#111827" stroke-width="3"` : `stroke="#ffffff" stroke-width="2"`;
      const radius = n.type === "hypothesis" ? 22 : n.type === "claim" ? 14 : 12;

      markup += `<g class="graph-node" data-node-id="${esc(n.id)}" transform="translate(${p.x.toFixed(1)}, ${p.y.toFixed(1)})" style="cursor:pointer;">`;
      if (n.type === "paper") {
        markup += `<rect x="-13" y="-13" width="26" height="26" rx="5" fill="${fill}" ${ring} />`;
      } else if (n.type === "concept") {
        markup += `<polygon points="0,-16 16,0 0,16 -16,0" fill="${fill}" ${ring} />`;
      } else {
        markup += `<circle r="${radius}" fill="${fill}" ${ring} />`;
      }
      if (n.tlp === "TLP:RED") {
        markup += `<circle r="${radius + 5}" fill="none" stroke="#dc2626" stroke-width="1.5" stroke-dasharray="3 2" />`;
      }
      markup += `<text y="4" font-size="${n.type === "hypothesis" ? 11 : 9}" font-weight="700" fill="#ffffff" text-anchor="middle">${esc(n.id.slice(0, 6))}</text>`;
      const shortLbl = n.label.length > 28 ? n.label.slice(0, 26) + "…" : n.label;
      markup += `<text y="${radius + 14}" font-size="11" font-weight="${n.type === "hypothesis" ? 700 : 500}" fill="currentColor" text-anchor="middle">${esc(shortLbl)}</text>`;
      markup += `</g>`;
    });

    svg.innerHTML = markup;
    svg.querySelectorAll(".graph-node").forEach((el) => {
      el.addEventListener("click", () => selectNode(el.dataset.nodeId));
    });
  }

  function selectNode(nodeId) {
    state.selectedNodeId = nodeId;
    renderConstellationGraph();

    const ws = state.workspace;
    const hyp = ws.hypotheses.find((h) => h.id === nodeId);
    const claim = ws.claims.find((c) => c.id === nodeId);
    const paper = ws.papers.find((p) => p.id === nodeId);
    const concept = ws.concepts.find((c) => c.id === nodeId);

    $("inspectorEmpty").classList.add("hidden");
    const box = $("inspectorContent");
    box.classList.remove("hidden");

    if (hyp) {
      box.innerHTML = renderHypothesisInspector(hyp);
      box.querySelectorAll("[data-inspect-claim]").forEach((el) => {
        el.addEventListener("click", () => openClaimProofModal(el.dataset.inspectClaim));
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
      box.innerHTML = `
        <span class="badge badge-info">Concept</span>
        <h3>${esc(concept.title)}</h3>
        <div class="quote-box">${esc(concept.body)}</div>
      `;
    }
  }

  function renderHypothesisInspector(hyp) {
    const ws = state.workspace;
    const hood = ws.neighborhoods[hyp.id];
    const t = hyp.toulmin;
    const tlpBadge = hyp.tlp === "TLP:RED" ? "badge-danger" : "badge-muted";
    const statusBadge =
      hyp.status === "supported"
        ? "badge-success"
        : hyp.status === "contested"
          ? "badge-warn"
          : hyp.status === "refuted"
            ? "badge-danger"
            : "badge-violet";

    const untestedAlert = !hyp.counter_evidence_checked
      ? `<div class="quote-box quote-bad"><strong>ECHO-CHAMBER WARNING:</strong> Never checked for counter-evidence — flagged <strong>UNTESTED</strong>.</div>`
      : "";

    const renderClaimCards = (arr, polarity) =>
      arr.length
        ? arr
            .map(
              (item) => `
          <div class="mini-link-item" data-inspect-claim="${esc(item.claim_id)}">
            <div style="display:flex;justify-content:space-between;gap:6px;">
              <strong>${esc(item.claim_id)} · ${esc(item.title)}</strong>
              <span class="badge ${polarity === "contradicts" ? "badge-danger" : "badge-success"}">${esc(item.source)} p.${esc(item.page)}</span>
            </div>
            <div class="muted" style="font-size:12px;margin-top:3px;">“${esc(item.quote.slice(0, 120))}${item.quote.length > 120 ? "…" : ""}”</div>
          </div>`
            )
            .join("")
        : `<div class="muted">None recorded.</div>`;

    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <span class="badge ${statusBadge}">${esc(hyp.status.toUpperCase())}</span>
        <span class="badge ${tlpBadge}">${esc(hyp.tlp)}</span>
        ${hyp.competing_group ? `<span class="badge badge-info">ACH: ${esc(hyp.competing_group)}</span>` : ""}
      </div>
      <h3 style="margin:8px 0 4px;">${esc(hyp.id)} · ${esc(hyp.title)}</h3>
      <p style="margin:0 0 10px;">${esc(hyp.statement)}</p>
      ${untestedAlert}

      <div class="section-label">Popper Falsification Criterion (Mandatory)</div>
      <div class="quote-box">${esc(hyp.falsification_criterion || "MISSING — Linter Error")}</div>

      <div class="section-label">Toulmin Argument Structure</div>
      <div class="toulmin-grid">
        <div class="toulmin-card span-2"><div class="toulmin-role">Claim (${esc(t.qualifier || "unqualified")})</div>${esc(t.claim)}</div>
        <div class="toulmin-card"><div class="toulmin-role">Warrant</div>${esc(t.warrant || "Missing")}</div>
        <div class="toulmin-card"><div class="toulmin-role">Backing</div>${esc(t.backing || "Missing")}</div>
        <div class="toulmin-card span-2"><div class="toulmin-role">Rebuttal / Defeater</div>${esc(t.rebuttal || "Missing")}</div>
      </div>

      <div class="section-label">Contradicting Evidence (${hood.contradicting.length})</div>
      ${renderClaimCards(hood.contradicting, "contradicts")}

      <div class="section-label">Supporting Evidence (${hood.supporting.length})</div>
      ${renderClaimCards(hood.supporting, "supports")}

      <div class="section-label">Unapproved Candidates (${hood.candidates.length})</div>
      ${renderClaimCards(hood.candidates, "candidate")}
    `;
  }

  function renderClaimInspector(c) {
    const vBadge = c.verified ? "badge-success" : "badge-danger";
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <span class="badge ${vBadge}">${esc(c.verification_status.toUpperCase())}</span>
        <span class="badge badge-muted">${esc(c.status)}</span>
        <span class="badge ${c.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(c.tlp)}</span>
      </div>
      <h3 style="margin:8px 0 4px;">${esc(c.id)} · ${esc(c.title)}</h3>
      <p>${esc(c.statement)}</p>
      <div class="section-label">Verbatim Quote (${esc(c.source)}, p. ${esc(c.page)})</div>
      <div class="quote-box ${c.verified ? "" : "quote-bad"}">${esc(c.quote)}</div>
      <div class="muted">${esc(c.verification_reason)}</div>
      ${
        c.quantity
          ? `<div class="section-label">Quantitative Measurement</div>
             <div class="mono">${esc(c.quantity)} = ${esc(c.value)} ± ${esc(c.uncertainty ?? 0)} ${esc(c.unit)}</div>`
          : ""
      }
      <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" id="openProofFromInspector">Open Source Proof Spotlight</button>
        ${!state.isSnapshot && c.status !== "approved" ? `<button class="btn btn-secondary btn-sm" data-set-claim-status="approved">Approve Claim</button>` : ""}
        ${!state.isSnapshot && c.status !== "rejected" ? `<button class="btn btn-ghost btn-sm" data-set-claim-status="rejected">Reject</button>` : ""}
      </div>
    `;
  }

  function renderPaperInspector(p) {
    return `
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <span class="badge badge-muted">OAIS AIP</span>
        <span class="badge ${p.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(p.tlp)}</span>
      </div>
      <h3 style="margin:8px 0 4px;">${esc(p.title)}</h3>
      <div class="muted">${esc(p.authors.join(", "))} (${esc(p.year)}) · ${esc(p.venue)}</div>
      <div class="section-label">Fixity &amp; Identifiers</div>
      <div class="mono">DOI/ID: ${esc(p.doi || p.arxiv_id || p.id)}<br/>SHA-256: ${esc(p.sha256.slice(0, 24))}…</div>
      <div class="section-label">Abstract</div>
      <p style="font-size:13px;">${esc(p.abstract)}</p>
      <div class="section-label">Archived Pages (${p.pages.length})</div>
      ${p.pages
        .map(
          (pg) => `<div class="toulmin-card" style="margin-bottom:6px;"><div class="toulmin-role">Page ${pg.page}</div>${esc(pg.text)}</div>`
        )
        .join("")}
    `;
  }

  function renderTimeline() {
    const entries = state.workspace.timeline.filter((e) => {
      if (state.focusHyp === "ALL") return true;
      return e.supports.includes(state.focusHyp) || e.contradicts.includes(state.focusHyp);
    });
    $("timelineContainer").innerHTML = entries.length
      ? entries
          .map(
            (e) => `
          <div class="timeline-item">
            <div class="timeline-year">${esc(e.year || "—")}</div>
            <div>
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                <strong>${esc(e.claim_id)} · ${esc(e.claim_title)}</strong>
                <span class="badge badge-muted">${esc(e.paper_id)} p.${esc(e.page)}</span>
                <span class="badge ${e.verified ? "badge-success" : "badge-danger"}">${e.verified ? "Verified" : "Unverified"}</span>
                ${e.supports.map((h) => `<span class="badge badge-success">+ ${esc(h)}</span>`).join("")}
                ${e.contradicts.map((h) => `<span class="badge badge-danger">− ${esc(h)}</span>`).join("")}
              </div>
              <div class="muted" style="margin-top:4px;">${esc(e.paper_title)}</div>
              <div class="quote-box">${esc(e.quote)}</div>
            </div>
          </div>`
          )
          .join("")
      : `<p class="muted">No chronological entries for this filter.</p>`;
  }

  /* =====================================================================
     VIEW 2: INTERACTIVE HEUER ACH MATRIX
     ===================================================================== */
  function renderACHView() {
    const ach = state.workspace.ach;
    const hyps = ach.hypotheses;
    const rows = ach.rows.filter((r) => {
      if (!state.achIncludeCandidates && r.status === "candidate") return false;
      return true;
    });

    // Recompute live counts considering any interactively masked rows
    const liveCounts = {};
    hyps.forEach((h) => (liveCounts[h.id] = { contradictions: 0, supports: 0 }));
    rows.forEach((r) => {
      if (state.achMaskedRows.has(r.claim_id)) return;
      if (r.status !== "approved" || !r.verified) return;
      hyps.forEach((h) => {
        if (r.cells[h.id] === "contradicts") liveCounts[h.id].contradictions++;
        if (r.cells[h.id] === "supports") liveCounts[h.id].supports++;
      });
    });

    const ranked = [...hyps].sort(
      (a, b) =>
        liveCounts[a.id].contradictions - liveCounts[b.id].contradictions ||
        liveCounts[b.id].supports - liveCounts[a.id].supports
    );

    const minContra = ranked.length ? liveCounts[ranked[0].id].contradictions : 0;
    $("achRankingStrip").innerHTML = ranked
      .map((h, idx) => {
        const c = liveCounts[h.id];
        const cls = c.contradictions > minContra ? "eliminated" : idx === 0 ? "leading" : "";
        return `
          <div class="ach-rank-card ${cls}">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${esc(h.id)} · ${esc(h.title)}</strong>
              <span class="badge ${c.contradictions === 0 ? "badge-success" : "badge-danger"}">${c.contradictions} contradictions</span>
            </div>
            <div class="muted" style="margin-top:4px;">
              +${c.supports} supporting · ${h.counter_evidence_checked ? "Counter-checked" : "UNTESTED"}
            </div>
          </div>`;
      })
      .join("");

    const headCols = hyps.map((h) => `<th>${esc(h.id)}<br/><span class="muted">${esc(h.title)}</span></th>`).join("");
    const bodyRows = rows
      .map((r) => {
        const masked = state.achMaskedRows.has(r.claim_id);
        const cellsHtml = hyps
          .map((h) => {
            const val = r.cells[h.id];
            const cls =
              val === "supports"
                ? "ach-supports"
                : val === "contradicts"
                  ? "ach-contradicts"
                  : "ach-neutral";
            const label =
              val === "supports" ? "+ consistent" : val === "contradicts" ? "− contradicts" : "0 neutral";
            return `<td><span class="ach-cell ${cls}" data-ach-claim="${esc(r.claim_id)}">${label}</span></td>`;
          })
          .join("");

        return `
          <tr style="${masked ? "opacity:0.42;" : ""}">
            <td>
              <label class="checkbox-inline">
                <input type="checkbox" data-mask-row="${esc(r.claim_id)}" ${masked ? "" : "checked"} />
                <strong>${esc(r.claim_id)}</strong>
              </label>
              <div>${esc(r.title)}</div>
              <div class="muted mono">${esc(r.citation)} · ${esc(r.status)} ${r.verified ? "✓" : "⚠ unverified"}</div>
              ${r.diagnostic ? `<span class="badge badge-info">Diagnostic</span>` : `<span class="badge badge-muted">Non-discriminating</span>`}
            </td>
            ${cellsHtml}
          </tr>`;
      })
      .join("");

    $("achTable").innerHTML = `<thead><tr><th>Evidence / Observation (Toggle for What-If)</th>${headCols}</tr></thead><tbody>${bodyRows}</tbody>`;
    $("achTable").querySelectorAll("[data-ach-claim]").forEach((el) => {
      el.addEventListener("click", () => openClaimProofModal(el.dataset.achClaim));
    });
    $("achTable").querySelectorAll("[data-mask-row]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const cid = chk.dataset.maskRow;
        if (chk.checked) state.achMaskedRows.delete(cid);
        else state.achMaskedRows.add(cid);
        renderACHView();
      });
    });
  }

  /* =====================================================================
     VIEW 3: KNOWLEDGE LINTER & MEASUREMENT INTERVAL PLOTS
     ===================================================================== */
  function renderLinterView() {
    const l = state.workspace.linter;
    const s = l.summary;
    $("linterKpiGrid").innerHTML = `
      <div class="kpi-card"><div class="kpi-lbl">Epistemic Health Score</div><div class="kpi-val" style="color:${l.healthy ? "var(--good)" : "var(--bad)"}">${s.errors === 0 ? l.score : l.score}/100</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Blocking Errors</div><div class="kpi-val" style="color:var(--bad)">${s.errors}</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Warnings (Echo / Units)</div><div class="kpi-val" style="color:var(--warn)">${s.warnings}</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Pending Candidates</div><div class="kpi-val" style="color:var(--accent)">${s.info}</div></div>
    `;
    renderIntervalPlots();
    renderLinterIssues();
  }

  function renderIntervalPlots() {
    const groups = state.workspace.linter.quantity_intervals || {};
    const keys = Object.keys(groups);
    if (!keys.length) {
      $("intervalPlotsContainer").innerHTML = `<p class="muted">No quantitative claims with units recorded.</p>`;
      return;
    }

    $("intervalPlotsContainer").innerHTML = keys
      .map((qty) => {
        const g = groups[qty];
        const ms = g.measurements;
        const lows = ms.map((m) => (m.low === null ? m.canonical_value : m.low));
        const highs = ms.map((m) => (m.high === null ? m.canonical_value : m.high));
        const minV = Math.min(...lows);
        const maxV = Math.max(...highs);
        const span = maxV - minV || Math.abs(maxV) * 0.2 || 1;
        const pad = span * 0.14;
        const x0 = minV - pad;
        const x1 = maxV + pad;
        const toPct = (v) => ((v - x0) / (x1 - x0)) * 100;

        const bars = ms
          .map((m) => {
            const lo = m.low === null ? m.canonical_value : m.low;
            const hi = m.high === null ? m.canonical_value : m.high;
            const left = toPct(lo);
            const width = Math.max(1.8, toPct(hi) - left);
            const color = g.compatible ? "var(--good)" : "var(--bad)";
            return `
              <div style="margin:8px 0;">
                <div style="display:flex;justify-content:space-between;font-size:12px;">
                  <strong>${esc(m.claim_id)} (${esc(m.source)})</strong>
                  <span class="mono">${esc(m.raw_value)} ± ${esc(m.raw_uncertainty)} ${esc(m.raw_unit)}</span>
                </div>
                <div style="position:relative;height:14px;background:var(--bg-sunken);border-radius:7px;margin-top:4px;">
                  <div style="position:absolute;left:${left.toFixed(1)}%;width:${width.toFixed(1)}%;height:14px;background:${color};border-radius:7px;opacity:0.85;"></div>
                </div>
              </div>`;
          })
          .join("");

        return `
          <div class="interval-group">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${esc(qty)}</strong>
              <span class="badge ${g.compatible ? "badge-success" : "badge-danger"}">
                ${g.compatible ? "Consistent (" + esc(g.dimensions.join(", ")) + ")" : "CONFLICT DETECTED"}
              </span>
            </div>
            ${bars}
          </div>`;
      })
      .join("");
  }

  function renderLinterIssues() {
    const issues = state.workspace.linter.issues.filter(
      (i) => state.linterSeverity === "ALL" || i.severity === state.linterSeverity
    );
    $("linterIssuesList").innerHTML = issues.length
      ? issues
          .map(
            (i) => `
          <div class="issue-item sev-${esc(i.severity)}" data-jump-node="${esc(i.target_id)}">
            <div style="display:flex;justify-content:space-between;gap:6px;">
              <strong class="mono">${esc(i.code)}</strong>
              <span class="badge ${i.severity === "error" ? "badge-danger" : i.severity === "warning" ? "badge-warn" : "badge-info"}">${esc(i.category)}</span>
            </div>
            <div style="margin-top:4px;">${esc(i.message)}</div>
            <div class="muted mono" style="margin-top:2px;">Target: ${esc(i.target_id)}</div>
          </div>`
          )
          .join("")
      : `<p class="muted">No linter findings in this filter.</p>`;

    $("linterIssuesList").querySelectorAll("[data-jump-node]").forEach((el) => {
      el.addEventListener("click", () => {
        const tid = el.dataset.jumpNode;
        if (state.workspace.graph.nodes.some((n) => n.id === tid)) {
          document.querySelector('[data-view="constellation"]').click();
          selectNode(tid);
        }
      });
    });
  }

  /* =====================================================================
     VIEW 4: MODEL BENCHMARK OBSERVATORY + SHARED LAB ECONOMIST
     ===================================================================== */
  function renderBenchmarksView() {
    const bm = state.workspace.benchmarks;
    const sel = $("ollamaModelSelect");
    const installed = (bm.ollama_models || []).filter(
      (m) => !(m.capabilities || []).includes("embedding") || (m.capabilities || []).includes("completion")
    );
    const prevVal = sel.value;
    sel.innerHTML = installed.length
      ? installed.map((m) => `<option value="${esc(m.name)}">${esc(m.name)} (${m.size_gb} GB)</option>`).join("")
      : `<option value="">No local Ollama chat model detected</option>`;
    if (prevVal && installed.some((m) => m.name === prevVal)) sel.value = prevVal;
    else if (installed.some((m) => m.name === "qwen4:35b-a3b")) sel.value = "qwen4:35b-a3b";

    renderBenchmarkRadarChart(bm.reference_profiles);
    renderBenchmarkScatterChart(bm.reference_profiles);
    renderModelProfiles(bm.reference_profiles);
    renderLabEconomistSimulator();
    renderLiveBenchmarkRuns();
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
    const colors = {
      "qwen4:35b-a3b": "#2563eb",
      "edge-small-7b": "#d97706",
      "frontier-cloud": "#7c3aed",
      "hybrid-claimthinking-mesh": "#059669",
    };

    const cx = 230, cy = 180, rMax = 122;
    let svg = "";
    [0.25, 0.5, 0.75, 1.0].forEach((lvl) => {
      const pts = axes
        .map((_, idx) => {
          const ang = -Math.PI / 2 + (idx / axes.length) * Math.PI * 2;
          return `${(cx + Math.cos(ang) * rMax * lvl).toFixed(1)},${(cy + Math.sin(ang) * rMax * lvl).toFixed(1)}`;
        })
        .join(" ");
      svg += `<polygon points="${pts}" fill="none" stroke="currentColor" stroke-opacity="0.16" />`;
    });

    axes.forEach((ax, idx) => {
      const ang = -Math.PI / 2 + (idx / axes.length) * Math.PI * 2;
      const x = cx + Math.cos(ang) * rMax;
      const y = cy + Math.sin(ang) * rMax;
      const lx = cx + Math.cos(ang) * (rMax + 24);
      const ly = cy + Math.sin(ang) * (rMax + 20);
      svg += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="currentColor" stroke-opacity="0.2" />`;
      svg += `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" font-size="11" font-weight="600" fill="currentColor" text-anchor="middle">${esc(ax.label)}</text>`;
    });

    profiles.forEach((p) => {
      const col = colors[p.id] || "#2563eb";
      const pts = axes
        .map((ax, idx) => {
          const val = p.scores[ax.key] || 0;
          const ang = -Math.PI / 2 + (idx / axes.length) * Math.PI * 2;
          return `${(cx + Math.cos(ang) * rMax * val).toFixed(1)},${(cy + Math.sin(ang) * rMax * val).toFixed(1)}`;
        })
        .join(" ");
      svg += `<polygon points="${pts}" fill="${col}" fill-opacity="0.14" stroke="${col}" stroke-width="2.2" />`;
    });

    $("benchmarkRadarSvg").innerHTML = svg;
    $("radarLegend").innerHTML = profiles
      .map((p) => `<span class="leg-item"><span class="swatch" style="background:${colors[p.id]}"></span>${esc(p.label)}</span>`)
      .join("");
  }

  function renderBenchmarkScatterChart(profiles) {
    const padL = 56, padB = 45, w = 460, h = 320;
    const plotW = w - padL - 25, plotH = h - padB - 25;
    let svg = `
      <line x1="${padL}" y1="20" x2="${padL}" y2="${h - padB}" stroke="currentColor" stroke-opacity="0.4" />
      <line x1="${padL}" y1="${h - padB}" x2="${w - 20}" y2="${h - padB}" stroke="currentColor" stroke-opacity="0.4" />
      <text x="${padL + plotW / 2}" y="${h - 10}" font-size="11" fill="currentColor" text-anchor="middle">Marginal Cloud Cost (EUR / 1M Tokens)</text>
      <text x="16" y="${20 + plotH / 2}" font-size="11" fill="currentColor" text-anchor="middle" transform="rotate(-90 16 ${20 + plotH / 2})">Avg Epistemic Reliability</text>
    `;
    const cols = {
      "qwen4:35b-a3b": "#2563eb",
      "edge-small-7b": "#d97706",
      "frontier-cloud": "#7c3aed",
      "hybrid-claimthinking-mesh": "#059669",
    };

    profiles.forEach((p) => {
      const vals = Object.values(p.scores);
      const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
      const cost = p.marginal_cost_eur_per_1m_tokens;
      const x = padL + Math.min(1, cost / 14) * plotW;
      const y = 20 + (1 - avg) * plotH;
      const c = cols[p.id] || "#2563eb";
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="8" fill="${c}" fill-opacity="0.85" stroke="#fff" stroke-width="2" />`;
      const align = x > w - 130 ? "end" : "start";
      const dx = x > w - 130 ? -12 : 12;
      svg += `<text x="${(x + dx).toFixed(1)}" y="${(y + 4).toFixed(1)}" font-size="11" font-weight="600" fill="currentColor" text-anchor="${align}">${esc(p.id)} (${Math.round(avg * 100)}%)</text>`;
    });
    $("benchmarkScatterSvg").innerHTML = svg;
  }

  function renderModelProfiles(profiles) {
    $("modelProfilesContainer").innerHTML = profiles
      .map(
        (p) => `
      <div class="profile-card">
        <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
          <strong>${esc(p.label)}</strong>
          <span class="badge badge-muted">${esc(p.origin)}</span>
        </div>
        <div class="muted">${esc(p.active_params)} · ${esc(p.privacy)} · €${p.marginal_cost_eur_per_1m_tokens}/1M tok</div>
        <div class="profile-cols">
          <div><strong style="color:var(--good);">Strengths</strong><ul>${p.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
          <div><strong style="color:var(--warn);">Limitations</strong><ul>${p.limitations.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>
        </div>
      </div>`
      )
      .join("");
  }

  function renderLabEconomistSimulator() {
    const res = Number($("simResRange").value);
    const papers = Number($("simPapersRange").value);
    const tlpPct = Number($("simTlpRange").value);
    $("simResVal").textContent = String(res);
    $("simPapersVal").textContent = String(papers);
    $("simTlpVal").textContent = `${tlpPct}%`;

    const total = res * papers;
    const redPapers = Math.round(total * (tlpPct / 100));
    const pubPapers = total - redPapers;
    const localHandled = redPapers + Math.round(pubPapers * 0.85);
    const escalated = total - localHandled;
    const naiveCost = res * 100;
    const hybridCost = 100;
    const savings = Math.max(0, naiveCost - hybridCost);
    const perPerson = (hybridCost / res).toFixed(2);

    $("simResultsBox").innerHTML = `
      <div class="kpi-card"><div class="kpi-lbl">Naive Cloud Seats</div><div class="kpi-val" style="color:var(--bad)">€${naiveCost}/mo</div><div class="muted">Leaks ${redPapers} TLP:RED drafts</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Hybrid Pooled Seat</div><div class="kpi-val" style="color:var(--good)">€${hybridCost}/mo</div><div class="muted">€${perPerson} / researcher (saves €${savings})</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Local qwen4:35b-a3b Load</div><div class="kpi-val">${localHandled} papers</div><div class="muted">${redPapers} strictly air-gapped</div></div>
      <div class="kpi-card"><div class="kpi-lbl">Frontier Escalations</div><div class="kpi-val">${escalated} tasks</div><div class="muted">Hardest 15% public tasks only</div></div>
    `;
  }

  function renderLiveBenchmarkRuns() {
    const runs = state.workspace.benchmarks.saved_local_runs || [];
    if (!runs.length) {
      $("liveBenchmarkResults").innerHTML = `<p class="muted">No live local Ollama runs recorded yet. Select an installed model above and click <strong>Run Live Local Benchmark</strong>.</p>`;
      return;
    }
    $("liveBenchmarkResults").innerHTML = runs
      .map(
        (r) => `
      <div class="profile-card" style="margin-bottom:10px;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
          <strong>${esc(r.model)} · ${r.passed_cases}/${r.total_cases} Passed (${Math.round(r.overall_score * 100)}%)</strong>
          <span class="badge badge-success">${esc(r.origin)} · ${r.avg_tokens_per_sec} tok/s · ${(r.total_latency_ms / 1000).toFixed(1)}s</span>
        </div>
        <div class="table-scroll" style="margin-top:8px;">
          <table class="data-table">
            <thead><tr><th>Case</th><th>Dimension</th><th>Result</th><th>Latency</th><th>Detail</th></tr></thead>
            <tbody>
              ${r.cases
                .map(
                  (c) => `
                <tr>
                  <td class="mono">${esc(c.case_id)}</td>
                  <td>${esc(c.title)}</td>
                  <td><span class="badge ${c.passed ? "badge-success" : "badge-danger"}">${c.passed ? "PASS" : "FAIL"} (${c.score})</span></td>
                  <td class="mono">${c.latency_ms} ms</td>
                  <td>${esc(c.detail)}</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>`
      )
      .join("");
  }

  /* =====================================================================
     VIEW 5: EVIDENCE-BACKED SEARCH + MAXIM COUNTER-PROBE + DMS TABLE
     ===================================================================== */
  async function runSearchUI() {
    const q = $("searchQueryInput").value.trim();
    const probe = $("counterProbeToggle").checked;
    if (state.isSnapshot) {
      const tokens = q.toLowerCase().split(/\s+/).filter((t) => t.length >= 2);
      const scoreText = (txt, isEmpirical, useMaxims) => {
        const low = txt.toLowerCase();
        const hits = tokens.filter((t) => low.includes(t)).length;
        let sc = tokens.length ? hits / tokens.length : 0;
        if (useMaxims && isEmpirical && sc > 0) sc += 0.08;
        return Number(sc.toFixed(3));
      };
      const runClient = (useMaxims) => {
        const hits = [];
        state.workspace.claims.forEach((c) => {
          const sc = scoreText(`${c.title} ${c.statement} ${c.quote}`, c.kind === "empirical", useMaxims);
          if (sc >= 0.25) {
            hits.push({
              doc_id: c.id,
              citation_key: c.source,
              page: c.page,
              quote: c.quote,
              verified: c.verified,
              score: sc,
            });
          }
        });
        hits.sort((a, b) => b.score - a.score);
        return hits;
      };
      const withM = runClient(true);
      const withoutM = runClient(false);
      const resPayload = {
        search: {
          found: withM.length > 0,
          evidenced_hits: withM.filter((h) => h.verified),
          unverified_hits: withM.filter((h) => !h.verified),
          synthesis: withM.length
            ? `Client-side snapshot search matched ${withM.filter((h) => h.verified).length} verified claim(s).`
            : "Nothing found above the evidence threshold.",
        },
        counter_probe: probe
          ? {
              order_changed: JSON.stringify(withM.map((x) => x.doc_id)) !== JSON.stringify(withoutM.map((x) => x.doc_id)),
              with_maxims_top: withM.slice(0, 5).map((x) => ({ id: x.doc_id, citation: `${x.citation_key} p.${x.page}`, score: x.score })),
              without_maxims_top: withoutM.slice(0, 5).map((x) => ({ id: x.doc_id, citation: `${x.citation_key} p.${x.page}`, score: x.score })),
            }
          : null,
      };
      renderSearchPayload(resPayload);
      return;
    }

    const user = encodeURIComponent($("activeUserInput").value.trim() || "researcher");
    const res = await apiGet(`/api/search?q=${encodeURIComponent(q)}&probe=${probe ? "1" : "0"}&user=${user}`);
    if (res.collab_audit) {
      state.workspace.collab_audit = res.collab_audit;
      renderCollabPanels();
    }
    renderSearchPayload(res);
  }

  function renderSearchPayload(res) {
    const r = res.search;
    const renderHits = (arr) =>
      arr.length
        ? arr
            .map(
              (h) => `
          <div class="mini-link-item">
            <div style="display:flex;justify-content:space-between;gap:6px;">
              <strong>${esc(h.doc_id)} · ${esc(h.citation_key)} p.${esc(h.page)}</strong>
              <span class="badge ${h.verified ? "badge-success" : "badge-danger"}">${h.verified ? "VERIFIED" : "UNVERIFIED"} (${h.score})</span>
            </div>
            <div class="quote-box ${h.verified ? "" : "quote-bad"}">${esc(h.quote)}</div>
          </div>`
            )
            .join("")
        : `<div class="quote-box">Nothing found above the evidence threshold.</div>`;

    let html = `
      <div class="two-col-grid">
        <div>
          <div class="section-label">Verified Evidence</div>
          ${renderHits(r.evidenced_hits)}
        </div>
        <div>
          <div class="section-label">Deterministic Synthesis (Separated from Proof)</div>
          <div class="quote-box">${esc(r.synthesis)}</div>
          ${r.unverified_hits.length ? `<div class="section-label">Flagged Unverified</div>${renderHits(r.unverified_hits)}` : ""}
        </div>
      </div>
    `;
    if (res.counter_probe) {
      const cp = res.counter_probe;
      html += `
        <div class="section-label">Maxim Counter-Probe (${cp.order_changed ? "Maxims shifted ranking!" : "Ranking invariant across maxims"})</div>
        <div class="search-split">
          <div class="toulmin-card"><div class="toulmin-role">With Maxims</div>${cp.with_maxims_top.map((x) => `<div>${esc(x.id)} (${esc(x.citation)}) — ${x.score}</div>`).join("") || "None"}</div>
          <div class="toulmin-card"><div class="toulmin-role">Without Maxims</div>${cp.without_maxims_top.map((x) => `<div>${esc(x.id)} (${esc(x.citation)}) — ${x.score}</div>`).join("") || "None"}</div>
        </div>
      `;
    }
    $("searchResultsContainer").innerHTML = html;
  }

  function renderDMSView() {
    const stores = state.workspace.store_capabilities || {};
    if ($("storeStatusBadge") && stores.active_vector_backend) {
      $("storeStatusBadge").textContent = `${stores.active_fts_backend} · ${stores.active_vector_backend} · ${stores.active_nosql_backend}`;
    }
    const tl = state.workspace.thematic_links || { paper_links: [], hypothesis_affinities: [] };
    if ($("thematicLinksBox")) {
      const pLinks = (tl.paper_links || []).slice(0, 6).map(
        (l) => `<div class="mini-link-item"><strong>${esc(l.source)} ↔ ${esc(l.target)}</strong> <span class="badge badge-info">sim ${l.score}</span><div class="muted">Shared terms: ${esc((l.shared_terms || []).join(", "))}</div></div>`
      ).join("") || `<div class="muted">No cross-paper links above threshold.</div>`;
      const hLinks = (tl.hypothesis_affinities || []).slice(0, 6).map(
        (a) => `<div class="mini-link-item"><strong>${esc(a.paper_id)} → ${esc(a.hypothesis_id)}</strong> <span class="badge ${a.already_linked_via_claim ? "badge-success" : "badge-warn"}">${a.already_linked_via_claim ? "Linked by Claim" : "Suggested Match"} (${a.score})</span><div class="muted">Terms: ${esc((a.shared_terms || []).join(", "))}</div></div>`
      ).join("") || `<div class="muted">No affinities computed.</div>`;
      $("thematicLinksBox").innerHTML = `
        <div><div class="section-label">Cross-Document Thematic Links (${(tl.paper_links || []).length})</div>${pLinks}</div>
        <div><div class="section-label">Paper ↔ Hypothesis Affinities (${(tl.hypothesis_affinities || []).length})</div>${hLinks}</div>
      `;
    }

    const manifest = state.workspace.dms_manifest || [];
    $("dmsTable").innerHTML = `
      <thead><tr><th>Citekey</th><th>Title &amp; Authors</th><th>Year</th><th>TLP Boundary</th><th>OAIS Stage</th><th>SHA-256 Fixity</th></tr></thead>
      <tbody>
        ${manifest
          .map(
            (m) => `
          <tr>
            <td class="mono"><strong>${esc(m.record_id)}</strong></td>
            <td><strong>${esc(m.title)}</strong><div class="muted">${esc(m.creators.join(", "))} · ${esc(m.identifier)}</div></td>
            <td class="mono">${esc(m.year)}</td>
            <td><span class="badge ${m.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(m.tlp)}</span></td>
            <td><span class="badge badge-info">${esc(m.oais_stage)} (${m.pages}p)</span></td>
            <td class="mono">${esc(m.sha256.slice(0, 14))}…</td>
          </tr>`
          )
          .join("")}
      </tbody>
    `;
  }

  /* =====================================================================
     VIEW 6: POTENTIAL RADAR, AGENT TRAFFIC LIGHT & ECOSYSTEM BRIDGES
     ===================================================================== */
  function renderRadarAndTrafficView() {
    const radar = state.workspace.radar;
    $("potentialRadarList").innerHTML = radar.opportunities
      .map(
        (op) => `
      <div class="radar-card">
        <div style="display:flex;justify-content:space-between;gap:8px;">
          <strong>${esc(op.id)} · ${esc(op.problem)}</strong>
          <span class="badge badge-info">Fit ${Math.round(op.composite_score * 100)}%</span>
        </div>
        <div class="muted" style="margin:4px 0;">
          <strong>Verifier:</strong> ${esc(op.criteria.machine_verifier)} ·
          <strong>Effort:</strong> ${op.criteria.effort_weeks} wk(s) ·
          <strong>Experts:</strong> ${esc(op.criteria.experts.join(", "))}
        </div>
        <div class="quote-box"><strong>Smallest Verifiable Contribution:</strong> ${esc(op.smallest_verifiable_contribution)}</div>
      </div>`
      )
      .join("");

    renderTrafficLightSimulator();

    $("ecosystemBridgesBox").innerHTML = `
      <div class="eco-card">
        <div style="display:flex;justify-content:space-between;"><strong>Peacethinking.ai Connector</strong><span class="badge badge-info">Modular REST</span></div>
        <p class="muted">Enriches non-confidential (<code>TLP:CLEAR</code>/<code>GREEN</code>) argument structures with Peacethinking's 5-dimension Toulmin coach, rhetorical integrity detector, and EU AI Act provenance verification.</p>
        <div class="mono">POST /api/v1/analyze/argument-strength<br/>POST /api/v1/analyze/rhetorical-integrity<br/>POST /api/v1/provenance/verify</div>
      </div>
      <div class="eco-card">
        <div style="display:flex;justify-content:space-between;"><strong>Quotethinking Connector</strong><span class="badge badge-info">Optional Adapter</span></div>
        <p class="muted">Cross-verifies public historical or policy quotations against Quotethinking's verified quote corpus and links thesis/antithesis/synthesis debate frames.</p>
        <div class="mono">GET /api/v1/verify?text=…&amp;author=…<br/>GET /api/v1/quotes?query=…<br/>GET /api/v1/debates/{slug}</div>
      </div>
    `;

    renderCollabPanels();
  }

  function renderCollabPanels() {
    const ws = state.workspace;
    const targetSel = $("wbTargetSelect");
    const prevTarget = targetSel.value;
    const optsHtml = `<option value="general">General Research</option>` +
      ws.hypotheses.map((h) => `<option value="${esc(h.id)}">${esc(h.id)} · ${esc(h.title)}</option>`).join("");
    targetSel.innerHTML = optsHtml;
    if (prevTarget) targetSel.value = prevTarget;
    if ($("inboxTargetSelect")) {
      const prevInboxTgt = $("inboxTargetSelect").value;
      $("inboxTargetSelect").innerHTML = optsHtml;
      if (prevInboxTgt) $("inboxTargetSelect").value = prevInboxTgt;
    }

    const tasks = ws.mcp_inbox || [];
    if ($("inboxTasksList")) {
      $("inboxTasksList").innerHTML = tasks.length
        ? tasks.map((t) => `
          <div class="issue-item sev-${t.status === "completed" ? "info" : "warning"}">
            <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
              <strong>${esc(t.id)} · ${esc(t.title)}</strong>
              <div style="display:flex;gap:4px;">
                <span class="badge badge-muted">${esc(t.execution_mode)}</span>
                <span class="badge ${t.status === "completed" ? "badge-success" : "badge-warn"}">${esc(t.status)}</span>
              </div>
            </div>
            <div style="margin-top:4px;">${esc(t.prompt)}</div>
            ${t.result ? `<div class="quote-box" style="margin-top:6px;"><strong>Completed by ${esc(t.completed_by)}:</strong>\n${esc(t.result.text)}</div>` : `<div class="muted" style="font-size:12px;margin-top:4px;">${esc(t.handoff_instruction)}</div>`}
            ${!state.isSnapshot && t.status === "pending" ? `<div style="margin-top:6px;"><button class="btn btn-secondary btn-sm" data-run-local-task="${esc(t.id)}">Run via Local Ollama (qwen4:35b-a3b)</button></div>` : ""}
          </div>
        `).join("")
        : `<p class="muted">No tasks queued yet. Queue an analysis task for your own Claude Code / Antigravity subscription session via MCP, or run it on local Ollama.</p>`;

      $("inboxTasksList").querySelectorAll("[data-run-local-task]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          btn.textContent = "Running on local Ollama…";
          try {
            const res = await apiPost("/api/inbox/run-local", { task_id: btn.dataset.runLocalTask, model: "qwen4:35b-a3b" });
            state.workspace.mcp_inbox = res.tasks;
            renderCollabPanels();
          } catch (err) {
            btn.disabled = false;
            btn.textContent = `Error: ${err.message}`;
          }
        });
      });
    }

    const notes = ws.whiteboard || [];
    $("whiteboardList").innerHTML = notes.length
      ? notes.map((n) => `
        <div class="issue-item sev-${n.note_type === "challenge" ? "error" : n.note_type === "question" ? "warning" : "info"}">
          <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <strong>${esc(n.researcher)} · <span class="mono">${esc(n.target_id)}</span></strong>
            <span class="badge badge-muted">${esc(n.note_type)} · ${esc(n.os_platform)}</span>
          </div>
          <div style="margin-top:4px;">${esc(n.text)}</div>
        </div>
      `).join("")
      : `<p class="muted">No whiteboard notes posted yet. Add an observation or challenge above to collaborate across machines.</p>`;

    const audit = ws.collab_audit || { total_events: 0, by_researcher: [], recent_events: [], access_modes: {} };
    const modes = audit.access_modes || {};
    $("accessPolicyBox").innerHTML = Object.entries(modes).map(([key, info]) => `
      <div class="profile-card">
        <div style="display:flex;justify-content:space-between;gap:6px;">
          <strong class="mono">${esc(key)}</strong>
          <span class="badge ${info.legal_tos ? (info.tlp_red_safe ? "badge-success" : "badge-info") : "badge-danger"}">
            ${info.legal_tos ? (info.multi_user_safe ? "Legal Multi-User" : "Single-User Only") : "ToS Risk / Blocked"}
          </span>
        </div>
        <div class="muted" style="font-size:12px;">${esc(info.summary)}</div>
      </div>
    `).join("");

    const rows = audit.recent_events || [];
    $("collabAuditBox").innerHTML = rows.length
      ? `
        <table class="data-table">
          <thead><tr><th>Researcher</th><th>OS</th><th>Action</th><th>Model</th><th>Prompt / Summary</th></tr></thead>
          <tbody>
            ${rows.slice(0, 12).map((ev) => `
              <tr>
                <td><strong>${esc(ev.researcher)}</strong></td>
                <td class="mono">${esc(ev.os_platform)}</td>
                <td class="mono">${esc(ev.action)}</td>
                <td class="mono">${esc(ev.model_id)}</td>
                <td>${esc(ev.prompt_summary)}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      `
      : `<p class="muted">No researcher prompt events logged yet in this session.</p>`;
  }

  function renderTrafficLightSimulator() {
    const n = Number($("tlItemsRange").value);
    const tlp = $("tlTlpSelect").value;
    const verifier = $("tlVerifierCheck").checked;
    const frontier = $("tlFrontierCheck").checked;
    $("tlItemsVal").textContent = String(n);

    let level = "GREEN";
    let mode = "Single Agent";
    let blocked = "";
    if (n > 15) {
      level = "RED";
      mode = "Agent Fleet";
      if (!verifier) blocked = "HARD BLOCK: Agent Fleets without a machine verifier are prohibited.";
    } else if (n > 3) {
      level = "AMBER";
      mode = "Orchestrated Sub-Agents (Upfront approval required)";
    }

    const model =
      tlp !== "TLP:CLEAR"
        ? "ollama:qwen4:35b-a3b (LOCAL ONLY — Cloud blocked by TLP Privacy Firewall)"
        : frontier
          ? "shared-seat:claude-frontier (TLP:CLEAR eligible)"
          : "ollama:qwen4:35b-a3b (Local-first default)";

    const out = $("trafficLightOutput");
    out.className = `traffic-output traffic-${level}`;
    out.innerHTML = `
      <div><strong>${level} · ${mode}</strong></div>
      <div style="margin-top:4px;"><strong>Selected Model:</strong> <span class="mono">${esc(model)}</span></div>
      ${blocked ? `<div style="margin-top:6px;color:var(--bad);font-weight:700;">${esc(blocked)}</div>` : ""}
    `;
  }

  /* =====================================================================
     SOURCE PROOF SPOTLIGHT MODAL
     ===================================================================== */
  function openClaimProofModal(claimId) {
    const c = state.workspace.claims.find((x) => x.id === claimId);
    if (!c) return;
    const paper = state.workspace.papers.find((p) => p.id === c.source);
    const pageObj = paper ? paper.pages.find((pg) => pg.page === c.page) : null;
    let pageHtml = pageObj ? esc(pageObj.text) : "Source page not found.";
    if (pageObj && c.verified) {
      const idx = pageObj.text.indexOf(c.quote);
      if (idx !== -1) {
        pageHtml =
          esc(pageObj.text.slice(0, idx)) +
          `<mark>${esc(pageObj.text.slice(idx, idx + c.quote.length))}</mark>` +
          esc(pageObj.text.slice(idx + c.quote.length));
      }
    }

    openModal(
      `Source Proof Spotlight — ${c.id}`,
      `
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
          <span class="badge ${c.verified ? "badge-success" : "badge-danger"}">${esc(c.verification_status.toUpperCase())}</span>
          <span class="badge badge-muted">${esc(c.source)} · Page ${esc(c.page)}</span>
          <span class="badge ${c.tlp === "TLP:RED" ? "badge-danger" : "badge-muted"}">${esc(c.tlp)}</span>
        </div>
        <p><strong>Claim:</strong> ${esc(c.statement)}</p>
        <div class="section-label">Cited Verbatim Quote</div>
        <div class="quote-box ${c.verified ? "" : "quote-bad"}">${esc(c.quote)}</div>
        <div class="muted">${esc(c.verification_reason)}</div>
        <div class="section-label">Archived Source Page Text</div>
        <div class="quote-box">${pageHtml}</div>
      `
    );
  }

  function openModal(title, html) {
    $("modalTitle").textContent = title;
    $("modalBody").innerHTML = html;
    $("modalBackdrop").classList.remove("hidden");
  }

  function closeModal() {
    $("modalBackdrop").classList.add("hidden");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
