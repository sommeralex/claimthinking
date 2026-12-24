"""Isolated Project Spaces & Shareable Cross-Project Bridge Instances.

Ensures every research corpus (papers, claims, hypotheses) stays strictly scoped to its own
Project Space directory, while allowing researchers to spawn explicit, non-destructive
Cross-Project Bridge instances that read selected projects (respecting TLP policies) to
reflect on and synthesize new hypotheses without mutating any original project space.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .graph import ResearchVault, _build_graph_topology, load_vault
from .models import TLPLevel
from .verifier import verify_all_claims


_SPACES_DIRNAME = "spaces"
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
) -> Dict[str, Any]:
    """Create an isolated Project Space or a read-only-linked Cross-Project Bridge Instance."""
    root = Path(root_vault_dir)
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Space name must not be empty.")
    norm_kind = (kind or "project").strip().lower()
    if norm_kind not in ("project", "bridge"):
        raise ValueError("Space kind must be 'project' or 'bridge'.")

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
        "description": (description or "").strip(),
        "source_projects": clean_sources,
        "share_mode": norm_share,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (target_dir / "space.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return next(s for s in list_spaces(root) if s["id"] == sid)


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
