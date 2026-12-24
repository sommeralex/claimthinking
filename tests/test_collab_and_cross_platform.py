import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from claimthinking.collab import (
    add_whiteboard_note,
    check_access_mode_policy,
    detect_runtime_environment,
    load_agent_audit,
    load_whiteboard_notes,
    record_agent_event,
)
from claimthinking.mcp_server import ClaimthinkingMCPServer
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler
from demo_vault import demo_ignore


DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


class TestCollabAndCrossPlatform(unittest.TestCase):
    def test_access_mode_policy_blocks_vm_seat_sharing_and_enforces_tlp(self):
        vm_share = check_access_mode_policy("shared_personal_vm_seat", TLPLevel.CLEAR)
        self.assertFalse(vm_share["allowed"])
        self.assertIn("single-seat license", vm_share["reason"])

        api_on_red = check_access_mode_policy("official_api_key_pool", TLPLevel.RED)
        self.assertFalse(api_on_red["allowed"])

        self.assertTrue(check_access_mode_policy("local_ollama", TLPLevel.RED)["allowed"])
        # A server of the lab is another computer (CT-B84).
        self.assertFalse(check_access_mode_policy("local_ollama_cluster", TLPLevel.RED)["allowed"])
        self.assertTrue(check_access_mode_policy("local_ollama_cluster", TLPLevel.CLEAR)["allowed"])

    def test_multi_user_prompt_audit_and_whiteboard_notes(self):
        env = detect_runtime_environment()
        self.assertIn(env["os"], ("Darwin", "Linux", "Windows"))

        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp)
            record_agent_event(
                vault_dir=vdir,
                researcher="Alexander",
                action="search_evidence",
                prompt_summary="Verify centroid shift on S-42",
                agent_client="antigravity",
                model_id="ollama:qwen4:35b-a3b",
                estimated_tokens=1200,
            )
            record_agent_event(
                vault_dir=vdir,
                researcher="Matthias",
                action="ach_eval",
                prompt_summary="Test H-002 against Kim 2025",
                agent_client="cursor",
                model_id="api:claude-pool",
                access_mode="official_api_key_pool",
                estimated_tokens=800,
                estimated_cost_eur=0.006,
            )
            audit = load_agent_audit(vdir)
            self.assertEqual(audit["total_events"], 2)
            users = {u["researcher"] for u in audit["by_researcher"]}
            self.assertEqual(users, {"Alexander", "Matthias"})

            add_whiteboard_note(vdir, "Matthias", "H-002", "challenge", "Check Gaia DR3 RUWE.")
            notes = load_whiteboard_notes(vdir)
            self.assertEqual(len(notes), 1)
            self.assertEqual(notes[0]["researcher"], "Matthias")

    def test_mcp_and_http_collab_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=demo_ignore)  # skip local caches, sessions and uploads
            srv = ClaimthinkingMCPServer(vdir)
            resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {
                        "name": "log_agent_prompt",
                        "arguments": {
                            "researcher": "Matthias",
                            "access_mode": "shared_personal_vm_seat",
                            "prompt_summary": "Attempted VM seat share",
                        },
                    },
                }
            )
            data = json.loads(resp["result"]["content"][0]["text"])
            self.assertFalse(data["policy"]["allowed"])

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vdir))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                req = Request(
                    f"http://127.0.0.1:{port}/api/collab/notes",
                    data=json.dumps({
                        "researcher": "Alexander",
                        "target_id": "H-001",
                        "note_type": "observation",
                        "text": "Speckle follow-up needed.",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    out = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(out["note"]["researcher"], "Alexander")

                with urlopen(f"http://127.0.0.1:{port}/api/collab/audit", timeout=5) as r:
                    audit = json.loads(r.read().decode("utf-8"))
                    self.assertGreaterEqual(audit["total_events"], 1)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
