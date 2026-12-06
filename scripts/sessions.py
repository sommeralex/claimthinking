"""Parallel agent sessions: know about each other, and merge everything at the end (CT-059).

Several agent sessions (Claude Code, Gemini, Cursor, Codex, local models) may work on different
topics at the same time. Each one works in its own Git worktree on its own branch and with its own
ports, registers here when it starts, and signs off when it is done. The session that signs off
last is told so and gets a merge plan for every open branch, which it must put to the owner.
This script never merges, never pushes and never deploys: the owner decides (CLAUDE.md §5.7, §5.8).

The registry lives in the shared Git directory (`<git-common-dir>/claimthinking-sessions/`), one
JSON file per session. It is visible from every worktree of the repository and is never committed.

  python3 scripts/sessions.py start --topic "CT-B48 comparison view" [--id NAME] [--worktree-branch feat/ct-b48-compare]
  python3 scripts/sessions.py status            # who works on what, which ports, last sign of life
  python3 scripts/sessions.py beat              # "still working" (also done by every other command)
  python3 scripts/sessions.py finish --note "CT-B48 verified and committed"
  python3 scripts/sessions.py merge-plan        # open branches, uncommitted work, trial merges
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

STALE_AFTER_S = 90 * 60  # no heartbeat, commit or file edit for this long: crashed or abandoned
OWNER_PORTS = {8765}  # the owner's own app: never hand it out
FIRST_PORT = 8798
REGISTRY_NAME = "claimthinking-sessions"


# ---------------------------------------------------------------- git helpers

def git(*args: str, cwd: Optional[Path] = None, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def git_out(*args: str, cwd: Optional[Path] = None) -> str:
    return git(*args, cwd=cwd).stdout.strip()


def registry_dir(cwd: Optional[Path] = None) -> Path:
    common = Path(git_out("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd))
    d = common / REGISTRY_NAME
    d.mkdir(exist_ok=True)
    return d


def current_branch(cwd: Optional[Path] = None) -> str:
    return git_out("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd)


def toplevel(cwd: Optional[Path] = None) -> Path:
    return Path(git_out("rev-parse", "--show-toplevel", cwd=cwd)).resolve()


def worktrees(cwd: Optional[Path] = None) -> Dict[str, Path]:
    """Map branch name -> worktree path for every worktree that has a branch checked out."""
    out: Dict[str, Path] = {}
    path: Optional[Path] = None
    for line in git_out("worktree", "list", "--porcelain", cwd=cwd).splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):]).resolve()
        elif line.startswith("branch refs/heads/") and path is not None:
            out[line[len("branch refs/heads/"):]] = path
    return out


def all_worktree_paths(cwd: Optional[Path] = None) -> List[Tuple[Path, str]]:
    """Every worktree with what it has checked out (a branch name, or "detached")."""
    out: List[Tuple[Path, str]] = []
    for block in git_out("worktree", "list", "--porcelain", cwd=cwd).split("\n\n"):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("worktree "):
            continue
        head = next((l[len("branch refs/heads/"):] for l in lines if l.startswith("branch refs/heads/")), "detached")
        out.append((Path(lines[0][len("worktree "):]).resolve(), head))
    return out


def uncommitted(path: Path) -> List[str]:
    """Tracked files with changes that are not committed (untracked files are not counted)."""
    proc = git("status", "--porcelain", "--untracked-files=no", cwd=path, check=False)
    return [l[3:] for l in proc.stdout.splitlines() if l.strip()]


def staged(path: Path) -> List[str]:
    """Files in the worktree's index that are staged but not committed. A worktree shares one
    index, so a session's staged files can block or leak into another session's commit."""
    proc = git("diff", "--cached", "--name-only", cwd=path, check=False)
    return [l for l in proc.stdout.splitlines() if l.strip()]


def last_edit_ts(path: Path) -> int:
    """Newest modification time of the uncommitted files in a worktree (0 if none)."""
    newest = 0
    for rel in uncommitted(path):
        try:
            newest = max(newest, int((path / rel).stat().st_mtime))
        except OSError:
            continue
    return newest


def last_commit_ts(branch: str, cwd: Optional[Path] = None) -> int:
    proc = git("log", "-1", "--format=%ct", branch, cwd=cwd, check=False)
    return int(proc.stdout.strip() or 0)


# ---------------------------------------------------------------- registry

def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "session"


def _now() -> int:
    return int(time.time())


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def load_all(cwd: Optional[Path] = None) -> List[dict]:
    sessions = []
    for f in sorted(registry_dir(cwd).glob("*.json")):
        try:
            sessions.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sessions


def save(session: dict, cwd: Optional[Path] = None) -> None:
    target = registry_dir(cwd) / f"{_slug(session['id'])}.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(session, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, target)  # atomic: a reader never sees half a file


def last_sign_of_life(s: dict, cwd: Optional[Path] = None) -> int:
    """The latest of heartbeat, newest commit on the branch and newest uncommitted file edit.
    A session that crashes never calls finish; this lets it turn stale instead of blocking forever."""
    wt = Path(s["worktree"]) if s.get("worktree") else None
    return max(int(s.get("heartbeat", 0)),
               last_commit_ts(s["branch"], cwd) if s.get("branch") else 0,
               last_edit_ts(wt) if wt and wt.is_dir() else 0)


def state(s: dict, now: Optional[int] = None, cwd: Optional[Path] = None) -> str:
    if s.get("status") == "done":
        return "done"
    now = now if now is not None else _now()
    return "stale" if now - last_sign_of_life(s, cwd) > STALE_AFTER_S else "active"


def find_own(sessions: List[dict], sid: Optional[str], cwd: Optional[Path] = None) -> Optional[dict]:
    if sid:
        return next((s for s in sessions if s["id"] == sid), None)
    here = str(toplevel(cwd))
    branch = current_branch(cwd)
    mine = [s for s in sessions if s.get("status") != "done" and s.get("worktree") == here and s.get("branch") == branch]
    return mine[0] if len(mine) == 1 else None


# ---------------------------------------------------------------- ports

def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_ports(claimed: set, count: int = 2) -> List[int]:
    """`count` consecutive free ports from 8798 on, not claimed by another live session."""
    port = FIRST_PORT
    while port < FIRST_PORT + 400:
        block = list(range(port, port + count))
        if not any(p in claimed or p in OWNER_PORTS for p in block) and all(_port_free(p) for p in block):
            return block
        port += count
    raise SystemExit("No free port pair found between 8798 and 9198.")


# ---------------------------------------------------------------- merge plan

def trial_merge(a: str, b: str, cwd: Optional[Path] = None) -> List[str]:
    """Files that would conflict when merging b into a (in memory, nothing is written to a branch)."""
    proc = git("merge-tree", "--write-tree", "--name-only", "--no-messages", a, b, cwd=cwd, check=False)
    if proc.returncode == 0:
        return []
    if proc.returncode == 1:
        return [l for l in proc.stdout.splitlines()[1:] if l.strip()]
    raise SystemExit(f"Trial merge of {b} into {a} failed: {proc.stderr.strip()}")


def merge_plan(base: str = "main", cwd: Optional[Path] = None) -> dict:
    heads = git_out("for-each-ref", "--format=%(refname:short)", "refs/heads", cwd=cwd).split()
    wts = worktrees(cwd)
    sessions = {s.get("branch"): s for s in load_all(cwd)}
    open_branches = []
    for b in heads:
        if b == base:
            continue
        ahead = int(git_out("rev-list", "--count", f"{base}..{b}", cwd=cwd))
        if ahead == 0:
            continue
        behind = int(git_out("rev-list", "--count", f"{b}..{base}", cwd=cwd))
        wt = wts.get(b)
        sess = sessions.get(b)
        open_branches.append({
            "branch": b,
            "ahead": ahead,
            "behind": behind,
            "last_commit": last_commit_ts(b, cwd),
            "worktree": str(wt) if wt else None,
            "uncommitted": uncommitted(wt) if wt else [],
            "session": sess.get("id") if sess else None,
            "session_state": state(sess, cwd=cwd) if sess else None,
        })
    names = [o["branch"] for o in open_branches]
    tips = {n: git_out("rev-parse", n, cwd=cwd) for n in names}
    contained = {}
    for a in names:
        for b in names:
            if a == b or git("merge-base", "--is-ancestor", a, b, cwd=cwd, check=False).returncode != 0:
                continue
            if tips[a] == tips[b] and a < b:
                continue  # same commit: keep exactly one of the two in the merge order
            contained[a] = b  # everything on a is already on b
    for o in open_branches:
        o["contained_in"] = contained.get(o["branch"])
        o["conflicts_with_base"] = trial_merge(base, o["branch"], cwd)
    pairs = []
    todo = [o["branch"] for o in open_branches if not o["contained_in"]]
    for i, a in enumerate(todo):
        for b in todo[i + 1:]:
            files = trial_merge(a, b, cwd)
            if files:
                pairs.append({"a": a, "b": b, "files": files})
    # Oldest work first; a branch that is contained in another one needs no merge of its own.
    order = sorted(todo, key=lambda n: next(o["last_commit"] for o in open_branches if o["branch"] == n))
    # Uncommitted work in a worktree where no active session is registered: an unregistered (or
    # finished) session left it there. It is on no branch, so no merge would bring it along.
    claimed = {s.get("worktree") for s in load_all(cwd) if state(s, cwd=cwd) != "done"}
    unclaimed = []
    for path, head in all_worktree_paths(cwd):
        files = uncommitted(path) if path.is_dir() else []
        if files and str(path) not in claimed:
            unclaimed.append({"worktree": str(path), "checked_out": head, "files": files})
    return {"base": base, "branches": open_branches, "pair_conflicts": pairs, "order": order,
            "unclaimed": unclaimed}


def print_merge_plan(plan: dict) -> None:
    base = plan["base"]
    for u in plan.get("unclaimed", []):
        print(f"UNCLAIMED WORK: {len(u['files'])} uncommitted file(s) in {u['worktree']} ({u['checked_out']}),"
              " and no active session is registered there. It is on no branch, so no merge brings it along."
              " Tell the owner and ask whose it is before merging: " + ", ".join(u["files"][:8])
              + (" …" if len(u["files"]) > 8 else ""))
    if plan.get("unclaimed"):
        print()
    if not plan["branches"]:
        print(f"No open branches: everything is merged into {base}.")
        return
    print(f"Open branches (not yet in {base}):")
    for o in plan["branches"]:
        bits = [f"{o['ahead']} commit(s) ahead", f"{o['behind']} behind", f"last commit {_iso(o['last_commit'])}"]
        if o["session"]:
            bits.append(f"session {o['session']} ({o['session_state']})")
        print(f"  - {o['branch']}: " + ", ".join(bits))
        if o["contained_in"]:
            print(f"      already contained in {o['contained_in']}: merging that one brings it along")
        if o["uncommitted"]:
            print(f"      NOT READY: {len(o['uncommitted'])} uncommitted file(s) in {o['worktree']}: "
                  + ", ".join(o["uncommitted"][:6]) + (" …" if len(o["uncommitted"]) > 6 else ""))
        if o["conflicts_with_base"]:
            print(f"      conflicts with {base}: " + ", ".join(o["conflicts_with_base"]))
    for p in plan["pair_conflicts"]:
        print(f"  ! {p['a']} and {p['b']} change the same lines in: " + ", ".join(p["files"]))
    print("\nProposed order (oldest work first), each step only with the owner's go:")
    print(f"  git switch {base}")
    for n in plan["order"]:
        print(f"  git merge --no-ff {n}   # then: python3 -m unittest discover -s tests, verify-ui for UI changes")
    print("Trial merges are pairwise; three branches touching the same file can still conflict, so test after every step.")
    print("Nothing was merged. Merging into main needs the owner's review (CLAUDE.md §5.7).")


# ---------------------------------------------------------------- commands

def describe(s: dict, now: int, cwd: Optional[Path] = None) -> str:
    st = state(s, now, cwd)
    ports = ",".join(str(p) for p in s.get("ports", [])) or "-"
    when = _iso(s.get("finished", 0)) if st == "done" else _iso(last_sign_of_life(s, cwd))
    label = "finished" if st == "done" else "last sign of life"
    lines = [f"  - {s['id']} [{st}] {s.get('topic', '')}",
             f"      branch {s.get('branch')} · worktree {s.get('worktree')} · ports {ports} · {label} {when}"]
    if s.get("scratch"):
        lines.append(f"      scratchpad {s['scratch']}")
    wt = Path(s["worktree"]) if s.get("worktree") else None
    if st != "done" and wt and wt.is_dir():
        idx = staged(wt)
        if idx:
            lines.append(f"      staged, not committed ({len(idx)}): " + ", ".join(idx[:6]) + (" …" if len(idx) > 6 else ""))
    if s.get("note"):
        lines.append(f"      note: {s['note']}")
    return "\n".join(lines)


def cmd_start(args) -> int:
    cwd = Path.cwd()
    if args.worktree_branch:
        root = toplevel(cwd)
        target = root / ".claude" / "worktrees" / _slug(args.worktree_branch.split("/")[-1])
        if target.exists():
            raise SystemExit(f"{target} exists already. Pick another branch name or work there.")
        git("worktree", "add", "-b", args.worktree_branch, str(target), args.base, cwd=cwd)
        cwd = target
        print(f"New worktree {target} on branch {args.worktree_branch} (from {args.base}). Work there from now on.")
    sessions = load_all(cwd)
    now = _now()
    branch, here = current_branch(cwd), str(toplevel(cwd))
    sid = args.id or branch
    live = [s for s in sessions if s["id"] != sid and state(s, now, cwd) == "active"]
    clash = [s for s in live if s.get("worktree") == here or s.get("branch") == branch]
    if clash and not args.share:
        print("Another session works in the same worktree or on the same branch:")
        for s in clash:
            print(describe(s, now, cwd))
        print("Start your own worktree instead, for example:\n"
              f"  python3 scripts/sessions.py start --topic \"{args.topic}\" --worktree-branch feat/<id>-<slug>\n"
              "or, if the owner agreed to share it, add --share.")
        return 1
    claimed = {p for s in live for p in s.get("ports", [])}
    session = next((s for s in sessions if s["id"] == sid), None) or {}
    session.update({
        "id": sid, "topic": args.topic, "agent": args.agent, "branch": branch, "worktree": here,
        "ports": pick_ports(claimed), "status": "active", "started": now, "heartbeat": now,
        "note": "", "shared_with": [s["id"] for s in clash], "scratch": args.scratch or "",
    })
    session.pop("finished", None)
    save(session, cwd)
    print(f"Registered session {sid}: {args.topic}")
    print(f"  branch {branch} · worktree {here}")
    print(f"  your ports: app {session['ports'][0]}, static demo {session['ports'][1]} (never 8765, the owner's app)")
    others = [s for s in sessions if s["id"] != sid and state(s, now, cwd) != "done"]
    if others:
        print("Other sessions:")
        for s in others:
            print(describe(s, now, cwd))
    else:
        print("No other session is working right now.")
    return 0


def cmd_beat(args) -> int:
    own = find_own(load_all(), args.id)
    if not own:
        print("Not registered. Run: python3 scripts/sessions.py start --topic \"…\"")
        return 1
    own["heartbeat"] = _now()
    save(own)
    return 0


def cmd_status(args) -> int:
    sessions = load_all()
    now = _now()
    own = find_own(sessions, args.id)
    if own and own.get("status") != "done":
        own["heartbeat"] = now
        save(own)
    live = [s for s in sessions if state(s, now) != "done"]
    if args.hook:
        # Short form for the SessionStart hook: only what a new session needs to know.
        if live:
            print("Parallel sessions in this repository (CLAUDE.md §5.8):")
            for s in live:
                print(describe(s, now))
        print("Register before you change files: python3 scripts/sessions.py start --topic \"<what you work on>\""
              " (own worktree, own branch, own ports). Run `python3 scripts/sessions.py finish` when done;"
              " the last session to finish proposes merging all open branches.")
        return 0
    if not sessions:
        print("No session has registered yet.")
        return 0
    for s in sorted(sessions, key=lambda x: (state(x, now) == "done", -x.get("started", 0))):
        print(describe(s, now))
    return 0


def cmd_finish(args) -> int:
    sessions = load_all()
    own = find_own(sessions, args.id)
    if not own:
        print("Not registered (or several sessions share this worktree: name yours with --id).")
        return 1
    now = _now()
    wt = Path(own["worktree"])
    dirty = uncommitted(wt) if wt.exists() else []
    idx = staged(wt) if wt.exists() else []
    if idx:
        print(f"Warning: {len(idx)} file(s) staged but not committed in {wt}: " + ", ".join(idx[:8]))
        print("Commit or unstage them (`git restore --staged <file>`): a staged index blocks the next commit of anyone in this worktree.")
    if dirty:
        print(f"Warning: {len(dirty)} uncommitted file(s) in {wt}: " + ", ".join(dirty[:8]))
        print("Commit your own changes or say in the note why they stay; changes of a session sharing"
              " this worktree are its own business.")
    own.update({"status": "done", "finished": now, "heartbeat": now, "note": args.note or own.get("note", "")})
    save(own)
    print(f"Session {own['id']} signed off.")
    # Read again after saving: if two sessions finish at the same moment, each may have loaded the
    # other as still active. Re-reading after the own save guarantees that at least one of them
    # sees both as done and makes the proposal (two proposals are harmless, none would not be).
    sessions = load_all()
    still = [s for s in sessions if s["id"] != own["id"] and state(s, now) == "active"]
    stale = [s for s in sessions if s["id"] != own["id"] and state(s, now) == "stale"]
    if still:
        print("Still working (the last of them proposes the merge):")
        for s in still:
            print(describe(s, now))
        return 0
    print("\nYOU ARE THE LAST ACTIVE SESSION. Propose to the owner, explicitly, to merge all open branches.")
    if stale:
        print("No sign of life for more than 90 minutes (crashed or abandoned? ask the owner before merging their branch):")
        for s in stale:
            print(describe(s, now))
    print()
    print_merge_plan(merge_plan(args.base))
    return 0


def cmd_merge_plan(args) -> int:
    plan = merge_plan(args.base)
    if args.json:
        print(json.dumps(plan, indent=2))
    else:
        print_merge_plan(plan)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="register this session")
    s.add_argument("--topic", required=True, help="what this session works on, e.g. 'CT-B48 comparison view'")
    s.add_argument("--id", help="session name (default: the branch name)")
    s.add_argument("--agent", default=os.environ.get("CLAIMTHINKING_AGENT", ""), help="model or tool, e.g. 'Claude Opus 5.5'")
    s.add_argument("--worktree-branch", help="create a new worktree under .claude/worktrees/ on this new branch")
    s.add_argument("--base", default="main", help="where the new branch starts (default: main)")
    s.add_argument("--scratch", help="this session's scratchpad folder (temporary vaults, logs, screenshots)")
    s.add_argument("--share", action="store_true", help="share a worktree or branch with a live session (owner agreed)")
    s.set_defaults(func=cmd_start)
    for name, fn, helptext in (("beat", cmd_beat, "say that this session is still working"),
                               ("status", cmd_status, "list all sessions")):
        c = sub.add_parser(name, help=helptext)
        c.add_argument("--id")
        if name == "status":
            c.add_argument("--hook", action="store_true", help="short form for the SessionStart hook")
        c.set_defaults(func=fn)
    f = sub.add_parser("finish", help="sign off; the last session gets the merge plan")
    f.add_argument("--id")
    f.add_argument("--note", default="", help="what was done, e.g. 'CT-B48 verified and committed'")
    f.add_argument("--base", default="main")
    f.set_defaults(func=cmd_finish)
    m = sub.add_parser("merge-plan", help="open branches, uncommitted work and trial merges")
    m.add_argument("--base", default="main")
    m.add_argument("--json", action="store_true")
    m.set_defaults(func=cmd_merge_plan)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
