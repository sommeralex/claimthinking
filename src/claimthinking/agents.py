"""Agent Traffic Light, TLP-Aware Model Router, and Shared Lab Economics Ledger.

Enforces deterministic governance over multi-agent token burn, protects TLP:RED
confidential research on local models (e.g., qwen4:35b-a3b), and quantifies how
labs sharing a single EUR 100/mo frontier seat save cost via hybrid offloading.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import TLPLevel


@dataclass
class TrafficLightDecision:
    """Deterministic Agent Traffic Light evaluation."""

    level: str                    # GREEN | AMBER | RED
    mode: str                     # single_agent | orchestrated_subagents | agent_fleet
    allowed_without_approval: bool
    requires_explicit_approval: bool
    blocked_reason: str
    selected_model: str
    privacy_status: str
    estimated_tokens: int
    estimated_cost_eur: float
    rationale: str


def evaluate_agent_traffic_light(
    num_items: int,
    has_machine_verifier: bool,
    tlp: TLPLevel = TLPLevel.CLEAR,
    requires_frontier_reasoning: bool = False,
    independent_subtasks: bool = True,
    max_spend_eur: float = 0.0,
    local_model: str = "ollama:qwen4:35b-a3b",
    frontier_model: str = "shared-seat:claude-frontier",
) -> TrafficLightDecision:
    """Evaluate task scope against deterministic Agent Traffic Light rules."""
    # Privacy Firewall takes absolute precedence over model preference
    if not tlp.allows_cloud_llm:
        selected_model = local_model
        privacy_status = f"LOCAL_ONLY_ENFORCED ({tlp.value} stays on this computer unless the researcher allows another place)"
        cost_per_1k = 0.0
    elif requires_frontier_reasoning:
        selected_model = frontier_model
        privacy_status = f"CLOUD_ELIGIBLE ({tlp.value})"
        cost_per_1k = 0.008  # conservative blended EUR/1k tokens reference estimate
    else:
        selected_model = local_model
        privacy_status = f"LOCAL_FIRST_DEFAULT ({tlp.value})"
        cost_per_1k = 0.0

    # Anthropic multi-agent multiplier rule: multi-agent runs consume ~15x tokens
    if num_items <= 3 or not independent_subtasks:
        est_tokens = max(1500, num_items * 2200)
        est_cost = round((est_tokens / 1000.0) * cost_per_1k, 4)
        return TrafficLightDecision(
            level="GREEN",
            mode="single_agent",
            allowed_without_approval=True,
            requires_explicit_approval=False,
            blocked_reason="",
            selected_model=selected_model,
            privacy_status=privacy_status,
            estimated_tokens=est_tokens,
            estimated_cost_eur=est_cost,
            rationale=(
                "Sequential or small scope; single agent avoids 15x multi-agent token overhead."
            ),
        )

    if num_items <= 15 and independent_subtasks:
        est_tokens = num_items * 3800
        est_cost = round((est_tokens / 1000.0) * cost_per_1k, 4)
        return TrafficLightDecision(
            level="AMBER",
            mode="orchestrated_subagents",
            allowed_without_approval=False,
            requires_explicit_approval=True,
            blocked_reason="",
            selected_model=selected_model,
            privacy_status=privacy_status,
            estimated_tokens=est_tokens,
            estimated_cost_eur=est_cost,
            rationale=(
                f"{num_items} independent items split cleanly across bounded sub-agents "
                "using the shared deterministic MCP verifier. Requires upfront user approval."
            ),
        )

    # Broad sweep (> 15 items): Agent Fleet -> HARD RULE: requires machine verifier!
    est_tokens = num_items * 12000
    est_cost = round((est_tokens / 1000.0) * cost_per_1k, 4)
    if not has_machine_verifier:
        return TrafficLightDecision(
            level="RED",
            mode="agent_fleet",
            allowed_without_approval=False,
            requires_explicit_approval=True,
            blocked_reason=(
                "HARD BLOCK: Agent Fleets without a deterministic machine verifier are "
                "prohibited because mutually agreeing agents manufacture certainty, not knowledge."
            ),
            selected_model=selected_model,
            privacy_status=privacy_status,
            estimated_tokens=est_tokens,
            estimated_cost_eur=est_cost,
            rationale="Rejected by Agent Traffic Light Rule 10 (no machine verifier).",
        )

    if est_cost > max_spend_eur and cost_per_1k > 0:
        return TrafficLightDecision(
            level="RED",
            mode="agent_fleet",
            allowed_without_approval=False,
            requires_explicit_approval=True,
            blocked_reason=(
                f"Estimated cost EUR {est_cost:.2f} exceeds hard spend cap EUR {max_spend_eur:.2f}. "
                "Route to local model or raise cap explicitly."
            ),
            selected_model=selected_model,
            privacy_status=privacy_status,
            estimated_tokens=est_tokens,
            estimated_cost_eur=est_cost,
            rationale="Exceeds hard spend cap.",
        )

    return TrafficLightDecision(
        level="RED",
        mode="agent_fleet",
        allowed_without_approval=False,
        requires_explicit_approval=True,
        blocked_reason="",
        selected_model=selected_model,
        privacy_status=privacy_status,
        estimated_tokens=est_tokens,
        estimated_cost_eur=est_cost,
        rationale=(
            f"Broad sweep ({num_items} items) with deterministic machine verifier ready. "
            "Requires explicit user authorization and stopping condition."
        ),
    )


def simulate_shared_lab_economics(
    researchers: int = 4,
    papers_per_month_per_researcher: int = 25,
    confidential_ratio: float = 0.45,
    frontier_seat_eur_month: float = 100.0,
) -> Dict[str, Any]:
    """Calculate lab-wide economics comparing Pure Frontier Cloud vs. Hybrid Claimthinking Mesh.

    Models a realistic research group sharing one EUR 100/mo frontier seat while offloading
    confidential TLP:RED documents and routine extraction/triage to local models (qwen4:35b-a3b).
    """
    total_papers = max(1, researchers * papers_per_month_per_researcher)
    confidential_papers = round(total_papers * confidential_ratio)
    public_papers = total_papers - confidential_papers

    # Naive cloud model: each researcher pays EUR 100/mo seat and leaks TLP:RED docs to cloud
    naive_monthly_eur = round(researchers * frontier_seat_eur_month, 2)

    # Hybrid Claimthinking model:
    # - 100% of TLP:RED papers stay local (0 cloud cost)
    # - ~85% of public-paper routine extraction/embedding/reranking runs locally (0 cloud cost)
    # - ~15% of public-paper hard synthesis/formalization uses the 1 shared EUR 100/mo seat
    local_handled_papers = confidential_papers + round(public_papers * 0.85)
    frontier_escalated_papers = total_papers - local_handled_papers
    hybrid_monthly_eur = round(frontier_seat_eur_month, 2)
    per_researcher_eur = round(hybrid_monthly_eur / max(1, researchers), 2)
    savings_eur = round(max(0.0, naive_monthly_eur - hybrid_monthly_eur), 2)
    savings_pct = round((savings_eur / naive_monthly_eur) * 100.0, 1) if naive_monthly_eur else 0.0

    # Estimated shared quota utilization (assuming 1 shared seat handles ~80 hard escalations/mo comfortably)
    shared_seat_load_pct = round(min(200.0, (frontier_escalated_papers / 80.0) * 100.0), 1)

    return {
        "inputs": {
            "researchers": researchers,
            "papers_per_month_per_researcher": papers_per_month_per_researcher,
            "confidential_ratio": confidential_ratio,
            "frontier_seat_eur_month": frontier_seat_eur_month,
        },
        "total_papers_per_month": total_papers,
        "confidential_papers_airgapped": confidential_papers,
        "local_handled_papers": local_handled_papers,
        "frontier_escalated_papers": frontier_escalated_papers,
        "naive_all_cloud_eur_month": naive_monthly_eur,
        "hybrid_shared_eur_month": hybrid_monthly_eur,
        "hybrid_per_researcher_eur": per_researcher_eur,
        "monthly_savings_eur": savings_eur,
        "monthly_savings_pct": savings_pct,
        "shared_seat_load_pct": shared_seat_load_pct,
        "privacy_guarantee": (
            f"{confidential_papers} confidential TLP:RED paper(s)/month never leave local hardware."
        ),
    }


def run_maxim_counter_probe(query: str, maxims: List[str], search_fn) -> Dict[str, Any]:
    """Run the identical search query with vs. without maxims to expose methodological bias."""
    with_maxims = search_fn(query, maxims=maxims)
    without_maxims = search_fn(query, maxims=[])

    with_ids = [h.doc_id for h in with_maxims.evidenced_hits]
    without_ids = [h.doc_id for h in without_maxims.evidenced_hits]

    return {
        "query": query,
        "maxims": maxims,
        "with_maxims_order": with_ids,
        "without_maxims_order": without_ids,
        "order_changed": with_ids != without_ids,
        "with_maxims_top": [
            {"id": h.doc_id, "score": h.score, "citation": f"{h.citation_key} p.{h.page}"}
            for h in with_maxims.evidenced_hits[:5]
        ],
        "without_maxims_top": [
            {"id": h.doc_id, "score": h.score, "citation": f"{h.citation_key} p.{h.page}"}
            for h in without_maxims.evidenced_hits[:5]
        ],
    }


def build_model_self_awareness(
    model_name: str,
    saved_runs: List[Dict[str, Any]],
    reference_profiles: List[Dict[str, Any]],
    tlp: TLPLevel = TLPLevel.CLEAR,
) -> Dict[str, Any]:
    """Return an honest, benchmark-backed self-awareness card and system instruction for an LLM."""
    norm = (model_name or "qwen4:35b-a3b").strip()
    is_edge = any(k in norm.lower() for k in ("7b", "8b", "3b", "4b", "mini", "edge")) and "35b" not in norm.lower()
    matched_run = next((r for r in saved_runs if r.get("model") == norm), None)
    if matched_run is None and not is_edge:
        matched_run = next((r for r in saved_runs if "frontier" not in str(r.get("origin", ""))), None)
    frontier_run = next((r for r in saved_runs if "frontier" in str(r.get("origin", ""))), None)

    ref_id = "edge-small-7b" if is_edge else "qwen4:35b-a3b"
    ref_prof = next((p for p in reference_profiles if p.get("id") == ref_id), None)

    measured_score_text = (
        f"{matched_run['passed_cases']}/{matched_run['total_cases']} ({round(matched_run['overall_score'] * 100)}%)"
        if matched_run
        else "Unmeasured locally — using reference guidance"
    )
    frontier_text = (
        f"{frontier_run['model']} {frontier_run['passed_cases']}/{frontier_run['total_cases']} ({round(frontier_run['overall_score'] * 100)}%)"
        if frontier_run
        else "Frontier baseline (~95%)"
    )

    strengths = list((ref_prof or {}).get("strengths") or [
        "100% localhost execution (TLP:RED confidential drafts safe).",
        "Fast verbatim passage triage and initial hypothesis brainstorming.",
    ])
    weaknesses = list((ref_prof or {}).get("limitations") or [
        "May wrap conversational text around strict structured JSON or slip on cross-unit conversions.",
    ])

    if not tlp.allows_cloud_llm:
        tier_advice = (
            f"This uses {tlp.value} items, so it stays on this computer unless the researcher allowed another place "
            f"for this project, even when Frontier models score higher on complex formal schemas ({frontier_text})."
        )
    elif is_edge:
        tier_advice = (
            f"Compact edge model ({norm}) is ideal for quick offline keyword tagging on 8-16 GB laptops, "
            "but escalate hypothesis falsification & multi-paper reflection to qwen4:35b-a3b (local) or Frontier (TLP:CLEAR)."
        )
    else:
        tier_advice = (
            f"Local MoE ({norm}, measured {measured_score_text}) handles document summarization, quote lookup, and first-pass "
            f"counter-evidence well. Escalate multi-paper structural formalization (TLP:CLEAR only) to Frontier ({frontier_text}). "
            "Always let deterministic code verify exact quotes and SI unit arithmetic."
        )

    system_instruction = (
        f"You are Claimthinking's Local Research & Codebase Assistant running on '{norm}' (measured epistemic score: {measured_score_text}).\n"
        f"Current confidentiality scope: {tlp.value} ({'never suggest copying this into another service' if not tlp.allows_cloud_llm else 'public'}).\n"
        f"KNOW YOUR OWN LIMITS: {tier_advice}\n"
        "STRICT RULES:\n"
        "1. Answer directly from the WORKSPACE HYPOTHESES, PAPERS, CLAIMS, CONSEQUENCE GRAPH, and CODEBASE ARCHITECTURE provided in the prompt—do NOT ask the user to supply context that is already listed below.\n"
        "2. Respond in the same language as the user's request (German or English), keeping claim/hypothesis IDs accurate.\n"
        "3. Never fabricate quotes or page numbers; cite verbatim excerpts and exact page numbers.\n"
        "4. When reflecting on a hypothesis change or follow-on dependency, clearly assess supporting/contradicting papers, Popper falsification criteria, and downstream ripple risks.\n"
        "5. State openly if a task exceeds reliable local limits (complex formal math, multi-paper synthesis) vs. where Frontier AI helps."
    )

    return {
        "model": norm,
        "tier": "edge_small" if is_edge else "local_moe",
        "tlp": tlp.value,
        "cloud_allowed": tlp.allows_cloud_llm,
        "measured_score_text": measured_score_text,
        "frontier_reference": frontier_text,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "edge_vs_local_vs_frontier_advice": tier_advice,
        "system_instruction": system_instruction,
    }


def create_safe_feature_branch_proposal(
    repo_root: Path,
    title: str,
    rationale: str,
    target_modules: Optional[List[str]] = None,
    detected_by: str = "local_copilot",
    create_branch: bool = False,
) -> Dict[str, Any]:
    """Draft a structured feature proposal—optionally on an isolated `ai-draft/*` branch, never on `main`."""
    clean_title = (title or "").strip()
    if not clean_title:
        raise ValueError("Feature proposal title must not be empty.")
    slug = re.sub(r"[^a-z0-9]+", "-", clean_title.lower()).strip("-")[:40] or "enhancement"
    branch_name = f"ai-draft/{slug}"
    modules = target_modules or ["src/claimthinking/"]
    proposal_rel = Path("docs") / "proposals" / f"{slug}.md"

    content = (
        f"# Feature Proposal: {clean_title}\n\n"
        f"- **Proposed Branch:** `{branch_name}` (never merged to `main` without CI + human review)\n"
        f"- **Detected By:** `{detected_by}`\n"
        f"- **Candidate Modules:** {', '.join(f'`{m}`' for m in modules)}\n\n"
        "## Rationale & Research Need\n\n"
        f"{rationale.strip() or 'Identified during local document/graph reflection.'}\n\n"
        "## Acceptance Verification Checklist\n\n"
        "- [ ] Deterministic unit test added under `tests/`\n"
        "- [ ] English-only documentation & `docs/FEATURES.md` entry added\n"
        "- [ ] TLP privacy firewall & quote verification rules preserved\n"
    )

    result: Dict[str, Any] = {
        "branch": branch_name,
        "main_protected": True,
        "branch_created": False,
        "proposal_path": str(proposal_rel),
        "markdown": content,
        "note": "Preview ready. Enable 'Create isolated ai-draft branch' to commit spec safely off main.",
    }

    if not create_branch:
        return result

    if not (repo_root / ".git").exists():
        raise RuntimeError("Repository .git directory not found; cannot create ai-draft branch.")

    # Refuse to disturb dirty main working tree cleanly
    status = subprocess.run(["git", "-C", str(repo_root), "status", "--porcelain"], capture_output=True, text=True)
    if status.stdout.strip():
        raise RuntimeError(
            "Working tree has uncommitted edits; commit or stash them before spawning an ai-draft/* branch."
        )

    cur_branch = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    try:
        subprocess.run(
            ["git", "-C", str(repo_root), "checkout", "-B", branch_name],
            capture_output=True,
            text=True,
            check=True,
        )
        prop_abs = repo_root / proposal_rel
        prop_abs.parent.mkdir(parents=True, exist_ok=True)
        prop_abs.write_text(content, encoding="utf-8")
        subprocess.run(["git", "-C", str(repo_root), "add", str(proposal_rel)], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(repo_root), "commit", "-m", f"ai-draft: propose {clean_title[:60]}"],
            check=True,
            capture_output=True,
            text=True,
        )
        result["branch_created"] = True
        result["note"] = f"Committed proposal safely on isolated branch '{branch_name}' and returned to '{cur_branch}'."
    finally:
        subprocess.run(["git", "-C", str(repo_root), "checkout", cur_branch], capture_output=True)

    return result
