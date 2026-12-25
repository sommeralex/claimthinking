# Decision Intelligence, Business & Scientific Positioning Plan

Status: approved strategy & roadmap, 2026-12-25 (owner request). Backlog: `CT-B103` to `CT-B115` in [`FEATURES.md`](FEATURES.md) §6. Companions: [`POSITIONING_AND_INTEGRATIONS.md`](POSITIONING_AND_INTEGRATIONS.md), [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md), [`PHILOSOPHY.md`](PHILOSOPHY.md).

**Transparency & reliability note.** Details on the December 2026 AI announcements (OpenAI Voyager / GPT-Ada, Mistral Discovery / Mistral 5 Flash & Nano, Mistral Vibe), Austrian/German corporate-law citations (Business Judgment Rule), the EU AI Act Art. 50 timeline, and the Austrian Public Procurement Act (BVergG 2026) were reviewed via web search on 2026-12-25. Legal references are planning context only — Claimthinking supports structured *documentation* and never constitutes legal advice. Have qualified counsel review public compliance claims before marketing or enterprise deployment.

---

## 1. Ecosystem Architecture: Is Claimthinking a Subset of Peacethinking?

**Short answer:** Commercially **yes** (an intentionally rational, non-threatening entry product); architecturally **no** (an intersection with a distinct deterministic proof core).

```
┌────────────────────────────────────────────────────────────────────────────┐
│                         SHARED ECOSYSTEM CORE                              │
│  • Layer-1 method catalog (MIT) & wording rules (rules/language/)          │
│  • Pure math & decision engines (mcda, gameTheory, socialChoice, bayesian, │
│    fairness, fairDivision, calibration, timeSeries, survival) synced via   │
│    language-neutral JSON test fixtures                                     │
│  • Unified Processing-Place bar & TLP privacy model (CT-B54, CT-B84)       │
│  • Bidirectional case exchange format (ct-pt-case-v1)                      │
└───────────────────┬────────────────────────────────────┬───────────────────┘
                    │                                    │
   ┌────────────────▼─────────────────┐ ┌────────────────▼───────────────────┐
   │          CLAIMTHINKING           │ │           PEACETHINKING            │
   │  "The rational verification core"│ │  "The human-systemic conflict &    │
   │                                  │ │           dialogue core"           │
   │ • Facts, models & numbers only   │ │ • Emotions, psychology & values    │
   │ • Deterministic PDF/page quote   │ │ • Manipulation / DARVO /           │
   │   check (SHA-256, OAIS, ISO15489)│ │   gaslighting & rhetoric analysis  │
   │ • Popper falsification & ACH     │ │ • Mediation & dialog routing       │
   │ • CBA/KNR, MCDA, game theory,    │ │   (CORA Layer 2)                   │
   │   econometrics, BJR audit trail  │ │ • Safety-first & group dynamics    │
   │ • TLP:RED local-only by default  │ │ • Escalation target when rational  │
   │ • Offline HTML review packages   │ │   models hit human/political walls │
   └──────────────────────────────────┘ └────────────────────────────────────┘
```

### Why this separation works commercially in DACH
- **Peacethinking** can trigger executive resistance (*"We don't have a therapy or conflict problem — we want rational decisions"*).
- **Claimthinking** acts as a **rational entry point**: 100% factual, number- and source-grounded, audit-ready, and free of psychological labels in the UI.
- **Natural hand-off:** When sensitivity or incentive analysis in Claimthinking reveals that a deadlock is *not* about missing data but about misaligned human interests or entrenched positions, Claimthinking offers a **TLP-guarded migration of the case to Peacethinking** — and negotiated options from Peacethinking can migrate back to Claimthinking for contract, cost, and source verification.

---

## 2. Four-Perspective Organizational Analysis

Why do real-world corporate decisions fail — often being swept under the rug, steered by self-interest, or used to weaken subordinates? Designing a product that becomes a "no-brainer" requires satisfying four distinct perspectives at once.

### 2.1 Psychologist (Cognitive & Organizational Defenses)
- **Failure modes:** Confirmation bias, sunk-cost fallacy, groupthink, HiPPO (*Highest Paid Person's Opinion*), and **pseudo-rationality** (tweaking Excel weights after seeing bids so the boss's favorite wins).
- **Product requirements:**
  1. **Criteria & Weight Lock (Preregistration):** Criteria and weights are frozen with a timestamp *before* options are scored. Every post-hoc change remains visible in version history (e.g., *"Price weight changed from 20% to 45% after bids arrived"*).
  2. **Asynchronous, decoupled reviews (building on [`reviews.py`](../src/claimthinking/reviews.py)):** Domain experts evaluate options *before* seeing executive opinions, preventing anchoring and peer pressure.
  3. **Neutral, artifact-focused wording:** The tool never accuses a person (*"You are biased"*); it flags verifiable artifacts (*"Assumption A-04 has no source; a +8% shift in Criterion K2 flips the ranking"*).

### 2.2 Game Theorist (Mechanism Design Against Abuse of Power)
- **Failure modes:** Classic **Principal-Agent misalignment**. Managers benefit from opacity: shelving uncomfortable decisions costs them nothing, risks are pushed down to staff, and oral warnings can later be denied.
- **Why naive transparency tools fail:** They expose good actors without imposing costs on blockers.
- **Product requirements (incentive-compatible mechanism design):**
  1. **Decision Debt Timer ("Under-the-Rug" Tracker):** Every open decision carries an owner, due date, and estimated **weekly cost of delay**. Deferral is allowed, but only with a **mandatory recorded reason** kept in history.
  2. **Tamper-Evident Dissenting Opinions:** Staff objections linked to verified quotes (page + SHA-256) remain permanently embedded in the decision snapshot. A manager may **override** an objection — but only with an explicit `override_reason` and personal assumption of risk, eliminating *"Nobody told me."*
  3. **Rational Stakeholder Payoff & Veto Matrix:** Models utility, cost, risk, and veto power per actor/department *without psychological framing* (e.g., *"Option B maximizes Department KPI X while generating negative corporate NPV — Principal-Agent distortion"*).
  4. **Forecast Calibration (Brier Score):** Tracks predicted probabilities against realized outcomes over time, objectively rewarding accuracy over confident storytelling.

### 2.3 Strategic Power Politician (Adoption Reality in Hierarchies)
- **Failure modes:** No CEO buys software marketed *"to stop bad bosses"*, and no board accepts a naive "glass house" exposing M&A or restructuring drafts to every employee.
- **Product requirements:**
  1. **TLP as tiered governance visibility:** `TLP:RED` (board / deal team, local air-gap), `TLP:AMBER` (department / audit committee), `TLP:GREEN` (company-wide), `TLP:CLEAR` (supervisory board, auditors, public tenders).
  2. **Shield upwards, filter downwards:** Executives adopt Claimthinking because it exposes polished but unsourced middle-management slide decks downwards while making executive decisions defensible upwards.

### 2.4 Executive Board / CFO / Supervisory Board (Austria / DACH / EU Buying Triggers)
Hard regulatory and liability levers that unlock budget immediately in Austria, Germany, and Switzerland:

1. **Business Judgment Rule (BJR):**
   - **Austria:** § 84 Abs. 1a AktG (joint-stock companies) and § 25 Abs. 1a GmbHG (limited liability companies).
   - **Germany:** § 93 Abs. 1 S. 2 AktG.
   - In liability disputes the **burden of proof rests on the director**. Safe-harbour protection requires proving a structured process: (a) adequate information basis, (b) consideration of alternatives and worst-case risks, (c) absence of extraneous/personal interests, and (d) acting in the corporate interest. Recording **dissenting opinions** (§ 84 Abs. 2 AktG) protects individual board members from joint liability.
   - **Product lever:** 1-click export of a **BJR-oriented Board Decision Dossier (HTML/PDF + SHA-256 archive)** with an automated completeness linter. *(Disclaimer: supports documentation; not legal advice.)*
2. **EU AI Act Art. 50 (enforced since 2026-08-02) & Art. 4 / ISO/IEC 42001:**
   - Auditable separation of **verified source evidence** vs. **AI synthesis**, machine-readable provenance, model/processing-place logging, and human-oversight records.
3. **Austrian Public Procurement Act (BVergG 2026, effective 2026-03-01):**
   - Best-bidder evaluations (*Bestbieterprinzip* / *Nutzwertanalyse*) require audit-proof traceability directly into tender PDFs.
4. **GDPR, Works Council (*Betriebsrat*) Compatibility & EU Data Sovereignty:**
   - Runs 100% locally or on-premises (Ollama with Mistral 5 Nano/Flash, Qwen4, etc.) — no mandatory US cloud, no individual employee surveillance/performance scoring.

---

## 3. Market Analysis (Austria / DACH / EU, December 2026)

| Category | Representative Players | Core Strength | Blind Spot (= Claimthinking's Niche) |
| :--- | :--- | :--- | :--- |
| **Frontier AI Science & Assistants** | OpenAI Voyager (GPT-Ada), Mistral Discovery (Mistral 5 Flash/Nano), Mistral Vibe, Denario, NotebookLM, Elicit | Strong reasoning, synthesis, simulation, code generation | Probabilistic (no deterministic quote check), no decision audit trail, no BJR/BVergG governance, no per-item TLP transport firewall |
| **DACH Board Portals** | Sherpany, Brainloop, Diligent | Secure meeting packets, board voting, encrypted distribution | Manage *finished PDFs* only — verify no quotes/numbers, run no CBA/MCDA/game theory, expose no pseudo-rationality. *(Complementary export targets!)* |
| **Decision Intelligence / MCDA SaaS** | Cloverpop, TransparentChoice (AHP), 1000minds (MCDM), Decision Lens | Criteria weighting, portfolio ranking, cloud decision logs | No PDF page-level proof check, no local-first AI + TLP firewall, no game theory/econometrics, rarely tailored to DACH BJR/BVergG, typically cloud SaaS (US/NZ) |
| **Process & Rule Engines (DACH)** | Camunda (DMN), ACTICO, n8n | High-volume repeatable operational rules & automation | Not designed for one-off strategic, investment, or research decisions under epistemic uncertainty |
| **Everyday Corporate Stack** | Excel + PowerPoint + Confluence/Notion | Ubiquitous and flexible | Silent formula/weight manipulation, numbers detached from sources, deferred decisions vanish in mail threads |

### Positioning Statement
> **For research, strategy, and executive teams in Austria, DACH, and the EU making high-stakes decisions under uncertainty:**
> Claimthinking is the **local-sovereign, evidence-grounded decision and hypothesis workbench** that combines **deterministic source verification (down to the PDF page)** with a **rational modeling toolkit (CBA, MCDA, game theory, econometrics, ACH)** and **BJR-/EU-AI-Act-ready decision documentation**.

### Recommended Entry Wedges (Ordered by Urgency & Willingness to Pay)
1. **Mid-market boards, holding companies & executive teams (AT/DE/CH):** BJR-oriented investment & strategic decision dossiers without cloud exposure (sales channel: corporate counsel, auditors, M&A advisors, supervisory board members).
2. **Public procurement & funding agencies (Austria / BVergG 2026):** Audit-proof best-bidder *Nutzwertanalyse* linked directly to bidder PDFs.
3. **R&D teams, universities & deep-tech labs (EU):** Local hypothesis & evidence workbench (`TLP:RED`) upgraded by open-weight models (Mistral 5 Nano/Flash, Qwen4).
4. **Complex personal decisions (local, free entry wedge):** Property purchase, career moves, startup decisions, second medical opinions — 100% private on the user's laptop.

---

## 4. Rational Decision Model Toolkit & Reuse From Peacethinking

Peacethinking (`peacethinking.ai`) already contains **9 pure, database-free TypeScript mathematical modules** under `app/lib/math/` plus a financial-modeling skeleton under `app/lib/financial-model/`.

### 4.1 Modules Reused From Peacethinking (Shared-Fixture Contract)

| Peacethinking Module | Algorithms Included | Claimthinking Use Case (Business & Research) | Phase |
| :--- | :--- | :--- | :--- |
| `app/lib/math/mcda.ts` | TOPSIS, Pareto frontier, sensitivity analysis, concordance | Multi-criteria *Nutzwertanalyse* combining monetary & non-monetary criteria; exact tipping-point sensitivity | P1 (`CT-B104`) |
| `app/lib/financial-model/` | `assumptions.ts`, `scenarios.ts`, `segments.ts` | Evidence-linked assumptions register + Best/Base/Worst scenarios | P1 (`CT-B105`) |
| `app/lib/math/gameTheory.ts` | Nash Bargaining, Kalai-Smorodinsky, BATNA/ZOPA, Prisoner's Dilemma, Stag Hunt, Chicken Game, Repeated Games | Negotiations, supplier/partner strategy, Principal-Agent deadlock analysis | P2 (`CT-B108`) |
| `app/lib/math/fairness.ts` & `fairDivision.ts` | Shapley values, Maximin, Gini, Envy-Freeness, Adjusted Winner, Knaster Sealed Bids | Objective budget/resource allocation, coalition contribution scoring, fair splits | P2 (`CT-B108`) |
| `app/lib/math/socialChoice.ts` | Condorcet, IRV, Approval, Weighted Voting | Committee/board voting resistant to tactical distortion; cycle detection | P2 (`CT-B109`) |
| `app/lib/math/bayesian.ts` & `calibration.ts` | Beta posterior, hierarchical shrinkage, ECE, Platt scaling, Brier decomposition | Evidence-driven belief updates + long-term decision-maker forecast calibration | P2 (`CT-B109`) |
| `app/lib/math/timeSeries.ts` & `survival.ts` | Change-point detection, exponential smoothing, Kaplan-Meier, Log-Rank, hazard rate | KPI regime shifts, churn/project survival analysis | P3 (optional) |
| `toolkit-registry.ts` (rational Layer-1 only) | `game-theory`, `mathematical`, `argumentation` (excluding emotional/manipulation categories) | Extend `src/claimthinking/method_catalog/` with deterministic project triggers (avoiding Peacethinking A9 drift) | P1–P2 |

**Synchronization rule (consistent with [`METHOD_TOOLKIT_PLAN.md`](METHOD_TOOLKIT_PLAN.md)):** Do not copy code blindly without a contract. Define **language-neutral JSON test fixtures** (inputs → expected numerical outputs within tolerance) executed by both Peacethinking's TypeScript tests and Claimthinking's Python implementations under `src/claimthinking/decision_models/`.

### 4.2 New Rational Modules Specific to Claimthinking
1. **Evidence-Linked Cost-Benefit Analysis (CBA / KNR, `CT-B105`):**
   - Strictly separates **monetary** metrics (one-off/recurring costs, TCO, NPV, IRR, payback period with `[low, base, high]` intervals reusing [`units.py`](../src/claimthinking/units.py)) from **non-monetary** criteria (strategic fit, risk, compliance, time saved, CO₂ — evaluated via MCDA/Pareto instead of arbitrary euro conversions).
   - Source-verification status per figure (`verified quote`, `attributed estimate`, `unverified`); warns automatically when key figures lack evidence.
   - Local Tornado chart and deterministic-seed Monte-Carlo sensitivity (< 100 ms).
2. **Econometrics & Causal-Inference Light (`CT-B112`):**
   - Reference-Class Forecasting (base-rate / historical cost & schedule overrun check against optimism bias).
   - DAG confounder check (linking with `causal-diagram.json` and wording rule `L3` overclaim detection).
   - Optional permissive (`scipy` / `statsmodels`, BSD-3-Clause) calculators: multiple regression & elasticities, Difference-in-Differences (DiD), and sample-size/power checks.
3. **Principal-Agent Matrix & BJR Completeness Linter (`CT-B106`, `CT-B108`):**
   - Deterministic pre-decision rules: `BJR-NO-ALTERNATIVES`, `BJR-UNVERIFIED-KEY-FIGURE`, `BJR-NO-WORST-CASE`, `BJR-CONFLICT-OF-INTEREST-UNDECLARED`, `BJR-UNANSWERED-DISSENT`.

---

## 5. Bidirectional Case Migration (`ct-pt-case-v1`)

An open JSON schema (with optional ZIP bundle containing approved PDF excerpts) enabling seamless movement between Claimthinking and Peacethinking:

- **Payload fields:** `case_meta` (id, title, TLP level, timestamp, SHA-256), `options[]` (hypotheses in CT / options in PT), `criteria[]` (with lock status and weights), `evidence_refs[]` (verified quotes/hashes only), `stakeholders[]` (roles & payoffs, pseudonymizable), `open_objections[]` (dissenting opinions), `model_results[]` (MCDA, CBA, game theory), `provenance` (source app, version, recorded transfer decision).
- **CT → PT (escalation on human/political deadlock):** Triggered when the incentive matrix flags a severe Principal-Agent conflict, voting hits a Condorcet cycle, or documented objections are repeatedly overridden. Runs through a local Peacethinking instance (`CT-B82`) or explicit recorded approval (`CT-B84`), with optional pseudonymization.
- **PT → CT (grounding negotiated options):** Imports options and factual disputes produced during mediation as testable hypotheses/criteria in Claimthinking for contract, cost, and primary-source verification.

---

## 6. UI, Layout & Process Adaptation (One Design, Three Lenses)

Keep the existing 6-step workflow (`index.html`) and [`UI_GUIDELINES.md`](UI_GUIDELINES.md) design system intact. Introduce per-project **Domain Lenses** (`research` | `business` | `personal`) that adapt terminology, default templates, and Step 6's top summary card without duplicating the app:

| Step | Research Lens | Business Lens | Personal Lens |
| :--- | :--- | :--- | :--- |
| **1** | Collect & Read | Documents & Data | Info & Documents |
| **2** | Hypotheses | Options & Goals | My Options |
| **3** | Evidence Map | Impact & Proof Map | Overview |
| **4** | Check | Fact & Model Check | Sanity Check |
| **5** | Challenge & Team | Objections & Board | Counterarguments & Advice |
| **6** | Decide | Decision & Record (BJR) | Decision |

- **Step 6 (`view-decide`) Executive-First Upgrade:** Above the fold shows recommended option + tipping-point indicator, cost-benefit corridor (NPV/TCO vs. utility score), BJR/audit checklist traffic light, Decision Debt status, and primary actions (*Record decision & dossier*, *Export Board PDF/HTML*, *Hand off to Peacethinking* inside `<details>`). Detailed tables (CBA, MCDA sensitivity slider, incentive matrix, dissenting opinions, proof chain) sit inside progressive-disclosure tabs/accordions.
- **5 Built-in Start Templates:** (1) Investment & Make-or-Buy (BJR AT/DE), (2) Vendor / Software Selection & Procurement (MCDA / BVergG 2026), (3) Strategy / Location / Org Decision (incentives & voting), (4) Scientific Hypothesis Testing (existing default), (5) Complex Personal Decision (simplified, 100% local).
- **Localization (`CT-B113`):** The repository stays English-only (`AGENTS.md §1.1`), while a localized **DE (AT/DE/CH) / EN** UI language pack serves DACH executives, works councils, and public buyers.

---

## 7. Prioritized Implementation Roadmap (`CT-B103..CT-B115`)

Ordered by impact for users (`AGENTS.md §6.1`): first the smallest buyable, defensible rational decision core, then anti-politics/game theory, then econometrics & Peacethinking migration, then enterprise rollout.

- **Phase 1 — The "No-Brainer" Rational Core (`P1`):**
  1. `CT-B103`: Project lenses (`research` / `business` / `personal`), 5 templates, and fictional Austrian BJR demo vault.
  2. `CT-B104`: Deterministic MCDA engine (Nutzwertanalyse, TOPSIS, Pareto, tipping-point sensitivity) + timestamped criteria/weight lock, synced with Peacethinking `mcda.ts`.
  3. `CT-B105`: Evidence-linked CBA/KNR (monetary NPV/IRR/TCO/payback intervals separate from non-monetary MCDA, verification warnings, Tornado/Monte-Carlo).
  4. `CT-B106`: Executive Board Decision Dossier (`view-decide` upgrade): BJR linter (AT/DE), EU AI Act Art. 50 provenance block, Dissenting Opinions, conflict-of-interest record, 1-click HTML/PDF export + SHA-256 snapshot.
  5. `CT-B107`: Decision Debt & "under-the-rug" tracker (owner, deadline, weekly delay cost, mandatory deferral/`override_reason`).
- **Phase 2 — Game Theory, Governance & Local Model Refresh (`P2`):**
  6. `CT-B108`: Game theory & Principal-Agent module (`gameTheory`, `fairness`, `fairDivision` fixtures + stakeholder payoff/veto matrix).
  7. `CT-B109`: Committee voting (`socialChoice`) and Brier-score calibration (`calibration`).
  8. `CT-B110`: Benchmark `Mistral 5 Nano / Flash` alongside `qwen4:35b-a3b` in `claimthinking bench` and update [`OFFLINE_GUIDE.md`](OFFLINE_GUIDE.md).
- **Phase 3 — Migration, Econometrics & Localization (`P2`):**
  9. `CT-B111`: Bidirectional migration Claimthinking ↔ Peacethinking (`ct-pt-case-v1`) behind TLP guard (`CT-B82`/`CT-B84`).
  10. `CT-B112`: Econometrics & causal-inference light (Reference-Class Forecasting, base-rate check, DAG confounders, optional `scipy`/`statsmodels`).
  11. `CT-B113`: German (AT/DE/CH) + English UI language pack.
- **Phase 4 — DACH Market Entry & Enterprise Hardening (`P3`):**
  12. `CT-B114`: Austrian BVergG 2026 best-bidder templates and DACH Board Portal export packages (Sherpany, Brainloop, Diligent).
  13. `CT-B115`: On-premise enterprise team edition (building on `CT-B14` sign-in): role separation, tamper-evident timestamping, multi-tenant Docker deployment.

---

## 8. Key Risks & Mitigations

- **Feature bloat:** Building 30 half-finished calculators kills adoption and maintenance. Mitigation: ship Phase 1 (`CT-B103..CT-B107`) cleanly first; it already stands alone as a compelling DACH product.
- **Identity dilution:** Mixing physics terms and executive terms confuses both audiences. Mitigation: one epistemic core, clean per-project **Domain Lenses**.
- **Mathematical or legal overclaiming:** Every formula (NPV, TOPSIS, Nash, Condorcet, Brier) requires deterministic unit tests and shared fixtures; legal references always state that Claimthinking supports documentation and is not legal advice.
- **Adoption friction:** Structured verification feels heavier than chat. Mitigation: templates, clear progressive disclosure, and instant tipping-point / BJR completeness feedback.
