"""Local HTTP API and Visualization Studio Server for Claimthinking."""

from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import threading
import time
import traceback
import urllib.parse
from dataclasses import asdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .replay import load_demo_replay
from .ollama_http import accepts_local_key, current_key, ollama_request, set_local_key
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
    get_ollama_model_context_info,
    get_ollama_runtime_status,
    get_reference_model_profiles,
    get_researcher_decision_guide,
    list_ollama_models,
    load_saved_benchmarks,
    merge_saved_benchmarks,
    run_live_ollama_benchmark,
    run_single_benchmark_case,
    save_benchmark_report,
    warmup_ollama_model,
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
from .annotations import create_annotation, delete_annotation, load_annotations, update_annotation
from .doc_formats import describe_document_format
from .example_project import (
    EXAMPLE_VAULT,
    UPLOAD_CONFIRM_CODE,
    UPLOAD_CONFIRM_MESSAGE,
    is_example_project,
)
from .graph import ResearchVault, load_vault
from .hypothesis_provenance import list_versions, resolve_source_refs
from .hypotheses_mgr import (
    add_source_ref,
    remove_source_ref,
    analyze_hypothesis_consequences,
    save_claim_from_passage,
    save_hypothesis_markdown,
)
from .labels import label_missing, unlabelled_items
from .inbox import complete_inbox_task, create_inbox_task, list_inbox_tasks, task_levels
from .uploads import (
    MAX_REQUEST_BYTES,
    UploadRejected,
    attach_pdf_to_paper,
    check_upload,
    describe_existing,
    describe_ingested,
    find_document_by_hash,
    pages_without_text,
    unique_citation_key,
)
from .linter import export_shacl_shapes_ttl, lint_vault
from .methods import build_method_map
from .open_questions import find_open_questions, set_aside as set_question_aside
from .i18n import get_all_ui_packs
from .models import PageText, TLPLevel, VerificationStatus
from .project_status import find_repo_root, get_project_status_payload
from .radar import evaluate_potential_radar
from .search import SearchIndex
from .sessions import (
    append_turn_to_session,
    build_compaction_prompt,
    build_context_window_metrics,
    create_session,
    delete_session,
    estimate_tokens,
    list_sessions,
    load_session,
    eligible_history,
    select_history_within_budget,
)
from .spaces import PROJECT_TEMPLATES, create_space, list_spaces, load_space_vault, resolve_space_dir, set_space_lens
from .stores import get_store_capabilities
from .synthesis import SynthesisInputError, decide as decide_proposal, load_proposals, propose as propose_hypotheses
from . import mcp_access
from . import reviews as review_loop
from .decision_models import (
    case_migration,
    cba_store,
    game_theory,
    game_theory_store,
    governance,
    mcda_store,
    social_choice,
    social_choice_store,
    triage_playbooks,
)
from .ai_providers import CUT_OFF_NOTE, DEFAULT_LOCAL_MODEL, ModelCallFailed, ask_model, model_chat
from . import places
from .place_http import PlaceFailed, list_models
from .privacy import NO_PROJECT_CONTENT, ModelCallRefused, check_place, is_local_endpoint, strictest_tlp
from .processing_place import data_path
from .reply_quotes import check_reply_quotes
from .thematic import build_thematic_links, load_thematic_links, propose_claims_with_local_ollama
from .corpus import (
    MEANING_SECONDS_WHILE_WAITING,
    NOTHING_RETRIEVED,
    SourceSearchError,
    deep_search,
    open_index,
    retrieve_for_question,
    run_digests,
    run_index_sync,
    run_thematic,
)
from .digests import EXTRACTIVE_METHOD, digest_status, load_digests, page_fingerprint
from . import devmode
from .jobs import get_job_manager
from .utils import dump_frontmatter, parse_frontmatter, sha256_bytes
from .viz.exporter import render_standalone_html

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


_UI_DIR = Path(__file__).parent / "viz" / "ui"
_BENCH_CANCEL_LOCK = threading.Lock()
_BENCH_CANCEL_EVENTS: Dict[str, threading.Event] = {}


def _build_benchmarks_payload(vault_dir: Path, *, include_installed_models: bool) -> Dict[str, Any]:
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
        "ollama_models": list_ollama_models() if include_installed_models else [],
        "frontier_prompt": generate_frontier_benchmark_prompt(),
        "researcher_guide": get_researcher_decision_guide(saved_runs),
        "self_awareness": build_model_self_awareness("qwen4:35b-a3b", saved_runs, ref_profiles, TLPLevel.CLEAR),
    }


def _scrub_private_ids(text: str, private_ids: List[str]) -> str:
    """Shareable exports: free text that names a private (TLP:RED) document is withheld."""
    if text and any(pid and pid in text for pid in private_ids):
        return "(withheld: mentions a private document)"
    return text


# Largest image embedded in exports that have no server (static demo, HTML snapshot).
MAX_INLINE_IMAGE_BYTES = 3 * 1024 * 1024


def build_workspace_payload(
    vault_dir: Path,
    exclude_tlp_red: bool = False,
    space_id: str = "default",
    include_copilot_sessions: bool = True,
    include_page_text: bool = False,
) -> Dict[str, Any]:
    """Assemble the full deterministic workspace state JSON for the active Project Space.

    `include_copilot_sessions=False` marks an export that leaves this machine (HTML snapshot,
    static demo): this skips machine-specific AI and runtime checks and removes local paths.
    """
    payload = _assemble_workspace_payload(
        vault_dir, exclude_tlp_red, space_id, include_copilot_sessions, include_page_text
    )
    if include_copilot_sessions:
        payload["home_replay"] = load_demo_replay(EXAMPLE_VAULT)
    if not include_copilot_sessions:
        vault_path = Path(vault_dir)
        roots = [str(vault_path.absolute()), str(vault_path.resolve()), str(Path(__file__).resolve().parents[2])]
        _strip_local_paths(payload, roots)
    if exclude_tlp_red:
        _drop_private_surroundings(payload, Path(vault_dir))
    return payload


def _drop_private_surroundings(payload: Dict[str, Any], vault_dir: Path) -> None:
    """What lies around the items of a project: tasks, the audit log, whiteboard notes, other projects.

    Tasks go with their level or that of the item they are about. The rest has no privacy label of
    its own and can quote private text, so a shareable export holds none of it (CT-B102).
    """
    tasks = payload.get("mcp_inbox") or []
    levels = task_levels(vault_dir, tasks)
    payload["mcp_inbox"] = [t for t in tasks if levels[t["id"]] != TLPLevel.RED]
    payload["collab_audit"] = {**payload["collab_audit"], "total_events": 0, "by_researcher": [], "recent_events": []}
    payload["whiteboard"] = []
    payload["spaces"] = [s for s in payload["spaces"] if s["id"] == payload["active_space"]["id"]]
    git = (payload.get("project_status") or {}).get("git")
    if isinstance(git, dict):
        git["dirty_files"], git["branches"] = [], []


def _strip_local_paths(obj: Any, roots: List[str]) -> Any:
    """Replace absolute local paths (vault, repository, home folder) in-place with neutral text."""
    home = os.path.expanduser("~")
    prefixes = sorted({r for r in roots + [home] if r and len(r) > 1}, key=len, reverse=True)

    def clean(val: Any) -> Any:
        if isinstance(val, str):
            for pre in prefixes:
                if pre in val:
                    val = val.replace(pre, "<local>")
            return val
        if isinstance(val, dict):
            for k in list(val):
                val[k] = clean(val[k])
            return val
        if isinstance(val, list):
            for i, item in enumerate(val):
                val[i] = clean(item)
            return val
        return val

    return clean(obj)


def _assemble_workspace_payload(
    vault_dir: Path,
    exclude_tlp_red: bool,
    space_id: str,
    include_copilot_sessions: bool,
    include_page_text: bool,
) -> Dict[str, Any]:
    try:
        vault, active_space, space_dir = load_space_vault(vault_dir, space_id)
    except KeyError:
        vault, active_space, space_dir = load_space_vault(vault_dir, "default")

    private_paper_ids: List[str] = []
    if exclude_tlp_red:
        private_paper_ids = [k for k, v in vault.papers.items() if v.tlp == TLPLevel.RED]
        vault.papers = {k: v for k, v in vault.papers.items() if v.tlp != TLPLevel.RED}
        vault.claims = {
            k: v
            for k, v in vault.claims.items()
            if v.tlp != TLPLevel.RED and (not v.source or v.source in vault.papers)
        }
        vault.hypotheses = {k: v for k, v in vault.hypotheses.items() if v.tlp != TLPLevel.RED}
        vault.concepts = {k: v for k, v in vault.concepts.items() if parse_tlp(v.get("tlp")) != TLPLevel.RED}
        if vault.maxims_tlp == TLPLevel.RED:
            vault.maxims = []
        from .graph import _build_graph_topology
        _build_graph_topology(vault)

    linter = lint_vault(vault)
    ach = vault.get_ach_matrix()
    timeline = vault.get_chronological_timeline()
    own_radar = (Path(vault_dir) / "radar" / "potential_radar.json").exists()  # own topics carry no label
    radar = evaluate_potential_radar(vault, problems_override=[] if exclude_tlp_red and own_radar else None)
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
                "origin_project": c.origin_project or active_space["id"],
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
                "depends_on": list(h.depends_on),
                "conflicts_with": list(h.conflicts_with),
                "supporting_claims": list(h.supporting_claims),
                "contradicting_claims": list(h.contradicting_claims),
                "origin_project": h.origin_project or active_space["id"],
                "readonly_ref": bool(h.readonly_ref),
                "toulmin": asdict(h.toulmin),
                "author": h.author,
                "last_edited_by": h.last_edited_by,
                "created_at": h.created_at,
                "updated_at": h.updated_at,
                "version": h.version,
                "change_note": _scrub_private_ids(h.change_note, private_paper_ids),
                "author_context": _scrub_private_ids(h.author_context, private_paper_ids),
                "derived_from": list(h.derived_from),
                "tags": list(h.tags),
                "notes": h.raw_body[:4000],
                # Text at each locator is read from the archived page here, never stored with the reference.
                # In shareable exports, drop references to private documents entirely (even their IDs).
                "source_refs": [
                    r for r in resolve_source_refs(list(h.source_refs), vault.papers)
                    if r["found"] or not exclude_tlp_red
                ],
            }
        )

    papers_payload = []
    space_digests = load_digests(space_dir)
    for p in sorted(papers_list, key=lambda x: x.id):
        has_pdf = bool(p.pdf_path and Path(p.pdf_path).exists())
        pdf_url = (
            f"/api/papers/{urllib.parse.quote(p.id, safe='')}/pdf?space={urllib.parse.quote(active_space['id'], safe='')}"
            if has_pdf
            else ""
        )
        doc_format = describe_document_format(p.source_format, has_pdf)
        has_original = bool(p.original_path and Path(p.original_path).is_file())
        original_url = (
            f"/api/papers/{urllib.parse.quote(p.id, safe='')}/original?space={urllib.parse.quote(active_space['id'], safe='')}"
            if has_original
            else ""
        )
        # Exports without a server (static demo, HTML snapshot) carry small images inline, so a
        # note on an image region can still be shown there.
        original_data_url = ""
        if has_original and include_page_text and doc_format["kind"] == "image":
            raw_img = Path(p.original_path).read_bytes()
            if len(raw_img) <= MAX_INLINE_IMAGE_BYTES:
                original_data_url = f"data:{doc_format['mime']};base64,{base64.b64encode(raw_img).decode('ascii')}"
        hyp_links: List[Dict[str, Any]] = []
        seen_links = set()
        for c in sorted(vault.claims.values(), key=lambda x: x.id):
            if c.source != p.id:
                continue
            verified = c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
            for hid in c.supports:
                hobj = vault.hypotheses.get(hid)
                key = (hid, "supports", c.id)
                if key in seen_links:
                    continue
                seen_links.add(key)
                hyp_links.append(
                    {
                        "hypothesis_id": hid,
                        "hypothesis_title": hobj.title if hobj else hid,
                        "hypothesis_status": (
                            (hobj.status.value if hobj.counter_evidence_checked else "untested") if hobj else "open"
                        ),
                        "relation": "supports",
                        "claim_id": c.id,
                        "page": c.page or 1,
                        "quote": c.quote,
                        "statement": c.statement,
                        "verified": verified,
                        "status": c.status.value,
                    }
                )
            for hid in c.contradicts:
                hobj = vault.hypotheses.get(hid)
                key = (hid, "contradicts", c.id)
                if key in seen_links:
                    continue
                seen_links.add(key)
                hyp_links.append(
                    {
                        "hypothesis_id": hid,
                        "hypothesis_title": hobj.title if hobj else hid,
                        "hypothesis_status": (
                            (hobj.status.value if hobj.counter_evidence_checked else "untested") if hobj else "open"
                        ),
                        "relation": "contradicts",
                        "claim_id": c.id,
                        "page": c.page or 1,
                        "quote": c.quote,
                        "statement": c.statement,
                        "verified": verified,
                        "status": c.status.value,
                    }
                )

        papers_payload.append(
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
                "has_pdf": has_pdf,
                "pdf_url": pdf_url,
                "format": doc_format,
                # Short summary for the graph's side panel. "extractive" = sentences copied word
                # for word by code (with page); anything else was written by a model, unchecked.
                "digest": (
                    {
                        "summary": space_digests[p.id].summary,
                        "key_points": space_digests[p.id].key_points[:5],
                        "method": space_digests[p.id].method,
                        "extractive": space_digests[p.id].method == EXTRACTIVE_METHOD,
                        "generated_at": space_digests[p.id].generated_at,
                        "stale": space_digests[p.id].source_fingerprint != page_fingerprint(p),
                    }
                    if p.id in space_digests
                    else None
                ),
                "original_url": original_url,
                "original_data_url": original_data_url,
                "hypothesis_links": hyp_links,
                "origin_project": p.origin_project or active_space["id"],
                # Full page text of every paper made the payload grow with the corpus (hundreds of MB
                # at a few thousand PDFs). The live UI loads pages per document via /api/papers/pages;
                # offline HTML exports (no server) still embed them.
                "pages": [{"page": pg.page, "text": pg.text} for pg in p.pages] if include_page_text else [],
                "page_count": len(p.pages),
                "pages_without_text": len(pages_without_text(p.pages)),
                "pages_lazy": not include_page_text,
            }
        )

    # Exports (include_copilot_sessions=False) leave this machine: never embed local filesystem
    # paths, which usually contain the researcher's user name.
    is_export = not include_copilot_sessions
    reviews_data = review_loop.load_reviews(space_dir, vault, for_export=is_export or exclude_tlp_red)
    mcda_list = mcda_store.load_mcda_matrices(space_dir, for_export=is_export or exclude_tlp_red)
    cba_list = cba_store.load_cba_analyses(
        space_dir,
        vault=vault,
        mcda_matrices=mcda_list,
        for_export=is_export or exclude_tlp_red,
    )
    game_theory_list = game_theory_store.load_game_analyses(space_dir, for_export=is_export or exclude_tlp_red)
    voting_list = social_choice_store.load_votes(space_dir, for_export=is_export or exclude_tlp_red)
    calibration_data = social_choice_store.load_calibration_payload(space_dir, for_export=is_export or exclude_tlp_red)
    governance_data = governance.load_governance_payload(
        space_dir,
        vault=vault,
        reviews_data=reviews_data,
        mcda_list=mcda_list,
        cba_list=cba_list,
        vault_dir=vault_dir,
        space_id=space_id,
        for_export=is_export or exclude_tlp_red,
    )
    triage_list = triage_playbooks.load_triages(space_dir, for_export=is_export or exclude_tlp_red)
    playbook_cfg = triage_playbooks.load_playbook_config(space_dir, for_export=is_export or exclude_tlp_red)
    migrations_list = case_migration.load_migrations(space_dir, for_export=is_export or exclude_tlp_red)
    playbook_data = triage_playbooks.evaluate_decision_playbook(
        vault,
        lens=str(active_space.get("lens") or "research"),
        triage_list=triage_list,
        playbook_config=playbook_cfg,
        mcda_list=mcda_list,
        cba_list=cba_list,
        game_theory_list=game_theory_list,
        voting_list=voting_list,
        calibration_data=calibration_data,
        governance_data=governance_data,
    )
    return {
        "vault_root": "" if is_export else str(vault_dir),
        "is_example_project": not is_export and is_example_project(vault_dir),
        "active_space": active_space,
        "spaces": list_spaces(vault_dir),
        "ollama_status": {} if is_export else get_ollama_runtime_status(model="qwen4:35b-a3b"),
        # Chat transcripts are private working notes: never embed them in exported HTML snapshots.
        "copilot_sessions": (
            list_sessions(space_dir, space_id=active_space["id"])
            if include_copilot_sessions and not exclude_tlp_red
            else []
        ),
        # CT-B102: items without a privacy label count as private; the app offers to label them.
        "unlabelled": [] if is_export else [{"id": i["id"], "kind": i["kind"]} for i in unlabelled_items(space_dir)],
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
        "methods": build_method_map(vault),
        "shacl_ttl": export_shacl_shapes_ttl(),
        "dms_manifest": build_dms_manifest(papers_list),
        "dms_exports": {
            "bibtex": export_bibtex(papers_list),
            "csl_json": export_csl_json(papers_list),
            "ris": export_ris(papers_list),
        },
        "radar": radar,
        "benchmarks": _build_benchmarks_payload(vault_dir, include_installed_models=not is_export),
        "runtime_env": {} if is_export else detect_runtime_environment(),
        "collab_audit": load_agent_audit(vault_dir, limit=40),
        "whiteboard": load_whiteboard_notes(vault_dir),
        "store_capabilities": get_store_capabilities(space_dir),
        "thematic_links": load_thematic_links(vault),
        # Pending AI proposals for new hypotheses (CT-050); decided ones stay in the folder only.
        "hypothesis_proposals": load_proposals(space_dir, status="pending", exclude_tlp_red=exclude_tlp_red),
        # CT-B40: the app asks /api/hypotheses/open-questions when somebody looks, because it reads every
        # page; an export has no server to ask. What the researcher set aside stays on this computer.
        "open_questions": {**find_open_questions(vault, space_dir), "set_aside": []} if is_export else None,
        # Notes on documents (CT-052). Notes on documents left out of this payload go with them.
        "annotations": load_annotations(space_dir, exclude_tlp_red=exclude_tlp_red, paper_ids=set(vault.papers)),
        "digest_status": {k: (v if not isinstance(v, list) else len(v)) for k, v in digest_status(vault.papers, load_digests(space_dir)).items()},
        "mcp_inbox": list_inbox_tasks(vault_dir),
        # CT-B99: AI challenges, review invitations and answers, decisions. Exports carry only AI
        # challenges of shared hypotheses; reviewer names, comments and decisions stay local.
        "reviews": reviews_data,
        # CT-B104: weighted comparisons (MCDA) with criteria lock and sensitivity; kept local on export.
        "mcda": mcda_list,
        # CT-B105: evidence-linked Cost-Benefit Analyses (monetary separate from MCDA); kept local on export.
        "cba": cba_list,
        # CT-B108: game theory, principal-agent, optimal stopping & deep uncertainty (TLP:RED omitted on export).
        "game_theory": game_theory_list,
        # CT-B109: committee voting (Condorcet, IRV, Approval, Weighted) & Brier-score forecast calibration.
        "voting": voting_list,
        "calibration": calibration_data,
        # CT-B106/CT-B107: BJR linter, dissenting opinions, Decision Debt, EU AI Act Art. 50 provenance.
        "governance": governance_data,
        # CT-B116/CT-B118: Tier-1 triage (1-Way/2-Way Door, KO, WRAP) & hybrid Decision Playbooks.
        "triage": triage_list,
        "playbook": playbook_data,
        # CT-B111: bidirectional case migration audit log (Claimthinking <-> Peacethinking, ct-pt-case-v1).
        "migrations": migrations_list,
        "project_templates": PROJECT_TEMPLATES,
        # CT-B113: English + German (AT/DE/CH) UI packs embedded for offline switching.
        "i18n": get_all_ui_packs(),
        "project_status": get_project_status_payload(vault_dir),
    }


def _codebase_symbol_snippets(repo_root: Optional[Path], question: str) -> List[str]:
    """Message-dependent detail: list symbols of modules the question names explicitly."""
    if repo_root is None:
        return []
    src_pkg = repo_root / "src" / "claimthinking"
    q_low = (question or "").lower()
    out: List[str] = []
    if not q_low or not src_pkg.exists():
        return out
    for pyf in sorted(src_pkg.glob("*.py")):
        if pyf.stem.lower() in q_low or pyf.name.lower() in q_low:
            try:
                raw_txt = pyf.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            defs = [ln.strip() for ln in raw_txt.splitlines() if ln.strip().startswith(("def ", "class "))]
            out.append(f"Symbols in {pyf.name}: {', '.join(defs[:20])}")
    return out


def _build_codebase_summary(repo_root: Optional[Path], question: str) -> str:
    """Summarize Claimthinking modules & relevant source files so Copilot answers codebase queries."""
    if repo_root is None:
        return ""
    lines: List[str] = ["CLAIMTHINKING REPOSITORY ARCHITECTURE:"]
    src_pkg = repo_root / "src" / "claimthinking"
    matched_snippets: List[str] = _codebase_symbol_snippets(repo_root, question)
    if src_pkg.exists():
        for pyf in sorted(src_pkg.glob("*.py")):
            first_doc = ""
            try:
                head = pyf.read_text(encoding="utf-8", errors="replace").splitlines()[:12]
                joined = " ".join(ln.strip().strip('"').strip("'") for ln in head[:4] if ln.strip())
                first_doc = joined[:110]
            except Exception:
                pass
            lines.append(f"- src/claimthinking/{pyf.name}: {first_doc}")
    if (repo_root / "src" / "claimthinking" / "viz" / "ui").exists():
        lines.append("- src/claimthinking/viz/ui/{index.html,styles.css,app.js}: Local Web Visualization Studio")
    if matched_snippets:
        lines.extend(matched_snippets)
    ps = get_project_status_payload(repo_root)
    feat_cnt = ps.get("counts") or {}
    lines.append(
        f"Tracked Features (docs/FEATURES.md): {feat_cnt.get('verified', 0)}/{len(ps.get('features') or [])} verified. "
        f"Top categories: {', '.join(ps.get('categories') or [])}."
    )
    return "\n".join(lines)


def _build_copilot_context(
    vault: ResearchVault,
    space_meta: Dict[str, Any],
    repo_root: Optional[Path],
    target_type: str,
    target_id: str,
    target_page: Any,
    mode: str,
    message: str,
    proposed_hypothesis: Optional[Dict[str, Any]] = None,
) -> Tuple[str, TLPLevel]:
    """Full grounding text (stable workspace part + per-turn focus part) and its highest TLP."""
    stable, focus, tlp_lvl = _build_copilot_context_parts(
        vault, space_meta, repo_root, target_type, target_id, target_page, mode, message, proposed_hypothesis
    )
    return "\n\n".join(x for x in (stable, focus) if x), tlp_lvl


def _chat_refusal(exc: Exception, only_because_of_history: bool) -> str:
    """Why Ask AI sent nothing, and what the researcher can do about it."""
    if only_because_of_history:
        return f"Blocked: this chat holds earlier text that is not public. {exc} Start a new chat to ask about public items only."
    if getattr(exc, "code", "") != "privacy_refused":
        return f"Blocked: {exc}"  # says itself what to do
    return f"Blocked: {exc} Choose a model that runs on this computer."


def _refusal(exc: ModelCallRefused) -> Dict[str, Any]:
    """For the page: what happened, and whether the researcher can allow it."""
    return {"code": exc.code, "error": str(exc), "level": exc.level.value if exc.level else None}


def _model_failure_reason(exc: Exception, model: str) -> str:
    """Why the local model gave no answer, and what to do, in one or two plain sentences."""
    if isinstance(exc, PlaceFailed):
        return str(exc)
    status = getattr(getattr(exc, "response", None), "status_code", None)
    name = exc.__class__.__name__
    if status == 404:
        return f"The model '{model}' is not installed. Choose another model or install it in Settings."
    if status in (401, 403):
        return "The local AI program refused the request. Check its key in Settings."
    if "Timeout" in name and "Connect" not in name:
        return f"The model '{model}' did not answer within 2 minutes. Ask again, or choose a smaller model."
    if "Connect" in name:
        return "The local AI program (Ollama) is not running. Start it and ask again; Settings shows how."
    return f"The model '{model}' could not answer ({f'HTTP {status}' if status else name}). Ask again or choose another model."


def _build_copilot_context_parts(
    vault: ResearchVault,
    space_meta: Dict[str, Any],
    repo_root: Optional[Path],
    target_type: str,
    target_id: str,
    target_page: Any,
    mode: str,
    message: str,
    proposed_hypothesis: Optional[Dict[str, Any]] = None,
    stable_budget_tokens: int = 0,
) -> Tuple[str, str, TLPLevel]:
    """Build ground-truth Project Space + Codebase context for the AI assistant.

    With `stable_budget_tokens > 0` the stable part degrades gracefully for large spaces: claims,
    then papers, then hypotheses are replaced by compact listings so the prompt never exceeds the
    model's context window (a full listing of 400 papers + 1,500 claims is ~97k tokens). Detail
    for the current question is then retrieved per turn (see `corpus.retrieve_for_question`).

    Returns `(stable, focus, highest_tlp)`. `stable` depends only on the vault and goes into the
    system prompt, so it stays byte-identical between turns and Ollama can reuse its KV cache for
    the whole prefix. `focus` depends on the selected artifact / current question and is attached
    to the current user turn instead.
    """
    parts: List[str] = []
    focus_parts: List[str] = []
    compact: Dict[str, Tuple[int, str]] = {}  # section -> (index in parts, compact text)
    highest_tlp = TLPLevel.CLEAR

    def _bump_tlp(tlp_val: TLPLevel) -> None:
        nonlocal highest_tlp
        order = {TLPLevel.CLEAR: 0, TLPLevel.GREEN: 1, TLPLevel.AMBER: 2, TLPLevel.RED: 3}
        if order.get(tlp_val, 0) > order.get(highest_tlp, 0):
            highest_tlp = tlp_val

    parts.append(
        f"ACTIVE PROJECT SPACE: '{space_meta.get('name')}' (id={space_meta.get('id')}, "
        f"kind={space_meta.get('kind')}, sources={space_meta.get('source_projects') or 'isolated'})"
    )

    # Always supply complete list of hypotheses in active Project Space
    if vault.hypotheses:
        h_lines = ["HYPOTHESES IN ACTIVE SPACE:"]
        for hid in sorted(vault.hypotheses):
            h = vault.hypotheses[hid]
            _bump_tlp(h.tlp)
            eff = h.status.value if h.counter_evidence_checked else "untested"
            origin_tag = f" [from {h.origin_project}{' read-only' if h.readonly_ref else ''}]" if h.origin_project else ""
            h_lines.append(
                f"- {h.id} | {h.title} | status={eff} | {h.tlp.value}{origin_tag}\n"
                f"  Statement: {h.statement}\n"
                f"  Falsification: {h.falsification_criterion or 'MISSING'}\n"
                f"  DependsOn: {h.depends_on or []} | ConflictsWith: {h.conflicts_with or []} | "
                f"SupportsClaims: {h.supporting_claims or []} | ContradictsClaims: {h.contradicting_claims or []}"
            )
        parts.append("\n".join(h_lines))
        compact["hypotheses"] = (
            len(parts) - 1,
            "HYPOTHESES IN ACTIVE SPACE (compact; ask for details of a specific ID):\n"
            + "\n".join(
                f"- {h.id} | {h.title[:90]} | {h.status.value if h.counter_evidence_checked else 'untested'} | {h.tlp.value}"
                for h in (vault.hypotheses[k] for k in sorted(vault.hypotheses))
            ),
        )
    else:
        parts.append("HYPOTHESES IN ACTIVE SPACE: None created yet.")

    # Papers digest
    if vault.papers:
        p_lines = ["PAPERS IN ACTIVE SPACE:"]
        for pid in sorted(vault.papers):
            p = vault.papers[pid]
            _bump_tlp(p.tlp)
            p_lines.append(
                f"- {p.id} ({p.year}, {p.tlp.value}, project={p.origin_project or space_meta.get('id')}): {p.title}"
            )
        parts.append("\n".join(p_lines))
        compact["papers"] = (
            len(parts) - 1,
            f"PAPERS IN ACTIVE SPACE: {len(vault.papers)} papers. Too many to list; passages relevant to each "
            "question are retrieved and attached to the question.",
        )

    # Verified & pending claims digest
    if vault.claims:
        c_lines = ["CLAIMS & VERIFICATION IN ACTIVE SPACE:"]
        for cid in sorted(vault.claims):
            c = vault.claims[cid]
            _bump_tlp(c.tlp)
            vstat = c.verification.status.value if c.verification else "unverified"
            unit_txt = f" [{c.quantity}={c.value}±{c.uncertainty} {c.unit}]" if c.value is not None else ""
            c_lines.append(
                f"- {c.id} ({c.source} p.{c.page}, {vstat}, {c.status.value}{unit_txt}): {c.statement} | "
                f"supports={c.supports} contradicts={c.contradicts}"
            )
        parts.append("\n".join(c_lines))
        n_ver = sum(1 for c in vault.claims.values() if c.verification and c.verification.status.value == "verified")
        compact["claims"] = (
            len(parts) - 1,
            f"CLAIMS IN ACTIVE SPACE: {len(vault.claims)} claims ({n_ver} quotes verified). Relevant claims are "
            "retrieved per question.",
        )

    # ACH & Linter concise summary
    ach = vault.get_ach_matrix()
    ranking = ach.get("ranking") or []
    if ranking:
        parts.append(
            "ACH RANKING (FEWEST CONTRADICTIONS WIN): "
            + "; ".join(f"{r['hypothesis_id']} ({r['contradictions']} contra, {r['supports']} sup)" for r in ranking)
        )
    linter = lint_vault(vault)
    issues = linter.get("issues") or []
    if issues:
        parts.append(
            "DETERMINISTIC LINTER FINDINGS: "
            + "; ".join(f"[{it.get('severity')}] {it.get('target_id')}: {it.get('message')}" for it in issues[:6])
        )

    # Extra deep focus on selected artifact or consequence simulation
    if target_type == "paper" and target_id in vault.papers:
        p = vault.papers[target_id]
        pg_num = int(target_page) if target_page else 1
        pg = next((x for x in p.pages if x.page == pg_num), p.pages[0] if p.pages else None)
        if pg:
            _bump_tlp(p.tlp)
            focus_parts.append(f"FOCUSED PAPER PAGE ({p.id} p.{pg.page}):\n{pg.text[:2500]}")
    elif (target_type == "hypothesis" or target_type == "consequence") and (target_id in vault.hypotheses or proposed_hypothesis):
        try:
            conseq = analyze_hypothesis_consequences(
                vault,
                target_id or str((proposed_hypothesis or {}).get("id") or ""),
                proposed=proposed_hypothesis,
            )
            focus_parts.append(
                "FOCUSED HYPOTHESIS CONSEQUENCE SIMULATION:\n"
                f"- Target: {conseq['hypothesis_id']} ({conseq['simulated_status']}) -> Verdict: {conseq['verdict']} ({conseq['headline']})\n"
                f"- Upstream papers/premises: {len(conseq['upstream'])}, Downstream affected: {len(conseq['downstream'])}\n"
                + "\n".join(f"  * [{w['severity']}] {w['message']}" for w in conseq["warnings"])
            )
        except Exception:
            pass
    elif target_type == "claim" and target_id in vault.claims:
        c = vault.claims[target_id]
        focus_parts.append(f"FOCUSED CLAIM {c.id} VERBATIM QUOTE ({c.source} p.{c.page}):\n\"{c.quote}\"")

    # Codebase & Architecture awareness whenever asking about features, code, or repository
    code_kws = ("code", "repo", "module", "funktion", "feature", "bug", "server", "python", "api", "unit", "test", "arch", ".py", ".js")
    if mode in ("feature_gap", "code") or any(k in message.lower() for k in code_kws) or repo_root is not None:
        cb = _build_codebase_summary(repo_root, "")
        if cb:
            parts.append(cb)
        focus_parts.extend(_codebase_symbol_snippets(repo_root, message))

    if stable_budget_tokens > 0:
        for section in ("claims", "papers", "hypotheses"):
            if estimate_tokens("\n\n".join(parts)) <= stable_budget_tokens:
                break
            if section in compact:
                idx_pos, text = compact[section]
                parts[idx_pos] = text
        total = estimate_tokens("\n\n".join(parts))
        if total > stable_budget_tokens and "hypotheses" in compact:
            # Still too large: keep as many compact hypothesis lines as fit, and say how many were cut.
            idx_pos, text = compact["hypotheses"]
            lines = text.split("\n")
            others = total - estimate_tokens(text)
            keep: List[str] = [lines[0]]
            for ln in lines[1:]:
                if others + estimate_tokens("\n".join(keep + [ln])) > stable_budget_tokens - 30:
                    break
                keep.append(ln)
            cut = len(lines) - len(keep)
            parts[idx_pos] = "\n".join(keep) + (f"\n- … {cut} more hypotheses not listed (ask by ID or topic)." if cut else "")

    return "\n\n".join(parts), "\n\n".join(focus_parts), highest_tlp


def _ping_ollama(endpoint: str) -> bool:
    try:
        return ollama_request(requests, "GET", endpoint, "/api/version", timeout=2).ok  # type: ignore[union-attr]
    except Exception:
        return False


# Which code this server loaded, to notice when newer code is on disk (CT-B27).
_CODE_WATCH = devmode.CodeWatch()
_LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _is_loopback_name(host: str) -> bool:
    host = (host or "").strip().lower()
    return host in _LOOPBACK_NAMES or host.startswith("127.")


def _host_without_port(value: str) -> str:
    value = (value or "").strip()
    if value.startswith("["):
        return value.split("]", 1)[0] + "]"
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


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

        def _can_set_ollama_key(self, endpoint: str) -> bool:
            local_addresses = {"127.0.0.1", "::1"}
            host = self.headers.get("Host", "")
            return (
                self.client_address[0] in local_addresses
                and self.server.server_address[0] in local_addresses
                and bool(host)
                and accepts_local_key(f"http://{host}")
                and accepts_local_key(endpoint)
            )

        def _from_this_computer(self) -> bool:
            """The request comes from this computer and from this app's own page, not from another website."""
            host = _host_without_port(self.headers.get("Host") or "")
            origin = self.headers.get("Origin") or ""
            origin_host = _host_without_port(urllib.parse.urlparse(origin).netloc) if origin else host
            return _is_loopback_name(self.client_address[0]) and _is_loopback_name(host) and _is_loopback_name(origin_host)

        def _route(self, space_id: str, model: str = "") -> places.Route:
            """Where an AI request of this page goes, with what the page had shown."""
            return places.current_route(vault_dir, space_id, model or DEFAULT_LOCAL_MODEL, self.headers.get("X-Claimthinking-Place"))

        def _send_refused(self, exc: ModelCallRefused) -> None:
            self._send_json(409 if exc.code == "place_changed" else 403, _refusal(exc))

        def _places_payload(self, space_id: str) -> Dict[str, Any]:
            """Places without keys, and the decisions of all projects."""
            return {
                "places": [{**asdict(p), "label": p.label, "fingerprint": p.fingerprint, "built_in": p.built_in, "has_key": bool(places.key_for(p))}
                           for p in places.list_places()],
                "chosen": places.current_route(vault_dir, space_id).place.id,
                "decisions": places.list_decisions(vault_dir),
            }

        def _handle_places_post(self, path: str, body: Dict[str, Any]) -> None:
            """CT-B22, CT-B84: places, the choice for a project, and what may go there. Only from this computer."""
            if not self._from_this_computer():
                self._send_json(403, {"error": "This can only be changed on the computer the app runs on."})
                return
            space_id, place_id = str(body.get("space_id") or "default"), str(body.get("place_id") or "")
            user = str(body.get("researcher") or "")[:120]
            out: Dict[str, Any] = {}
            try:
                resolve_space_dir(vault_dir, space_id)
                if path == "/api/places/save":
                    out["saved"] = places.save_place(vault_dir, body.get("place") if isinstance(body.get("place"), dict) else {}, user).id
                elif path == "/api/places/delete":
                    places.delete_place(vault_dir, place_id, user)
                elif path == "/api/places/choose":
                    places.choose_place(vault_dir, space_id, place_id, user)
                elif path == "/api/places/decide":
                    places.decide(vault_dir, space_id, place_id, str(body.get("level") or ""), str(body.get("fingerprint") or ""), user)
                elif path == "/api/places/models":
                    place = places.find_place(place_id)
                    if place is None or place.built_in:
                        raise places.PlaceInputError("Save this place first.")
                    out["models"] = list_models(place)
                else:
                    self._send_json(404, {"error": f"Not found: {path}"})
                    return
            except KeyError:
                self._send_json(404, {"error": f"Unknown space: {space_id}"})
                return
            except places.PlaceInputError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except PlaceFailed as exc:
                self._send_json(502, {"error": str(exc)})
                return
            except OSError:
                self._send_json(500, {"error": "The settings could not be saved. Check that your settings folder can be written."})
                return
            self._send_json(200, {**out, **self._places_payload(space_id)})

        def _configure_ollama_key(self, body: Any) -> None:
            endpoint = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
            allowed_origin = f"http://{self.headers.get('Host', '')}"
            if not self._can_set_ollama_key(endpoint) or self.headers.get("Origin") != allowed_origin:
                self._send_json(403, {"error": "Open the local Studio with Ollama configured on this computer."})
                return
            if isinstance(body, dict) and body.get("remove") is True:
                set_local_key(endpoint, "")
                self._send_json(200, {"configured": False})
                return
            key = body.get("key") if isinstance(body, dict) else None
            if not isinstance(key, str) or not 1 <= len(key) <= 4096 or not all(33 <= ord(c) <= 126 for c in key):
                self._send_json(400, {"error": "Enter a valid access key."})
                return
            if requests is None:
                self._send_json(503, {"error": "Install Claimthinking with its connection dependencies."})
                return
            try:
                response = ollama_request(requests, "GET", endpoint, "/api/tags", key=key, timeout=3)
                if response.status_code in {401, 403}:
                    self._send_json(401, {"error": "The local Ollama service rejected this access key."})
                    return
                response.raise_for_status()
                if not isinstance(response.json().get("models"), list):
                    raise ValueError("Invalid Ollama model list")
            except (ValueError, AttributeError, requests.exceptions.RequestException):
                self._send_json(502, {"error": "The local Ollama service did not return a model list. Check the address and try again."})
                return
            set_local_key(endpoint, key)
            self._send_json(200, {"configured": True})

        def _refresh_after_ingest(self, space_id: str) -> Dict[str, Any]:
            """Update the search index and related-document links after new documents arrived."""
            vault, _, space_dir = load_space_vault(vault_dir, space_id)
            idx = open_index(space_dir)
            idx.sync(list(vault.papers.values()), list(vault.claims.values()), meaning_seconds=MEANING_SECONDS_WHILE_WAITING)
            self._finish_index_later(space_id, vault, space_dir, idx.method())
            return {
                "thematic_links": build_thematic_links(vault),
                "workspace": build_workspace_payload(vault_dir, space_id=space_id),
            }

        def _finish_index_later(self, space_id: str, vault: Any, space_dir: Path, method: Dict[str, Any]) -> None:
            """Prepare the remaining pages for search by meaning as a visible background job, once."""
            if not method.get("model") or method["ready"] >= method["total"]:
                return
            jobs = get_job_manager(vault_dir)
            if any(j["kind"] == "index_sync" and j["status"] in ("queued", "running") for j in jobs.list(space_id=space_id)):
                return
            jobs.submit(
                "index_sync", lambda ctx: run_index_sync(ctx, vault, space_dir),
                title="Update search index", space_id=space_id,
            )

        def _example_upload_refused(self, body: Dict[str, Any]) -> bool:
            """Answer 409 when a file would land in the example project without a confirmation (CT-B53)."""
            if not is_example_project(vault_dir) or body.get("example_project_ok") is True:
                return False
            self._send_json(409, {"code": UPLOAD_CONFIRM_CODE, "error": UPLOAD_CONFIRM_MESSAGE})
            return True

        def _guarded(self, handler: Any) -> None:
            """Answer every request, even when the handler crashes.

            Without this, an exception closes the connection without a response and the browser
            can only say "connection failed", which hides the real cause (for example an index
            file written by another version of the app).
            """
            try:
                handler()
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as exc:  # noqa: BLE001 - last line of defence for one request
                traceback.print_exc()
                detail = f"{exc.__class__.__name__}: {str(exc)[:200]}"
                try:
                    self._send_json(500, {
                        "code": "internal_error",
                        "error": (
                            f"The app hit an internal error ({detail}). Some changes may already be saved: "
                            "reload the page to see the current state. Details are in the terminal window "
                            "where the app runs."
                        ),
                    })
                except Exception:  # noqa: BLE001 - the connection itself is gone
                    pass

        def do_GET(self) -> None:  # noqa: N802
            self._guarded(self._handle_get)

        def do_POST(self) -> None:  # noqa: N802
            self._guarded(self._handle_post)

        def _handle_get(self) -> None:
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
            if path == "/api/health":
                # Cheap liveness check for the browser (upload retry, "is the app running?").
                self._send_json(200, {"ok": True, "time": datetime.now(timezone.utc).isoformat(), "code": _CODE_WATCH.status()})
                return
            if path == "/logo.svg":
                self._send_bytes(200, (_UI_DIR / "logo.svg").read_bytes(), "image/svg+xml; charset=utf-8")
                return

            if path.startswith("/vendor/pdfjs/"):
                rel_name = path[len("/vendor/pdfjs/") :]
                if not rel_name or "/" in rel_name or ".." in rel_name:
                    self._send_json(403, {"error": "Invalid vendor asset path"})
                    return
                vendor_root = (_UI_DIR / "vendor" / "pdfjs").resolve()
                target = (vendor_root / rel_name).resolve()
                if vendor_root not in target.parents or not target.exists() or not target.is_file():
                    self._send_json(404, {"error": f"Vendor file not found: {rel_name}"})
                    return
                ctype = (
                    "application/javascript; charset=utf-8"
                    if target.suffix in (".mjs", ".js")
                    else "text/css; charset=utf-8"
                    if target.suffix == ".css"
                    else "text/plain; charset=utf-8"
                )
                self._send_bytes(200, target.read_bytes(), ctype)
                return

            if path.startswith("/api/papers/") and path.endswith("/pdf"):
                raw_pid = path[len("/api/papers/") : -len("/pdf")]
                pid = urllib.parse.unquote(raw_pid).strip("/")
                space_id = (qs.get("space") or ["default"])[0]
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown Project Space: {space_id}"})
                    return
                paper = vault.papers.get(pid)
                if paper is None or not paper.pdf_path:
                    self._send_json(404, {"error": f"Original PDF binary not archived for '{pid}'."})
                    return
                p_file = Path(paper.pdf_path)
                if not p_file.exists():
                    self._send_json(404, {"error": f"Archived PDF missing on disk for '{pid}'."})
                    return
                self._send_bytes(
                    200,
                    p_file.read_bytes(),
                    "application/pdf",
                    {"Content-Disposition": f'inline; filename="{re.sub(r"[^a-zA-Z0-9_-]", "_", pid)}.pdf"'},
                )
                return

            if path.startswith("/api/papers/") and path.endswith("/original"):
                pid = urllib.parse.unquote(path[len("/api/papers/") : -len("/original")]).strip("/")
                space_id = (qs.get("space") or ["default"])[0]
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown Project Space: {space_id}"})
                    return
                paper = vault.papers.get(pid)
                if paper is None or not paper.original_path or not Path(paper.original_path).is_file():
                    self._send_json(404, {"error": f"No stored original file for '{pid}'."})
                    return
                fmt = describe_document_format(paper.source_format, False)
                safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", pid) + Path(paper.original_path).suffix
                # Images open in the page; anything else (Word) downloads, never rendered here.
                disposition = "inline" if fmt["kind"] == "image" else "attachment"
                self._send_bytes(
                    200,
                    Path(paper.original_path).read_bytes(),
                    fmt["mime"],
                    {
                        "Content-Disposition": f'{disposition}; filename="{safe_name}"',
                        "X-Content-Type-Options": "nosniff",
                        "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox",
                    },
                )
                return

            if path == "/api/workspace":
                space_id = (qs.get("space") or ["default"])[0]
                self._send_json(200, build_workspace_payload(vault_dir, space_id=space_id))
                return

            if path == "/api/spaces":
                self._send_json(200, {"spaces": list_spaces(vault_dir)})
                return

            if path == "/api/methods":
                # Method map (CT-B85): which research methods fire for this project, and why.
                space_id = (qs.get("space") or ["default"])[0]
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown Project Space: {space_id}"})
                    return
                self._send_json(200, build_method_map(vault))
                return

            if path == "/api/hypotheses/open-questions":
                space_id = (qs.get("space") or ["default"])[0]
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown Project Space: {space_id}"})
                    return
                self._send_json(200, find_open_questions(vault, space_dir))
                return

            if path == "/api/jobs":
                space_id = (qs.get("space") or [None])[0]
                self._send_json(200, {"jobs": get_job_manager(vault_dir).list(space_id=space_id)})
                return

            if path.startswith("/api/jobs/"):
                job = get_job_manager(vault_dir).get(path.rsplit("/", 1)[-1])
                if job is None:
                    self._send_json(404, {"error": "Unknown job"})
                else:
                    self._send_json(200, {"job": job})
                return

            if path == "/api/system/runtime":
                # Settings > editor connection: exact interpreter and source path for a working MCP config.
                import sys as _sys

                self._send_json(
                    200,
                    {
                        "python": _sys.executable,
                        "package_src": str(Path(__file__).resolve().parents[1]),
                        "vault_root": str(vault_dir),
                    },
                )
                return

            if path == "/api/places":
                self._send_json(200, self._places_payload((qs.get("space") or ["default"])[0]))
                return

            if path == "/api/privacy/path":
                # The line at the top. The answer about the AI comes from the route that sends requests.
                route = self._route((qs.get("space") or ["default"])[0], (qs.get("model") or [""])[0])
                self._send_json(200, data_path(vault_dir, route, str(self.server.server_address[0]), requests))
                return

            if path == "/api/mcp/access":
                self._send_json(200, {"programs": mcp_access.list_access(vault_dir)})
                return

            if path == "/api/system/check":
                # Settings > System check: is Ollama reachable, which models exist, does a tiny prompt work?
                endpoint = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
                model = (qs.get("model") or [""])[0]
                hello = (qs.get("hello") or ["0"])[0] == "1"
                out: Dict[str, Any] = {
                    "ollama_endpoint": endpoint,
                    "endpoint_is_local": is_local_endpoint(endpoint),
                    "local_key_allowed": self._can_set_ollama_key(endpoint),
                    "local_key_configured": bool(current_key(endpoint)),
                    "python_requests": requests is not None,
                }
                t0 = time.perf_counter()
                models = list_ollama_models(base_url=endpoint)
                out["ollama_reachable"] = bool(models) or (requests is not None and _ping_ollama(endpoint))
                out["ping_ms"] = round((time.perf_counter() - t0) * 1000)
                out["models"] = models
                if hello and out["ollama_reachable"] and models:
                    target = model or str(models[0]["name"])
                    t1 = time.perf_counter()
                    try:
                        r = ollama_request(
                            requests, "POST", endpoint, "/api/chat",
                            json={"model": target, "stream": False, "think": False, "options": {"num_predict": 12},
                                  "messages": [{"role": "user", "content": "Reply with exactly: Hello World"}]},
                            tlp=NO_PROJECT_CONTENT,
                            timeout=120,
                        )
                        r.raise_for_status()
                        dj = r.json()
                        out["hello_world"] = {
                            "model": target,
                            "ok": True,
                            "reply": ((dj.get("message") or {}).get("content") or "").strip()[:80],
                            "seconds": round(time.perf_counter() - t1, 2),
                            "load_seconds": round((dj.get("load_duration") or 0) / 1e9, 2),
                        }
                    except Exception as exc:
                        out["hello_world"] = {"model": target, "ok": False, "error": str(exc)[:200]}
                self._send_json(200, out)
                return

            if path == "/api/papers/pages":
                space_id = (qs.get("space") or ["default"])[0]
                paper_id = (qs.get("id") or [""])[0]
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                paper = vault.papers.get(paper_id)
                if paper is None:
                    self._send_json(404, {"error": f"Unknown paper: {paper_id}"})
                    return
                self._send_json(200, {"id": paper.id, "pages": [{"page": pg.page, "text": pg.text} for pg in paper.pages]})
                return

            if path == "/api/hypotheses/history":
                space_id = (qs.get("space") or ["default"])[0]
                hyp_id = (qs.get("id") or [""])[0]
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                h = vault.hypotheses.get(hyp_id)
                if h is None:
                    self._send_json(404, {"error": f"Unknown hypothesis: {hyp_id}"})
                    return
                current = {
                    "title": h.title, "statement": h.statement, "status": h.status.value, "tlp": h.tlp.value,
                    "falsification_criterion": h.falsification_criterion, "author_context": h.author_context,
                    "source_refs": list(h.source_refs), "depends_on": list(h.depends_on),
                    "conflicts_with": list(h.conflicts_with), "competing_group": h.competing_group,
                    "version": h.version, "author": h.author, "last_edited_by": h.last_edited_by,
                    "updated_at": h.updated_at, "change_note": h.change_note, "notes": h.raw_body[:2000],
                }
                self._send_json(200, {"id": h.id, "versions": list_versions(h.history_dir, current)})
                return

            if path == "/api/ollama/ps":
                model = (qs.get("model") or ["qwen4:35b-a3b"])[0]
                self._send_json(200, get_ollama_runtime_status(model=model))
                return

            if path == "/api/copilot/sessions":
                space_id = (qs.get("space") or ["default"])[0]
                model = (qs.get("model") or ["qwen4:35b-a3b"])[0]
                try:
                    vault, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                sessions = list_sessions(space_dir, space_id=space_meta["id"])
                repo_root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
                base_ctx, _ = _build_copilot_context(
                    vault=vault,
                    space_meta=space_meta,
                    repo_root=repo_root,
                    target_type="",
                    target_id="",
                    target_page=1,
                    mode="reflect",
                    message="",
                )
                ctx_info = get_ollama_model_context_info(model=model)
                baseline = build_context_window_metrics(
                    system_text="You are Claimthinking Local Assistant.",
                    workspace_context_text=base_ctx,
                    history_turns=[],
                    current_user_text="",
                    reply_text="",
                    ctx_limit=ctx_info["active_num_ctx"],
                )
                self._send_json(
                    200,
                    {
                        "space_id": space_meta["id"],
                        "sessions": sessions,
                        "baseline_context": baseline,
                    },
                )
                return

            if path == "/api/search":
                q = (qs.get("q") or [""])[0]
                probe = (qs.get("probe") or ["0"])[0] == "1"
                space_id = (qs.get("space") or ["default"])[0]
                user = (qs.get("user") or [self.headers.get("X-Claimthinking-User") or ""])[0]
                vault, _, space_dir = load_space_vault(vault_dir, space_id)
                idx = open_index(space_dir)
                idx.sync(list(vault.papers.values()), list(vault.claims.values()), meaning_seconds=MEANING_SECONDS_WHILE_WAITING)
                s_res = idx.search(q, maxims=vault.maxims)
                method = idx.method()
                self._finish_index_later(space_id, vault, space_dir, method)
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="search_evidence",
                    prompt_summary=q,
                    agent_client="web-ui",
                    model_id=f"fts5+{method['model']}" if method["by_meaning"] else "deterministic-fts5",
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
                        "method": method,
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

            if path == "/api/i18n":
                self._send_json(200, {"packs": get_all_ui_packs()})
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

            if path == "/api/reviews/file":
                space_id = (qs.get("space") or ["default"])[0]
                inv_id = (qs.get("id") or [""])[0]
                try:
                    vault, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                    package = review_loop.build_review_package(vault, space_dir, inv_id, project_name=str(space_meta.get("name") or ""))
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                    return
                except review_loop.ReviewInputError as exc:
                    self._send_json(409, {"error": str(exc)})
                    return
                html = review_loop.render_review_file(package, (_UI_DIR / "review.html").read_text(encoding="utf-8"))
                who = re.sub(r"[^a-zA-Z0-9_-]+", "-", package["to"]).strip("-")[:40] or "reviewer"
                self._send_bytes(200, html.encode("utf-8"), "text/html; charset=utf-8", {
                    "Content-Disposition": f'attachment; filename="review-{inv_id}-{who}.html"',
                    "X-Content-Type-Options": "nosniff",
                })
                return

            if path == "/api/governance/dossier":
                space_id = (qs.get("space") or ["default"])[0]
                decision_id = (qs.get("decision") or [""])[0]
                dossier_lang = (qs.get("lang") or ["en"])[0]
                try:
                    vault, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown project '{space_id}'."})
                    return
                reviews_data = review_loop.load_reviews(space_dir, vault, for_export=False)
                mcda_list = mcda_store.load_mcda_matrices(space_dir, for_export=False)
                cba_list = cba_store.load_cba_analyses(space_dir, vault=vault, mcda_matrices=mcda_list, for_export=False)
                gov = governance.load_governance_payload(
                    space_dir, vault=vault, reviews_data=reviews_data, mcda_list=mcda_list,
                    cba_list=cba_list, vault_dir=vault_dir, space_id=space_id, for_export=False,
                )
                doc_html, dossier_sha = governance.render_board_dossier_html(
                    space_name=str((space_meta or {}).get("name") or space_id),
                    vault=vault,
                    reviews_data=reviews_data,
                    mcda_list=mcda_list,
                    cba_list=cba_list,
                    dissents=gov["dissents"],
                    debt_items=gov["debt"],
                    decision_id=decision_id,
                    vault_dir=vault_dir,
                    space_id=space_id,
                    lang=dossier_lang,
                )
                fname = f"board-dossier-{re.sub(r'[^a-zA-Z0-9_-]', '-', space_id)}.html"
                self._send_bytes(
                    200,
                    doc_html.encode("utf-8"),
                    "text/html; charset=utf-8",
                    {
                        "Content-Disposition": f'attachment; filename="{fname}"',
                        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline';",
                        "X-Claimthinking-Dossier-SHA256": dossier_sha,
                        "X-Content-Type-Options": "nosniff",
                    },
                )
                return

            if path == "/api/export/html":
                space_id = (qs.get("space") or ["default"])[0]
                shareable = (qs.get("shareable") or ["0"])[0] == "1"
                payload = build_workspace_payload(
                    vault_dir,
                    exclude_tlp_red=shareable,
                    space_id=space_id,
                    include_copilot_sessions=False,
                    include_page_text=True,
                )
                html = render_standalone_html(payload)
                fname = f"claimthinking-{re.sub(r'[^a-zA-Z0-9_-]', '-', space_id)}.html"
                self._send_bytes(
                    200,
                    html.encode("utf-8"),
                    "text/html; charset=utf-8",
                    {"Content-Disposition": f'attachment; filename="{fname}"'},
                )
                return

            self._send_json(404, {"error": f"Not found: {path}"})

        def _handle_review_post(self, path: str, body: Dict[str, Any]) -> None:
            """CT-B99: AI challenge, invitations, answers and decisions. Every write rebuilds the workspace."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "researcher")[:120]
            try:
                vault, _, space_dir = load_space_vault(vault_dir, space_id)
            except KeyError:
                self._send_json(404, {"error": f"Unknown project '{space_id}'."})
                return
            out: Dict[str, Any] = {}
            try:
                if path == "/api/reviews/challenge":
                    hid = str(body.get("hypothesis_id") or "")
                    result = review_loop.challenge_hypothesis(vault, space_dir, hid, model=str(body.get("model") or ""), requested_by=user, route=self._route(space_id, str(body.get("model") or "")))
                    record_agent_event(
                        vault_dir=vault_dir, researcher=user, action="challenge_hypothesis",
                        prompt_summary=f"[{space_id}] Challenge {hid}", agent_client="web-ui",
                        model_id=result["model"], tlp=result["tlp"],
                        verified_outcome="no_usable_answer" if result["unusable_answer"] else "challenge_checked",
                    )
                    out = result
                elif path == "/api/reviews/challenge/answer":
                    out = {"challenge": review_loop.answer_challenge(space_dir, str(body.get("id") or ""), str(body.get("answer") or ""), user)}
                elif path == "/api/reviews/invite":
                    inv = review_loop.create_invitation(
                        vault, space_dir,
                        reviewer_name=str(body.get("reviewer_name") or ""),
                        reviewer_role=str(body.get("reviewer_role") or ""),
                        message=str(body.get("message") or ""),
                        hypothesis_ids=[str(x) for x in (body.get("hypothesis_ids") or [])],
                        allow=[str(x) for x in (body.get("allow") or [])],
                        researcher=user,
                        lab_level_ok=body.get("lab_level_ok") is True,
                    )
                    record_agent_event(
                        vault_dir=vault_dir, researcher=user, action="review_invitation",
                        prompt_summary=f"[{space_id}] {inv['id']}: review file for {', '.join(inv['hypothesis_ids'])}",
                        agent_client="web-ui", model_id="deterministic", tlp=inv["shared_level"], verified_outcome="file_created",
                    )
                    out = {"invitation": {k: v for k, v in inv.items() if k != "answer_key_sha256"},
                           "file_url": f"/api/reviews/file?space={urllib.parse.quote(space_id, safe='')}&id={inv['id']}"}
                elif path == "/api/reviews/close":
                    out = {"invitation": review_loop.close_invitation(space_dir, str(body.get("id") or ""), user)}
                elif path == "/api/reviews/import":
                    rsp = review_loop.import_answers(vault, space_dir, body.get("answers"), user)
                    out = {"response": rsp}
                elif path == "/api/reviews/decide":
                    rsp, saved = review_loop.decide_item(
                        vault, space_dir, str(body.get("response_id") or ""), int(body.get("item") or 0),
                        str(body.get("decision") or ""), user,
                        edits=body.get("edits") if isinstance(body.get("edits"), dict) else None, space_id=space_id,
                    )
                    out = {"response": rsp, "hypothesis": saved}
                elif path == "/api/reviews/decision":
                    out = {"decision": review_loop.record_decision(
                        vault, space_dir,
                        question=str(body.get("question") or ""), decision=str(body.get("decision") or ""),
                        researcher=user, rests_on=[str(x) for x in (body.get("rests_on") or [])],
                        rationale=str(body.get("rationale") or ""), open_risks=str(body.get("open_risks") or ""),
                        next_steps=str(body.get("next_steps") or ""), revisit_if=str(body.get("revisit_if") or ""),
                        conflict_of_interest_declared=bool(body.get("conflict_of_interest_declared")),
                        conflict_of_interest_note=str(body.get("conflict_of_interest_note") or ""),
                        linked_mcda_id=str(body.get("linked_mcda_id") or ""),
                        linked_cba_id=str(body.get("linked_cba_id") or ""),
                        linked_debt_id=str(body.get("linked_debt_id") or ""),
                    )}
                else:
                    self._send_json(404, {"error": f"Not found: {path}"})
                    return
            except review_loop.ReviewInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
                return
            except ModelCallRefused as exc:
                self._send_refused(exc)
                return
            except ModelCallFailed as exc:
                self._send_json(502, {"code": "model_failed", "error": str(exc)})
                return
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
                return
            except (ValueError, PermissionError) as exc:
                self._send_json(400, {"error": str(exc)})
                return
            out["workspace"] = build_workspace_payload(vault_dir, space_id=space_id)
            self._send_json(200, out)

        def _handle_mcda_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B104 weighted comparison (MCDA) endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            vault, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/mcda/save":
                    saved = mcda_store.save_mcda_matrix(space_dir, body, researcher=user, vault=vault)
                    self._send_json(200, {"matrix": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/mcda/lock":
                    locked = mcda_store.lock_mcda_criteria(
                        space_dir,
                        str(body.get("id") or body.get("matrix_id") or ""),
                        researcher=user,
                        note=str(body.get("note") or ""),
                    )
                    self._send_json(200, {"matrix": locked, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/mcda/simulate":
                    matrix_id = str(body.get("id") or body.get("matrix_id") or "")
                    analysis = mcda_store.simulate_mcda(
                        space_dir,
                        matrix_id,
                        weight_overrides=body.get("weight_overrides") if isinstance(body.get("weight_overrides"), dict) else {},
                    )
                    self._send_json(200, {"matrix_id": matrix_id, "analysis": analysis})
                    return
                if path == "/api/mcda/delete":
                    matrix_id = str(body.get("id") or body.get("matrix_id") or "")
                    mcda_store.delete_mcda_matrix(space_dir, matrix_id)
                    self._send_json(200, {"deleted": matrix_id, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except mcda_store.MCDAInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})

        def _handle_cba_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B105 evidence-linked Cost-Benefit Analysis endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            vault, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/cba/save":
                    mcda_list = mcda_store.load_mcda_matrices(space_dir, for_export=False)
                    saved = cba_store.save_cba_analysis(
                        space_dir, body, researcher=user, vault=vault, mcda_matrices=mcda_list
                    )
                    self._send_json(200, {"cba": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/cba/delete":
                    cba_id = str(body.get("id") or body.get("cba_id") or "")
                    cba_store.delete_cba_analysis(space_dir, cba_id)
                    self._send_json(200, {"deleted": cba_id, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except cba_store.CBAInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})

        def _handle_gametheory_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B108 game theory, principal-agent, optimal stopping & deep uncertainty endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            _, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/gametheory/evaluate":
                    kind = str(body.get("kind") or "")
                    params = body.get("params") if isinstance(body.get("params"), dict) else {}
                    result = game_theory.evaluate_game_model(kind, params)
                    self._send_json(200, {"kind": kind, "evaluation": result})
                    return
                if path == "/api/gametheory/save":
                    saved = game_theory_store.save_game_analysis(space_dir, body, researcher=user)
                    self._send_json(
                        200,
                        {"analysis": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/gametheory/delete":
                    analysis_id = str(body.get("id") or body.get("analysis_id") or "")
                    game_theory_store.delete_game_analysis(space_dir, analysis_id)
                    self._send_json(
                        200,
                        {"deleted": analysis_id, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except game_theory_store.GameTheoryInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_voting_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B109 committee voting endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            _, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/voting/evaluate":
                    method = str(body.get("method") or "ranked")
                    ballots = body.get("ballots") if isinstance(body.get("ballots"), list) else []
                    option_ids = [str(o) for o in (body.get("option_ids") or [])]
                    budget = float(body.get("point_budget", 100))
                    res = social_choice.evaluate_committee_vote(method, ballots, option_ids, budget)
                    self._send_json(200, {"evaluation": res})
                    return
                if path == "/api/voting/save":
                    saved = social_choice_store.save_vote(space_dir, body, researcher=user)
                    self._send_json(
                        200,
                        {"vote": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/voting/delete":
                    vote_id = str(body.get("id") or body.get("vote_id") or "")
                    social_choice_store.delete_vote(space_dir, vote_id)
                    self._send_json(
                        200,
                        {"deleted": vote_id, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except social_choice_store.VotingInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_calibration_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B109 forecast calibration endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            _, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/calibration/save":
                    saved = social_choice_store.save_forecast(space_dir, body, researcher=user)
                    self._send_json(
                        200,
                        {"forecast": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/calibration/resolve":
                    updated = social_choice_store.resolve_forecast(
                        space_dir,
                        str(body.get("id") or body.get("forecast_id") or ""),
                        bool(body.get("actual_outcome")),
                        note=str(body.get("note") or ""),
                        researcher=user,
                    )
                    self._send_json(
                        200,
                        {"forecast": updated, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/calibration/delete":
                    fid = str(body.get("id") or body.get("forecast_id") or "")
                    social_choice_store.delete_forecast(space_dir, fid)
                    self._send_json(
                        200,
                        {"deleted": fid, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except social_choice_store.CalibrationInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_triage_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B116 Tier-1 decision triage endpoints."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            _, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/triage/save":
                    saved = triage_playbooks.save_triage(space_dir, body, researcher=user)
                    self._send_json(
                        200,
                        {"triage": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/triage/delete":
                    tid = str(body.get("id") or body.get("triage_id") or "")
                    triage_playbooks.delete_triage(space_dir, tid)
                    self._send_json(
                        200,
                        {"deleted": tid, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except triage_playbooks.TriageInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_playbook_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B118 configurable Decision Playbook endpoint."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            _, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/playbook/save":
                    saved = triage_playbooks.save_playbook_config(space_dir, body, researcher=user)
                    self._send_json(
                        200,
                        {"playbook_config": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except triage_playbooks.PlaybookInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_migration_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B111 bidirectional case migration endpoints (`ct-pt-case-v1`)."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            vault, active_space, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/migration/export":
                    mcda_list = mcda_store.load_mcda_matrices(space_dir, for_export=False)
                    cba_list = cba_store.load_cba_analyses(space_dir, vault=vault, mcda_matrices=mcda_list, for_export=False)
                    gt_list = game_theory_store.load_game_analyses(space_dir, for_export=False)
                    vote_list = social_choice_store.load_votes(space_dir, for_export=False)
                    triage_list = triage_playbooks.load_triages(space_dir, for_export=False)
                    reviews_data = review_loop.load_reviews(space_dir, vault, for_export=False)
                    gov = governance.load_governance_payload(
                        space_dir,
                        vault=vault,
                        reviews_data=reviews_data,
                        mcda_list=mcda_list,
                        cba_list=cba_list,
                        vault_dir=vault_dir,
                        space_id=space_id,
                        for_export=False,
                    )
                    bundle, log_rec = case_migration.export_case_bundle(
                        space_dir,
                        vault,
                        space_id=space_id,
                        title=str(body.get("title") or active_space.get("name") or space_id),
                        lens=str(active_space.get("lens") or "research"),
                        destination_kind=str(body.get("destination_kind") or "local_file"),
                        destination_url=str(body.get("destination_url") or ""),
                        local_compute_confirmed=bool(body.get("local_compute_confirmed")),
                        include_private=bool(body.get("include_private")),
                        pseudonymize=bool(body.get("pseudonymize")),
                        consent=body.get("consent") if isinstance(body.get("consent"), dict) else None,
                        researcher=user,
                        mcda_list=mcda_list,
                        cba_list=cba_list,
                        game_theory_list=gt_list,
                        voting_list=vote_list,
                        triage_list=triage_list,
                        governance_data=gov,
                    )
                    self._send_json(
                        200,
                        {"bundle": bundle, "migration": log_rec, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                if path == "/api/migration/import":
                    bundle_obj = body.get("bundle")
                    if not isinstance(bundle_obj, dict):
                        raise case_migration.MigrationError("Provide a valid ct-pt-case-v1 JSON object in 'bundle'.")
                    imported, log_rec = case_migration.import_case_bundle(
                        space_dir,
                        bundle_obj,
                        researcher=user,
                        default_tlp=str(body.get("default_tlp") or "TLP:RED"),
                        create_mcda_draft=bool(body.get("create_mcda_draft", True)),
                    )
                    self._send_json(
                        200,
                        {"imported": imported, "migration": log_rec, "workspace": build_workspace_payload(vault_dir, space_id=space_id)},
                    )
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except case_migration.MigrationPrivacyError as exc:
                self._send_json(403, {"code": "tlp_blocked", "error": str(exc)})
            except case_migration.MigrationError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except ValueError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})

        def _handle_governance_post(self, path: str, body: Dict[str, Any]) -> None:
            """Handle CT-B106/CT-B107 governance endpoints (Decision Debt & Dissenting Opinions)."""
            space_id = str(body.get("space_id") or "default")
            user = str(body.get("researcher") or "")
            vault, _, space_dir = load_space_vault(vault_dir, space_id)
            try:
                if path == "/api/governance/debt/save":
                    saved = governance.save_decision_debt(space_dir, body, researcher=user, vault=vault)
                    self._send_json(200, {"debt": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/governance/debt/defer":
                    updated = governance.defer_decision_debt(
                        space_dir,
                        str(body.get("id") or body.get("debt_id") or ""),
                        new_due_date=str(body.get("new_due_date") or ""),
                        reason=str(body.get("reason") or ""),
                        researcher=user,
                    )
                    self._send_json(200, {"debt": updated, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/governance/debt/delete":
                    debt_id = str(body.get("id") or body.get("debt_id") or "")
                    governance.delete_decision_debt(space_dir, debt_id)
                    self._send_json(200, {"deleted": debt_id, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/governance/dissent/add":
                    saved = governance.record_dissent(space_dir, body, researcher=user, vault=vault)
                    self._send_json(200, {"dissent": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                if path == "/api/governance/dissent/resolve":
                    updated = governance.resolve_dissent(
                        space_dir,
                        str(body.get("id") or body.get("dissent_id") or ""),
                        action=str(body.get("action") or ""),
                        reason=str(body.get("override_reason") or body.get("reason") or ""),
                        researcher=user,
                    )
                    self._send_json(200, {"dissent": updated, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                    return
                self._send_json(404, {"error": f"Not found: {path}"})
            except governance.GovernanceInputError as exc:
                self._send_json(400, {"code": "bad_input", "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"error": str(exc).strip("'\"")})
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})

        def _handle_post(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_REQUEST_BYTES:
                # Refuse before reading: never buffer an unbounded body in memory.
                self.close_connection = True
                self._send_json(413, {"error": f"Request too large ({length // (1024 * 1024)} MB). Upload one file at a time, up to 100 MB each."})
                return
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON body"})
                return

            if parsed.path == "/api/system/ollama-key":
                self._configure_ollama_key(body)
                return

            if parsed.path == "/api/mcp/access":
                # What a connected AI program may read is decided on this computer, in this app's own page.
                if not self._from_this_computer():
                    self._send_json(403, {"error": "This can only be changed on the computer the app runs on. There you can also use the command: claimthinking mcp-access"})
                    return
                try:
                    mcp_access.allow(
                        vault_dir, str(body.get("client") or ""), str(body.get("level") or ""),
                        str(body.get("place") or ""), str(body.get("researcher") or ""),
                    )
                except mcp_access.AccessInputError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, {"programs": mcp_access.list_access(vault_dir)})
                return

            if parsed.path.startswith("/api/places/"):
                self._handle_places_post(parsed.path, body)
                return

            if parsed.path == "/api/privacy/label-missing":
                space_id = str(body.get("space_id") or "default")
                try:
                    space_dir, _ = resolve_space_dir(vault_dir, space_id)
                    n = label_missing(space_dir, str(body.get("level") or ""), str(body.get("researcher") or ""))
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                except (ValueError, OSError) as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, {"labelled": n, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                return

            if parsed.path == "/api/dev/restart":
                # Restart only from this computer, only from this app's own page, only in a
                # source checkout. A web page elsewhere must not be able to restart the app.
                if not self._from_this_computer():
                    self._send_json(403, {"error": "The app can only be restarted from a page on this computer."})
                    return
                if not devmode.restart_allowed():
                    self._send_json(403, {"error": "Restarting from the page is only available when the app runs from its source folder. Stop it in the terminal (Ctrl+C) and start it again."})
                    return
                # Plan the restart before answering: it waits 0.4 s, long enough to send this
                # answer, and a caller that has the answer knows the restart is already planned.
                devmode.schedule_restart(vault=vault_dir)
                self._send_json(202, {"restarting": True, "started_at": _CODE_WATCH.started_at})
                return

            if parsed.path == "/api/jobs":
                kind = str(body.get("kind") or "")
                space_id = str(body.get("space_id") or "default")
                params = body.get("params") if isinstance(body.get("params"), dict) else {}
                try:
                    vault, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                if kind == "index_sync":
                    fn, title = (lambda ctx: run_index_sync(ctx, vault, space_dir)), "Update search index"
                elif kind == "thematic_links":
                    fn, title = (lambda ctx: run_thematic(ctx, vault)), "Find related documents"
                elif kind == "digests":
                    mode = "llm" if params.get("mode") == "llm" else "extractive"
                    model = str(params.get("model") or "qwen4:35b-a3b")
                    route = self._route(space_id, model)
                    model = route.model or model
                    if mode == "llm":
                        try:
                            route.check_early(TLPLevel.CLEAR)  # is it the place the page showed?
                        except ModelCallRefused as exc:
                            self._send_refused(exc)
                            return
                    fn = lambda ctx: run_digests(ctx, vault, space_dir, mode, model, route, bool(params.get("rebuild_all")))
                    title = "Summarize documents" + (f" with {model}" if mode == "llm" else "")
                elif kind == "deep_search":
                    query = str(params.get("query") or "").strip()
                    if not query:
                        self._send_json(400, {"error": "params.query must not be empty."})
                        return
                    fn = lambda ctx: deep_search(query, vault, space_dir, progress=ctx.progress, should_cancel=ctx.should_cancel)
                    title = f"Deep search: {query[:60]}"
                else:
                    self._send_json(400, {"error": f"Unknown job kind: {kind}"})
                    return
                job = get_job_manager(vault_dir).submit(kind, fn, title=title, space_id=space_meta["id"], params=params)
                self._send_json(200, {"job": job})
                return

            if parsed.path.startswith("/api/jobs/") and parsed.path.endswith("/cancel"):
                job_id = parsed.path.split("/")[3]
                ok = get_job_manager(vault_dir).cancel(job_id)
                self._send_json(200 if ok else 409, {"cancelled": ok, "job": get_job_manager(vault_dir).get(job_id)})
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
                access_mode = str(body.get("access_mode") or "local_ollama")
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

            if parsed.path == "/api/ollama/warmup":
                model = str(body.get("model") or "qwen4:35b-a3b")
                try:
                    out = warmup_ollama_model(model=model)
                    self._send_json(200, out)
                except Exception as exc:
                    self._send_json(
                        502,
                        {
                            "warmed": False,
                            "error": str(exc),
                            "runtime_status": get_ollama_runtime_status(model=model),
                        },
                    )
                return

            if parsed.path == "/api/spaces":
                try:
                    user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                    sp = create_space(
                        vault_dir,
                        name=str(body.get("name") or "").strip(),
                        kind=str(body.get("kind") or "project").strip(),
                        description=str(body.get("description") or ""),
                        source_projects=body.get("source_projects") or [],
                        share_mode=str(body.get("share_mode") or "shareable_clear"),
                        space_id=body.get("id"),
                        lens=str(body.get("lens") or "research"),
                        template=str(body.get("template") or "blank"),
                        researcher=user,
                    )
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=user,
                        action="create_project_space",
                        prompt_summary=f"Created {sp['kind']} space '{sp['id']}' (sources={sp.get('source_projects') or []})",
                        agent_client="web-ui",
                        model_id="workspace-router",
                        verified_outcome=sp["kind"],
                    )
                    self._send_json(
                        200,
                        {
                            "space": sp,
                            "spaces": list_spaces(vault_dir),
                            "workspace": build_workspace_payload(vault_dir, space_id=sp["id"]),
                        },
                    )
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/hypotheses/consequence":
                space_id = str(body.get("space_id") or "default")
                hid = str(body.get("hypothesis_id") or (body.get("proposed") or {}).get("id") or "").strip()
                if not hid:
                    self._send_json(400, {"error": "Provide 'hypothesis_id'."})
                    return
                try:
                    vault, _, _ = load_space_vault(vault_dir, space_id)
                    conseq = analyze_hypothesis_consequences(
                        vault,
                        hypothesis_id=hid,
                        proposed=body.get("proposed") if isinstance(body.get("proposed"), dict) else None,
                    )
                    self._send_json(200, {"consequence": conseq})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/hypotheses/save":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    saved = save_hypothesis_markdown(
                        space_dir=space_dir,
                        payload=body,
                        vault=vault,
                        space_id=space_id,
                    )
                    updated_vault, _, _ = load_space_vault(vault_dir, space_id)
                    conseq = analyze_hypothesis_consequences(updated_vault, saved["id"])
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=user,
                        action="save_hypothesis",
                        prompt_summary=f"[{space_id}] Saved {saved['id']}: {saved['meta']['title']}",
                        agent_client="web-ui",
                        model_id="human-researcher",
                        tlp=saved["meta"]["tlp"],
                        verified_outcome=conseq["verdict"],
                    )
                    self._send_json(
                        200,
                        {
                            "saved": saved,
                            "consequence": conseq,
                            "workspace": build_workspace_payload(vault_dir, space_id=space_id),
                        },
                    )
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path.startswith("/api/reviews/"):
                self._handle_review_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/mcda/"):
                self._handle_mcda_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/cba/"):
                self._handle_cba_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/gametheory/"):
                self._handle_gametheory_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/voting/"):
                self._handle_voting_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/calibration/"):
                self._handle_calibration_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/triage/"):
                self._handle_triage_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/playbook/"):
                self._handle_playbook_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/migration/"):
                self._handle_migration_post(parsed.path, body)
                return

            if parsed.path.startswith("/api/governance/"):
                self._handle_governance_post(parsed.path, body)
                return

            if parsed.path == "/api/spaces/lens":
                sid = str(body.get("space_id") or "default")
                try:
                    updated = set_space_lens(vault_dir, sid, str(body.get("lens") or ""))
                    self._send_json(200, {"space": updated, "workspace": build_workspace_payload(vault_dir, space_id=sid)})
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/synthesis/propose":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "")
                hyp_ids = [str(x) for x in (body.get("hypothesis_ids") or []) if str(x).strip()]
                claim_ids = [str(x) for x in (body.get("claim_ids") or []) if str(x).strip()]
                vault, _, space_dir = load_space_vault(vault_dir, space_id)
                try:
                    result = propose_hypotheses(
                        vault,
                        space_dir,
                        hyp_ids,
                        claim_ids,
                        researcher_idea=str(body.get("idea") or "")[:2000],
                        model=str(body.get("model") or ""),
                        requested_by=user,
                        route=self._route(space_id, str(body.get("model") or "")),
                    )
                except SynthesisInputError as exc:
                    self._send_json(400, {"code": "bad_selection", "error": str(exc)})
                    return
                except ModelCallRefused as exc:
                    self._send_refused(exc)
                    return
                except ModelCallFailed as exc:
                    self._send_json(502, {"code": "model_failed", "error": str(exc)})
                    return
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action="propose_hypotheses",
                    prompt_summary=(
                        f"[{space_id}] Combine {', '.join(hyp_ids + claim_ids)}: "
                        f"{len(result['proposals'])} proposal(s)"
                    ),
                    agent_client="web-ui",
                    model_id=result["model"],
                    tlp=result["tlp"],
                    verified_outcome="no_usable_answer" if result["unusable_answer"] else "proposals_checked",
                )
                result["workspace"] = build_workspace_payload(vault_dir, space_id=space_id)
                self._send_json(200, result)
                return

            if parsed.path == "/api/hypotheses/open-questions/set-aside":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "researcher")
                question_id, undo = str(body.get("id") or ""), body.get("undo") is True
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    set_question_aside(space_dir, question_id, user, undo=undo)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown Project Space: {space_id}"})
                    return
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, find_open_questions(vault, space_dir))
                return

            if parsed.path == "/api/synthesis/decide":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "researcher")
                vault, _, space_dir = load_space_vault(vault_dir, space_id)
                try:
                    proposal, saved = decide_proposal(
                        vault,
                        space_dir,
                        str(body.get("id") or ""),
                        str(body.get("decision") or ""),
                        researcher=user,
                        edits=body.get("edits") if isinstance(body.get("edits"), dict) else None,
                        space_id=space_id,
                    )
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                    return
                except (ValueError, PermissionError) as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=user,
                    action=f"{proposal['status']}_proposal",
                    prompt_summary=f"[{space_id}] {proposal['id']} {proposal['status']}"
                    + (f" as {saved['id']}" if saved else ""),
                    agent_client="web-ui",
                    model_id="human-researcher",
                    tlp=str(proposal.get("tlp") or "TLP:RED"),
                    verified_outcome=proposal["status"],
                )
                self._send_json(200, {
                    "proposal": proposal,
                    "saved": saved,
                    "workspace": build_workspace_payload(vault_dir, space_id=space_id),
                })
                return

            if parsed.path in ("/api/annotations/create", "/api/annotations/update", "/api/annotations/delete"):
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "researcher")
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    if parsed.path.endswith("/create"):
                        ann = create_annotation(
                            space_dir,
                            vault,
                            source=str(body.get("source") or ""),
                            note=str(body.get("note") or ""),
                            page=body.get("page"),
                            paragraph=body.get("paragraph"),
                            exact=str(body.get("exact") or ""),
                            region=str(body.get("region") or ""),
                            links=body.get("links") if isinstance(body.get("links"), list) else [],
                            tlp=body.get("tlp"),
                            researcher=user,
                        )
                    elif parsed.path.endswith("/update"):
                        ann = update_annotation(
                            space_dir,
                            vault,
                            str(body.get("id") or ""),
                            note=body.get("note") if isinstance(body.get("note"), str) else None,
                            links=body.get("links") if isinstance(body.get("links"), list) else None,
                            researcher=user,
                        )
                    else:
                        delete_annotation(space_dir, str(body.get("id") or ""), researcher=user)
                        ann = {"id": str(body.get("id") or ""), "deleted": True}
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                    return
                except (TypeError, ValueError) as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, {"annotation": ann, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                return

            if parsed.path == "/api/hypotheses/add_ref":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "")
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    h = vault.hypotheses.get(str(body.get("id") or ""))
                    if h is not None and h.readonly_ref:
                        raise PermissionError(
                            f"'{h.id}' belongs to project '{h.origin_project}'. Clone it into this merged project first."
                        )
                    ref = body.get("ref") if isinstance(body.get("ref"), dict) else {}
                    saved = add_source_ref(space_dir, vault, str(body.get("id") or ""), ref, researcher=user, space_id=space_id)
                    if saved.get("already"):  # nothing changed: no new version, no workspace rebuild
                        self._send_json(200, {"saved": None, "already": True, "ref": saved["ref"]})
                        return
                    self._send_json(200, {"saved": saved, "ref": saved["ref"], "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/hypotheses/remove_ref":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or "")
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    h = vault.hypotheses.get(str(body.get("id") or ""))
                    if h is not None and h.readonly_ref:
                        raise PermissionError(
                            f"'{h.id}' belongs to project '{h.origin_project}'. Clone it into this merged project first."
                        )
                    saved = remove_source_ref(space_dir, vault, str(body.get("id") or ""), str(body.get("ref") or ""), researcher=user, space_id=space_id)
                    self._send_json(200, {"saved": saved, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc).strip("'\"")})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/ingest/upload":
                files = body.get("files") or []
                if not files:
                    self._send_json(400, {"error": "No files supplied"})
                    return
                if self._example_upload_refused(body):
                    return
                space_id = str(body.get("space_id") or "default")
                try:
                    space_dir, space_meta = resolve_space_dir(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                tlp_lvl = parse_tlp(body.get("tlp"), TLPLevel.RED)
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                # refresh=False lets the browser send files one by one (real per-file progress) and
                # rebuild the search index and related-document links once via /api/ingest/finalize.
                refresh = body.get("refresh", True) is not False
                ingested_ids: List[str] = []
                results: List[Dict[str, Any]] = []
                papers_dir = space_dir / "papers"

                with tempfile.TemporaryDirectory(prefix="ct_upload_") as tmpdir:
                    for item in files:
                        fname = Path(str(item.get("filename") or "document.txt")).name
                        try:
                            if item.get("content_base64"):
                                raw_bytes = base64.b64decode(item["content_base64"], validate=True)
                            else:
                                raw_bytes = str(item.get("text") or "").encode("utf-8")
                            suffix = check_upload(fname, raw_bytes)
                        except UploadRejected as rej:
                            results.append({"filename": fname, "status": "rejected", "code": rej.code, "http_status": rej.http_status, "error": str(rej)})
                            continue
                        except (ValueError, TypeError):
                            results.append({"filename": fname, "status": "rejected", "code": "unreadable", "http_status": 400, "error": f"'{fname}' could not be decoded."})
                            continue

                        try:
                            if suffix == ".bib":
                                entries = parse_bibtex_entries(raw_bytes.decode("utf-8", errors="replace"))
                                if not entries:
                                    results.append({"filename": fname, "status": "rejected", "code": "no_entries", "http_status": 400, "error": f"'{fname}' contains no BibTeX entries."})
                                    continue
                                for ent in entries:
                                    wanted = re.sub(r"[^a-zA-Z0-9_-]", "", str(ent.get("id") or "ref")) or "ref"
                                    ck = unique_citation_key(papers_dir, wanted)
                                    doc = ingest_document_to_vault(
                                        vault_dir=space_dir,
                                        citation_key=ck,
                                        title=str(ent.get("title") or ck),
                                        authors=ent.get("authors") or ["Unknown"],
                                        year=int(ent.get("year") or 0) if str(ent.get("year") or "").isdigit() else 0,
                                        pages=[PageText(page=1, text=str(ent.get("abstract") or ent.get("title") or ck))],
                                        venue=str(ent.get("journal") or ""),
                                        doi=str(ent.get("doi") or ""),
                                        tlp=tlp_lvl,
                                        abstract=str(ent.get("abstract") or ""),
                                        source_format="application/x-bibtex",
                                    )
                                    ingested_ids.append(doc.id)
                                    results.append({"filename": fname, **describe_ingested(doc, suffix, wanted if ck != wanted else None)})
                                continue

                            existing = find_document_by_hash(papers_dir, sha256_bytes(raw_bytes))
                            if existing is not None:
                                results.append({"filename": fname, **describe_existing(existing, suffix)})
                                continue
                            tmp_path = Path(tmpdir) / fname
                            tmp_path.write_bytes(raw_bytes)
                            stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(fname).stem).lower()[:32] or "doc"
                            wanted = re.sub(r"[^a-zA-Z0-9_-]", "_", str(item.get("citation_key") or stem)) or "doc"
                            ck = unique_citation_key(papers_dir, wanted)
                            doc = ingest_document_to_vault(
                                vault_dir=space_dir,
                                citation_key=ck,
                                title=str(item.get("title") or Path(fname).stem.replace("_", " ").title()),
                                authors=item.get("authors") or [user or "Researcher Upload"],
                                year=int(item.get("year") or datetime.now().year),
                                source_path=tmp_path,
                                tlp=tlp_lvl,
                            )
                            ingested_ids.append(doc.id)
                            results.append({"filename": fname, **describe_ingested(doc, suffix, wanted if ck != wanted else None)})
                        except Exception as exc:  # damaged PDF, encrypted PDF, unreadable file
                            results.append({
                                "filename": fname,
                                "status": "error",
                                "code": "unreadable",
                                "http_status": 422,
                                "error": f"'{fname}' could not be read ({exc.__class__.__name__}). Is it damaged or password-protected?",
                            })

                if not ingested_ids and not any(r.get("already_present") for r in results):
                    first = next((r for r in results if r.get("http_status")), {"http_status": 400, "error": "Nothing was added."})
                    self._send_json(int(first["http_status"]), {"error": first["error"], "results": results, "ingested_ids": []})
                    return

                if ingested_ids:
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=user,
                        action="multi_doc_upload",
                        prompt_summary=f"[{space_id}] Ingested {len(ingested_ids)} file(s): {', '.join(ingested_ids)}",
                        agent_client="web-ui",
                        model_id="dms-ingestion",
                        tlp=tlp_lvl.value,
                    )
                payload: Dict[str, Any] = {"ingested_ids": ingested_ids, "results": results}
                if refresh:
                    payload.update(self._refresh_after_ingest(space_id))
                self._send_json(200, payload)
                return

            if parsed.path == "/api/ingest/finalize":
                space_id = str(body.get("space_id") or "default")
                try:
                    payload = self._refresh_after_ingest(space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                self._send_json(200, payload)
                return

            if parsed.path == "/api/papers/attach_pdf":
                if self._example_upload_refused(body):
                    return
                space_id = str(body.get("space_id") or "default")
                paper_id = str(body.get("id") or "")
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                paper = vault.papers.get(paper_id)
                if paper is None or not paper.file_path:
                    self._send_json(404, {"error": f"Document '{paper_id}' not found in this project."})
                    return
                try:
                    data = base64.b64decode(str(body.get("content_base64") or ""), validate=True)
                except (ValueError, TypeError):
                    self._send_json(400, {"error": "The file could not be decoded."})
                    return
                quotes = [c.quote for c in vault.claims.values() if c.source == paper_id and c.quote]
                try:
                    result = attach_pdf_to_paper(
                        space_dir,
                        Path(paper.file_path),
                        data,
                        quotes=quotes,
                        filename=Path(str(body.get("filename") or "document.pdf")).name,
                        replace=bool(body.get("replace")),
                    )
                except UploadRejected as rej:
                    self._send_json(rej.http_status, {"error": str(rej), "code": rej.code})
                    return
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                    return
                except FileExistsError as exc:
                    self._send_json(409, {"error": str(exc)})
                    return
                except ValueError as exc:
                    self._send_json(422, {"error": str(exc)})
                    return
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=str(body.get("researcher") or ""),
                    action="attach_pdf",
                    prompt_summary=f"[{space_id}] Added PDF to {paper_id}",
                    agent_client="web-ui",
                    model_id="dms-ingestion",
                    tlp=paper.tlp.value,
                )
                self._send_json(200, {**result, "workspace": build_workspace_payload(vault_dir, space_id=space_id)})
                return

            if parsed.path == "/api/graph/auto-link":
                space_id = str(body.get("space_id") or "default")
                vault, _, _ = load_space_vault(vault_dir, space_id)
                use_emb = bool(body.get("use_ollama_embeddings", False))
                thematic = build_thematic_links(vault, use_ollama_embeddings=use_emb)
                llm_proposals = None
                if body.get("propose_with_ollama") and body.get("paper_id"):
                    try:
                        llm_proposals = propose_claims_with_local_ollama(
                            vault=vault,
                            paper_id=str(body["paper_id"]),
                            model=str(body.get("model") or "qwen4:35b-a3b"),
                            route=self._route(space_id, str(body.get("model") or "")),
                        )
                    except ModelCallRefused as exc:
                        llm_proposals = _refusal(exc)
                    except Exception as exc:
                        llm_proposals = {"error": str(exc)}
                self._send_json(200, {"thematic_links": thematic, "llm_proposals": llm_proposals})
                return

            if parsed.path == "/api/claims/status":
                cid = str(body.get("claim_id") or "")
                space_id = str(body.get("space_id") or "default")
                new_status = str(body.get("status") or "").lower()
                if new_status not in ("approved", "rejected", "candidate"):
                    self._send_json(400, {"error": "Invalid claim status"})
                    return
                vault, _, _ = load_space_vault(vault_dir, space_id)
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
                    prompt_summary=f"[{space_id}] Set claim {cid} status -> {new_status}",
                    agent_client="web-ui",
                    model_id="human-reviewer",
                    tlp=claim.tlp.value,
                )
                self._send_json(
                    200,
                    {
                        "claim_id": cid,
                        "status": new_status,
                        "workspace": build_workspace_payload(vault_dir, space_id=space_id),
                    },
                )
                return

            if parsed.path == "/api/claims/create":
                space_id = str(body.get("space_id") or "default")
                user = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "researcher")
                body.setdefault("researcher", user)
                try:
                    vault, _, space_dir = load_space_vault(vault_dir, space_id)
                    created = save_claim_from_passage(
                        vault=vault,
                        space_dir=space_dir,
                        payload=body,
                        space_id=space_id,
                    )
                    record_agent_event(
                        vault_dir=vault_dir,
                        researcher=user,
                        action="create_claim_from_passage",
                        prompt_summary=(
                            f"[{space_id}] Pinned {created['id']} ({created['polarity']} "
                            f"{created['hypothesis_id'] or 'unlinked'}) from {body.get('source')} p.{body.get('page', 1)}"
                        ),
                        agent_client="pdf-reader",
                        model_id="human-researcher",
                        verified_outcome=created["verification"]["status"],
                    )
                    self._send_json(
                        200,
                        {
                            "created": created,
                            "workspace": build_workspace_payload(vault_dir, space_id=space_id),
                        },
                    )
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if parsed.path == "/api/inbox":
                try:
                    task = create_inbox_task(
                        vault_dir=vault_dir,
                        title=str(body.get("title") or "Epistemic Research Task"),
                        task_type=str(body.get("task_type") or "counter_evidence"),
                        prompt=str(body.get("prompt") or ""),
                        execution_mode=str(body.get("execution_mode") or "mcp_subscription_handoff"),
                        tlp=str(body.get("tlp") or ""),
                        target_id=str(body.get("target_id") or ""),
                        created_by=str(body.get("researcher") or "researcher"),
                    )
                except PermissionError as exc:
                    self._send_json(403, {"error": str(exc)})
                    return
                self._send_json(200, {"task": task, "tasks": list_inbox_tasks(vault_dir)})
                return

            if parsed.path == "/api/inbox/run-local":
                tid = str(body.get("task_id") or "")
                model = str(body.get("model") or "qwen4:35b-a3b")
                tasks = list_inbox_tasks(vault_dir)
                target_task = next((t for t in tasks if t["id"] == tid), None)
                if target_task is None:
                    self._send_json(404, {"error": f"Task not found: {tid}"})
                    return
                try:
                    reply = ask_model(
                        [
                            {"role": "system", "content": "You are Claimthinking's local epistemic research assistant. Cite exact evidence and highlight counter-evidence."},
                            {"role": "user", "content": target_task["prompt"]},
                        ],
                        tlp=task_levels(vault_dir, [target_task])[tid],
                        model=model,
                        max_tokens=512,
                        temperature=0.1,
                        timeout=90,
                        # A task does not say which project it belongs to, so no decision covers it.
                        route=self._route(str(body.get("space_id") or "default"), model).without_decisions(),
                    )
                    out_txt = reply.text + (CUT_OFF_NOTE if reply.truncated else "")
                    done = complete_inbox_task(
                        vault_dir=vault_dir,
                        task_id=tid,
                        result_text=out_txt,
                        completed_by=f"{reply.provider}:{reply.model}",
                        citations_verified=False,
                    )
                    self._send_json(200, {"task": done, "tasks": list_inbox_tasks(vault_dir)})
                except ModelCallRefused as exc:
                    self._send_refused(exc)
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if parsed.path == "/api/copilot/sessions":
                space_id = str(body.get("space_id") or "default")
                action = str(body.get("action") or "create").lower()
                model = str(body.get("model") or "qwen4:35b-a3b")
                try:
                    _, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                except KeyError:
                    self._send_json(404, {"error": f"Unknown space: {space_id}"})
                    return
                if action == "delete":
                    sid = str(body.get("session_id") or "")
                    deleted = delete_session(space_dir, sid)
                    self._send_json(
                        200,
                        {
                            "deleted": deleted,
                            "sessions": list_sessions(space_dir, space_id=space_meta["id"]),
                        },
                    )
                    return
                sess = create_session(
                    space_dir=space_dir,
                    space_id=space_meta["id"],
                    title=str(body.get("title") or "New Research Chat"),
                    model=model,
                )
                self._send_json(
                    200,
                    {
                        "session": sess,
                        "sessions": list_sessions(space_dir, space_id=space_meta["id"]),
                    },
                )
                return

            if parsed.path == "/api/assistant/chat":
                message = str(body.get("message") or "").strip()
                if not message:
                    self._send_json(400, {"error": "Message must not be empty."})
                    return
                mode = str(body.get("mode") or "reflect")
                model = str(body.get("model") or "qwen4:35b-a3b")
                space_id = str(body.get("space_id") or "default")
                session_id = str(body.get("session_id") or "").strip() or None
                target_type = str(body.get("target_type") or "")
                target_id = str(body.get("target_id") or "")
                target_page = body.get("page")
                proposed_hyp = body.get("proposed_hypothesis") if isinstance(body.get("proposed_hypothesis"), dict) else None

                route = self._route(space_id, model)
                model = route.model or model
                vault, space_meta, space_dir = load_space_vault(vault_dir, space_id)
                active_session = load_session(
                    space_dir=space_dir,
                    session_id=session_id,
                    space_id=space_meta["id"],
                    model=model,
                    create_if_missing=True,
                )
                repo_root = find_repo_root(vault_dir) or find_repo_root(Path(__file__))
                ctx_limit = (
                    int(get_ollama_model_context_info(model=model)["active_num_ctx"])
                    if route.place.built_in else route.place.context_tokens
                )
                stable_context, focus_context, tlp_lvl = _build_copilot_context_parts(
                    vault=vault,
                    space_meta=space_meta,
                    repo_root=repo_root,
                    target_type=target_type,
                    target_id=target_id,
                    target_page=target_page,
                    mode=mode,
                    message=message,
                    proposed_hypothesis=proposed_hyp,
                    stable_budget_tokens=int(ctx_limit * 0.35),
                )
                source_search: Dict[str, Any] = {"status": "found"}
                method: Dict[str, Any] = {}
                try:
                    retrieval = retrieve_for_question(message, vault, space_dir, budget_tokens=int(ctx_limit * 0.15), method=method)
                    if not retrieval or retrieval == NOTHING_RETRIEVED:
                        source_search = {"status": "nothing_found"}
                    if method and not method["by_meaning"]:
                        source_search["words_only"] = method["note"]
                except SourceSearchError as exc:
                    source_search = {"status": "failed", "reason": str(exc)}
                    retrieval = (
                        "SOURCE SEARCH FAILED: the documents of this project could not be searched for this "
                        "question. Say so in your first sentence. Do not say that the documents contain nothing "
                        "about it, and do not cite a page that is not quoted in this context."
                    )
                if retrieval:
                    focus_context = "\n\n".join(x for x in (focus_context, retrieval) if x)
                full_context = "\n\n".join(x for x in (stable_context, focus_context) if x)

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

                num_predict = 700
                # What is sent holds every item of the project, the draft being edited and the earlier
                # chat, which may quote a document that is gone. A chat without a level is an old one.
                earlier = active_session.get("tlp") or (TLPLevel.RED if active_session.get("messages") else TLPLevel.CLEAR)
                draft = parse_tlp(proposed_hyp.get("tlp")) if proposed_hyp else TLPLevel.CLEAR
                now_level = strictest_tlp([tlp_lvl, draft])
                sent_level = strictest_tlp([now_level, earlier])
                refusal, refused = "", None

                def only_history() -> bool:
                    """Would the same question be allowed in a new chat?"""
                    try:
                        check_place(now_level, False, route.allowed())
                        return True
                    except ModelCallRefused:
                        return False

                try:
                    route.check_early(sent_level)
                except ModelCallRefused as exc:
                    refusal, refused = _chat_refusal(exc, exc.code != "place_changed" and only_history()), _refusal(exc)
                may_call_model = requests is not None and mode != "offline_only" and not refusal

                # Stable prefix (system + workspace grounding) stays byte-identical between turns so
                # Ollama can reuse the KV cache; per-turn focus goes into the current user message.
                system_with_grounding = (
                    f"{awareness['system_instruction']}\n\n"
                    f"LIVE PROJECT SPACE GROUNDING (ALWAYS CURRENT):\n{stable_context}"
                )
                cur_user_turn = (
                    f"[TASK MODE: {mode}]\n"
                    + (f"[FOCUS FOR THIS QUESTION]\n{focus_context}\n[/FOCUS]\n" if focus_context else "")
                    + message
                )

                # History may use what is left of num_ctx after the fixed prompt and the reply budget.
                fixed_est = estimate_tokens(system_with_grounding) + estimate_tokens(cur_user_turn) + 64
                history_budget = ctx_limit - num_predict - fixed_est
                prior_messages = active_session.get("messages") or []
                summary_text = str(active_session.get("compacted_summary") or "")
                compacted_upto = int(active_session.get("compacted_upto") or 0)
                summary_cost = estimate_tokens(summary_text) + 24 if summary_text else 0
                history_turns, _, trimmed_turns, _ = select_history_within_budget(
                    prior_messages,
                    budget_tokens=history_budget - summary_cost,
                    start_index=compacted_upto,
                )

                # Auto-compaction: when older turns no longer fit, fold them into a running summary
                # (same local model) instead of silently forgetting them. Keep only ~50% of the budget
                # as verbatim history afterwards so the next turns do not trigger compaction again.
                compaction: Optional[Dict[str, Any]] = None
                if trimmed_turns and may_call_model and history_budget > 0:
                    keep_turns, _, _, keep_from = select_history_within_budget(
                        prior_messages,
                        budget_tokens=max(0, history_budget // 2 - 600),
                        start_index=compacted_upto,
                    )
                    to_fold = [t for idx, t in eligible_history(prior_messages, compacted_upto) if idx < keep_from]
                    if to_fold:
                        new_summary = ""
                        try:
                            c_data = model_chat(
                                requests, route,
                                {
                                    "model": model,
                                    "stream": False,
                                    "think": False,
                                    "keep_alive": "10m",
                                    "options": {"temperature": 0.0, "num_predict": 400, "num_ctx": ctx_limit},
                                    "messages": build_compaction_prompt(summary_text, to_fold),
                                },
                                sent_level,
                                120,
                            )
                            # Half a summary would replace the turns it stands for, so it is not used.
                            if c_data.get("done_reason") != "length":
                                new_summary = ((c_data.get("message") or {}).get("content") or "").strip()
                        except Exception:
                            new_summary = ""
                        if new_summary:
                            compaction = {"summary": new_summary, "upto": keep_from, "turns": len(to_fold)}
                            summary_text = new_summary
                            history_turns = keep_turns
                            trimmed_turns = 0

                if summary_text:
                    system_with_grounding += (
                        "\n\nEARLIER CONVERSATION SUMMARY (auto-compacted by the local model; AI synthesis, "
                        f"not verified evidence):\n{summary_text}"
                    )

                ollama_messages = (
                    [{"role": "system", "content": system_with_grounding}]
                    + history_turns
                    + [{"role": "user", "content": cur_user_turn}]
                )

                reply_text = ""
                no_answer_reason = ""
                source_mode = "deterministic_offline_advisor"
                timing: Dict[str, Any] = {}
                measured_prompt_tokens: Optional[int] = None
                measured_eval_tokens: Optional[int] = None
                if may_call_model:
                    t0 = time.perf_counter()
                    try:
                        data_j = model_chat(
                            requests, route,
                            {
                                "model": model,
                                "stream": False,
                                "think": False,
                                "keep_alive": "10m",
                                "options": {
                                    "temperature": 0.15,
                                    "num_predict": num_predict,
                                    "num_ctx": ctx_limit,
                                },
                                "messages": ollama_messages,
                            },
                            sent_level,
                            120,
                        )
                        reply_text = ((data_j.get("message") or {}).get("content") or "").strip()
                        load_ns = data_j.get("load_duration") or 0
                        tot_ns = data_j.get("total_duration") or 0
                        measured_prompt_tokens = data_j.get("prompt_eval_count")
                        measured_eval_tokens = data_j.get("eval_count")
                        timing = {
                            "load_sec": round(load_ns / 1e9, 2) if load_ns else 0.0,
                            "total_sec": round(tot_ns / 1e9, 2) if tot_ns else round(time.perf_counter() - t0, 2),
                        }
                        if reply_text:
                            source_mode = f"ollama:{model}" if route.place.built_in else f"ai:{route.place.id}:{model}"
                            if data_j.get("done_reason") == "length":
                                reply_text += CUT_OFF_NOTE
                        else:
                            no_answer_reason = f"The model '{model}' returned an empty answer. Ask again or choose another model."
                    except ModelCallRefused as exc:  # a cloud model behind the local address
                        refusal, refused = _chat_refusal(exc, exc.code != "place_changed" and only_history()), _refusal(exc)
                    except Exception as exc:
                        reply_text = ""
                        no_answer_reason = _model_failure_reason(exc, model)

                if not reply_text:
                    hyp_lines = [
                        f"- {h.id} ({h.status.value if h.counter_evidence_checked else 'untested'}, {h.tlp.value}): {h.title}"
                        for hid in sorted(vault.hypotheses)
                        for h in [vault.hypotheses[hid]]
                    ]
                    reply_text = (
                        (  # first why there is no answer of a model, then what the app knows without one
                            refusal
                            or no_answer_reason
                            or "No model was asked, because offline mode is on or the Python package 'requests' is missing."
                        )
                        + f"\n\n[Grounded Workspace Summary · Space '{space_meta['name']}' · {model}]\n"
                        f"Active Hypotheses ({len(vault.hypotheses)}):\n"
                        + ("\n".join(hyp_lines) if hyp_lines else "- None yet")
                        + f"\n\nRouting guidance: {awareness['edge_vs_local_vs_frontier_advice']}"
                    )

                # A model writes quotation marks around words that no page holds, so code checks each
                # quote (AGENTS.md §2.2). A failing check must not cost the researcher the answer.
                quote_check: Optional[Dict[str, Any]] = None
                if source_mode != "deterministic_offline_advisor":
                    try:
                        quote_check = check_reply_quotes(reply_text, vault, question=message)
                    except Exception:
                        traceback.print_exc()
                        quote_check = {"failed": True, "quotes": [], "verified": 0, "unverified": 0}

                context_window = build_context_window_metrics(
                    system_text=awareness["system_instruction"],
                    workspace_context_text=full_context,
                    history_turns=history_turns,
                    current_user_text=cur_user_turn,
                    reply_text=reply_text,
                    ctx_limit=ctx_limit,
                    measured_prompt_tokens=measured_prompt_tokens,
                    measured_eval_tokens=measured_eval_tokens,
                    trimmed_turns=trimmed_turns,
                    sent_to_model=source_mode != "deterministic_offline_advisor",
                    reserved_output_tokens=num_predict,
                    compacted_turns=int(active_session.get("compacted_turns") or 0)
                    + (compaction["turns"] if compaction else 0),
                    summary_text=summary_text,
                )

                updated_session = append_turn_to_session(
                    space_dir=space_dir,
                    space_id=space_meta["id"],
                    session_id=active_session["id"],
                    user_message=message,
                    assistant_reply=reply_text,
                    source_mode=source_mode,
                    model=model,
                    timing=timing,
                    context_window=context_window,
                    compaction=compaction,
                    source_search=source_search,
                    tlp=sent_level.value,
                    quote_check=quote_check,
                )

                researcher = str(body.get("researcher") or self.headers.get("X-Claimthinking-User") or "")
                record_agent_event(
                    vault_dir=vault_dir,
                    researcher=researcher,
                    action="copilot_assist",
                    prompt_summary=f"[{space_id}/{mode}/{updated_session['id']}] {message[:110]}",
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
                        "refused": refused,
                        "source_search": source_search,
                        "quote_check": quote_check,
                        "session": updated_session,
                        "sessions": list_sessions(space_dir, space_id=space_meta["id"]),
                        "context_window": context_window,
                        "self_awareness": awareness,
                        "timing": timing,
                        "ollama_status": get_ollama_runtime_status(model=model) if route.place.built_in else None,
                        "context_summary": {
                            "space_id": space_meta["id"],
                            "space_name": space_meta["name"],
                            "hypotheses": len(vault.hypotheses),
                            "papers": len(vault.papers),
                            "claims": len(vault.claims),
                            "codebase_included": repo_root is not None,
                        },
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
    devmode.write_run_file(host, port, Path(vault_dir))
    print(f"Claimthinking Visualization Studio serving vault '{vault_dir}' at http://{host}:{port}")
    commit = _CODE_WATCH.loaded_commit
    if devmode.repo_root() is not None:
        print(f"Code loaded{f' at commit {commit}' if commit else ''}. To restart with newer code: python3 scripts/restart_app.py --port {port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Claimthinking server.")
    finally:
        devmode.remove_run_file(port)
        server.server_close()
