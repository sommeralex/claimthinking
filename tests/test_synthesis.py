"""Combining hypotheses and verified findings into proposals for new hypotheses (CT-050)."""

import io
import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking import ai_providers, synthesis
from claimthinking.ai_providers import ModelCallRefused, ModelReply, check_privacy, strictest_tlp
from claimthinking.inbox import create_inbox_task
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler
from claimthinking.spaces import load_space_vault
from claimthinking.utils import parse_frontmatter

from demo_vault import demo_ignore

DEMO = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"

GOOD_ANSWER = json.dumps({
    "proposals": [
        {
            "title": "Flares and eclipses share one cause",
            "statement": "The dips of S-42 come from a flaring background binary.",
            "combines": ["H-001", "C-001", "H-999"],
            "bridging_assumption": "A background binary can also flare.",
            "falsification_criterion": "Speckle imaging finds no companion within 2 arcsec.",
            "missing_evidence": "No flare timing for the companion.",
            "cited_claims": ["C-001", "C-007", "C-404"],
        },
        {"title": "No statement here"},
    ]
})


def fake_asker(text, seen=None):
    def asker(messages, tlp, model="", **kwargs):
        if seen is not None:
            seen.append({"messages": messages, "tlp": tlp})
        return ModelReply(text=text, provider="ollama", model=model or "test-model", endpoint_is_local=True, seconds=0.1)

    return asker


class VaultCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vdir = Path(self.tmp.name) / "vault"
        shutil.copytree(DEMO, self.vdir, ignore=demo_ignore)

    def tearDown(self):
        self.tmp.cleanup()

    def vault(self):
        return load_space_vault(self.vdir, "default")


class PrivacyTest(unittest.TestCase):
    def test_strictest_level_wins(self):
        self.assertEqual(strictest_tlp(["TLP:CLEAR", "TLP:RED"]), TLPLevel.RED)
        self.assertEqual(strictest_tlp([TLPLevel.GREEN, TLPLevel.CLEAR]), TLPLevel.GREEN)
        self.assertEqual(strictest_tlp([]), TLPLevel.CLEAR)
        self.assertEqual(strictest_tlp(["secret"]), TLPLevel.RED)

    def test_private_items_never_leave_this_computer(self):
        check_privacy(TLPLevel.RED, "http://localhost:11434")
        for remote in ("http://gpu.lab.example:11434", "https://api.example.com"):
            with self.assertRaises(ModelCallRefused):
                check_privacy(TLPLevel.RED, remote)
        with self.assertRaises(ModelCallRefused):
            check_privacy(TLPLevel.GREEN, "https://api.example.com")
        check_privacy(TLPLevel.CLEAR, "https://api.example.com")

    def test_refused_call_sends_nothing(self):
        with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://gpu.lab.example:11434"}), \
                mock.patch("urllib.request.urlopen") as urlopen_mock:
            with self.assertRaises(ModelCallRefused):
                ai_providers.ask_model([{"role": "user", "content": "x"}], tlp=TLPLevel.RED)
        urlopen_mock.assert_not_called()


class ParseTest(unittest.TestCase):
    def test_tolerates_fences_and_prose(self):
        text = "Here you go:\n```json\n" + GOOD_ANSWER + "\n```\nHope this helps."
        for answer in (text, "Sure! " + GOOD_ANSWER + " Done."):
            self.assertEqual(len(synthesis.parse_candidates(ai_providers.read_json_answer(answer))), 2)

    def test_garbage_gives_no_candidates(self):
        for data in ({}, [1, 2], None, {"proposals": "none"}):
            self.assertEqual(synthesis.parse_candidates(data), [], data)


class ProposeTest(VaultCase):
    def test_needs_two_items(self):
        vault, _, space_dir = self.vault()
        with self.assertRaises(synthesis.SynthesisInputError):
            synthesis.propose(vault, space_dir, ["H-001"], [], asker=fake_asker(GOOD_ANSWER))

    def test_unverified_finding_cannot_be_combined(self):
        vault, _, space_dir = self.vault()
        with self.assertRaisesRegex(synthesis.SynthesisInputError, "C-007"):
            synthesis.propose(vault, space_dir, ["H-001"], ["C-007"], asker=fake_asker(GOOD_ANSWER))

    def test_checks_every_proposal_and_stores_it(self):
        vault, _, space_dir = self.vault()
        seen = []
        result = synthesis.propose(
            vault, space_dir, ["H-001", "H-002"], ["C-001"], researcher_idea="Could flares explain it?",
            asker=fake_asker(GOOD_ANSWER, seen),
        )
        self.assertIn("Could flares explain it?", seen[0]["messages"][1]["content"])
        self.assertIn(vault.claims["C-001"].quote, seen[0]["messages"][1]["content"])
        self.assertEqual(len(result["proposals"]), 1)  # the one without a statement is dropped
        p = result["proposals"][0]
        self.assertEqual(p["combines"], ["H-001", "C-001"])  # H-999 was not given: removed
        self.assertEqual(p["cited_claims"], ["C-001"])  # C-007 unverified, C-404 unknown: removed
        notes = " ".join(p["check_notes"])
        self.assertIn("H-999", notes)
        self.assertIn("C-007", notes)
        self.assertEqual(p["status"], "pending")
        stored = synthesis.load_proposals(space_dir, status="pending")
        self.assertIn(p["id"], [s["id"] for s in stored])
        self.assertNotEqual(p["id"], "P-001")  # the demo's hand-written example keeps its number

    def test_private_input_makes_a_private_proposal(self):
        vault, _, space_dir = self.vault()
        seen = []
        result = synthesis.propose(vault, space_dir, ["H-001", "H-004"], [], asker=fake_asker(GOOD_ANSWER, seen))
        self.assertEqual(seen[0]["tlp"], TLPLevel.RED)
        self.assertEqual(result["proposals"][0]["tlp"], "TLP:RED")
        shareable = synthesis.load_proposals(space_dir, exclude_tlp_red=True)
        self.assertNotIn(result["proposals"][0]["id"], [s["id"] for s in shareable])

    def test_missing_test_and_duplicates_are_marked(self):
        vault, _, space_dir = self.vault()
        h = vault.hypotheses["H-001"]
        answer = json.dumps({"proposals": [{"title": "t", "statement": h.statement, "combines": ["H-001", "H-002"]}]})
        p = synthesis.propose(vault, space_dir, ["H-001", "H-002"], [], asker=fake_asker(answer))["proposals"][0]
        notes = " ".join(p["check_notes"])
        self.assertIn("No test given", notes)
        self.assertIn("H-001", notes)

    def test_unusable_answer_stores_nothing(self):
        vault, _, space_dir = self.vault()
        before = len(synthesis.load_proposals(space_dir))
        result = synthesis.propose(vault, space_dir, ["H-001", "H-002"], [], asker=fake_asker("I cannot help."))
        self.assertTrue(result["unusable_answer"])
        self.assertEqual(len(synthesis.load_proposals(space_dir)), before)


class DemoExampleTest(VaultCase):
    def test_the_demo_example_is_labelled_as_written_by_hand(self):
        _, _, space_dir = self.vault()
        example = next(p for p in synthesis.load_proposals(space_dir) if p["id"] == "P-001")
        self.assertEqual(example["provider"], "none")
        self.assertIn("written by hand", example["model"])
        text = (space_dir / "proposals" / "P-001.md").read_text(encoding="utf-8")
        self.assertIn("not produced by an AI", text)


class DecideTest(VaultCase):
    def _proposal(self, answer=GOOD_ANSWER):
        vault, _, space_dir = self.vault()
        return synthesis.propose(vault, space_dir, ["H-001", "H-002"], ["C-001"], asker=fake_asker(answer))["proposals"][0]

    def test_accept_creates_an_untested_hypothesis_credited_to_the_ai(self):
        pid = self._proposal()["id"]
        vault, _, space_dir = self.vault()
        proposal, saved = synthesis.decide(vault, space_dir, pid, "accept", researcher="Dr. Vega")
        meta = saved["meta"]
        self.assertEqual(meta["status"], "untested")
        self.assertEqual(meta["author"], "AI (test-model)")
        self.assertEqual(meta["last_edited_by"], "Dr. Vega")
        self.assertEqual(meta["derived_from"], ["H-001"])
        self.assertEqual(meta["toulmin"]["grounds"], ["C-001"])
        self.assertEqual(meta["toulmin"]["warrant"], "A background binary can also flare.")
        self.assertTrue(meta["source_refs"])
        self.assertIn(pid, meta["change_note"])
        self.assertEqual(proposal["status"], "accepted")
        self.assertEqual(proposal["hypothesis_id"], saved["id"])
        on_disk, _ = parse_frontmatter((space_dir / "proposals" / f"{pid}.md").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["decided_by"], "Dr. Vega")
        reloaded, _, _ = self.vault()
        self.assertIn(saved["id"], reloaded.hypotheses)
        with self.assertRaisesRegex(ValueError, "already accepted"):
            synthesis.decide(reloaded, space_dir, pid, "accept", researcher="Dr. Vega")

    def test_accept_needs_a_falsification_condition(self):
        answer = json.dumps({"proposals": [{"title": "t", "statement": "A new idea about S-42 dips.", "combines": ["H-001", "H-002"]}]})
        pid = self._proposal(answer)["id"]
        vault, _, space_dir = self.vault()
        with self.assertRaisesRegex(ValueError, "prove it wrong"):
            synthesis.decide(vault, space_dir, pid, "accept", researcher="r")
        _, saved = synthesis.decide(
            vault, space_dir, pid, "accept", researcher="r", edits={"falsification_criterion": "No dips in 2027."}
        )
        self.assertEqual(saved["meta"]["falsification_criterion"], "No dips in 2027.")
        self.assertIn("after editing", saved["meta"]["change_note"])

    def test_reject_keeps_the_record(self):
        pid = self._proposal()["id"]
        vault, _, space_dir = self.vault()
        proposal, saved = synthesis.decide(vault, space_dir, pid, "reject", researcher="r")
        self.assertIsNone(saved)
        self.assertEqual(proposal["status"], "rejected")
        self.assertTrue((space_dir / "proposals" / f"{pid}.md").exists())
        self.assertNotIn(pid, [s["id"] for s in synthesis.load_proposals(space_dir, status="pending")])

    def test_bad_ids_are_refused(self):
        vault, _, space_dir = self.vault()
        for bad in ("../hypotheses/H-001", "P-1", ""):
            with self.assertRaises(KeyError):
                synthesis.decide(vault, space_dir, bad, "reject", researcher="r")


class EndpointTest(VaultCase):
    def _post(self, port, path, body):
        req = Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), method="POST",
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_propose_and_decide_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.vdir))
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            reply = ModelReply(text=GOOD_ANSWER, provider="ollama", model="m", endpoint_is_local=True, seconds=0.1)
            with mock.patch.object(ai_providers, "ask_model", return_value=reply):
                code, res = self._post(port, "/api/synthesis/propose", {"hypothesis_ids": ["H-001", "H-002"], "claim_ids": ["C-001"]})
            self.assertEqual(code, 200, res)
            self.assertIn(res["proposals"][0]["id"], [p["id"] for p in res["workspace"]["hypothesis_proposals"]])
            pid = res["proposals"][0]["id"]

            code, res = self._post(port, "/api/synthesis/propose", {"hypothesis_ids": ["H-001"]})
            self.assertEqual((code, res["code"]), (400, "bad_selection"))

            with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://gpu.lab.example:11434"}):
                code, res = self._post(port, "/api/synthesis/propose", {"hypothesis_ids": ["H-001", "H-004"]})
            self.assertEqual((code, res["code"]), (403, "privacy_refused"))

            code, res = self._post(port, "/api/synthesis/decide", {"id": pid, "decision": "accept", "researcher": "r"})
            self.assertEqual(code, 200, res)
            self.assertNotIn(pid, [p["id"] for p in res["workspace"]["hypothesis_proposals"]])
            self.assertTrue(any(h["id"] == res["saved"]["id"] for h in res["workspace"]["hypotheses"]))

            code, res = self._post(port, "/api/synthesis/decide", {"id": "P-999", "decision": "reject"})
            self.assertEqual(code, 404)
        finally:
            server.shutdown()
            server.server_close()

    def test_inbox_task_keeps_private_text_here_and_names_a_cut_off_answer(self):
        task = create_inbox_task(self.vdir, "t", "review", "private words", execution_mode="local_ollama", tlp="TLP:RED")
        body = json.dumps({"message": {"content": "Half an ans"}, "done_reason": "length"}).encode()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.vdir))
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(ai_providers, "open_ollama_request_and_place", return_value=(io.BytesIO(body), True)) as sent:
                with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://gpu.lab.example:11434"}):
                    code, res = self._post(port, "/api/inbox/run-local", {"task_id": task["id"]})
                self.assertEqual((code, res["code"]), (403, "privacy_refused"))
                sent.assert_not_called()
                with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://localhost:11434"}):
                    code, res = self._post(port, "/api/inbox/run-local", {"task_id": task["id"]})
            self.assertEqual(code, 200, res)
            self.assertIn("cut off at the length limit", json.dumps(res["task"]))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
