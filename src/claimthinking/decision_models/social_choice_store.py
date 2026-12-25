"""Plain-text persistence for Committee Voting & Forecast Calibration (CT-B109).

Records live under:
- `<space_dir>/reviews/voting/VOTE-001.md`
- `<space_dir>/reviews/calibration/CAL-001.md`

Missing or invalid privacy labels default to `TLP:RED` (CT-B102). Static exports
(`for_export=True`) omit `TLP:RED` and `TLP:AMBER` records while retaining
explicitly marked `TLP:CLEAR` / `TLP:GREEN` examples.
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from ..dms import parse_tlp
from ..models import TLPLevel
from ..utils import dump_frontmatter, parse_frontmatter
from .social_choice import (
    compute_brier_decomposition,
    compute_ece,
    evaluate_committee_vote,
    fit_platt_scaling,
    validate_ranked_ballot,
    validate_weighted_ballot,
)

VALID_VOTE_METHODS = frozenset({"ranked", "approval", "weighted"})
MAX_TITLE = 200
MAX_TEXT = 2000
_VOTE_ID_RE = re.compile(r"VOTE-\d{3,}")
_CAL_ID_RE = re.compile(r"CAL-\d{3,}")


class VotingInputError(ValueError):
    """Raised when a committee vote payload fails validation."""


class CalibrationInputError(ValueError):
    """Raised when a forecast calibration payload fails validation."""


def voting_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "voting"


def calibration_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "calibration"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _next_id(folder: Path, prefix: str) -> str:
    if not folder.exists():
        return f"{prefix}-001"
    pat = re.compile(rf"{re.escape(prefix)}-(\d+)")
    nums = [int(m.group(1)) for p in folder.glob(f"{prefix}-*.md") if (m := pat.fullmatch(p.stem))]
    return f"{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def _vote_path(space_dir: Path, vote_id: str) -> Path:
    if not _VOTE_ID_RE.fullmatch(vote_id or ""):
        raise KeyError(f"Unknown committee vote '{vote_id}'.")
    return voting_dir(space_dir) / f"{vote_id}.md"


def _cal_path(space_dir: Path, forecast_id: str) -> Path:
    if not _CAL_ID_RE.fullmatch(forecast_id or ""):
        raise KeyError(f"Unknown forecast '{forecast_id}'.")
    return calibration_dir(space_dir) / f"{forecast_id}.md"


def _vote_body(meta: Dict[str, Any]) -> str:
    lines = [
        f"# {meta['id']}: {meta['title']}",
        "",
        f"Method: `{meta['method']}` · Privacy: `{meta['tlp']}` · Ballots: {len(meta.get('ballots') or [])}",
    ]
    if meta.get("question"):
        lines.extend(["", meta["question"]])
    if meta.get("notes"):
        lines.extend(["", "## Notes", "", meta["notes"]])
    lines.extend(["", "## Ballots (JSON)", "", "```json", json.dumps(meta.get("ballots") or [], indent=2), "```", ""])
    return "\n".join(lines)


def _enrich_vote(meta: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(meta)
    out["tlp"] = parse_tlp(out.get("tlp"), default=TLPLevel.RED).value
    method = str(out.get("method") or "ranked")
    option_ids = [str(o) for o in (out.get("option_ids") or [])]
    ballots = out.get("ballots") if isinstance(out.get("ballots"), list) else []
    point_budget = float(out.get("point_budget", 100))
    try:
        out["evaluation"] = evaluate_committee_vote(method, ballots, option_ids, point_budget)
    except Exception as exc:
        out["evaluation"] = {"error": str(exc), "findings": []}
    return out


def load_votes(space_dir: Path, for_export: bool = False) -> List[Dict[str, Any]]:
    folder = voting_dir(space_dir)
    if not folder.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("VOTE-*.md")):
        if not _VOTE_ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
            if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
                continue
            items.append(_enrich_vote(meta))
        except Exception:
            continue
    return items


def save_vote(space_dir: Path, payload: Dict[str, Any], researcher: str = "researcher") -> Dict[str, Any]:
    title = _clean(payload.get("title"), MAX_TITLE)
    if not title:
        raise VotingInputError("Give this committee vote a title.")
    method = _clean(payload.get("method") or "ranked", 20).lower()
    if method not in VALID_VOTE_METHODS:
        raise VotingInputError(f"Unsupported voting method '{method}'.")

    raw_opts = payload.get("option_ids") or []
    option_ids = [_clean(o, 120) for o in raw_opts if _clean(o, 120)]
    if len(option_ids) < 2:
        raise VotingInputError("Provide at least two options to vote on.")
    if len(set(option_ids)) != len(option_ids):
        raise VotingInputError("Option IDs must be unique.")

    ballots = payload.get("ballots")
    if not isinstance(ballots, list) or not ballots:
        raise VotingInputError("Add at least one ballot.")

    point_budget = float(payload.get("point_budget", 100))
    if not math.isfinite(point_budget) or point_budget <= 0:
        raise VotingInputError("Point budget must be positive.")

    for idx, b in enumerate(ballots, start=1):
        if not isinstance(b, dict):
            raise VotingInputError(f"Ballot {idx} is invalid.")
        if method == "ranked":
            check = validate_ranked_ballot(b, option_ids)
            if not check["valid"]:
                raise VotingInputError(f"Ballot {idx}: {'; '.join(check['errors'])}")
        elif method == "weighted":
            check = validate_weighted_ballot(b, option_ids, point_budget)
            if not check["valid"]:
                raise VotingInputError(f"Ballot {idx}: {'; '.join(check['errors'])}")

    evaluation = evaluate_committee_vote(method, ballots, option_ids, point_budget)
    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    existing_id = _clean(payload.get("id"), 64)
    now = _now()
    actor = _clean(researcher, 120) or "researcher"

    meta: Dict[str, Any] = {
        "id": existing_id or "",
        "title": title,
        "question": _clean(payload.get("question"), MAX_TEXT),
        "method": method,
        "option_ids": option_ids,
        "point_budget": point_budget,
        "ballots": ballots,
        "tlp": tlp,
        "notes": _clean(payload.get("notes"), MAX_TEXT),
        "created_at": now,
        "created_by": actor,
        "updated_at": now,
        "updated_by": actor,
    }
    if existing_id:
        old_path = _vote_path(space_dir, existing_id)
        if not old_path.is_file():
            raise KeyError(f"Unknown committee vote '{existing_id}'.")
        old_meta, _ = parse_frontmatter(old_path.read_text(encoding="utf-8", errors="replace"))
        meta["created_at"] = str(old_meta.get("created_at") or now)
        meta["created_by"] = str(old_meta.get("created_by") or actor)
        old_path.write_text(dump_frontmatter(meta, _vote_body(meta)), encoding="utf-8")
        return {**meta, "evaluation": evaluation}

    folder = voting_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(folder, "VOTE")
        meta["id"] = rec_id
        path = _vote_path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _vote_body(meta)))
            return {**meta, "evaluation": evaluation}
        except FileExistsError:
            continue
    raise VotingInputError("Could not allocate a new vote ID.")


def delete_vote(space_dir: Path, vote_id: str) -> None:
    path = _vote_path(space_dir, vote_id)
    if not path.is_file():
        raise KeyError(f"Unknown committee vote '{vote_id}'.")
    path.unlink()


# ============================================================================
# Forecast Calibration Store (CAL-001.md)
# ============================================================================


def _cal_body(meta: Dict[str, Any]) -> str:
    pct = round(float(meta.get("probability", 0.5)) * 100.0, 1)
    lines = [
        f"# {meta['id']}: {meta['statement']}",
        "",
        f"Probability: **{pct:g}%** · Status: `{meta['status']}` · Due: `{meta.get('due_date') or 'unspecified'}` · Privacy: `{meta['tlp']}`",
    ]
    if meta.get("status") == "resolved":
        lines.append(f"Outcome: **{'Yes' if meta.get('actual_outcome') else 'No'}** ({meta.get('resolved_at') or ''})")
        if meta.get("resolution_note"):
            lines.extend(["", meta["resolution_note"]])
    lines.append("")
    return "\n".join(lines)


def load_calibration_payload(space_dir: Path, for_export: bool = False) -> Dict[str, Any]:
    folder = calibration_dir(space_dir)
    forecasts: List[Dict[str, Any]] = []
    if folder.exists():
        for path in sorted(folder.glob("CAL-*.md")):
            if not _CAL_ID_RE.fullmatch(path.stem):
                continue
            try:
                meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
                meta.setdefault("id", path.stem)
                tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
                if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
                    continue
                meta["tlp"] = tlp.value
                meta["probability"] = float(meta.get("probability", 0.5))
                meta["status"] = str(meta.get("status") or "open")
                forecasts.append(meta)
            except Exception:
                continue

    resolved_preds = [
        {
            "confidence": float(f["probability"]),
            "actualOutcome": bool(f.get("actual_outcome")),
            "predictionId": f["id"],
        }
        for f in forecasts
        if f.get("status") == "resolved" and f.get("actual_outcome") is not None
    ]
    open_count = sum(1 for f in forecasts if f.get("status") != "resolved")
    return {
        "forecasts": forecasts,
        "open_count": open_count,
        "resolved_count": len(resolved_preds),
        "brier": compute_brier_decomposition(resolved_preds),
        "ece": compute_ece(resolved_preds),
        "platt": fit_platt_scaling(resolved_preds),
    }


def save_forecast(space_dir: Path, payload: Dict[str, Any], researcher: str = "researcher") -> Dict[str, Any]:
    statement = _clean(payload.get("statement"), 400)
    if not statement:
        raise CalibrationInputError("State the forecast clearly.")
    try:
        prob = float(payload.get("probability", 0.5))
    except (TypeError, ValueError) as exc:
        raise CalibrationInputError("Probability must be a number between 0 and 1.") from exc
    if not math.isfinite(prob) or prob < 0.0 or prob > 1.0:
        raise CalibrationInputError("Probability must be between 0 and 1 (0% to 100%).")

    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    now = _now()
    actor = _clean(researcher, 120) or "researcher"
    folder = calibration_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(folder, "CAL")
        meta: Dict[str, Any] = {
            "id": rec_id,
            "statement": statement,
            "probability": round(prob, 4),
            "due_date": _clean(payload.get("due_date"), 20),
            "target_id": _clean(payload.get("target_id"), 64),
            "status": "open",
            "actual_outcome": None,
            "resolution_note": "",
            "tlp": tlp,
            "created_at": now,
            "created_by": actor,
            "resolved_at": "",
            "resolved_by": "",
        }
        path = _cal_path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _cal_body(meta)))
            return meta
        except FileExistsError:
            continue
    raise CalibrationInputError("Could not allocate a new forecast ID.")


def resolve_forecast(
    space_dir: Path,
    forecast_id: str,
    actual_outcome: bool,
    note: str = "",
    researcher: str = "researcher",
) -> Dict[str, Any]:
    path = _cal_path(space_dir, forecast_id)
    if not path.is_file():
        raise KeyError(f"Unknown forecast '{forecast_id}'.")
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    meta["status"] = "resolved"
    meta["actual_outcome"] = bool(actual_outcome)
    meta["resolution_note"] = _clean(note, MAX_TEXT)
    meta["resolved_at"] = _now()
    meta["resolved_by"] = _clean(researcher, 120) or "researcher"
    meta["tlp"] = parse_tlp(meta.get("tlp"), default=TLPLevel.RED).value
    path.write_text(dump_frontmatter(meta, _cal_body(meta)), encoding="utf-8")
    return meta


def delete_forecast(space_dir: Path, forecast_id: str) -> None:
    path = _cal_path(space_dir, forecast_id)
    if not path.is_file():
        raise KeyError(f"Unknown forecast '{forecast_id}'.")
    path.unlink()
