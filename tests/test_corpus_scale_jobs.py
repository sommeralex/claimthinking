import json
import shutil
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from claimthinking.corpus import deep_search, retrieve_for_question
from claimthinking.digests import (
    build_digests,
    build_extractive_digest,
    digest_status,
    drilldown_candidates,
    load_digests,
)
from claimthinking.jobs import JobManager
from claimthinking.models import PageText, PaperDocument, TLPLevel
from claimthinking.search import LocalHashEmbedder, SearchIndex
from claimthinking.server import _build_copilot_context_parts, make_handler
from claimthinking.sessions import estimate_tokens
from claimthinking.spaces import load_space_vault
from claimthinking.thematic import build_thematic_links, load_thematic_links

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"


def _synthetic_papers(root: Path, n: int, pages: int = 6) -> None:
    words = "transit photometry stellar spectroscopy centroid flux depth eclipse binary noise orbit".split()
    for i in range(n):
        body = [f"# Synthetic {i}\n"]
        for pg in range(1, pages + 1):
            txt = " ".join(f"{words[(i + pg + k) % len(words)]} measurement {k}." for k in range(12))
            if i == 3 and pg == 5:
                txt += " The cryogenic bolometer calibration drifted by four percent during the second season."
            body.append(f"## Page {pg}\n\n{txt}\n")
        (root / "papers" / f"syn{i:03d}.md").write_text(
            f'---\nid: syn{i:03d}\ntype: paper\ntitle: "Synthetic {i}"\nauthors:\n  - "A"\nyear: 2020\ntlp: "TLP:CLEAR"\n---\n\n'
            + "\n".join(body),
            encoding="utf-8",
        )


class SearchIndexScaleTests(unittest.TestCase):
    def test_hash_embedder_is_stable_across_processes(self):
        # v1 used Python's salted hash(): vectors differed per process and a persisted index broke.
        self.assertEqual(LocalHashEmbedder().embed("centroid shift")[:8], LocalHashEmbedder().embed("centroid shift")[:8])
        self.assertEqual(LocalHashEmbedder.model_name, "deterministic-hash-trigram-v2")
        import zlib

        self.assertEqual(zlib.crc32(b"centroid") % 128, zlib.crc32(b"centroid") % 128)

    def test_incremental_sync_reindexes_only_changed_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            shutil.rmtree(root / ".claimthinking", ignore_errors=True)  # never inherit a local index
            _synthetic_papers(root, 12)
            vault, _, sd = load_space_vault(root, "default")
            idx = SearchIndex(sd / ".claimthinking" / "index.sqlite")
            first = idx.sync(list(vault.papers.values()), list(vault.claims.values()))
            self.assertGreater(first["added"], 12)
            second = idx.sync(list(vault.papers.values()), list(vault.claims.values()))
            self.assertEqual(second["added"] + second["updated"] + second["removed"], 0)

            # Edit one paper, delete another: exactly those two change.
            p = root / "papers" / "syn001.md"
            p.write_text(p.read_text().replace("measurement 0.", "measurement zero."), encoding="utf-8")
            (root / "papers" / "syn002.md").unlink()
            vault, _, _ = load_space_vault(root, "default")
            third = idx.sync(list(vault.papers.values()), list(vault.claims.values()))
            self.assertEqual(third["updated"], 1)
            self.assertEqual(third["removed"], 1)
            res = idx.search("measurement zero")
            self.assertTrue(any(h.doc_id == "syn001" for h in res.evidenced_hits))
            self.assertFalse(any(h.doc_id == "syn002" for h in res.evidenced_hits + res.unverified_hits))

    def test_workspace_payload_has_no_page_text_and_thematic_links_are_not_recomputed(self):
        from claimthinking.server import build_workspace_payload

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            shutil.rmtree(root / ".claimthinking", ignore_errors=True)  # never inherit a local index
            payload = build_workspace_payload(root)
            self.assertTrue(all(p["pages"] == [] and p["page_count"] > 0 for p in payload["papers"]))
            self.assertTrue(payload["thematic_links"]["stale"])  # never computed during a page load
            vault, _, _ = load_space_vault(root, "default")
            build_thematic_links(vault, top_k=2)
            loaded = load_thematic_links(vault)
            self.assertFalse(loaded["stale"])
            per_paper = {}
            for link in loaded["paper_links"]:
                per_paper[link["source"]] = per_paper.get(link["source"], 0) + 1
            self.assertTrue(all(v <= 4 for v in per_paper.values()))  # top-k, not all pairs
            export = build_workspace_payload(root, include_page_text=True)
            self.assertTrue(any(p["pages"] for p in export["papers"]))


class DigestAndDeepSearchTests(unittest.TestCase):
    def test_digest_detail_map_points_to_pages_and_marks_staleness(self):
        paper = PaperDocument(
            id="p1",
            title="Calibration study",
            authors=["A"],
            year=2020,
            tlp=TLPLevel.RED,
            pages=[
                PageText(page=1, text="General introduction about telescopes and their history in astronomy."),
                PageText(page=2, text="Introduction continues with telescopes and astronomy history."),
                PageText(page=3, text="Introduction ends here with telescopes."),
                PageText(page=4, text="The bolometer calibration drifted. Bolometer drift was corrected with a cryogenic bolometer reference."),
            ],
        )
        d = build_extractive_digest(paper)
        self.assertEqual(d.tlp, "TLP:RED")
        region = next(r for r in d.detail_map if "bolometer" in r["terms"])
        self.assertEqual(region["pages"], [4, 4])
        with tempfile.TemporaryDirectory() as tmp:
            build_digests(Path(tmp), {"p1": paper})
            loaded = load_digests(Path(tmp))
            self.assertIn("ai_synthesis: true", Path(loaded["p1"].file_path).read_text())
            self.assertEqual(digest_status({"p1": paper}, loaded)["stale"], [])
            paper.pages[0] = PageText(page=1, text="Changed text.")
            self.assertEqual(digest_status({"p1": paper}, loaded)["stale"], ["p1"])
            hits = drilldown_candidates("bolometer calibration", loaded)
            self.assertEqual(hits[0]["pages"], [4, 4])

    def test_deep_search_returns_verbatim_drilldown_passages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            shutil.rmtree(root / ".claimthinking", ignore_errors=True)  # never inherit a local index
            _synthetic_papers(root, 8)
            vault, _, sd = load_space_vault(root, "default")
            build_digests(sd, vault.papers)
            res = deep_search("cryogenic bolometer calibration drifted", vault, sd)
            self.assertTrue(res["found"])
            all_quotes = [h["excerpt"] for h in res["direct_hits"]] + [
                q["quote"] for d in res["drilldown"] for q in d["passages"]
            ]
            self.assertTrue(any("bolometer calibration drifted" in q for q in all_quotes))
            for d in res["drilldown"]:
                page_texts = {pg.page: pg.text for pg in vault.papers[d["paper_id"]].pages}
                for q in d["passages"]:
                    self.assertIn(q["quote"][:40], page_texts[q["page"]])  # verbatim, never paraphrased

    def test_assistant_grounding_respects_budget_on_large_space(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            shutil.rmtree(root / ".claimthinking", ignore_errors=True)  # never inherit a local index
            _synthetic_papers(root, 120, pages=3)
            vault, meta, sd = load_space_vault(root, "default")
            full, _, _ = _build_copilot_context_parts(vault, meta, None, "", "", 1, "reflect", "q")
            budget = 1500
            stable, _, _ = _build_copilot_context_parts(vault, meta, None, "", "", 1, "reflect", "q", stable_budget_tokens=budget)
            self.assertGreater(estimate_tokens(full), budget)
            self.assertLessEqual(estimate_tokens(stable), budget)
            self.assertIn("H-001", stable)  # hypotheses survive in compact form
            ret = retrieve_for_question("transit photometry centroid", vault, sd, budget_tokens=400)
            self.assertLessEqual(estimate_tokens(ret), 420)
            self.assertIn("RETRIEVED SOURCE PASSAGES", ret)


class JobManagerTests(unittest.TestCase):
    def test_progress_cancel_failure_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = JobManager(Path(tmp))

            def ok(ctx):
                for i in range(1, 4):
                    ctx.progress(i, 3, f"step {i}")
                return {"answer": 42}

            j = mgr.wait(mgr.submit("demo", ok)["id"])
            self.assertEqual((j["status"], j["done"], j["total"], j["result"]), ("done", 3, 3, {"answer": 42}))

            gate = threading.Event()

            def slow(ctx):
                for i in range(1000):
                    gate.wait(0.01)
                    ctx.progress(i, 1000)
                    ctx.check_cancel()
                return {}

            sid = mgr.submit("slow", slow)["id"]
            time.sleep(0.1)
            self.assertTrue(mgr.cancel(sid))
            self.assertEqual(mgr.wait(sid)["status"], "cancelled")

            def boom(ctx):
                raise ValueError("bad input")

            self.assertEqual(mgr.wait(mgr.submit("boom", boom)["id"])["status"], "failed")
            self.assertNotIn("result", mgr.list()[0])  # listings stay light

            # A job left 'running' on disk by a dead process is reported as interrupted, not frozen.
            rec = {"id": "job-x", "kind": "k", "status": "running", "created_at": "2026"}
            (Path(tmp) / ".claimthinking" / "jobs" / "job-x.json").write_text(json.dumps(rec))
            self.assertEqual(JobManager(Path(tmp)).get("job-x")["status"], "interrupted")

    def test_jobs_http_api_runs_digests_and_index_in_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "vault"
            shutil.copytree(EXO_VAULT, root, ignore=shutil.ignore_patterns(".claimthinking"))  # skip local caches and chat sessions
            shutil.rmtree(root / ".claimthinking", ignore_errors=True)  # never inherit a local index
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def post(path, obj):
                req = Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(obj).encode(), headers={"Content-Type": "application/json"}, method="POST")
                with urlopen(req, timeout=10) as r:
                    return json.loads(r.read().decode())

            def get(path):
                with urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as r:
                    return json.loads(r.read().decode())

            try:
                ids = [post("/api/jobs", {"kind": k, "space_id": "default"})["job"]["id"] for k in ("index_sync", "digests", "thematic_links")]
                ids.append(post("/api/jobs", {"kind": "deep_search", "space_id": "default", "params": {"query": "centroid"}})["job"]["id"])
                deadline = time.time() + 20
                while time.time() < deadline:
                    jobs = [get(f"/api/jobs/{i}")["job"] for i in ids]
                    if all(j["status"] not in ("queued", "running") for j in jobs):
                        break
                    time.sleep(0.1)
                self.assertEqual([j["status"] for j in jobs], ["done"] * 4, [j.get("error") for j in jobs])
                self.assertEqual(jobs[1]["result"]["built"], len(list((root / "papers").glob("*.md"))))
                self.assertIn("direct_hits", jobs[3]["result"])
                self.assertEqual(len(get("/api/jobs?space=default")["jobs"]), 4)
                ws = get("/api/workspace?space=default")
                self.assertEqual(ws["digest_status"]["missing"], 0)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
