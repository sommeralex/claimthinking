import base64
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.benchmark import get_ollama_runtime_status
from claimthinking.dms import ingest_document_to_vault
from claimthinking.hypotheses_mgr import analyze_hypothesis_consequences, save_hypothesis_markdown
from claimthinking.models import PageText, TLPLevel
from claimthinking.server import _build_copilot_context, make_handler
from claimthinking.spaces import create_space, list_spaces, load_space_vault, resolve_space_dir


REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


class TestSpacesConsequencesAndCopilot(unittest.TestCase):
    def test_project_isolation_and_non_destructive_bridge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions

            # Create isolated Project Beta with both CLEAR and RED artifacts
            beta = create_space(
                root,
                name="Stellar Flares Beta",
                kind="project",
                description="Separate astrophysical flare archive",
            )
            beta_dir, _ = resolve_space_dir(root, beta["id"])
            ingest_document_to_vault(
                vault_dir=beta_dir,
                citation_key="flare_clear_2025",
                title="Public White-Light Flare Catalog",
                authors=["Miller"],
                year=2025,
                pages=[PageText(page=1, text="White-light flares exhibit 4000 K excess continuum.")],
                tlp=TLPLevel.CLEAR,
            )
            ingest_document_to_vault(
                vault_dir=beta_dir,
                citation_key="flare_secret_2026",
                title="Unpublished TESS Flare Drift",
                authors=["SecretLab"],
                year=2026,
                pages=[PageText(page=1, text="Proprietary unreleased lightcurve residual.")],
                tlp=TLPLevel.RED,
            )
            save_hypothesis_markdown(
                beta_dir,
                {
                    "id": "SF-001",
                    "title": "White-Light Flare Contamination",
                    "statement": "Periodic flare echo contaminates red-optical continuum.",
                    "status": "supported",
                    "tlp": "TLP:CLEAR",
                    "falsification_criterion": "Zero H-alpha flare correlation in simultaneous spectra.",
                    "counter_evidence_checked": True,
                },
                space_id=beta["id"],
            )
            save_hypothesis_markdown(
                beta_dir,
                {
                    "id": "SF-SECRET",
                    "title": "Unpublished Flare Detector Offset",
                    "statement": "Private calibration artifact drives residual trend.",
                    "status": "open",
                    "tlp": "TLP:RED",
                },
                space_id=beta["id"],
            )

            # Project Beta stays strictly isolated from Default Project
            default_vault, _, _ = load_space_vault(root, "default")
            self.assertNotIn("SF-001", default_vault.hypotheses)
            self.assertNotIn("flare_clear_2025", default_vault.papers)

            beta_vault, _, _ = load_space_vault(root, beta["id"])
            self.assertIn("SF-001", beta_vault.hypotheses)
            self.assertNotIn("H-001", beta_vault.hypotheses)

            # Create shareable Cross-Project Bridge linking Default + Beta
            bridge = create_space(
                root,
                name="Exoplanet x Flares Synthesis",
                kind="bridge",
                source_projects=["default", beta["id"]],
                share_mode="shareable_clear",
            )
            bridge_vault, _, bridge_dir = load_space_vault(root, bridge["id"])

            # Clear items from both spaces visible; TLP:RED items (H-004, lab_speckle2026, SF-SECRET, flare_secret_2026) filtered out
            self.assertIn("H-001", bridge_vault.hypotheses)
            self.assertIn("SF-001", bridge_vault.hypotheses)
            self.assertTrue(bridge_vault.hypotheses["H-001"].readonly_ref)
            self.assertNotIn("H-004", bridge_vault.hypotheses)
            self.assertNotIn("SF-SECRET", bridge_vault.hypotheses)
            self.assertIn("flare_clear_2025", bridge_vault.papers)
            self.assertNotIn("flare_secret_2026", bridge_vault.papers)

            # Overwriting read-only reference hypothesis inside Bridge is blocked (source projects untouched)
            with self.assertRaises(PermissionError):
                save_hypothesis_markdown(
                    bridge_dir,
                    {"id": "SF-001", "title": "Tampered", "statement": "Should fail"},
                    vault=bridge_vault,
                    space_id=bridge["id"],
                )

            # Creating a new bridge hypothesis lives strictly inside the Bridge folder
            save_hypothesis_markdown(
                bridge_dir,
                {
                    "id": "BX-001",
                    "title": "Combined Blend + Flare Aliasing",
                    "statement": "Background binary eclipse plus rotational flare cadence mimics stable depth.",
                    "status": "open",
                    "tlp": "TLP:CLEAR",
                    "depends_on": ["H-002", "SF-001"],
                    "falsification_criterion": "Phase-resolved spectroscopy shows stationary absorption.",
                    "counter_evidence_checked": True,
                },
                vault=bridge_vault,
                space_id=bridge["id"],
            )
            reloaded_default, _, _ = load_space_vault(root, "default")
            reloaded_beta, _, _ = load_space_vault(root, beta["id"])
            self.assertNotIn("BX-001", reloaded_default.hypotheses)
            self.assertNotIn("BX-001", reloaded_beta.hypotheses)

    def test_consequence_graph_detects_ripple_and_contradictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions

            # Add follow-on hypothesis H-005 depending on H-001
            save_hypothesis_markdown(
                root,
                {
                    "id": "H-005",
                    "title": "Exoplanet Atmospheric Water Follow-On",
                    "statement": "H-001 planet sustains humid steam troposphere.",
                    "status": "supported",
                    "tlp": "TLP:CLEAR",
                    "depends_on": ["H-001"],
                    "falsification_criterion": "Flat IR spectrum below 30 ppm.",
                    "counter_evidence_checked": True,
                },
                space_id="default",
            )
            vault, _, _ = load_space_vault(root, "default")

            # Simulate refuting H-001 -> must flag H-005 with invalidated_premise
            res = analyze_hypothesis_consequences(
                vault,
                "H-001",
                proposed={"status": "refuted"},
            )
            self.assertEqual(res["verdict"], "contradictory")
            self.assertTrue(any(d["id"] == "H-005" and d["impact"] == "invalidated_premise" for d in res["downstream"]))
            self.assertTrue(any(n["id"] == "H-005" for n in res["consequence_graph"]["nodes"]))

            # Simulate forcing H-001 to 'supported' despite verified contradiction from C-003 (kim2025)
            bad_sup = analyze_hypothesis_consequences(
                vault,
                "H-001",
                proposed={"status": "supported"},
            )
            self.assertEqual(bad_sup["verdict"], "contradictory")
            self.assertTrue(any(w["code"] == "SUPPORTED_DESPITE_CONTRADICTION" for w in bad_sup["warnings"]))

    def test_copilot_context_includes_all_hypotheses_codebase_and_http_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            vault, meta, _ = load_space_vault(root, "default")

            # Empty target_type ("General Vault") must STILL inject ALL hypotheses + codebase summary
            ctx, tlp_lvl = _build_copilot_context(
                vault=vault,
                space_meta=meta,
                repo_root=REPO_ROOT,
                target_type="",
                target_id="",
                target_page=1,
                mode="reflect",
                message="Welche Hypothesen haben wir überhaupt und wie arbeitet spaces.py?",
            )
            self.assertEqual(tlp_lvl, TLPLevel.RED)
            self.assertIn("H-001", ctx)
            self.assertIn("H-002", ctx)
            self.assertIn("Primary Exoplanet Transit", ctx)
            self.assertIn("foreground transiting exoplanet", ctx)
            self.assertIn("src/claimthinking/spaces.py", ctx)
            self.assertIn("Symbols in spaces.py", ctx)

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                # 1. GET /api/spaces & GET /api/ollama/ps
                with urlopen(f"http://127.0.0.1:{port}/api/spaces", timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    sp_data = json.loads(r.read().decode("utf-8"))
                    self.assertGreaterEqual(len(sp_data["spaces"]), 1)

                with urlopen(f"http://127.0.0.1:{port}/api/ollama/ps?model=qwen4:35b-a3b", timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    ps_data = json.loads(r.read().decode("utf-8"))
                    self.assertIn("cold_load_likely", ps_data)

                # 2. POST /api/hypotheses/consequence & save
                def _post_json(path, obj):
                    req = Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=json.dumps(obj).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=5) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                saved_res = _post_json(
                    "/api/hypotheses/save",
                    {
                        "space_id": "default",
                        "id": "H-006",
                        "title": "Secondary Thermal Emission Offset",
                        "statement": "Dayside thermal hotspot modulates secondary eclipse depth.",
                        "status": "open",
                        "tlp": "TLP:CLEAR",
                        "depends_on": ["H-001"],
                        "falsification_criterion": "Phase curve symmetry within 15 ppm.",
                        "counter_evidence_checked": True,
                    },
                )
                self.assertEqual(saved_res["saved"]["id"], "H-006")
                self.assertIn("H-006", {h["id"] for h in saved_res["workspace"]["hypotheses"]})

                # 3. POST /api/assistant/chat (offline advisory fallback lists real hypotheses immediately!)
                chat_res = _post_json(
                    "/api/assistant/chat",
                    {
                        "space_id": "default",
                        "mode": "offline_only",
                        "message": "Welche Hypothesen haben wir?",
                    },
                )
                self.assertIn("H-001", chat_res["reply"])
                self.assertIn("H-006", chat_res["reply"])
                self.assertGreaterEqual(chat_res["context_summary"]["hypotheses"], 5)

                # 4. POST /api/spaces (create bridge) + confirm read-only protection returns 403 over HTTP
                br_res = _post_json(
                    "/api/spaces",
                    {
                        "name": "Bridge Demo",
                        "kind": "bridge",
                        "source_projects": ["default"],
                        "share_mode": "shareable_clear",
                    },
                )
                bridge_id = br_res["space"]["id"]
                req_ro = Request(
                    f"http://127.0.0.1:{port}/api/hypotheses/save",
                    data=json.dumps(
                        {
                            "space_id": bridge_id,
                            "id": "H-001",
                            "title": "Overwrite Attempt",
                            "statement": "Must return 403.",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx_err:
                    urlopen(req_ro, timeout=5)
                self.assertEqual(ctx_err.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()

    def test_ollama_runtime_status_mocked_warm_vs_cold(self):
        class FakeResp:
            def __init__(self, data):
                self._data = data

            def raise_for_status(self):
                return None

            def json(self):
                return self._data

        with patch("claimthinking.benchmark.requests") as mock_req:
            mock_req.get.return_value = FakeResp({"models": [{"name": "qwen4:35b-a3b", "size_vram": 21_000_000_000}]})
            warm = get_ollama_runtime_status(model="qwen4:35b-a3b")
            self.assertTrue(warm["reachable"])
            self.assertTrue(warm["target_loaded"])
            self.assertFalse(warm["cold_load_likely"])

            mock_req.get.return_value = FakeResp({"models": []})
            cold = get_ollama_runtime_status(model="qwen4:35b-a3b")
            self.assertTrue(cold["reachable"])
            self.assertFalse(cold["target_loaded"])
            self.assertTrue(cold["cold_load_likely"])

    def test_pdfjs_vendor_pdf_preservation_and_passage_pinning(self):
        sample_pdf = REPO_ROOT / "docs" / "assets" / "claimthinking-updated-guide-en.pdf"
        self.assertTrue(sample_pdf.exists(), "Updated English PDF required for binary PDF integration test")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                # 1. Verify vendored Apache-2.0 Mozilla PDF.js files serve locally with valid MIME types
                for vname, expected_mime in [
                    ("pdf.min.mjs", "application/javascript"),
                    ("pdf.worker.min.mjs", "application/javascript"),
                    ("pdf_viewer.css", "text/css"),
                    ("LICENSE", "text/plain"),
                ]:
                    with urlopen(f"http://127.0.0.1:{port}/vendor/pdfjs/{vname}", timeout=5) as r:
                        self.assertEqual(r.status, 200)
                        self.assertIn(expected_mime, r.headers.get("Content-Type", ""))
                        self.assertGreater(len(r.read()), 500)

                def _post_json(path, obj):
                    req = Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=json.dumps(obj).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=10) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                # 2. Upload real PDF binary via /api/ingest/upload into TLP:RED private paper
                pdf_b64 = base64.b64encode(sample_pdf.read_bytes()).decode("ascii")
                up_res = _post_json(
                    "/api/ingest/upload",
                    {
                        "space_id": "default",
                        "tlp": "TLP:RED",
                        "researcher": "Alexander",
                        "files": [
                            {
                                "filename": "claimthinking_guide.pdf",
                                "citation_key": "ctguide2026",
                                "title": "Claimthinking Research Guide",
                                "content_base64": pdf_b64,
                            }
                        ],
                    },
                )
                self.assertIn("ctguide2026", up_res["ingested_ids"])
                papers_by_id = {p["id"]: p for p in up_res["workspace"]["papers"]}
                ct_paper = papers_by_id["ctguide2026"]
                self.assertTrue(ct_paper["has_pdf"])
                self.assertIn("/api/papers/ctguide2026/pdf", ct_paper["pdf_url"])

                # 3. Verify archived binary PDF streams cleanly locally
                with urlopen(f"http://127.0.0.1:{port}{ct_paper['pdf_url']}", timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(r.headers.get_content_type(), "application/pdf")
                    raw_stream = r.read()
                    self.assertEqual(raw_stream, sample_pdf.read_bytes())

                # 4. Create shareable bridge and verify TLP:RED PDF streaming is blocked (404) inside shareable bridge
                br = _post_json(
                    "/api/spaces",
                    {
                        "name": "Shareable PDF Bridge",
                        "kind": "bridge",
                        "source_projects": ["default"],
                        "share_mode": "shareable_clear",
                    },
                )
                with self.assertRaises(HTTPError) as br_err:
                    urlopen(f"http://127.0.0.1:{port}/api/papers/ctguide2026/pdf?space={br['space']['id']}", timeout=5)
                self.assertEqual(br_err.exception.code, 404)

                # 5. Pin a passage verbatim quote from page 1 to a brand-new hypothesis via POST /api/claims/create
                # Workspace payload no longer carries page text; it is loaded per document.
                self.assertEqual(ct_paper["pages"], [])
                self.assertTrue(ct_paper["pages_lazy"])
                self.assertGreater(ct_paper["page_count"], 0)
                with urlopen(f"http://127.0.0.1:{port}/api/papers/pages?space=default&id={ct_paper['id']}", timeout=5) as resp:
                    pages_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(pages_res["pages"]), ct_paper["page_count"])
                pg1_text = pages_res["pages"][0]["text"]
                snippet = next((ln.strip() for ln in pg1_text.splitlines() if len(ln.strip()) >= 18), "Claimthinking")
                pin_res = _post_json(
                    "/api/claims/create",
                    {
                        "space_id": "default",
                        "source": "ctguide2026",
                        "page": 1,
                        "quote": snippet,
                        "statement": "PDF-anchored epistemic guide premise.",
                        "polarity": "supports",
                        "new_hypothesis_title": "PDF-Anchored Verification Workflow",
                        "researcher": "Alexander",
                    },
                )
                self.assertTrue(pin_res["created"]["verification"]["verified"])
                new_hid = pin_res["created"]["hypothesis_created"]
                self.assertTrue(new_hid)

                updated_paper = {p["id"]: p for p in pin_res["workspace"]["papers"]}["ctguide2026"]
                self.assertTrue(
                    any(
                        hl["hypothesis_id"] == new_hid and hl["relation"] == "supports" and hl["page"] == 1
                        for hl in updated_paper["hypothesis_links"]
                    )
                )
            finally:
                server.shutdown()
                server.server_close()

    def test_persistent_copilot_sessions_multiturn_and_context_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            create_space(root, name="Beta Project", kind="project", space_id="beta")

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                def _post_json(path, obj):
                    req = Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=json.dumps(obj).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=5) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                # 1. Turn 1 offline creates a persistent session inside default space
                r1 = _post_json(
                    "/api/assistant/chat",
                    {
                        "space_id": "default",
                        "mode": "offline_only",
                        "model": "qwen4:35b-a3b",
                        "message": "Welche Hypothesen haben wir?",
                    },
                )
                sid = r1["session"]["id"]
                self.assertEqual(len(r1["session"]["messages"]), 2)
                self.assertGreater(r1["context_window"]["used_tokens"], 100)
                self.assertGreaterEqual(r1["context_window"]["ctx_limit"], 4096)

                # 2. Simulate page reload /api/copilot/sessions & /api/workspace recovery
                with urlopen(f"http://127.0.0.1:{port}/api/copilot/sessions?space=default", timeout=5) as resp:
                    sess_default = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sess_default["sessions"][0]["id"], sid)
                self.assertEqual(len(sess_default["sessions"][0]["messages"]), 2)

                # Beta project must stay isolated with zero sessions from default
                with urlopen(f"http://127.0.0.1:{port}/api/copilot/sessions?space=beta", timeout=5) as resp:
                    sess_beta = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sess_beta["sessions"], [])

                # 3. Turn 2 with mocked Ollama verifies full prior history + num_ctx forwarded AND real token metrics recorded
                class FakeChatResp:
                    def raise_for_status(self):
                        return None

                    def json(self):
                        return {
                            "message": {"content": "Based on turn 1, H-002 leads with 0 contradictions."},
                            "prompt_eval_count": 2410,
                            "eval_count": 48,
                            "load_duration": 0,
                            "total_duration": 1_200_000_000,
                        }

                captured_payload = {}

                def _fake_post(url, json=None, timeout=None):
                    captured_payload["url"] = url
                    captured_payload["json"] = json
                    return FakeChatResp()

                with patch("claimthinking.server.requests") as mock_req, patch(
                    "claimthinking.benchmark.requests", new=mock_req
                ):
                    mock_req.post.side_effect = _fake_post
                    r2 = _post_json(
                        "/api/assistant/chat",
                        {
                            "space_id": "default",
                            "session_id": sid,
                            "mode": "reflect",
                            "model": "qwen4:35b-a3b",
                            "message": "Erkläre Punkt 1 genauer.",
                        },
                    )

                sent_msgs = captured_payload["json"]["messages"]
                # Turn 1 was an offline fallback (no model reached): it must NOT be replayed as history.
                self.assertEqual(len(sent_msgs), 2)  # system+grounding, current user
                self.assertIn("Erkläre Punkt 1 genauer.", sent_msgs[1]["content"])
                self.assertIn("num_ctx", captured_payload["json"]["options"])
                system_turn2 = sent_msgs[0]["content"]
                self.assertTrue(r2["context_window"]["measured"])
                self.assertEqual(r2["context_window"]["prompt_tokens"], 2410)
                self.assertEqual(r2["context_window"]["completion_tokens"], 48)
                self.assertEqual(r2["context_window"]["used_tokens"], 2458)
                self.assertEqual(len(r2["session"]["messages"]), 4)
                self.assertTrue(r2["context_window"]["sent_to_model"])
                self.assertFalse(r1["context_window"]["sent_to_model"])

                # Turn 3: the real model turn 2 is replayed, and the system prefix is byte-identical
                # even though the question names a module (focus goes into the user turn).
                with patch("claimthinking.server.requests") as mock_req, patch(
                    "claimthinking.benchmark.requests", new=mock_req
                ):
                    mock_req.post.side_effect = _fake_post
                    _post_json(
                        "/api/assistant/chat",
                        {
                            "space_id": "default",
                            "session_id": sid,
                            "mode": "reflect",
                            "model": "qwen4:35b-a3b",
                            "message": "Wie arbeitet spaces.py?",
                        },
                    )
                sent3 = captured_payload["json"]["messages"]
                self.assertEqual(len(sent3), 4)
                self.assertEqual(sent3[1]["content"], "Erkläre Punkt 1 genauer.")  # raw question, no focus block
                self.assertEqual(sent3[0]["content"], system_turn2)
                self.assertIn("Symbols in spaces.py", sent3[3]["content"])

                # 4. Delete session endpoint removes it cleanly
                del_res = _post_json(
                    "/api/copilot/sessions",
                    {"space_id": "default", "action": "delete", "session_id": sid},
                )
                self.assertTrue(del_res["deleted"])
                self.assertEqual(del_res["sessions"], [])
            finally:
                server.shutdown()
                server.server_close()


class CopilotSessionHistoryTests(unittest.TestCase):
    def _msgs(self, n_pairs, size=400, source="ollama:qwen4:35b-a3b"):
        out = []
        for i in range(n_pairs):
            out.append({"role": "user", "content": f"Q{i} " + "x" * size})
            out.append({"role": "assistant", "content": f"A{i} " + "y" * size, "source": source})
        return out

    def test_offline_fallback_pairs_are_not_replayed(self):
        from claimthinking.sessions import select_history_within_budget

        msgs = self._msgs(1, source="deterministic_offline_advisor") + self._msgs(1, size=10)
        turns, _, dropped, first = select_history_within_budget(msgs, 10_000)
        self.assertEqual([t["role"] for t in turns], ["user", "assistant"])
        self.assertTrue(turns[0]["content"].startswith("Q0 x"))
        self.assertEqual(dropped, 0)
        self.assertEqual(first, 2)

    def test_budget_drops_oldest_and_never_starts_with_assistant(self):
        from claimthinking.sessions import select_history_within_budget

        msgs = self._msgs(6)  # ~105 tokens per message
        turns, used, dropped, first = select_history_within_budget(msgs, 330)
        self.assertLessEqual(used, 330)
        self.assertEqual(turns[0]["role"], "user")
        self.assertEqual(turns[-1]["content"][:2], "A5")
        self.assertEqual(dropped, len(msgs) - len(turns))
        self.assertEqual(msgs[first]["content"], turns[0]["content"])

    def test_atomic_session_write_and_compaction_persisted(self):
        from claimthinking.sessions import append_turn_to_session, create_session, load_session

        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            sess = create_session(space)
            append_turn_to_session(
                space, "default", sess["id"], "hi", "hello", "ollama:m", "m", {}, {},
                compaction={"summary": "- earlier: H-001 discussed", "upto": 0, "turns": 4},
            )
            loaded = load_session(space, sess["id"])
            self.assertEqual(loaded["compacted_summary"], "- earlier: H-001 discussed")
            self.assertEqual(loaded["compacted_turns"], 4)
            leftovers = [f.name for f in (space / ".claimthinking" / "sessions").iterdir() if f.suffix == ".tmp"]
            self.assertEqual(leftovers, [])

    def test_auto_compaction_folds_old_turns_into_summary(self):
        from claimthinking.sessions import create_session, _atomic_write_json, _session_path

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            _, _, space_dir = load_space_vault(root, "default")
            sess = create_session(space_dir)
            sess["messages"] = self._msgs(60, size=2400)  # ~72k tokens, far above num_ctx
            _atomic_write_json(_session_path(space_dir, sess["id"]), sess)

            calls = []

            class Resp:
                def __init__(self, body):
                    self.body = body

                def raise_for_status(self):
                    return None

                def json(self):
                    return self.body

            def _fake_post(url, json=None, timeout=None):
                calls.append(json)
                if url.endswith("/api/show"):
                    return Resp({"model_info": {"qwen3moe.context_length": 32768}})
                if "compress an earlier part" in json["messages"][0]["content"]:
                    return Resp({"message": {"content": "- Earlier: user compared H-001 and H-002."}})
                return Resp({"message": {"content": "ok"}, "prompt_eval_count": 20000, "eval_count": 5})

            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with patch("claimthinking.server.requests") as mock_req, patch(
                    "claimthinking.benchmark.requests", new=mock_req
                ):
                    mock_req.post.side_effect = _fake_post
                    req = Request(
                        f"http://127.0.0.1:{port}/api/assistant/chat",
                        data=json.dumps({"space_id": "default", "session_id": sess["id"], "message": "Weiter?"}).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=10) as resp:
                        out = json.loads(resp.read().decode("utf-8"))
            finally:
                server.shutdown()
                server.server_close()

            chat_payload = calls[-1]
            self.assertIn("EARLIER CONVERSATION SUMMARY", chat_payload["messages"][0]["content"])
            self.assertIn("H-001 and H-002", chat_payload["messages"][0]["content"])
            self.assertGreater(out["session"]["compacted_turns"], 0)
            self.assertGreater(out["session"]["compacted_upto"], 0)
            self.assertEqual(out["context_window"]["trimmed_turns"], 0)
            self.assertFalse(out["context_window"]["overflow"])

    def test_tlp_red_space_refuses_non_local_ollama_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with patch.dict(os.environ, {"OLLAMA_BASE_URL": "http://lab-gpu.example.org:11434"}), patch(
                    "claimthinking.server.requests"
                ) as mock_req, patch("claimthinking.benchmark.requests", new=mock_req):
                    req = Request(
                        f"http://127.0.0.1:{port}/api/assistant/chat",
                        data=json.dumps({"space_id": "default", "message": "Hi"}).encode(),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=10) as resp:
                        out = json.loads(resp.read().decode("utf-8"))
                    chat_calls = [c for c in mock_req.post.call_args_list if str(c.args[0]).endswith("/api/chat")]
            finally:
                server.shutdown()
                server.server_close()
            self.assertEqual(chat_calls, [])
            self.assertEqual(out["source"], "deterministic_offline_advisor")
            self.assertIn("non-local host", out["reply"])

    def test_html_export_never_embeds_chat_transcripts(self):
        from claimthinking.server import build_workspace_payload
        from claimthinking.sessions import create_session

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            _, _, space_dir = load_space_vault(root, "default")
            create_session(space_dir)
            self.assertEqual(len(build_workspace_payload(root)["copilot_sessions"]), 1)
            self.assertEqual(build_workspace_payload(root, include_copilot_sessions=False)["copilot_sessions"], [])


if __name__ == "__main__":
    unittest.main()
