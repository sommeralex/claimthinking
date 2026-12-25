"""Tests for Domain Lenses, starter templates, and fictional Austrian BJR demo space (CT-B103)."""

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

from demo_vault import demo_ignore

from claimthinking.decision_models import (
    criteria_fingerprint,
    load_cba_analyses,
    load_governance_payload,
    load_mcda_matrices,
    verify_dissent_integrity,
)
from claimthinking.linter import lint_vault
from claimthinking.reviews import load_reviews
from claimthinking.server import make_handler
from claimthinking.spaces import PROJECT_TEMPLATES, create_space, list_spaces, load_space_vault, set_space_lens

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"
SPACE = "austria-bjr-erp"


class AustrianBJRDemoSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.vault_dir = Path(cls.tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, cls.vault_dir, ignore=demo_ignore)
        cls.vault, cls.meta, cls.space_dir = load_space_vault(cls.vault_dir, SPACE)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_listed_with_business_lens_and_expected_counts(self) -> None:
        spaces = {s["id"]: s for s in list_spaces(self.vault_dir)}
        self.assertIn(SPACE, spaces)
        s = spaces[SPACE]
        self.assertEqual(s["lens"], "business")
        self.assertEqual(s["template"], "investment_bjr")
        self.assertEqual((s["paper_count"], s["claim_count"], s["hypothesis_count"]), (3, 4, 2))
        self.assertIn("fictional", s["name"].lower())

    def test_every_document_is_fictional_and_quotes_verify_cleanly(self) -> None:
        for paper in self.vault.papers.values():
            self.assertIn("fictional", paper.pages[0].text.lower(), paper.id)
            self.assertFalse(paper.doi, f"{paper.id} must have no DOI")
        for claim in self.vault.claims.values():
            self.assertEqual(claim.verification.status.value, "verified", claim.id)
            self.assertEqual(claim.verification.matched_page, claim.page, claim.id)
        self.assertEqual(lint_vault(self.vault)["summary"]["total_issues"], 0)

    def test_full_phase1_stack_is_valid_and_bjr_ready(self) -> None:
        mcda_list = load_mcda_matrices(self.space_dir, for_export=False)
        self.assertEqual(len(mcda_list), 1)
        m = mcda_list[0]
        self.assertTrue(m["criteria_lock"]["locked"])
        self.assertEqual(m["criteria_lock"]["criteria_sha256"], criteria_fingerprint(m["criteria"]))
        self.assertEqual(m["analysis"]["topsis"]["winner"], "H-201")

        cba_list = load_cba_analyses(self.space_dir, vault=self.vault, mcda_matrices=mcda_list, for_export=False)
        self.assertEqual(len(cba_list), 1)
        c = cba_list[0]
        self.assertEqual(c["analysis"]["winner_option_id"], "H-201")
        for opt in c["analysis"]["options"]:
            self.assertEqual(opt["evidence"]["verified_share_pct"], 100.0)

        reviews = load_reviews(self.space_dir, self.vault, for_export=False)
        gov = load_governance_payload(
            self.space_dir,
            vault=self.vault,
            reviews_data=reviews,
            mcda_list=mcda_list,
            cba_list=cba_list,
            for_export=False,
        )
        self.assertEqual(len(gov["dissents"]), 1)
        self.assertTrue(verify_dissent_integrity(gov["dissents"][0]))
        self.assertEqual(gov["bjr"]["passed_count"], 7)
        self.assertEqual(gov["bjr"]["total_checks"], 7)
        self.assertTrue(gov["bjr"]["ready"])


class LensesAndTemplatesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        shutil.copytree(EXO_VAULT, self.root, ignore=demo_ignore)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_all_five_templates_seed_expected_records(self) -> None:
        self.assertGreaterEqual(len(PROJECT_TEMPLATES), 5)
        expectations = {
            "scientific_hypothesis": ("research", 0, 0, 0),
            "investment_bjr": ("business", 1, 1, 1),
            "procurement_bvergg": ("business", 1, 0, 1),
            "strategy_org": ("business", 1, 0, 1),
            "personal_decision": ("personal", 1, 0, 0),
        }
        for tmpl_id, (expected_lens, n_mcda, n_cba, n_debt) in expectations.items():
            sp = create_space(self.root, f"Test {tmpl_id}", template=tmpl_id, lens=expected_lens, researcher="Alex")
            self.assertEqual(sp["lens"], expected_lens)
            sdir = self.root / "spaces" / sp["id"]
            self.assertEqual(len(load_mcda_matrices(sdir)), n_mcda, tmpl_id)
            self.assertEqual(len(load_cba_analyses(sdir)), n_cba, tmpl_id)
            gov = load_governance_payload(sdir, vault=load_space_vault(self.root, sp["id"])[0])
            self.assertEqual(len(gov["debt"]), n_debt, tmpl_id)

    def test_set_space_lens_validates_and_persists(self) -> None:
        sp = create_space(self.root, "Switchable Project", lens="research")
        updated = set_space_lens(self.root, sp["id"], "business")
        self.assertEqual(updated["lens"], "business")
        updated2 = set_space_lens(self.root, sp["id"], "personal")
        self.assertEqual(updated2["lens"], "personal")
        with self.assertRaises(ValueError):
            set_space_lens(self.root, sp["id"], "invalid-lens")


class LensesHttpTests(unittest.TestCase):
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

    def test_create_business_space_and_switch_lens_over_http(self) -> None:
        status, res = self.post("/api/spaces", {
            "name": "Board Capex 2027",
            "kind": "project",
            "lens": "business",
            "template": "investment_bjr",
            "researcher": "CFO",
        })
        self.assertEqual(status, 200)
        sid = res["space"]["id"]
        self.assertEqual(res["space"]["lens"], "business")
        self.assertEqual(len(res["workspace"]["mcda"]), 1)
        self.assertEqual(len(res["workspace"]["cba"]), 1)
        self.assertEqual(len(res["workspace"]["governance"]["debt"]), 1)

        status, switched = self.post("/api/spaces/lens", {"space_id": sid, "lens": "personal"})
        self.assertEqual(status, 200)
        self.assertEqual(switched["space"]["lens"], "personal")

        status, err = self.post("/api/spaces/lens", {"space_id": sid, "lens": "mars"})
        self.assertEqual(status, 400)
