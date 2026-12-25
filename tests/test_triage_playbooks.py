"""Unit, store, trigger, and HTTP tests for CT-B116 & CT-B118."""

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
    PlaybookInputError,
    TriageInputError,
    delete_triage,
    evaluate_decision_playbook,
    evaluate_door_triage,
    evaluate_ko_criteria,
    evaluate_wrap_10_10_10,
    load_playbook_config,
    load_triages,
    save_playbook_config,
    save_triage,
)
from claimthinking.server import build_workspace_payload, make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestTierOneTriageEvaluators(unittest.TestCase):
    def test_door_triage_routing(self) -> None:
        fast = evaluate_door_triage("two_way", "low")
        self.assertEqual(fast["recommended_tier"], 1)
        self.assertTrue(fast["skip_heavy_models"])

        heavy = evaluate_door_triage("one_way", "high")
        self.assertEqual(heavy["recommended_tier"], 3)
        self.assertFalse(heavy["skip_heavy_models"])
        self.assertIn("bjr_governance", heavy["recommended_methods"])

        mid = evaluate_door_triage("one_way", "low")
        self.assertEqual(mid["recommended_tier"], 2)

        with self.assertRaises(TriageInputError):
            evaluate_door_triage("invalid", "low")

    def test_ko_criteria_boolean_and_numeric(self) -> None:
        res = evaluate_ko_criteria(
            options=[{"id": "a", "name": "Vendor A"}, {"id": "b", "name": "Vendor B"}],
            ko_rules=[
                {"id": "gdpr", "label": "EU GDPR", "type": "boolean"},
                {"id": "sla", "label": "SLA %", "type": "min_threshold", "min_threshold": 99.5},
            ],
            evaluations={
                "a": {"gdpr": "yes", "sla": 99.9},
                "b": {"gdpr": False, "sla": 98.0},
            },
        )
        self.assertEqual([o["id"] for o in res["surviving_options"]], ["a"])
        self.assertEqual([o["id"] for o in res["eliminated_options"]], ["b"])
        self.assertEqual(len(res["eliminated_options"][0]["failed_rules"]), 2)
        self.assertFalse(res["all_eliminated"])

        none_pass = evaluate_ko_criteria(
            options=[{"id": "x", "name": "X"}],
            ko_rules=[{"id": "r1", "label": "Rule", "type": "boolean"}],
            evaluations={"x": {"r1": False}},
        )
        self.assertTrue(none_pass["all_eliminated"])

    def test_wrap_10_10_10_scoring_and_narrow_framing(self) -> None:
        narrow = evaluate_wrap_10_10_10(1, "Relief", "", "")
        self.assertTrue(narrow["narrow_framing_warning"])
        self.assertEqual(narrow["wrap_score"], 0)

        full = evaluate_wrap_10_10_10(
            3, "Exciting", "Busy rollout", "Stronger foundation", reality_test="2-week pilot", tripwire="Errors > 2%"
        )
        self.assertFalse(full["narrow_framing_warning"])
        self.assertEqual(full["wrap_score"], 4)


class TestHybridDecisionPlaybook(unittest.TestCase):
    def test_pinned_gates_and_fact_triggers(self) -> None:
        pb = evaluate_decision_playbook(
            None,
            lens="business",
            triage_list=[
                {
                    "kind": "door_triage",
                    "evaluation": {"skip_heavy_models": False, "recommended_tier": 3},
                }
            ],
            playbook_config={"preset_id": "procurement_bvergg", "pinned_gates": ["ko_satisficing", "mcda_lock"]},
            mcda_list=[{"id": "MCDA-001", "locked": False, "options": [1, 2, 3, 4]}],
            cba_list=[{"id": "CBA-001", "findings": [{"code": "CBA-MAJORITY-UNSOURCED"}]}],
            game_theory_list=[{"kind": "principal_agent", "evaluation": {"implementation_risk": "high", "veto_risks": [{}]}}],
            voting_list=[{"evaluation": {"findings": [{"code": "VOTE-CONDORCET-CYCLE"}]}}],
            calibration_data={"open_count": 0, "resolved_count": 0},
        )
        self.assertEqual(pb["pinned_done"], 0)
        self.assertEqual(pb["pinned_total"], 2)
        codes = {t["code"] for t in pb["triggered_recommendations"]}
        for expected in (
            "TRIG-1WAY-GATE",
            "TRIG-KO-FILTER",
            "TRIG-UNLOCKED-MCDA",
            "TRIG-UNVERIFIED-CBA",
            "TRIG-HIGH-VETO-RISK",
            "TRIG-VOTE-PARADOX",
            "TRIG-NO-FORECAST",
        ):
            self.assertIn(expected, codes)


class TestTriagePlaybookStoreAndHTTP(unittest.TestCase):
    def test_store_defaults_tlp_red_and_omits_on_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            t1 = save_triage(
                space,
                {"title": "Private pilot", "kind": "door_triage", "params": {"reversibility": "two_way", "stakes": "low"}},
            )
            self.assertEqual(t1["tlp"], "TLP:RED")
            save_triage(
                space,
                {
                    "title": "Public check",
                    "kind": "door_triage",
                    "tlp": "TLP:CLEAR",
                    "params": {"reversibility": "one_way", "stakes": "high"},
                },
            )
            self.assertEqual(len(load_triages(space, for_export=False)), 2)
            self.assertEqual([t["id"] for t in load_triages(space, for_export=True)], ["TRIAGE-002"])
            delete_triage(space, t1["id"])
            self.assertEqual(len(load_triages(space)), 1)

            cfg = save_playbook_config(space, {"preset_id": "procurement_bvergg"})
            self.assertEqual(cfg["tlp"], "TLP:RED")
            self.assertIsNotNone(load_playbook_config(space, for_export=False))
            self.assertIsNone(load_playbook_config(space, for_export=True))

            with self.assertRaises(PlaybookInputError):
                save_playbook_config(space, {"preset_id": "custom", "pinned_gates": ["nonexistent_method"]})

    def test_demo_austria_bjr_loads_triage_and_playbook(self) -> None:
        ws_local = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=True)
        self.assertEqual({t["id"] for t in ws_local["triage"]}, {"TRIAGE-001", "TRIAGE-002"})
        pb_local = ws_local["playbook"]
        self.assertEqual(pb_local["preset_id"], "investment_bjr")
        self.assertEqual(pb_local["pinned_done"], 6)
        self.assertEqual(pb_local["pinned_total"], 6)

        # Static exports hide MCDA/CBA/governance, so only the 3 TLP:CLEAR gates evaluate done.
        ws_export = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=False)
        self.assertEqual(ws_export["playbook"]["pinned_done"], 3)
        self.assertEqual(ws_export["playbook"]["pinned_total"], 6)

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

                saved_t = post(
                    "/api/triage/save",
                    {"title": "HTTP Door", "kind": "door_triage", "params": {"reversibility": "two_way", "stakes": "low"}},
                )
                tid = saved_t["triage"]["id"]
                self.assertEqual(len(saved_t["workspace"]["triage"]), 1)

                pb_res = post(
                    "/api/playbook/save",
                    {"preset_id": "quick_2way", "pinned_gates": ["door_triage", "wrap_10_10_10"]},
                )
                self.assertEqual(pb_res["workspace"]["playbook"]["pinned_done"], 1)
                self.assertEqual(pb_res["workspace"]["playbook"]["pinned_total"], 2)

                del_t = post("/api/triage/delete", {"id": tid})
                self.assertEqual(del_t["workspace"]["triage"], [])

                with self.assertRaises(HTTPError) as ctx:
                    post("/api/playbook/save", {"preset_id": "custom", "pinned_gates": ["invalid"]})
                self.assertEqual(ctx.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
