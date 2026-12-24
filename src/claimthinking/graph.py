"""Epistemic Knowledge Graph, Hypothesis Navigator, Toulmin Model, and ACH Matrix.

Loads plain-text Markdown + YAML files from a Claimthinking vault (100% Obsidian-compatible),
parses typed relations and [[ID]] wikilinks, evaluates competing hypotheses via Heuer's
Analysis of Competing Hypotheses (ACH) prioritizing contradictions over confirmations, and
provides deterministic subgraph queries (hypothesis neighborhood, chronological lineage).
"""

from __future__ import annotations

import copy
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .dms import load_paper_markdown, parse_tlp
from .doc_formats import describe_document_format
from .models import (
    ApprovalStatus,
    Claim,
    EdgeType,
    GraphEdge,
    GraphNode,
    Hypothesis,
    HypothesisStatus,
    PaperDocument,
    ProvenanceRecord,
    TLPLevel,
    ToulminStructure,
    VerificationStatus,
)
from .utils import extract_wikilinks, parse_frontmatter, repair_mojibake
from .verifier import verify_all_claims


@dataclass
class ResearchVault:
    """In-memory deterministic representation of a plain-text Claimthinking vault."""

    root: Path
    papers: Dict[str, PaperDocument] = field(default_factory=dict)
    claims: Dict[str, Claim] = field(default_factory=dict)
    hypotheses: Dict[str, Hypothesis] = field(default_factory=dict)
    concepts: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    maxims: List[str] = field(default_factory=list)
    maxims_tlp: TLPLevel = TLPLevel.RED  # one label for the whole file
    nodes: Dict[str, GraphNode] = field(default_factory=dict)
    edges: List[GraphEdge] = field(default_factory=list)
    project_id: str = "default"
    space_kind: str = "project"

    def get_ach_matrix(self, group: Optional[str] = None) -> Dict[str, Any]:
        """Build a Heuer Analysis of Competing Hypotheses (ACH) matrix.

        Ranks hypotheses primarily by fewest contradicting verified claims (and secondarily
        by supporting claims), marking diagnostic evidence rows that discriminate between them.
        """
        hyps = [
            h
            for h in self.hypotheses.values()
            if group is None or h.competing_group == group
        ]
        hyps.sort(key=lambda h: h.id)
        hyp_ids = {h.id for h in hyps}

        # Gather all approved (and separately candidate) claims linked to these hypotheses
        relevant_claims: List[Claim] = []
        for c in sorted(self.claims.values(), key=lambda x: x.id):
            linked = set(c.supports) | set(c.contradicts)
            if linked & hyp_ids:
                relevant_claims.append(c)

        rows: List[Dict[str, Any]] = []
        contradiction_counts: Dict[str, int] = {h.id: 0 for h in hyps}
        support_counts: Dict[str, int] = {h.id: 0 for h in hyps}

        for c in relevant_claims:
            cells: Dict[str, str] = {}
            distinct_values = set()
            is_verified = (
                c.verification is not None
                and c.verification.status == VerificationStatus.VERIFIED
            )
            counts_in_scoring = c.status == ApprovalStatus.APPROVED and is_verified

            for h in hyps:
                if h.id in c.contradicts:
                    cells[h.id] = "contradicts"
                    if counts_in_scoring:
                        contradiction_counts[h.id] += 1
                elif h.id in c.supports:
                    cells[h.id] = "supports"
                    if counts_in_scoring:
                        support_counts[h.id] += 1
                else:
                    cells[h.id] = "neutral"
                distinct_values.add(cells[h.id])

            rows.append(
                {
                    "claim_id": c.id,
                    "title": c.title,
                    "statement": c.statement,
                    "citation": f"{c.source}" + (f", p. {c.page}" if c.page else ""),
                    "source": c.source,
                    "page": c.page,
                    "quote": c.quote,
                    "status": c.status.value,
                    "verified": is_verified,
                    "diagnostic": len(distinct_values) > 1,
                    "cells": cells,
                }
            )

        ranking = sorted(
            [
                {
                    "hypothesis_id": h.id,
                    "title": h.title,
                    "status": h.status.value,
                    "tlp": h.tlp.value,
                    "contradictions": contradiction_counts[h.id],
                    "supports": support_counts[h.id],
                    "counter_evidence_checked": h.counter_evidence_checked,
                    "falsification_criterion": h.falsification_criterion,
                }
                for h in hyps
            ],
            key=lambda item: (item["contradictions"], -item["supports"], item["hypothesis_id"]),
        )

        return {
            "group": group or "all",
            "hypotheses": [
                {
                    "id": h.id,
                    "title": h.title,
                    "status": h.status.value,
                    "tlp": h.tlp.value,
                    "contradictions": contradiction_counts[h.id],
                    "supports": support_counts[h.id],
                    "counter_evidence_checked": h.counter_evidence_checked,
                }
                for h in hyps
            ],
            "rows": rows,
            "ranking": ranking,
        }

    def get_hypothesis_neighborhood(self, hypothesis_id: str) -> Dict[str, Any]:
        """Return deterministic neighborhood of a hypothesis grouped by epistemic polarity."""
        hyp = self.hypotheses.get(hypothesis_id)
        if hyp is None:
            raise KeyError(f"Unknown hypothesis: {hypothesis_id}")

        supporting: List[Dict[str, Any]] = []
        contradicting: List[Dict[str, Any]] = []
        candidates: List[Dict[str, Any]] = []
        related_papers: Dict[str, Dict[str, Any]] = {}

        for c in sorted(self.claims.values(), key=lambda x: x.id):
            rel = None
            if hypothesis_id in c.supports:
                rel = "supports"
            elif hypothesis_id in c.contradicts:
                rel = "contradicts"
            if rel is None:
                continue

            verified = (
                c.verification is not None
                and c.verification.status == VerificationStatus.VERIFIED
            )
            item = {
                "claim_id": c.id,
                "title": c.title,
                "relation": rel,
                "status": c.status.value,
                "verified": verified,
                "source": c.source,
                "page": c.page,
                "quote": c.quote,
                "statement": c.statement,
            }
            if c.status == ApprovalStatus.CANDIDATE:
                candidates.append(item)
            elif rel == "supports":
                supporting.append(item)
            else:
                contradicting.append(item)

            if c.source in self.papers:
                p = self.papers[c.source]
                related_papers[p.id] = {
                    "id": p.id,
                    "title": p.title,
                    "year": p.year,
                    "authors": p.authors,
                    "tlp": p.tlp.value,
                }

        return {
            "hypothesis": {
                "id": hyp.id,
                "title": hyp.title,
                "statement": hyp.statement,
                "status": hyp.status.value,
                "tlp": hyp.tlp.value,
                "falsification_criterion": hyp.falsification_criterion,
                "counter_evidence_checked": hyp.counter_evidence_checked,
                "toulmin": {
                    "claim": hyp.toulmin.claim,
                    "grounds": hyp.toulmin.grounds,
                    "warrant": hyp.toulmin.warrant,
                    "backing": hyp.toulmin.backing,
                    "qualifier": hyp.toulmin.qualifier,
                    "rebuttal": hyp.toulmin.rebuttal,
                },
            },
            "supporting": supporting,
            "contradicting": contradicting,
            "candidates": candidates,
            "papers": sorted(related_papers.values(), key=lambda x: x["year"]),
        }

    def get_chronological_timeline(self, hypothesis_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return chronological evidence development line ordered by paper year."""
        entries: List[Dict[str, Any]] = []
        for c in self.claims.values():
            if hypothesis_id and (
                hypothesis_id not in c.supports and hypothesis_id not in c.contradicts
            ):
                continue
            paper = self.papers.get(c.source)
            year = paper.year if paper else 0
            entries.append(
                {
                    "year": year,
                    "paper_id": c.source,
                    "paper_title": paper.title if paper else c.source,
                    "claim_id": c.id,
                    "claim_title": c.title,
                    "statement": c.statement,
                    "quote": c.quote,
                    "page": c.page,
                    "status": c.status.value,
                    "verified": (
                        c.verification is not None
                        and c.verification.status == VerificationStatus.VERIFIED
                    ),
                    "supports": c.supports,
                    "contradicts": c.contradicts,
                }
            )
        entries.sort(key=lambda e: (e["year"], e["claim_id"]))
        return entries

    def to_graph_payload(self) -> Dict[str, Any]:
        """Serialize nodes and typed edges for interactive UI & JSON exports."""
        return {
            "nodes": [
                {
                    "id": n.id,
                    "label": n.label,
                    "type": n.node_type,
                    "status": n.status,
                    "tlp": n.tlp,
                    "year": n.year,
                    "metadata": n.metadata,
                }
                for n in self.nodes.values()
            ],
            "edges": [
                {
                    "source": e.source,
                    "target": e.target,
                    "type": e.edge_type.value,
                    "status": e.status,
                    "evidence_id": e.evidence_id,
                }
                for e in self.edges
            ],
        }


_PARSE_CACHE: Dict[str, Tuple[int, int, Any]] = {}
_PARSE_CACHE_LOCK = threading.Lock()


def _fresh_copy(obj: Any) -> Any:
    """Shallow copy with fresh top-level lists/dicts so callers may mutate without poisoning the cache."""
    dup = copy.copy(obj)
    for name, val in list(vars(dup).items()):
        if isinstance(val, list):
            setattr(dup, name, list(val))
        elif isinstance(val, dict):
            setattr(dup, name, dict(val))
    return dup


def _cached_parse(path: Path, loader: Callable[[Path], Any]) -> Any:
    """Parse a vault Markdown file once per (mtime, size); every request re-parsed all YAML before."""
    st = path.stat()
    key = str(path.resolve())
    with _PARSE_CACHE_LOCK:
        hit = _PARSE_CACHE.get(key)
    if hit is not None and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        return _fresh_copy(hit[2])
    obj = loader(path)
    with _PARSE_CACHE_LOCK:
        _PARSE_CACHE[key] = (st.st_mtime_ns, st.st_size, obj)
    return _fresh_copy(obj)


def load_vault(vault_dir: Path) -> ResearchVault:
    """Load an entire plain-text Obsidian-compatible vault and verify all claims."""
    root = Path(vault_dir)
    vault = ResearchVault(root=root)

    # 1. Load Maxims
    maxims_path = root / "maxims.md"
    if maxims_path.exists():
        vault.maxims, vault.maxims_tlp = _parse_maxims(maxims_path)

    # 2. Load Papers
    papers_dir = root / "papers"
    if papers_dir.exists():
        for md_file in sorted(papers_dir.glob("*.md")):
            paper = _cached_parse(md_file, load_paper_markdown)
            vault.papers[paper.id] = paper

    # 3. Load Claims
    claims_dir = root / "claims"
    if claims_dir.exists():
        for md_file in sorted(claims_dir.glob("*.md")):
            claim = _cached_parse(md_file, _load_claim_markdown)
            vault.claims[claim.id] = claim

    # Deterministically verify every claim's verbatim quote against loaded papers
    verify_all_claims(list(vault.claims.values()), vault.papers)

    # 4. Load Hypotheses
    hyps_dir = root / "hypotheses"
    if hyps_dir.exists():
        for md_file in sorted(hyps_dir.glob("*.md")):
            hyp = _cached_parse(md_file, _load_hypothesis_markdown)
            vault.hypotheses[hyp.id] = hyp

    # 5. Load Concepts
    concepts_dir = root / "concepts"
    if concepts_dir.exists():
        for md_file in sorted(concepts_dir.glob("*.md")):
            meta, body = parse_frontmatter(md_file.read_text(encoding="utf-8", errors="replace"))
            cid = str(meta.get("id") or md_file.stem)
            vault.concepts[cid] = {
                "id": cid,
                "title": str(meta.get("title") or cid),
                "tlp": parse_tlp(meta.get("tlp")).value,
                "body": body.strip(),
                "links": extract_wikilinks(body),
            }

    _build_graph_topology(vault)
    return vault


def _parse_maxims(path: Path) -> Tuple[List[str], TLPLevel]:
    text = repair_mojibake(path.read_text(encoding="utf-8", errors="replace"))
    meta, body = parse_frontmatter(text)
    maxims: List[str] = []
    for line in body.splitlines():
        s = line.strip()
        m = re.match(r"^(?:[-*]|\d+\.)\s+(.+)$", s)
        if m:
            maxims.append(m.group(1).strip())
    return maxims, parse_tlp(meta.get("tlp"))


def _load_claim_markdown(path: Path) -> Claim:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    cid = str(meta.get("id") or path.stem)

    # Merge explicit YAML relation lists with Obsidian [[ID]] links in body sections
    supports = [str(x) for x in (meta.get("supports") or [])]
    contradicts = [str(x) for x in (meta.get("contradicts") or [])]
    requires = [str(x) for x in (meta.get("requires") or [])]
    measures = [str(x) for x in (meta.get("measures") or [])]

    for line in body.splitlines():
        low = line.lower()
        links = extract_wikilinks(line)
        if not links:
            continue
        if low.startswith("supports:"):
            for l in links:
                if l not in supports:
                    supports.append(l)
        elif low.startswith("contradicts:"):
            for l in links:
                if l not in contradicts:
                    contradicts.append(l)
        elif low.startswith("requires:"):
            for l in links:
                if l not in requires:
                    requires.append(l)
        elif low.startswith("measures:"):
            for l in links:
                if l not in measures:
                    measures.append(l)

    status_raw = str(meta.get("status") or "candidate").strip().lower()
    try:
        status = ApprovalStatus(status_raw)
    except ValueError:
        status = ApprovalStatus.CANDIDATE

    page_val = meta.get("page")
    page_num = int(page_val) if page_val not in (None, "") else None
    val_raw = meta.get("value")
    unc_raw = meta.get("uncertainty")

    # Clean statement from body excluding relation footer lines
    stmt_lines = [
        ln
        for ln in body.splitlines()
        if not re.match(r"^(supports|contradicts|requires|measures)\s*:", ln.strip(), re.I)
    ]
    statement = str(meta.get("statement") or "\n".join(stmt_lines).strip())

    return Claim(
        id=cid,
        title=str(meta.get("title") or cid),
        source=str(meta.get("source") or ""),
        page=page_num,
        quote=str(meta.get("quote") or ""),
        statement=statement.strip(),
        kind=str(meta.get("kind") or "empirical"),
        status=status,
        tlp=parse_tlp(meta.get("tlp")),
        supports=supports,
        contradicts=contradicts,
        requires=requires,
        measures=measures,
        quantity=str(meta.get("quantity") or ""),
        value=float(val_raw) if val_raw not in (None, "") else None,
        uncertainty=float(unc_raw) if unc_raw not in (None, "") else None,
        unit=str(meta.get("unit") or ""),
        comparator=str(meta.get("comparator") or "approx"),
        provenance=ProvenanceRecord(
            was_derived_from=str(meta.get("source") or ""),
            locator=f"p. {page_num}" if page_num else "",
            was_generated_by=str(meta.get("extracted_by") or "human"),
            approved_by=meta.get("approved_by"),
            approved_at=meta.get("approved_at"),
        ),
        file_path=str(path),
    )


def _load_hypothesis_markdown(path: Path) -> Hypothesis:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    hid = str(meta.get("id") or path.stem)

    status_raw = str(meta.get("status") or "open").strip().lower()
    try:
        status = HypothesisStatus(status_raw)
    except ValueError:
        status = HypothesisStatus.OPEN

    t_meta = meta.get("toulmin") if isinstance(meta.get("toulmin"), dict) else {}
    grounds = t_meta.get("grounds") or meta.get("grounds") or []
    if isinstance(grounds, str):
        grounds = [grounds]

    toulmin = ToulminStructure(
        claim=str(t_meta.get("claim") or meta.get("statement") or meta.get("title") or hid),
        grounds=[str(g) for g in grounds],
        warrant=str(t_meta.get("warrant") or meta.get("warrant") or ""),
        backing=str(t_meta.get("backing") or meta.get("backing") or ""),
        qualifier=str(t_meta.get("qualifier") or meta.get("qualifier") or ""),
        rebuttal=str(t_meta.get("rebuttal") or meta.get("rebuttal") or ""),
    )

    def _str_list(val: Any) -> List[str]:
        if isinstance(val, str):
            return [x.strip() for x in val.split(",") if x.strip()]
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        return []

    first_body_line = body.strip().splitlines()[0] if body.strip() else hid
    return Hypothesis(
        id=hid,
        title=str(meta.get("title") or hid),
        statement=str(meta.get("statement") or first_body_line),
        status=status,
        tlp=parse_tlp(meta.get("tlp")),
        falsification_criterion=str(meta.get("falsification_criterion") or ""),
        counter_evidence_checked=bool(meta.get("counter_evidence_checked", False)),
        counter_evidence_checked_at=meta.get("counter_evidence_checked_at"),
        toulmin=toulmin,
        depends_on=_str_list(meta.get("depends_on")),
        conflicts_with=_str_list(meta.get("conflicts_with")),
        competing_group=str(meta.get("competing_group") or ""),
        tags=_str_list(meta.get("tags")),
        file_path=str(path),
        raw_body=body.strip(),
        origin_project=str(meta.get("project_id") or ""),
        author=str(meta.get("author") or ""),
        last_edited_by=str(meta.get("last_edited_by") or meta.get("author") or ""),
        created_at=str(meta.get("created_at") or ""),
        updated_at=str(meta.get("updated_at") or ""),
        version=_int_or(meta.get("version"), 1),
        change_note=str(meta.get("change_note") or ""),
        author_context=str(meta.get("author_context") or ""),
        source_refs=[str(x) for x in (meta.get("source_refs") or []) if str(x).strip()]
        if isinstance(meta.get("source_refs"), list)
        else _str_list(meta.get("source_refs")),
        derived_from=_str_list(meta.get("derived_from")),
        history_dir=str(path.parent / "_history" / hid),
    )


def _int_or(val: Any, default: int) -> int:
    try:
        return max(1, int(val))
    except (TypeError, ValueError):
        return default


def _build_graph_topology(vault: ResearchVault) -> None:
    """Populate unified nodes and typed edges across papers, claims, hypotheses, concepts."""
    vault.nodes.clear()
    vault.edges.clear()

    for p in vault.papers.values():
        vault.nodes[p.id] = GraphNode(
            id=p.id,
            label=f"{p.id} ({p.year})",
            node_type="paper",
            status="archived",
            tlp=p.tlp.value,
            year=p.year,
            metadata={
                "title": p.title,
                "authors": p.authors,
                "doi": p.doi,
                # Short file type shown on the node (PDF, DOCX, MD, TXT, TEX, BIB, IMG), CT-051.
                "format": describe_document_format(p.source_format, bool(p.pdf_path))["tag"],
            },
        )

    for c in vault.claims.values():
        v_status = c.verification.status.value if c.verification else "unverified"
        vault.nodes[c.id] = GraphNode(
            id=c.id,
            label=c.title,
            node_type="claim",
            status=c.status.value,
            tlp=c.tlp.value,
            year=vault.papers[c.source].year if c.source in vault.papers else None,
            metadata={
                "source": c.source,
                "page": c.page,
                "verified": v_status == VerificationStatus.VERIFIED.value,
                "verification_status": v_status,
                "quantity": c.quantity,
                "value": c.value,
                "uncertainty": c.uncertainty,
                "unit": c.unit,
            },
        )
        if c.source:
            vault.edges.append(
                GraphEdge(source=c.id, target=c.source, edge_type=EdgeType.CITES, status=c.status.value)
            )
        for tgt in c.supports:
            vault.edges.append(
                GraphEdge(
                    source=c.id,
                    target=tgt,
                    edge_type=EdgeType.SUPPORTS,
                    status=c.status.value,
                    evidence_id=c.id,
                )
            )
            if tgt in vault.hypotheses and c.id not in vault.hypotheses[tgt].supporting_claims:
                vault.hypotheses[tgt].supporting_claims.append(c.id)
        for tgt in c.contradicts:
            vault.edges.append(
                GraphEdge(
                    source=c.id,
                    target=tgt,
                    edge_type=EdgeType.CONTRADICTS,
                    status=c.status.value,
                    evidence_id=c.id,
                )
            )
            if tgt in vault.hypotheses and c.id not in vault.hypotheses[tgt].contradicting_claims:
                vault.hypotheses[tgt].contradicting_claims.append(c.id)
        for tgt in c.requires:
            vault.edges.append(
                GraphEdge(source=c.id, target=tgt, edge_type=EdgeType.REQUIRES, status=c.status.value)
            )
        for tgt in c.measures:
            vault.edges.append(
                GraphEdge(source=c.id, target=tgt, edge_type=EdgeType.MEASURES, status=c.status.value)
            )

    for h in vault.hypotheses.values():
        effective_status = h.status.value
        if not h.counter_evidence_checked:
            effective_status = HypothesisStatus.UNTESTED.value
        vault.nodes[h.id] = GraphNode(
            id=h.id,
            label=h.title,
            node_type="hypothesis",
            status=effective_status,
            tlp=h.tlp.value,
            metadata={
                "declared_status": h.status.value,
                "counter_evidence_checked": h.counter_evidence_checked,
                "falsification_criterion": h.falsification_criterion,
                "competing_group": h.competing_group,
                "depends_on": list(h.depends_on),
                "conflicts_with": list(h.conflicts_with),
                "origin_project": h.origin_project or vault.project_id,
                "readonly_ref": bool(h.readonly_ref),
                "supporting_count": len(h.supporting_claims),
                "contradicting_count": len(h.contradicting_claims),
            },
        )
        for dep in h.depends_on:
            if dep and dep in vault.hypotheses and dep != h.id:
                vault.edges.append(
                    GraphEdge(source=h.id, target=dep, edge_type=EdgeType.REQUIRES, status="approved")
                )
        for conf in h.conflicts_with:
            if conf and conf in vault.hypotheses and conf != h.id:
                vault.edges.append(
                    GraphEdge(source=h.id, target=conf, edge_type=EdgeType.CONTRADICTS, status="approved")
                )

    for cid, cdata in vault.concepts.items():
        vault.nodes[cid] = GraphNode(
            id=cid,
            label=cdata["title"],
            node_type="concept",
            status="defined",
            tlp=cdata["tlp"],
            metadata={},
        )
        for target in cdata.get("links", []):
            if target in vault.nodes:
                vault.edges.append(
                    GraphEdge(source=cid, target=target, edge_type=EdgeType.GENERALIZES, status="approved")
                )
