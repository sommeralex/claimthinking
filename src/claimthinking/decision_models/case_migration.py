"""Bidirectional Case Migration: Claimthinking <-> Peacethinking (`ct-pt-case-v1`, CT-B111).

Pure-stdlib implementation enforcing Claimthinking's TLP Privacy Firewall
(`AGENTS.md §2.4, §2.8`, `CT-B82`, `CT-B84`, `CT-B102`):
- Missing or unknown TLP labels always default to `TLP:RED`.
- By default (`include_private=False`), only `TLP:CLEAR` and `TLP:GREEN` items
  are included in exported bundles; private items are counted in
  `case_meta.omitted_private_count`.
- A `local_peacethinking` endpoint counts as local ONLY when it points at a
  loopback address (`is_local_endpoint`) AND confirms local computation
  (`local_compute_confirmed=True`, `CT-B82`).
- Sending `TLP:AMBER` or `TLP:RED` items to an `external_peacethinking`
  destination requires an explicit, recorded researcher decision (`consent`)
  confirming who approved it, which destination, that terms were shown, and
  which TLP ceiling was allowed (`CT-B84`).
- Optional deterministic pseudonymization replaces stakeholder names, dissent
  authors, and voter IDs with `Stakeholder-01`, `Stakeholder-02`, ... inside the
  exported JSON.
- Every exported bundle carries a canonical `content_sha256` verified on import;
  tampered bundles are rejected.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..dms import parse_tlp
from ..models import TLPLevel, VerificationStatus
from ..privacy import is_local_endpoint, strictest_tlp
from ..utils import dump_frontmatter, parse_frontmatter
from .mcda_store import save_mcda_matrix

CASE_SCHEMA = "ct-pt-case-v1"
SOURCE_APP = "claimthinking"
VALID_DESTINATIONS = frozenset({"local_file", "local_peacethinking", "external_peacethinking"})
_TLP_RANK = {
    TLPLevel.CLEAR: 0,
    TLPLevel.GREEN: 1,
    TLPLevel.AMBER: 2,
    TLPLevel.RED: 3,
}
_MIG_ID_RE = re.compile(r"MIG-(\d{3,})")
_HYP_ID_RE = re.compile(r"H-(\d+)")


class MigrationError(ValueError):
    """Raised when a migration bundle is malformed or fails integrity checks."""


class MigrationPrivacyError(PermissionError):
    """Raised when a migration violates TLP or local-destination privacy rules."""


def migrations_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "migrations"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = 2000) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _next_id(folder: Path, prefix: str, pat: re.Pattern[str]) -> str:
    if not folder.exists():
        return f"{prefix}-001"
    nums = [int(m.group(1)) for p in folder.glob(f"{prefix}-*.md") if (m := pat.fullmatch(p.stem))]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def compute_bundle_sha256(bundle: Mapping[str, Any]) -> str:
    """Compute canonical SHA-256 over a `ct-pt-case-v1` bundle excluding `content_sha256`."""
    clone = copy.deepcopy(dict(bundle))
    meta = clone.get("case_meta")
    if isinstance(meta, dict):
        meta.pop("content_sha256", None)
    canonical = json.dumps(clone, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_bundle_integrity(bundle: Mapping[str, Any]) -> bool:
    """Validate bundle schema and `content_sha256` integrity (if present)."""
    if not isinstance(bundle, Mapping):
        raise MigrationError("Migration bundle must be a JSON object.")
    if bundle.get("schema") != CASE_SCHEMA:
        raise MigrationError(f"Unsupported migration schema '{bundle.get('schema')}'; expected '{CASE_SCHEMA}'.")
    meta = bundle.get("case_meta")
    if not isinstance(meta, Mapping):
        raise MigrationError("Migration bundle is missing case_meta.")
    recorded = str(meta.get("content_sha256") or "").strip().lower()
    if recorded:
        actual = compute_bundle_sha256(bundle)
        if actual != recorded:
            raise MigrationError(
                f"Bundle integrity check failed: expected SHA-256 {recorded[:12]}…, got {actual[:12]}…."
            )
    return True


def _is_shareable(tlp_value: Any) -> bool:
    return parse_tlp(tlp_value, default=TLPLevel.RED) in (TLPLevel.CLEAR, TLPLevel.GREEN)


def _check_destination_and_consent(
    *,
    destination_kind: str,
    destination_url: str,
    local_compute_confirmed: bool,
    include_private: bool,
    max_tlp: TLPLevel,
    consent: Optional[Mapping[str, Any]],
) -> Optional[Dict[str, Any]]:
    if destination_kind not in VALID_DESTINATIONS:
        raise MigrationError(f"Unsupported destination_kind '{destination_kind}'.")

    if destination_kind == "local_peacethinking":
        if not destination_url or not is_local_endpoint(destination_url):
            raise MigrationPrivacyError(
                "local_peacethinking requires a loopback address (localhost / 127.0.0.1)."
            )
        if not local_compute_confirmed:
            raise MigrationPrivacyError(
                "CT-B82: Local Peacethinking instance must confirm that it computes everything on this computer."
            )

    if destination_kind == "external_peacethinking" and _TLP_RANK[max_tlp] >= _TLP_RANK[TLPLevel.AMBER]:
        if not include_private:
            raise MigrationPrivacyError("Private items must be excluded unless explicitly approved.")
        if not isinstance(consent, Mapping):
            raise MigrationPrivacyError(
                f"CT-B84: Exporting {max_tlp.value} content to an external destination requires an explicit recorded decision."
            )
        approved_by = _clean(consent.get("approved_by"), 120)
        dest_label = _clean(consent.get("destination_label") or destination_url, 200)
        terms_shown = bool(consent.get("terms_shown"))
        allow_tlp = parse_tlp(consent.get("allow_tlp"), default=TLPLevel.CLEAR)
        if not approved_by or not dest_label or not terms_shown:
            raise MigrationPrivacyError(
                "CT-B84: Recorded consent must include approved_by, destination_label, and terms_shown=true."
            )
        if _TLP_RANK[allow_tlp] < _TLP_RANK[max_tlp]:
            raise MigrationPrivacyError(
                f"CT-B84: Recorded consent allows up to {allow_tlp.value}, which does not cover {max_tlp.value}."
            )
        return {
            "approved_by": approved_by,
            "destination_label": dest_label,
            "terms_shown": True,
            "allow_tlp": allow_tlp.value,
            "recorded_at": _now(),
        }

    if include_private and isinstance(consent, Mapping) and consent.get("approved_by"):
        return {
            "approved_by": _clean(consent.get("approved_by"), 120),
            "destination_label": _clean(consent.get("destination_label") or destination_kind, 200),
            "terms_shown": bool(consent.get("terms_shown")),
            "allow_tlp": parse_tlp(consent.get("allow_tlp"), default=max_tlp).value,
            "recorded_at": _now(),
        }
    return None


def _make_pseudonymizer(enabled: bool):
    mapping: Dict[str, str] = {}

    def alias(name: Any) -> str:
        raw = _clean(name, 160)
        if not raw or not enabled:
            return raw
        if raw not in mapping:
            mapping[raw] = f"Stakeholder-{len(mapping) + 1:02d}"
        return mapping[raw]

    return alias


def _write_migration_log(space_dir: Path, meta: Dict[str, Any]) -> Dict[str, Any]:
    folder = migrations_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        mig_id = _next_id(folder, "MIG", _MIG_ID_RE)
        rec = {"id": mig_id, **meta}
        path = folder / f"{mig_id}.md"
        lines = [
            f"# {mig_id}: {rec['direction']} ({rec.get('destination_kind') or 'import'})",
            "",
            f"Schema: `{CASE_SCHEMA}` · TLP: `{rec['tlp']}` · SHA-256: `{rec.get('content_sha256', '')[:16]}…`",
            "",
        ]
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(rec, "\n".join(lines)))
            return rec
        except FileExistsError:
            continue
    raise MigrationError("Could not allocate a new migration audit ID.")


def load_migrations(space_dir: Path, for_export: bool = False) -> List[Dict[str, Any]]:
    folder = migrations_dir(space_dir)
    if not folder.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("MIG-*.md")):
        if not _MIG_ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
            if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
                continue
            meta["tlp"] = tlp.value
            items.append(meta)
        except Exception:
            continue
    return items


def export_case_bundle(
    space_dir: Path,
    vault: Any,
    *,
    space_id: str = "default",
    title: str = "",
    lens: str = "research",
    destination_kind: str = "local_file",
    destination_url: str = "",
    local_compute_confirmed: bool = False,
    include_private: bool = False,
    pseudonymize: bool = False,
    consent: Optional[Mapping[str, Any]] = None,
    researcher: str = "researcher",
    mcda_list: Sequence[Mapping[str, Any]] = (),
    cba_list: Sequence[Mapping[str, Any]] = (),
    game_theory_list: Sequence[Mapping[str, Any]] = (),
    voting_list: Sequence[Mapping[str, Any]] = (),
    triage_list: Sequence[Mapping[str, Any]] = (),
    governance_data: Optional[Mapping[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Export a Claimthinking decision case as a verified `ct-pt-case-v1` JSON bundle."""
    alias = _make_pseudonymizer(pseudonymize)
    omitted_private = 0
    unverified_omitted = 0
    included_tlps: List[TLPLevel] = []

    def allow(tlp_val: Any) -> bool:
        nonlocal omitted_private
        lvl = parse_tlp(tlp_val, default=TLPLevel.RED)
        if not include_private and lvl not in (TLPLevel.CLEAR, TLPLevel.GREEN):
            omitted_private += 1
            return False
        included_tlps.append(lvl)
        return True

    # Options (hypotheses)
    options: List[Dict[str, Any]] = []
    if vault is not None:
        for h in sorted(getattr(vault, "hypotheses", {}).values(), key=lambda x: x.id):
            if not allow(getattr(h, "tlp", TLPLevel.RED)):
                continue
            options.append(
                {
                    "id": h.id,
                    "title": h.title,
                    "statement": getattr(h, "statement", h.title),
                    "status": getattr(h.status, "value", str(h.status)),
                    "falsification_criterion": getattr(h, "falsification_criterion", ""),
                    "tlp": parse_tlp(getattr(h, "tlp", TLPLevel.RED), default=TLPLevel.RED).value,
                }
            )

    # Evidence refs: code-verified verbatim quotes ONLY
    evidence_refs: List[Dict[str, Any]] = []
    if vault is not None:
        for c in sorted(getattr(vault, "claims", {}).values(), key=lambda x: x.id):
            if not allow(getattr(c, "tlp", TLPLevel.RED)):
                continue
            ver = getattr(c, "verification", None)
            if ver is None or getattr(ver, "status", None) != VerificationStatus.VERIFIED:
                unverified_omitted += 1
                continue
            evidence_refs.append(
                {
                    "claim_id": c.id,
                    "paper_id": getattr(c, "paper_id", ""),
                    "page": getattr(c, "page", None),
                    "quote": getattr(c, "quote", ""),
                    "verification_status": "verified",
                    "doc_sha256": getattr(ver, "doc_sha256", "") or getattr(ver, "sha256", ""),
                    "tlp": parse_tlp(getattr(c, "tlp", TLPLevel.RED), default=TLPLevel.RED).value,
                }
            )

    # Criteria & MCDA
    criteria: List[Dict[str, Any]] = []
    mcda_results: List[Dict[str, Any]] = []
    for m in mcda_list:
        if not allow(m.get("tlp")):
            continue
        if not criteria:
            for cr in m.get("criteria") or []:
                criteria.append(
                    {
                        "id": str(cr.get("id") or ""),
                        "name": str(cr.get("name") or ""),
                        "weight": cr.get("weight", 0),
                        "is_benefit": bool(cr.get("is_benefit", True)),
                    }
                )
        lock = m.get("criteria_lock") or {}
        mcda_results.append(
            {
                "id": m.get("id"),
                "title": m.get("title"),
                "locked": bool(lock.get("locked")),
                "fingerprint": lock.get("fingerprint", ""),
                "topsis_winner": ((m.get("results") or {}).get("topsis") or [{}])[0].get("option_id")
                if ((m.get("results") or {}).get("topsis"))
                else None,
            }
        )

    # CBA summaries
    cba_results: List[Dict[str, Any]] = []
    for cba in cba_list:
        if not allow(cba.get("tlp")):
            continue
        cba_results.append(
            {
                "id": cba.get("id"),
                "title": cba.get("title"),
                "currency": cba.get("currency", "EUR"),
                "horizon_years": cba.get("horizon_years", 5),
                "verified_quote_share": cba.get("verified_quote_share"),
            }
        )

    # Stakeholders & game theory results
    stakeholders: List[Dict[str, Any]] = []
    gt_results: List[Dict[str, Any]] = []
    for g in game_theory_list:
        if not allow(g.get("tlp")):
            continue
        params = g.get("params") or {}
        if g.get("kind") == "principal_agent":
            for s in params.get("stakeholders") or []:
                stakeholders.append(
                    {
                        "id": s.get("id"),
                        "name": alias(s.get("name") or s.get("id")),
                        "role": s.get("role", ""),
                        "is_principal": bool(s.get("is_principal")),
                        "has_veto": bool(s.get("has_veto")),
                    }
                )
        gt_results.append(
            {
                "id": g.get("id"),
                "title": g.get("title"),
                "kind": g.get("kind"),
                "implementation_risk": (g.get("evaluation") or {}).get("implementation_risk"),
            }
        )

    # Open objections (dissenting opinions)
    open_objections: List[Dict[str, Any]] = []
    for d in ((governance_data or {}).get("dissents") or []):
        if not allow(d.get("tlp")):
            continue
        open_objections.append(
            {
                "id": d.get("id"),
                "author": alias(d.get("author")),
                "role": d.get("role", ""),
                "summary": d.get("summary", ""),
                "status": d.get("status", "open"),
                "objection_sha256": d.get("objection_sha256", ""),
            }
        )

    # Voting summaries
    voting_results: List[Dict[str, Any]] = []
    for v in voting_list:
        if not allow(v.get("tlp")):
            continue
        ev = v.get("evaluation") or {}
        voting_results.append(
            {
                "id": v.get("id"),
                "title": v.get("title"),
                "method": v.get("method"),
                "winner": ev.get("winner"),
                "condorcet_winner": ev.get("condorcet_winner"),
                "findings": [f.get("code") for f in (ev.get("findings") or [])],
            }
        )

    # Triage summaries
    triage_results: List[Dict[str, Any]] = []
    for t in triage_list:
        if not allow(t.get("tlp")):
            continue
        triage_results.append(
            {
                "id": t.get("id"),
                "title": t.get("title"),
                "kind": t.get("kind"),
                "recommended_tier": (t.get("evaluation") or {}).get("recommended_tier"),
            }
        )

    max_tlp = strictest_tlp(included_tlps) if included_tlps else TLPLevel.CLEAR
    recorded_consent = _check_destination_and_consent(
        destination_kind=destination_kind,
        destination_url=destination_url,
        local_compute_confirmed=local_compute_confirmed,
        include_private=include_private,
        max_tlp=max_tlp,
        consent=consent,
    )

    exported_at = _now()
    bundle: Dict[str, Any] = {
        "schema": CASE_SCHEMA,
        "case_meta": {
            "case_id": f"{space_id}-{exported_at[:10]}",
            "space_id": space_id,
            "title": _clean(title or space_id, 200),
            "lens": lens,
            "tlp": max_tlp.value,
            "exported_at": exported_at,
            "source_app": SOURCE_APP,
            "pseudonymized": bool(pseudonymize),
            "omitted_private_count": omitted_private,
        },
        "options": options,
        "criteria": criteria,
        "evidence_refs": evidence_refs,
        "stakeholders": stakeholders,
        "open_objections": open_objections,
        "model_results": {
            "mcda": mcda_results,
            "cba": cba_results,
            "game_theory": gt_results,
            "voting": voting_results,
            "triage": triage_results,
        },
        "provenance": {
            "source_app": SOURCE_APP,
            "destination_kind": destination_kind,
            "destination_url": _clean(destination_url, 240) if destination_url else "",
            "exported_by": _clean(researcher, 120) or "researcher",
            "unverified_quotes_omitted": unverified_omitted,
            "recorded_consent": recorded_consent,
        },
    }
    sha = compute_bundle_sha256(bundle)
    bundle["case_meta"]["content_sha256"] = sha

    log_rec = _write_migration_log(
        space_dir,
        {
            "direction": "ct_to_pt",
            "destination_kind": destination_kind,
            "tlp": max_tlp.value,
            "pseudonymized": bool(pseudonymize),
            "omitted_private_count": omitted_private,
            "option_count": len(options),
            "evidence_count": len(evidence_refs),
            "content_sha256": sha,
            "recorded_consent": recorded_consent,
            "created_at": exported_at,
            "created_by": _clean(researcher, 120) or "researcher",
        },
    )
    return bundle, log_rec


def _next_hypothesis_num(hyp_dir: Path) -> int:
    if not hyp_dir.exists():
        return 1
    nums = [int(m.group(1)) for p in hyp_dir.glob("H-*.md") if (m := _HYP_ID_RE.fullmatch(p.stem))]
    return (max(nums) + 1) if nums else 1


def import_case_bundle(
    space_dir: Path,
    bundle: Mapping[str, Any],
    *,
    researcher: str = "researcher",
    default_tlp: str = "TLP:RED",
    create_mcda_draft: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Import a `ct-pt-case-v1` bundle from Peacethinking into Claimthinking for verification."""
    verify_bundle_integrity(bundle)
    meta = bundle.get("case_meta") or {}
    base_tlp = parse_tlp(default_tlp or meta.get("tlp"), default=TLPLevel.RED)
    now = _now()
    actor = _clean(researcher, 120) or "researcher"

    raw_options = bundle.get("options") or []
    if not isinstance(raw_options, list) or not raw_options:
        raise MigrationError("Bundle contains no options to import.")

    hyp_dir = Path(space_dir) / "hypotheses"
    hyp_dir.mkdir(parents=True, exist_ok=True)
    next_num = _next_hypothesis_num(hyp_dir)
    imported_hyps: List[Dict[str, str]] = []

    for opt in raw_options:
        if not isinstance(opt, Mapping):
            continue
        title = _clean(opt.get("title") or opt.get("label") or opt.get("id"), 200)
        if not title:
            continue
        statement = _clean(opt.get("statement") or title, 1500)
        falsif = _clean(
            opt.get("falsification_criterion") or "Define a measurable condition that would refute this imported option.",
            600,
        )
        hid = f"H-{next_num:03d}"
        next_num += 1
        hmeta: Dict[str, Any] = {
            "id": hid,
            "title": title,
            "statement": statement,
            "status": "untested",
            "tlp": base_tlp.value,
            "falsification_criterion": falsif,
            "counter_evidence_checked": False,
            "source_app": _clean(meta.get("source_app") or "peacethinking", 60),
            "imported_from_case": _clean(meta.get("case_id"), 120),
            "author": f"Peacethinking import (via {actor})",
            "last_edited_by": actor,
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        (hyp_dir / f"{hid}.md").write_text(dump_frontmatter(hmeta, statement + "\n"), encoding="utf-8")
        imported_hyps.append({"id": hid, "title": title})

    mcda_id = ""
    raw_criteria = bundle.get("criteria") or []
    if create_mcda_draft and isinstance(raw_criteria, list) and len(raw_criteria) >= 2 and len(imported_hyps) >= 2:
        saved_mcda = save_mcda_matrix(
            space_dir,
            {
                "title": f"Imported: {_clean(meta.get('title') or meta.get('case_id') or 'Peacethinking case', 120)}",
                "question": "Verify negotiated options rationally against criteria.",
                "tlp": base_tlp.value,
                "options": [{"id": h["id"], "label": h["title"], "hypothesis_id": h["id"]} for h in imported_hyps],
                "criteria": [
                    {
                        "id": str(cr.get("id") or f"c{i + 1}"),
                        "name": _clean(cr.get("name") or f"Criterion {i + 1}", 100),
                        "weight": float(cr.get("weight", 1.0)),
                        "is_benefit": bool(cr.get("is_benefit", True)),
                    }
                    for i, cr in enumerate(raw_criteria)
                    if isinstance(cr, Mapping)
                ],
                "cells": [],
            },
            researcher=actor,
        )
        mcda_id = saved_mcda["id"]

    sha = str(meta.get("content_sha256") or compute_bundle_sha256(bundle))
    log_rec = _write_migration_log(
        space_dir,
        {
            "direction": "pt_to_ct",
            "destination_kind": "local_vault",
            "tlp": base_tlp.value,
            "source_case_id": _clean(meta.get("case_id"), 120),
            "imported_hypotheses": [h["id"] for h in imported_hyps],
            "created_mcda_id": mcda_id,
            "content_sha256": sha,
            "created_at": now,
            "created_by": actor,
        },
    )
    return {"imported_hypotheses": imported_hyps, "created_mcda_id": mcda_id, "tlp": base_tlp.value}, log_rec
