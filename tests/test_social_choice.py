"""Parity, unit, store, and HTTP tests for CT-B109 social choice & calibration."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.decision_models import (
    CalibrationInputError,
    VotingInputError,
    apply_platt_scaling,
    compute_brier_decomposition,
    compute_ece,
    delete_forecast,
    delete_vote,
    evaluate_committee_vote,
    fit_platt_scaling,
    load_calibration_payload,
    load_votes,
    resolve_forecast,
    save_forecast,
    save_vote,
    tally_approval,
    tally_condorcet,
    tally_instant_runoff,
    tally_weighted,
    validate_ranked_ballot,
    validate_weighted_ballot,
)
from claimthinking.server import build_workspace_payload, make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "social_choice_calibration_shared_v1.json"
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestPeacethinkingSocialChoiceAndCalibrationParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.vectors = cls.fixture["vectors"]

    def test_irv_parity(self) -> None:
        for name, case in self.vectors["irv"].items():
            with self.subTest(case=name):
                inp = case["input"]
                self.assertEqual(tally_instant_runoff(inp["ballots"], inp["optionIds"]), case["expected"])

    def test_condorcet_parity(self) -> None:
        for name, case in self.vectors["condorcet"].items():
            with self.subTest(case=name):
                inp = case["input"]
                self.assertEqual(tally_condorcet(inp["ballots"], inp["optionIds"]), case["expected"])

    def test_approval_and_weighted_parity(self) -> None:
        for name, case in self.vectors["approval"].items():
            with self.subTest(approval=name):
                inp = case["input"]
                self.assertEqual(tally_approval(inp["ballots"], inp["optionIds"]), case["expected"])
        w = self.vectors["weighted"]["budget_100"]
        inp = w["input"]
        self.assertEqual(tally_weighted(inp["ballots"], inp["optionIds"], inp["pointBudget"]), w["expected"])

    def test_ballot_validation_parity(self) -> None:
        for name, case in self.vectors["validate_ranked_ballot"].items():
            with self.subTest(ranked=name):
                self.assertEqual(validate_ranked_ballot(case["input"]["ballot"], case["input"]["optionIds"]), case["expected"])
        for name, case in self.vectors["validate_weighted_ballot"].items():
            with self.subTest(weighted=name):
                self.assertEqual(
                    validate_weighted_ballot(
                        case["input"]["ballot"],
                        case["input"]["optionIds"],
                        case["input"]["pointBudget"],
                    ),
                    case["expected"],
                )

    def test_ece_platt_and_brier_parity(self) -> None:
        for name, case in self.vectors["ece"].items():
            with self.subTest(ece=name):
                self.assertEqual(compute_ece(case["input"]["predictions"], case["input"]["numBins"]), case["expected"])

        p12 = self.vectors["platt_scaling"]["fit_12"]
        self.assertEqual(
            fit_platt_scaling(
                p12["input"]["predictions"],
                p12["input"]["learningRate"],
                p12["input"]["maxIterations"],
            ),
            p12["expected"],
        )
        apps = self.vectors["platt_scaling"]["apply_samples"]
        self.assertEqual(
            [apply_platt_scaling(x, apps["input"]["params"]) for x in apps["input"]["samples"]],
            apps["expected"],
        )
        pfew = self.vectors["platt_scaling"]["too_few"]
        self.assertEqual(fit_platt_scaling(pfew["input"]["predictions"]), pfew["expected"])

        for name, case in self.vectors["brier_decomposition"].items():
            with self.subTest(brier=name):
                self.assertEqual(
                    compute_brier_decomposition(case["input"]["predictions"], case["input"]["numBins"]),
                    case["expected"],
                )

    def test_committee_diagnostics_flag_cycle_and_divergence(self) -> None:
        cycle_case = self.vectors["condorcet"]["paradox_cycle"]["input"]
        res_cycle = evaluate_committee_vote("ranked", cycle_case["ballots"], cycle_case["optionIds"])
        self.assertIn("VOTE-CONDORCET-CYCLE", {f["code"] for f in res_cycle["findings"]})

        div_case = self.vectors["irv"]["condorcet_vs_irv_divergence"]["input"]
        res_div = evaluate_committee_vote("ranked", div_case["ballots"], div_case["optionIds"])
        self.assertIn("VOTE-METHOD-DIVERGENCE", {f["code"] for f in res_div["findings"]})
        self.assertEqual(res_div["winner"], "A")
        self.assertEqual(res_div["condorcet_winner"], "B")


class TestSocialChoiceStoreAndHTTP(unittest.TestCase):
    def test_voting_and_calibration_stores_respect_tlp_red(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            v1 = save_vote(
                space,
                {
                    "title": "Secret vote",
                    "method": "approval",
                    "option_ids": ["A", "B"],
                    "ballots": [{"participantId": "m1", "approvedOptionIds": ["A"]}],
                },
            )
            self.assertEqual(v1["tlp"], "TLP:RED")
            save_vote(
                space,
                {
                    "title": "Public vote",
                    "method": "approval",
                    "option_ids": ["A", "B"],
                    "tlp": "TLP:CLEAR",
                    "ballots": [{"participantId": "m1", "approvedOptionIds": ["B"]}],
                },
            )
            self.assertEqual(len(load_votes(space, for_export=False)), 2)
            self.assertEqual([v["id"] for v in load_votes(space, for_export=True)], ["VOTE-002"])
            delete_vote(space, v1["id"])
            self.assertEqual(len(load_votes(space)), 1)
            with self.assertRaises(VotingInputError):
                save_vote(space, {"title": "", "method": "approval", "option_ids": ["A", "B"], "ballots": []})

            c1 = save_forecast(space, {"statement": "Internal ship date", "probability": 0.7})
            self.assertEqual(c1["tlp"], "TLP:RED")
            resolve_forecast(space, c1["id"], True, note="Hit target")
            c2 = save_forecast(space, {"statement": "Public milestone", "probability": 0.6, "tlp": "TLP:CLEAR"})
            resolve_forecast(space, c2["id"], False)

            full = load_calibration_payload(space, for_export=False)
            self.assertEqual(full["resolved_count"], 2)
            self.assertGreater(full["brier"]["brierScore"], 0)
            exp = load_calibration_payload(space, for_export=True)
            self.assertEqual([f["id"] for f in exp["forecasts"]], ["CAL-002"])
            delete_forecast(space, c1["id"])
            with self.assertRaises(CalibrationInputError):
                save_forecast(space, {"statement": "Invalid prob", "probability": 1.5})

    def test_demo_austria_bjr_loads_vote_and_calibration(self) -> None:
        ws = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=False)
        self.assertIn("VOTE-001", [v["id"] for v in ws["voting"]])
        v1 = next(v for v in ws["voting"] if v["id"] == "VOTE-001")
        self.assertEqual(v1["evaluation"]["condorcet_winner"], "Phased Hybrid Pilot")
        self.assertEqual(ws["calibration"]["resolved_count"], 1)
        self.assertEqual(ws["calibration"]["open_count"], 1)

    def test_http_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            for d in ("papers", "claims", "hypotheses"):
                (vault / d).mkdir()
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vault))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                def post(path: str, payload: dict) -> dict:
                    req = Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=5) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                saved_v = post(
                    "/api/voting/save",
                    {
                        "title": "Supplier choice",
                        "method": "approval",
                        "option_ids": ["S1", "S2"],
                        "ballots": [{"participantId": "cfo", "approvedOptionIds": ["S1"]}],
                    },
                )
                vid = saved_v["vote"]["id"]
                self.assertEqual(saved_v["vote"]["evaluation"]["winner"], "S1")
                ev = post(
                    "/api/voting/evaluate",
                    {
                        "method": "approval",
                        "option_ids": ["S1", "S2"],
                        "ballots": [{"participantId": "cfo", "approvedOptionIds": ["S2"]}],
                    },
                )
                self.assertEqual(ev["evaluation"]["winner"], "S2")
                self.assertEqual(post("/api/voting/delete", {"id": vid})["workspace"]["voting"], [])

                saved_c = post("/api/calibration/save", {"statement": "Launch on time", "probability": 0.8})
                cid = saved_c["forecast"]["id"]
                res_c = post("/api/calibration/resolve", {"id": cid, "actual_outcome": True})
                self.assertEqual(res_c["workspace"]["calibration"]["resolved_count"], 1)
                self.assertEqual(post("/api/calibration/delete", {"id": cid})["workspace"]["calibration"]["forecasts"], [])

                with self.assertRaises(HTTPError) as ctx:
                    post("/api/calibration/save", {"statement": "Bad", "probability": 2.0})
                self.assertEqual(ctx.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
