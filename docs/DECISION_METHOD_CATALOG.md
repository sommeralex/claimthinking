# Rational Decision Method Catalog & Recommendation Architecture

> **Status:** Active architectural specification (2026-12-25)  
> **Related:** [`DECISION_INTELLIGENCE_PLAN.md`](DECISION_INTELLIGENCE_PLAN.md) · [`CLAIMTHINKING_VS_PEACETHINKING.md`](CLAIMTHINKING_VS_PEACETHINKING.md) · `CT-B103..CT-B118`

---

## 1. Architectural Boundary: Peacethinking (Superset) vs. Claimthinking (Rational Core)

Peacethinking (`peacethinking.ai/packages/shared/src/intelligence/toolkit-registry.ts`) maintains **119 methods across 14 categories**:
- **21 strictly mathematical / game-theoretic methods:** `game-theory` (13) and `mathematical` (8, already listing `optimal-stopping`).
- **14 argumentation & structured-assessment methods:** `argumentation` (6) and `assessment` (8).
- **84 human, psychological, social, and conflict methods:** emotions, attachment, cognitive distortions, manipulation detection, escalation dynamics, cultural frames, communication, engagement, normative/restorative, and structural mediation.

**Design Decision:** **Peacethinking remains the ecosystem superset.** Claimthinking intentionally restricts itself to the **rational, mathematical, game-theoretic, epistemic-proof, and corporate-governance core** — never performing psychological profiling of individuals. When a decision deadlocks due to trust breakdown, power asymmetry, or emotional conflict, the case exports cleanly to Peacethinking (`ct-pt-case-v1`, `CT-B111`) under TLP privacy rules (`CT-B82` / `CT-B84`).

---

## 2. Complete 3-Tier Rational Decision Method Catalog

Every rational method is grouped by decision complexity so researchers and business teams do not run heavy formal models on reversible 5-minute choices — nor rely on gut feel for irreversible high-stakes board resolutions.

### Tier 1 — Simple & Fast Triage (Minutes)

| Method | Best For | Claimthinking Status | Claimthinking Module / ID | Peacethinking Mapping |
| :--- | :--- | :--- | :--- | :--- |
| **1-Way vs. 2-Way Door (Reversibility Triage)** | Avoiding over-analysis on reversible choices; gating irreversible ones into Tiers 2–3 | **built** (`CT-B116`) | `decision_models/triage_playbooks.py` (`evaluate_door_triage`) | — (new rational triage) |
| **Optimal Stopping (37% / Exact Harmonic Rule)** | Sequential search (hiring, vendor RFPs, apartments, literature screening) without endless searching | **built** (`CT-B108`) | `decision_models/game_theory.py` (`compute_optimal_stopping`) | `optimal-stopping` (registry entry; Claimthinking provides exact calculator) |
| **Satisficing & KO Criteria (Simon)** | Eliminating non-compliant options quickly before weighted scoring | **built** (`CT-B116`) | `decision_models/triage_playbooks.py` (`evaluate_ko_criteria`) | — (companion to `mcda`) |
| **10-10-10 / WRAP Quick Frame** | Everyday personal & team choices (time horizons + widening options) | **built** (`CT-B116`) | `decision_models/triage_playbooks.py` (`evaluate_wrap_10_10_10`) | — |
| **Pre-Mortem ("Assume it failed")** | Stress-testing a plan before committing | `catalog_spec` | `method_catalog/methods/pre-mortem.json` | `pre-mortem` |
| **Steelman** | Articulating the strongest form of the opposing view | `catalog_spec` | `method_catalog/methods/steelman.json` | `steelman` |

### Tier 2 — Medium & Structured Evidence Analysis (Hours)

| Method | Best For | Claimthinking Status | Claimthinking Module / ID | Peacethinking Mapping |
| :--- | :--- | :--- | :--- | :--- |
| **Strict Quote Verification** | Auditing factual claims verbatim against archived PDF pages + SHA-256 | **built** (`CT-005`) | `verifier.py` | — (Claimthinking core strength) |
| **SI Unit & Error-Bar Conflict Check** | Catching contradictory numeric measurements across sources | **built** (`CT-007`) | `units.py` | — |
| **ACH Matrix (Analysis of Competing Hypotheses)** | Weighing explanations where contradictions outweigh confirmations | **built** (`CT-006`) | `graph.py` / `ach` | `ach` / argumentation |
| **Toulmin Argument Fields & Falsification Check** | Structuring claims, grounds, warrants, rebuttals, and Popper criteria | **built** (`CT-006`) | `linter.py`, `method_catalog/` | `toulmin` (`argumentation`) |
| **MCDA / TOPSIS / Nutzwertanalyse + Criteria Lock** | Comparing options across monetary + non-monetary criteria with anti-gaming lock | **built** (`CT-B104`) | `decision_models/mcda.py`, `mcda_store.py` | `app/lib/math/mcda.ts` (parity via `mcda_shared_v1.json`) |
| **Evidence-Linked CBA / KNR (NPV, IRR, TCO, Tornado, Monte-Carlo)** | Evaluating monetary business cases with quote-verified assumptions | **built** (`CT-B105`) | `decision_models/cba.py`, `cba_store.py` | — (Claimthinking extension) |
| **Deep Uncertainty (Wald Maximin, Savage Minimax Regret, Hurwicz, Laplace)** | Decisions where credible state probabilities cannot be assigned | **built** (`CT-B108`) | `decision_models/game_theory.py` (`compute_deep_uncertainty`) | `maximin` (`fairness.ts`) + Savage/Hurwicz extensions |
| **Decision Trees & Value of Information (`EVPI` / `EVSI`)** | Calculating whether paying for more research/pilots beats deciding now | `planned` | `CT-B117` | — |
| **Reference-Class Forecasting (Outside View)** | Countering optimism bias via base rates of comparable past projects | `planned` | `CT-B112` | — |
| **BJR Governance, Dissenting Opinions & Decision Debt** | AT/DE Business Judgment Rule readiness, tamper-evident dissents, anti-deferral | **built** (`CT-B106`, `CT-B107`) | `decision_models/governance.py` | — (Claimthinking extension) |
| **GRIM Test & p-Value Recheck** | Checking statistical consistency of published means/SDs/p-values | `catalog_spec` | `method_catalog/methods/grim-test.json`, `p-value-recheck.json` | — |

### Tier 3 — Complex, Strategic & Multi-Party (Days)

| Method | Best For | Claimthinking Status | Claimthinking Module / ID | Peacethinking Mapping |
| :--- | :--- | :--- | :--- | :--- |
| **Cooperative Bargaining (Nash, Kalai-Smorodinsky, BATNA, ZOPA)** | Multi-party contracts, vendor negotiations, resource splits | **built** (`CT-B108`) | `decision_models/game_theory.py` | `app/lib/math/gameTheory.ts` (parity via `gametheory_shared_v1.json`) |
| **Non-Cooperative 2x2 Games (PD, Stag Hunt, Chicken, Repeated Games)** | Trust traps, coordination failures, escalation risk, Folk Theorem | **built** (`CT-B108`) | `decision_models/game_theory.py` | `app/lib/math/gameTheory.ts` (parity via `gametheory_shared_v1.json`) |
| **Principal-Agent & Veto Stakeholder Matrix** | Exposing hidden self-interest, incentive gaps, and veto blockers in organizations | **built** (`CT-B108`) | `decision_models/game_theory.py` (`analyze_principal_agent`) | — (Claimthinking governance extension) |
| **Fairness & Fair Division (Gini, Maximin, Envy-Freeness, Shapley, Adjusted Winner, Knaster)** | Fair allocation of budgets, IP, equity, or indivisible items | **built** (`CT-B108`) | `decision_models/game_theory.py` | `app/lib/math/{fairness,fairDivision}.ts` (parity via `gametheory_shared_v1.json`) |
| **Social Choice Voting (Condorcet, IRV, Approval) & Brier Calibration** | Committee voting integrity and tracking forecast accuracy over time | `planned` | `CT-B109` | `app/lib/math/{socialChoice,calibration}.ts` |
| **Econometrics & Causal DAG / DiD** | Confounder checks, regression, elasticities, Difference-in-Differences | `planned` | `CT-B112` | — |
| **Real Options Analysis** | Valuing staged pilots, expansion, deferral, and abandonment flexibility | `planned` | `CT-B117` | — |
| **Portfolio Optimization (Knapsack / Linear Constraints)** | Selecting optimal project bundles under fixed budget/headcount limits | `planned` | `CT-B117` | — |

### Intentionally Excluded (Handled by Peacethinking)

Psychological profiling, attachment/emotional analysis, Gottman interaction metrics, manipulation/gaslighting detection, trauma-informed de-escalation, and restorative mediation stay exclusively in **Peacethinking**. Keeping this boundary crisp protects Claimthinking's adoption in risk-averse corporate boards, works councils, and public procurement.

---

## 3. Hybrid Optimal Method Recommendation Architecture (`CT-B118` — **built**)

Purely automatic ML/score-based method pickers fail silently in practice (for example, Peacethinking's audit found fixed `0.75` thresholds prevented 41 methods from ever firing). Purely manual checklists miss emerging risks. Claimthinking therefore uses a **two-layer hybrid model**:

### Layer 1 — Deterministic Fact-Based Triggers (Zero Black Box)
Rules inspect verifiable project state and recommend (never silently force) methods with a one-line explanation of *why* the rule fired:

| Observable Fact / Trigger | Recommended Method |
| :--- | :--- |
| Reversibility = `2-way door` AND low stakes | Tier 1 quick triage (10-10-10 / KO criteria); skip CBA & BJR dossier |
| Sequential candidates arriving over time (`total_candidates >= 3`) | **Optimal Stopping (37% Rule)** |
| `>= 2` options with `>= 2` non-monetary criteria | **MCDA / TOPSIS** + **Criteria Lock** before scoring |
| Any monetary line items (`cost`/`benefit` > 0) | **CBA / KNR** linked to verified quotes |
| Probabilities missing / `"unknown"` across future states | **Deep Uncertainty** (Savage Minimax Regret & Wald Maximin) |
| Uncertainty whether to delay for more research/pilot data | **EVPI / Decision Tree** (`CT-B117`) |
| `>= 1` stakeholder with `has_veto: true` OR divergent incentive gap > 0 | **Principal-Agent & Veto Matrix** |
| Unverified claims referenced in CBA or decision | **Strict Quote Check** (blocks BJR 7/7 readiness) |
| Unresolved dissenting opinion OR overdue decision > due date | **Board Governance / Decision Debt Review** |
| Persistent deadlock + non-rational trust/conflict signals | **Export to Peacethinking** (`ct-pt-case-v1`, `CT-B111`) |

### Layer 2 — Configurable Decision Playbooks / Process Pinning
Inspired by Peacethinking's **Dialog-Workflow Editor** (`app/components/admin/workflow-editor/` and `participantWorkflowMachine.ts`), organizations and project owners can **pin mandatory method gates** inside a project template (`research`, `business`, `personal`):

- **Example — Austrian BVergG 2026 Procurement (`procurement_bvergg`):**
  1. Pinned Gate: *KO Criteria* (eliminate non-compliant bids)
  2. Pinned Gate: *MCDA Criteria & Weight Lock* (immutable SHA-256 before bidder scores are entered)
  3. Pinned Gate: *Quote Verification* (bidder claims linked to exact PDF pages)
  4. Pinned Gate: *Board / Audit Dossier* (export with dissent & AI provenance)
- **Example — Investment / § 84 AktG (`investment_bjr`):**
  1. Pinned Gate: *`>= 2` Alternatives + Counter-Evidence*
  2. Pinned Gate: *CBA / KNR + Worst-Case Scenario*
  3. Pinned Gate: *Principal-Agent & Veto Check*
  4. Pinned Gate: *BJR Readiness Check + COI Declaration*

Automatic Layer 1 triggers still run alongside pinned Layer 2 playbooks: pinned gates define the **minimum compliance process**, while triggers surface **additional tools** when concrete risk signals appear in the data.
