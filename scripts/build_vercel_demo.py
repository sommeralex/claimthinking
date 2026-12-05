"""Build a zero-backend static Vercel demo bundle from the safe example vault."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claimthinking.server import build_workspace_payload  # noqa: E402
from claimthinking.viz.exporter import render_standalone_html  # noqa: E402


def main() -> int:
    vault_dir = ROOT / "examples" / "exoplanet_vault"
    out_dir = ROOT / "dist-vercel"
    out_dir.mkdir(parents=True, exist_ok=True)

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

    html = render_standalone_html(payload)
    out_file = out_dir / "index.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"Built static Vercel demo: {out_file} ({len(html)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
