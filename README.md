<p align="left">
  <img src="docs/assets/claimthinking-logo.svg" alt="Claimthinking Black Hole & Discovery Star Logo" width="56" height="56" />
</p>

# Claimthinking

> **Every hypothesis, tested on every page.** Test ideas against your papers, check quotes word for word, and use local AI in the Studio on your computer.
>
> Who combines research into new findings: large AI companies, or research groups themselves? Claimthinking is built so research groups can do it, with local AI and cloud AI as they choose ([why](docs/PHILOSOPHY.md)).

**Local-first open-source epistemic research workbench** combining integrated Mozilla `PDF.js` source reading, competing-hypothesis testing (`ACH` + Popper falsification + Consequence Graphs), deterministic citation/unit verification, and strict anti-scooping privacy (`TLP:RED`).

Claimthinking empowers researchers who want strict scientific verification, interactive hypothesis navigation, and control over who sees unpublished ideas: nothing leaves the computer without their decision, and the app always shows where it goes ("anti-scooping" via Traffic Light Protocol confidentiality boundaries + local open-weight models like `qwen4:35b-a3b`).

---

## Core Capabilities

1. **Interactive Visualization Studio (`claimthinking serve` & Standalone HTML Export):**
   - **Hypothesis Constellation & Chronological Lineage:** Force-directed epistemic graph with Toulmin structural breakdowns, Popper falsification criteria, untested echo-chamber alerts, and clickable verbatim **Source Proof Spotlights**.
   - **Interactive Heuer ACH Matrix:** Evaluates competing hypotheses primarily by **fewest hard contradictions**, with row diagnosticity badges and live what-if masking.
   - **Deterministic Knowledge Linter & Measurement Interval Clash Plots:** Detects tampered/paraphrased quotes, missing falsification criteria, SHACL rule errors, SI unit mismatches, disjoint measurement intervals, and `TLP:RED` confidentiality leaks without AI.
   - **Local vs. Frontier/Edge Benchmark Observatory & Shared Lab Simulator:** Live Ollama benchmark harness (`qwen4:35b-a3b`, etc.) vs. curated reference baselines, plus an economical lab calculator showing how a group pools one €100/mo frontier seat safely.
   - **Evidence-Backed Search & Maxim Counter-Probe:** Search by words (SQLite FTS5) and by meaning, across languages, with a small model on this computer (Ollama, `paraphrase-multilingual`), separating **Verified Evidence** from **Synthesis**, with zero-guess threshold refusal and side-by-side "With vs. Without Maxims" ranking comparison.
   - **Potential Radar, Agent Traffic Light & Optional Ecosystem Bridges:** Ranks open problems across 5 cited criteria and provides TLP-guarded REST adapters for **Peacethinking** and **Quotethinking**.

2. **DMS Standards Compliance:**
   - **ISO 15489** audit logs & record integrity · **OAIS** SIP/AIP/DIP lifecycle · **Dublin Core** metadata · **BibTeX / CSL-JSON / RIS / Zotero** read-only snapshots · **W3C PROV-O** provenance · **W3C SHACL** graph constraints · **TLP:RED / AMBER / GREEN / CLEAR** privacy firewall.

3. **Full Modular MCP Server (`claimthinking mcp`):**
   - Pure JSON-RPC 2.0 over `stdio` exposing tools, resources, and prompts for Antigravity, Claude Code, Cursor, and local agents.
   - A connected program reads public items only and is told how many were left out, until you allow more for it under Settings.

---

## Quick Start (Windows, Linux, macOS & Docker)

> **New here? Work fully offline, with a local AI, in about 20 minutes:** [`docs/OFFLINE_GUIDE.md`](docs/OFFLINE_GUIDE.md) (and why that matters for unpublished research).
>
> Three ways to run it (your computer, your own server, Vercel) and what each may hold: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

### Option A: Native Python (Windows / macOS / Linux, Python ≥ 3.9)

```bash
# Run deterministic test suite (macOS / Linux)
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Windows PowerShell
$env:PYTHONPATH="src"; python -m unittest discover -s tests -v

# Launch the studio on your own research folder (~/Claimthinking, created on first start)
PYTHONPATH=src python3 -m claimthinking serve

# ...or look at the example project (uploads there sit in this Git working tree: never commit them)
PYTHONPATH=src python3 -m claimthinking --vault examples/exoplanet_vault serve

# Run the deterministic Knowledge Linter (on the example project)
PYTHONPATH=src python3 -m claimthinking --vault examples/exoplanet_vault lint

# Evaluate the ACH Matrix
PYTHONPATH=src python3 -m claimthinking --vault examples/exoplanet_vault ach

# Export a zero-server standalone HTML snapshot
PYTHONPATH=src python3 -m claimthinking --vault examples/exoplanet_vault export-html --out snapshot.html

# Run a live epistemic benchmark against local Ollama (e.g. qwen4:35b-a3b)
PYTHONPATH=src python3 -m claimthinking bench --model qwen4:35b-a3b
```

### Option B: Docker Compose (Identical Across Windows, macOS & Linux)

```bash
# Run Claimthinking Studio on ~/Claimthinking (or CLAIMTHINKING_VAULT), bridging to host Ollama.
# Published on 127.0.0.1 only; reach a server through an SSH tunnel (docs/DEPLOYMENT.md).
docker compose up --build

# Or start Claimthinking + an isolated Ollama container together
docker compose --profile with-ollama up --build
```

### Option C: Zero-Backend Public Demo on Vercel (`dist-vercel/`)

```bash
# Build the static single-file demo locally, from committed files only (needs a Git checkout)
PYTHONPATH=src python3 scripts/build_vercel_demo.py
# Vercel uploads only dist-vercel/ and vercel.json (.vercelignore); it builds nothing itself.

# Note: vercel.json disables automatic deploys on git push ("deploymentEnabled": false).
# Deploy only when explicitly desired via Vercel CLI (`vercel --prod`) or manual dashboard Redeploy.
# For real vaults containing confidential notes, strip TLP:RED artifacts:
CLAIMTHINKING_EXCLUDE_TLP_RED=1 PYTHONPATH=src python3 scripts/build_vercel_demo.py
```

### Multi-Researcher Collaboration (ToS-Safe & Attributable)

Claimthinking does **not** proxy or bypass single-user subscription licenses (such as sharing a personal Claude Max seat via a shared VM). Instead, researchers across Windows, macOS, and Linux collaborate legally through:
1. **Shared Local Model Cluster (`local_ollama_cluster`)** — e.g. `qwen4:35b-a3b` on lab hardware (€0/month). A cluster is another computer: it gets public items (`TLP:CLEAR`) only, until a researcher allows more for a project. Private items (`TLP:RED`) stay on your own computer until then.
2. **Official API-Key Pool (`official_api_key_pool`)** — pay-per-token team API usage for `TLP:CLEAR` escalations, with per-researcher attribution and prompt logging in `.claimthinking/collab_audit.jsonl`.
3. **Multiplayer Epistemic Whiteboard** — attributed hypothesis notes and challenges inside the Visualization Studio.

---

## Documentation & Governance

- Agent Rules: [`AGENTS.md`](AGENTS.md), one file for every agent ([`CLAUDE.md`](CLAUDE.md) and [`GEMINI.md`](GEMINI.md) import it, [`.cursorrules`](.cursorrules) points to it)
- Idea & Prompt Log: [`docs/IDEA_LOG.md`](docs/IDEA_LOG.md)
- Feature Progress Tracker: [`docs/FEATURES.md`](docs/FEATURES.md)
- English Guide Translation (`paper-bibliothek.pdf`): [`docs/source-guide/research-system-guide.en.md`](docs/source-guide/research-system-guide.en.md)
- Proposal Gap Review, DMS Spec & Market Strategy: [`docs/PROPOSAL_REVIEW_AND_STRATEGY.md`](docs/PROPOSAL_REVIEW_AND_STRATEGY.md)

## Repository & Authors

- **GitHub:** [github.com/sommeralex/claimthinking](https://github.com/sommeralex/claimthinking)
- **Alexander Sommer** (Architect and Developer) — [LinkedIn (`sommeralex`)](https://www.linkedin.com/in/sommeralex/)
- **Matthias Frenzl** (Research Concept & Physics Domain) — [LinkedIn (`matthiasfrenzl`)](https://www.linkedin.com/in/matthiasfrenzl/)

## License

MIT License — see [`LICENSE`](LICENSE).
