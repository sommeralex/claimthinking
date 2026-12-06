"""Hypothesis Editor & Deterministic Consequence Graph Engine.

Allows researchers to create, revise, and simulate changes to hypotheses cleanly in
plain-text Markdown inside their active Project Space (never mutating read-only source
projects inside Cross-Project Bridges), and calculates deterministic ripple effects across
upstream claims, unit intervals, follow-on hypotheses, and ACH rankings.
"""

from __future__ import annotations

import copy
import re
from collections import deque
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .graph import ResearchVault
from .hypothesis_provenance import (
    format_source_ref,
    normalize_source_refs,
    parse_source_ref,
    snapshot_previous_version,
    split_paragraphs,
)
from .models import ApprovalStatus, Hypothesis, HypothesisStatus, TLPLevel, VerificationStatus
from .units import analyze_quantity_consistency, to_canonical_interval
from .utils import dump_frontmatter


def _clean_id_list(val: Any) -> List[str]:
    if isinstance(val, str):
        raw = [x.strip() for x in val.split(",") if x.strip()]
    elif isinstance(val, list):
        raw = [str(x).strip() for x in val if str(x).strip()]
    else:
        raw = []
    seen: List[str] = []
    for item in raw:
        if item not in seen:
            seen.append(item)
    return seen


def next_hypothesis_id(vault: ResearchVault, prefix: str = "H") -> str:
    """Return the next unused sequential hypothesis ID (e.g., H-005 or BX-001)."""
    clean_prefix = re.sub(r"[^A-Za-z0-9]", "", prefix or "H").upper() or "H"
    max_num = 0
    pat = re.compile(rf"^{re.escape(clean_prefix)}-(\d+)$", re.I)
    for hid in vault.hypotheses:
        m = pat.match(hid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{clean_prefix}-{max_num + 1:03d}"


def save_hypothesis_markdown(
    space_dir: Path,
    payload: Dict[str, Any],
    vault: Optional[ResearchVault] = None,
    space_id: str = "default",
) -> Dict[str, Any]:
    """Create or update a hypothesis Markdown file strictly inside `space_dir/hypotheses/`."""
    raw_id = str(payload.get("id") or "").strip()
    if not raw_id:
        if vault is not None:
            prefix = "BX" if vault.space_kind == "bridge" else "H"
            raw_id = next_hypothesis_id(vault, prefix=prefix)
        else:
            raw_id = "H-001"

    safe_id = re.sub(r"[^A-Za-z0-9_-]", "-", raw_id).strip("-")
    if not safe_id:
        raise ValueError("Invalid hypothesis ID.")

    if vault is not None and safe_id in vault.hypotheses:
        existing = vault.hypotheses[safe_id]
        if existing.readonly_ref:
            raise PermissionError(
                f"Hypothesis '{safe_id}' is a read-only reference from '{existing.origin_project}'. "
                "Create a new hypothesis ID inside this Bridge Instance so original projects stay intact."
            )

    title = str(payload.get("title") or "").strip()
    statement = str(payload.get("statement") or "").strip()
    if not title or not statement:
        raise ValueError("Both 'title' and 'statement' are required.")

    status_raw = str(payload.get("status") or "open").strip().lower()
    if status_raw not in {s.value for s in HypothesisStatus}:
        status_raw = HypothesisStatus.OPEN.value

    tlp_raw = str(payload.get("tlp") or TLPLevel.CLEAR.value).strip().upper()
    if tlp_raw not in {t.value for t in TLPLevel}:
        tlp_raw = TLPLevel.CLEAR.value

    existing_hyp = vault.hypotheses.get(safe_id) if vault is not None else None
    t_in = payload.get("toulmin") if isinstance(payload.get("toulmin"), dict) else {}
    existing_t = asdict(existing_hyp.toulmin) if existing_hyp is not None else {}

    toulmin = {
        "claim": str(t_in.get("claim") or statement or existing_t.get("claim") or title),
        "grounds": _clean_id_list(t_in.get("grounds") if "grounds" in t_in else existing_t.get("grounds") or []),
        "warrant": str(t_in.get("warrant") if "warrant" in t_in else existing_t.get("warrant") or ""),
        "backing": str(t_in.get("backing") if "backing" in t_in else existing_t.get("backing") or ""),
        "qualifier": str(t_in.get("qualifier") if "qualifier" in t_in else existing_t.get("qualifier") or ""),
        "rebuttal": str(t_in.get("rebuttal") if "rebuttal" in t_in else existing_t.get("rebuttal") or ""),
    }

    counter_checked = bool(payload.get("counter_evidence_checked", False))
    now_iso = datetime.now(timezone.utc).isoformat()
    editor = str(payload.get("researcher") or payload.get("author") or "").strip()

    def _keep(key: str, existing_val: Any) -> Any:
        return payload.get(key) if key in payload else existing_val

    # Keep the first date the counter-evidence search was confirmed instead of re-stamping it on every save.
    prev_checked_at = existing_hyp.counter_evidence_checked_at if existing_hyp is not None else None
    depends_on = [x for x in _clean_id_list(payload.get("depends_on")) if x != safe_id]
    conflicts_with = [x for x in _clean_id_list(payload.get("conflicts_with")) if x != safe_id]
    # The editor form does not send tags; keep existing ones instead of silently wiping them.
    tags = _clean_id_list(_keep("tags", list(existing_hyp.tags) if existing_hyp is not None else []))

    meta = {
        "id": safe_id,
        "title": title,
        "statement": statement,
        "status": status_raw,
        "tlp": tlp_raw,
        "project_id": space_id,
        "competing_group": str(payload.get("competing_group") or (existing_hyp.competing_group if existing_hyp else "")).strip(),
        "falsification_criterion": str(payload.get("falsification_criterion") or "").strip(),
        "counter_evidence_checked": counter_checked,
        "counter_evidence_checked_at": (
            (prev_checked_at or datetime.now(timezone.utc).date().isoformat()) if counter_checked else None
        ),
        "depends_on": depends_on,
        "conflicts_with": conflicts_with,
        "toulmin": toulmin,
        "tags": tags,
        # Provenance: the creator never changes; every save records who edited, when and why.
        # Hypotheses written before provenance tracking keep an empty author ("unknown") rather than
        # crediting whoever happens to edit them first.
        # `created_by` lets a proposal accepted by the researcher credit the AI that wrote it; the
        # researcher who accepted it is recorded as the editor.
        "author": (
            existing_hyp.author if existing_hyp is not None
            else (str(payload.get("created_by") or "").strip() or editor)
        ) or ("unknown" if existing_hyp is None else ""),
        "last_edited_by": editor or (existing_hyp.last_edited_by if existing_hyp is not None else "") or "unknown",
        "created_at": (existing_hyp.created_at if existing_hyp is not None else "") or (now_iso if existing_hyp is None else ""),
        "updated_at": now_iso,
        "version": (existing_hyp.version + 1) if existing_hyp is not None else 1,
        "change_note": str(payload.get("change_note") or "").strip(),
        "author_context": str(_keep("author_context", existing_hyp.author_context if existing_hyp is not None else "") or "").strip(),
        "source_refs": normalize_source_refs(_keep("source_refs", list(existing_hyp.source_refs) if existing_hyp is not None else [])),
        "derived_from": [
            x for x in _clean_id_list(_keep("derived_from", list(existing_hyp.derived_from) if existing_hyp is not None else []))
            if x != safe_id
        ],
    }

    body_text = str(payload.get("notes") or (existing_hyp.raw_body if existing_hyp else "")).strip()
    hyps_dir = Path(space_dir) / "hypotheses"
    hyps_dir.mkdir(parents=True, exist_ok=True)
    target_path = (
        Path(existing_hyp.file_path)
        if existing_hyp is not None and existing_hyp.file_path and not existing_hyp.readonly_ref
        else hyps_dir / f"{safe_id}.md"
    )
    if existing_hyp is not None and target_path.exists():
        snapshot_previous_version(target_path, safe_id, existing_hyp.version)
    target_path.write_text(dump_frontmatter(meta, body_text or f"Hypothesis {safe_id}: {statement}\n"), encoding="utf-8")

    return {"id": safe_id, "file_path": str(target_path), "meta": meta}


def hypothesis_to_payload(h: Hypothesis) -> Dict[str, Any]:
    """Editable fields of an existing hypothesis, for saves that change only one aspect."""
    return {
        "id": h.id,
        "title": h.title,
        "statement": h.statement,
        "status": h.status.value,
        "tlp": h.tlp.value,
        "falsification_criterion": h.falsification_criterion,
        "competing_group": h.competing_group,
        "counter_evidence_checked": h.counter_evidence_checked,
        "depends_on": list(h.depends_on),
        "conflicts_with": list(h.conflicts_with),
        "tags": list(h.tags),
        "toulmin": asdict(h.toulmin),
        "notes": h.raw_body,
    }


def add_source_ref(
    space_dir: Path,
    vault: ResearchVault,
    hypothesis_id: str,
    ref: Dict[str, Any],
    researcher: str = "",
    space_id: str = "default",
) -> Dict[str, Any]:
    """Attach a document / page / paragraph reference to a hypothesis (saved as a new version).

    The locator is checked against the archived document: the page must exist and the paragraph
    must be one of that page's paragraphs (same split as the reader). A reference to a place the
    hypothesis already points at is not saved again; the result then says `already: True` and no
    new version is written (dropping the same hypothesis twice is not an error, and not a change).
    """
    h = vault.hypotheses.get(hypothesis_id)
    if h is None:
        raise KeyError(f"Hypothesis '{hypothesis_id}' not found in this project.")
    paper = vault.papers.get(ref.get("paper_id"))
    if paper is None:
        raise KeyError(f"Document '{ref.get('paper_id')}' not found in this project.")
    canonical = format_source_ref(ref.get("paper_id"), ref.get("page"), ref.get("paragraph"), ref.get("note") or "")
    parsed = parse_source_ref(canonical) or {}
    page_no, para_no = parsed.get("page"), parsed.get("paragraph")
    if page_no:
        page = next((pg for pg in paper.pages if pg.page == page_no), None)
        if page is None:
            raise ValueError(f"{paper.id} has no page {page_no}.")
        if para_no and para_no > len(split_paragraphs(page.text or "")):
            raise ValueError(f"Page {page_no} of {paper.id} has no paragraph {para_no}.")
    where = _locator_key(parsed)
    for existing in h.source_refs:
        if _locator_key(parse_source_ref(existing) or {}) == where:
            return {"id": h.id, "already": True, "ref": existing}
    payload = hypothesis_to_payload(h)
    payload["source_refs"] = list(h.source_refs) + [canonical]
    payload["researcher"] = researcher
    payload["change_note"] = f"Added reference to {_describe_locator(parsed)}"
    saved = save_hypothesis_markdown(space_dir, payload, vault=vault, space_id=space_id)
    saved["ref"] = canonical
    return saved


def remove_source_ref(
    space_dir: Path,
    vault: ResearchVault,
    hypothesis_id: str,
    raw_ref: str,
    researcher: str = "",
    space_id: str = "default",
) -> Dict[str, Any]:
    """Remove one document reference (e.g. Undo after a drop). Saved as a new version, never a rewrite."""
    h = vault.hypotheses.get(hypothesis_id)
    if h is None:
        raise KeyError(f"Hypothesis '{hypothesis_id}' not found in this project.")
    target = parse_source_ref(str(raw_ref or ""))
    if not target:
        raise ValueError("Not a document reference.")
    key = _locator_key(target)
    kept = [r for r in h.source_refs if _locator_key(parse_source_ref(r) or {}) != key]
    if len(kept) == len(h.source_refs):
        raise KeyError(f"{h.id} does not point to {_describe_locator(target)}.")
    payload = hypothesis_to_payload(h)
    payload["source_refs"] = kept
    payload["researcher"] = researcher
    payload["change_note"] = f"Removed reference to {_describe_locator(target)}"
    return save_hypothesis_markdown(space_dir, payload, vault=vault, space_id=space_id)


def _locator_key(parsed: Dict[str, Any]) -> tuple:
    return (parsed.get("paper_id"), parsed.get("page"), parsed.get("paragraph"))


def _describe_locator(parsed: Dict[str, Any]) -> str:
    out = str(parsed.get("paper_id") or "")
    if parsed.get("page"):
        out += f" p.{parsed['page']}"
        if parsed.get("paragraph"):
            out += f" ¶{parsed['paragraph']}"
    else:
        out += " (whole document)"
    return out


def _simulate_ach_for_vault(vault: ResearchVault, group: Optional[str] = None) -> List[Dict[str, Any]]:
    ach = vault.get_ach_matrix(group=group)
    return list(ach.get("ranking") or [])


def analyze_hypothesis_consequences(
    vault: ResearchVault,
    hypothesis_id: str,
    proposed: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically analyze what happens if `hypothesis_id` is changed/added.

    Inspects:
    1. Verified supporting & contradicting claims from archived papers.
    2. Upstream prerequisites (`depends_on`) & numeric/SI interval conflicts.
    3. Cascading downstream effects via `depends_on`, `conflicts_with`, and `competing_group`.
    4. Before vs. After ACH competition ranking delta.
    5. Builds a focused `consequence_graph` (`nodes`, `edges`) for interactive visualization.
    """
    proposed = proposed or {}
    hid = (hypothesis_id or str(proposed.get("id") or "")).strip()
    if not hid:
        raise ValueError("Provide a hypothesis_id to analyze.")

    orig = vault.hypotheses.get(hid)
    is_new = orig is None

    # Build a shallow simulated vault copy to compute exact Before/After state cleanly
    sim_vault = copy.deepcopy(vault)
    ach_before = _simulate_ach_for_vault(vault)

    if is_new:
        sim_hyp = Hypothesis(
            id=hid,
            title=str(proposed.get("title") or hid).strip(),
            statement=str(proposed.get("statement") or "").strip(),
            status=HypothesisStatus(str(proposed.get("status") or "open").lower())
            if str(proposed.get("status") or "open").lower() in {s.value for s in HypothesisStatus}
            else HypothesisStatus.OPEN,
            tlp=TLPLevel(str(proposed.get("tlp") or "TLP:CLEAR").upper())
            if str(proposed.get("tlp") or "TLP:CLEAR").upper() in {t.value for t in TLPLevel}
            else TLPLevel.CLEAR,
            falsification_criterion=str(proposed.get("falsification_criterion") or "").strip(),
            counter_evidence_checked=bool(proposed.get("counter_evidence_checked", False)),
            depends_on=[x for x in _clean_id_list(proposed.get("depends_on")) if x != hid],
            conflicts_with=[x for x in _clean_id_list(proposed.get("conflicts_with")) if x != hid],
            competing_group=str(proposed.get("competing_group") or "").strip(),
            origin_project=vault.project_id,
        )
        sim_vault.hypotheses[hid] = sim_hyp
    else:
        sim_hyp = sim_vault.hypotheses[hid]
        if "title" in proposed and str(proposed["title"]).strip():
            sim_hyp.title = str(proposed["title"]).strip()
        if "statement" in proposed and str(proposed["statement"]).strip():
            sim_hyp.statement = str(proposed["statement"]).strip()
        if "status" in proposed:
            sr = str(proposed["status"]).strip().lower()
            if sr in {s.value for s in HypothesisStatus}:
                sim_hyp.status = HypothesisStatus(sr)
        if "falsification_criterion" in proposed:
            sim_hyp.falsification_criterion = str(proposed["falsification_criterion"] or "").strip()
        if "counter_evidence_checked" in proposed:
            sim_hyp.counter_evidence_checked = bool(proposed["counter_evidence_checked"])
        if "competing_group" in proposed:
            sim_hyp.competing_group = str(proposed["competing_group"] or "").strip()
        if "depends_on" in proposed:
            sim_hyp.depends_on = [x for x in _clean_id_list(proposed["depends_on"]) if x != hid]
        if "conflicts_with" in proposed:
            sim_hyp.conflicts_with = [x for x in _clean_id_list(proposed["conflicts_with"]) if x != hid]

    ach_after = _simulate_ach_for_vault(sim_vault)
    leader_before = ach_before[0]["hypothesis_id"] if ach_before else ""
    leader_after = ach_after[0]["hypothesis_id"] if ach_after else ""

    warnings: List[Dict[str, str]] = []
    upstream_items: List[Dict[str, Any]] = []
    downstream_items: List[Dict[str, Any]] = []

    # 1. Paper claims tied directly to `hid`
    linked_claim_ids: List[str] = []
    for c in sorted(sim_vault.claims.values(), key=lambda x: x.id):
        is_verified = (
            c.verification is not None and c.verification.status == VerificationStatus.VERIFIED
        )
        rel = None
        if hid in c.contradicts:
            rel = "contradicts"
        elif hid in c.supports:
            rel = "supports"
        if rel is None:
            continue
        linked_claim_ids.append(c.id)
        upstream_items.append(
            {
                "id": c.id,
                "kind": "claim",
                "title": c.title,
                "relation": rel,
                "verified": is_verified,
                "status": c.status.value,
                "source": c.source,
                "page": c.page,
                "origin_project": c.origin_project or sim_vault.project_id,
            }
        )

    verified_contradictions = [
        u for u in upstream_items if u["relation"] == "contradicts" and u["verified"] and u["status"] == ApprovalStatus.APPROVED.value
    ]
    verified_supports = [
        u for u in upstream_items if u["relation"] == "supports" and u["verified"] and u["status"] == ApprovalStatus.APPROVED.value
    ]

    if sim_hyp.status == HypothesisStatus.SUPPORTED and verified_contradictions:
        warnings.append(
            {
                "severity": "contradictory",
                "code": "SUPPORTED_DESPITE_CONTRADICTION",
                "message": (
                    f"{hid} is marked 'supported', but {len(verified_contradictions)} verified paper claim(s) "
                    f"({', '.join(x['id'] for x in verified_contradictions)}) directly contradict it."
                ),
            }
        )
    if not sim_hyp.falsification_criterion:
        warnings.append(
            {
                "severity": "caution",
                "code": "MISSING_FALSIFICATION",
                "message": f"{hid} has no Popper falsification criterion—state what observation would prove it wrong.",
            }
        )
    if not sim_hyp.counter_evidence_checked and sim_hyp.status in (HypothesisStatus.SUPPORTED, HypothesisStatus.OPEN):
        warnings.append(
            {
                "severity": "caution",
                "code": "COUNTER_EVIDENCE_UNTESTED",
                "message": f"{hid} has not yet been checked for counter-evidence (system treats it as UNTESTED).",
            }
        )

    # 2. Check upstream `depends_on` hypotheses
    for dep_id in sim_hyp.depends_on:
        dep_h = sim_vault.hypotheses.get(dep_id)
        if dep_h is None:
            warnings.append(
                {
                    "severity": "contradictory",
                    "code": "MISSING_PREMISE",
                    "message": f"{hid} depends on '{dep_id}', which does not exist in this Project Space.",
                }
            )
            upstream_items.append(
                {"id": dep_id, "kind": "hypothesis", "title": dep_id, "relation": "missing_premise", "status": "missing"}
            )
            continue

        dep_status = dep_h.status.value if dep_h.counter_evidence_checked else "untested"
        rel_state = "coherent"
        if dep_h.status in (HypothesisStatus.REFUTED, HypothesisStatus.CONTESTED) and sim_hyp.status in (
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.OPEN,
        ):
            rel_state = "weak_premise"
            warnings.append(
                {
                    "severity": "contradictory" if dep_h.status == HypothesisStatus.REFUTED else "caution",
                    "code": "UPSTREAM_PREMISE_WEAKENED",
                    "message": (
                        f"{hid} depends on {dep_id} ('{dep_h.title}'), which is currently '{dep_h.status.value}'."
                    ),
                }
            )
        upstream_items.append(
            {
                "id": dep_id,
                "kind": "hypothesis",
                "title": dep_h.title,
                "relation": f"premise ({rel_state})",
                "status": dep_status,
                "origin_project": dep_h.origin_project or sim_vault.project_id,
            }
        )

    # 3. Check SI unit compatibility across claims tied to `hid` + conflicting/dependent hypotheses
    relevant_hids: Set[str] = {hid} | set(sim_hyp.depends_on) | set(sim_hyp.conflicts_with)
    qty_buckets: Dict[str, List[Any]] = {}
    for c in sim_vault.claims.values():
        if c.value is None or not c.unit or not c.quantity:
            continue
        if (set(c.supports) | set(c.contradicts)) & relevant_hids:
            iv, err = to_canonical_interval(
                claim_id=c.id,
                source=c.source,
                quantity=c.quantity,
                value=c.value,
                uncertainty=c.uncertainty,
                unit=c.unit,
                comparator=c.comparator,
            )
            if iv is not None and err is None:
                qty_buckets.setdefault(c.quantity, []).append(iv)

    unit_conflicts: List[Dict[str, Any]] = []
    for qty, ivs in qty_buckets.items():
        if len(ivs) >= 2:
            res = analyze_quantity_consistency(ivs)
            for cf in res.get("conflicts") or []:
                unit_conflicts.append({"quantity": qty, **cf})
                warnings.append(
                    {
                        "severity": "contradictory",
                        "code": "NUMERIC_INTERVAL_CONFLICT",
                        "message": str(cf.get("message") or f"Numeric conflict on {qty}"),
                    }
                )

    # 4. Downstream ripple BFS (`depends_on` + `conflicts_with` + shared `competing_group`)
    statement_changed = orig is not None and (
        sim_hyp.statement.strip() != orig.statement.strip()
        or sim_hyp.status != orig.status
        or sim_hyp.falsification_criterion.strip() != orig.falsification_criterion.strip()
    )
    weakened_target = sim_hyp.status in (HypothesisStatus.REFUTED, HypothesisStatus.CONTESTED)

    dependents_map: Dict[str, List[str]] = {}
    for other in sim_vault.hypotheses.values():
        for dep in other.depends_on:
            dependents_map.setdefault(dep, []).append(other.id)

    visited: Set[str] = {hid}
    q: deque = deque()
    for d_id in dependents_map.get(hid, []):
        q.append((d_id, 1, "depends_on"))

    seen_downstream: Set[str] = set()
    while q:
        cur_id, depth, via = q.popleft()
        if cur_id in visited or depth > 5:
            continue
        visited.add(cur_id)
        dh = sim_vault.hypotheses.get(cur_id)
        if dh is None:
            continue

        if sim_hyp.status == HypothesisStatus.REFUTED:
            impact = "invalidated_premise"
            reason = f"Follow-on hypothesis depends directly on {hid}, which is refuted—premise breaks unless revised."
        elif weakened_target or statement_changed:
            impact = "ripple_review"
            reason = f"Depends on {hid}, whose premise/status shifted—follow-on wording or falsification test needs review."
        else:
            impact = "coherent"
            reason = f"Upstream premise {hid} remains intact for follow-on hypothesis."

        downstream_items.append(
            {
                "id": dh.id,
                "title": dh.title,
                "status": dh.status.value,
                "relation": via,
                "depth": depth,
                "impact": impact,
                "reason": reason,
                "origin_project": dh.origin_project or sim_vault.project_id,
            }
        )
        seen_downstream.add(dh.id)
        if impact != "coherent":
            warnings.append(
                {
                    "severity": "contradictory" if impact == "invalidated_premise" else "caution",
                    "code": impact.upper(),
                    "message": f"Follow-on {dh.id} ('{dh.title}'): {reason}",
                }
            )
        for nxt in dependents_map.get(cur_id, []):
            q.append((nxt, depth + 1, "transitive_depends_on"))

    # Mutual / competing hypothesis checks (`conflicts_with` and same `competing_group`)
    explicit_conflicts = set(sim_hyp.conflicts_with)
    for other in sorted(sim_vault.hypotheses.values(), key=lambda x: x.id):
        if other.id == hid:
            continue
        is_explicit_conflict = (other.id in explicit_conflicts) or (hid in other.conflicts_with)
        same_group = bool(sim_hyp.competing_group and other.competing_group == sim_hyp.competing_group)
        if not is_explicit_conflict and not same_group:
            continue
        if is_explicit_conflict:
            both_active = sim_hyp.status in (HypothesisStatus.SUPPORTED, HypothesisStatus.OPEN) and other.status in (
                HypothesisStatus.SUPPORTED,
                HypothesisStatus.OPEN,
            )
            impact = "mutual_contradiction" if both_active else "competing_shift"
            reason = (
                f"Both {hid} and conflicting {other.id} cannot simultaneously be true without resolving shared contradictions."
                if both_active
                else f"Declared alternative/conflicting hypothesis relative to {hid} ({other.status.value})."
            )
            if both_active and sim_hyp.status == HypothesisStatus.SUPPORTED and other.status == HypothesisStatus.SUPPORTED:
                warnings.append(
                    {
                        "severity": "contradictory",
                        "code": "MUTUAL_ACTIVE_CONFLICT",
                        "message": f"{hid} and {other.id} are declared mutually conflicting yet both marked 'supported'.",
                    }
                )
        else:
            impact = "competing_shift"
            reason = f"Shares competing hypothesis group '{sim_hyp.competing_group}'."

        if other.id not in seen_downstream:
            downstream_items.append(
                {
                    "id": other.id,
                    "title": other.title,
                    "status": other.status.value,
                    "relation": "conflicts_with" if is_explicit_conflict else "competing_group",
                    "depth": 1,
                    "impact": impact,
                    "reason": reason,
                    "origin_project": other.origin_project or sim_vault.project_id,
                }
            )

    severities = [w["severity"] for w in warnings]
    if "contradictory" in severities:
        verdict = "contradictory"
        headline = f"Contradiction / Premise Break Detected ({severities.count('contradictory')} blocking issue(s))"
    elif "caution" in severities:
        verdict = "caution"
        headline = f"Review Recommended ({severities.count('caution')} ripple or epistemic check(s))"
    else:
        verdict = "coherent"
        headline = "Consistent with linked evidence and downstream hypotheses"

    # Build lightweight Consequence Graph SVG payload
    nodes: List[Dict[str, Any]] = [
        {
            "id": hid,
            "label": sim_hyp.title,
            "role": "target",
            "status": sim_hyp.status.value,
            "impact": verdict,
            "origin_project": sim_hyp.origin_project or sim_vault.project_id,
        }
    ]
    edges: List[Dict[str, Any]] = []
    seen_nodes: Set[str] = {hid}

    for u in upstream_items:
        uid = u["id"]
        if uid not in seen_nodes:
            seen_nodes.add(uid)
            nodes.append(
                {
                    "id": uid,
                    "label": u["title"],
                    "role": f"upstream_{u['kind']}",
                    "status": u.get("status", ""),
                    "impact": "contradictory" if u["relation"] == "contradicts" or "weak" in u["relation"] else "coherent",
                    "origin_project": u.get("origin_project", ""),
                }
            )
        edges.append({"source": uid, "target": hid, "relation": u["relation"]})

    for d in downstream_items:
        did = d["id"]
        if did not in seen_nodes:
            seen_nodes.add(did)
            nodes.append(
                {
                    "id": did,
                    "label": d["title"],
                    "role": "downstream_hypothesis",
                    "status": d["status"],
                    "impact": d["impact"],
                    "origin_project": d.get("origin_project", ""),
                }
            )
        edges.append({"source": hid, "target": did, "relation": d["impact"]})

    return {
        "hypothesis_id": hid,
        "title": sim_hyp.title,
        "statement": sim_hyp.statement,
        "simulated_status": sim_hyp.status.value,
        "is_new": is_new,
        "verdict": verdict,
        "headline": headline,
        "verified_supports": len(verified_supports),
        "verified_contradictions": len(verified_contradictions),
        "warnings": warnings,
        "upstream": upstream_items,
        "downstream": downstream_items,
        "unit_conflicts": unit_conflicts,
        "ach_before": ach_before,
        "ach_after": ach_after,
        "leader_before": leader_before,
        "leader_after": leader_after,
        "leader_changed": bool(leader_before and leader_after and leader_before != leader_after),
        "consequence_graph": {"nodes": nodes, "edges": edges},
    }


def next_claim_id(vault: ResearchVault, prefix: str = "C") -> str:
    """Return next unused sequential claim ID (`C-009`, `BC-001`, etc.)."""
    clean_prefix = re.sub(r"[^A-Za-z0-9]", "", prefix or "C").upper() or "C"
    max_num = 0
    pat = re.compile(rf"^{re.escape(clean_prefix)}-(\d+)$", re.I)
    for cid in vault.claims:
        m = pat.match(cid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{clean_prefix}-{max_num + 1:03d}"


def save_claim_from_passage(
    vault: ResearchVault,
    space_dir: Path,
    payload: Dict[str, Any],
    space_id: str = "default",
) -> Dict[str, Any]:
    """Create a plain-text verified Claim Markdown file anchored to a specific paper passage."""
    from .models import ApprovalStatus, Claim, ProvenanceRecord
    from .verifier import verify_quote_against_paper

    source = str(payload.get("source") or "").strip()
    paper = vault.papers.get(source)
    if paper is None:
        raise KeyError(f"Paper '{source}' not found in Project Space '{space_id}'.")

    quote = str(payload.get("quote") or "").strip()
    if not quote:
        raise ValueError("Quote text must not be empty when pinning a passage.")

    page = max(1, int(payload.get("page") or 1))
    statement = str(payload.get("statement") or quote[:180]).strip()
    title = str(payload.get("title") or statement[:64]).strip()
    polarity = str(payload.get("polarity") or "supports").strip().lower()
    hypothesis_id = str(payload.get("hypothesis_id") or "").strip()
    new_hyp_title = str(payload.get("new_hypothesis_title") or "").strip()

    created_hyp = None
    if new_hyp_title:
        hyp_res = save_hypothesis_markdown(
            space_dir=space_dir,
            payload={
                "title": new_hyp_title,
                "statement": str(payload.get("new_hypothesis_statement") or statement),
                "status": "open",
                "tlp": str(payload.get("tlp") or paper.tlp.value),
                "falsification_criterion": str(
                    payload.get("falsification_criterion")
                    or f"Independent follow-up observation contradicting quote in {source} p.{page}."
                ),
                "counter_evidence_checked": False,
                "toulmin": {"claim": statement, "grounds": [f"{source}, p. {page}"]},
            },
            vault=vault,
            space_id=space_id,
        )
        hypothesis_id = hyp_res["id"]
        created_hyp = hyp_res["id"]

    cid = str(payload.get("id") or "").strip()
    if not cid:
        prefix = "BC" if vault.space_kind == "bridge" else "C"
        cid = next_claim_id(vault, prefix=prefix)
    safe_cid = re.sub(r"[^A-Za-z0-9_-]", "-", cid).strip("-")

    supports: List[str] = [hypothesis_id] if (hypothesis_id and polarity != "contradicts") else []
    contradicts: List[str] = [hypothesis_id] if (hypothesis_id and polarity == "contradicts") else []

    tlp_str = str(payload.get("tlp") or paper.tlp.value).strip().upper()
    if tlp_str not in {t.value for t in TLPLevel}:
        tlp_str = paper.tlp.value
    status_str = str(payload.get("status") or "approved").strip().lower()
    if status_str not in ("approved", "candidate"):
        status_str = "approved"
    researcher = str(payload.get("researcher") or "researcher").strip() or "researcher"

    meta = {
        "id": safe_cid,
        "title": title,
        "source": source,
        "page": page,
        "quote": quote,
        "statement": statement,
        "kind": str(payload.get("kind") or "empirical"),
        "status": status_str,
        "tlp": tlp_str,
        "project_id": space_id,
        "supports": supports,
        "contradicts": contradicts,
        "extracted_by": researcher,
        "approved_by": researcher if status_str == "approved" else None,
        "approved_at": datetime.now(timezone.utc).isoformat() if status_str == "approved" else None,
    }
    body_lines = [statement, ""]
    for sh in supports:
        body_lines.append(f"supports: [[{sh}]]")
    for ch in contradicts:
        body_lines.append(f"contradicts: [[{ch}]]")

    claims_dir = Path(space_dir) / "claims"
    claims_dir.mkdir(parents=True, exist_ok=True)
    out_file = claims_dir / f"{safe_cid}.md"
    out_file.write_text(dump_frontmatter(meta, "\n".join(body_lines) + "\n"), encoding="utf-8")

    # Deterministic verbatim verification right on save
    temp_claim = Claim(
        id=safe_cid,
        title=title,
        source=source,
        page=page,
        quote=quote,
        statement=statement,
        status=ApprovalStatus(status_str),
        tlp=TLPLevel(tlp_str),
        supports=supports,
        contradicts=contradicts,
        provenance=ProvenanceRecord(was_derived_from=source, locator=f"p. {page}"),
        file_path=str(out_file),
    )
    v_res = verify_quote_against_paper(
        quote=quote,
        paper=paper,
        cited_page=page,
        citation_key=source,
    )
    return {
        "id": safe_cid,
        "file_path": str(out_file),
        "hypothesis_id": hypothesis_id,
        "hypothesis_created": created_hyp,
        "polarity": polarity,
        "verification": {
            "status": v_res.status.value,
            "verified": v_res.status == VerificationStatus.VERIFIED,
            "reason": v_res.reason,
        },
    }
