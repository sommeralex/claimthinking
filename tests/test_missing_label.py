"""An item without a privacy label counts as private, everywhere, and can be labelled in one step (CT-B102)."""

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from claimthinking.collab import add_whiteboard_note, record_agent_event
from claimthinking.dms import parse_tlp
from claimthinking.graph import load_vault
from claimthinking.inbox import create_inbox_task
from claimthinking.labels import label_missing, unlabelled_items
from claimthinking.mcp_access import restrict_vault
from claimthinking.models import TLPLevel
from claimthinking.spaces import create_space
from claimthinking.server import build_workspace_payload, make_handler

RED, CLEAR = TLPLevel.RED, TLPLevel.CLEAR


class MissingLabelTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vdir = Path(tmp.name) / "vault"
        files = {
            "papers/fox.md": '---\nid: fox\ntype: paper\ntitle: "Foxes"\nyear: 2026\n---\n\n# Foxes\n\n## Page 1\n\nFoxes sleep by day.\n',
            "papers/open.md": '---\nid: open\ntype: paper\ntitle: "Open"\nyear: 2026\ntlp: "TLP:CLEAR"\n---\n\n## Page 1\n\nOwls sleep by day.\n',
            "claims/C-001.md": '---\nid: C-001\ntitle: "Sleep"\nsource: fox\npage: 1\nquote: "Foxes sleep by day."\ntlp:\n---\n\nThey sleep.\n',
            "hypotheses/H-001.md": '---\nid: H-001\ntitle: "By day"\nstatement: "Foxes sleep by day."\n---\n',
            "concepts/den.md": "A den is a home.\n",
            "maxims.md": "# Maxims\n\n1. Measure twice.\n",
        }
        for name, text in files.items():
            path = self.vdir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_a_missing_label_counts_as_private(self):
        self.assertEqual({parse_tlp(None), parse_tlp(""), parse_tlp("nonsense")}, {RED})
        v = load_vault(self.vdir)
        self.assertEqual(
            [v.papers["fox"].tlp, v.claims["C-001"].tlp, v.hypotheses["H-001"].tlp, parse_tlp(v.concepts["den"]["tlp"]), v.maxims_tlp],
            [RED] * 5,
        )
        self.assertEqual(v.papers["open"].tlp, CLEAR)

    def test_connected_programs_and_exports_do_not_get_them(self):
        seen, withheld = restrict_vault(load_vault(self.vdir), CLEAR)
        self.assertEqual((list(seen.papers), list(seen.claims), list(seen.hypotheses), list(seen.concepts), seen.maxims), (["open"], [], [], [], []))
        self.assertEqual(withheld["research rules"], 1)
        payload = json.dumps(build_workspace_payload(self.vdir, exclude_tlp_red=True, include_page_text=True))
        for text in ("Foxes", "Measure twice", "A den is"):
            self.assertNotIn(text, payload)
        self.assertIn("Measure twice", json.dumps(build_workspace_payload(self.vdir)))

    def test_a_shareable_export_holds_nothing_from_around_a_private_project(self):
        create_inbox_task(self.vdir, "zebra task", "counter_evidence", "zebra prompt", tlp="TLP:RED")
        create_inbox_task(self.vdir, "about it", "counter_evidence", "zebra target", tlp="TLP:CLEAR", target_id="H-001")
        create_inbox_task(self.vdir, "open task", "counter_evidence", "p", tlp="TLP:CLEAR")
        record_agent_event(self.vdir, "zebra person", "copilot_assist", "zebra question", tlp="TLP:RED")
        add_whiteboard_note(self.vdir, "zebra person", "H-001", "question", "zebra note")
        create_space(self.vdir, "zebra project")
        (self.vdir / "radar").mkdir()
        (self.vdir / "radar" / "potential_radar.json").write_text(json.dumps([{"id": "Z", "problem": "zebra topic"}]), encoding="utf-8")
        shared = build_workspace_payload(self.vdir, exclude_tlp_red=True, include_copilot_sessions=False, include_page_text=True)
        self.assertNotIn("zebra", json.dumps(shared).lower())
        self.assertEqual([t["title"] for t in shared["mcp_inbox"]], ["open task"])
        self.assertIn("zebra topic", json.dumps(build_workspace_payload(self.vdir)))

    def test_new_items_without_a_label_are_private(self):
        task = create_inbox_task(self.vdir, "t", "counter_evidence", "p")
        self.assertEqual(task["tlp"], "TLP:RED")

    def test_all_missing_labels_are_set_in_one_step_and_nothing_else_changes(self):
        self.assertEqual(sorted(i["id"] for i in unlabelled_items(self.vdir)), ["C-001", "H-001", "den", "fox", "maxims"])
        before = {p: p.read_text(encoding="utf-8") for p in self.vdir.rglob("*.md")}
        self.assertEqual(label_missing(self.vdir, "TLP:GREEN", "Ada"), 5)
        self.assertEqual(unlabelled_items(self.vdir), [])
        v = load_vault(self.vdir)
        self.assertEqual({v.papers["fox"].tlp, v.claims["C-001"].tlp, v.hypotheses["H-001"].tlp, v.maxims_tlp}, {TLPLevel.GREEN})
        self.assertEqual((v.papers["open"].tlp, v.maxims, v.concepts["den"]["body"]), (CLEAR, ["Measure twice."], "A den is a home."))
        for path, old in before.items():
            lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.startswith("tlp:") and ln != "---" and ln]
            self.assertEqual(lines, [ln for ln in old.splitlines() if not ln.startswith("tlp:") and ln != "---" and ln], path.name)
        audit = (self.vdir / ".claimthinking" / "collab_audit.jsonl").read_text(encoding="utf-8")
        self.assertIn("5 items without a privacy level", audit)
        with self.assertRaises(ValueError):
            label_missing(self.vdir, "public", "Ada")

    def test_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.vdir))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()

        def post(path, body):
            req = Request(f"http://127.0.0.1:{server.server_port}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                with build_opener(ProxyHandler({})).open(req, timeout=30) as resp:
                    return resp.status, json.loads(resp.read())
            except HTTPError as err:
                with err:
                    return err.code, json.loads(err.read())

        # Saving a private hypothesis without naming its level used to make it public.
        code, _ = post("/api/hypotheses/save", {"id": "H-001", "title": "By day", "statement": "Still."})
        self.assertEqual((code, load_vault(self.vdir).hypotheses["H-001"].tlp), (200, RED))
        self.assertEqual(post("/api/privacy/label-missing", {"level": "nonsense"})[0], 400)
        code, res = post("/api/privacy/label-missing", {"level": "TLP:CLEAR", "researcher": "Ada"})
        self.assertEqual((code, res["labelled"], res["workspace"]["unlabelled"]), (200, 4, []))


if __name__ == "__main__":
    unittest.main()
