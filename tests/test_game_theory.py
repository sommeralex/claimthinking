"""Parity, unit, store, and HTTP tests for CT-B108 game theory & strategic models."""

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
    GameTheoryInputError,
    analyze_batna,
    analyze_chicken_game,
    analyze_principal_agent,
    analyze_prisoners_dilemma,
    analyze_repeated_game,
    analyze_stag_hunt,
    compute_adjusted_winner,
    compute_deep_uncertainty,
    compute_envy_freeness,
    compute_gini,
    compute_kalai_smorodinsky,
    compute_knaster_sealed_bids,
    compute_maximin,
    compute_nash_bargaining,
    compute_optimal_stopping,
    compute_shapley_values,
    compute_zopa,
    delete_game_analysis,
    load_game_analyses,
    save_game_analysis,
)
from claimthinking.server import build_workspace_payload, make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "gametheory_shared_v1.json"
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestPeacethinkingGameTheoryParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.vectors = cls.fixture["vectors"]

    def test_nash_and_kalai_smorodinsky_parity(self) -> None:
        for case_name, case in self.vectors["nash_bargaining"].items():
            with self.subTest(case=case_name):
                inp = case["input"]
                got = compute_nash_bargaining(
                    inp["players"],
                    inp["feasibleOutcomes"],
                    inp.get("bargainingPowers"),
                )
                self.assertEqual(got, case["expected"])

        ks = self.vectors["kalai_smorodinsky"]["basic"]
        got_ks = compute_kalai_smorodinsky(ks["input"]["players"], ks["input"]["feasibleOutcomes"])
        self.assertEqual(got_ks, ks["expected"])

    def test_batna_and_zopa_parity(self) -> None:
        b = self.vectors["batna"]
        self.assertEqual(analyze_batna(b["input"]), b["expected"])
        for name, z in self.vectors["zopa"].items():
            with self.subTest(zopa=name):
                self.assertEqual(compute_zopa(z["input"]), z["expected"])

    def test_non_cooperative_games_parity(self) -> None:
        for name, case in self.vectors["prisoners_dilemma"].items():
            with self.subTest(pd=name):
                self.assertEqual(analyze_prisoners_dilemma(case["input"]), case["expected"])
        sh = self.vectors["stag_hunt"]
        self.assertEqual(analyze_stag_hunt(sh["input"]), sh["expected"])
        ch = self.vectors["chicken_game"]
        self.assertEqual(analyze_chicken_game(ch["input"]), ch["expected"])
        for name, case in self.vectors["repeated_game"].items():
            with self.subTest(rep=name):
                self.assertEqual(
                    analyze_repeated_game(case["input"]["game"], case["input"]["discountFactor"]),
                    case["expected"],
                )

    def test_fairness_and_shapley_parity(self) -> None:
        for name, case in self.vectors["gini"].items():
            with self.subTest(gini=name):
                self.assertEqual(compute_gini(case["input"]["labels"], case["input"]["values"]), case["expected"])
        mm = self.vectors["maximin"]
        self.assertEqual(compute_maximin(mm["input"]), mm["expected"])
        for name, case in self.vectors["envy_freeness"].items():
            with self.subTest(envy=name):
                self.assertEqual(compute_envy_freeness(case["input"]), case["expected"])

        s3 = self.vectors["shapley_values"]["exact_3"]
        table3 = s3["input"]["table"]
        got3 = compute_shapley_values(
            s3["input"]["participantIds"],
            lambda c: table3.get(",".join(sorted(c)), 0),
        )
        self.assertEqual(got3, s3["expected"])

        s6 = self.vectors["shapley_values"]["mc_6"]
        w6 = s6["input"]["weights"]

        def fn6(c):
            total = sum(w6[pid] for pid in c)
            return 100 + total if total >= 7 else total * 2

        got6 = compute_shapley_values(s6["input"]["participantIds"], fn6, s6["input"]["numSamples"])
        self.assertEqual(got6, s6["expected"])

    def test_fair_division_parity(self) -> None:
        aw = self.vectors["adjusted_winner"]
        self.assertEqual(compute_adjusted_winner(aw["input"]), aw["expected"])
        kn = self.vectors["knaster_sealed_bids"]
        self.assertEqual(compute_knaster_sealed_bids(kn["input"]), kn["expected"])


class TestRationalDecisionExtensions(unittest.TestCase):
    def test_principal_agent_detects_divergence_and_veto(self) -> None:
        res = analyze_principal_agent(
            stakeholders=[
                {"id": "board", "name": "Board", "is_principal": True, "has_veto": False},
                {"id": "it", "name": "IT Ops", "is_principal": False, "has_veto": True, "status_quo_payoff": 1},
            ],
            options=[{"id": "a", "name": "Modernize"}, {"id": "b", "name": "Keep Legacy"}],
            payoffs={"board": {"a": 8, "b": 2}, "it": {"a": -2, "b": 5}},
        )
        self.assertEqual(res["best_org_option_id"], "a")
        self.assertEqual(len(res["divergent_agents"]), 1)
        self.assertEqual(res["divergent_agents"][0]["incentive_gap"], 7.0)
        self.assertEqual(len(res["veto_risks"]), 1)
        self.assertEqual(res["implementation_risk"], "high")
        codes = {f["code"] for f in res["findings"]}
        self.assertEqual(codes, {"GT-PRINCIPAL-AGENT-DIVERGENCE", "GT-VETO-BLOCKER"})

    def test_optimal_stopping_exact_and_simulation(self) -> None:
        r3 = compute_optimal_stopping(3)
        self.assertEqual(r3["explore_count"], 1)
        r10 = compute_optimal_stopping(10, explored_so_far=2)
        self.assertEqual(r10["explore_count"], 3)
        self.assertEqual(r10["phase"], "explore")
        r100 = compute_optimal_stopping(100)
        self.assertAlmostEqual(r100["explore_ratio"], 0.37, delta=0.02)
        sim = compute_optimal_stopping(6, candidate_scores=[3, 5, 2, 9, 4, 8])
        self.assertEqual(sim["simulation"]["selected_position"], 4)
        self.assertTrue(sim["simulation"]["found_optimum"])

    def test_deep_uncertainty_criteria(self) -> None:
        res = compute_deep_uncertainty(
            options=[{"id": "expand", "name": "Expand"}, {"id": "pilot", "name": "Pilot"}, {"id": "hold", "name": "Hold"}],
            states=[{"id": "boom", "name": "Boom"}, {"id": "bust", "name": "Bust"}],
            payoffs={
                "expand": {"boom": 102, "bust": -40},
                "pilot": {"boom": 55, "bust": 5},
                "hold": {"boom": 10, "bust": 10},
            },
            hurwicz_alpha=0.5,
        )
        self.assertEqual(res["winners"]["wald_maximin"], "hold")
        self.assertEqual(res["winners"]["savage_minimax_regret"], "pilot")
        self.assertEqual(res["winners"]["laplace"], "expand")
        self.assertEqual(res["regret_matrix"]["pilot"]["boom"], 47.0)
        self.assertFalse(res["unanimous"])


class TestGameTheoryStoreAndHTTP(unittest.TestCase):
    def test_store_defaults_tlp_red_and_omits_on_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            saved = save_game_analysis(
                space,
                {"title": "Secret hiring rule", "kind": "optimal_stopping", "params": {"total_candidates": 12}},
                researcher="Alex",
            )
            self.assertEqual(saved["id"], "GT-001")
            self.assertEqual(saved["tlp"], "TLP:RED")
            save_game_analysis(
                space,
                {
                    "title": "Public benchmark",
                    "kind": "optimal_stopping",
                    "tlp": "TLP:CLEAR",
                    "params": {"total_candidates": 8},
                },
                researcher="Alex",
            )
            self.assertEqual(len(load_game_analyses(space, for_export=False)), 2)
            exported = load_game_analyses(space, for_export=True)
            self.assertEqual([i["id"] for i in exported], ["GT-002"])
            delete_game_analysis(space, "GT-001")
            self.assertEqual([i["id"] for i in load_game_analyses(space)], ["GT-002"])
            with self.assertRaises(GameTheoryInputError):
                save_game_analysis(space, {"title": "", "kind": "optimal_stopping", "params": {}})

    def test_demo_austria_bjr_loads_gt_001(self) -> None:
        ws = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=False)
        ids = [g["id"] for g in ws["game_theory"]]
        self.assertIn("GT-001", ids)
        gt1 = next(g for g in ws["game_theory"] if g["id"] == "GT-001")
        self.assertEqual(gt1["evaluation"]["best_org_option_id"], "cloud_local_ai")
        self.assertEqual(gt1["evaluation"]["implementation_risk"], "high")

    def test_http_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            (vault / "papers").mkdir()
            (vault / "claims").mkdir()
            (vault / "hypotheses").mkdir()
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

                ev = post("/api/gametheory/evaluate", {"kind": "optimal_stopping", "params": {"total_candidates": 10}})
                self.assertEqual(ev["evaluation"]["explore_count"], 3)

                saved = post(
                    "/api/gametheory/save",
                    {"title": "HTTP Stopping", "kind": "optimal_stopping", "params": {"total_candidates": 10}},
                )
                gid = saved["analysis"]["id"]
                self.assertEqual(len(saved["workspace"]["game_theory"]), 1)

                deleted = post("/api/gametheory/delete", {"id": gid})
                self.assertEqual(deleted["workspace"]["game_theory"], [])

                with self.assertRaises(HTTPError) as ctx:
                    post("/api/gametheory/save", {"title": "Bad", "kind": "unknown_kind", "params": {}})
                self.assertEqual(ctx.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
