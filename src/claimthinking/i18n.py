"""English + German (AT/DE/CH) UI language packs (CT-B113).

The repository source, docs, and commits remain English-only per `AGENTS.md §1.1`,
while runtime UI packs localize labels, glossary definitions, and AT/DE/CH Board
Decision Dossiers for DACH executives, works councils, and public buyers.
All packs are embedded inside the workspace payload so language switching works
100% offline.
"""

from __future__ import annotations

from typing import Any, Dict

SUPPORTED_LANGS = ("en", "de")


def normalize_lang(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val.startswith("de"):
        return "de"
    return "en"


UI_PACKS: Dict[str, Dict[str, Any]] = {
    "en": {
        "lang": "en",
        "label": "English",
        "lenses": {
            "research": {
                "dms": "Collect & Read",
                "ach": "Hypotheses",
                "constellation": "Evidence Map",
                "linter": "Check",
                "radar": "Challenge & Team",
                "decide": "Decide",
            },
            "business": {
                "dms": "Documents & Data",
                "ach": "Options & Goals",
                "constellation": "Impact & Proof Map",
                "linter": "Fact & Model Check",
                "radar": "Objections & Board",
                "decide": "Decision & Record (BJR)",
            },
            "personal": {
                "dms": "Info & Documents",
                "ach": "My Options",
                "constellation": "Overview",
                "linter": "Sanity Check",
                "radar": "Counterarguments & Advice",
                "decide": "Decision",
            },
        },
        "nav": {
            "home": "Home",
            "help": "Help",
            "settings": "Settings",
            "tools": "Tools ▾",
            "menu": "Menu",
            "lang_label": "Language",
            "new_project": "+ New project",
            "share": "Share",
            "data_path_more": "Where does my data go?",
        },
        "decide": {
            "download_brief": "Download the brief",
            "record_decision": "Record a decision…",
            "mcda_new": "New weighted comparison…",
            "cba_new": "New CBA…",
            "gov_dissent": "Record objection…",
            "gov_debt": "Track open decision…",
            "gov_dossier": "Board dossier (HTML)",
            "game_quick": "Stopping & regret…",
            "game_new": "New strategic check…",
            "vote_new": "New committee vote…",
            "cal_new": "Track forecast…",
            "triage_new": "Quick triage / KO…",
            "playbook_edit": "Pin playbook…",
        },
        "dossier": {
            "title": "Board Decision Dossier",
            "generated": "Generated",
            "classification": "Classification",
            "hash": "Dossier SHA-256",
            "disclaimer": (
                "Documentation aid only — not legal advice. Directors should confirm compliance with "
                "applicable Austrian (§ 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG) or German (§ 93 Abs. 1 S. 2 AktG) law."
            ),
            "s1": "1. Decision & Conflict-of-Interest Declaration",
            "s2": "2. Business Judgment Rule (BJR) Documentation Checklist",
            "s3": "3. Verified Evidence vs. AI Synthesis (Strictly Separated)",
            "s3_verified": "Verified Quotes (deterministic page check)",
            "s3_synth": "AI Synthesis (never counted as evidence)",
            "s4": "4. Weighted Comparison (MCDA)",
            "s5": "5. Cost-Benefit Analysis (CBA)",
            "s6": "6. Dissenting Opinions (§ 84 Abs. 2 AktG)",
            "s7": "7. Decision Debt & Deferral Log",
            "s8": "8. EU AI Act Art. 50 Provenance & Processing Place",
            "col_rule": "Rule",
            "col_check": "Check",
            "col_status": "Status",
            "col_detail": "Detail",
            "pass": "Pass",
            "standard": "Standard",
            "processing_place": "Processing place",
            "verified_quotes": "Quotes verified by code",
            "models_used": "Models used",
            "human_oversight": "Human oversight",
            "none": "none",
        },
        "glossary_de": {},
    },
    "de": {
        "lang": "de",
        "label": "Deutsch (AT/DE/CH)",
        "lenses": {
            "research": {
                "dms": "Sammeln & Lesen",
                "ach": "Hypothesen",
                "constellation": "Beweiskarte",
                "linter": "Prüfen",
                "radar": "Kritik & Team",
                "decide": "Entscheiden",
            },
            "business": {
                "dms": "Dokumente & Daten",
                "ach": "Optionen & Ziele",
                "constellation": "Wirkungs- & Beweiskarte",
                "linter": "Fakten- & Modellcheck",
                "radar": "Einwände & Gremium",
                "decide": "Entscheidung & Protokoll (BJR)",
            },
            "personal": {
                "dms": "Infos & Dokumente",
                "ach": "Meine Optionen",
                "constellation": "Überblick",
                "linter": "Plausibilitätscheck",
                "radar": "Gegenargumente & Rat",
                "decide": "Entscheidung",
            },
        },
        "nav": {
            "home": "Start",
            "help": "Hilfe",
            "settings": "Einstellungen",
            "tools": "Werkzeuge ▾",
            "menu": "Menü",
            "lang_label": "Sprache",
            "new_project": "+ Neues Projekt",
            "share": "Teilen",
            "data_path_more": "Wohin gehen meine Daten?",
        },
        "decide": {
            "download_brief": "Kurzbericht laden",
            "record_decision": "Entscheidung festhalten…",
            "mcda_new": "Neue Nutzwertanalyse…",
            "cba_new": "Neue KNR…",
            "gov_dissent": "Einwand protokollieren…",
            "gov_debt": "Offene Entscheidung…",
            "gov_dossier": "Vorstands-Dossier (HTML)",
            "game_quick": "Stopping & Regret…",
            "game_new": "Neuer Strategie-Check…",
            "vote_new": "Neue Abstimmung…",
            "cal_new": "Prognose verfolgen…",
            "triage_new": "Schnell-Triage / KO…",
            "playbook_edit": "Playbook pinnen…",
        },
        "dossier": {
            "title": "Vorstands-Entscheidungsdossier",
            "generated": "Erstellt",
            "classification": "Einstufung",
            "hash": "Dossier SHA-256",
            "disclaimer": (
                "Dokumentationshilfe — keine Rechtsberatung. Bitte prüfen Sie die Anforderungen des "
                "österreichischen (§ 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG), deutschen (§ 93 Abs. 1 S. 2 AktG) "
                "oder Schweizer Aktienrechts mit Ihrer Rechtsabteilung."
            ),
            "s1": "1. Entscheidung & Interessenkonflikt-Erklärung",
            "s2": "2. Business Judgment Rule (BJR) Dokumentations-Checkliste",
            "s3": "3. Geprüfte Belege vs. KI-Synthese (strikt getrennt)",
            "s3_verified": "Geprüfte Zitate (deterministischer Seitencheck)",
            "s3_synth": "KI-Synthese (zählt niemals als Beweis)",
            "s4": "4. Nutzwertanalyse / Gewichteter Vergleich (MCDA)",
            "s5": "5. Kosten-Nutzen-Rechnung (KNR / CBA)",
            "s6": "6. Minderheitsvoten & Gegenmeinungen (§ 84 Abs. 2 AktG)",
            "s7": "7. Decision Debt & Vertagungsprotokoll",
            "s8": "8. EU AI Act Art. 50 Herkunft & Verarbeitungsort",
            "col_rule": "Regel",
            "col_check": "Prüfpunkt",
            "col_status": "Status",
            "col_detail": "Detail",
            "pass": "Erfüllt",
            "standard": "Standard",
            "processing_place": "Verarbeitungsort",
            "verified_quotes": "Per Code geprüfte Zitate",
            "models_used": "Genutzte Modelle",
            "human_oversight": "Menschliche Aufsicht",
            "none": "keine",
        },
        "glossary_de": {
            "bjr": [
                "Business Judgment Rule (BJR)",
                "Haftungsschutz für Geschäftsleiter bei sorgfältiger, interessenkonfliktfreier Entscheidungsgrundlage.",
                "Nach österreichischem (§ 84 Abs. 1a AktG / § 25 Abs. 1a GmbHG) und deutschem (§ 93 Abs. 1 S. 2 AktG) Recht liegt die Beweislast beim Vorstand. Keine Rechtsberatung.",
            ],
            "dissent": [
                "Minderheitsvotum (Dissenting Opinion)",
                "Fälschungssicher protokollierte Gegenmeinung im Entscheidungsdossier.",
                "Schützt überstimmte Mitglieder (§ 84 Abs. 2 AktG). Jedes Votum erhält einen SHA-256-Hash; Überstimmen erfordert eine schriftliche Begründung.",
            ],
            "decision-debt": [
                "Decision Debt (Entscheidungsschulden)",
                "Verfolgt offene oder verschobene Entscheidungen samt Verantwortlichen, Frist und Verzögerungskosten.",
                "Verhindert, dass unbequeme Entscheidungen unter den Tisch gekehrt werden. Jede Vertagung braucht einen bleibend gespeicherten Grund.",
            ],
            "eu-ai-act": [
                "EU AI Act Art. 50 Herkunft",
                "Transparenznachweis, der geprüfte Menschen-Belege klar von KI-Synthese trennt.",
                "Dokumentiert Verarbeitungsort, genutzte Modelle, per Code geprüfte Zitate und menschliche Letztentscheidung.",
            ],
            "mcda": [
                "Nutzwertanalyse (MCDA)",
                "Vergleicht Alternativen objektiv anhand gewichteter monetärer und nicht-monetärer Kriterien.",
                "Berechnet Gewichtete Summe (0–100), TOPSIS, Pareto-Front und Kipppunkt-Sensitivität rein deterministisch.",
            ],
            "topsis": [
                "TOPSIS",
                "Ordnet Optionen nach Nähe zur idealen besten und Abstand zur schlechtesten Alternative.",
                "Bit-exakt abgeglichen mit Peacethinking über gemeinsame JSON-Testvektoren.",
            ],
            "pareto": [
                "Pareto-Front",
                "Die Optionen, die von keiner anderen in allen Kriterien gleichzeitig geschlagen werden.",
                "Dominierte Alternativen fallen heraus; auf der Front wird jeder Zielkonflikt sichtbar.",
            ],
            "sensitivity": [
                "Kipppunkt-Sensitivität",
                "Zeigt, um wie viel ein Gewicht steigen oder fallen muss, damit eine andere Option gewinnt.",
                "Kleine Schwellen (< 20 %) warnen vor fragilen Ranglisten.",
            ],
            "criteria-lock": [
                "Kriterien-Sperre (Criteria Lock)",
                "Friert Kriterien und Gewichte per Zeitstempel und SHA-256 vor der Bewertung ein.",
                "Verhindert stilles Nachjustieren im Nachhinein. Änderungen nach der Sperre verlangen eine schriftliche Begründung.",
            ],
            "cba": [
                "Kosten-Nutzen-Rechnung (KNR)",
                "Bewertet Geldwerte getrennt von nicht-monetären Zielen und prüft die Quellen jeder Zahl.",
                "Enthält TCO, Kapitalwert (NPV), internen Zinsfuß (IRR), Amortisation, Worst/Base/Best, Tornado & Monte-Carlo.",
            ],
            "npv": [
                "Kapitalwert (NPV)",
                "Summe aller abgezinsten Nutzen abzüglich abgezinster Kosten über den Betrachtungszeitraum.",
                "Positiv bedeutet wirtschaftlich vorteilhaft gegenüber dem Diskontsatz.",
            ],
            "irr": [
                "Interner Zinsfuß (IRR)",
                "Der Abzinsungssatz, bei dem der Kapitalwert genau null beträgt.",
                "Zeigt die effektive Jahresrendite des Vorhabens.",
            ],
            "tco": [
                "Gesamtkosten (TCO)",
                "Alle einmaligen und laufenden Kosten über die Laufzeit als Barwert.",
                "Umfasst Anschaffung, Betrieb, Wartung und Ausstiegskosten.",
            ],
            "tornado": [
                "Tornado-Sensitivität",
                "Reiht jene Annahmen ganz oben, die den Kapitalwert am stärksten bewegen.",
                "Zeigt sofort, welche 2–3 Zahlen am besten belegt sein müssen.",
            ],
            "montecarlo": [
                "Monte-Carlo-Simulation",
                "Rechnet tausende deterministische Szenarien innerhalb der Low/Base/High-Grenzen.",
                "Liefert P10, P50, P90 und die Wahrscheinlichkeit für positiven Kapitalwert.",
            ],
            "game-theory": [
                "Spieltheorie",
                "Mathematische Modelle für strategische Entscheidungen mit mehreren Beteiligten.",
                "Umfasst Nash-/Kalai-Smorodinsky-Verhandlung, BATNA, ZOPA, PD/Stag/Chicken, Shapley, Adjusted Winner & Knaster.",
            ],
            "principal-agent": [
                "Prinzipal-Agent-Problem",
                "Wenn Abteilungen oder Entscheider andere Eigeninteressen haben als die Gesamtorganisation.",
                "Deckt divergierende Anreize und Veto-Blocker frühzeitig auf.",
            ],
            "optimal-stopping": [
                "Optimal Stopping (37-%-Regel)",
                "Bestimmt, wann man die Suche nach weiteren Optionen stoppen und zugreifen sollte.",
                "Exakte harmonische Schwelle k* = r − 1 (für große N ≈ 36,8 %).",
            ],
            "minimax-regret": [
                "Minimax-Regret (Savage)",
                "Wählt die Option mit dem geringsten maximalen Entgangenen Gewinn bei unbekannten Wahrscheinlichkeiten.",
                "Läuft zusammen mit Wald Maximin, Laplace und Hurwicz.",
            ],
            "zopa": [
                "ZOPA (Einigungsbereich)",
                "Die Überlappung der akzeptablen Preis- oder Wertebereiche aller Parteien.",
                "Ohne Überlappung ist ohne Anpassung der Erwartungen keine Einigung möglich.",
            ],
            "batna": [
                "BATNA (Beste Alternative)",
                "Die stärkste Rückfalloption jeder Partei, falls die Verhandlung scheitert.",
                "Rational wird ein Angebot nur angenommen, wenn es mindestens dem BATNA entspricht.",
            ],
            "shapley": [
                "Shapley-Wert",
                "Fairer Anteil anhand des durchschnittlichen Grenzbeitrags über alle Koalitionen.",
                "Exakt für n ≤ 5, deterministisches Monte-Carlo für n > 5.",
            ],
            "condorcet": [
                "Condorcet-Sieger",
                "Die Option, die jede andere im direkten Paarvergleich schlägt.",
                "Bei Zyklen (A > B > C > A) existiert kein Condorcet-Sieger.",
            ],
            "irv": [
                "Instant Runoff Voting (IRV)",
                "Rangfolgewahl mit rundenweiser Streichung der schwächsten Erststimmen-Option.",
                "Wird automatisch mit Condorcet abgeglichen, um Verfahrensverzerrungen zu erkennen.",
            ],
            "brier-score": [
                "Brier Score",
                "Misst die Prognosegüte von 0 (perfekt) bis 1 (schlecht) über quadratische Fehler.",
                "Zerlegt in Reliabilität, Resolution und Unsicherheit.",
            ],
            "calibration": [
                "Prognose-Kalibrierung",
                "Prüft, ob mit 80 % geschätzte Ereignisse auch tatsächlich in rund 80 % eintreten.",
                "Speichert offene und aufgelöste Prognosen mit Brier Score, ECE und Platt Scaling.",
            ],
            "decision-playbook": [
                "Entscheidungs-Playbook",
                "Kombiniert festpinnbare Pflicht-Gates mit 9 deterministischen Fakten-Triggern.",
                "Inspiriert vom Peacethinking-Workflow-Editor — ganz ohne intransparente Black-Box-Scores.",
            ],
            "two-way-door": [
                "1-Way- vs. 2-Way-Door",
                "Trennt umkehrbare Kleinentscheidungen von teuren unumkehrbaren Festlegungen.",
                "2-Way-Doors laufen schlank über WRAP/10-10-10; 1-Way-Doors aktivieren MCDA, KNR & BJR.",
            ],
            "ko-criteria": [
                "KO-Kriterien (Satisficing)",
                "Zwingende Ausschlusskriterien vor jeder gewichteten Nutzwertanalyse.",
                "Sortiert nicht rechtskonforme Angebote frühzeitig aus.",
            ],
            "case-migration": [
                "Fall-Migration (ct-pt-case-v1)",
                "Offenes JSON-Format für die Übergabe zwischen Claimthinking und Peacethinking.",
                "Exportiert nur geprüfte Zitate unter TLP-Firewall (optional pseudonymisiert) und importiert vermittelte Optionen als untested TLP:RED.",
            ],
            "lens": [
                "Domänen-Linse",
                "Schaltet die 6 Schritt-Bezeichnungen zwischen Forschung, Business und Privat um.",
                "Dateien, Prüfregeln und Datenschutz bleiben identisch — nur die Sprache passt sich an.",
            ],
            "tlp": [
                "TLP-Vertraulichkeitsstufe",
                "Markiert, wie sensibel ein Element ist: RED (privat), AMBER (Team), GREEN (Vorabdruck), CLEAR (öffentlich).",
                "Fehlende Labels gelten automatisch als TLP:RED und bleiben lokal.",
            ],
            "claim": [
                "Aussage / Beleg (Claim)",
                "Ein wörtlich aus einer Dokumentseite übernommenes Zitat mit SHA-256-Nachweis.",
                "Per Code geprüft — KI darf Zitate niemals still umschreiben.",
            ],
            "hypothesis": [
                "Hypothese / Option",
                "Eine überprüfbare Annahme oder Handlungsoption mit Widerlegungsbedingung.",
                "Ohne Gegenbeweis-Suche gilt sie als untested, niemals als stark.",
            ],
            "ach": [
                "ACH-Matrix",
                "Analyse konkurrierender Hypothesen: Widersprüche wiegen schwerer als Bestätigungen.",
                "Verhindert Bestätigungsfehler (Confirmation Bias).",
            ],
            "falsification": [
                "Widerlegungsbedingung",
                "Legt vorab fest, welches Ergebnis eine Hypothese oder Annahme widerlegen würde.",
                "Pflichtfeld für jede Hypothese im Linter.",
            ],
            "localai": [
                "Lokale KI",
                "Sprachmodelle, die direkt auf Ihrem Computer laufen (z. B. Ollama / MLX).",
                "Sensible Daten (TLP:RED) verlassen Ihren Computer standardmäßig nie.",
            ],
        },
    },
}


def get_ui_pack(lang: str = "en") -> Dict[str, Any]:
    return UI_PACKS[normalize_lang(lang)]


def get_all_ui_packs() -> Dict[str, Dict[str, Any]]:
    return UI_PACKS
