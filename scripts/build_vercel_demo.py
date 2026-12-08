"""Build a zero-backend static Vercel demo bundle from the safe example vault."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claimthinking.replay import load_demo_replay  # noqa: E402
from claimthinking.server import build_workspace_payload  # noqa: E402
from claimthinking.viz.exporter import render_standalone_html  # noqa: E402


DEMO_VAULT = "examples/exoplanet_vault"


def copy_committed_vault(dest: Path) -> Path:
    """Materialize the example vault from Git blobs at HEAD."""
    snapshot = subprocess.run(
        ["git", "ls-tree", "-r", "-z", "--full-tree", "HEAD", "--", DEMO_VAULT],
        cwd=ROOT, capture_output=True,
    )
    if snapshot.returncode != 0:
        raise SystemExit(
            "Build the demo from a Git checkout: only committed files may go into the public demo, "
            "and without Git they cannot be told apart from private uploads. Deploy the result as a "
            "prebuilt page (docs/DEPLOYMENT.md)."
        )
    entries = snapshot.stdout.rstrip(b"\0").split(b"\0") if snapshot.stdout else []
    if not entries:
        raise SystemExit(f"No committed files under {DEMO_VAULT}; refusing to build an empty demo.")
    for entry in entries:
        metadata, raw_path = entry.split(b"\t", 1)
        mode, _, object_id = metadata.split()
        rel = os.fsdecode(raw_path)
        if mode not in (b"100644", b"100755"):
            raise SystemExit(f"The demo vault must contain regular files only: {rel}")
        contents = subprocess.run(
            ["git", "cat-file", "blob", object_id.decode("ascii")],
            cwd=ROOT, check=True, capture_output=True,
        ).stdout
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
    return dest / DEMO_VAULT


def main() -> int:
    out_dir = Path(os.environ.get("CLAIMTHINKING_DEMO_OUT", ROOT / "dist-vercel"))
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        return build(copy_committed_vault(Path(tmp)), out_dir)


def build(vault_dir: Path, out_dir: Path) -> int:

    # Keep synthetic TLP:RED demo node visible by default for demonstration;
    # real private vaults should pass CLAIMTHINKING_EXCLUDE_TLP_RED=1.
    exclude_red = os.environ.get("CLAIMTHINKING_EXCLUDE_TLP_RED") == "1"
    # Static demo has no server: embed page text (pages are lazy-loaded in the live app) and
    # never embed chat sessions.
    payload = build_workspace_payload(
        vault_dir, exclude_tlp_red=exclude_red, include_copilot_sessions=False, include_page_text=True
    )
    # Strip host-specific filesystem path before publishing public static demo
    payload["vault_root"] = "examples/exoplanet_vault (Public Static Demo)"
    payload["is_public_demo"] = True
    payload["home_replay"] = load_demo_replay(vault_dir)
    client_port = os.environ.get("CLAIMTHINKING_DEMO_CLIENT_PORT", "")
    if client_port:
        if not client_port.isascii() or not client_port.isdecimal() or len(client_port) > 5 or not 1 <= int(client_port) <= 65535:
            raise SystemExit("CLAIMTHINKING_DEMO_CLIENT_PORT must be a loopback port number.")
        payload["local_ai_client_port"] = int(client_port)
    if isinstance(payload.get("project_status"), dict):
        payload["project_status"]["repo_root"] = "github.com/sommeralex/claimthinking"
        # The local working tree is not public: uncommitted file names (private uploads) and
        # local branch names must never reach the static demo.
        git = payload["project_status"].get("git")
        if isinstance(git, dict):
            git["dirty_files"] = []
            git["branches"] = [git["branch"]] if git.get("branch") else []

    html = render_standalone_html(payload)
    out_file = out_dir / "index.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"Built static Vercel demo: {out_file} ({len(html)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
