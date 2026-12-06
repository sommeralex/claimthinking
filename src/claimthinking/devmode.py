"""Notice when the running app is older than the code on disk, and restart it (CT-B27).

The page loads `app.js` fresh from disk on every reload, but the Python server keeps the code it
started with until it is restarted. When the two drift apart, new pages call endpoints the old
server does not have, and the researcher sees confusing errors ("No answer from the app"). This
module remembers which code the server loaded, compares it with the files on disk on request, and
can restart the server process in place with the same command line.

Restarting is only offered in "dev mode": the app runs from a source checkout (a folder with
`.git`), not from an installed package. `CLAIMTHINKING_DEV_RESTART=0` switches it off.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PKG_DIR = Path(__file__).resolve().parent
RESTART_ENV = "CLAIMTHINKING_DEV_RESTART"
RUN_DIR = Path.home() / ".claimthinking" / "run"


def _python_files(pkg_dir: Path) -> List[Path]:
    return sorted(p for p in pkg_dir.rglob("*.py") if "__pycache__" not in p.parts)


def _mtime_signature(pkg_dir: Path) -> Tuple[Tuple[str, int, int], ...]:
    out = []
    for p in _python_files(pkg_dir):
        try:
            st = p.stat()
        except OSError:
            continue
        out.append((p.relative_to(pkg_dir).as_posix(), st.st_mtime_ns, st.st_size))
    return tuple(out)


def code_fingerprint(pkg_dir: Path = PKG_DIR) -> str:
    """SHA-256 over the names and contents of the app's Python files (not the UI files)."""
    h = hashlib.sha256()
    for p in _python_files(pkg_dir):
        try:
            data = p.read_bytes()
        except OSError:
            continue
        h.update(p.relative_to(pkg_dir).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def repo_root(pkg_dir: Path = PKG_DIR) -> Optional[Path]:
    """The source checkout the package runs from (src layout), or None for an installed package."""
    candidate = pkg_dir.parent.parent
    return candidate if (candidate / ".git").exists() else None


def git_head(root: Optional[Path]) -> str:
    """Short commit id of the checkout, read from `.git` without running git. Empty if unknown."""
    if root is None:
        return ""
    git_dir = root / ".git"
    try:
        if git_dir.is_file():  # a worktree: ".git" holds "gitdir: <path>"
            text = git_dir.read_text(encoding="utf-8").strip()
            if text.startswith("gitdir:"):
                git_dir = (root / text.split(":", 1)[1].strip()).resolve()
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head[:12]
        ref = head.split(":", 1)[1].strip()
        common = git_dir
        if (git_dir / "commondir").exists():
            common = (git_dir / (git_dir / "commondir").read_text(encoding="utf-8").strip()).resolve()
        for base in (git_dir, common):
            ref_file = base / ref
            if ref_file.exists():
                return ref_file.read_text(encoding="utf-8").strip()[:12]
        packed = common / "packed-refs"
        if packed.exists():
            for line in packed.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split(" ")
                if len(parts) == 2 and parts[1] == ref:
                    return parts[0][:12]
    except OSError:
        return ""
    return ""


class CodeWatch:
    """What the server loaded at start, compared with what is on disk now."""

    def __init__(self, pkg_dir: Path = PKG_DIR) -> None:
        self.pkg_dir = pkg_dir
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.loaded_fingerprint = code_fingerprint(pkg_dir)
        self.loaded_commit = git_head(repo_root(pkg_dir))
        self._last_sig = _mtime_signature(pkg_dir)
        self._last_fp = self.loaded_fingerprint
        self._lock = threading.Lock()

    def current_fingerprint(self) -> str:
        # Hash contents again only when a file's time or size changed; a touch without a change
        # in content does not count as new code.
        with self._lock:
            sig = _mtime_signature(self.pkg_dir)
            if sig != self._last_sig:
                self._last_sig = sig
                self._last_fp = code_fingerprint(self.pkg_dir)
            return self._last_fp

    def status(self) -> Dict[str, Any]:
        root = repo_root(self.pkg_dir)
        return {
            "started_at": self.started_at,
            "code_outdated": self.current_fingerprint() != self.loaded_fingerprint,
            "commit_loaded": self.loaded_commit,
            "commit_on_disk": git_head(root),
            "dev_mode": root is not None,
            "can_restart": restart_allowed(self.pkg_dir),
        }


def restart_allowed(pkg_dir: Path = PKG_DIR) -> bool:
    return repo_root(pkg_dir) is not None and os.environ.get(RESTART_ENV, "1") != "0"


def restart_argv(
    argv: Optional[List[str]] = None, executable: Optional[str] = None, vault: Optional[Path] = None
) -> List[str]:
    """The command line that starts this server again.

    `python -m claimthinking serve ...` leaves `.../claimthinking/__main__.py` in argv[0];
    running that file directly would break the package imports, so `-m claimthinking` is used.
    With `vault`, the folder this server actually serves is written in as an absolute `--vault`:
    an app started without `--vault` got the default of the code and environment it started with,
    and a restart with newer code or another environment must not silently open another folder.
    """
    argv = list(sys.argv if argv is None else argv)
    executable = executable or sys.executable
    first = argv[0] if argv else ""
    if first.endswith("__main__.py") and Path(first).parent.name == "claimthinking":
        cmd = [executable, "-m", "claimthinking", *argv[1:]]
    elif first.endswith(".py") or Path(first).name == "claimthinking":
        cmd = [executable, *argv]
    else:
        cmd = [executable, "-m", "claimthinking", *argv[1:]]
    return pin_vault(cmd, vault) if vault is not None else cmd


def pin_vault(cmd: List[str], vault: Path) -> List[str]:
    """`cmd` with exactly one `--vault <absolute path>`, placed before the subcommand."""
    head_len = 3 if len(cmd) > 2 and cmd[1] == "-m" else 2
    head, rest = cmd[:head_len], cmd[head_len:]
    kept: List[str] = []
    skip = False
    for tok in rest:
        if skip:
            skip = False
            continue
        if tok == "--vault":
            skip = True
            continue
        if tok.startswith("--vault="):
            continue
        kept.append(tok)
    return [*head, "--vault", str(Path(vault).expanduser().resolve()), *kept]


def schedule_restart(delay: float = 0.4, vault: Optional[Path] = None) -> None:
    """Replace this process with a fresh one after the current answer has been sent.

    Pass the served vault so the new process opens the same folder (see `restart_argv`).
    """

    def _go() -> None:
        time.sleep(delay)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:  # noqa: BLE001 - nothing to flush is fine
            pass
        cmd = restart_argv(vault=vault)
        print(f"\nRestarting Claimthinking with the code on disk: {' '.join(cmd)}", flush=True)
        os.execv(cmd[0], cmd)

    threading.Thread(target=_go, name="claimthinking-restart", daemon=True).start()


def run_file(port: int) -> Path:
    return RUN_DIR / f"port-{int(port)}.json"


def write_run_file(host: str, port: int, vault: Optional[Path] = None) -> Optional[Path]:
    """Record how this server was started, so `scripts/restart_app.py` can start it again exactly.

    Holds only the command line, the served vault's path, folder and process id, never research
    content. The command line carries the vault as an absolute `--vault` (see `restart_argv`).
    """
    path = run_file(port)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "pid": os.getpid(),
            "host": host,
            "port": int(port),
            "argv": restart_argv(vault=vault),
            "vault": str(Path(vault).expanduser().resolve()) if vault is not None else None,
            "cwd": os.getcwd(),
            "pythonpath": os.environ.get("PYTHONPATH", ""),
            "started_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2), encoding="utf-8")
        return path
    except OSError:
        return None


def remove_run_file(port: int) -> None:
    path = run_file(port)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("pid") == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        pass
