"""Search by meaning with a local model, and an honest "nothing found" (CT-B60)."""

import json
import os
import re
import tempfile
import threading
import unittest
import zlib
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import demo_vault  # noqa: F401 - no real model in tests
from claimthinking import meaning
from claimthinking.graph import load_vault
from claimthinking.meaning import MEANING_MODEL, PASSAGE_CHARS, MeaningModel, MeaningUnavailable, find_meaning_model, split_passages
from claimthinking.models import PageText, PaperDocument, TLPLevel
from claimthinking.search import SearchIndex, search_terms
from claimthinking.thematic import build_thematic_links

DEMO_VAULT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault"
CONCEPTS = [("photocenter", "centroid", "lichtschwerpunkt"), ("rent", "miete"), ("calibration", "kalibriert"), ("price", "preis")]


@dataclass(frozen=True)
class FakeModel(MeaningModel):
    """Knows a few concepts in two languages; every other text is unlike anything."""

    fail_after: int = 10**6

    def embed_many(self, texts):
        calls.append(list(texts))
        if len(calls) > self.fail_after:
            raise MeaningUnavailable("The local AI stopped answering.")
        out = []
        for text in texts:
            vec = [1.0 if set(words) & set(re.findall(r"\w+", text.lower())) else 0.0 for words in CONCEPTS]
            norm = sum(vec) ** 0.5
            other = [0.0] * 997
            if not norm:
                other[zlib.crc32(text.encode()) % 997] = 1.0
            out.append([v / (norm or 1.0) for v in vec] + other)
        return out


calls = []


def paper(pid, *pages, tlp=TLPLevel.RED):
    return PaperDocument(id=pid, title=f"Paper {pid}", authors=["A"], year=2026, tlp=tlp,
                         pages=[PageText(page=i, text=t) for i, t in enumerate(pages, 1)])


class SearchByMeaningTest(unittest.TestCase):
    def setUp(self):
        calls.clear()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "index.sqlite"
        self.model = FakeModel("http://localhost:11434", "fake:latest", "a" * 64)
        self.papers = [
            paper("star", "The instrument was mounted in May. " * 20 + "The measured photocenter moved by two pixels.", "Weather notes."),
            paper("other", "Unrelated remarks about the building."),
        ]

    def index(self, model=None, note=""):
        return SearchIndex(self.path, meaning=model, meaning_note=note)

    def test_a_question_without_shared_words_finds_the_page_and_quotes_the_place(self):
        idx = self.index(self.model)
        idx.sync(self.papers, [])
        res = idx.search("Wandert der Lichtschwerpunkt?")
        self.assertEqual([(h.doc_id, h.page) for h in res.evidenced_hits], [("star", 1)])
        self.assertIn("photocenter moved by two pixels", res.evidenced_hits[0].quote)
        self.assertIn(res.evidenced_hits[0].quote, self.papers[0].pages[0].text)  # word for word
        self.assertEqual(res.method, {"by_meaning": True, "model": "fake", "ready": 3, "total": 3, "note": ""})

        words = self.index(note="The local AI (Ollama) is not running.")
        res = words.search("Wandert der Lichtschwerpunkt?")
        self.assertFalse(res.found)
        self.assertEqual((res.method["by_meaning"], res.method["note"]), (False, "The local AI (Ollama) is not running."))

    def test_unrelated_questions_find_nothing_with_and_without_the_model(self):
        vault = load_vault(DEMO_VAULT)
        for model in (None, self.model):
            idx = self.index(model)
            idx.sync(list(vault.papers.values()), list(vault.claims.values()))
            for question in ("Wie hoch ist die Miete in Hamburg?", "What is the capital of France?", "How do I train a dog to sit?"):
                res = idx.search(question)
                self.assertFalse(res.found, f"{question}: {[(h.doc_id, h.page) for h in res.evidenced_hits]}")

    def test_small_words_and_accents(self):
        self.assertEqual([t.word for t in search_terms("Wie hoch ist die Kündigungsfrist?")], ["hoch", "kundigungsfrist"])
        self.assertEqual(search_terms("What is it about?"), [])
        idx = self.index()
        idx.sync([paper("de", "Die Kündigungsfristen betragen drei Monate."), paper("s", "We started at dawn.")], [])
        self.assertEqual([h.doc_id for h in idx.search("Kündigungsfrist").evidenced_hits], ["de"])
        self.assertFalse(idx.search("star").found)  # not "started"

    def test_vectors_survive_a_time_without_the_model_and_are_rebuilt_for_another_one(self):
        self.index(self.model).sync(self.papers, [])
        self.assertEqual(self.index().sync(self.papers, [])["unchanged"], 2)
        calls.clear()
        self.index(self.model).sync(self.papers, [])
        self.assertEqual(calls, [])  # nothing to compute again
        newer = FakeModel("http://localhost:11434", "fake:latest", "b" * 64)
        idx = self.index(newer)
        idx.sync(self.papers, [])
        self.assertTrue(calls)
        self.assertEqual(idx.method()["ready"], 3)
        self.assertFalse(self.index(self.model).method()["by_meaning"])  # old vectors are gone, not mixed

    def test_a_waiting_researcher_gets_words_first_and_the_rest_later(self):
        many = [paper(f"p{i}", f"The photocenter moved in run {i}.") for i in range(30)]
        idx = self.index(self.model)
        idx.sync(many, [], meaning_seconds=0.0)
        method = idx.method()
        self.assertLess(method["ready"], method["total"])
        self.assertTrue(idx.search("photocenter").found)
        idx.sync(many, [])
        self.assertEqual(idx.method()["ready"], 30)

    def test_a_model_that_stops_half_way_is_named_and_words_still_work(self):
        idx = self.index(FakeModel("http://localhost:11434", "fake:latest", "a" * 64, fail_after=0))
        idx.sync(self.papers, [])
        res = idx.search("photocenter")
        self.assertTrue(res.found)
        self.assertEqual((res.method["by_meaning"], res.method["note"]), (False, "The local AI stopped answering."))

    def test_related_documents_can_use_the_model_for_long_texts(self):
        """The former adapter failed for every text longer than the model reads."""
        with tempfile.TemporaryDirectory() as tmp:
            from claimthinking.example_project import copy_example_project
            vault = load_vault(copy_example_project(Path(tmp) / "vault"))
            with mock.patch("claimthinking.thematic.find_meaning_model", return_value=(self.model, "")):
                res = build_thematic_links(vault, use_ollama_embeddings=True)
        self.assertEqual(res["embedding_model"], self.model.model_name)
        self.assertTrue(all(len(t) <= PASSAGE_CHARS for batch in calls for t in batch))


class PassageTest(unittest.TestCase):
    def test_passages_are_word_for_word_complete_and_never_tiny(self):
        text = " ".join(f"Sentence number {i} says something about the star." for i in range(23)) + " Short end. " + "x" * 900
        parts = split_passages(text)
        self.assertTrue(all(p in text and len(p) <= PASSAGE_CHARS for p in parts))
        self.assertEqual({w for p in parts for w in p.split()} - {p for p in " ".join(parts).split() if set(p) == {"x"}},
                         {w for w in text.split() if set(w) != {"x"}})
        self.assertEqual(sum(p.count("x") for p in parts if set(p) == {"x"}) >= 900 - PASSAGE_CHARS, True)
        two = split_passages("A long first sentence about the star. " * 11 + "Tail.")
        self.assertGreater(len(two[-1]), PASSAGE_CHARS // 2)
        self.assertEqual(split_passages("Short."), ["Short."])
        self.assertEqual(split_passages("  \n "), [])


class FindModelTest(unittest.TestCase):
    """Against a small server that answers like Ollama."""

    def setUp(self):
        test = self
        self.models, self.requests, self.broken = [{"name": f"{MEANING_MODEL}:latest", "digest": "c" * 64}], [], False

        class Handler(BaseHTTPRequestHandler):
            def answer(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.answer(200, {"models": test.models})

            def do_POST(self):
                got = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/show":  # asked before texts are sent: does the model run here?
                    return self.answer(200, {})
                test.requests.append((self.path, len(got["input"])))
                self.answer(500 if test.broken else 200, {"embeddings": [[3.0, 4.0]] * len(got["input"])})

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"

    def find(self, url=None, switch=""):
        meaning._cache = (0.0, (), (None, ""))
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": url or self.url, meaning.SWITCH_ENV: switch}):
            return find_meaning_model()

    def test_the_installed_model_is_found_and_gives_unit_vectors(self):
        model, note = self.find()
        self.assertEqual((model.model_name, model.label, note), (f"ollama:{MEANING_MODEL}:latest@{'c' * 12}", MEANING_MODEL, ""))
        vectors = model.embed_many(["text"] * 40)
        self.assertEqual((len(vectors), vectors[0]), (40, [0.6, 0.8]))
        self.assertEqual(self.requests, [("/api/embed", 32), ("/api/embed", 8)])
        self.broken = True
        with self.assertRaises(MeaningUnavailable):
            model.embed_many(["text"])

    def test_every_missing_model_has_a_reason_and_nothing_is_sent(self):
        self.assertIn("switched off", self.find(switch="off")[1])
        self.assertIn("not running", self.find("http://127.0.0.1:9")[1])
        with mock.patch.object(meaning, "open_ollama_request", side_effect=AssertionError("asked another computer")):
            model, note = self.find("http://lab-server.example:11434")
        self.assertEqual((model, "another computer" in note), (None, True))
        self.models = [{"name": "qwen4:35b-a3b", "digest": "d" * 64}]
        self.assertIn(f"ollama pull {MEANING_MODEL}", self.find()[1])
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
