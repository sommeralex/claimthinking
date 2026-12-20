"""AI challenge, review invitations and answers, decision records (CT-B99)."""

import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.request import Request, urlopen

from claimthinking import ai_providers, reviews
from claimthinking.ai_providers import ModelCallRefused, ModelReply
from claimthinking.hypotheses_mgr import save_hypothesis_markdown
from claimthinking.models import TLPLevel
from claimthinking.server import build_workspace_payload, make_handler
from claimthinking.spaces import load_space_vault

from demo_vault import demo_ignore

DEMO = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"
UI = Path(__file__).resolve().parents[1] / "src" / "claimthinking" / "viz" / "ui"

CHALLENGE_ANSWER = json.dumps({
    "strongest_objection": "The centroid shift in C-404 would point to a blend.",
    "alternative_explanations": ["A background eclipsing binary.", ""],
    "decisive_test": "Against: a companion within 2 arcsec. For: speckle imaging without any companion.",
    "weak_points": [{"text": "Only one season of data.", "cited_claims": ["C-001", "C-999"]}],
    "questions_for_reviewers": ["Is the depth the same in all filters?"],
})


def fake_asker(text, seen=None):
    def asker(messages, tlp, model="", **kwargs):
        if seen is not None:
            seen.append({"messages": messages, "tlp": tlp})
        return ModelReply(text=text, provider="ollama", model=model or "test-model", endpoint_is_local=True, seconds=0.1)
    return asker


class ReviewCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vdir = Path(self.tmp.name) / "vault"
        shutil.copytree(DEMO, self.vdir, ignore=demo_ignore)

    def tearDown(self):
        self.tmp.cleanup()

    def vault(self):
        vault, _, space_dir = load_space_vault(self.vdir, "default")
        return vault, space_dir

    def link_private_claim_to_h001(self):
        """The private claim C-008 (from a private document) also speaks for the public H-001."""
        path = self.vdir / "claims" / "C-008.md"
        path.write_text(path.read_text(encoding="utf-8").replace("supports:\n  - H-004", "supports:\n  - H-004\n  - H-001"), encoding="utf-8")


class ChallengeTests(ReviewCase):
    def test_points_are_checked_and_stored(self):
        vault, space_dir = self.vault()
        h = vault.hypotheses["H-001"]
        linked = set(h.supporting_claims) | set(h.contradicting_claims)
        seen = []
        result = reviews.challenge_hypothesis(vault, space_dir, "H-001", requested_by="Ana", asker=fake_asker(CHALLENGE_ANSWER, seen))
        ch = result["challenge"]
        self.assertFalse(result["unusable_answer"])
        self.assertEqual(ch["id"], "CH-001")
        kinds = [p["kind"] for p in ch["points"]]
        self.assertEqual(kinds, ["objection", "alternative", "change_mind", "weak_point", "question"])  # empty alternative dropped
        weak = ch["points"][3]
        self.assertNotIn("C-999", weak["cited_claims"])
        for cid in weak["cited_claims"]:
            self.assertIn(cid, linked)
        self.assertTrue(any("C-999" in n for n in ch["check_notes"]))
        self.assertTrue(any("C-404" in n for n in ch["check_notes"]))  # named in text, not linked
        self.assertTrue((space_dir / "reviews" / "challenges" / "CH-001.md").exists())
        self.assertIn("H-001", seen[0]["messages"][1]["content"])
        # Answering it is recorded with who and when.
        ans = reviews.answer_challenge(space_dir, "CH-001", "We checked all filters.", "Ana")
        self.assertEqual(ans["status"], "answered")
        self.assertEqual(ans["answered_by"], "Ana")

    def test_unusable_answer_stores_nothing(self):
        vault, space_dir = self.vault()
        result = reviews.challenge_hypothesis(vault, space_dir, "H-001", asker=fake_asker("I cannot help with that."))
        self.assertTrue(result["unusable_answer"])
        self.assertFalse((space_dir / "reviews" / "challenges").exists())

    def test_private_material_never_goes_to_a_remote_ai(self):
        self.link_private_claim_to_h001()
        vault, space_dir = self.vault()
        self.assertEqual(reviews._context_tlp(vault, "H-001"), TLPLevel.RED)
        with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "https://ai.example.org"}):
            with mock.patch.object(ai_providers.urllib.request, "urlopen") as sent:
                with self.assertRaises(ModelCallRefused):
                    reviews.challenge_hypothesis(vault, space_dir, "H-001")
                sent.assert_not_called()


class InvitationTests(ReviewCase):
    def invite(self, vault, space_dir, ids=("H-001", "H-002"), allow=("assess", "comment", "propose"), **kw):
        return reviews.create_invitation(vault, space_dir, "Dr. Rivera", list(ids), list(allow), "Ana", message="Please look", **kw)

    def test_private_items_are_left_out_and_the_key_is_only_hashed(self):
        self.link_private_claim_to_h001()
        vault, space_dir = self.vault()
        inv = self.invite(vault, space_dir, ids=("H-001", "H-004"))
        self.assertEqual(inv["hypothesis_ids"], ["H-001"])
        self.assertEqual(inv["private_left_out"], ["H-004"])
        package = reviews.build_review_package(vault, space_dir, inv["id"], "Exoplanet")
        token = package["answer_key"]
        md = (space_dir / "reviews" / "invitations" / f"{inv['id']}.md").read_text(encoding="utf-8")
        self.assertNotIn(token, md)
        self.assertIn(reviews._hash(token), md)
        dump = json.dumps(package)
        self.assertNotIn("C-008", dump)
        self.assertNotIn("lab_speckle2026", dump)
        self.assertNotIn("H-004", dump)
        self.assertNotIn("Unpublished raw speckle", dump)

    def test_only_private_hypotheses_are_refused(self):
        vault, space_dir = self.vault()
        with self.assertRaisesRegex(reviews.ReviewInputError, "private"):
            self.invite(vault, space_dir, ids=("H-004",))

    def test_lab_level_needs_a_recorded_decision(self):
        vault, space_dir = self.vault()
        save_hypothesis_markdown(space_dir, {"id": "H-020", "title": "Lab idea", "statement": "S", "tlp": "TLP:AMBER",
                                             "falsification_criterion": "F"}, vault=vault)
        vault, space_dir = self.vault()
        with self.assertRaisesRegex(reviews.ReviewInputError, "My lab"):
            self.invite(vault, space_dir, ids=("H-020",))
        inv = self.invite(vault, space_dir, ids=("H-020",), lab_level_ok=True)
        self.assertEqual(inv["lab_level_decision"]["recipient"], "Dr. Rivera")
        self.assertEqual(inv["lab_level_decision"]["decided_by"], "Ana")
        self.assertEqual(inv["shared_level"], "TLP:AMBER")

    def test_review_file_cannot_be_broken_out_of(self):
        package = {"hypotheses": [{"title": "</script><script>alert(1)</script>"}], "x": " "}
        html = reviews.render_review_file(package, (UI / "review.html").read_text(encoding="utf-8"))
        data_block = html.split('<script id="review-data" type="application/json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(data_block)["hypotheses"][0]["title"], "</script><script>alert(1)</script>")
        self.assertNotIn("__REVIEW_DATA__", html)
        self.assertIn("default-src 'none'", html)


class AnswerTests(ReviewCase):
    def setUp(self):
        super().setUp()
        vault, space_dir = self.vault()
        self.inv = reviews.create_invitation(vault, space_dir, "Dr. Rivera", ["H-001", "H-002"], ["assess", "comment", "propose"], "Ana")
        self.key = reviews.build_review_package(vault, space_dir, self.inv["id"])["answer_key"]

    def answers(self, **over):
        base = {
            "format": "claimthinking-review-answers", "version": 1, "invitation_id": self.inv["id"],
            "answer_key": self.key, "reviewer": {"name": "Dr. Rivera", "role": "Photometry"},
            "general_comment": "Good work\u0007",
            "assessments": [
                {"hypothesis_id": "H-001", "verdict": "doubtful", "comment": "Check the blue filter."},
                {"hypothesis_id": "H-003", "verdict": "holds"},
                {"hypothesis_id": "H-002", "verdict": "nonsense", "comment": ""},
            ],
            "new_hypotheses": [{"title": "Spots", "statement": "Starspots cause it.", "falsification_criterion": ""}],
        }
        base.update(over)
        return base

    def test_import_checks_everything_and_quarantines(self):
        vault, space_dir = self.vault()
        rsp = reviews.import_answers(vault, space_dir, self.answers(), "Ana")
        self.assertEqual(rsp["id"], "RSP-001")
        kinds = [(i["kind"], i.get("hypothesis_id")) for i in rsp["items"]]
        self.assertEqual(kinds, [("assessment", "H-001"), ("new_hypothesis", None)])  # H-003 not invited, bad verdict dropped
        self.assertTrue(all(i["status"] == "pending" for i in rsp["items"]))
        self.assertTrue(any("H-003" in n for n in rsp["check_notes"]))
        self.assertEqual(rsp["general_comment"], "Good work")  # control character removed
        with self.assertRaisesRegex(reviews.ReviewInputError, "already imported"):
            reviews.import_answers(vault, space_dir, self.answers(), "Ana")

    def test_wrong_key_wrong_format_and_closed_invitation_are_refused(self):
        vault, space_dir = self.vault()
        with self.assertRaisesRegex(reviews.ReviewInputError, "answer key"):
            reviews.import_answers(vault, space_dir, self.answers(answer_key="guess"), "Ana")
        with self.assertRaisesRegex(reviews.ReviewInputError, "not a Claimthinking answer file"):
            reviews.import_answers(vault, space_dir, {"format": "x"}, "Ana")
        reviews.close_invitation(space_dir, self.inv["id"], "Ana")
        with self.assertRaisesRegex(reviews.ReviewInputError, "closed"):
            reviews.import_answers(vault, space_dir, self.answers(), "Ana")
        with self.assertRaisesRegex(reviews.ReviewInputError, "closed"):
            reviews.build_review_package(vault, space_dir, self.inv["id"])

    def test_answers_the_invitation_did_not_ask_for_are_left_out(self):
        vault, space_dir = self.vault()
        inv = reviews.create_invitation(vault, space_dir, "Bo", ["H-001"], ["assess"], "Ana")
        key = reviews.build_review_package(vault, space_dir, inv["id"])["answer_key"]
        rsp = reviews.import_answers(vault, space_dir, self.answers(invitation_id=inv["id"], answer_key=key), "Ana")
        self.assertEqual(len(rsp["items"]), 1)
        self.assertEqual(rsp["items"][0]["verdict"], "doubtful")
        self.assertEqual(rsp["items"][0]["comment"], "")
        self.assertEqual(rsp["general_comment"], "")

    def test_accepting_a_new_hypothesis_needs_a_falsification_condition(self):
        vault, space_dir = self.vault()
        rsp = reviews.import_answers(vault, space_dir, self.answers(), "Ana")
        with self.assertRaisesRegex(reviews.ReviewInputError, "prove it wrong"):
            reviews.decide_item(vault, space_dir, rsp["id"], 2, "accept", "Ana")
        rsp2, saved = reviews.decide_item(vault, space_dir, rsp["id"], 2, "accept", "Ana",
                                          edits={"falsification_criterion": "Depth is the same in all colours."})
        self.assertTrue(saved["id"].startswith("H-"))
        vault, _ = self.vault()
        h = vault.hypotheses[saved["id"]]
        self.assertEqual(h.author, "Dr. Rivera (external reviewer)")
        self.assertEqual(h.tlp, TLPLevel.CLEAR)
        self.assertFalse(h.counter_evidence_checked)
        self.assertEqual(rsp2["items"][1]["status"], "accepted")
        rsp3, _ = reviews.decide_item(vault, space_dir, rsp["id"], 1, "reject", "Ana")
        self.assertEqual(rsp3["items"][0]["status"], "rejected")
        with self.assertRaisesRegex(reviews.ReviewInputError, "already"):
            reviews.decide_item(vault, space_dir, rsp["id"], 1, "accept", "Ana")


class DecisionAndPayloadTests(ReviewCase):
    def test_decision_keeps_a_status_snapshot(self):
        vault, space_dir = self.vault()
        d = reviews.record_decision(vault, space_dir, "Which explanation do we follow?", "Plan follow-up for H-002.", "Ana",
                                    rests_on=["H-002", "H-999"], open_risks="One season only")
        self.assertEqual(d["id"], "D-001")
        self.assertEqual(d["rests_on"], ["H-002"])
        self.assertIn("H-001", d["status_snapshot"])
        with self.assertRaises(reviews.ReviewInputError):
            reviews.record_decision(vault, space_dir, "", "x", "Ana")

    def test_exports_carry_no_reviewer_data(self):
        vault, space_dir = self.vault()
        reviews.create_invitation(vault, space_dir, "Dr. Rivera", ["H-001"], ["assess"], "Ana")
        reviews.record_decision(vault, space_dir, "Q", "D", "Ana")
        live = build_workspace_payload(self.vdir)
        self.assertEqual(len(live["reviews"]["invitations"]), 1)
        self.assertNotIn("answer_key_sha256", live["reviews"]["invitations"][0])
        self.assertTrue(live["reviews"]["invitations"][0]["file_available"])
        export = build_workspace_payload(self.vdir, exclude_tlp_red=True, include_copilot_sessions=False)
        self.assertEqual(export["reviews"]["invitations"], [])
        self.assertEqual(export["reviews"]["decisions"], [])
        self.assertNotIn("Rivera", json.dumps(export))


class ServerTests(ReviewCase):
    def setUp(self):
        super().setUp()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.vdir))
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def post(self, path, body):
        req = Request(self.base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(req) as r:
                return r.status, json.loads(r.read())
        except Exception as exc:  # HTTPError
            return exc.code, json.loads(exc.read())

    def test_invite_download_import_decide(self):
        code, res = self.post("/api/reviews/invite", {"reviewer_name": "Dr. Rivera", "hypothesis_ids": ["H-001"], "allow": ["assess", "comment"], "researcher": "Ana"})
        self.assertEqual(code, 200, res)
        self.assertEqual(len(res["workspace"]["reviews"]["invitations"]), 1)
        with urlopen(self.base + res["file_url"]) as r:
            html = r.read().decode()
            self.assertIn("attachment", r.headers["Content-Disposition"])
        data = json.loads(html.split('<script id="review-data" type="application/json">', 1)[1].split("</script>", 1)[0].replace("<\\/", "</"))
        answers = {"format": "claimthinking-review-answers", "version": 1, "invitation_id": data["invitation_id"],
                   "answer_key": data["answer_key"], "reviewer": {"name": "Dr. Rivera"},
                   "assessments": [{"hypothesis_id": "H-001", "verdict": "holds", "comment": "Fine"}]}
        code, res = self.post("/api/reviews/import", {"answers": answers, "researcher": "Ana"})
        self.assertEqual(code, 200, res)
        code, res = self.post("/api/reviews/decide", {"response_id": res["response"]["id"], "item": 1, "decision": "accept", "researcher": "Ana"})
        self.assertEqual(code, 200, res)
        self.assertEqual(res["workspace"]["reviews"]["responses"][0]["items"][0]["status"], "accepted")
        code, res = self.post("/api/reviews/import", {"answers": {"format": "nope"}})
        self.assertEqual(code, 400)
        code, res = self.post("/api/reviews/decision", {"question": "Q?", "decision": "Go", "rests_on": ["H-001"]})
        self.assertEqual(code, 200, res)


if __name__ == "__main__":
    unittest.main()
