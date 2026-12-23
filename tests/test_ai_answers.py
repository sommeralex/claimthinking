"""An AI answer is complete and checked, asked for once more, or reported as unusable. Nothing in between."""

import io
import json
import unittest
from pathlib import Path
from unittest import mock

from claimthinking import ai_providers
from claimthinking.ai_providers import (
    ModelAnswerUnusable, ModelCallFailed, ModelCallRefused, ModelReply, ask_model_json, read_json_answer,
)
from claimthinking.models import TLPLevel
from claimthinking.spaces import load_space_vault
from claimthinking.thematic import propose_claims_with_local_ollama

DEMO = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"
SECRET = "unpublished breakthrough"


def answers(*texts, calls=None, **reply):
    """A model that gives these answers in turn. An exception is raised instead of answered."""
    queue = list(texts)

    def asker(messages, tlp, model="", **kwargs):
        if calls is not None:
            calls.append({"messages": messages, "tlp": tlp, **kwargs})
        text = queue.pop(0)
        if isinstance(text, Exception):
            raise text
        return ModelReply(text=text, provider="ollama", model=model, endpoint_is_local=True, seconds=1.0, **reply)

    return asker


def needs_x(data):
    return [] if isinstance(data, dict) and isinstance(data.get("x"), int) else ['"x" must be a number.']


def ask(asker):
    return ask_model_json([{"role": "user", "content": SECRET}], TLPLevel.RED, needs_x, max_tokens=100, asker=asker)


class ReadAnswerTests(unittest.TestCase):
    def test_complete_answers_are_read(self):
        for text in ('{"x": 1}', 'Here you go [C-003]: {"x": 1} Good luck!', '```json\n{"x": 1}\n```', '{"x": 1}\n{"x": 1}'):
            self.assertEqual(read_json_answer(text), {"x": 1}, text)
        self.assertEqual(read_json_answer("[]"), [])

    def test_a_fragment_never_passes_for_the_whole(self):
        for text, reason in (
            ('{"proposals": [{"x": 1}, {"x"', "invalid_json"),
            ('[{"x": 1}, {"x"', "invalid_json"),
            ("{'x': 1}", "invalid_json"),
            ('{"x": NaN}', "invalid_json"),
            ('{"x": 1} or rather {"x": 2}', "ambiguous_json"),
            ("I cannot help.", "no_json"),
        ):
            with self.assertRaises(ModelAnswerUnusable, msg=text) as caught:
                read_json_answer(text)
            self.assertEqual(caught.exception.reason, reason, text)


class OneRetryTests(unittest.TestCase):
    def test_a_good_answer_is_asked_for_once(self):
        calls = []
        data, reply = ask(answers('{"x": 1}', calls=calls))
        self.assertEqual((data, len(calls), reply.usage["attempts"]), ({"x": 1}, 1, 1))

    def test_the_second_attempt_gets_the_reason_and_is_logged_without_content(self):
        calls = []
        with self.assertLogs("claimthinking.ai", "WARNING") as logs:
            data, reply = ask(answers('{"x": "private words"}', '{"x": 2}', calls=calls))
        self.assertEqual((data, reply.usage["attempts"], reply.seconds), ({"x": 2}, 2, 2.0))
        self.assertIn('"x" must be a number.', calls[1]["messages"][-1]["content"])
        self.assertEqual(calls[1]["tlp"], TLPLevel.RED)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("llm_json_retry_triggered", logs.output[0])
        self.assertIn("schema_mismatch", logs.output[0])
        for private in (SECRET, "private words"):
            self.assertNotIn(private, logs.output[0])

    def test_there_is_no_third_attempt(self):
        calls = []
        with self.assertLogs("claimthinking.ai", "WARNING") as logs, self.assertRaises(ModelAnswerUnusable) as caught:
            ask(answers("no", "no", '{"x": 1}', calls=calls))
        self.assertEqual(len(calls), 2)
        self.assertEqual(caught.exception.seconds, 2.0)
        self.assertIn("llm_json_failed_after_retry", logs.output[-1])

    def test_a_cut_off_answer_is_never_read_even_if_it_parses(self):
        calls = []
        with self.assertLogs("claimthinking.ai", "WARNING"), self.assertRaises(ModelAnswerUnusable) as caught:
            ask(answers('{"x": 1}', '{"x": 1}', calls=calls, truncated=True))
        self.assertEqual(caught.exception.reason, "truncated")
        self.assertEqual([c["max_tokens"] for c in calls], [100, 200])

    def test_an_unreachable_or_refused_model_is_not_asked_again(self):
        for error in (ModelCallFailed("not running"), ModelCallRefused("private")):
            calls = []
            with self.assertRaises(type(error)):
                ask(answers(error, calls=calls))
            self.assertEqual(len(calls), 1)

    def test_ollama_reports_the_length_limit(self):
        body = json.dumps({"message": {"content": '{"x": 1}'}, "done_reason": "length"}).encode()
        with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://localhost:11434"}):
            with mock.patch.object(ai_providers, "open_ollama_request", return_value=io.BytesIO(body)):
                self.assertTrue(ai_providers.ask_model([], TLPLevel.RED).truncated)


class ClaimProposalTests(unittest.TestCase):
    def setUp(self):
        self.vault, _, _ = load_space_vault(DEMO, "default")
        self.paper = next(p for p in self.vault.papers.values() if p.tlp == TLPLevel.CLEAR and p.pages)

    def test_private_hypotheses_keep_the_request_on_this_computer(self):
        self.assertIn(TLPLevel.RED, [h.tlp for h in self.vault.hypotheses.values()])
        with mock.patch.dict("os.environ", {"OLLAMA_BASE_URL": "https://ai.example.org"}):
            with mock.patch.object(ai_providers, "open_ollama_request") as sent:
                with self.assertRaises(ModelCallRefused):
                    propose_claims_with_local_ollama(self.vault, self.paper.id)
                sent.assert_not_called()

    def test_an_invented_quote_is_returned_as_unverified(self):
        answer = json.dumps({"claims": [{"title": "t", "quote": "zebra quasar marmalade", "statement": "s", "page": 1}]})
        result = propose_claims_with_local_ollama(self.vault, self.paper.id, asker=answers(answer))
        self.assertFalse(result["proposals"][0]["quote_verified"])

    def test_a_claim_without_a_quote_is_unusable(self):
        bad = json.dumps([{"title": "t", "statement": "s"}])
        with self.assertLogs("claimthinking.ai", "WARNING"), self.assertRaises(ModelAnswerUnusable):
            propose_claims_with_local_ollama(self.vault, self.paper.id, asker=answers(bad, bad))


class OneDoorTests(unittest.TestCase):
    """Every new feature asks through ai_providers. Direct calls need a reason to be listed here."""

    DIRECT_CALLS = {
        "ai_providers.py": 1,
        "benchmark.py": 3,  # measures the raw answer, cut-offs included; public test tasks only
        "digests.py": 1,  # prose; the caller checks the privacy level, the page map comes from code
        "server.py": 3,  # hello test, chat answer and chat summary (the chat checks the level itself)
    }

    def test_no_new_direct_calls(self):
        found = {}
        for path in sorted(Path(ai_providers.__file__).parent.glob("*.py")):
            count = sum('/api/chat"' in line for line in path.read_text(encoding="utf-8").splitlines())
            if count:
                found[path.name] = count
        self.assertEqual(found, self.DIRECT_CALLS)


if __name__ == "__main__":
    unittest.main()
