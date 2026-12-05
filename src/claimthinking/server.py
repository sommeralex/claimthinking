"""Local HTTP API and Visualization Studio Server for Claimthinking."""

from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import threading
import urllib.parse
from dataclasses import asdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from .agents import (
    build_model_self_awareness,
    create_safe_feature_branch_proposal,
    run_maxim_counter_probe,
)
from .benchmark import (
    BenchmarkCancelledError,
    evaluate_and_save_external_run,
    generate_frontier_benchmark_prompt,
    get_benchmark_suite,
    get_reference_model_profiles,
    get_researcher_decision_guide,
    list_ollama_models,
    load_saved_benchmarks,
    merge_saved_benchmarks,
    run_live_ollama_benchmark,
    run_single_benchmark_case,
    save_benchmark_report,
)
from .collab import (
    add_whiteboard_note,
    check_access_mode_policy,
    detect_runtime_environment,
    load_agent_audit,
    load_whiteboard_notes,
    record_agent_event,
)
from .dms import (
    build_dms_manifest,
    export_bibtex,
    export_csl_json,
    export_ris,
    ingest_document_to_vault,
    parse_bibtex_entries,
    parse_tlp,
)
from .graph import ResearchVault, load_vault
from .inbox import complete_inbox_task, create_inbox_task, list_inbox_tasks
from .linter import export_shacl_shapes_ttl, lint_vault
from .models import PageText, TLPLevel, VerificationStatus
from .project_status import find_repo_root, get_project_status_payload
from .radar import evaluate_potential_radar
from .search import SearchIndex
from .stores import get_store_capabilities
from .thematic import build_thematic_links, propose_claims_with_local_ollama
from .utils import dump_frontmatter, parse_frontmatter
from .viz.exporter import render_standalone_html

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


_UI_DIR = Path(__file__).parent / "viz" / "ui"
_BENCH_CANCEL_LOCK = threading.Lock()
_BENCH_CANCEL_EVENTS: Dict[str, threading.Event] = {}


def _build_benchmarks_payload(vault_dir: Path) -> Dict[str, Any]:
    saved_runs = merge_saved_benchmarks(
        vault_dir / "benchmarks",
        vault_dir / ".claimthinking" / "benchmarks",
    )
    ref_profiles = get_reference_model_profiles()
    return {
        "suite_cases": [
            {"id": c.id, "title": c.title, "dimension": c.dimension}
            for c in get_benchmark_suite()
        ],
        "reference_profiles": ref_profiles,
        "saved_local_runs": saved_runs,
        "ollama_models": list_ollama_models(),
        "frontier_prompt": generate_frontier_benchmark_prompt(),
        "researcher_guide": get_researcher_decision_guide(saved_runs),
        "self_awareness": build_model_self_awareness("qwen4:35b-a3b", saved_runs, ref_profiles, TLPLevel.CLEAR),
    }


def build_workspace_payload(vault_dir: Path, exclude_tlp_red: bool = False) -> Dict[str, Any]:
    """Assemble the full deterministic workspace state JSON for the Visualization Studio."""
    vault: ResearchVault = load_vault(vault_dir)
    if exclude_tlp_red:
        vault.papers = {k: v for k, v in vault.papers.items() if v.tlp != TLPLevel.RED}
        vault.claims = {
            k: v
            for k, v in vault.claims.items()
            if v.tlp != TLPLevel.RED and (not v.source or v.source in vault.papers)
        }
        vault.hypotheses = {k: v for k, v in vault.hypotheses.items() if v.tlp != TLPLevel.RED}
        from .graph import _build_graph_topology
        _build_graph_topology(vault)

    linter = lint_vault(vault)
    ach = vault.get_ach_matrix()
    timeline = vault.get_chronological_timeline()
    radar = evaluate_potential_radar(vault)
    papers_list = list(vault.papers.values())

    neighborhoods = {
        hid: vault.get_hypothesis_neighborhood(hid) for hid in sorted(vault.hypotheses)
    }

    claims_payload = []
    for cid in sorted(vault.claims):
        c = vault.claims[cid]
        verified = (
            c.verification is not None
            and c.verification.status == VerificationStatus.VERIFIED
        )
        claims_payload.append(
            {
                "id": c.id,
                "title": c.title,
                "source": c.source,
                "page": c.page,
                "quote": c.quote,
                "statement": c.statement,
                "kind": c.kind,
                "status": c.status.value,
                "tlp": c.tlp.value,
                "supports": c.supports,
                "contradicts": c.contradicts,
                "quantity": c.quantity,
                "value": c.value,
                "uncertainty": c.uncertainty,
                "unit": c.unit,
                "verified": verified,
                "verification_status": (
                    c.verification.status.value if c.verification else "unverified"
                ),
                "verification_reason": c.verification.reason if c.verification else "",
            }
        )

    hypotheses_payload = []
    for hid in sorted(vault.hypotheses):
        h = vault.hypotheses[hid]
        eff_status = h.status.value if h.counter_evidence_checked else "untested"
        hypotheses_payload.append(
            {
                "id": h.id,
                "title": h.title,
                "statement": h.statement,
                "status": eff_status,
                "declared_status": h.status.value,
                "tlp": h.tlp.value,
                "falsification_criterion": h.falsification_criterion,
                "counter_evidence_checked": h.counter_evidence_checked,
                "competing_group": h.competing_group,
                "toulmin": asdict(h.toulmin),
            }
        )

    papers_payload = [
        {
            "id": p.id,
            "title": p.title,
            "authors": p.authors,
            "year": p.year,
            "venue": p.venue,
            "doi": p.doi,
            "arxiv_id": p.arxiv_id,
            "tlp": p.tlp.value,
            "abstract": p.abstract,
            "sha256": p.sha256,
            "pages": [{"page": pg.page, "text": pg.text} for pg in p.pages],
        }
        for p in sorted(papers_list, key=lambda x: x.id)
    ]

    return {
        "vault_root": str(vault_dir),
        "maxims": vault.maxims,
        "papers": papers_payload,
        "claims": claims_payload,
        "hypotheses": hypotheses_payload,
        "concepts": list(vault.concepts.values()),
        "graph": vault.to_graph_payload(),
        "neighborhoods": neighborhoods,
        "timeline": timeline,
        "ach": ach,
        "linter": linter,
        "shacl_ttl": export_shacl_shapes_ttl(),
        "dms_manifest": build_dms_manifest(papers_list),
        "dms_exports": {
            "bibtex": export_bibtex(papers_list),
            "csl_json": export_csl_json(papers_list),
            "ris": export_ris(papers_list),
        },
        "radar": radar,
        "benchmarks": _build_benchmarks_payload(vault_dir),
        "runtime_env": detect_runtime_environment(),
        "collab_audit": load_agent_audit(vault_dir, limit=40),
        "whiteboard": load_whiteboard_notes(vault_dir),
        "store_capabilities": get_store_capabilities(vault_dir),
        "thematic_links": build_thematic_links(vault),
        "mcp_inbox": list_inbox_tasks(vault_dir),
        "project_status": get_project_status_payload(vault_dir),
    }


def make_handler(vault_dir: Path):
    """Build a request handler bound to `vault_dir`."""

    class ClaimthinkingHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # Keep CLI stdout quiet during server runs

        def _send_bytes(self, code: int, body: bytes, content_type: str, extra_headers: Optional[Dict[str, str]] = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, code: int, data: Any) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_bytes(code, raw, "application/json; charset=utf-8")

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                self._send_bytes(200, (_UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
                return
            if path == "/styles.css":
                self._send_bytes(200, (_UI_DIR / "styles.css").read_bytes(), "text/css; charset=utf-8")
                return
            if path == "/app.js":
                self._send_bytes(200, (_UI_DIR / "app.js").read_bytes(), "application/javascript; charset=utf-8")
                return
            if path == "/logo.svg":
                self._send_bytes(200, (_UI_DIR / "logo.svg").read_bytes(), "image/svg+xml; charset=utf-8")
                return

            if path == "/api/workspace":
                self._send_json(200, build_workspace_payload(vault_dir))
                return

            if path == "/api/search":
                q = (qs.get("q") or [""])[0]
                probe = (qs.get("probe") or ["0"])[0] == "1"
                user = (qs.get("user") or [self.headers.get("X-Claimthinking-User") or ""])[0]
                vault = load_vault(vault_dir)
                idx = SearchIndex(vault_dir / ".claimthinking" / "index.sqlite")
                idx.rebuild(list(vault.papers.values()), list(vault.claims.values()))
                s_res = idx.search(q, maxims=vault.maxims)
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="search_evidence",
                    prompt_summary=q,
                    agent_client="web-ui",
                    model_id="deterministic-fts5",
                    verified_outcome="found" if s_res.found else "no_hits",
                )
                out: Dict[str, Any] = {
                    "search": {
                        "query": s_res.query,
                        "found": s_res.found,
                        "message": s_res.message,
                        "evidenced_hits": [asdict(h) for h in s_res.evidenced_hits],
                        "unverified_hits": [asdict(h) for h in s_res.unverified_hits],
                        "synthesis": s_res.synthesis,
                        "maxims_applied": s_res.maxims_applied,
                    }
                }
                if probe:
                    out["counter_probe"] = run_maxim_counter_probe(q, vault.maxims, idx.search)
                out["collab_audit"] = load_agent_audit(vault_dir, limit=40)
                self._send_json(200, out)
                return

            if path == "/api/collab/audit":
                self._send_json(200, load_agent_audit(vault_dir, limit=80))
                return

            if path == "/api/collab/notes":
                self._send_json(200, {"notes": load_whiteboard_notes(vault_dir)})
                return

            if path == "/api/inbox":
                self._send_json(200, {"tasks": list_inbox_tasks(vault_dir)})
                return

            if path == "/api/project":
                self._send_json(200, get_project_status_payload(vault_dir))
                return

            if path == "/api/docs/updated-guide.pdf":
                repo_root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
                pdf_path = (repo_root / "docs" / "assets" / "claimthinking-updated-guide-en.pdf") if repo_root else None
                if not pdf_path or not pdf_path.exists():
                    self._send_json(404, {"error": "Updated English guide PDF not found."})
                    return
                self._send_bytes(
                    200,
                    pdf_path.read_bytes(),
                    "application/pdf",
                    {"Content-Disposition": 'inline; filename="claimthinking-updated-guide-en.pdf"'},
                )
                return

            if path == "/api/export/html":
                html = render_standalone_html(build_workspace_payload(vault_dir))
                self._send_bytes(
                    200,
                    html.encode("utf-8"),
                    "text/html; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="claimthinking-snapshot.html"'},
                )
                return

            self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON body"})
                return

            if parsed.path == "/api/benchmarks/run":
                model = str(body.get("model") or "qwen4:35b-a3b")
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                try:
                    report = run_live_ollama_benchmark(
                        model=model,
                        save_dir=vault_dir / ".claimthinking" / "benchmarks",
                    )
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=user,
                        action="benchmark_run",
                        prompt_summary=f"Epistemic benchmark suite on {model}",
                        agent_client="web-ui",
                        model_id=f"ollama:{model}",
                        verified_outcome=f"{report['passed_cases']}/{report['total_cases']}",
                    )
                    self._send_json(200, report)
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if parsed.path == "/api/benchmarks/run-case":
                model = str(body.get("model") or "qwen4:35b-a3b")
                case_id = str(body.get("case_id") or "")
                job_id = str(body.get("job_id") or "default")
                with _BENCH_CANCEL_LOCK:
                    cancel_ev = _BENCH_CANCEL_EVENTS.setdefault(job_id, threading.Event())
                if cancel_ev.is_set():
                    self._send_json(499, {"cancelled": True, "case_id": case_id})
                    return
                try:
                    result = run_single_benchmark_case(
                        model=model,
                        case_id=case_id,
                        cancel_event=cancel_ev,
                    )
                    self._send_json(200, result)
                except BenchmarkCancelledError:
                    self._send_json(499, {"cancelled": True, "case_id": case_id})
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if parsed.path == "/api/benchmarks/cancel":
                job_id = str(body.get("job_id") or "default")
                with _BENCH_CANCEL_LOCK:
                    ev = _BENCH_CANCEL_EVENTS.setdefault(job_id, threading.Event())
                    ev.set()
                self._send_json(200, {"cancelled": True, "job_id": job_id})
                return

            if parsed.path == "/api/benchmarks/save":
                report = body.get("report")
                if not isinstance(report, dict) or not report.get("model"):
                    self._send_json(400, {"error": "Invalid benchmark report"})
                    return
                save_benchmark_report(report, vault_dir / ".claimthinking" / "benchmarks")
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="benchmark_run",
                    prompt_summary=f"Live incremental benchmark on {report['model']}",
                    agent_client="web-ui",
                    model_id=f"ollama:{report['model']}",
                    verified_outcome=f"{report.get('passed_cases')}/{report.get('total_cases')}",
                )
                self._send_json(200, {"saved": True})
                return

            if parsed.path == "/api/benchmarks/submit-external":
                model_label = str(body.get("model") or body.get("model_label") or "").strip()
                responses_raw = body.get("responses")
                if not model_label or not isinstance(responses_raw, dict) or not responses_raw:
                    self._send_json(
                        400,
                        {"error": "Provide 'model' and non-empty 'responses' mapping case_id -> response."},
                    )
                    return
                responses_by_id = {str(k): str(v) for k, v in responses_raw.items()}
                origin = str(body.get("origin") or "measured_frontier_run")
                agent_client = str(body.get("agent_client") or "mcp-agent")
                notes = str(body.get("notes") or "")
                report = evaluate_and_save_external_run(
                    model_label=model_label,
                    responses_by_id=responses_by_id,
                    origin=origin,
                    agent_client=agent_client,
                    save_dir=vault_dir / ".claimthinking" / "benchmarks",
                    notes=notes,
                )
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="frontier_benchmark_submit",
                    prompt_summary=f"External/frontier benchmark submitted by {model_label}",
                    agent_client=agent_client,
                    model_id=model_label,
                    verified_outcome=f"{report.get('passed_cases')}/{report.get('total_cases')}",
                )
                self._send_json(
                    200,
                    {
                        "saved": True,
                        "report": report,
                        "saved_local_runs": merge_saved_benchmarks(
                            vault_dir / "benchmarks",
                            vault_dir / ".claimthinking" / "benchmarks",
                        ),
                    },
                )
                return

            if parsed.path == "/api/collab/event":
                tlp_lvl = parse_tlp(body.get("tlp"), TLPLevel.CLEAR)
                access_mode = str(body.get("access_mode") or "local_ollama_cluster")
                policy = check_access_mode_policy(access_mode, tlp_lvl)
                ev = record_agent_event(
                    vault_dir=vault_dir,
                    researcher=str(body.get("researcher") or ""),
                    action=str(body.get("action") or "prompt"),
                    prompt_summary=str(body.get("prompt_summary") or ""),
                    agent_client=str(body.get("agent_client") or "web-ui"),
                    model_id=str(body.get("model_id") or "ollama:qwen4:35b-a3b"),
                    access_mode=access_mode,
                    tlp=tlp_lvl.value,
                    estimated_tokens=int(body.get("estimated_tokens") or 0),
                    estimated_cost_eur=float(body.get("estimated_cost_eur") or 0.0),
                    verified_outcome="allowed" if policy["allowed"] else "policy_blocked",
                )
                self._send_json(200, {"event": asdict(ev), "policy": policy, "audit": load_agent_audit(vault_dir, limit=40)})
                return

            if parsed.path == "/api/collab/notes":
                text = str(body.get("text") or "").strip()
                if not text:
                    self._send_json(400, {"error": "Note text must not be empty"})
                    return
                note = add_whiteboard_note(
                    vault_dir=vault_dir,
                    researcher=str(body.get("researcher") or ""),
                    target_id=str(body.get("target_id") or "general"),
                    note_type=str(body.get("note_type") or "observation"),
                    text=text,
                )
                self._send_json(200, {"note": note, "notes": load_whiteboard_notes(vault_dir)})
                return

            if parsed.path == "/api/ingest/upload":
                files = body.get("files") or []
                if not files:
                    self._send_json(400, {"error": "No files supplied"})
                    return
                tlp_lvl = parse_tlp(body.get("tlp"), TLPLevel.RED)
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                ingested_ids: List[str] = []

                with tempfile.TemporaryDirectory(prefix="ct_upload_") as tmpdir:
                    for item in files:
                        fname = Path(str(item.get("filename") or "document.txt")).name
                        suffix = Path(fname).suffix.lower()
                        raw_bytes: bytes
                        if item.get("content_base64"):
                            raw_bytes = base64.b64decode(item["content_base64"])
                        else:
                            raw_bytes = str(item.get("text") or "").encode("utf-8")

                        if suffix == ".bib":
                            entries = parse_bibtex_entries(raw_bytes.decode("utf-8", errors="replace"))
                            for ent in entries:
                                ck = re.sub(r"[^a-zA-Z0-9_-]", "", str(ent.get("id") or "ref"))
                                doc = ingest_document_to_vault(
                                    vault_dir=vault_dir,
                                    citation_key=ck,
                                    title=str(ent.get("title") or ck),
                                    authors=ent.get("authors") or ["Unknown"],
                                    year=int(ent.get("year") or 2026),
                                    pages=[PageText(page=1, text=str(ent.get("abstract") or ent.get("title") or ck))],
                                    venue=str(ent.get("journal") or ""),
                                    doi=str(ent.get("doi") or ""),
                                    tlp=tlp_lvl,
                                    abstract=str(ent.get("abstract") or ""),
                                )
                                ingested_ids.append(doc.id)
                            continue

                        tmp_path = Path(tmpdir) / fname
                        tmp_path.write_bytes(raw_bytes)
                        stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(fname).stem).lower()[:32] or "doc"
                        doc = ingest_document_to_vault(
                            vault_dir=vault_dir,
                            citation_key=str(item.get("citation_key") or stem),
                            title=str(item.get("title") or Path(fname).stem.replace("_", " ").title()),
                            authors=item.get("authors") or [user or "Researcher Upload"],
                            year=int(item.get("year") or 2026),
                            source_path=tmp_path,
                            tlp=tlp_lvl,
                        )
                        ingested_ids.append(doc.id)

                vault = load_vault(vault_dir)
                idx = SearchIndex(vault_dir / ".claimthinking" / "index.sqlite")
                idx.rebuild(list(vault.papers.values()), list(vault.claims.values()))
                thematic = build_thematic_links(vault)
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="multi_doc_upload",
                    prompt_summary=f"Ingested {len(ingested_ids)} file(s): {', '.join(ingested_ids)}",
                    agent_client="web-ui",
                    model_id="dms-ingestion",
                    tlp=tlp_lvl.value,
                )
                self._send_json(
                    200,
                    {
                        "ingested_ids": ingested_ids,
                        "thematic_links": thematic,
                        "workspace": build_workspace_payload(vault_dir),
                    },
                )
                return

            if parsed.path == "/api/graph/auto-link":
                vault = load_vault(vault_dir)
                use_emb = bool(body.get("use_ollama_embeddings", False))
                thematic = build_thematic_links(vault, use_ollama_embeddings=use_emb)
                llm_proposals = None
                if body.get("propose_with_ollama") and body.get("paper_id"):
                    try:
                        llm_proposals = propose_claims_with_local_ollama(
                            vault=vault,
                            paper_id=str(body["paper_id"]),
                            model=str(body.get("model") or "qwen4:35b-a3b"),
                            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
                        )
                    except Exception as exc:
                        llm_proposals = {"error": str(exc)}
                self._send_json(200, {"thematic_links": thematic, "llm_proposals": llm_proposals})
                return

            if parsed.path == "/api/claims/status":
                cid = str(body.get("claim_id") or "")
                new_status = str(body.get("status") or "").lower()
                if new_status not in ("approved", "rejected", "candidate"):
                    self._send_json(400, {"error": "Invalid claim status"})
                    return
                vault = load_vault(vault_dir)
                claim = vault.claims.get(cid)
                if claim is None or not claim.file_path:
                    self._send_json(404, {"error": f"Unknown claim: {cid}"})
                    return
                cpath = Path(claim.file_path)
                meta, cbody = parse_frontmatter(cpath.read_text(encoding="utf-8"))
                meta["status"] = new_status
                user = str(body.get("researcher") or "researcher")
                if new_status == "approved":
                    meta["approved_by"] = user
                    meta["approved_at"] = datetime.now(timezone.utc).isoformat()
                cpath.write_text(dump_frontmatter(meta, cbody), encoding="utf-8")
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action=f"claim_{new_status}",
                    prompt_summary=f"Set claim {cid} status -> {new_status}",
                    agent_client="web-ui",
                    model_id="human-reviewer",
                    tlp=claim.tlp.value,
                )
                self._send_json(200, {"claim_id": cid, "status": new_status, "workspace": build_workspace_payload(vault_dir)})
                return

            if parsed.path == "/api/inbox":
                try:
                    task = create_inbox_task(
                        vault_dir=vault_dir,
                        title=str(body.get("title") or "Epistemic Research Task"),
                        task_type=str(body.get("task_type") or "counter_evidence"),
                        prompt=str(body.get("prompt") or ""),
                        execution_mode=str(body.get("execution_mode") or "mcp_subscription_handoff"),
                        tlp=str(body.get("tlp") or "TLP:CLEAR"),
                        target_id=str(body.get("target_id") or ""),
                        created_by=str(body.get("researcher") or "researcher"),
                    )
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                    return
                self._send_json(200, {"task": task, "tasks": list_inbox_tasks(vault_dir)})
                return

            if parsed.path == "/api/inbox/run-local":
                if requests is None:
                    self._send_json(500, {"error": "requests library required"})
                    return
                tid = str(body.get("task_id") or "")
                model = str(body.get("model") or "qwen4:35b-a3b")
                tasks = list_inbox_tasks(vault_dir)
                target_task = next((t for t in tasks if t["id"] == tid), None)
                if target_task is None:
                    self._send_json(404, {"error": f"Task not found: {tid}"})
                    return
                endpoint = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
                try:
                    resp = requests.post(
                        f"{endpoint}/api/chat",
                        json={
                            "model": model,
                            "stream": False,
                            "think": False,
                            "options": {"temperature": 0.1, "num_predict": 512},
                            "messages": [
                                {"role": "system", "content": "You are Claimthinking's local epistemic research assistant. Cite exact evidence and highlight counter-evidence."},
                                {"role": "user", "content": target_task["prompt"]},
                            ],
                        },
                        timeout=90,
                    )
                    resp.raise_for_status()
                    out_txt = (resp.json().get("message") or {}).get("content") or ""
                    done = complete_inbox_task(
                        vault_dir=vault_dir,
                        task_id=tid,
                        result_text=out_txt,
                        completed_by=f"ollama:{model}",
                        citations_verified=False,
                    )
                    self._send_json(200, {"task": done, "tasks": list_inbox_tasks(vault_dir)})
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if parsed.path == "/api/assistant/chat":
                message = str(body.get("message") or "").strip()
                if not message:
                    self._send_json(400, {"error": "Message must not be empty."})
                    return
                mode = str(body.get("mode") or "reflect")
                model = str(body.get("model") or "qwen4:35b-a3b")
                target_type = str(body.get("target_type") or "")
                target_id = str(body.get("target_id") or "")
                target_page = body.get("page")

                vault = load_vault(vault_dir)
                context_parts: List[str] = []
                tlp_lvl = TLPLevel.CLEAR

                if target_type == "paper" and target_id in vault.papers:
                    p = vault.papers[target_id]
                    tlp_lvl = p.tlp
                    context_parts.append(f"Paper {p.id}: {p.title} ({p.year}, {p.tlp.value})")
                    pg_num = int(target_page) if target_page else 1
                    pg = next((x for x in p.pages if x.page == pg_num), p.pages[0] if p.pages else None)
                    if pg:
                        context_parts.append(f"Page {pg.page} excerpt:\n{pg.text[:2500]}")
                    linked = [c for c in vault.claims.values() if c.source == p.id]
                    if linked:
                        context_parts.append(
                            "Existing claims on this paper: "
                            + "; ".join(f"{c.id} (p.{c.page}, {c.status.value}): {c.statement}" for c in linked[:6])
                        )
                elif target_type == "hypothesis" and target_id in vault.hypotheses:
                    h = vault.hypotheses[target_id]
                    tlp_lvl = h.tlp
                    context_parts.append(
                        f"Hypothesis {h.id} ({h.status.value}, {h.tlp.value}): {h.title}\n"
                        f"Statement: {h.statement}\nFalsification criterion: {h.falsification_criterion}"
                    )
                elif target_type == "claim" and target_id in vault.claims:
                    c = vault.claims[target_id]
                    tlp_lvl = c.tlp
                    context_parts.append(
                        f"Claim {c.id} ({c.source} p.{c.page}, {c.tlp.value}): {c.statement}\nQuote: {c.quote}"
                    )

                saved_runs = merge_saved_benchmarks(
                    vault_dir / "benchmarks", vault_dir / ".claimthinking" / "benchmarks"
                )
                awareness = build_model_self_awareness(
                    model_name=model,
                    saved_runs=saved_runs,
                    reference_profiles=get_reference_model_profiles(),
                    tlp=tlp_lvl,
                )

                feature_gap_detected = mode == "feature_gap" or any(
                    kw in message.lower()
                    for kw in (
                        "new feature",
                        "add feature",
                        "feature request",
                        "missing unit",
                        "connector",
                        "plugin",
                        "funktion",
                        "neue funktion",
                    )
                )

                user_prompt = (
                    (f"FOCUSED WORKSPACE CONTEXT:\n{chr(10).join(context_parts)}\n\n" if context_parts else "")
                    + f"MODE: {mode}\nRESEARCHER REQUEST: {message}"
                )

                reply_text = ""
                source_mode = "deterministic_offline_advisor"
                if requests is not None and mode != "offline_only":
                    endpoint = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
                    try:
                        resp = requests.post(
                            f"{endpoint}/api/chat",
                            json={
                                "model": model,
                                "stream": False,
                                "think": False,
                                "options": {"temperature": 0.15, "num_predict": 500},
                                "messages": [
                                    {"role": "system", "content": awareness["system_instruction"]},
                                    {"role": "user", "content": user_prompt},
                                ],
                            },
                            timeout=30,
                        )
                        resp.raise_for_status()
                        reply_text = ((resp.json().get("message") or {}).get("content") or "").strip()
                        if reply_text:
                            source_mode = f"ollama:{model}"
                    except Exception:
                        reply_text = ""

                if not reply_text:
                    reply_text = (
                        f"[Self-Aware Advisory · {model} ({awareness['measured_score_text']})]\n"
                        f"Routing guidance: {awareness['edge_vs_local_vs_frontier_advice']}\n\n"
                        + (f"Focused artifact context:\n{chr(10).join(context_parts[:2])}\n\n" if context_parts else "")
                        + (
                            "Tip: Start local Ollama (`ollama serve`) for interactive generation on TLP:RED documents, "
                            "or queue TLP:CLEAR tasks to your subscription MCP inbox."
                        )
                    )

                researcher = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=researcher,
                    action="copilot_assist",
                    prompt_summary=f"[{mode}] {message[:120]}",
                    agent_client="copilot-drawer",
                    model_id=source_mode,
                    tlp=tlp_lvl.value,
                    verified_outcome="feature_gap" if feature_gap_detected else "advised",
                )

                self._send_json(
                    200,
                    {
                        "source": source_mode,
                        "reply": reply_text,
                        "self_awareness": awareness,
                        "feature_gap_detected": feature_gap_detected,
                        "suggested_proposal_title": message[:72] if feature_gap_detected else "",
                    },
                )
                return

            if parsed.path == "/api/assistant/propose-feature":
                title = str(body.get("title") or "").strip()
                rationale = str(body.get("rationale") or "").strip()
                create_branch = bool(body.get("create_branch", False))
                detected_by = str(body.get("detected_by") or "local_copilot")
                target_modules = body.get("target_modules")
                if not title:
                    self._send_json(400, {"error": "Provide a non-empty feature proposal title."})
                    return
                repo_root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
                if repo_root is None:
                    self._send_json(500, {"error": "Repository root not found."})
                    return
                try:
                    out = create_safe_feature_branch_proposal(
                        repo_root=repo_root,
                        title=title,
                        rationale=rationale,
                        target_modules=target_modules if isinstance(target_modules, list) else None,
                        detected_by=detected_by,
                        create_branch=create_branch,
                    )
                    researcher = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=researcher,
                        action="propose_feature_branch",
                        prompt_summary=f"{out['branch']}: {title}",
                        agent_client="copilot-drawer",
                        model_id=detected_by,
                        verified_outcome="branch_created" if out["branch_created"] else "spec_preview",
                    )
                    self._send_json(200, out)
                except Exception as exc:
                    self._send_json(409, {"error": str(exc)})
                return

            self._send_json(404, {"error": f"Not found: {parsed.path}"})

    return ClaimthinkingHandler


def serve_vault(vault_dir: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Start the local HTTP Visualization Studio server."""
    server = ThreadingHTTPServer((host, port), make_handler(Path(vault_dir)))
    print(f"Claimthinking Visualization Studio serving vault '{vault_dir}' at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Claimthinking server.")
    finally:
        server.server_close()
