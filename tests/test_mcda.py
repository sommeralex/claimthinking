"""Deterministic unit and integration tests for MCDA engine & lock store (CT-B104)."""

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

from claimthinking.decision_models import (
    MCDAInputError,
    compute_concordance,
    compute_mcda,
    compute_pareto_frontier,
    compute_sensitivity_analysis,
    compute_topsis,
    compute_weighted_sum,
    criteria_fingerprint,
    delete_mcda_matrix,
    load_mcda_matrices,
    lock_mcda_criteria,
    save_mcda_matrix,
    simulate_mcda,
)
from demo_vault import demo_ignore
from claimthinking.graph import load_vault
from claimthinking.mcp_access import restrict_vault
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "mcda_shared_v1.json"
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class SharedFixtureParityTests(unittest.TestCase):
    """Verify exact numerical parity with `peacethinking.ai/app/lib/math/mcda.ts`."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_schema_header(self) -> None:
        self.assertEqual(self.fixture["schema"], "ecosystem-math-mcda-v1")
        self.assertGreaterEqual(len(self.fixture["cases"]), 7)

    def test_all_cases_match_peacethinking_mcda_ts(self) -> None:
        for case in self.fixture["cases"]:
            name = case["name"]
            inp = case["input"]
            exp = case["expected"]
            with self.subTest(case=name):
                # TOPSIS
                t = compute_topsis(inp)
                et = exp["topsis"]
                self.assertEqual(t["winner"], et["winner"])
                self.assertEqual(len(t["ranking"]), len(et["ranking"]))
                for got_r, exp_r in zip(t["ranking"], et["ranking"]):
                    self.assertEqual(got_r["option_id"], exp_r["optionId"])
                    self.assertEqual(got_r["closeness_coefficient"], exp_r["closenessCoefficient"])
                    self.assertEqual(got_r["distance_to_best"], exp_r["distanceToBest"])
                    self.assertEqual(got_r["distance_to_worst"], exp_r["distanceToWorst"])
                    self.assertEqual(got_r["rank"], exp_r["rank"])
                    self.assertEqual(got_r["is_winner"], exp_r["isWinner"])

                # Pareto
                p = compute_pareto_frontier(inp)
                ep = exp["pareto"]
                self.assertEqual(p["frontier_option_ids"], ep["frontierOptionIds"])
                self.assertEqual(p["dominated_option_ids"], ep["dominatedOptionIds"])
                self.assertEqual(
                    [{"dominated_id": r["dominated_id"], "dominated_by": r["dominated_by"]} for r in p["dominance_relations"]],
                    [{"dominated_id": r["dominatedId"], "dominated_by": r["dominatedBy"]} for r in ep["dominanceRelations"]],
                )

                # Sensitivity (exact parity on coarse grid & classification)
                s = compute_sensitivity_analysis(inp)
                es = exp["sensitivity"]
                self.assertEqual(s["current_winner_id"], es["currentWinnerId"])
                self.assertEqual(s["overall_stability"], es["overallStability"])
                self.assertEqual(len(s["criterion_sensitivities"]), len(es["criterionSensitivities"]))
                for got_s, exp_s in zip(s["criterion_sensitivities"], es["criterionSensitivities"]):
                    self.assertEqual(got_s["criterion_id"], exp_s["criterionId"])
                    self.assertEqual(got_s["current_weight"], exp_s["currentWeight"])
                    self.assertEqual(got_s["critical_weight_delta"], exp_s["criticalWeightDelta"])
                    self.assertEqual(got_s["stability"], exp_s["stability"])

                # Concordance
                c = compute_concordance(inp)
                ec = exp["concordance"]
                self.assertEqual(c["kernel"], ec["kernel"])
                self.assertEqual(len(c["pairs"]), len(ec["pairs"]))
                for got_p, exp_p in zip(c["pairs"], ec["pairs"]):
                    self.assertEqual(got_p["option1_id"], exp_p["option1Id"])
                    self.assertEqual(got_p["option2_id"], exp_p["option2Id"])
                    self.assertEqual(got_p["concordance_index"], exp_p["concordanceIndex"])
                    self.assertEqual(got_p["discordance_index"], exp_p["discordanceIndex"])
                    self.assertEqual(got_p["outranks"], exp_p["outranks"])


class WeightedSumAndTippingPointTests(unittest.TestCase):
    def test_weighted_sum_benefit_and_cost(self) -> None:
        matrix = {
            "option_ids": ["A", "B", "C"],
            "criteria": [
                {"id": "cost", "name": "Cost", "weight": 0.5, "is_benefit": False},
                {"id": "quality", "name": "Quality", "weight": 0.5, "is_benefit": True},
            ],
            "cells": [
                {"option_id": "A", "criterion_id": "cost", "score": 100},
                {"option_id": "A", "criterion_id": "quality", "score": 10},
                {"option_id": "B", "criterion_id": "cost", "score": 200},
                {"option_id": "B", "criterion_id": "quality", "score": 5},
                {"option_id": "C", "criterion_id": "cost", "score": 150},
                {"option_id": "C", "criterion_id": "quality", "score": 7.5},
            ],
        }
        ws = compute_weighted_sum(matrix)
        self.assertEqual(ws["winner"], "A")
        scores = {r["option_id"]: r["weighted_score"] for r in ws["ranking"]}
        self.assertEqual(scores["A"], 100.0)
        self.assertEqual(scores["C"], 50.0)
        self.assertEqual(scores["B"], 0.0)

    def test_weighted_sum_equal_scores_edge_case(self) -> None:
        matrix = {
            "option_ids": ["A", "B"],
            "criteria": [{"id": "c1", "name": "Same", "weight": 1.0, "is_benefit": True}],
            "cells": [
                {"option_id": "A", "criterion_id": "c1", "score": 7},
                {"option_id": "B", "criterion_id": "c1", "score": 7},
            ],
        }
        ws = compute_weighted_sum(matrix)
        self.assertEqual(ws["ranking"][0]["weighted_score"], 100.0)
        self.assertEqual(ws["ranking"][1]["weighted_score"], 100.0)
        self.assertEqual(ws["ranking"][1]["rank"], 1)

    def test_tipping_point_binary_search_actually_flips_winner(self) -> None:
        matrix = {
            "option_ids": ["A", "B", "C"],
            "criteria": [
                {"id": "cost", "name": "Cost", "weight": 0.6, "is_benefit": False},
                {"id": "quality", "name": "Quality", "weight": 0.4, "is_benefit": True},
            ],
            "cells": [
                {"option_id": "A", "criterion_id": "cost", "score": 2},
                {"option_id": "A", "criterion_id": "quality", "score": 4},
                {"option_id": "B", "criterion_id": "cost", "score": 5},
                {"option_id": "B", "criterion_id": "quality", "score": 7},
                {"option_id": "C", "criterion_id": "cost", "score": 8},
                {"option_id": "C", "criterion_id": "quality", "score": 10},
            ],
        }
        sens = compute_sensitivity_analysis(matrix)
        winner = sens["current_winner_id"]
        flipped_any = False
        for row in sens["criterion_sensitivities"]:
            td = row["tipping_delta"]
            if td is None:
                continue
            flipped_any = True
            eps = 0.01
            # Slightly less change keeps winner; slightly past tipping_delta flips it.
            w_before = max(0.0, row["current_weight"] + td - (eps if td > 0 else -eps))
            w_after = max(0.0, row["current_weight"] + td + (eps if td > 0 else -eps))
            m_before = {**matrix, "criteria": [
                {**c, "weight": w_before} if c["id"] == row["criterion_id"] else c for c in matrix["criteria"]
            ]}
            m_after = {**matrix, "criteria": [
                {**c, "weight": w_after} if c["id"] == row["criterion_id"] else c for c in matrix["criteria"]
            ]}
            self.assertEqual(compute_topsis(m_before)["winner"], winner)
            self.assertNotEqual(compute_topsis(m_after)["winner"], winner)
            self.assertEqual(compute_topsis(m_after)["winner"], row["new_winner_id"])
        self.assertTrue(flipped_any)

    def test_combined_compute_mcda_contains_all_sections(self) -> None:
        matrix = {
            "option_ids": ["A", "B"],
            "criteria": [
                {"id": "c1", "name": "Benefit", "weight": 0.7, "is_benefit": True},
                {"id": "c2", "name": "Cost", "weight": 0.3, "is_benefit": False},
            ],
            "cells": [
                {"option_id": "A", "criterion_id": "c1", "score": 8},
                {"option_id": "A", "criterion_id": "c2", "score": 5},
                {"option_id": "B", "criterion_id": "c1", "score": 6},
                {"option_id": "B", "criterion_id": "c2", "score": 2},
            ],
        }
        res = compute_mcda(matrix)
        for key in ("weighted_sum", "topsis", "pareto", "sensitivity", "concordance", "explanations"):
            self.assertIn(key, res)


class MCDAStoreAndLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.space_dir = Path(self.tmp.name) / "space"
        self.space_dir.mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    @staticmethod
    def _sample_payload(**overrides):
        base = {
            "title": "ERP vendor selection",
            "question": "Which ERP fits best?",
            "options": [
                {"id": "vendor-a", "label": "Vendor A"},
                {"id": "vendor-b", "label": "Vendor B"},
            ],
            "criteria": [
                {"id": "cost", "name": "TCO", "weight": 0.4, "is_benefit": False},
                {"id": "fit", "name": "Functional fit", "weight": 0.6, "is_benefit": True},
            ],
            "cells": [
                {"option_id": "vendor-a", "criterion_id": "cost", "score": 120},
                {"option_id": "vendor-a", "criterion_id": "fit", "score": 7},
                {"option_id": "vendor-b", "criterion_id": "cost", "score": 180},
                {"option_id": "vendor-b", "criterion_id": "fit", "score": 9},
            ],
        }
        base.update(overrides)
        return base

    def test_missing_tlp_defaults_to_red_and_export_hides_matrices(self) -> None:
        saved = save_mcda_matrix(self.space_dir, self._sample_payload(), researcher="Alex")
        self.assertEqual(saved["id"], "MCDA-001")
        self.assertEqual(saved["tlp"], "TLP:RED")
        self.assertEqual(len(load_mcda_matrices(self.space_dir, for_export=False)), 1)
        self.assertEqual(load_mcda_matrices(self.space_dir, for_export=True), [])

    def test_criteria_lock_enforces_reason_and_records_history(self) -> None:
        created = save_mcda_matrix(self.space_dir, self._sample_payload(), researcher="Alex")
        expected_fp = criteria_fingerprint(created["criteria"])
        locked = lock_mcda_criteria(self.space_dir, created["id"], researcher="CFO", note="Pre-bid lock")
        self.assertTrue(locked["criteria_lock"]["locked"])
        self.assertEqual(locked["criteria_lock"]["criteria_sha256"], expected_fp)
        self.assertFalse(locked["post_lock_changes"])

        # Score-only edit while locked succeeds with zero history entry.
        score_edit = self._sample_payload(id=created["id"])
        score_edit["cells"][0]["score"] = 110
        after_score = save_mcda_matrix(self.space_dir, score_edit, researcher="Analyst")
        self.assertFalse(after_score["post_lock_changes"])
        self.assertEqual(after_score["weight_history"], [])

        # Weight edit without reason is rejected.
        bad_edit = self._sample_payload(id=created["id"])
        bad_edit["criteria"][0]["weight"] = 0.7
        with self.assertRaises(MCDAInputError):
            save_mcda_matrix(self.space_dir, bad_edit, researcher="Manager")

        # Weight edit with reason succeeds and appends permanent history.
        good_edit = dict(bad_edit, change_reason="Board raised TCO priority after budget freeze")
        after_change = save_mcda_matrix(self.space_dir, good_edit, researcher="Manager")
        self.assertTrue(after_change["post_lock_changes"])
        self.assertEqual(len(after_change["weight_history"]), 1)
        entry = after_change["weight_history"][0]
        self.assertEqual(entry["changed_by"], "Manager")
        self.assertEqual(entry["previous_criteria_sha256"], expected_fp)
        self.assertNotEqual(entry["new_criteria_sha256"], expected_fp)
        self.assertTrue(any(d["field"] == "weight" and d["before"] == 0.4 and d["after"] == 0.7 for d in entry["changes"]))

    def test_simulate_is_non_destructive_and_delete_removes_file(self) -> None:
        created = save_mcda_matrix(self.space_dir, self._sample_payload(), researcher="Alex")
        file_path = self.space_dir / "reviews" / "mcda" / f"{created['id']}.md"
        before_text = file_path.read_text(encoding="utf-8")
        sim = simulate_mcda(self.space_dir, created["id"], {"cost": 5.0, "fit": 0.1})
        self.assertEqual(sim["topsis"]["winner"], "vendor-a")
        self.assertEqual(file_path.read_text(encoding="utf-8"), before_text)
        delete_mcda_matrix(self.space_dir, created["id"])
        self.assertFalse(file_path.exists())

    def test_restricted_mcp_vault_has_no_mcda_leak(self) -> None:
        save_mcda_matrix(self.space_dir, self._sample_payload(title="Top Secret Merger"), researcher="CEO")
        vault = load_vault(EXO_VAULT)
        restricted, _ = restrict_vault(vault, TLPLevel.CLEAR)
        self.assertNotIn("Top Secret Merger", json.dumps(restricted.to_dict() if hasattr(restricted, "to_dict") else list(restricted.hypotheses)))


class MCDAHttpTests(unittest.TestCase):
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

    def test_save_lock_simulate_and_delete_endpoints(self) -> None:
        payload = {
            "space_id": "default",
            "researcher": "Alexander",
            "title": "Instrument upgrade",
            "options": [
                {"id": "opt-a", "label": "Upgrade A"},
                {"id": "opt-b", "label": "Upgrade B"},
            ],
            "criteria": [
                {"id": "cost", "name": "Cost", "weight": 0.4, "is_benefit": False},
                {"id": "precision", "name": "Precision", "weight": 0.6, "is_benefit": True},
            ],
            "cells": [
                {"option_id": "opt-a", "criterion_id": "cost", "score": 50},
                {"option_id": "opt-a", "criterion_id": "precision", "score": 6},
                {"option_id": "opt-b", "criterion_id": "cost", "score": 100},
                {"option_id": "opt-b", "criterion_id": "precision", "score": 9},
            ],
        }
        status, res = self.post("/api/mcda/save", payload)
        self.assertEqual(status, 200)
        mid = res["matrix"]["id"]
        self.assertEqual(mid, "MCDA-001")
        self.assertEqual(len(res["workspace"]["mcda"]), 1)

        status, res = self.post("/api/mcda/lock", {"space_id": "default", "id": mid, "researcher": "Board"})
        self.assertEqual(status, 200)
        self.assertTrue(res["matrix"]["criteria_lock"]["locked"])

        # Attempting weight edit without reason returns 400.
        bad = {**payload, "id": mid, "criteria": [
            {"id": "cost", "name": "Cost", "weight": 0.9, "is_benefit": False},
            {"id": "precision", "name": "Precision", "weight": 0.1, "is_benefit": True},
        ]}
        status, err = self.post("/api/mcda/save", bad)
        self.assertEqual(status, 400)
        self.assertEqual(err["code"], "bad_input")

        # Simulate does not modify stored weights.
        status, sim = self.post("/api/mcda/simulate", {
            "space_id": "default",
            "id": mid,
            "weight_overrides": {"cost": 5.0, "precision": 0.1},
        })
        self.assertEqual(status, 200)
        self.assertEqual(sim["analysis"]["topsis"]["winner"], "opt-a")
        self.assertEqual(load_mcda_matrices(self.root)[0]["criteria"][0]["weight"], 0.4)

        status, deleted = self.post("/api/mcda/delete", {"space_id": "default", "id": mid})
        self.assertEqual(status, 200)
        self.assertEqual(deleted["deleted"], mid)
        self.assertEqual(deleted["workspace"]["mcda"], [])
