"""Deterministic unit and integration tests for Cost-Benefit Analysis (CT-B105)."""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from demo_vault import demo_ignore

from claimthinking.decision_models import (
    CBAInputError,
    compute_cba,
    compute_monte_carlo,
    compute_tornado,
    delete_cba_analysis,
    evaluate_cba_option,
    load_cba_analyses,
    save_cba_analysis,
    save_mcda_matrix,
)
from claimthinking.graph import load_vault
from claimthinking.models import VerificationStatus
from claimthinking.server import make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class CBAEngineTests(unittest.TestCase):
    def test_textbook_npv_tco_bcr_irr_and_payback(self) -> None:
        # Upfront cost 100 at Y0, annual benefit 40 for Y1..Y4, discount rate 10%.
        option = {
            "id": "opt-a",
            "label": "Project A",
            "items": [
                {"id": "capex", "label": "Capex", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 100, "base": 100, "high": 100},
                {"id": "rev", "label": "Savings", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 4, "low": 40, "base": 40, "high": 40},
            ],
        }
        ev = evaluate_cba_option(option, horizon_years=4, discount_rate=0.10, mc_iterations=200, mc_seed=1)
        base = ev["scenarios"]["base"]
        expected_pv_benefit = sum(40 / (1.10 ** t) for t in range(1, 5))
        self.assertAlmostEqual(base["pv_cost"], 100.0, places=2)
        self.assertAlmostEqual(base["pv_benefit"], expected_pv_benefit, places=2)
        self.assertAlmostEqual(base["npv"], expected_pv_benefit - 100.0, places=2)
        self.assertAlmostEqual(base["bcr"], expected_pv_benefit / 100.0, places=2)
        # Undiscounted payback: -100 + 40 + 40 + 40 -> recovers halfway through Y3 (2.5).
        self.assertEqual(base["payback_years"], 2.5)
        self.assertIsNotNone(base["discounted_payback_years"])
        self.assertGreater(base["discounted_payback_years"], base["payback_years"])
        # Verify IRR solves NPV(irr) ≈ 0.
        irr = base["irr"]
        self.assertIsNotNone(irr)
        npv_at_irr = -100.0 + sum(40 / ((1.0 + irr) ** t) for t in range(1, 5))
        self.assertAlmostEqual(npv_at_irr, 0.0, places=1)

    def test_irr_and_payback_none_when_never_recovers(self) -> None:
        option = {
            "id": "cost-only",
            "label": "Maintenance only",
            "items": [
                {"id": "c1", "label": "License", "direction": "cost", "recurrence": "annual", "start_year": 0, "end_year": 3, "low": 50, "base": 50, "high": 50},
            ],
        }
        base = evaluate_cba_option(option, horizon_years=3, discount_rate=0.05)["scenarios"]["base"]
        self.assertIsNone(base["irr"])
        self.assertIsNone(base["payback_years"])
        self.assertIsNone(base["discounted_payback_years"])

    def test_worst_and_best_scenarios_pair_opposite_directions(self) -> None:
        option = {
            "id": "opt-a",
            "label": "Automation",
            "items": [
                {"id": "capex", "label": "Capex", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 80, "base": 100, "high": 140},
                {"id": "save", "label": "Savings", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 3, "low": 30, "base": 50, "high": 70},
            ],
        }
        sc = evaluate_cba_option(option, horizon_years=3, discount_rate=0.0)["scenarios"]
        self.assertEqual(sc["worst"]["npv"], 90.0 - 140.0)   # -50
        self.assertEqual(sc["base"]["npv"], 150.0 - 100.0)   # +50
        self.assertEqual(sc["best"]["npv"], 210.0 - 80.0)    # +130

    def test_tornado_orders_largest_swing_first(self) -> None:
        items = [
            {"id": "small", "label": "Small", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 9, "base": 10, "high": 12},
            {"id": "big", "label": "Big", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 5, "low": 10, "base": 30, "high": 60},
        ]
        tornado = compute_tornado(items, horizon_years=5, discount_rate=0.0)
        self.assertEqual(tornado[0]["item_id"], "big")
        self.assertEqual(tornado[0]["swing"], 250.0)
        self.assertEqual(tornado[1]["swing"], 3.0)

    def test_monte_carlo_is_deterministic_by_seed(self) -> None:
        items = [
            {"id": "c", "label": "Cost", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 80, "base": 100, "high": 150},
            {"id": "b", "label": "Benefit", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 4, "low": 20, "base": 35, "high": 50},
        ]
        r1 = compute_monte_carlo(items, horizon_years=4, discount_rate=0.05, iterations=1000, seed=99)
        r2 = compute_monte_carlo(items, horizon_years=4, discount_rate=0.05, iterations=1000, seed=99)
        self.assertEqual(r1, r2)
        self.assertLessEqual(r1["p10_npv"], r1["p50_npv"])
        self.assertLessEqual(r1["p50_npv"], r1["p90_npv"])
        self.assertGreaterEqual(r1["prob_positive_npv"], 0.0)
        self.assertLessEqual(r1["prob_positive_npv"], 100.0)


class CBAEvidenceAndStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.space_dir = Path(self.tmp.name) / "space"
        self.space_dir.mkdir(parents=True)
        self.vault = load_vault(EXO_VAULT)
        self.verified_cid = next(
            cid for cid, c in sorted(self.vault.claims.items())
            if c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_evidence_classification_and_findings_against_real_vault(self) -> None:
        case = {
            "currency": "EUR",
            "horizon_years": 3,
            "discount_rate": 0.08,
            "options": [
                {
                    "id": "opt-a",
                    "label": "Option A",
                    "items": [
                        {"id": "i1", "label": "Verified item", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 40, "base": 40, "high": 40, "claim_ids": [self.verified_cid]},
                        {"id": "i2", "label": "Broken ref", "direction": "cost", "recurrence": "one_time", "start_year": 0, "end_year": 0, "low": 20, "base": 20, "high": 20, "claim_ids": ["C-999"]},
                        {"id": "i3", "label": "Estimate", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 3, "low": 10, "base": 30, "high": 40, "source_author": "CFO"},
                        {"id": "i4", "label": "Unsourced", "direction": "benefit", "recurrence": "one_time", "start_year": 1, "end_year": 1, "low": 5, "base": 10, "high": 20},
                    ],
                }
            ],
            "non_monetary": {},
        }
        res = compute_cba(case, vault=self.vault)
        statuses = {it["id"]: it["evidence_status"] for it in res["options"][0]["items"]}
        self.assertEqual(statuses["i1"], "verified_quote")
        self.assertEqual(statuses["i2"], "broken_claim_ref")
        self.assertEqual(statuses["i3"], "attributed_estimate")
        self.assertEqual(statuses["i4"], "unverified")
        codes = {f["code"] for f in res["findings"]}
        self.assertIn("CBA-UNVERIFIED-CLAIM-REF", codes)
        self.assertIn("CBA-UNVERIFIED-KEY-FIGURE", codes)
        self.assertIn("CBA-MAJORITY-UNSOURCED", codes)
        self.assertIn("CBA-NEGATIVE-WORST-CASE", codes)
        self.assertIn("CBA-NO-NON-MONETARY-LINK", codes)

    def test_monetary_vs_non_monetary_pairs_with_mcda_and_computes_pareto(self) -> None:
        mcda = save_mcda_matrix(self.space_dir, {
            "title": "Non-monetary score",
            "options": [{"id": "opt-a", "label": "A"}, {"id": "opt-b", "label": "B"}],
            "criteria": [{"id": "fit", "name": "Fit", "weight": 1.0, "is_benefit": True}],
            "cells": [
                {"option_id": "opt-a", "criterion_id": "fit", "score": 9},
                {"option_id": "opt-b", "criterion_id": "fit", "score": 5},
            ],
        }, researcher="Alex")
        cba = save_cba_analysis(self.space_dir, {
            "title": "Investment case",
            "horizon_years": 3,
            "discount_rate": 0.05,
            "options": [
                {"id": "opt-a", "label": "A", "items": [{"id": "n", "label": "Net", "direction": "benefit", "recurrence": "one_time", "start_year": 0, "base": 100}]},
                {"id": "opt-b", "label": "B", "items": [{"id": "n", "label": "Net", "direction": "benefit", "recurrence": "one_time", "start_year": 0, "base": 80}]},
            ],
            "non_monetary": {"linked_mcda_id": mcda["id"]},
        }, researcher="Alex", vault=self.vault, mcda_matrices=[mcda])
        rows = {r["option_id"]: r for r in cba["analysis"]["monetary_vs_non_monetary"]}
        self.assertEqual(rows["opt-a"]["mcda_score"], 100.0)
        self.assertTrue(rows["opt-a"]["pareto_optimal"])
        self.assertFalse(rows["opt-b"]["pareto_optimal"])

    def test_missing_tlp_defaults_to_red_and_export_returns_empty(self) -> None:
        saved = save_cba_analysis(self.space_dir, {
            "title": "Private capex",
            "options": [{"id": "a", "label": "A", "items": [{"id": "c", "label": "Cost", "direction": "cost", "base": 10}]}],
        }, researcher="CFO")
        self.assertEqual(saved["tlp"], "TLP:RED")
        self.assertEqual(len(load_cba_analyses(self.space_dir, for_export=False)), 1)
        self.assertEqual(load_cba_analyses(self.space_dir, for_export=True), [])

    def test_invalid_bounds_rejected(self) -> None:
        with self.assertRaises(CBAInputError):
            save_cba_analysis(self.space_dir, {
                "title": "Bad bounds",
                "options": [{"id": "a", "label": "A", "items": [{"id": "c", "label": "Cost", "direction": "cost", "low": 50, "base": 30, "high": 60}]}],
            }, researcher="Alex")


class CBAHttpTests(unittest.TestCase):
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

    def test_save_and_delete_cba_endpoints(self) -> None:
        payload = {
            "space_id": "default",
            "researcher": "Alexander",
            "title": "ERP cloud migration",
            "currency": "EUR",
            "horizon_years": 5,
            "discount_rate": 0.08,
            "options": [
                {
                    "id": "opt-a",
                    "label": "Vendor A",
                    "items": [
                        {"id": "capex", "label": "Setup", "direction": "cost", "recurrence": "one_time", "start_year": 0, "low": 40000, "base": 50000, "high": 65000, "source_author": "Quote #1"},
                        {"id": "save", "label": "Annual savings", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 5, "low": 15000, "base": 22000, "high": 30000, "source_author": "Controlling"},
                    ],
                }
            ],
        }
        status, res = self.post("/api/cba/save", payload)
        self.assertEqual(status, 200)
        cid = res["cba"]["id"]
        self.assertEqual(cid, "CBA-001")
        self.assertEqual(len(res["workspace"]["cba"]), 1)
        self.assertGreater(res["cba"]["analysis"]["options"][0]["scenarios"]["base"]["npv"], 0.0)

        status, deleted = self.post("/api/cba/delete", {"space_id": "default", "id": cid})
        self.assertEqual(status, 200)
        self.assertEqual(deleted["deleted"], cid)
        self.assertEqual(deleted["workspace"]["cba"], [])
