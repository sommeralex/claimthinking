# Claimthinking Architecture

> Modular, local-first, standards-compliant epistemic research architecture.

---

## 1. Layered Design

1. **Plain-Text Source of Truth (`vault/`)**
   - `papers/*.md`: OAIS Archival Information Packages (AIPs) with YAML frontmatter (Dublin Core metadata, SHA-256 fixity, TLP classification) and page-indexed canonical text (`## Page N`).
   - `claims/*.md`: Atomic assertions with verbatim quote, page locator, W3C PROV-O approval fields, optional numeric measurement (`quantity`, `value`, `uncertainty`, `unit`), and Obsidian `[[ID]]` relation links.
   - `hypotheses/*.md`: Competing or standalone hypotheses with mandatory Popper `falsification_criterion`, structured Toulmin fields (`claim`, `grounds`, `warrant`, `backing`, `qualifier`, `rebuttal`), and explicit `counter_evidence_checked` state.
   - `concepts/*.md` & `maxims.md`: Domain glossary concepts and methodological maxims separated strictly from truth claims.

2. **Disposable Rebuildable Index (`.claimthinking/index.sqlite`)**
   - SQLite FTS5 word index, always complete and independent of any AI, + one vector per passage (about 400 characters) from a local embedding model, storing `embedding_model` with version per vector (`meaning.py`). No model, or an Ollama address on another computer: search by words only, and the page says why.
   - Completely disposable: `SearchIndex.rebuild()` regenerates all indices deterministically from plain-text files.

3. **Deterministic Verification & Linter Plane (Zero AI)**
   - `verifier.py`: Line-break/hyphenation/mojibake-normalized exact substring and page locator matching.
   - `units.py`: SI dimensional compatibility + normalized `[low, high]` interval overlap checking.
   - `linter.py`: SHACL-compatible graph constraint checks, Popper falsification rules, anti-echo-chamber `UNTESTED` checks, numeric interval clash detection, and TLP downgrade leak detection.
   - `open_questions.py`: finds where a new hypothesis is missing (clashing numbers, quotes on both sides, unconnected quotes that share a phrase, support from one document) and hands the quoted basis to `synthesis.py`.

4. **Model Routing, Agent Traffic Light & Epistemic Benchmarking**
   - `agents.py`: Traffic Light (`GREEN` single agent / `AMBER` bounded sub-agents / `RED` agent fleet requiring deterministic verifier + spend cap), TLP Privacy Firewall routing (`TLP:RED` forced local), and shared €100/mo frontier seat economics simulator.
   - `benchmark.py`: 5-task deterministic-graded Epistemic Benchmark Suite runnable live against local Ollama models (e.g., `qwen4:35b-a3b`) and plotted alongside curated reference profiles.

5. **Interoperability & Visualization Interfaces**
   - `mcp_server.py`: Pure JSON-RPC 2.0 MCP server over `stdio` (`tools/list`, `tools/call`, `resources/list`, `resources/read`, `prompts/list`, `prompts/get`).
   - `server.py` + `viz/ui/` + `viz/exporter.py`: Live HTTP server (`claimthinking serve`) and zero-server standalone HTML snapshot exporter (`claimthinking export-html`).
   - `connectors/`: Modular TLP-guarded adapters for `Peacethinking`, `Quotethinking`, DOI content negotiation, arXiv Atom API, and read-only Zotero `zotero.sqlite` snapshots.
