# Claimthinking vs. Peacethinking — Ecosystem Boundary & Comparison

> **Status:** Active reference (2026-12-25)  
> **Rule:** Claimthinking's Home page parses the table under `## Comparison Table (Claimthinking Home)` automatically (`parse_peacethinking_comparison()` in `src/claimthinking/project_status.py`). Keep cell wording concise and factual.

---

## Comparison Table (Claimthinking Home)

| Dimension | Claimthinking | Peacethinking |
| :--- | :--- | :--- |
| Use it when | You need to know what is true and which option is better | People disagree, trust is damaged or talks are stuck |
| What it does | Checks quotes and figures, compares options and costs, records objections | Helps the people involved to talk, negotiate and agree |
| Methods | Facts, criteria, costs, interests, votes | The same mathematics, plus psychology, communication and mediation |
| Looks at emotions and behaviour | No, on purpose: it judges facts, never people | Yes, this is its core |
| Record for the board | Yes, for Austria and Germany | No, records the agreement |
| Where your data is | On your computer by default | On the platform, or hosted by you |
| Who starts here | Researchers, management, finance, audit, procurement | Mediators, HR, ombuds offices, negotiators |
| Passing a case on | Exports a case as a file, private items left out | Import is planned |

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

### German Table (Claimthinking Home)

> Shown on Home when the interface is German. Same rows, same column order as the English table above.

| Kriterium | Claimthinking | Peacethinking |
| :--- | :--- | :--- |
| Wann verwenden? | Wenn zu klären ist, was stimmt und welche Option besser ist | Wenn Menschen streiten, Vertrauen fehlt oder Gespräche feststecken |
| Was es tut | Prüft Zitate und Zahlen, vergleicht Optionen und Kosten, hält Einwände fest | Hilft den Beteiligten beim Reden, Verhandeln und Einigen |
| Methoden | Fakten, Kriterien, Kosten, Interessen, Abstimmungen | Dieselbe Mathematik, dazu Psychologie, Kommunikation und Mediation |
| Blick auf Gefühle und Verhalten | Nein, mit Absicht: beurteilt Fakten, nie Menschen | Ja, das ist der Kern |
| Protokoll für das Gremium | Ja, für Österreich und Deutschland | Nein, hält die Einigung fest |
| Wo die Daten liegen | Standardmäßig auf Ihrem Computer | Auf der Plattform oder selbst betrieben |
| Wer hier beginnt | Forschung, Geschäftsführung, Finanzen, Revision, Einkauf | Mediation, Personal, Ombudsstellen, Verhandlungsteams |
| Einen Fall weitergeben | Exportiert den Fall als Datei, Privates bleibt draußen | Import ist geplant |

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
