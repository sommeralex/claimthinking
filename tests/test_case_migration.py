"""Unit, privacy-firewall, integrity, demo, and HTTP tests for CT-B111 (`ct-pt-case-v1`)."""

from __future__ import annotations

import copy
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.decision_models import (
    CASE_SCHEMA,
    MigrationError,
    MigrationPrivacyError,
    compute_bundle_sha256,
    export_case_bundle,
    import_case_bundle,
    load_mcda_matrices,
    load_migrations,
    verify_bundle_integrity,
)
from claimthinking.models import TLPLevel, VerificationStatus
from claimthinking.server import build_workspace_payload, make_handler

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


def _sample_vault():
    h1 = SimpleNamespace(
        id="H-001", title="Public option", statement="Public statement",
        status=SimpleNamespace(value="supported"), falsification_criterion="Cost > 2x",
        tlp=TLPLevel.CLEAR,
    )
    h2 = SimpleNamespace(
        id="H-002", title="Secret option", statement="Secret draft",
        status=SimpleNamespace(value="untested"), falsification_criterion="Refuted",
        tlp=TLPLevel.RED,
    )
    c1 = SimpleNamespace(
        id="C-001", paper_id="P1", page=2, quote="Exact verified quote",
        tlp=TLPLevel.CLEAR,
        verification=SimpleNamespace(status=VerificationStatus.VERIFIED, doc_sha256="abc123"),
    )
    c2 = SimpleNamespace(
        id="C-002", paper_id="P1", page=3, quote="Unverified claim",
        tlp=TLPLevel.CLEAR,
        verification=SimpleNamespace(status=VerificationStatus.UNVERIFIED, doc_sha256=""),
    )
    return SimpleNamespace(hypotheses={"H-001": h1, "H-002": h2}, claims={"C-001": c1, "C-002": c2})


class TestCaseMigrationEngine(unittest.TestCase):
    def test_export_filters_private_and_unverified_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            bundle, log_rec = export_case_bundle(
                space, _sample_vault(), space_id="s1", title="Test Case",
            )
            self.assertEqual(bundle["schema"], CASE_SCHEMA)
            self.assertTrue(verify_bundle_integrity(bundle))
            self.assertEqual([o["id"] for o in bundle["options"]], ["H-001"])
            self.assertEqual([e["claim_id"] for e in bundle["evidence_refs"]], ["C-001"])
            self.assertEqual(bundle["case_meta"]["omitted_private_count"], 1)
            self.assertEqual(bundle["provenance"]["unverified_quotes_omitted"], 1)
            self.assertEqual(log_rec["direction"], "ct_to_pt")
            self.assertEqual(len(load_migrations(space)), 1)

    def test_privacy_firewall_blocks_unapproved_external_and_unconfirmed_local(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            vault = _sample_vault()

            # CT-B82: local_peacethinking must be loopback AND confirmed
            with self.assertRaises(MigrationPrivacyError):
                export_case_bundle(
                    space, vault, destination_kind="local_peacethinking",
                    destination_url="https://peacethinking.ai", local_compute_confirmed=True,
                )
            with self.assertRaises(MigrationPrivacyError):
                export_case_bundle(
                    space, vault, destination_kind="local_peacethinking",
                    destination_url="http://127.0.0.1:3000", local_compute_confirmed=False,
                )
            ok_local, _ = export_case_bundle(
                space, vault, destination_kind="local_peacethinking",
                destination_url="http://127.0.0.1:3000", local_compute_confirmed=True,
            )
            self.assertEqual(ok_local["provenance"]["destination_kind"], "local_peacethinking")

            # CT-B84: external + TLP:RED blocked without recorded consent
            with self.assertRaises(MigrationPrivacyError):
                export_case_bundle(
                    space, vault, destination_kind="external_peacethinking",
                    destination_url="https://peacethinking.ai", include_private=True,
                )
            ok_ext, _ = export_case_bundle(
                space, vault, destination_kind="external_peacethinking",
                destination_url="https://peacethinking.ai", include_private=True,
                consent={
                    "approved_by": "Board Chair",
                    "destination_label": "peacethinking.ai EU",
                    "terms_shown": True,
                    "allow_tlp": "TLP:RED",
                },
            )
            self.assertEqual(len(ok_ext["options"]), 2)
            self.assertEqual(ok_ext["provenance"]["recorded_consent"]["approved_by"], "Board Chair")

    def test_pseudonymization_hides_real_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            bundle, _ = export_case_bundle(
                space,
                _sample_vault(),
                pseudonymize=True,
                game_theory_list=[
                    {
                        "id": "GT-001", "title": "PA", "kind": "principal_agent", "tlp": "TLP:CLEAR",
                        "params": {"stakeholders": [{"id": "s1", "name": "Alice Mueller", "is_principal": True, "has_veto": False}]},
                        "evaluation": {"implementation_risk": "low"},
                    }
                ],
                governance_data={
                    "dissents": [{"id": "DIS-001", "author": "Bob Schmidt", "summary": "Risk", "tlp": "TLP:CLEAR", "status": "open", "objection_sha256": "deadbeef"}]
                },
            )
            raw = json.dumps(bundle)
            self.assertNotIn("Alice Mueller", raw)
            self.assertNotIn("Bob Schmidt", raw)
            self.assertTrue(bundle["stakeholders"][0]["name"].startswith("Stakeholder-"))
            self.assertTrue(bundle["open_objections"][0]["author"].startswith("Stakeholder-"))

    def test_import_validates_hash_and_creates_untested_tlp_red_hypotheses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            bundle = {
                "schema": CASE_SCHEMA,
                "case_meta": {"case_id": "pt-demo-1", "title": "Mediated agreement", "source_app": "peacethinking"},
                "options": [
                    {"title": "Compromise A", "statement": "Shared governance pilot"},
                    {"title": "Compromise B", "statement": "Staged rollout with audit"},
                ],
                "criteria": [
                    {"id": "fair", "name": "Fairness", "weight": 0.5, "is_benefit": True},
                    {"id": "cost", "name": "Cost", "weight": 0.5, "is_benefit": False},
                ],
            }
            bundle["case_meta"]["content_sha256"] = compute_bundle_sha256(bundle)

            tampered = copy.deepcopy(bundle)
            tampered["options"][0]["title"] = "Tampered!"
            with self.assertRaises(MigrationError):
                import_case_bundle(space, tampered)

            imported, log_rec = import_case_bundle(space, bundle, researcher="Alex")
            self.assertEqual(len(imported["imported_hypotheses"]), 2)
            self.assertEqual(imported["tlp"], "TLP:RED")
            self.assertTrue(imported["created_mcda_id"].startswith("MCDA-"))
            self.assertEqual(len(load_mcda_matrices(space)), 1)
            self.assertEqual(log_rec["direction"], "pt_to_ct")
            h1_text = (space / "hypotheses" / "H-001.md").read_text(encoding="utf-8")
            self.assertIn("status: untested", h1_text)
            self.assertIn("TLP:RED", h1_text)

    def test_austria_bjr_demo_exports_cleanly(self) -> None:
        ws = build_workspace_payload(DEMO_VAULT, space_id="austria-bjr-erp", include_copilot_sessions=True)
        with tempfile.TemporaryDirectory() as tmp:
            space = Path(tmp)
            from claimthinking.spaces import load_space_vault
            vault, _, _ = load_space_vault(DEMO_VAULT, "austria-bjr-erp")
            bundle, _ = export_case_bundle(
                space, vault, space_id="austria-bjr-erp", title="AlpenWerk AG", lens="business",
                mcda_list=ws["mcda"], cba_list=ws["cba"], game_theory_list=ws["game_theory"],
                voting_list=ws["voting"], triage_list=ws["triage"], governance_data=ws["governance"],
            )
            self.assertTrue(verify_bundle_integrity(bundle))
            self.assertEqual(len(bundle["evidence_refs"]), 4)
            self.assertTrue(bundle["model_results"]["mcda"][0]["locked"])
            self.assertGreaterEqual(len(bundle["stakeholders"]), 4)


class TestCaseMigrationHTTP(unittest.TestCase):
    def test_http_export_import_and_privacy_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            for d in ("papers", "claims", "hypotheses"):
                (vault / d).mkdir()
            (vault / "hypotheses" / "H-001.md").write_text(
                "---\nid: H-001\ntitle: Private\nstatement: Secret\nstatus: open\ntlp: TLP:RED\nfalsification_criterion: test\n---\nSecret\n",
                encoding="utf-8",
            )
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

                with self.assertRaises(HTTPError) as ctx:
                    post(
                        "/api/migration/export",
                        {"destination_kind": "external_peacethinking", "destination_url": "https://peacethinking.ai", "include_private": True},
                    )
                self.assertEqual(ctx.exception.code, 403)

                exp = post("/api/migration/export", {"destination_kind": "local_file", "include_private": False})
                self.assertEqual(exp["bundle"]["case_meta"]["omitted_private_count"], 1)
                self.assertEqual(len(exp["workspace"]["migrations"]), 1)

                bad_bundle = copy.deepcopy(exp["bundle"])
                bad_bundle["case_meta"]["title"] = "Tampered"
                with self.assertRaises(HTTPError) as ctx2:
                    post("/api/migration/import", {"bundle": bad_bundle})
                self.assertEqual(ctx2.exception.code, 400)

                imp_bundle = {
                    "schema": CASE_SCHEMA,
                    "case_meta": {"case_id": "pt-1", "title": "Returned", "source_app": "peacethinking"},
                    "options": [{"title": "New option from PT"}],
                }
                imp_bundle["case_meta"]["content_sha256"] = compute_bundle_sha256(imp_bundle)
                imp = post("/api/migration/import", {"bundle": imp_bundle})
                self.assertEqual(len(imp["imported"]["imported_hypotheses"]), 1)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
