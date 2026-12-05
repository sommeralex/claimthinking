"""Build a zero-backend static Vercel demo bundle from the safe example vault."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claimthinking.server import build_workspace_payload  # noqa: E402
from claimthinking.viz.exporter import render_standalone_html  # noqa: E402


DEMO_VAULT = "examples/exoplanet_vault"


def copy_tracked_vault(dest: Path) -> Path:
    """Copy only the Git-tracked files of the demo vault.

    The working copy may hold private or copyrighted uploads that were never committed; a public
    demo must never contain them, so the build reads the tracked files only.
    """
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True, text=True)
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        raise SystemExit(
            "Build the demo from a Git checkout: only committed files may go into the public demo, "
            "and without Git they cannot be told apart from private uploads. Deploy the result as a "
            "prebuilt page (docs/DEPLOYMENT.md)."
        )
    listed = subprocess.run(
        ["git", "ls-files", "-z", DEMO_VAULT], cwd=ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8")
    files = [f for f in listed.split("\0") if f]
    if not files:
        raise SystemExit(f"No tracked files under {DEMO_VAULT}; refusing to build an empty demo.")
    for rel in files:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    return dest / DEMO_VAULT


def main() -> int:
    out_dir = Path(os.environ.get("CLAIMTHINKING_DEMO_OUT", ROOT / "dist-vercel"))
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        return build(copy_tracked_vault(Path(tmp)), out_dir)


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
