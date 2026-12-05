# Claimthinking — Feature Progress Tracker

> Single source of truth for major capabilities, implementation status, module locations, and verification evidence. Updated continuously per [`AGENTS.md`](../AGENTS.md).
>
> **Status Legend:** `planned` · `in_progress` · `built_local` · `verified` · `released`

---

| ID | Feature | Module(s) | Status | Verification / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **CT-001** | Agent Rules, English Documentation Standard, Idea Log & Feature Tracker | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `docs/IDEA_LOG.md`, `docs/FEATURES.md` | `verified` | Rules synchronized identically across all agent entrypoints. |
| **CT-002** | Complete English Translation of `paper-bibliothek.pdf` (All 20 Pages) | `docs/source-guide/research-system-guide.en.md` | `verified` | Full faithful translation of Sections 1–11, glossary, 23 questions, starter prompt, and appendix. |
| **CT-003** | Proposal Gap Review (Matthias / PDF vs. Core Hypothesis), DMS Spec & Market Differentiation | `docs/PROPOSAL_REVIEW_AND_STRATEGY.md` | `verified` | Evaluates PDF alignment, TLP anti-scooping model, €100/mo shared pool economics, competitor matrix, and *thinking bridges. |
| **CT-004** | DMS Vault & Ingestion Engine (ISO 15489 / OAIS / Dublin Core / BibTeX / CSL-JSON / RIS / Zotero RO / LaTeX / PDF / Mojibake Repair / TLP) | `src/claimthinking/dms.py`, `src/claimthinking/connectors/literature.py` | `verified` | Tested via `test_dms_and_verifier.py` (ingestion, audit log, BibTeX/CSL-JSON/RIS, Zotero read-only snapshot). |
| **CT-005** | Hybrid Search & Deterministic Verbatim Quote Verifier | `src/claimthinking/search.py`, `src/claimthinking/verifier.py` | `verified` | SQLite FTS5 + pluggable embeddings + line-break/hyphenation-aware verbatim proof + zero-hit refusal tested. |
| **CT-006** | Epistemic Knowledge Graph, Toulmin Model, Popper Falsification & Heuer ACH Matrix | `src/claimthinking/graph.py` | `verified` | Obsidian-compatible Markdown/YAML vault, neighborhood & chronology queries, ACH ranking by fewest contradictions. |
| **CT-007** | Deterministic Knowledge Linter (SHACL Graph Rules, SI Units & Uncertainties, Numeric Contradiction Solver, TLP Firewall) | `src/claimthinking/linter.py`, `src/claimthinking/units.py` | `verified` | Catches quote tampering, missing falsification, untested echo risks, SI dimension clashes, interval contradictions, and TLP leaks. |
| **CT-008** | Interactive Visualization Studio & Standalone HTML Snapshot Exporter | `src/claimthinking/viz/ui/`, `src/claimthinking/viz/exporter.py`, `src/claimthinking/server.py` | `built_local` | `node --check app.js`, HTTP API/HTML endpoints, and snapshot exporter verified; live Chrome DevTools inspection pending Chrome remote debugging setup. |
| **CT-009** | Modular MCP Server (JSON-RPC 2.0 over stdio: Tools, Resources, Prompts) | `src/claimthinking/mcp_server.py` | `verified` | Verified via unit tests + full `claimthinking mcp` subprocess JSON-RPC roundtrip (`test_end_to_end_cli.py`). |
| **CT-010** | Local vs. Frontier/Edge Epistemic Benchmark Suite, Agent Traffic Light & Shared Lab Economics | `src/claimthinking/benchmark.py`, `src/claimthinking/agents.py` | `verified` | Unit/grader tests pass + live Ollama benchmark executed on `qwen4:35b-a3b` (4/6 passed, 36.6 tok/s). |
| **CT-011** | Optional Peacethinking & Quotethinking API Connectors | `src/claimthinking/connectors/peacethinking.py`, `src/claimthinking/connectors/quotethinking.py` | `verified` | TLP privacy gate (`TLP:RED`/`AMBER` blocked outbound) verified in `test_agents_mcp_and_server.py`. |
| **CT-012** | Exoplanet Research Demo Vault & Automated Test Suite | `examples/exoplanet_vault/`, `tests/` | `verified` | Deterministic unit & integration tests passing. |
| **CT-013** | Multi-Researcher Prompt Audit Ledger, ToS Access Policy & Epistemic Whiteboard | `src/claimthinking/collab.py`, `src/claimthinking/viz/ui/`, `src/claimthinking/mcp_server.py` | `verified` | Tracks researcher, OS, model, TLP, and ToS-safe access mode (`local_ollama_cluster`, `official_api_key_pool`, blocks `shared_personal_vm_seat`). |
| **CT-014** | Cross-Platform Windows/Linux/macOS Compatibility & Docker Packaging | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | `built_local` | Cross-OS Python compatibility verified locally on macOS; Docker manifests authored (live `docker build` not executed in this turn). |
| **CT-015** | Vercel Static Demo Build & TLP-Safe Public Snapshot Mode | `vercel.json`, `scripts/build_vercel_demo.py`, `src/claimthinking/server.py`, `src/claimthinking/viz/ui/app.js` | `verified` | Tested `build_vercel_demo.py`, `exclude_tlp_red=True` filtering, and client-side search/counter-probe/whiteboard sandbox. |
