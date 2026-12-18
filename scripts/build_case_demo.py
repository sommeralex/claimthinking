"""Build the fictional analyst case as a single offline Studio file from Git."""

import argparse
import tempfile
from pathlib import Path

from build_vercel_demo import copy_committed_vault
from claimthinking.replay import load_demo_replay
from claimthinking.server import build_workspace_payload
from claimthinking.viz.exporter import render_standalone_html


def build_case(vault):
    payload = build_workspace_payload(vault, space_id="analyst-subscription", exclude_tlp_red=True,
                                      include_copilot_sessions=False, include_page_text=True)
    payload["home_replay"] = load_demo_replay(vault)
    if not payload["home_replay"].get("recorded_review"):
        raise ValueError("Commit the recorded review before building the offline case.")
    payload["start_view"] = "case"
    payload["vault_root"] = "Demo Freight"
    git = payload["project_status"]["git"]
    git["dirty_files"] = []
    git["branches"] = []
    return render_standalone_html(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build/Claimthinking-Demo.html"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        html = build_case(copy_committed_vault(Path(tmp)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(args.out)
