"""A program connected over MCP reads public items only, until the researcher allows more (CT-B101)."""

import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from claimthinking import mcp_access
from claimthinking.cli import main as cli_main
from claimthinking.collab import record_agent_event
from claimthinking.corpus import index_path, open_index
from claimthinking.graph import load_vault
from claimthinking.inbox import create_inbox_task, list_inbox_tasks
from claimthinking.mcp_server import PROMPT_DEFINITIONS, TOOL_DEFINITIONS, ClaimthinkingMCPServer
from claimthinking.models import TLPLevel
from claimthinking.server import make_handler
from claimthinking.stores import JsonFileNoSQLStore
from claimthinking.thematic import build_thematic_links

LEVELS = {"open": "TLP:CLEAR", "collab": "TLP:GREEN", "lab": "TLP:AMBER", "secret": "TLP:RED"}


def write_project(root: Path) -> None:
    """One document, quote, hypothesis, concept and task per level. Private words say their level."""
    for folder in ("papers", "claims", "hypotheses", "concepts", "radar"):
        (root / folder).mkdir(parents=True)
    for n, (name, tlp) in enumerate(LEVELS.items(), 1):
        mark = f"{name}marker"
        quote = f"The {mark} foxes sleep by day in winter."
        (root / "papers" / f"{name}2026.md").write_text(
            f'---\nid: {name}2026\ntype: paper\ntitle: "Foxes {mark}"\nyear: 2026\ntlp: "{tlp}"\n---\n\n## Page 1\n\n{quote}\n')
        (root / "claims" / f"C-00{n}.md").write_text(
            f'---\nid: C-00{n}\ntype: claim\ntitle: "{mark}"\nsource: {name}2026\npage: 1\nquote: "{quote}"\nstatus: approved\n'
            f'tlp: "{tlp}"\n---\n\nsupports:: [[H-001]]\n\n{mark}\n')
        (root / "hypotheses" / f"H-00{n}.md").write_text(
            f'---\nid: H-00{n}\ntype: hypothesis\ntitle: "{mark}"\nstatement: "{mark}"\nstatus: open\ntlp: "{tlp}"\n'
            'depends_on: ["H-004"]\ntoulmin:\n  claim: "x"\n  grounds: ["C-001", "C-004"]\n---\n')
        (root / "concepts" / f"K-00{n}.md").write_text(f'---\nid: K-00{n}\ntitle: "{mark}"\ntlp: "{tlp}"\n---\n\n{mark}\n')
    # Marked public by mistake, but quoted from the private document.
    (root / "claims" / "C-009.md").write_text(
        '---\nid: C-009\ntype: claim\ntitle: "secretmarker"\nsource: secret2026\npage: 1\nquote: "secretmarker"\nstatus: approved\ntlp: "TLP:CLEAR"\n---\n\nsupports:: [[H-001]]\n')
    (root / "radar" / "potential_radar.json").write_text(json.dumps([{"id": "R-1", "problem": "secretmarker topic", "keywords": ["foxes"]}]))


class McpAccessCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "vault"
        write_project(self.root)
        record_agent_event(self.root, "colleaguemarker", "x", "x")
        self.tasks = {}
        for name, tlp in LEVELS.items():
            store = JsonFileNoSQLStore(self.root / ".claimthinking" / "nosql")
            task = create_inbox_task(self.root, f"{name}marker", "x", f"{name}marker", tlp=tlp)
            store.put("mcp_task_inbox", f"TASK-{name}", {**task, "id": f"TASK-{name}"})
            store.replace_collection("mcp_task_inbox", {t["id"]: t for t in store.list_all("mcp_task_inbox") if t["id"].startswith("TASK-") and not t["id"][5:].isdigit()})
            self.tasks[name] = f"TASK-{name}"

    def connect(self, name="Editor"):
        server = ClaimthinkingMCPServer(self.root)
        params = {"clientInfo": {"name": name}} if name else {}
        self.hello = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params})
        return server

    def call(self, server, method, **params):
        return server.handle_request({"jsonrpc": "2.0", "id": 2, "method": method, "params": params})

    def tool(self, server, name, **args):
        return self.call(server, "tools/call", name=name, arguments=args)

    ARGS = {
        "search_evidence": {"query": "foxes sleep winter", "include_candidates": True, "limit": 50},
        "verify_quote": {"citation_key": "secret2026", "quote": "foxes sleep by day in winter", "page": 1},
        "navigate_hypothesis": {"hypothesis_id": "H-001"},
        "maxim_counter_probe": {"query": "foxes sleep winter"},
        "agent_traffic_light": {"num_items": 1, "has_machine_verifier": True},
        "log_agent_prompt": {"prompt_summary": "x"},
        "submit_task_result": {"task_id": "TASK-open", "result_text": "done"},
        "submit_frontier_benchmark": {"model_label": "m", "responses": {}},
        "list_pending_tasks": {},
    }

    def everything(self, server):
        """The answers of every tool, resource and prompt the server offers."""
        answers = {f"tool {t['name']}": self.tool(server, t["name"], **self.ARGS.get(t["name"], {})) for t in TOOL_DEFINITIONS}
        listed = self.call(server, "resources/list")
        answers["resources/list"] = listed
        for res in listed["result"]["resources"]:
            answers[res["uri"]] = self.call(server, "resources/read", uri=res["uri"])
        for n in range(1, 5):
            answers[f"hypothesis H-00{n}"] = self.call(server, "resources/read", uri=f"claimthinking://hypotheses/H-00{n}")
            answers[f"tool navigate H-00{n}"] = self.tool(server, "navigate_hypothesis", hypothesis_id=f"H-00{n}")
        for prompt in PROMPT_DEFINITIONS:
            for n in range(1, 5):
                answers[f"prompt {prompt['name']} {n}"] = self.call(
                    server, "prompts/get", name=prompt["name"], arguments={"hypothesis_id": f"H-00{n}", "citation_key": "open2026"})
        return {k: json.dumps(v, ensure_ascii=False) for k, v in answers.items()}


class DefaultTest(McpAccessCase):
    def test_no_tool_resource_or_prompt_hands_out_anything_that_is_not_public(self):
        for client in ("Editor", ""):
            answers = self.everything(self.connect(client))
            self.assertIn("openmarker", answers["tool search_evidence"])
            for what, text in answers.items():
                for private in ("collabmarker", "labmarker", "secretmarker", "collab2026", "lab2026", "colleaguemarker"):
                    self.assertNotIn(private, text, what)

    def test_no_answer_names_an_id_that_is_left_out(self):
        server = self.connect()
        hood = json.loads(self.tool(server, "navigate_hypothesis", hypothesis_id="H-001")["result"]["content"][0]["text"])
        self.assertEqual(hood["hypothesis"]["toulmin"]["grounds"], ["C-001"])
        self.assertEqual([c["claim_id"] for c in hood["supporting"]], ["C-001"])
        for tool in ("lint_knowledge_graph", "get_ach_matrix", "suggest_thematic_links"):
            text = json.dumps(self.tool(server, tool))
            for hidden in ("H-004", "C-004", "C-009", "secret2026"):
                self.assertNotIn(hidden, text, tool)

    def test_every_answer_says_what_is_left_out(self):
        server = self.connect()
        notice = "3 documents, 4 quotes, 3 hypotheses, 3 concepts, 3 tasks"
        self.assertIn(notice, self.hello["result"]["instructions"])
        self.assertIn(notice, self.tool(server, "get_ach_matrix")["result"]["content"][1]["text"])
        self.assertIn(notice, self.call(server, "resources/read", uri="claimthinking://vault/dms-manifest")["result"]["contents"][1]["text"])
        self.assertIn(notice, self.tool(server, "navigate_hypothesis", hypothesis_id="H-004")["error"]["message"])

    def test_a_private_task_can_neither_be_read_nor_answered(self):
        server = self.connect()
        self.assertIn("error", self.tool(server, "submit_task_result", task_id="TASK-secret", result_text="x"))
        done = {t["id"]: t["status"] for t in list_inbox_tasks(self.root)}
        self.assertEqual(done["TASK-secret"], "pending")

    def test_the_researchers_own_search_and_links_stay_complete(self):
        vault = load_vault(self.root)
        idx = open_index(self.root)
        idx.sync(list(vault.papers.values()), list(vault.claims.values()))
        build_thematic_links(vault)
        store = JsonFileNoSQLStore(self.root / ".claimthinking" / "nosql")
        before = store.list_all("thematic_links")
        self.everything(self.connect())
        self.assertEqual(store.list_all("thematic_links"), before)
        self.assertIn("secretmarker", json.dumps([h.excerpt for h in open_index(self.root).search("secretmarker foxes").evidenced_hits]))
        self.assertTrue(index_path(self.root, "mcp-clear").exists())

    def test_a_changed_research_rule_counts_at_once(self):
        server = self.connect()
        (self.root / "maxims.md").write_text("# Maxims\n\n- Look for the counter-example first.\n")
        self.assertNotIn("counter-example", json.dumps(self.call(server, "resources/read", uri="claimthinking://vault/maxims")))  # no label
        (self.root / "maxims.md").write_text('---\ntlp: "TLP:CLEAR"\n---\n\n- Look for the counter-example first.\n')
        self.assertIn("counter-example", json.dumps(self.call(server, "resources/read", uri="claimthinking://vault/maxims")))

    def test_a_new_label_counts_at_once(self):
        server = self.connect()
        path = self.root / "papers" / "open2026.md"
        path.write_text(path.read_text().replace("TLP:CLEAR", "TLP:RED"))
        self.assertNotIn("openmarker foxes", json.dumps(self.tool(server, "search_evidence", **self.ARGS["search_evidence"])))


class DecisionTest(McpAccessCase):
    def test_a_decision_counts_for_one_program_up_to_its_level_and_can_be_withdrawn(self):
        editor, other = self.connect("Editor"), self.connect("Other")
        mcp_access.allow(self.root, "Editor", "TLP:AMBER", "Our lab server", "Ada")
        text = json.dumps(self.everything(editor))
        self.assertIn("labmarker", text)
        self.assertIn("collabmarker", text)
        self.assertNotIn("secretmarker", text)
        self.assertNotIn("labmarker", json.dumps(self.everything(other)))
        mcp_access.revoke(self.root, "Editor", "Ada")
        self.assertNotIn("labmarker", json.dumps(self.everything(editor)))
        log = (self.root / ".claimthinking" / "collab_audit.jsonl").read_text()
        for word in ("mcp_access_allowed", "mcp_access_withdrawn", "Our lab server", "Ada"):
            self.assertIn(word, log)

    def test_everything_allowed_means_everything_and_no_notice(self):
        mcp_access.allow(self.root, "Editor", "TLP:RED", "this computer", "Ada")
        server = self.connect()
        self.assertNotIn("instructions", self.hello["result"])
        res = self.tool(server, "search_evidence", **self.ARGS["search_evidence"])["result"]
        self.assertEqual(len(res["content"]), 1)
        self.assertIn("secretmarker", res["content"][0]["text"])

    def test_a_decision_needs_a_place_and_a_damaged_file_allows_nothing(self):
        for args in (("Editor", "TLP:RED", ""), ("", "TLP:RED", "here"), ("Editor", "all", "here")):
            with self.assertRaises(mcp_access.AccessInputError):
                mcp_access.allow(self.root, *args, "Ada")
        path = self.root / ".claimthinking" / "mcp_access.json"
        for damaged in ("{", "[]", '{"Editor": "TLP:RED"}', '{"Editor": {"level": "red"}}'):
            path.write_text(damaged)
            self.assertEqual(mcp_access.allowed_level(self.root, "Editor"), TLPLevel.CLEAR, damaged)

    def test_no_mcp_tool_can_change_the_decision(self):
        self.assertFalse([t["name"] for t in TOOL_DEFINITIONS if "access" in t["name"] or "allow" in t["name"]])

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli_main(["--vault", str(self.root), "mcp-access", "--allow", "Editor", "--up-to", "TLP:GREEN", "--place", "this computer"])
        self.assertEqual((code, json.loads(out.getvalue())[0]["level"]), (0, "TLP:GREEN"))
        with contextlib.redirect_stdout(io.StringIO()):
            cli_main(["--vault", str(self.root), "mcp-access", "--revoke", "Editor"])
        self.assertEqual(mcp_access.list_access(self.root), [])

    def test_the_studio_shows_and_changes_it_only_from_its_own_page(self):
        self.connect("Editor")
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/api/mcp/access"

        def send(body, origin):
            req = Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Origin": origin})
            try:
                with urlopen(req, timeout=10) as resp:
                    return resp.status, json.loads(resp.read())
            except HTTPError as err:
                with err:
                    return err.code, json.loads(err.read())

        with urlopen(url, timeout=10) as resp:
            self.assertEqual([(p["client"], p["level"]) for p in json.loads(resp.read())["programs"]], [("Editor", "TLP:CLEAR")])
        wish = {"client": "Editor", "level": "TLP:RED", "place": "this computer", "researcher": "Ada"}
        self.assertEqual(send(wish, "https://evil.example")[0], 403)
        self.assertEqual(mcp_access.allowed_level(self.root, "Editor"), TLPLevel.CLEAR)
        own = f"http://127.0.0.1:{server.server_port}"
        self.assertEqual(send({**wish, "place": ""}, own)[0], 400)
        self.assertEqual(send(wish, own)[1]["programs"][0]["allowed_by"], "Ada")


if __name__ == "__main__":
    unittest.main()
