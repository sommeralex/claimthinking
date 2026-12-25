"""Deterministic unit and HTTP tests for Board Governance & Decision Debt (CT-B106, CT-B107)."""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from demo_vault import demo_ignore

from claimthinking.decision_models import (
    BJR_DISCLAIMER,
    GovernanceInputError,
    defer_decision_debt,
    delete_decision_debt,
    evaluate_bjr_readiness,
    load_governance_payload,
    record_dissent,
    render_board_dossier_html,
    resolve_dissent,
    save_cba_analysis,
    save_decision_debt,
    save_mcda_matrix,
    verify_dissent_integrity,
)
from claimthinking.graph import load_vault
from claimthinking.reviews import record_decision
from claimthinking.server import make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class DecisionDebtTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.space_dir = Path(self.tmp.name) / "space"
        self.space_dir.mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_overdue_delay_cost_and_mandatory_deferral_reason(self) -> None:
        debt = save_decision_debt(
            self.space_dir,
            {
                "question": "Approve ERP migration vendor?",
                "owner": "CFO",
                "due_date": "2026-12-01",
                "weekly_delay_cost": 7000,
                "currency": "EUR",
            },
            researcher="CFO",
            today=date(2026, 12, 15),
        )
        self.assertEqual(debt["id"], "DEBT-001")
        self.assertEqual(debt["tlp"], "TLP:RED")
        self.assertTrue(debt["is_overdue"])
        self.assertEqual(debt["days_overdue"], 14)
        self.assertEqual(debt["estimated_delay_cost"], 14000.0)

        with self.assertRaises(GovernanceInputError):
            defer_decision_debt(self.space_dir, debt["id"], "2027-01-15", "   ", "CFO")

        deferred = defer_decision_debt(
            self.space_dir,
            debt["id"],
            "2027-01-15",
            "Waiting for revised security audit",
            "CFO",
            today=date(2026, 12, 15),
        )
        self.assertEqual(deferred["status"], "deferred")
        self.assertFalse(deferred["is_overdue"])
        self.assertEqual(deferred["deferral_count"], 1)
        self.assertEqual(deferred["deferral_history"][0]["previous_due_date"], "2026-12-01")
        self.assertEqual(deferred["deferral_history"][0]["reason"], "Waiting for revised security audit")

        delete_decision_debt(self.space_dir, debt["id"])


class DissentingOpinionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.space_dir = Path(self.tmp.name) / "space"
        self.space_dir.mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_tamper_evident_hash_and_mandatory_override_reason(self) -> None:
        dis = record_dissent(
            self.space_dir,
            {
                "summary": "Unmitigated vendor lock-in risk",
                "author": "CTO",
                "role": "Engineering Lead",
                "target_id": "MCDA-001",
                "rationale": "Exit migration takes 18 months.",
            },
            researcher="CTO",
        )
        self.assertEqual(dis["id"], "DIS-001")
        self.assertEqual(dis["tlp"], "TLP:RED")
        self.assertTrue(dis["integrity_ok"])
        original_hash = dis["objection_sha256"]

        # Tampering detection.
        tampered = dict(dis, summary="Minor cosmetic note")
        self.assertFalse(verify_dissent_integrity(tampered))

        # Overriding without reason is blocked.
        with self.assertRaises(GovernanceInputError):
            resolve_dissent(self.space_dir, dis["id"], "overridden", "", "CEO")

        # Overriding with reason preserves original objection hash.
        resolved = resolve_dissent(
            self.space_dir,
            dis["id"],
            "overridden",
            "Board accepts lock-in given 40% lower TCO and 3-year exit clause",
            "CEO",
        )
        self.assertEqual(resolved["status"], "overridden")
        self.assertEqual(resolved["objection_sha256"], original_hash)
        self.assertTrue(resolved["integrity_ok"])
        self.assertEqual(resolved["summary"], "Unmitigated vendor lock-in risk")
        self.assertIn("40% lower TCO", resolved["resolution"]["override_reason"])


class BJRAndDossierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.space_dir = Path(self.tmp.name) / "space"
        self.space_dir.mkdir(parents=True)
        self.vault = load_vault(EXO_VAULT)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_bjr_rules_flip_and_export_hides_governance(self) -> None:
        # Initially: open dissent + overdue debt fail.
        dis = record_dissent(self.space_dir, {"summary": "Missing risk", "author": "Legal"}, researcher="Legal")
        debt = save_decision_debt(self.space_dir, {"question": "Pick option", "owner": "CEO", "due_date": "2020-01-01"}, researcher="CEO")
        payload_fail = load_governance_payload(
            self.space_dir, vault=self.vault, reviews_data={"decisions": []}, for_export=False, today=date(2026, 12, 25)
        )
        checks_fail = {c["code"]: c["passed"] for c in payload_fail["bjr"]["checks"]}
        self.assertFalse(checks_fail["BJR-OPEN-DISSENTS"])
        self.assertFalse(checks_fail["BJR-OVERDUE-DEBT"])
        self.assertFalse(checks_fail["BJR-CONFLICT-OF-INTEREST"])
        self.assertEqual(payload_fail["bjr"]["disclaimer"], BJR_DISCLAIMER)
        self.assertFalse(payload_fail["bjr"]["ready"])

        # Resolve dissent, add CBA + decision with COI declaration, defer debt -> ready!
        resolve_dissent(self.space_dir, dis["id"], "addressed", "Added mitigation clause", "CEO")
        defer_decision_debt(self.space_dir, debt["id"], "2027-02-01", "Scheduled board vote", "CEO")
        cba = save_cba_analysis(self.space_dir, {
            "title": "Case",
            "options": [{"id": "a", "label": "A", "items": [{"id": "c", "label": "Cost", "direction": "cost", "base": 100, "source_author": "CFO"}]}],
        }, researcher="CFO", vault=self.vault)
        mcda = save_mcda_matrix(self.space_dir, {
            "title": "Matrix",
            "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
            "criteria": [{"id": "fit", "name": "Fit", "weight": 1.0, "is_benefit": True}],
            "cells": [{"option_id": "a", "criterion_id": "fit", "score": 8}, {"option_id": "b", "criterion_id": "fit", "score": 6}],
        }, researcher="CFO")
        dec = record_decision(
            self.vault, self.space_dir,
            question="Pick A?", decision="Proceed with A", researcher="CEO",
            open_risks="Supply chain delay", conflict_of_interest_declared=True, conflict_of_interest_note="None",
        )
        self.assertIn("snapshot_sha256", dec)
        gov_ok = load_governance_payload(
            self.space_dir, vault=self.vault, reviews_data={"decisions": [dec]},
            mcda_list=[mcda], cba_list=[cba], for_export=False, today=date(2026, 12, 25),
        )
        self.assertTrue(gov_ok["bjr"]["ready"])
        checks_ok = {c["code"]: c["passed"] for c in gov_ok["bjr"]["checks"]}
        self.assertTrue(checks_ok["BJR-ALTERNATIVES"])
        self.assertTrue(checks_ok["BJR-WORST-CASE-RISKS"])
        self.assertTrue(checks_ok["BJR-CONFLICT-OF-INTEREST"])
        self.assertTrue(checks_ok["BJR-OPEN-DISSENTS"])
        self.assertTrue(checks_ok["BJR-OVERDUE-DEBT"])

        # Dossier HTML has strict CSP, SHA-256, BJR disclaimer, and EU AI Act Art. 50 section.
        doc_html, sha = render_board_dossier_html(
            space_name="Demo AG", vault=self.vault, reviews_data={"decisions": [dec], "challenges": []},
            mcda_list=[mcda], cba_list=[cba], dissents=gov_ok["dissents"], debt_items=gov_ok["debt"],
        )
        self.assertEqual(len(sha), 64)
        self.assertIn("default-src 'none'", doc_html)
        self.assertIn(sha, doc_html)
        self.assertIn("EU AI Act Art. 50", doc_html)
        self.assertIn("Verified Quotes", doc_html)
        self.assertIn("AI Synthesis", doc_html)
        self.assertIn("Does not constitute legal advice", doc_html)

        # Export payload strips governance.
        exp = load_governance_payload(self.space_dir, vault=self.vault, for_export=True)
        self.assertTrue(exp["local_only"])
        self.assertEqual(exp["debt"], [])
        self.assertEqual(exp["dissents"], [])


class GovernanceHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, self.root, ignore=demo_ignore)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def post(self, path: str, body: dict):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_governance_endpoints_and_dossier_download(self) -> None:
        status, dis = self.post("/api/governance/dissent/add", {
            "space_id": "default", "researcher": "CTO", "author": "CTO",
            "summary": "Latency risk", "rationale": "Unbenchmarked under load",
        })
        self.assertEqual(status, 200)
        did = dis["dissent"]["id"]
        self.assertEqual(dis["workspace"]["governance"]["bjr"]["errors"], 1)

        # Override without reason -> 400.
        status, err = self.post("/api/governance/dissent/resolve", {
            "space_id": "default", "id": did, "action": "overridden", "override_reason": "",
        })
        self.assertEqual(status, 400)
        self.assertEqual(err["code"], "bad_input")

        status, res = self.post("/api/governance/dissent/resolve", {
            "space_id": "default", "id": did, "action": "overridden", "override_reason": "Accepted SLA risk",
        })
        self.assertEqual(status, 200)
        self.assertEqual(res["dissent"]["status"], "overridden")

        status, debt = self.post("/api/governance/debt/save", {
            "space_id": "default", "researcher": "CEO", "question": "Approve rollout?",
            "owner": "CEO", "due_date": "2027-03-01", "weekly_delay_cost": 5000,
        })
        self.assertEqual(status, 200)
        debt_id = debt["debt"]["id"]

        status, def_res = self.post("/api/governance/debt/defer", {
            "space_id": "default", "id": debt_id, "new_due_date": "2027-03-15", "reason": "Audit pending",
        })
        self.assertEqual(status, 200)
        self.assertEqual(def_res["debt"]["deferral_count"], 1)

        with urlopen(f"http://127.0.0.1:{self.port}/api/governance/dossier?space=default", timeout=20) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("default-src 'none'", resp.headers.get("Content-Security-Policy", ""))
            self.assertEqual(len(resp.headers.get("X-Claimthinking-Dossier-SHA256", "")), 64)
            html_body = resp.read().decode("utf-8")
            self.assertIn("Accepted SLA risk", html_body)
            self.assertIn("Approve rollout?", html_body)
