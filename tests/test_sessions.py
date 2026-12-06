"""Parallel sessions know about each other; the last one to finish gets the merge plan (CT-059)."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OLD = "2020-01-01T12:00:00"  # commits this old are no sign of life


def load_module():
    spec = importlib.util.spec_from_file_location("sessions", REPO_ROOT / "scripts" / "sessions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sessions = load_module()


def sh(cwd, *args, date=OLD):
    env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


def commit_file(cwd, name, text, msg):
    (Path(cwd) / name).write_text(text, encoding="utf-8")
    sh(cwd, "add", name)
    sh(cwd, "commit", "-q", "-m", msg)


class SessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / "repo"
        self.root.mkdir()
        sh(self.root, "init", "-q", "-b", "main")
        commit_file(self.root, "a.txt", "one\ntwo\nthree\n", "base")
        self._cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self._cwd)
        self.tmp.cleanup()

    def run_cmd(self, cwd, *argv):
        os.chdir(cwd)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = sessions.main(list(argv))
        return code, out.getvalue()

    def new_worktree(self, branch):
        code, out = self.run_cmd(self.root, "start", "--topic", branch, "--worktree-branch", branch)
        self.assertEqual(code, 0, out)
        return self.root / ".claude" / "worktrees" / branch.split("/")[-1]

    def test_registry_lives_in_git_dir_and_is_shared_by_worktrees(self):
        wt = self.new_worktree("feat/one")
        reg = self.root / ".git" / "claimthinking-sessions"
        self.assertTrue((reg / "feat_one.json").exists())
        self.assertEqual(sessions.registry_dir(wt), reg)
        self.assertNotIn("claimthinking-sessions", sh(self.root, "status", "--porcelain", "--ignored"))

    def test_sessions_get_their_own_ports_never_the_owners(self):
        self.new_worktree("feat/one")
        self.new_worktree("feat/two")
        ports = [json.loads(f.read_text())["ports"] for f in (self.root / ".git" / "claimthinking-sessions").glob("*.json")]
        flat = [p for pair in ports for p in pair]
        self.assertEqual(len(flat), len(set(flat)), ports)
        self.assertNotIn(8765, flat)

    def test_second_session_in_same_worktree_is_refused_unless_shared(self):
        wt = self.new_worktree("feat/one")
        code, out = self.run_cmd(wt, "start", "--topic", "other", "--id", "intruder")
        self.assertEqual(code, 1)
        self.assertIn("same worktree", out)
        code, _ = self.run_cmd(wt, "start", "--topic", "other", "--id", "intruder", "--share")
        self.assertEqual(code, 0)

    def test_only_the_last_session_to_finish_proposes_the_merge(self):
        one = self.new_worktree("feat/one")
        two = self.new_worktree("feat/two")
        commit_file(one, "b.txt", "b\n", "one")
        commit_file(two, "c.txt", "c\n", "two")
        code, out = self.run_cmd(one, "finish", "--note", "done one")
        self.assertEqual(code, 0)
        self.assertIn("Still working", out)
        self.assertIn("feat/two", out)
        self.assertNotIn("LAST ACTIVE SESSION", out)
        code, out = self.run_cmd(two, "finish")
        self.assertIn("YOU ARE THE LAST ACTIVE SESSION", out)
        self.assertIn("git merge --no-ff feat/one", out)
        self.assertIn("git merge --no-ff feat/two", out)
        self.assertIn("Nothing was merged", out)
        self.assertEqual(sh(self.root, "rev-list", "--count", "main").strip(), "1")  # main untouched

    def test_crashed_session_turns_stale_and_does_not_block_the_proposal(self):
        self.new_worktree("feat/crashed")
        two = self.new_worktree("feat/two")
        reg = self.root / ".git" / "claimthinking-sessions" / "feat_crashed.json"
        data = json.loads(reg.read_text())
        data["heartbeat"] = 1  # never called finish, no sign of life since
        reg.write_text(json.dumps(data))
        code, out = self.run_cmd(two, "finish")
        self.assertIn("YOU ARE THE LAST ACTIVE SESSION", out)
        self.assertIn("No sign of life", out)
        self.assertIn("feat/crashed", out)

    def test_recent_file_edit_keeps_a_session_alive(self):
        one = self.new_worktree("feat/one")
        two = self.new_worktree("feat/two")
        reg = self.root / ".git" / "claimthinking-sessions" / "feat_one.json"
        data = json.loads(reg.read_text())
        data["heartbeat"] = 1
        reg.write_text(json.dumps(data))
        (one / "a.txt").write_text("edited just now\n", encoding="utf-8")
        code, out = self.run_cmd(two, "finish")
        self.assertIn("Still working", out)

    def test_merge_plan_finds_conflicts_uncommitted_and_staged_work(self):
        one = self.new_worktree("feat/one")
        two = self.new_worktree("feat/two")
        commit_file(one, "a.txt", "one\nTWO from one\nthree\n", "one")
        commit_file(two, "a.txt", "one\nTWO from two\nthree\n", "two")
        (two / "new.txt").write_text("x\n", encoding="utf-8")
        sh(two, "add", "new.txt")
        plan = sessions.merge_plan("main", cwd=self.root)
        self.assertEqual([p["files"] for p in plan["pair_conflicts"]], [["a.txt"]])
        by = {b["branch"]: b for b in plan["branches"]}
        self.assertEqual(by["feat/two"]["uncommitted"], ["new.txt"])
        code, out = self.run_cmd(self.root, "status")
        self.assertIn("staged, not committed (1): new.txt", out)
        code, out = self.run_cmd(two, "finish")
        self.assertIn("staged but not committed", out)

    def test_uncommitted_work_without_a_registered_session_is_named(self):
        one = self.new_worktree("feat/one")
        (self.root / "a.txt").write_text("edited by a session that never registered\n", encoding="utf-8")
        (one / "a.txt").write_text("edited by the registered session\n", encoding="utf-8")
        plan = sessions.merge_plan("main", cwd=self.root)
        self.assertEqual([(u["worktree"], u["checked_out"], u["files"]) for u in plan["unclaimed"]],
                         [(str(self.root), "main", ["a.txt"])])
        code, out = self.run_cmd(one, "finish")
        self.assertIn("UNCLAIMED WORK", out)
        self.assertIn(str(self.root), out)

    def test_branch_contained_in_another_needs_no_merge_of_its_own(self):
        one = self.new_worktree("feat/one")
        commit_file(one, "b.txt", "b\n", "one")
        sh(self.root, "branch", "feat/bigger", "feat/one")
        sh(self.root, "switch", "-q", "feat/bigger")
        commit_file(self.root, "c.txt", "c\n", "more")
        plan = sessions.merge_plan("main", cwd=self.root)
        by = {b["branch"]: b for b in plan["branches"]}
        self.assertEqual(by["feat/one"]["contained_in"], "feat/bigger")
        self.assertEqual(plan["order"], ["feat/bigger"])

    def test_simultaneous_finish_still_yields_a_proposal(self):
        one = self.new_worktree("feat/one")
        two = self.new_worktree("feat/two")
        real_load = sessions.load_all
        old_view = real_load(cwd=one)  # both still active, as seen before either signs off
        calls = {"n": 0}

        def first_load_is_old(cwd=None):
            calls["n"] += 1
            return [dict(s) for s in old_view] if calls["n"] == 1 else real_load(cwd)

        # Session two signed off a moment ago, but session one loaded the registry before that.
        self.run_cmd(two, "finish")
        sessions.load_all = first_load_is_old
        try:
            code, out = self.run_cmd(one, "finish")
        finally:
            sessions.load_all = real_load
        self.assertIn("YOU ARE THE LAST ACTIVE SESSION", out)

    def test_two_branches_on_the_same_commit_keep_one_in_the_order(self):
        one = self.new_worktree("feat/one")
        commit_file(one, "b.txt", "b\n", "one")
        sh(self.root, "branch", "feat/alias", "feat/one")
        plan = sessions.merge_plan("main", cwd=self.root)
        self.assertEqual(len(plan["order"]), 1, plan["order"])

    def test_hook_status_tells_a_new_session_how_to_register(self):
        self.new_worktree("feat/one")
        code, out = self.run_cmd(self.root, "status", "--hook")
        self.assertEqual(code, 0)
        self.assertIn("feat/one", out)
        self.assertIn("sessions.py start", out)
        self.assertIn("last session to finish proposes merging", out)


class WiringTest(unittest.TestCase):
    def test_every_new_claude_session_sees_the_others(self):
        settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
        commands = [h["command"] for entry in settings["hooks"]["SessionStart"] for h in entry["hooks"]]
        self.assertTrue(any("scripts/sessions.py" in c and "status --hook" in c for c in commands), commands)

    def test_rule_and_skill_name_the_last_finisher_duty(self):
        rules = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("scripts/sessions.py finish", rules)
        self.assertIn("MUST explicitly propose to the owner to merge all open branches", rules)
        self.assertTrue((REPO_ROOT / ".claude" / "skills" / "parallel-sessions" / "SKILL.md").exists())


class OneRuleFileTest(unittest.TestCase):
    """AGENTS.md is the only rule file (CT-063). The other entry points import or point to it.

    Copies drifted and turned every rule change into four edits that parallel sessions collided on.
    """

    # file -> the line that makes the agent load AGENTS.md (None: the file can only point to it)
    STUBS = {"CLAUDE.md": "@AGENTS.md", "GEMINI.md": "@./AGENTS.md", ".cursorrules": None}

    def test_agents_md_holds_the_rules(self):
        rules = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for section in ("## 1. Language", "## 2. Core Epistemic", "## 4. UI Usability", "## 5. Verification", "## 6. Working With the Owner"):
            self.assertIn(section, rules)

    def test_every_stub_loads_or_names_agents_md_and_holds_no_rules(self):
        for name, import_line in self.STUBS.items():
            text = (REPO_ROOT / name).read_text(encoding="utf-8")
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            if import_line:
                self.assertTrue(import_line in lines, f"{name} must import AGENTS.md on a line of its own ({import_line})")
            self.assertIn("AGENTS.md", text, name)
            self.assertLessEqual(len(lines), 8, f"{name} grew rules of its own; write them in AGENTS.md")
            self.assertFalse([l for l in lines if l.startswith("## ")], f"{name} has rule sections; move them to AGENTS.md")

if __name__ == "__main__":
    unittest.main()
