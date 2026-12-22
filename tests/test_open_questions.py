"""Open questions (CT-B40): fixed rules find where a new hypothesis is missing, without AI."""

import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from demo_vault import demo_ignore  # noqa: E402
from claimthinking.graph import load_vault  # noqa: E402
from claimthinking.open_questions import find_open_questions, load_set_aside, phrases, set_aside  # noqa: E402
from claimthinking.server import build_workspace_payload, make_handler  # noqa: E402
from claimthinking.synthesis import load_proposals  # noqa: E402

DEMO = ROOT / "examples" / "exoplanet_vault"


class SmallVault(unittest.TestCase):
    """Builds a project from a few sentences. The texts are written for the test."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for sub in ("papers", "claims", "hypotheses", "concepts"):
            (self.root / sub).mkdir()

    def paper(self, pid, *pages, tlp="TLP:CLEAR"):
        text = "\n\n".join(f"## Page {i}\n\n{t}" for i, t in enumerate(pages, 1))
        (self.root / "papers" / f"{pid}.md").write_text(
            f'---\nid: {pid}\ntitle: "{pid}"\nyear: 2020\ntlp: "{tlp}"\n---\n\n{text}\n', encoding="utf-8")

    def claim(self, cid, source, quote, extra="", page=1, tlp="TLP:CLEAR", status="approved"):
        (self.root / "claims" / f"{cid}.md").write_text(
            f'---\nid: {cid}\ntitle: "{cid}"\nsource: {source}\npage: {page}\nstatus: {status}\ntlp: "{tlp}"\n'
            f'quote: "{quote}"\n{extra}---\n\n{cid}\n', encoding="utf-8")

    def hyp(self, hid, extra="", status="open", tlp="TLP:CLEAR"):
        (self.root / "hypotheses" / f"{hid}.md").write_text(
            f'---\nid: {hid}\ntitle: "{hid}"\nstatement: "Statement of {hid}."\nstatus: {status}\ntlp: "{tlp}"\n{extra}---\n\n{hid}\n',
            encoding="utf-8")

    def find(self, kind=None, where="open"):
        found = find_open_questions(load_vault(self.root), self.root)[where]
        return [q for q in found if kind in (None, q["kind"])]


FISH = "Dietary fish oil lowers blood viscosity in healthy adults."
RAYNAUD = "Patients with Raynaud syndrome show raised blood viscosity in winter."


class BridgeTests(SmallVault):
    def swanson(self):
        self.paper("fishoil", FISH)
        self.paper("raynaud", RAYNAUD)
        self.claim("C-001", "fishoil", FISH)
        self.claim("C-002", "raynaud", RAYNAUD)

    def test_two_literatures_that_share_a_phrase_are_a_question(self):
        self.swanson()
        found = self.find("bridge")
        self.assertEqual([q["claims"] for q in found], [["C-001", "C-002"]])
        self.assertIn("“blood viscosity”", found[0]["title"])

    def test_a_page_that_uses_both_wordings_answers_it_and_is_named(self):
        self.swanson()
        self.paper("review", "Nothing here.", "We gave fish oil to people with Raynaud syndrome.")
        self.assertEqual(self.find("bridge"), [])
        self.assertIn("review p.2", self.find("bridge", "connected")[0]["connected"])

    def test_a_hypothesis_that_names_both_quotes_answers_it(self):
        self.swanson()
        self.hyp("H-001", 'author_context: "Combines C-001, C-002."\n')
        self.assertEqual(self.find("bridge"), [])

    def test_a_refuted_hypothesis_about_both_quotes_counts_as_tried(self):
        self.paper("fishoil", FISH)
        self.paper("raynaud", RAYNAUD)
        self.claim("C-001", "fishoil", FISH, "supports:\n  - H-001\n")
        self.claim("C-002", "raynaud", RAYNAUD, "contradicts:\n  - H-001\n")
        self.hyp("H-001", status="refuted")
        self.assertEqual(self.find("bridge"), [])

    def test_single_shared_words_are_no_bridge(self):
        self.paper("a", "The survey reveals a sharp increase of 12 percent.")
        self.paper("b", "Our image reveals two galaxies at 9 percent contrast.")
        self.claim("C-001", "a", "The survey reveals a sharp increase of 12 percent.")
        self.claim("C-002", "b", "Our image reveals two galaxies at 9 percent contrast.")
        self.assertEqual(self.find(), [])

    def test_same_document_or_the_same_text_filed_twice_is_no_bridge(self):
        self.paper("fishoil", FISH + " Low blood viscosity is common in divers.")
        self.paper("copy", FISH)
        self.claim("C-001", "fishoil", FISH)
        self.claim("C-002", "fishoil", "Low blood viscosity is common in divers.")
        self.claim("C-003", "copy", FISH)
        self.assertEqual(self.find("bridge"), [])
        # C-002 and the copy are a pair, but the first document uses the wording of both on one page.
        self.assertEqual([q["claims"] for q in self.find("bridge", "connected")], [["C-002", "C-003"]])

    def test_the_topic_of_the_project_is_reported_not_offered(self):
        for i in range(7):
            text = f"Blood viscosity matters in setting number{'abcdefg'[i]}."
            self.paper(f"p{i}", text)
            self.claim(f"C-00{i}", f"p{i}", text)
        found = find_open_questions(load_vault(self.root))
        self.assertEqual([q for q in found["open"] if "viscosity" in q["title"]], [])
        self.assertIn("Blood viscosity", found["too_common"])

    def test_german_compound_nouns_are_phrases(self):
        self.assertIn("Lichtschwerpunkt", phrases("Der Lichtschwerpunkt wandert.").values())
        self.assertEqual(phrases("und der die das 12 34"), {})

    def test_quotes_that_are_not_on_their_page_or_rejected_are_left_out(self):
        self.paper("fishoil", FISH)
        self.paper("raynaud", RAYNAUD)
        self.claim("C-001", "fishoil", FISH + " Always.")
        self.claim("C-002", "raynaud", RAYNAUD)
        self.claim("C-003", "fishoil", FISH, status="rejected")
        found = find_open_questions(load_vault(self.root))
        self.assertEqual((found["open"], found["checked_quotes"], found["left_out_quotes"]), ([], 1, 2))


class DisagreementTests(SmallVault):
    def both_sides(self, extra_a="", extra_b=""):
        self.paper("a", "Alpha grows quickly.")
        self.paper("b", "Beta shrinks slowly.")
        self.claim("C-001", "a", "Alpha grows quickly.", f"supports:\n  - H-001\n{extra_a}")
        self.claim("C-002", "b", "Beta shrinks slowly.", f"{extra_b}contradicts:\n  - H-001\n")

    def test_quotes_for_and_against_are_a_question(self):
        self.both_sides()
        self.hyp("H-001")
        q, = self.find("conflict")
        self.assertEqual((q["claims"], q["against"], q["hypotheses"]), (["C-001", "C-002"], ["C-002"], ["H-001"]))

    def test_another_hypothesis_supported_by_both_sides_answers_it(self):
        self.both_sides("  - H-002\n", "supports:\n  - H-002\n")
        self.hyp("H-001")
        self.hyp("H-002")
        self.assertEqual(self.find("conflict"), [])
        self.assertIn("H-002", self.find("conflict", "connected")[0]["connected"])

    def test_a_refuted_hypothesis_does_not_answer_it(self):
        self.both_sides("  - H-002\n", "supports:\n  - H-002\n")
        self.hyp("H-001")
        self.hyp("H-002", status="refuted")
        self.assertEqual(len(self.find("conflict")), 1)

    def test_nothing_is_asked_about_a_refuted_hypothesis(self):
        self.both_sides()
        self.hyp("H-001", status="refuted")
        self.assertEqual(self.find(), [])

    def test_quotes_that_contradict_each_other_are_one_question(self):
        self.paper("a", "Alpha grows quickly.")
        self.paper("b", "Beta shrinks slowly.")
        self.claim("C-001", "a", "Alpha grows quickly.", "contradicts:\n  - C-002\n")
        self.claim("C-002", "b", "Beta shrinks slowly.", "contradicts:\n  - C-001\n")
        self.assertEqual(len(self.find("conflict")), 1)

    def test_numbers_that_cannot_both_be_right(self):
        for cid, pid, value in (("C-001", "a", 1120), ("C-002", "b", 910)):
            self.paper(pid, f"We measured {value} ppm.")
            self.claim(cid, pid, f"We measured {value} ppm.",
                       f"quantity: transit_depth\nvalue: {value}\nuncertainty: 25\nunit: ppm\n")
        self.assertEqual([q["claims"] for q in self.find("numbers")], [["C-001", "C-002"]])

    def test_support_from_one_document(self):
        self.paper("a", "Alpha grows quickly. Alpha is green.")
        self.paper("b", "Beta shrinks slowly.")
        self.hyp("H-001")
        self.claim("C-001", "a", "Alpha grows quickly.", "supports:\n  - H-001\n")
        self.claim("C-002", "a", "Alpha is green.", "supports:\n  - H-001\n")
        self.assertEqual([q["claims"] for q in self.find("one_source")], [["C-001", "C-002"]])
        self.claim("C-003", "b", "Beta shrinks slowly.", "supports:\n  - H-001\n")
        self.assertEqual(self.find("one_source"), [])


class SetAsideTests(SmallVault):
    def test_set_aside_undo_and_return_when_the_basis_changes(self):
        self.paper("a", "Alpha grows quickly. Alpha is green.")
        self.hyp("H-001")
        self.claim("C-001", "a", "Alpha grows quickly.", "supports:\n  - H-001\n")
        qid = self.find()[0]["id"]
        set_aside(self.root, qid, "Ada | Lab\nTwo")
        self.assertEqual((self.find(), len(self.find(where="set_aside"))), ([], 1))
        self.assertEqual(load_set_aside(self.root)[qid]["who"], "Ada Lab Two")
        self.assertEqual(load_proposals(self.root), [])  # the note is no proposal
        self.claim("C-002", "a", "Alpha is green.", "supports:\n  - H-001\n")
        self.assertEqual(len(self.find()), 1)
        set_aside(self.root, qid, "Ada", undo=True)
        self.assertEqual(load_set_aside(self.root), {})

    def test_only_a_question_id_is_written(self):
        for bad in ("", "../x", "Q-xyz", "Q-0123456789\n- x"):
            with self.assertRaises(ValueError):
                set_aside(self.root, bad, "Ada")


class DemoAndServerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = Path(self._tmp.name) / "vault"
        shutil.copytree(DEMO, self.vault, ignore=demo_ignore)

    def test_demo_questions(self):
        found = find_open_questions(load_vault(self.vault))
        self.assertEqual({(q["kind"], tuple(q["claims"])) for q in found["open"]}, {
            ("conflict", ("C-002", "C-004", "C-009")),
            ("bridge", ("C-002", "C-005", "C-009")),
            ("one_source", ("C-008",)),
        })
        self.assertEqual([q["connected"] for q in found["connected"]], ["H-002 is supported by both."])
        private, = [q for q in found["open"] if q["claims"] == ["C-008"]]
        self.assertEqual(private["tlp"], "TLP:RED")

    def test_shareable_export_holds_questions_but_nothing_private(self):
        set_aside(self.vault, find_open_questions(load_vault(self.vault))["open"][0]["id"], "Ada")
        ws = build_workspace_payload(self.vault, exclude_tlp_red=True, include_copilot_sessions=False)
        questions = ws["open_questions"]
        self.assertTrue(questions["open"])
        self.assertEqual(questions["set_aside"], [])
        for private in ("C-008", "H-004", "lab_speckle2026", "Ada"):
            self.assertNotIn(private, json.dumps(questions))
        self.assertIsNone(build_workspace_payload(self.vault)["open_questions"])

    def test_over_http(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.vault))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}/api/hypotheses/open-questions"

        def call(url, body=None):
            data = None if body is None else json.dumps(body).encode()
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as res:
                    return res.status, json.load(res)
            except urllib.error.HTTPError as err:
                return err.code, json.load(err)

        status, found = call(f"{base}?space=default")
        self.assertEqual((status, len(found["open"])), (200, 3))
        qid = found["open"][0]["id"]
        status, after = call(f"{base}/set-aside", {"id": qid, "researcher": "Ada"})
        self.assertEqual((status, len(after["open"]), len(after["set_aside"])), (200, 2, 1))
        status, back = call(f"{base}/set-aside", {"id": qid, "undo": True})
        self.assertEqual((status, len(back["open"])), (200, 3))
        self.assertEqual(call(f"{base}/set-aside", {"id": "../../x"})[0], 400)
        self.assertEqual(call(f"{base}?space=nope")[0], 404)


if __name__ == "__main__":
    unittest.main()
