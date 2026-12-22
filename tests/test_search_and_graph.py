import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from claimthinking.graph import load_vault
from claimthinking.models import VerificationStatus
from claimthinking.search import SearchIndex


DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"


class TestSearchAndGraph(unittest.TestCase):
    def test_demo_vault_loads_and_verifies_claims(self):
        vault = load_vault(DEMO_VAULT)
        self.assertGreaterEqual(len(vault.papers), 6)
        self.assertGreaterEqual(len(vault.claims), 8)
        self.assertGreaterEqual(len(vault.hypotheses), 4)

        # C-004 is exact verbatim from kim2025 p. 6
        self.assertEqual(vault.claims["C-004"].verification.status, VerificationStatus.VERIFIED)
        # C-007 is intentional tampered quote demo
        self.assertNotEqual(vault.claims["C-007"].verification.status, VerificationStatus.VERIFIED)

    def test_ach_matrix_ranks_by_least_contradictions(self):
        vault = load_vault(DEMO_VAULT)
        ach = vault.get_ach_matrix(group="S-42-origin")
        ranking = ach["ranking"]
        # H-002 has 0 contradictions among approved verified claims and should lead
        self.assertEqual(ranking[0]["hypothesis_id"], "H-002")
        self.assertEqual(ranking[0]["contradictions"], 0)
        # H-001 has 1 hard contradiction (C-004)
        h1 = next(r for r in ranking if r["hypothesis_id"] == "H-001")
        self.assertEqual(h1["contradictions"], 1)

    def test_neighborhood_and_chronology(self):
        vault = load_vault(DEMO_VAULT)
        hood = vault.get_hypothesis_neighborhood("H-001")
        self.assertTrue(any(c["claim_id"] == "C-004" for c in hood["contradicting"]))
        self.assertTrue(any(c["claim_id"] == "C-002" for c in hood["supporting"]))

        timeline = vault.get_chronological_timeline("H-002")
        years = [item["year"] for item in timeline]
        self.assertEqual(years, sorted(years))

    def test_two_jobs_can_build_the_same_new_index_at_once(self):
        # A background index job and a deep search both start on a project without an index.
        vault = load_vault(DEMO_VAULT)
        papers, claims = list(vault.papers.values()), list(vault.claims.values())
        for _ in range(15):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "index.sqlite"
                start, errors, results = threading.Barrier(4), [], []

                def build():
                    start.wait()
                    try:
                        results.append(SearchIndex(path).sync(papers, claims))
                    except Exception as exc:  # noqa: BLE001 - the test reports every failure
                        errors.append(repr(exc))

                threads = [threading.Thread(target=build) for _ in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(errors, [])
                self.assertEqual(sum(r["added"] for r in results), len(papers) + len(claims))
                conn = sqlite3.connect(str(path))
                try:
                    counts = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("chunks", "chunks_fts", "doc_fingerprints")]
                finally:
                    conn.close()
                self.assertEqual(counts[0], counts[1], counts)  # every page once in the word index
                self.assertEqual(counts[2], len(papers) + len(claims))
                self.assertTrue(SearchIndex(path).search("photocenter centroid shifted").found)

    def test_search_index_rebuild_and_zero_hit_refusal(self):
        vault = load_vault(DEMO_VAULT)
        with tempfile.TemporaryDirectory() as tmp:
            idx = SearchIndex(Path(tmp) / "index.sqlite")
            counts = idx.rebuild(list(vault.papers.values()), list(vault.claims.values()))
            self.assertGreater(counts["paper_pages"], 0)

            hit_res = idx.search("photocenter centroid shifted", maxims=vault.maxims)
            self.assertTrue(hit_res.found)
            self.assertTrue(any(h.citation_key == "kim2025" for h in hit_res.evidenced_hits))

            miss_res = idx.search("superconducting cuprate phonon coupling", threshold=0.3)
            self.assertFalse(miss_res.found)
            self.assertIn("Nothing found", miss_res.message)


if __name__ == "__main__":
    unittest.main()
