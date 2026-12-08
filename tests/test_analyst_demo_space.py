"""Second demo project (CT-B94): a fictional company ends its IT analyst subscription.

The story the Home replay (CT-B93) will tell must really happen in the engine: every quote is found
word for word on its page, and the rival "full replacement" (H-102) is contradicted only by
documents that researcher B added in the second round, while H-103 ends with no contradiction.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from demo_vault import demo_ignore

from claimthinking.linter import lint_vault
from claimthinking.spaces import list_spaces, load_space_vault
from claimthinking.utils import parse_frontmatter

REPO_ROOT = Path(__file__).resolve().parents[1]
SPACE = "analyst-subscription"


class AnalystDemoSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.vault_dir = Path(cls.tmp.name) / "vault"
        shutil.copytree(REPO_ROOT / "examples" / "exoplanet_vault", cls.vault_dir, ignore=demo_ignore)
        cls.vault, cls.meta, cls.space_dir = load_space_vault(cls.vault_dir, SPACE)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_listed_as_a_second_project(self):
        spaces = {s["id"]: s for s in list_spaces(self.vault_dir)}
        self.assertIn(SPACE, spaces)
        self.assertEqual((spaces[SPACE]["paper_count"], spaces[SPACE]["claim_count"], spaces[SPACE]["hypothesis_count"]), (4, 7, 3))
        self.assertIn("fictional", spaces[SPACE]["name"].lower())

    def test_every_document_says_it_is_fictional(self):
        for paper in self.vault.papers.values():
            self.assertIn("fictional company", paper.pages[0].text, paper.id)
            self.assertFalse(paper.doi, f"{paper.id}: a fictional document must not carry a DOI")

    def test_every_quote_is_found_word_for_word_on_its_page(self):
        for claim in self.vault.claims.values():
            self.assertEqual(claim.verification.status.value, "verified", claim.id)
            self.assertEqual(claim.verification.matched_page, claim.page, claim.id)

    def test_linter_finds_nothing(self):
        self.assertEqual(lint_vault(self.vault)["summary"]["total_issues"], 0)

    def test_full_replacement_is_refuted_and_the_partial_view_leads(self):
        ach = self.vault.get_ach_matrix(SPACE)
        ranking = [(r["hypothesis_id"], r["contradictions"]) for r in ach["ranking"]]
        self.assertEqual(ranking, [("H-103", 0), ("H-101", 1), ("H-102", 3)])
        self.assertEqual(self.vault.hypotheses["H-102"].status.value, "refuted")

    def test_the_refutation_comes_from_the_second_round_of_documents(self):
        """Researcher A added two documents first; H-102 is contradicted only by researcher B's later ones."""
        added = {}
        for path in (self.space_dir / "papers").glob("*.md"):
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            added[meta["id"]] = (str(meta["added_by"]), str(meta["added_at"]))
        first_round = {pid for pid, (who, _) in added.items() if "researcher A" in who}
        self.assertEqual(len(first_round), 2)
        against = [c for c in self.vault.claims.values() if "H-102" in c.contradicts]
        self.assertEqual(len(against), 3)
        for claim in against:
            self.assertNotIn(claim.source, first_round, claim.id)
            self.assertIn("researcher B", added[claim.source][0])
        # The version history shows H-102 open before the second round and refuted after it.
        old, _ = parse_frontmatter((self.space_dir / "hypotheses/_history/H-102/v001.md").read_text(encoding="utf-8"))
        self.assertEqual(old["status"], "open")


class RecordedLocalAiRunTests(unittest.TestCase):
    """The replay's "the local AI proposed" step is a recorded real run (scripts/record_demo_ai_run.py)."""

    @classmethod
    def setUpClass(cls):
        import json
        path = REPO_ROOT / "examples/exoplanet_vault/spaces" / SPACE / "replay/ai_run_round1.json"
        cls.rec = json.loads(path.read_text(encoding="utf-8"))

    def test_ran_on_this_computer_with_a_named_model(self):
        self.assertTrue(self.rec["model_on_this_computer"])
        self.assertTrue(self.rec["model"])
        self.assertTrue(self.rec["model_digest"])
        self.assertTrue(self.rec["raw_answer"].strip())

    def test_the_model_saw_round_one_only(self):
        sent = "\n".join(m["content"] for m in self.rec["messages"])
        for later in ("C-103", "C-104", "C-105", "C-106", "C-107", "H-103", "demofreight_review2026", "demofreight_survey2026"):
            self.assertNotIn(later, sent, f"{later} is from round 2; the model must not have seen it")

    def test_every_stored_proposal_cites_only_round_one_items(self):
        self.assertGreaterEqual(len(self.rec["proposals_after_check"]), 1)
        for p in self.rec["proposals_after_check"]:
            self.assertLessEqual(set(p["cited_claims"]), {"C-101", "C-102"}, p["id"])
            self.assertLessEqual(set(p["combines"]), {"H-101", "H-102", "C-101", "C-102"}, p["id"])
            self.assertTrue(p["falsification_criterion"], p["id"])


if __name__ == "__main__":
    unittest.main()
