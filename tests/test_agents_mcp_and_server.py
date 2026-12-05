import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from claimthinking.agents import evaluate_agent_traffic_light, simulate_shared_lab_economics
from claimthinking.benchmark import BenchmarkCancelledError, get_benchmark_suite, get_reference_model_profiles, run_single_benchmark_case
from claimthinking.connectors.peacethinking import PeacethinkingClient, PrivacyFirewallError
from claimthinking.connectors.quotethinking import QuotethinkingClient
from claimthinking.mcp_server import ClaimthinkingMCPServer
from claimthinking.models import TLPLevel
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.viz.exporter import render_standalone_html


DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


class TestAgentsMCPConnectorsAndServer(unittest.TestCase):
    def test_agent_traffic_light_and_tlp_routing(self):
        # TLP:RED forces local model even when frontier requested
        dec = evaluate_agent_traffic_light(
            num_items=2,
            has_machine_verifier=False,
            tlp=TLPLevel.RED,
            requires_frontier_reasoning=True,
        )
        self.assertEqual(dec.level, "GREEN")
        self.assertIn("qwen4:35b-a3b", dec.selected_model)
        self.assertIn("LOCAL_ONLY_ENFORCED", dec.privacy_status)

        # Agent fleet without machine verifier is hard-blocked
        fleet_blocked = evaluate_agent_traffic_light(
            num_items=25,
            has_machine_verifier=False,
            tlp=TLPLevel.CLEAR,
        )
        self.assertEqual(fleet_blocked.level, "RED")
        self.assertIn("HARD BLOCK", fleet_blocked.blocked_reason)

        econ = simulate_shared_lab_economics(researchers=4, papers_per_month_per_researcher=25)
        self.assertEqual(econ["naive_all_cloud_eur_month"], 400.0)
        self.assertEqual(econ["hybrid_shared_eur_month"], 100.0)
        self.assertEqual(econ["monthly_savings_eur"], 300.0)

    def test_connectors_enforce_tlp_firewall(self):
        pt = PeacethinkingClient()
        qt = QuotethinkingClient()
        with self.assertRaises(PrivacyFirewallError):
            pt.analyze_argument_strength("Secret unpublished discovery", tlp=TLPLevel.RED)
        with self.assertRaises(PrivacyFirewallError):
            qt.verify_quote("Secret unpublished text", tlp=TLPLevel.AMBER)

    def test_benchmark_suite_graders(self):
        suite = get_benchmark_suite()
        self.assertEqual(len(suite), 6)
        q_case = suite[0]
        self.assertTrue(
            q_case.grader(
                '**Page number:** 6 states: "The measured photocenter centroid shifted by 1.8 +/- 0.2 mas during ingress."'
            )["passed"]
        )
        self.assertFalse(q_case.grader("The centroid shifted around 2 mas.")["passed"])
        profiles = get_reference_model_profiles()
        self.assertTrue(all(p["origin"] == "reference_baseline" for p in profiles))
        with self.assertRaises(KeyError):
            run_single_benchmark_case("qwen4:35b-a3b", "BM-NONEXISTENT")

    def test_mcp_server_jsonrpc_protocol(self):
        srv = ClaimthinkingMCPServer(DEMO_VAULT)

        init_resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "claimthinking-mcp")

        tools_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        self.assertIn("verify_quote", tool_names)
        self.assertIn("get_ach_matrix", tool_names)
        self.assertIn("lint_knowledge_graph", tool_names)

        verify_resp = srv.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "verify_quote",
                    "arguments": {
                        "citation_key": "kim2025",
                        "page": 6,
                        "quote": "The measured photocenter centroid shifted by 1.8 +/- 0.2 mas during ingress",
                    },
                },
            }
        )
        parsed = json.loads(verify_resp["result"]["content"][0]["text"])
        self.assertEqual(parsed["status"], "verified")

        res_resp = srv.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "claimthinking://vault/shacl-shapes"},
            }
        )
        self.assertIn("sh:NodeShape", res_resp["result"]["contents"][0]["text"])

    def test_http_server_and_standalone_html_export(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(DEMO_VAULT))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/workspace", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                ws = json.loads(resp.read().decode("utf-8"))
                self.assertIn("ach", ws)
                self.assertIn("linter", ws)
                self.assertIn("benchmarks", ws)

            with urlopen(f"http://127.0.0.1:{port}/api/export/html", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("claimthinking-snapshot", html)
                self.assertIn("H-002", html)

            snap = render_standalone_html(ws)
            self.assertIn("<style>", snap)
            self.assertIn("Background Eclipsing Binary Blend", snap)

            safe_ws = build_workspace_payload(DEMO_VAULT, exclude_tlp_red=True)
            self.assertFalse(any(p["tlp"] == "TLP:RED" for p in safe_ws["papers"]))
            self.assertFalse(any(h["tlp"] == "TLP:RED" for h in safe_ws["hypotheses"]))

            # Test benchmark job cancellation endpoint
            cancel_req = Request(
                f"http://127.0.0.1:{port}/api/benchmarks/cancel",
                data=json.dumps({"job_id": "job-test-cancel"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(cancel_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                c_out = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(c_out["cancelled"])
                self.assertEqual(c_out["job_id"], "job-test-cancel")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
