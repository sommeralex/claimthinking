"""Isolated Project Spaces & Shareable Cross-Project Bridge Instances.

Ensures every research corpus (papers, claims, hypotheses) stays strictly scoped to its own
Project Space directory, while allowing researchers to spawn explicit, non-destructive
Cross-Project Bridge instances that read selected projects (respecting TLP policies) to
reflect on and synthesize new hypotheses without mutating any original project space.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .decision_models import save_cba_analysis, save_decision_debt, save_mcda_matrix
from .graph import ResearchVault, _build_graph_topology, load_vault
from .models import TLPLevel
from .verifier import verify_all_claims


_SPACES_DIRNAME = "spaces"
VALID_LENSES = ("research", "business", "personal")

PROJECT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "blank": {
        "id": "blank",
        "name": "Blank project",
        "lens": "research",
        "description": "Start empty with no pre-seeded templates.",
    },
    "scientific_hypothesis": {
        "id": "scientific_hypothesis",
        "name": "Scientific hypothesis test",
        "lens": "research",
        "description": "Standard literature & hypothesis testing setup.",
    },
    "investment_bjr": {
        "id": "investment_bjr",
        "name": "Investment & Make-or-Buy (BJR AT/DE)",
        "lens": "business",
        "description": "Seeds MCDA matrix, linked CBA (NPV/TCO), and tracked open decision.",
    },
    "procurement_bvergg": {
        "id": "procurement_bvergg",
        "name": "Vendor selection & procurement (BVergG 2026)",
        "lens": "business",
        "description": "Seeds best-bidder MCDA matrix (Price, Quality, Delivery, Sustainability) and open decision.",
    },
    "strategy_org": {
        "id": "strategy_org",
        "name": "Strategy, location or org decision",
        "lens": "business",
        "description": "Seeds strategic MCDA matrix (Fit, Risk, Cost) and tracked board decision.",
    },
    "personal_decision": {
        "id": "personal_decision",
        "name": "Complex personal decision",
        "lens": "personal",
        "description": "Seeds a simplified private MCDA comparison (Long-term fit, Cost, Reversibility).",
    },
}


def _normalize_lens(raw: Any, default: str = "research") -> str:
    val = str(raw or "").strip().lower()
    return val if val in VALID_LENSES else default


def _seed_template_records(target_dir: Path, template_id: str, project_name: str, researcher: str) -> None:
    """Seed editable TLP:RED starter artifacts for business/personal templates."""
    due_14d = (datetime.now(timezone.utc).date() + timedelta(days=14)).isoformat()
    actor = (researcher or "owner").strip()[:120] or "owner"
    if template_id == "investment_bjr":
        mcda = save_mcda_matrix(target_dir, {
            "title": f"{project_name} — Criteria matrix",
            "question": "Which option best balances impact, compliance, and risk?",
            "tlp": "TLP:RED",
            "options": [{"id": "opt-a", "label": "Option A"}, {"id": "opt-b", "label": "Option B"}],
            "criteria": [
                {"id": "impact", "name": "Strategic impact", "weight": 0.45, "is_benefit": True},
                {"id": "compliance", "name": "Compliance & sovereignty", "weight": 0.3, "is_benefit": True},
                {"id": "risk", "name": "Execution risk", "weight": 0.25, "is_benefit": False},
            ],
            "cells": [
                {"option_id": "opt-a", "criterion_id": "impact", "score": 0},
                {"option_id": "opt-a", "criterion_id": "compliance", "score": 0},
                {"option_id": "opt-a", "criterion_id": "risk", "score": 0},
                {"option_id": "opt-b", "criterion_id": "impact", "score": 0},
                {"option_id": "opt-b", "criterion_id": "compliance", "score": 0},
                {"option_id": "opt-b", "criterion_id": "risk", "score": 0},
            ],
        }, researcher=actor)
        save_cba_analysis(target_dir, {
            "title": f"{project_name} — Cost-benefit analysis",
            "question": "Does the investment deliver positive NPV across scenarios?",
            "currency": "EUR",
            "horizon_years": 5,
            "discount_rate": 0.08,
            "tlp": "TLP:RED",
            "options": [
                {
                    "id": "opt-a",
                    "label": "Option A",
                    "items": [
                        {"id": "capex", "label": "Setup cost", "direction": "cost", "recurrence": "one_time", "start_year": 0, "low": 0, "base": 0, "high": 0, "source_note": "Replace with vendor quote"},
                        {"id": "benefit", "label": "Annual benefit", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 5, "low": 0, "base": 0, "high": 0, "source_note": "Replace with verified estimate"},
                    ],
                },
                {
                    "id": "opt-b",
                    "label": "Option B",
                    "items": [
                        {"id": "capex", "label": "Setup cost", "direction": "cost", "recurrence": "one_time", "start_year": 0, "low": 0, "base": 0, "high": 0, "source_note": "Replace with vendor quote"},
                        {"id": "benefit", "label": "Annual benefit", "direction": "benefit", "recurrence": "annual", "start_year": 1, "end_year": 5, "low": 0, "base": 0, "high": 0, "source_note": "Replace with verified estimate"},
                    ],
                },
            ],
            "non_monetary": {"linked_mcda_id": mcda["id"], "notes": "Score non-monetary criteria in MCDA-001."},
        }, researcher=actor, mcda_matrices=[mcda])
        save_decision_debt(target_dir, {
            "question": f"Approve investment decision for {project_name}?",
            "owner": actor,
            "due_date": due_14d,
            "weekly_delay_cost": 0,
            "currency": "EUR",
            "tlp": "TLP:RED",
            "linked_mcda_id": mcda["id"],
        }, researcher=actor)
    elif template_id == "procurement_bvergg":
        mcda = save_mcda_matrix(target_dir, {
            "title": f"{project_name} — Best-bidder matrix (BVergG 2026)",
            "question": "Which bidder achieves the best price-quality score?",
            "tlp": "TLP:RED",
            "options": [{"id": "bidder-a", "label": "Bidder A"}, {"id": "bidder-b", "label": "Bidder B"}],
            "criteria": [
                {"id": "price", "name": "Price (TCO)", "weight": 0.4, "is_benefit": False},
                {"id": "quality", "name": "Technical quality", "weight": 0.35, "is_benefit": True},
                {"id": "delivery", "name": "Delivery & SLA", "weight": 0.15, "is_benefit": True},
                {"id": "sustainability", "name": "Sustainability", "weight": 0.1, "is_benefit": True},
            ],
            "cells": [],
        }, researcher=actor)
        save_decision_debt(target_dir, {
            "question": f"Complete award decision for {project_name}?",
            "owner": actor,
            "due_date": due_14d,
            "weekly_delay_cost": 0,
            "currency": "EUR",
            "tlp": "TLP:RED",
            "linked_mcda_id": mcda["id"],
        }, researcher=actor)
    elif template_id == "strategy_org":
        mcda = save_mcda_matrix(target_dir, {
            "title": f"{project_name} — Strategic options",
            "question": "Which strategic path should the board pursue?",
            "tlp": "TLP:RED",
            "options": [{"id": "opt-a", "label": "Option A"}, {"id": "opt-b", "label": "Option B"}],
            "criteria": [
                {"id": "fit", "name": "Strategic fit", "weight": 0.45, "is_benefit": True},
                {"id": "risk", "name": "Execution risk", "weight": 0.3, "is_benefit": False},
                {"id": "cost", "name": "Total cost", "weight": 0.25, "is_benefit": False},
            ],
            "cells": [],
        }, researcher=actor)
        save_decision_debt(target_dir, {
            "question": f"Finalize strategic direction for {project_name}?",
            "owner": actor,
            "due_date": due_14d,
            "weekly_delay_cost": 0,
            "currency": "EUR",
            "tlp": "TLP:RED",
            "linked_mcda_id": mcda["id"],
        }, researcher=actor)
    elif template_id == "personal_decision":
        save_mcda_matrix(target_dir, {
            "title": f"{project_name} — Personal options",
            "question": "Which choice fits my goals best?",
            "tlp": "TLP:RED",
            "options": [{"id": "opt-a", "label": "Option A"}, {"id": "opt-b", "label": "Option B"}],
            "criteria": [
                {"id": "fit", "name": "Long-term fit", "weight": 0.45, "is_benefit": True},
                {"id": "cost", "name": "Cost & effort", "weight": 0.3, "is_benefit": False},
                {"id": "reversible", "name": "Reversibility", "weight": 0.25, "is_benefit": True},
            ],
            "cells": [],
        }, researcher=actor)
_DEFAULT_MAXIMS = """---
title: Research Methodology Maxims
tlp: "TLP:RED"
---

1. Prefer falsifiable predictions and direct contradictions over confirming anecdotes.
2. Verify every factual quote verbatim against its archived page before approval.
3. Never promote unverified claims or TLP:RED drafts into public synthesis spaces.
"""


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:48]
    if not slug or slug in ("default", "spaces"):
        slug = f"space-{slug or 'custom'}"
    return slug


def _default_space_meta(root_vault_dir: Path) -> Dict[str, Any]:
    meta_file = root_vault_dir / "space.json"
    if meta_file.exists():
        try:
            raw = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw.setdefault("id", "default")
                raw.setdefault("name", "Primary Project")
                raw.setdefault("kind", "project")
                raw["lens"] = _normalize_lens(raw.get("lens"))
                raw.setdefault("template", "")
                raw.setdefault("source_projects", [])
                raw.setdefault("share_mode", "private_local")
                return raw
        except Exception:
            pass
    default_name = (
        "Exoplanet S-42 (Primary)"
        if "exoplanet" in root_vault_dir.name.lower()
        else f"{root_vault_dir.name.replace('_', ' ').title()} (Primary)"
    )
    return {
        "id": "default",
        "name": default_name,
        "kind": "project",
        "lens": "research",
        "template": "",
        "description": "Primary research workspace rooted at the vault directory.",
        "source_projects": [],
        "share_mode": "private_local",
        "created_at": "",
    }


def _count_md(folder: Path) -> int:
    if not folder.exists():
        return 0
    return sum(1 for p in folder.glob("*.md") if p.is_file())


def list_spaces(root_vault_dir: Path) -> List[Dict[str, Any]]:
    """List the root Project Space plus all isolated spaces & cross-project bridges."""
    root = Path(root_vault_dir)
    spaces: List[Dict[str, Any]] = []

    def _entry(meta: Dict[str, Any], sdir: Path) -> Dict[str, Any]:
        return {
            **meta,
            "path": str(sdir),
            "paper_count": _count_md(sdir / "papers"),
            "claim_count": _count_md(sdir / "claims"),
            "hypothesis_count": _count_md(sdir / "hypotheses"),
        }

    spaces.append(_entry(_default_space_meta(root), root))

    spaces_dir = root / _SPACES_DIRNAME
    if spaces_dir.exists():
        for sub in sorted(spaces_dir.iterdir()):
            if not sub.is_dir():
                continue
            meta_file = sub / "space.json"
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            else:
                meta = {}
            sid = str(meta.get("id") or sub.name)
            meta_clean = {
                "id": sid,
                "name": str(meta.get("name") or sid),
                "kind": str(meta.get("kind") or "project"),
                "lens": _normalize_lens(meta.get("lens")),
                "template": str(meta.get("template") or ""),
                "description": str(meta.get("description") or ""),
                "source_projects": list(meta.get("source_projects") or []),
                "share_mode": str(meta.get("share_mode") or "shareable_clear"),
                "created_at": str(meta.get("created_at") or ""),
            }
            spaces.append(_entry(meta_clean, sub))

    return spaces


def resolve_space_dir(root_vault_dir: Path, space_id: Optional[str] = None) -> Tuple[Path, Dict[str, Any]]:
    """Resolve `(space_dir, space_meta)` safely within `root_vault_dir`."""
    root = Path(root_vault_dir)
    sid = (space_id or "default").strip() or "default"
    all_spaces = {s["id"]: s for s in list_spaces(root)}
    if sid not in all_spaces:
        raise KeyError(f"Unknown Project Space: {sid}")
    if sid == "default":
        return root, all_spaces[sid]
    sdir = (root / _SPACES_DIRNAME / sid).resolve()
    spaces_root = (root / _SPACES_DIRNAME).resolve()
    if spaces_root not in sdir.parents:
        raise ValueError("Invalid space path.")
    return sdir, all_spaces[sid]


def create_space(
    root_vault_dir: Path,
    name: str,
    kind: str = "project",
    description: str = "",
    source_projects: Optional[List[str]] = None,
    share_mode: str = "shareable_clear",
    space_id: Optional[str] = None,
    lens: str = "research",
    template: str = "blank",
    researcher: str = "",
) -> Dict[str, Any]:
    """Create an isolated Project Space or a read-only-linked Cross-Project Bridge Instance."""
    root = Path(root_vault_dir)
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Space name must not be empty.")
    norm_kind = (kind or "project").strip().lower()
    if norm_kind not in ("project", "bridge"):
        raise ValueError("Space kind must be 'project' or 'bridge'.")

    norm_template = (template or "blank").strip().lower()
    if norm_template not in PROJECT_TEMPLATES:
        norm_template = "blank"
    raw_lens = (lens or "").strip().lower()
    if raw_lens and raw_lens not in VALID_LENSES:
        raise ValueError(f"Invalid lens '{lens}'. Must be one of: {', '.join(VALID_LENSES)}.")
    norm_lens = raw_lens if raw_lens in VALID_LENSES else PROJECT_TEMPLATES[norm_template]["lens"]

    norm_share = (share_mode or "shareable_clear").strip().lower()
    if norm_share not in ("shareable_clear", "private_local"):
        norm_share = "shareable_clear"

    existing = {s["id"]: s for s in list_spaces(root)}
    clean_sources: List[str] = []
    if norm_kind == "bridge":
        raw_sources = [str(s).strip() for s in (source_projects or []) if str(s).strip()]
        for src in raw_sources:
            if src not in existing:
                raise KeyError(f"Unknown source Project Space for bridge: {src}")
            if src not in clean_sources:
                clean_sources.append(src)
        if not clean_sources:
            raise ValueError("Select at least one source Project Space to connect in a Bridge Instance.")

    base_slug = _slugify(space_id or clean_name)
    sid = base_slug
    idx = 2
    while sid in existing:
        sid = f"{base_slug}-{idx}"
        idx += 1

    target_dir = root / _SPACES_DIRNAME / sid
    for sub in ("papers", "claims", "hypotheses", "concepts"):
        (target_dir / sub).mkdir(parents=True, exist_ok=True)
    if not (target_dir / "maxims.md").exists():
        (target_dir / "maxims.md").write_text(_DEFAULT_MAXIMS, encoding="utf-8")

    meta = {
        "id": sid,
        "name": clean_name,
        "kind": norm_kind,
        "lens": norm_lens,
        "template": "" if norm_kind == "bridge" else norm_template,
        "description": (description or "").strip(),
        "source_projects": clean_sources,
        "share_mode": norm_share,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (target_dir / "space.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if norm_kind == "project" and norm_template in ("investment_bjr", "procurement_bvergg", "strategy_org", "personal_decision"):
        _seed_template_records(target_dir, norm_template, clean_name, researcher)
    return next(s for s in list_spaces(root) if s["id"] == sid)


def set_space_lens(root_vault_dir: Path, space_id: str, lens: str) -> Dict[str, Any]:
    """Change the domain lens (`research` | `business` | `personal`) of an existing project."""
    norm_lens = str(lens or "").strip().lower()
    if norm_lens not in VALID_LENSES:
        raise ValueError(f"Invalid lens '{lens}'. Must be one of: {', '.join(VALID_LENSES)}.")
    space_dir, meta = resolve_space_dir(root_vault_dir, space_id)
    meta_file = space_dir / "space.json"
    if meta_file.exists():
        try:
            raw = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
    else:
        raw = {
            "id": meta["id"],
            "name": meta["name"],
            "kind": meta["kind"],
            "description": meta.get("description", ""),
            "source_projects": list(meta.get("source_projects") or []),
            "share_mode": meta.get("share_mode", "private_local"),
            "created_at": meta.get("created_at", ""),
        }
    raw["lens"] = norm_lens
    meta_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    return next(s for s in list_spaces(root_vault_dir) if s["id"] == meta["id"])


def load_space_vault(
    root_vault_dir: Path,
    space_id: Optional[str] = None,
) -> Tuple[ResearchVault, Dict[str, Any], Path]:
    """Load an isolated Project Space or composed Cross-Project Bridge Vault.

    For a `bridge` instance, source project papers, claims, and reference hypotheses are loaded
    in memory strictly read-only with `origin_project` attribution, respecting `share_mode`:
    - `shareable_clear`: excludes `TLP:RED` and `TLP:AMBER` source artifacts cleanly.
    - `private_local`: includes `TLP:RED` source artifacts strictly on localhost.

    New hypotheses edited inside the bridge belong strictly to the bridge folder, leaving all
    source project directories untouched.
    """
    root = Path(root_vault_dir)
    space_dir, meta = resolve_space_dir(root, space_id)
    sid = meta["id"]
    kind = meta.get("kind") or "project"

    vault = load_vault(space_dir)
    vault.project_id = sid
    vault.space_kind = kind

    for p in vault.papers.values():
        p.origin_project = sid
    for c in vault.claims.values():
        c.origin_project = sid
    for h in vault.hypotheses.values():
        if not h.origin_project:
            h.origin_project = sid
        h.readonly_ref = False

    if kind == "bridge":
        shareable_only = meta.get("share_mode", "shareable_clear") == "shareable_clear"
        for src_id in meta.get("source_projects") or []:
            if src_id == sid:
                continue
            try:
                src_dir, _ = resolve_space_dir(root, src_id)
            except KeyError:
                continue
            src_vault = load_vault(src_dir)

            paper_id_map: Dict[str, str] = {}
            for pid, p in src_vault.papers.items():
                if shareable_only and not p.tlp.allows_cloud_llm and p.tlp in (TLPLevel.RED, TLPLevel.AMBER):
                    continue
                target_pid = pid if pid not in vault.papers else f"{src_id}__{pid}"
                paper_id_map[pid] = target_pid
                p.id = target_pid
                p.origin_project = src_id
                vault.papers[target_pid] = p

            hyp_id_map: Dict[str, str] = {}
            for hid, h in src_vault.hypotheses.items():
                if shareable_only and h.tlp in (TLPLevel.RED, TLPLevel.AMBER):
                    continue
                target_hid = hid if hid not in vault.hypotheses else f"{src_id}__{hid}"
                hyp_id_map[hid] = target_hid
                h.id = target_hid
                h.origin_project = src_id
                h.readonly_ref = True
                h.file_path = ""  # Block accidental writes to source project from bridge context
                vault.hypotheses[target_hid] = h

            for cid, c in src_vault.claims.items():
                if shareable_only and c.tlp in (TLPLevel.RED, TLPLevel.AMBER):
                    continue
                if c.source and c.source not in paper_id_map and c.source not in vault.papers:
                    continue
                target_cid = cid if cid not in vault.claims else f"{src_id}__{cid}"
                c.id = target_cid
                if c.source in paper_id_map:
                    c.source = paper_id_map[c.source]
                c.supports = [hyp_id_map.get(x, x) for x in c.supports]
                c.contradicts = [hyp_id_map.get(x, x) for x in c.contradicts]
                c.origin_project = src_id
                vault.claims[target_cid] = c

            for h in vault.hypotheses.values():
                if h.origin_project == src_id:
                    h.depends_on = [hyp_id_map.get(x, x) for x in h.depends_on]
                    h.conflicts_with = [hyp_id_map.get(x, x) for x in h.conflicts_with]

        verify_all_claims(list(vault.claims.values()), vault.papers)
        _build_graph_topology(vault)

    return vault, meta, space_dir
