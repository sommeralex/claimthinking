import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking.hypotheses_mgr import add_source_ref, hypothesis_to_payload, remove_source_ref, save_hypothesis_markdown
from claimthinking.hypothesis_provenance import (
    format_source_ref,
    list_versions,
    normalize_source_refs,
    parse_source_ref,
    resolve_source_refs,
)
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.spaces import load_space_vault
from demo_vault import demo_ignore

REPO_ROOT = Path(__file__).resolve().parents[1]
EXO_VAULT = REPO_ROOT / "examples" / "exoplanet_vault"

TWO_PARAGRAPH_PAPER = """---
id: para2025
type: paper
title: "Paragraph test paper"
authors:
  - "A"
year: 2025
tlp: "TLP:CLEAR"
---

## Page 1

Opening page text.

## Page 2

First paragraph about flux.

Second paragraph about the centroid shift during ingress.
"""


LEGACY_HYPOTHESIS = """---
id: H-050
title: "Written before provenance tracking"
statement: "Legacy statement."
status: open
tlp: "TLP:CLEAR"
---

Legacy notes.
"""


def _copy_vault(tmp: str) -> Path:
    root = Path(tmp) / "vault"
    shutil.copytree(EXO_VAULT, root, ignore=demo_ignore)  # skip local caches, sessions and uploads
    shutil.rmtree(root / ".claimthinking", ignore_errors=True)
    (root / "papers" / "para2025.md").write_text(TWO_PARAGRAPH_PAPER, encoding="utf-8")
    (root / "hypotheses" / "H-050.md").write_text(LEGACY_HYPOTHESIS, encoding="utf-8")
    return root


class SourceRefFormatTests(unittest.TestCase):
    def test_three_levels_of_precision_round_trip(self):
        self.assertEqual(parse_source_ref("[[kim2025]]")["level"], "document")
        self.assertEqual(parse_source_ref("[[kim2025]] p.4")["level"], "page")
        r = parse_source_ref("[[kim2025]] p.4 ¶3 — ingress asymmetry")
        self.assertEqual((r["paper_id"], r["page"], r["paragraph"], r["note"]), ("kim2025", 4, 3, "ingress asymmetry"))
        self.assertEqual(format_source_ref("kim2025", 4, 3, "ingress asymmetry"), "[[kim2025]] p.4 ¶3 — ingress asymmetry")
        # A paragraph without a page is meaningless and is dropped rather than guessed.
        self.assertEqual(format_source_ref("kim2025", None, 3), "[[kim2025]]")
        self.assertIsNone(parse_source_ref("kim2025 page 4"))
        self.assertEqual(
            normalize_source_refs([{"paper_id": "a", "page": 2}, "[[a]] p.2", "not a ref"]),
            ["[[a]] p.2"],
        )


class HypothesisProvenanceTests(unittest.TestCase):
    def test_versions_author_and_history_are_kept_on_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            vault, _, space_dir = load_space_vault(root, "default")
            created = save_hypothesis_markdown(
                space_dir,
                {"id": "H-010", "title": "First title", "statement": "S", "researcher": "alice",
                 "author_context": "Came up while re-reading the ingress plots.", "tags": ["t1"],
                 "counter_evidence_checked": True},
                vault=vault,
            )
            self.assertEqual(created["meta"]["version"], 1)
            self.assertEqual(created["meta"]["author"], "alice")
            self.assertTrue(created["meta"]["created_at"])
            checked_at = created["meta"]["counter_evidence_checked_at"]

            vault, _, _ = load_space_vault(root, "default")
            payload = hypothesis_to_payload(vault.hypotheses["H-010"])
            payload.pop("tags")  # the editor form does not send tags
            payload.update(title="Second title", researcher="bob", change_note="Sharper wording")
            second = save_hypothesis_markdown(space_dir, payload, vault=vault)
            self.assertEqual(second["meta"]["version"], 2)
            self.assertEqual(second["meta"]["author"], "alice")  # creator never changes
            self.assertEqual(second["meta"]["last_edited_by"], "bob")
            self.assertEqual(second["meta"]["tags"], ["t1"])
            self.assertEqual(second["meta"]["author_context"], "Came up while re-reading the ingress plots.")
            self.assertEqual(second["meta"]["counter_evidence_checked_at"], checked_at)

            hist = space_dir / "hypotheses" / "_history" / "H-010" / "v001.md"
            self.assertTrue(hist.exists())
            vault, _, _ = load_space_vault(root, "default")
            self.assertNotIn("v001", vault.hypotheses)  # history files are never loaded as hypotheses
            h = vault.hypotheses["H-010"]
            versions = list_versions(h.history_dir, {"title": h.title, "version": h.version})
            self.assertEqual([v["version"] for v in versions], [1, 2])
            self.assertEqual(versions[0]["title"], "First title")
            self.assertIn("title", versions[1]["changed"])

    def test_paragraph_reference_shows_archived_text_not_stored_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            vault, _, space_dir = load_space_vault(root, "default")
            before = vault.hypotheses["H-001"].version
            add_source_ref(space_dir, vault, "H-001", {"paper_id": "para2025", "page": 2, "paragraph": 2}, researcher="alice")
            vault, _, _ = load_space_vault(root, "default")
            h = vault.hypotheses["H-001"]
            self.assertIn("[[para2025]] p.2 ¶2", h.source_refs)
            self.assertEqual(h.version, before + 1)
            resolved = {r["raw"]: r for r in resolve_source_refs(h.source_refs, vault.papers)}
            self.assertTrue(resolved["[[para2025]] p.2 ¶2"]["locator_valid"])
            self.assertEqual(resolved["[[para2025]] p.2 ¶2"]["excerpt"], "Second paragraph about the centroid shift during ingress.")
            bad = resolve_source_refs(["[[para2025]] p.2 ¶9", "[[nope]]"], vault.papers)
            self.assertFalse(bad[0]["locator_valid"])
            self.assertFalse(bad[1]["found"])

    def test_placing_checks_the_locator_and_never_saves_the_same_place_twice(self):
        # CT-B42: a hypothesis dropped on a paragraph, a page or a document title.
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            vault, _, space_dir = load_space_vault(root, "default")
            before = vault.hypotheses["H-050"].version
            saved = add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2, "paragraph": 2}, researcher="alice")
            self.assertEqual(saved["ref"], "[[para2025]] p.2 ¶2")
            vault, _, _ = load_space_vault(root, "default")
            self.assertEqual(vault.hypotheses["H-050"].version, before + 1)
            self.assertEqual(vault.hypotheses["H-050"].change_note, "Added reference to para2025 p.2 ¶2")
            # The same place again (even with a different note) is reported, not saved again.
            again = add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2, "paragraph": 2, "note": "x"})
            self.assertTrue(again["already"])
            vault, _, _ = load_space_vault(root, "default")
            self.assertEqual(vault.hypotheses["H-050"].version, before + 1)
            # Page and whole document are different places from the paragraph.
            add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2})
            vault, _, _ = load_space_vault(root, "default")
            add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025"})
            vault, _, _ = load_space_vault(root, "default")
            self.assertEqual(vault.hypotheses["H-050"].source_refs, ["[[para2025]] p.2 ¶2", "[[para2025]] p.2", "[[para2025]]"])
            # Places that do not exist in the archived document are refused.
            with self.assertRaises(ValueError):
                add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 9})
            with self.assertRaises(ValueError):
                add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2, "paragraph": 3})
            with self.assertRaises(KeyError):
                add_source_ref(space_dir, vault, "H-999", {"paper_id": "para2025"})

    def test_undo_removes_one_reference_as_a_new_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            vault, _, space_dir = load_space_vault(root, "default")
            add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2})
            vault, _, _ = load_space_vault(root, "default")
            saved = add_source_ref(space_dir, vault, "H-050", {"paper_id": "para2025", "page": 2, "paragraph": 1})
            vault, _, _ = load_space_vault(root, "default")
            v = vault.hypotheses["H-050"].version
            remove_source_ref(space_dir, vault, "H-050", saved["ref"], researcher="alice")
            vault, _, _ = load_space_vault(root, "default")
            h = vault.hypotheses["H-050"]
            self.assertEqual(h.source_refs, ["[[para2025]] p.2"])  # only the dropped place is gone
            self.assertEqual(h.version, v + 1)  # undo is a new version; history keeps the old one
            self.assertEqual(h.change_note, "Removed reference to para2025 p.2 ¶1")
            self.assertEqual(len(list_versions(h.history_dir, {"title": h.title, "version": h.version})), h.version)
            with self.assertRaises(KeyError):
                remove_source_ref(space_dir, vault, "H-050", saved["ref"])

    def test_shareable_export_drops_references_to_private_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            vault, _, space_dir = load_space_vault(root, "default")
            add_source_ref(space_dir, vault, "H-050", {"paper_id": "lab_speckle2026", "page": 1}, researcher="alice")
            local = build_workspace_payload(root)
            shared = build_workspace_payload(root, exclude_tlp_red=True)
            refs = lambda ws: [r["paper_id"] for h in ws["hypotheses"] if h["id"] == "H-050" for r in h["source_refs"]]
            self.assertIn("lab_speckle2026", refs(local))
            h_local = next(h for h in local["hypotheses"] if h["id"] == "H-050")
            self.assertEqual(h_local["author"], "")  # written before tracking: not credited to the first editor
            self.assertEqual(h_local["last_edited_by"], "alice")
            self.assertNotIn("lab_speckle2026", refs(shared))
            self.assertNotIn("lab_speckle2026", json.dumps([h for h in shared["hypotheses"] if h["id"] == "H-050"]))
            # The demo's private hypothesis H-004 (TLP:RED) and its context never reach a shareable export.
            self.assertNotIn("H-004", [h["id"] for h in shared["hypotheses"]])
            self.assertNotIn("unpublished speckle", json.dumps(shared["hypotheses"]))


class ExportPrivacyTests(unittest.TestCase):
    def test_exports_contain_no_local_paths_but_do_contain_page_text(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            exported = build_workspace_payload(root, include_copilot_sessions=False, include_page_text=True)
            raw = json.dumps(exported, default=str)
            self.assertNotIn(str(root.resolve()), raw)
            self.assertNotIn(os.path.expanduser("~"), raw)
            self.assertNotIn(str(REPO_ROOT), raw)
            self.assertEqual(exported["vault_root"], "")
            self.assertTrue(any(p["pages"] for p in exported["papers"]))  # static demo reader needs text
            live = build_workspace_payload(root)
            self.assertEqual(live["vault_root"], str(root))


class HypothesisProvenanceHttpTests(unittest.TestCase):
    def test_history_and_add_ref_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _copy_vault(tmp)
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root))
            port = server.server_address[1]
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                def post(path, payload):
                    req = Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(),
                                  headers={"Content-Type": "application/json"}, method="POST")
                    with urlopen(req, timeout=20) as r:
                        return json.loads(r.read())

                res = post("/api/hypotheses/add_ref", {"space_id": "default", "id": "H-050",
                                                       "ref": {"paper_id": "para2025", "page": 2, "paragraph": 1}})
                h = next(x for x in res["workspace"]["hypotheses"] if x["id"] == "H-050")
                self.assertEqual(h["version"], 2)
                self.assertEqual(h["source_refs"][0]["excerpt"], "First paragraph about flux.")
                with urlopen(f"http://127.0.0.1:{port}/api/hypotheses/history?space=default&id=H-050", timeout=20) as r:
                    hist = json.loads(r.read())
                self.assertEqual(len(hist["versions"]), 2)
                self.assertIn("source_refs", hist["versions"][-1]["changed"])
                with self.assertRaises(HTTPError) as ctx:
                    post("/api/hypotheses/add_ref", {"space_id": "default", "id": "H-050", "ref": {"paper_id": "missing"}})
                self.assertEqual(ctx.exception.code, 404)
                # Dropping the same place twice: answered without a new version (CT-B42).
                again = post("/api/hypotheses/add_ref", {"space_id": "default", "id": "H-050",
                                                         "ref": {"paper_id": "para2025", "page": 2, "paragraph": 1}})
                self.assertTrue(again["already"])
                self.assertIsNone(again["saved"])
                with self.assertRaises(HTTPError) as ctx:
                    post("/api/hypotheses/add_ref", {"space_id": "default", "id": "H-050", "ref": {"paper_id": "para2025", "page": 7}})
                self.assertEqual(ctx.exception.code, 400)
                # Undo after a drop.
                res = post("/api/hypotheses/remove_ref", {"space_id": "default", "id": "H-050", "ref": "[[para2025]] p.2 ¶1"})
                h = next(x for x in res["workspace"]["hypotheses"] if x["id"] == "H-050")
                self.assertEqual(h["source_refs"], [])
                self.assertEqual(h["version"], 3)
                with self.assertRaises(HTTPError) as ctx:
                    post("/api/hypotheses/remove_ref", {"space_id": "default", "id": "H-050", "ref": "[[para2025]] p.2 ¶1"})
                self.assertEqual(ctx.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
