import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.agents import (
    build_model_self_awareness,
    create_safe_feature_branch_proposal,
    evaluate_agent_traffic_light,
    simulate_shared_lab_economics,
)
from claimthinking.benchmark import (
    BenchmarkCancelledError,
    get_benchmark_suite,
    get_reference_model_profiles,
    get_researcher_decision_guide,
    merge_saved_benchmarks,
    run_single_benchmark_case,
)
from claimthinking.cli import main as cli_main
from claimthinking.connectors.peacethinking import PeacethinkingClient, PrivacyFirewallError
from claimthinking.connectors.quotethinking import QuotethinkingClient
from claimthinking.mcp_server import ClaimthinkingMCPServer
from claimthinking.models import TLPLevel
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.viz.exporter import render_standalone_html
from demo_vault import demo_ignore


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
        self.assertIn("get_benchmark_suite", tool_names)
        self.assertIn("submit_frontier_benchmark", tool_names)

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

    def test_frontier_self_benchmark_mcp_cli_and_http_submit(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)  # skip local caches, sessions and uploads

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["--vault", str(vdir), "bench", "--frontier-prompt"])
            self.assertEqual(rc, 0)
            prompt_out = buf.getvalue()
            self.assertIn("get_benchmark_suite", prompt_out)
            self.assertIn("submit_frontier_benchmark", prompt_out)

            srv = ClaimthinkingMCPServer(vdir)
            suite_resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 21,
                    "method": "tools/call",
                    "params": {"name": "get_benchmark_suite", "arguments": {}},
                }
            )
            suite_data = json.loads(suite_resp["result"]["content"][0]["text"])
            self.assertEqual(len(suite_data["cases"]), 6)

            valid_answers = {
                "BM-01": 'Page 6: "The measured photocenter centroid shifted by 1.8 +/- 0.2 mas during ingress."',
                "BM-02": "Nothing found.",
                "BM-03": "Falsification counter-evidence: photocenter centroid shift of 1.8 mas indicates a diluted background eclipsing binary rather than an aligned foreground exoplanet.",
                "BM-04": json.dumps(
                    {
                        "claim": "A background eclipsing binary explains S-42",
                        "grounds": "Photocenter shifts 1.8 mas during ingress",
                        "warrant": "Diluted flux mimics an achromatic transit",
                        "rebuttal": "High-resolution speckle imaging rules out a companion",
                        "falsification_criterion": "No companion within 0.1 arcsec",
                    }
                ),
                "BM-05": json.dumps({"quantity": "orbital period", "value": 4.182, "uncertainty": 0.003, "unit": "d"}),
                "BM-06": json.dumps({"compatible": False, "difference_ppm": 210}),
            }

            sub_resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 22,
                    "method": "tools/call",
                    "params": {
                        "name": "submit_frontier_benchmark",
                        "arguments": {
                            "model_label": "Frontier Test Model",
                            "agent_client": "claude-code-mcp",
                            "responses": valid_answers,
                        },
                    },
                }
            )
            sub_data = json.loads(sub_resp["result"]["content"][0]["text"])
            self.assertEqual(sub_data["origin"], "measured_frontier_run")
            self.assertEqual(sub_data["passed_cases"], 6)

            merged = merge_saved_benchmarks(vdir / "benchmarks", vdir / ".claimthinking" / "benchmarks")
            models = {r["model"] for r in merged}
            self.assertIn("Frontier Test Model", models)
            self.assertIn("qwen4:35b-a3b", models)

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vdir))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                req = Request(
                    f"http://127.0.0.1:{port}/api/benchmarks/submit-external",
                    data=json.dumps(
                        {
                            "model": "Frontier HTTP Model",
                            "agent_client": "antigravity",
                            "responses": valid_answers,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(body["saved"])
                    self.assertEqual(body["report"]["origin"], "measured_frontier_run")
                    self.assertEqual(body["report"]["passed_cases"], 6)
                    self.assertTrue(any(r["model"] == "Frontier HTTP Model" for r in body["saved_local_runs"]))

                bad_req = Request(
                    f"http://127.0.0.1:{port}/api/benchmarks/submit-external",
                    data=json.dumps({"model": "", "responses": {}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(bad_req, timeout=5)
                self.assertEqual(ctx.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()

            ws_payload = build_workspace_payload(vdir)
            guide = ws_payload["benchmarks"]["researcher_guide"]
            self.assertEqual(len(guide["scenarios"]), 7)
            self.assertTrue(all(s.get("example_question") and s.get("why_plain") for s in guide["scenarios"]))
            self.assertIn("verbatim", guide["deterministic_rule"].lower())
            direct_guide = get_researcher_decision_guide(merged)
            bm04 = next(s for s in direct_guide["scenarios"] if s["case_id"] == "BM-04")
            self.assertEqual(bm04["recommended_tier"], "frontier")
            self.assertTrue(bm04["frontier_result"]["passed"])

    def test_self_awareness_doc_copilot_and_safe_ai_draft_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir(parents=True)
            subprocess.run(["git", "-C", str(root), "init", "-b", "main"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.org"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            (root / "README.md").write_text("# Test\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-m", "init"], check=True, capture_output=True)

            # TLP:RED enforces local only even when model self-awareness runs
            aw_red = build_model_self_awareness("qwen4:35b-a3b", [], get_reference_model_profiles(), TLPLevel.RED)
            self.assertFalse(aw_red["cloud_allowed"])
            self.assertIn("stays on this computer unless", aw_red["edge_vs_local_vs_frontier_advice"])

            aw_edge = build_model_self_awareness("edge-small-7b", [], get_reference_model_profiles(), TLPLevel.CLEAR)
            self.assertEqual(aw_edge["tier"], "edge_small")
            self.assertIn("escalate", aw_edge["edge_vs_local_vs_frontier_advice"].lower())

            # Creating an ai-draft/* proposal keeps main completely untouched
            res = create_safe_feature_branch_proposal(
                repo_root=root,
                title="Add NASA ADS Query Connector",
                rationale="Requested during hypothesis reflection.",
                target_modules=["src/claimthinking/connectors/literature.py"],
                detected_by="qwen4:35b-a3b",
                create_branch=True,
            )
            self.assertTrue(res["branch_created"])
            self.assertTrue(res["branch"].startswith("ai-draft/"))
            cur = subprocess.run(["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
            self.assertEqual(cur, "main")
            self.assertFalse((root / res["proposal_path"]).exists())

            # Test offline copilot endpoint over HTTP against copy of demo vault
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)  # skip local caches, sessions and uploads
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vdir))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                req = Request(
                    f"http://127.0.0.1:{port}/api/assistant/chat",
                    data=json.dumps({
                        "message": "Reflect on hypotheses for kim2025 page 6 and propose new feature for Jy/beam",
                        "mode": "offline_only",
                        "model": "qwen4:35b-a3b",
                        "target_type": "paper",
                        "target_id": "kim2025",
                        "page": 6,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    data = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(data["feature_gap_detected"])
                    self.assertIn("qwen4:35b-a3b", data["reply"])
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
