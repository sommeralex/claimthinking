"""Command-line interface for Claimthinking."""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from .benchmark import generate_frontier_benchmark_prompt, list_ollama_models, run_live_ollama_benchmark
from .collab import check_access_mode_policy, detect_runtime_environment, load_agent_audit, record_agent_event
from .dms import build_dms_manifest, ingest_document_to_vault, parse_tlp
from .example_project import UPLOAD_CONFIRM_MESSAGE, copy_example_project, is_example_project
from .graph import load_vault
from .linter import lint_vault
from . import mcp_access
from .mcp_server import run_stdio_server
from .models import TLPLevel
from .radar import evaluate_potential_radar
from .corpus import open_index
from .server import build_workspace_payload, serve_vault
from .viz.exporter import render_standalone_html


LOOPBACK_NAMES = {"localhost"}
ALLOW_NETWORK_ENV = "CLAIMTHINKING_ALLOW_NETWORK"


def _default_vault_path() -> Path:
    """The researcher's own folder, outside the program folder.

    Never the example project inside the repository: documents uploaded there would sit in a Git
    working tree, one `git add -A` away from a public repository. Open the example explicitly with
    `--vault examples/exoplanet_vault`.
    """
    env = os.environ.get("CLAIMTHINKING_VAULT", "").strip()
    return Path(env).expanduser() if env else Path.home() / "Claimthinking"


def _create_vault_skeleton(target: Path) -> None:
    for folder in ("papers", "claims", "hypotheses", "concepts", "radar"):
        (target / folder).mkdir(parents=True, exist_ok=True)
    maxims = target / "maxims.md"
    if not maxims.exists():
        maxims.write_text(
            "---\ntlp: \"TLP:RED\"\n---\n\n# Methodological Maxims\n\n- Experimental observations outweigh uncalibrated simulations.\n- Measurements without uncertainties count as weak.\n",
            encoding="utf-8",
        )


def _is_loopback(host: str) -> bool:
    if host.strip().lower() in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claimthinking",
        description="Claimthinking — Local-First Epistemic Research & Hypothesis Verification Workbench",
    )
    parser.add_argument(
        "--vault",
        type=Path,
        default=_default_vault_path(),
        help="Path to plain-text research vault directory",
    )
    parser.add_argument(
        "--user",
        default="",
        help="Active researcher identifier for prompt & audit attribution",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize a new research vault with standard folders")
    p_init.add_argument("target", type=Path, help="Target directory for the new vault")
    p_init.add_argument("--with-demo", action="store_true", help="Copy demo exoplanet vault")

    p_ingest = sub.add_parser("ingest", help="Ingest a PDF, LaTeX, or text file into the DMS vault")
    p_ingest.add_argument("source", type=Path)
    p_ingest.add_argument("--id", required=True, help="Citation key (e.g., smith2026)")
    p_ingest.add_argument("--title", required=True)
    p_ingest.add_argument("--authors", nargs="+", default=["Unknown"])
    p_ingest.add_argument("--year", type=int, default=2026)
    p_ingest.add_argument("--tlp", default="TLP:RED", help="who may read it: TLP:RED (private, the default), TLP:AMBER, TLP:GREEN or TLP:CLEAR (public)")
    p_ingest.add_argument(
        "--into-example",
        action="store_true",
        help="Confirm that the file may be stored in the example project inside the program folder",
    )

    p_search = sub.add_parser("search", help="Run evidence-backed dual-track search")
    p_search.add_argument("query")
    p_search.add_argument("--include-candidates", action="store_true")

    sub.add_parser("lint", help="Run deterministic Knowledge Linter checks")
    p_ach = sub.add_parser("ach", help="Evaluate Analysis of Competing Hypotheses (ACH) matrix")
    p_ach.add_argument("--group", default=None)

    p_bench = sub.add_parser("bench", help="List local Ollama models, run live epistemic benchmark, or emit Frontier prompt")
    p_bench.add_argument("--model", default=None, help="Ollama model tag to benchmark live (e.g. qwen4:35b-a3b)")
    p_bench.add_argument("--frontier-prompt", action="store_true", help="Print terminal prompt for active Frontier IDE model")

    sub.add_parser("radar", help="Evaluate Potential Radar open research opportunities")
    sub.add_parser("dms", help="Print ISO 15489 / Dublin Core DMS inventory manifest")

    p_export = sub.add_parser("export-html", help="Export standalone single-file HTML Visualization Studio")
    p_export.add_argument("--out", type=Path, default=Path("claimthinking-snapshot.html"))
    p_export.add_argument(
        "--exclude-tlp-red",
        action="store_true",
        help="Strip TLP:RED confidential papers, claims, and hypotheses before public export",
    )

    p_serve = sub.add_parser("serve", help="Start live Visualization Studio HTTP server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)

    sub.add_parser("mcp", help="Run Claimthinking MCP Server over stdio (JSON-RPC 2.0)")
    p_acc = sub.add_parser("mcp-access", help="Show or change what programs connected over MCP may read (default: public items only)")
    p_acc.add_argument("--allow", metavar="PROGRAM", default="", help="Allow this program more than public items")
    p_acc.add_argument("--up-to", default="", help="TLP:GREEN, TLP:AMBER or TLP:RED")
    p_acc.add_argument("--place", default="", help="Where the AI of this program runs, e.g. 'this computer' or the provider")
    p_acc.add_argument("--revoke", metavar="PROGRAM", default="", help="Back to public items only")
    p_acc.add_argument("--researcher", default="")

    p_collab = sub.add_parser("collab", help="Inspect runtime OS/Docker info, policy check, and researcher prompt audit log")
    p_collab.add_argument("--log-prompt", default=None, help="Log a standardized attributed prompt summary")
    p_collab.add_argument("--access-mode", default="local_ollama_cluster")
    p_collab.add_argument("--tlp", default="TLP:CLEAR")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        target: Path = args.target
        if args.with_demo:
            try:
                copy_example_project(target)
            except FileNotFoundError as exc:
                print(str(exc), file=sys.stderr)
                return 2
        else:
            _create_vault_skeleton(target)
        print(json.dumps({"initialized": str(target)}))
        return 0

    if args.command == "ingest":
        if is_example_project(args.vault) and not args.into_example:
            print(f"{UPLOAD_CONFIRM_MESSAGE} To confirm, add --into-example.", file=sys.stderr)
            return 2
        doc = ingest_document_to_vault(
            vault_dir=args.vault,
            citation_key=args.id,
            title=args.title,
            authors=args.authors,
            year=args.year,
            source_path=args.source,
            tlp=parse_tlp(args.tlp),
        )
        print(json.dumps({"ingested": doc.id, "pages": len(doc.pages), "sha256": doc.sha256, "tlp": doc.tlp.value}, indent=2))
        return 0

    if args.command == "search":
        vault = load_vault(args.vault)
        idx = open_index(args.vault)
        idx.sync(list(vault.papers.values()), list(vault.claims.values()))
        res = idx.search(args.query, include_candidates=args.include_candidates, maxims=vault.maxims)
        print(json.dumps({
            "query": res.query,
            "found": res.found,
            "message": res.message,
            "evidenced_hits": [asdict(h) for h in res.evidenced_hits],
            "unverified_hits": [asdict(h) for h in res.unverified_hits],
            "synthesis": res.synthesis,
            "method": res.method,
        }, indent=2))
        return 0

    if args.command == "lint":
        vault = load_vault(args.vault)
        report = lint_vault(vault)
        print(json.dumps(report, indent=2))
        return 0 if report["healthy"] else 1

    if args.command == "ach":
        vault = load_vault(args.vault)
        print(json.dumps(vault.get_ach_matrix(group=args.group), indent=2))
        return 0

    if args.command == "bench":
        if args.frontier_prompt:
            print(generate_frontier_benchmark_prompt())
        elif args.model:
            report = run_live_ollama_benchmark(
                model=args.model,
                save_dir=args.vault / ".claimthinking" / "benchmarks",
            )
            print(json.dumps(report, indent=2))
        else:
            print(json.dumps({"ollama_models": list_ollama_models()}, indent=2))
        return 0

    if args.command == "radar":
        vault = load_vault(args.vault)
        print(json.dumps(evaluate_potential_radar(vault), indent=2))
        return 0

    if args.command == "dms":
        vault = load_vault(args.vault)
        print(json.dumps(build_dms_manifest(list(vault.papers.values())), indent=2))
        return 0

    if args.command == "export-html":
        html = render_standalone_html(
            build_workspace_payload(
                args.vault, exclude_tlp_red=bool(args.exclude_tlp_red), include_copilot_sessions=False, include_page_text=True
            )
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(html, encoding="utf-8")
        print(json.dumps({"exported_html": str(args.out), "bytes": len(html), "exclude_tlp_red": bool(args.exclude_tlp_red)}))
        return 0

    if args.command == "serve":
        # The studio has no sign-in yet (CT-B14): reachable from other machines, it would show
        # private (TLP:RED) items to anyone on the network. Containers opt in explicitly and
        # publish the port on the host's loopback only (docker-compose.yml).
        if not _is_loopback(args.host) and os.environ.get(ALLOW_NETWORK_ENV) != "1":
            print(
                f"Refusing to listen on {args.host}: the studio has no sign-in yet, so everyone on the "
                "network could read your private items. Use the default 127.0.0.1 and reach a server "
                f"through an SSH tunnel (see docs/DEPLOYMENT.md), or set {ALLOW_NETWORK_ENV}=1 only "
                "inside a container whose port is published on 127.0.0.1.",
                file=sys.stderr,
            )
            return 2
        vault: Path = args.vault
        if not vault.exists() or not any(vault.iterdir()):
            _create_vault_skeleton(vault)
            print(f"Created a new, empty research folder: {vault}", file=sys.stderr)
        if is_example_project(vault):
            print(
                f"Note: {vault} is an example project inside the program folder. Documents you upload "
                "here end up in the Git working tree; never commit them. Start without --vault to "
                "use your own folder.",
                file=sys.stderr,
            )
        serve_vault(vault, host=args.host, port=args.port)
        return 0

    if args.command == "mcp":
        run_stdio_server(args.vault)
        return 0

    if args.command == "mcp-access":
        try:
            if args.revoke:
                mcp_access.revoke(args.vault, args.revoke, args.researcher)
            if args.allow:
                mcp_access.allow(args.vault, args.allow, args.up_to.strip().upper(), args.place, args.researcher)
        except mcp_access.AccessInputError as exc:
            print(exc, file=sys.stderr)
            return 2
        print(json.dumps(mcp_access.list_access(args.vault), indent=2, ensure_ascii=False))
        return 0

    if args.command == "collab":
        env_info = detect_runtime_environment()
        out_payload = {"runtime_env": env_info}
        if args.log_prompt:
            tlp_lvl = parse_tlp(args.tlp, TLPLevel.CLEAR)
            policy = check_access_mode_policy(args.access_mode, tlp_lvl)
            ev = record_agent_event(
                vault_dir=args.vault,
                researcher=args.user or env_info["default_user"],
                action="cli_prompt",
                prompt_summary=args.log_prompt,
                agent_client="cli",
                model_id="ollama:qwen4:35b-a3b",
                access_mode=args.access_mode,
                tlp=tlp_lvl.value,
                verified_outcome="allowed" if policy["allowed"] else "policy_blocked",
            )
            out_payload["policy"] = policy
            out_payload["logged_event"] = asdict(ev)
        out_payload["audit"] = load_agent_audit(args.vault)
        print(json.dumps(out_payload, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
