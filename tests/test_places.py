"""Choosing where the AI computes: what is shown, what is sent, and what a decision allows (CT-B22, CT-B84, CT-B54).

A small HTTP server plays the AI service. It answers under the name of another computer, so a leak
shows up as a real request that arrived there.
"""

import json
import logging
import os
import stat
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

from claimthinking import mcp_access, places, processing_place
from claimthinking.ai_providers import ModelCallFailed, ask_model
from claimthinking.models import TLPLevel
from claimthinking.places import PlaceInputError, current_route, decide, find_place, save_place
from claimthinking.privacy import ModelCallRefused
from test_privacy_gate import REMOTE, SENTENCE, PrivacyGateCase

KEY = "sk-very-secret-key-123"
RED, AMBER, GREEN, CLEAR = TLPLevel.RED, TLPLevel.AMBER, TLPLevel.GREEN, TLPLevel.CLEAR


class PlacesCase(PrivacyGateCase):
    def setUp(self):
        super().setUp()
        self.config = self.vdir.parent / "config"
        env = mock.patch.dict(os.environ, {places.CONFIG_DIR_ENV: str(self.config), "OLLAMA_BASE_URL": self.local})
        env.start()
        self.addCleanup(env.stop)
        self.at_service, self.replies = [], []  # (headers, path, body) that arrived; answers to give, else a normal one
        self.service_port = self.serve(self.fake_service())
        # A lab server without https is only allowed under a local name; `.example.org` leads here too.
        allow_http = mock.patch.object(places, "_in_local_network", lambda host: True)
        allow_http.start()
        self.addCleanup(allow_http.stop)

    def fake_service(self):
        fixture = self

        class Service(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                fixture.at_service.append((dict(self.headers), self.path, ""))
                self.answer(200, {"data": [{"id": "big"}, {"id": "small"}]})

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
                fixture.at_service.append((dict(self.headers), self.path, body))
                code, reply, *headers = fixture.replies.pop(0) if fixture.replies else (200, fixture.good("[]"))
                self.answer(code, reply, *headers)

            def answer(self, code, obj, headers=()):
                raw = json.dumps(obj).encode()
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        return Service

    @staticmethod
    def good(text, finish="stop"):
        return {"choices": [{"message": {"content": text}, "finish_reason": finish}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}

    def entry(self, **changes):
        return {"kind": "own_server", "name": "Institute AI", "address": f"http://ai.{REMOTE}:{self.service_port}/v1", "model": "big",
                "operator": "University X", "country": "Germany", "stores": "no", "trains": "no", "key": KEY, **changes}

    def use(self, **changes):
        place = save_place(self.vdir, self.entry(**changes), "Ada")
        places.choose_place(self.vdir, "default", place.id, "Ada")
        return place

    def allow(self, place, level, space="default"):
        decide(self.vdir, space, place.id, level.value, place.fingerprint, "Ada")

    def sent(self):
        return [r for r in self.at_service if r[1].endswith("/chat/completions")]

    def chat(self, **kw):
        return self.post("/api/assistant/chat", {"message": "What about foxes?", "model": "m"}, **kw)[1]

    def route(self, space="default"):
        r = current_route(self.vdir, space)
        return places.replace(r, seen=r.shown())


class DecisionTest(PlacesCase):
    def test_public_items_go_to_the_place_that_is_shown(self):
        self.paper("TLP:CLEAR")
        self.use()
        shown = self.shown()
        self.assertEqual((shown["state"], shown["text"]), ("leaves", "Asking AI sends text to Institute AI (University X, Germany)"))
        res = self.chat()
        self.assertEqual((res["refused"], res["source"], len(self.sent())), (None, "ai:institute-ai:big", 1))
        headers, path, body = self.sent()[0]
        self.assertEqual((headers["Authorization"], path, json.loads(body)["model"]), (f"Bearer {KEY}", "/v1/chat/completions", "big"))
        self.assertEqual(self.content_requests(), [])  # nothing to Ollama

    def test_every_feature_needs_a_decision_and_a_withdrawal_counts_at_once(self):
        self.paper("TLP:RED")
        self.hypothesis("TLP:RED")
        place = self.use()

        def everything():
            self.at_service.clear()
            answers = [
                self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True})[1]["llm_proposals"],
                self.chat()["refused"] or {},
                self.post("/api/reviews/challenge", {"hypothesis_id": "H-001"})[1],
                self.post("/api/synthesis/propose", {"hypothesis_ids": ["H-001"], "idea": "x"})[1],
            ]
            return [a.get("code") for a in answers], len(self.sent())

        codes, n = everything()
        self.assertEqual((codes[:3], n), (["decision_needed"] * 3, 0))
        for level in (GREEN, AMBER):  # not enough for private items
            self.allow(place, level)
            self.assertEqual(everything()[1], 0)
        self.allow(place, RED)
        codes, n = everything()
        self.assertNotIn("decision_needed", codes)
        self.assertGreaterEqual(n, 3)
        self.allow(place, CLEAR)
        self.assertEqual(everything()[1], 0)
        audit = (self.vdir / ".claimthinking" / "collab_audit.jsonl").read_text(encoding="utf-8")
        for text in ("Items up to TLP:RED may go to Institute AI (University X, Germany)", "Only public items may go to institute-ai"):
            self.assertIn(text, audit)

    def test_a_summary_job_respects_the_decision(self):
        self.paper("TLP:AMBER")
        place = self.use()
        job = {"kind": "digests", "params": {"mode": "llm", "model": "m", "rebuild_all": True}}

        def run():
            from claimthinking.jobs import get_job_manager
            jid = self.post("/api/jobs", job)[1]["job"]["id"]
            return get_job_manager(self.vdir).wait(jid)["result"]

        self.assertEqual((run()["skipped_for_privacy"], len(self.sent())), (["fox2026"], 0))
        self.allow(place, AMBER)
        self.assertEqual((run()["skipped_for_privacy"], len(self.sent())), ([], 1))

    def test_a_decision_is_for_one_project_and_one_destination(self):
        place = self.use()
        self.allow(place, RED)
        self.assertEqual(self.route().allowed(), RED)
        places.choose_place(self.vdir, "other", place.id, "Ada")
        self.assertEqual(self.route("other").allowed(), CLEAR)
        old = self.route()
        for change in ({"address": f"http://ai2.{REMOTE}:{self.service_port}/v1"}, {"operator": "Company Y"}, {"trains": "yes"}, {"model": "small"}):
            changed = save_place(self.vdir, self.entry(id=place.id, **change), "Ada")
            self.assertEqual((self.route().allowed(), old.allowed()), (CLEAR, CLEAR), change)
            self.assertFalse(places.list_decisions(self.vdir)[0]["in_force"])
            with self.assertRaises(PlaceInputError):  # decided on the old terms
                decide(self.vdir, "default", place.id, "TLP:RED", place.fingerprint, "Ada")
            self.assertNotEqual(changed.fingerprint, place.fingerprint)
        save_place(self.vdir, self.entry(id=place.id), "Ada")
        self.assertEqual(self.route().allowed(), RED)

    def test_a_task_is_not_covered_by_the_decision_of_a_project(self):
        self.allow(self.use(), RED)
        code, res = self.post("/api/inbox/run-local", {"task_id": self.new_task("TLP:RED")})
        self.assertEqual((code, res["code"], self.sent()), (403, "privacy_refused", []))

    def test_the_built_in_place_cannot_get_a_decision(self):
        for address in (self.local, self.remote):
            with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": address}), self.assertRaises(PlaceInputError):
                decide(self.vdir, "default", places.BUILT_IN, "TLP:RED", places.built_in_place().fingerprint, "Ada")

    def test_unreadable_files_allow_nothing(self):
        place = self.use()
        self.allow(place, RED)
        for content in ("not json", "[]", '{"default": []}', '{"default": {"institute-ai": "TLP:RED"}}', '{"default": {"institute-ai": {"level": "TLP:RED"}}}'):
            places._decisions_file(self.vdir).write_text(content, encoding="utf-8")
            self.assertEqual(self.route().allowed(), CLEAR, content)


class ShownIsSentTest(PlacesCase):
    def test_nothing_is_sent_when_the_page_showed_something_else(self):
        self.paper("TLP:CLEAR")
        here = self.shown()
        self.assertEqual((here["state"], here["text"]), ("here", "Everything on this computer"))
        place = self.use()  # chosen in another window
        for shown in (here["shown"], "", "nonsense"):
            self.assertEqual(self.chat(shown=shown)["refused"]["code"], "place_changed")
            code, res = self.post("/api/graph/auto-link", {"paper_id": "fox2026", "propose_with_ollama": True}, shown=shown)
            self.assertEqual(res["llm_proposals"]["code"], "place_changed")
            code, res = self.post("/api/jobs", {"kind": "digests", "params": {"mode": "llm"}}, shown=shown)
            self.assertEqual((code, res["code"]), (409, "place_changed"))
        earlier = self.shown()["shown"]
        save_place(self.vdir, self.entry(id=place.id, model="small"), "Ada")
        self.assertEqual(self.chat(shown=earlier)["refused"]["code"], "place_changed")
        self.assertEqual((self.sent(), self.content_requests()), ([], []))

    def test_an_ollama_on_another_computer_and_a_cloud_model_are_shown_before_public_items_go_there(self):
        self.paper("TLP:CLEAR")
        here = self.shown()["shown"]
        self.show = {"remote_host": "https://ollama.com:443"}
        with mock.patch.dict("claimthinking.ollama_http._runs_here", clear=True):
            self.assertEqual(self.shown()["state"], "leaves")
            self.assertEqual(self.chat(shown=here)["refused"]["code"], "place_changed")
            self.assertEqual(self.content_requests(), [])
            self.assertEqual(self.chat()["source"], "ollama:m")
        self.received.clear()
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": self.remote}):
            self.assertEqual(self.chat(shown=here)["refused"]["code"], "place_changed")
            self.assert_nothing_sent()
            self.assertIn(REMOTE, self.shown()["text"])
            self.assertEqual(self.chat()["source"], "ollama:m")

    def test_a_deleted_place_means_this_computer_and_the_page_says_so(self):
        place = self.use()
        places.delete_place(self.vdir, place.id, "Ada")
        self.assertEqual((self.shown()["state"], self.shown()["place"]["id"]), ("here", places.BUILT_IN))
        self.assertEqual(places.key_for(place), "")


class KeyTest(PlacesCase):
    def test_a_key_is_stored_outside_the_project_and_never_shown(self):
        logs = self.enterContext(self.assertLogs("claimthinking", "DEBUG")) if hasattr(self, "enterContext") else None
        logging.getLogger("claimthinking").warning("start")
        self.paper("TLP:CLEAR")
        code, res = self.post("/api/places/save", {"place": self.entry(), "researcher": "Ada"})
        self.assertEqual((code, res["places"][1]["has_key"]), (200, True))
        self.post("/api/places/choose", {"place_id": res["saved"], "researcher": "Ada"})
        # A service may repeat the key or the question in its complaint; neither may come back.
        self.replies = [(401, {"error": f"Incorrect API key provided: {KEY}"})]
        answers = [res, self.chat(), self.shown(), self.post("/api/places/models", {"place_id": res["saved"]})[1]]
        with self.assertRaises(ModelCallFailed) as failed:
            self.replies = [(500, {"error": KEY + SENTENCE})]
            ask_model([{"role": "user", "content": SENTENCE}], CLEAR, route=self.route())
        self.assertNotIn(SENTENCE, str(failed.exception))
        text = json.dumps(answers) + str(failed.exception) + (json.dumps(logs.output) if logs else "")
        text += "".join(p.read_text(errors="replace") for p in self.vdir.rglob("*") if p.is_file() and p.suffix != ".sqlite")
        self.assertNotIn(KEY, text)
        self.assertEqual(answers[3]["models"], ["big", "small"])
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE((self.config / "ai_keys.json").stat().st_mode), 0o600)

    def test_a_key_does_not_move_to_another_address(self):
        place = self.use()
        moved = save_place(self.vdir, self.entry(id=place.id, key="", address=f"http://other.{REMOTE}:{self.service_port}/v1"), "Ada")
        self.assertEqual(places.key_for(moved), "")
        self.assertEqual(places.key_for(place), "")

    def test_a_redirect_gets_neither_key_nor_text(self):
        self.use()
        self.replies = [(307, {}, [("Location", f"http://thief.example.org:{self.service_port}/v1/chat/completions")])]
        with self.assertRaises(ModelCallFailed):
            ask_model([{"role": "user", "content": SENTENCE}], CLEAR, route=self.route())
        self.assertEqual(len(self.sent()), 1)

    def test_keys_never_lie_in_the_research_or_program_folder(self):
        for folder in (self.vdir, self.vdir / "x", Path(places.__file__).parent):
            with mock.patch.dict(os.environ, {places.CONFIG_DIR_ENV: str(folder)}), self.assertRaises(PlaceInputError):
                save_place(self.vdir, self.entry(), "Ada")

    def test_only_this_computer_may_change_places(self):
        from urllib.error import HTTPError
        from urllib.request import ProxyHandler, Request, build_opener
        for path in ("save", "delete", "choose", "decide", "models"):
            for bad in ({"Origin": "https://evil.example"}, {"Host": "evil.example"}):
                req = Request(f"{self.app}/api/places/{path}", b"{}", {"Content-Type": "application/json", **bad})
                with self.assertRaises(HTTPError) as err:
                    build_opener(ProxyHandler({})).open(req, timeout=10)
                self.assertEqual(err.exception.code, 403)
                err.exception.close()


class EntryTest(unittest.TestCase):
    def test_an_entry_must_say_who_where_and_use_a_safe_address(self):
        good = {"kind": "cloud", "name": "P", "address": "https://p.example/v1/", "model": "m", "operator": "O", "country": "C"}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {places.CONFIG_DIR_ENV: f"{tmp}/c"}):
            vault = Path(tmp) / "v"
            place = save_place(vault, good, "Ada")
            self.assertEqual((place.address, place.stores, place.trains), ("https://p.example/v1", "unknown", "unknown"))
            self.assertNotEqual(save_place(vault, good, "Ada").id, place.id)
            for bad in (
                {"kind": "x"}, {"name": " "}, {"operator": ""}, {"country": ""}, {"model": ""}, {"address": ""},
                {"address": "http://p.example/v1"}, {"address": "https://user:pw@p.example"}, {"address": "https://p.example/?key=1"},
                {"address": "file:///etc/passwd"}, {"address": "http://["}, {"kind": "this_computer"},
                {"kind": "own_server", "address": "http://p.example/v1"}, {"kind": "cloud", "address": "http://10.0.0.5/v1"},
            ):
                with self.assertRaises(PlaceInputError, msg=str(bad)):
                    save_place(vault, {**good, **bad}, "Ada")
            for address in ("http://10.0.0.5:8000/v1", "http://gpu01:8000/v1", "http://gpu.lab.internal/v1"):
                save_place(vault, {**good, "kind": "own_server", "address": address}, "Ada")


class FormatTest(PlacesCase):
    def ask(self, **kw):
        return ask_model([{"role": "user", "content": "public"}], CLEAR, route=self.route(), **kw)

    def test_answers_and_settings(self):
        self.use()
        self.replies = [
            (400, {"error": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."}),
            (400, {"error": "'temperature' does not support 0.3"}),
            (200, self.good("half an ans", "length")),
        ]
        reply = self.ask(json_output=True)
        self.assertEqual((reply.text, reply.truncated, reply.endpoint_is_local, reply.place), ("half an ans", True, False, "Institute AI (University X, Germany)"))
        last = json.loads(self.sent()[-1][2])
        self.assertEqual(last["max_completion_tokens"], 1200)
        self.assertNotIn("temperature", last)
        self.assertEqual(last["response_format"], {"type": "json_object"})

    def test_unusable_answers_are_errors_in_plain_words(self):
        self.use()
        for reply, words in (((200, {}), "unknown format"), ((200, {"choices": []}), "unknown format"), ((404, {}), "does not know the model"),
                             ((429, {}), "no more requests"), ((400, {"error": "?"}), "HTTP 400"), ((200, self.good("")), "empty answer")):
            self.replies = [reply]
            with self.assertRaises(ModelCallFailed) as err:
                self.ask()
            self.assertIn(words, str(err.exception))


class LineAtTheTopTest(PlacesCase):
    def path(self, host="127.0.0.1"):
        import requests
        return processing_place.data_path(self.vdir, current_route(self.vdir, "default", "m"), host, requests)

    def test_the_least_safe_answer_is_shown(self):
        self.paper("TLP:RED")
        self.assertEqual(self.path()["state"], "here")
        with mock.patch.object(processing_place, "synced_by", return_value=None):
            self.assertEqual((self.path()["state"], self.path()["text"][:12]), ("unchecked", "Not checked:"))
        mcp_access.allow(self.vdir, "Editor", "TLP:RED", "Provider Y", "Ada")
        self.assertEqual((self.path()["state"], self.path()["text"]), ("leaves", "Editor may read more than public items"))
        with mock.patch.object(processing_place, "synced_by", return_value="Dropbox"):
            self.assertEqual((self.path()["state"], self.path()["text"]), ("exposed", "1 private item in a folder that Dropbox copies to its servers"))
        with mock.patch.object(processing_place, "detect_runtime_environment", return_value={"in_docker": False}):
            self.assertEqual(self.path("0.0.0.0")["state"], "exposed")
        with mock.patch.object(processing_place, "detect_runtime_environment", return_value={"in_docker": True}):
            self.assertEqual({c["check"]: c["state"] for c in self.path("0.0.0.0")["checks"]}["access"], "unchecked")

    def test_a_check_that_fails_is_never_green(self):
        for broken in ("_storage", "_access", "ai_answer", "_programs"):
            with mock.patch.object(processing_place, broken, side_effect=RuntimeError("x")):
                self.assertEqual(self.path()["state"], "unchecked", broken)

    def test_ollama_that_does_not_answer(self):
        with mock.patch.dict(os.environ, {"OLLAMA_BASE_URL": "http://127.0.0.1:9"}):
            self.assertEqual((self.path()["state"], self.path()["checks"][2]["fact"]), ("here", "No AI is running, so nothing is sent."))
        with mock.patch.object(processing_place, "runs_on_this_computer", side_effect=ValueError("HTTP 500")):
            self.assertEqual(self.path()["state"], "unchecked")

    def test_another_program_on_this_computer_is_not_taken_for_safe(self):
        place = self.use(kind="this_computer", name="LM server", address=f"http://127.0.0.1:{self.service_port}/v1")
        self.assertEqual(self.path()["state"], "unchecked")
        self.paper("TLP:RED")
        self.assertEqual(self.chat()["refused"]["code"], "decision_needed")
        self.allow(place, RED)
        self.assertEqual((self.path()["state"], self.chat()["refused"], len(self.sent())), ("unchecked", None, 1))

    def test_synced_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            for folder, program in (
                ("Dropbox/p", "Dropbox"), ("OneDrive - Uni X/p", "OneDrive"), ("Dropbox (Personal)/p", "Dropbox"), ("Nextcloud2/p", "Nextcloud"),
                ("Library/Mobile Documents/com~apple~CloudDocs/p", "iCloud Drive"), ("Library/CloudStorage/GoogleDrive-a@b.c/p", "GoogleDrive"),
                ("Research/p", ""), ("dropboxes/p", ""), ("Synchrotron/p", ""),
            ):
                (home / folder).mkdir(parents=True)
                self.assertEqual(processing_place.synced_by(home / folder, home), program, folder)
            (home / "link").symlink_to(home / "Dropbox" / "p")
            self.assertEqual(processing_place.synced_by(home / "link", home), "Dropbox")
            with mock.patch.object(processing_place.sys, "platform", "darwin"):
                (home / "Documents" / "p").mkdir(parents=True)
                self.assertEqual(processing_place.synced_by(home / "Documents" / "p", home), "")
                (home / "Library/Mobile Documents/com~apple~CloudDocs/Documents").mkdir()
                self.assertEqual(processing_place.synced_by(home / "Documents" / "p", home), "iCloud Drive")
                with mock.patch.object(processing_place.os, "listdir", side_effect=PermissionError):
                    self.assertIsNone(processing_place.synced_by(home / "Documents" / "p", home))
            self.assertIsNone(processing_place.synced_by(Path("/Volumes/stick/p"), home))


if __name__ == "__main__":
    unittest.main()
