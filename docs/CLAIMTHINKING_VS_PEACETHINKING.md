# Claimthinking vs. Peacethinking — Ecosystem Boundary & Comparison

> **Status:** Active reference (2026-12-25)  
> **Rule:** Claimthinking's Home page parses the table under `## Comparison Table (Claimthinking Home)` automatically (`parse_peacethinking_comparison()` in `src/claimthinking/project_status.py`). Keep cell wording concise and factual.

---

## Comparison Table (Claimthinking Home)

| Dimension | Claimthinking | Peacethinking |
| :--- | :--- | :--- |
| Role in the Ecosystem | Rational, evidence-checked core (entry point) | Full superset including human & conflict resolution |
| Primary Focus | Scientific research, complex business & personal decisions | Interpersonal/organizational conflicts, mediation & negotiation |
| Method Scope | Epistemic proof, MCDA, CBA/KNR, game theory, deep uncertainty, stopping rules, governance | All rational/math/game-theory methods plus 84 psychological, emotional & communication models |
| Psychological Profiling | Intentionally excluded (safe for boards & works councils) | Core capability (emotions, distortions, escalation, manipulation detection) |
| Fact & Quote Verification | Strict code-verified verbatim quotes, page locators, SI unit checks & SHA-256 hashes | Argument/fallacy analysis & provenance checks; links to Claimthinking for deep PDF proof |
| Corporate Governance (DACH) | AT/DE BJR readiness checks, tamper-evident dissents, decision debt, EU AI Act Art. 50 block | Not primary focus; receives deadlocked cases for mediated resolution |
| Game Theory & Fair Division | Nash, Kalai-Smorodinsky, BATNA/ZOPA, PD/Stag/Chicken, Shapley, Adjusted Winner, Knaster + Principal-Agent | Same core math engines (parity via shared JSON fixtures) + facilitated multi-party dialogue |
| Process Guidance | Deterministic fact-based triggers + planned Decision Playbooks | Interactive Dialog-Workflow Editor (state-machine driven) |
| Privacy & Offline Mode | Local-first (TLP:RED default, Ollama/MLX, plain Markdown + Git) | Cloud/self-hosted platform; integrates with local privacy boundaries |
| Typical Starting User | Researchers, CFOs, executives, auditors, public procurement | Mediators, HR/Ombuds offices, conflict managers, negotiation teams |
| Case Migration | Exports deadlocked cases via `ct-pt-case-v1` (built `CT-B111`) with TLP guard & pseudonymization | Returns negotiated options to Claimthinking for rational verification |

---

## Reciprocal Comparison Spec for Peacethinking (`peacethinking.ai`)

> **Cross-repo note:** Do not edit `/Users/admin/Documents/GitHub/peacethinking.ai` without explicit owner approval. When approved, place this component next to `app/components/marketing/NaiveVsResolutionComparison.tsx` on a scoped branch.

### English Copy (`PeacethinkingVsClaimthinkingComparison`)

| Dimension | Peacethinking | Claimthinking |
| :--- | :--- | :--- |
| Role | Full conflict-resolution & decision superset | Focused rational, mathematical & evidence-proof core |
| When to Choose | Trust breakdown, emotional escalation, power asymmetry, mediation, multi-party negotiation | Fact-heavy research, investments, tenders, AT/DE BJR board dossiers, solo or rational team analysis |
| Methods Included | 119 methods: math/game theory + argumentation + psychology, emotion, communication & escalation | Rational subset: quote/unit verification, ACH, MCDA, CBA/KNR, game theory, optimal stopping, deep uncertainty |
| Human / Psychological Lens | Yes — tracks emotions, cognitive distortions, manipulation & de-escalation | Intentionally no — stays strictly rational and auditable |
| PDF & Quote Proof | Delegates deep document verification to Claimthinking | Built-in verbatim quote checker, SI unit conflicts, SHA-256 locks |
| Board & Compliance Dossiers | Focused on agreement & mediation records | Built-in AT/DE BJR readiness, dissents, decision debt & EU AI Act Art. 50 provenance |
| Privacy Model | Platform & guided workflows; respects TLP handoff rules | Offline-first Markdown + Git; `TLP:RED` stays on-device by default |
| Working Together | Receives escalated deadlocks (`ct-pt-case-v1`) when rational models hit human friction | Verifies facts and stress-tests agreements returned from Peacethinking |

### German Copy (for DACH Marketing / Landing Pages)

| Kriterium | Peacethinking | Claimthinking |
| :--- | :--- | :--- |
| Rolle | Vollständige Obermenge für Konfliktlösung & Entscheidungsfindung | Fokussierter rationaler, mathematischer & beweisgeprüfter Kern |
| Wann wählen? | Vertrauensbruch, Eskalation, Machtasymmetrie, Mediation, komplexe Mehrparteien-Verhandlungen | Faktenstarke Forschung, Investitionen, Vergaben, AT/DE-BJR-Vorlagen, rationale Team- & Einzelentscheidungen |
| Methoden-Umfang | 119 Methoden: Mathe/Spieltheorie + Argumentation + Psychologie, Emotion, Kommunikation & Eskalation | Rationale Teilmenge: Zitat-/Einheitenprüfung, ACH, MCDA, KNR, Spieltheorie, Optimal Stopping, tiefe Unsicherheit |
| Psychologische Modelle | Ja — erkennt Muster, Verzerrungen, Manipulation & Eskalationsdynamiken | Bewusst nein — strikt rational, sachlich & prüfbar (ideal für Vorstand/Betriebsrat) |
| Dokument- & Zitatbeweis | Delegiert tiefe PDF-Beweisprüfung an Claimthinking | Eingebauter wörtlicher Zitatcheck, SI-Einheitenprüfung & SHA-256-Sperren |
| Governance & BJR | Fokus auf Einigung & Mediationsprotokoll | AT/DE-BJR-Check, fälschungssichere Minderheitsvoten, Decision Debt & EU-AI-Act-Art.-50-Block |
| Datenschutz & Betrieb | Geführte Plattform & Dialog-Workflows; respektiert TLP-Regeln | Offline-first (Markdown + Git); `TLP:RED` bleibt standardmäßig lokal |
| Zusammenspiel | Übernimmt festgefahrene Fälle (`ct-pt-case-v1`), wenn Zahlen allein nicht reichen | Prüft ausgehandelte Optionen auf Fakten, Wirtschaftlichkeit & Konsistenz |

### Suggested Integration Point in `peacethinking.ai`
- Component path: `app/components/marketing/PeacethinkingVsClaimthinkingComparison.tsx` (placed right beneath `NaiveVsResolutionComparison.tsx`).
- Translations: add `ClaimthinkingComparison` namespace to `messages/en.json` and `messages/de.json`.
- Link target: `https://github.com/sommeralex/claimthinking` (or live demo URL once approved).
