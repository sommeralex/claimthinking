"""Restart the Claimthinking app on one port with the code on disk (CT-B27).

    python3 scripts/restart_app.py              # the app on port 8765
    python3 scripts/restart_app.py --port 8798  # another instance
    python3 scripts/restart_app.py --stop       # only stop it

Stops exactly one process: the one listening on the given port, and only if it is Claimthinking.
Other programs and other Claimthinking instances on other ports are left alone. Then it starts the
app again in this terminal with the same settings (vault, host, port, folder), using the code of
this checkout. Stop it later with Ctrl+C as usual.

How the old process was started is read from ~/.claimthinking/run/port-<port>.json (written by
the app at start). Apps started before that file existed are read from the process list; then a
vault path with spaces cannot be recovered, and you are asked to pass --vault.

The new process always gets the vault as an explicit absolute --vault. If the old app was started
without --vault and its run file does not name the folder it served, the folder cannot be known
for sure (the default depends on the code version and the environment it started with): the
script then stops nothing and asks for --vault. It also stops nothing if the folder is missing.

macOS and Linux (uses lsof and ps). Standard library only, Python 3.9 or newer.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

REPO = Path(__file__).resolve().parents[1]
RUN_DIR = Path.home() / ".claimthinking" / "run"


def listening_pid(port: int) -> Optional[int]:
    try:
        out = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    pids = [int(x) for x in out.split() if x.strip().isdigit()]
    return pids[0] if pids else None


def process_command(pid: int) -> str:
    try:
        return subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def process_cwd(pid: int) -> Optional[str]:
    try:
        out = subprocess.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if line.startswith("n"):
            return line[1:]
    return None


def is_claimthinking(command: str) -> bool:
    return "claimthinking" in command and " serve" in f" {command}"


def args_from_command(command: str) -> Tuple[List[str], bool]:
    """App arguments (after `claimthinking`) parsed from a `ps` line, and whether that is exact.

    `ps` drops quotes, so a vault path with spaces cannot be told apart from two arguments.
    """
    parts = command.split()
    for i, tok in enumerate(parts):
        if tok == "claimthinking" or tok.endswith("/claimthinking") or tok.endswith("claimthinking/__main__.py"):
            rest = parts[i + 1:]
            # Spaces are lost: if a --vault value is followed by a word that is not an option or
            # the subcommand, the path probably contained spaces.
            exact = True
            for j, t in enumerate(rest):
                if t == "--vault" and j + 2 < len(rest) and not rest[j + 2].startswith("-") and rest[j + 2] != "serve":
                    exact = False
            return rest, exact
    return [], False


def read_run_file(port: int, pid: int) -> Optional[dict]:
    path = RUN_DIR / f"port-{port}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if data.get("pid") == pid else None


def app_args_from_argv(argv: List[str]) -> List[str]:
    """Arguments after the program part of a recorded command line."""
    for i, tok in enumerate(argv):
        if tok == "claimthinking" and i > 0 and argv[i - 1] == "-m":
            return argv[i + 1:]
        if tok.endswith("/claimthinking") or tok == "claimthinking":
            return argv[i + 1:]
    return argv[1:]


def with_vault(args: List[str], vault: Optional[str]) -> List[str]:
    if not vault:
        return args
    out, skip = [], False
    for j, t in enumerate(args):
        if skip:
            skip = False
            continue
        if t == "--vault":
            skip = True
            continue
        if t.startswith("--vault="):
            continue
        out.append(t)
    return ["--vault", vault, *out]


def explicit_vault(args: List[str], cwd: str) -> Optional[str]:
    """The absolute vault path named with --vault in `args`, relative paths read from `cwd`."""
    value: Optional[str] = None
    for j, t in enumerate(args):
        if t == "--vault" and j + 1 < len(args):
            value = args[j + 1]
        elif t.startswith("--vault="):
            value = t[len("--vault="):]
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path(cwd) / path
    return str(path.resolve())


def default_vault() -> str:
    """The folder a fresh start without --vault opens (same rule as `cli._default_vault_path`)."""
    env = os.environ.get("CLAIMTHINKING_VAULT", "").strip()
    return str((Path(env).expanduser() if env else Path.home() / "Claimthinking").resolve())


def stop(pid: int, port: int) -> bool:
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        time.sleep(0.2)
        if listening_pid(port) != pid:
            return True
    return False


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Restart the Claimthinking app on one port with the code on disk.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--vault", default=None, help="Use this vault instead of the one the old app used.")
    ap.add_argument("--stop", action="store_true", help="Only stop the app, do not start it again.")
    opts = ap.parse_args(argv)

    port = opts.port
    pid = listening_pid(port)
    python = sys.executable
    cwd = str(REPO)
    app_args = ["serve", "--host", "127.0.0.1", "--port", str(port)]
    # A relative --vault given here is read from where this script was started.
    vault = str(Path(opts.vault).expanduser().resolve()) if opts.vault else None

    if pid:
        command = process_command(pid)
        if not is_claimthinking(command):
            print(f"Port {port} is used by another program, not by Claimthinking:\n  {command or f'process {pid}'}\nNothing was stopped.")
            return 1
        record = read_run_file(port, pid)
        if record:
            app_args = app_args_from_argv(record.get("argv") or []) or app_args
            cwd = record.get("cwd") or cwd
            python = (record.get("argv") or [python])[0]
            old_vault = record.get("vault") or explicit_vault(app_args, cwd)
        else:
            parsed, exact = args_from_command(command)
            if parsed:
                app_args = parsed
            if not exact and not opts.vault:
                print("The old app was started with a vault path that contains spaces, which cannot be read back "
                      "from the process list. Run again with --vault \"/path/to/your vault\". Nothing was stopped.")
                return 1
            first = command.split()[0] if command else ""
            if first and Path(first).exists():
                python = first
            cwd = process_cwd(pid) or cwd
            old_vault = explicit_vault(app_args, cwd) if exact else None
        if vault is None:
            vault = old_vault
        if vault is None and not opts.stop:
            print(f"The app on port {port} was started without --vault, so the folder it shows cannot be known "
                  "for sure: the default folder depends on the code version and settings it was started with "
                  "(older versions opened examples/exoplanet_vault, newer ones open ~/Claimthinking).\n"
                  "Run again and name the folder, for example:\n"
                  f"  python3 scripts/restart_app.py --port {port} --vault examples/exoplanet_vault\n"
                  "Nothing was stopped.")
            return 1
        if vault is not None and not opts.stop and not Path(vault).is_dir():
            print(f"The folder {vault} does not exist. Nothing was stopped. Name an existing folder with --vault.")
            return 1
        print(f"Stopping the Claimthinking app on port {port} (process {pid}) …")
        if not stop(pid, port):
            print(f"Process {pid} did not stop within 10 seconds. Stop it in its terminal with Ctrl+C, then run this again.")
            return 1
        print("Stopped.")
    else:
        print(f"No app is running on port {port}.")
        if vault is None and not opts.stop:
            vault = default_vault()
            print(f"No --vault given: starting with your default folder {vault}.")

    if opts.stop:
        return 0

    app_args = with_vault(app_args, vault)
    print(f"Folder: {vault}")
    env = dict(os.environ)
    src = str(REPO / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [python, "-m", "claimthinking", *app_args]
    print(f"Starting with the code in {REPO}:\n  (cd {shlex.quote(cwd)} && PYTHONPATH={shlex.quote(src)} {' '.join(shlex.quote(c) for c in cmd)})\nStop it with Ctrl+C.")
    sys.stdout.flush()
    os.chdir(cwd)
    os.execve(python, cmd, env)
    return 0  # not reached


if __name__ == "__main__":
    sys.exit(main())
