import base64
import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from claimthinking.graph import load_vault
from claimthinking.inbox import complete_inbox_task, create_inbox_task, list_inbox_tasks
from claimthinking.mcp_server import ClaimthinkingMCPServer
from claimthinking.server import make_handler
from claimthinking.stores import JsonFileNoSQLStore, SQLiteVectorStore, get_store_capabilities
from claimthinking.thematic import build_thematic_links


DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


class TestStoresThematicAndInbox(unittest.TestCase):
    def test_vector_and_nosql_stores_and_thematic_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            vault = load_vault(vdir)

            res = build_thematic_links(vault)
            self.assertGreater(res["vector_count"], 5)
            self.assertGreater(len(res["paper_links"]), 0)
            self.assertGreater(len(res["hypothesis_affinities"]), 0)

            nosql = JsonFileNoSQLStore(vdir / ".claimthinking" / "nosql")
            stored_links = nosql.list_all("thematic_links")
            self.assertEqual(len(stored_links), len(res["paper_links"]))

            caps = get_store_capabilities(vdir)
            self.assertEqual(caps["active_vector_backend"], "SQLiteVectorStore (cosine + embedding_model tag)")

            vec = SQLiteVectorStore(vdir / ".claimthinking" / "vectors.sqlite")
            self.assertGreater(vec.count(), 5)

    def test_inbox_tlp_guard_and_mcp_handoff_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions

            with self.assertRaises(PermissionError):
                create_inbox_task(
                    vdir,
                    title="Secret task",
                    task_type="extract",
                    prompt="Analyze secret",
                    execution_mode="api_key_frontier",
                    tlp="TLP:RED",
                )

            task = create_inbox_task(
                vdir,
                title="Challenge H-002",
                task_type="counter_evidence",
                prompt="Evaluate binary temperature constraint on H-002",
                execution_mode="mcp_subscription_handoff",
                tlp="TLP:CLEAR",
                target_id="H-002",
                created_by="Alexander",
            )
            srv = ClaimthinkingMCPServer(vdir)
            pending_resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {"name": "list_pending_tasks", "arguments": {"status": "pending"}},
                }
            )
            pending = json.loads(pending_resp["result"]["content"][0]["text"])["tasks"]
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["id"], task["id"])

            done_resp = srv.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {
                        "name": "submit_task_result",
                        "arguments": {
                            "task_id": task["id"],
                            "result_text": "Verified: equal g'/i' depth requires nearly equal component Teff.",
                            "completed_by": "claude-max-local-mcp",
                            "citations_verified": True,
                        },
                    },
                }
            )
            done = json.loads(done_resp["result"]["content"][0]["text"])
            self.assertEqual(done["status"], "completed")
            self.assertEqual(done["completed_by"], "claude-max-local-mcp")
            self.assertEqual(len(list_inbox_tasks(vdir, status="pending")), 0)

    def test_http_multi_upload_auto_link_and_claim_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(vdir))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                doc1 = base64.b64encode(
                    b"High-contrast speckle imaging confirms a secondary photocenter blend around S-42."
                ).decode("ascii")
                doc2 = base64.b64encode(
                    b"@article{mayer2026,\n  title = {Speckle Astrometry of S-42},\n  author = {T. Mayer},\n  year = {2026}\n}"
                ).decode("ascii")
                req = Request(
                    f"http://127.0.0.1:{port}/api/ingest/upload",
                    data=json.dumps({
                        "tlp": "TLP:RED",
                        "researcher": "Matthias",
                        "files": [
                            {"filename": "speckle_note.txt", "content_base64": doc1},
                            {"filename": "refs.bib", "content_base64": doc2},
                        ],
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req, timeout=10) as r:
                    self.assertEqual(r.status, 200)
                    up = json.loads(r.read().decode("utf-8"))
                    self.assertIn("speckle_note", up["ingested_ids"])
                    self.assertIn("mayer2026", up["ingested_ids"])
                    self.assertGreater(len(up["thematic_links"]["paper_links"]), 0)

                # Approve candidate claim C-006 via HTTP API
                req_app = Request(
                    f"http://127.0.0.1:{port}/api/claims/status",
                    data=json.dumps({"claim_id": "C-006", "status": "approved", "researcher": "Alexander"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(req_app, timeout=10) as r:
                    self.assertEqual(r.status, 200)
                    out = json.loads(r.read().decode("utf-8"))
                    c6 = next(c for c in out["workspace"]["claims"] if c["id"] == "C-006")
                    self.assertEqual(c6["status"], "approved")
            finally:
                server.shutdown()
                server.server_close()

    def test_store_capabilities_reports_live_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            vdir = Path(tmp) / "vault"
            shutil.copytree(DEMO_VAULT, vdir, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            vault = load_vault(vdir)
            build_thematic_links(vault)

            caps = get_store_capabilities(vdir)
            stats = caps["stats"]
            self.assertGreater(stats["vector_count"], 5)
            self.assertGreater(stats["vector_db_kb"], 0)
            self.assertIn("thematic_links", stats["nosql_collections"])
            self.assertIn("hypothesis_affinities", stats["nosql_collections"])
            self.assertIn("qdrant_rest", caps["pluggable_adapters"])
            self.assertIn("lancedb", caps["pluggable_adapters"])
            self.assertIn("mongodb_nosql", caps["pluggable_adapters"])


if __name__ == "__main__":
    unittest.main()
