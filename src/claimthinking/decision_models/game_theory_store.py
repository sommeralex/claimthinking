"""Plain-text persistence for Game Theory, Principal-Agent, Stopping & Deep Uncertainty (CT-B108).

Records live under `<space_dir>/reviews/gametheory/GT-001.md` as human-readable
Markdown with YAML frontmatter. Missing or invalid privacy labels default to
`TLP:RED` (CT-B102). Static exports (`for_export=True`) omit `TLP:RED` and
`TLP:AMBER` analyses while allowing explicitly marked `TLP:CLEAR` examples.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..dms import parse_tlp
from ..models import TLPLevel
from ..utils import dump_frontmatter, parse_frontmatter
from .game_theory import evaluate_game_model

VALID_KINDS = frozenset(
    {
        "principal_agent",
        "bargaining",
        "strategic_2x2",
        "fair_division",
        "optimal_stopping",
        "deep_uncertainty",
    }
)
MAX_TITLE = 200
MAX_TEXT = 2000
_ID_RE = re.compile(r"GT-\d{3,}")


class GameTheoryInputError(ValueError):
    """Raised when a game-theory / strategic analysis payload is invalid."""


def game_theory_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "reviews" / "gametheory"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value or ""))
    return cleaned.strip()[:limit]


def _path(space_dir: Path, analysis_id: str) -> Path:
    if not _ID_RE.fullmatch(analysis_id or ""):
        raise KeyError(f"Unknown strategic analysis '{analysis_id}'.")
    return game_theory_dir(space_dir) / f"{analysis_id}.md"


def _next_id(space_dir: Path) -> str:
    folder = game_theory_dir(space_dir)
    if not folder.exists():
        return "GT-001"
    nums = [
        int(m.group(1))
        for p in folder.glob("GT-*.md")
        if (m := re.fullmatch(r"GT-(\d+)", p.stem))
    ]
    return f"GT-{(max(nums) + 1) if nums else 1:03d}"


def _body_text(meta: Dict[str, Any]) -> str:
    lines = [f"# {meta['id']}: {meta['title']}", ""]
    if meta.get("question"):
        lines.extend([meta["question"], ""])
    lines.append(f"Model kind: `{meta['kind']}` · Privacy: `{meta['tlp']}`")
    if meta.get("notes"):
        lines.extend(["", "## Notes", "", meta["notes"]])
    lines.extend(["", "## Parameters (JSON)", "", "```json", json.dumps(meta.get("params") or {}, indent=2), "```", ""])
    return "\n".join(lines)


def _enrich(meta: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(meta)
    out["tlp"] = parse_tlp(out.get("tlp"), default=TLPLevel.RED).value
    kind = str(out.get("kind") or "principal_agent")
    params = out.get("params") if isinstance(out.get("params"), dict) else {}
    out["kind"] = kind
    out["params"] = params
    try:
        out["evaluation"] = evaluate_game_model(kind, params)
    except Exception as exc:
        out["evaluation"] = {"error": str(exc)}
    return out


def load_game_analyses(
    space_dir: Path,
    for_export: bool = False,
) -> List[Dict[str, Any]]:
    """Load saved strategic analyses; omit TLP:RED/TLP:AMBER when `for_export=True`."""
    folder = game_theory_dir(space_dir)
    if not folder.exists():
        return []
    items: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("GT-*.md")):
        if not _ID_RE.fullmatch(path.stem):
            continue
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
            meta.setdefault("id", path.stem)
            tlp = parse_tlp(meta.get("tlp"), default=TLPLevel.RED)
            if for_export and tlp not in (TLPLevel.CLEAR, TLPLevel.GREEN):
                continue
            items.append(_enrich(meta))
        except Exception:
            continue
    return items


def save_game_analysis(
    space_dir: Path,
    payload: Dict[str, Any],
    researcher: str = "researcher",
) -> Dict[str, Any]:
    """Validate, evaluate, and save a strategic analysis as plain Markdown."""
    title = _clean(payload.get("title"), MAX_TITLE)
    if not title:
        raise GameTheoryInputError("Give this strategic analysis a title.")

    kind = _clean(payload.get("kind") or "principal_agent", 40)
    if kind not in VALID_KINDS:
        raise GameTheoryInputError(f"Unsupported model kind '{kind}'.")

    params = payload.get("params")
    if not isinstance(params, dict):
        raise GameTheoryInputError("Model parameters must be an object.")

    try:
        evaluation = evaluate_game_model(kind, params)
    except (ValueError, KeyError, TypeError) as exc:
        raise GameTheoryInputError(str(exc)) from exc

    tlp = parse_tlp(payload.get("tlp"), default=TLPLevel.RED).value
    existing_id = _clean(payload.get("id"), 64)
    now = _now()
    actor = _clean(researcher, 120) or "researcher"

    if existing_id:
        old_path = _path(space_dir, existing_id)
        if not old_path.is_file():
            raise KeyError(f"Unknown strategic analysis '{existing_id}'.")
        old_meta, _ = parse_frontmatter(old_path.read_text(encoding="utf-8", errors="replace"))
        meta: Dict[str, Any] = {
            "id": existing_id,
            "title": title,
            "question": _clean(payload.get("question"), MAX_TEXT),
            "kind": kind,
            "tlp": tlp,
            "notes": _clean(payload.get("notes"), MAX_TEXT),
            "created_at": str(old_meta.get("created_at") or now),
            "created_by": str(old_meta.get("created_by") or actor),
            "updated_at": now,
            "updated_by": actor,
            "params": params,
        }
        old_path.write_text(dump_frontmatter(meta, _body_text(meta)), encoding="utf-8")
        return {**meta, "evaluation": evaluation}

    folder = game_theory_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        rec_id = _next_id(space_dir)
        meta = {
            "id": rec_id,
            "title": title,
            "question": _clean(payload.get("question"), MAX_TEXT),
            "kind": kind,
            "tlp": tlp,
            "notes": _clean(payload.get("notes"), MAX_TEXT),
            "created_at": now,
            "created_by": actor,
            "updated_at": now,
            "updated_by": actor,
            "params": params,
        }
        path = _path(space_dir, rec_id)
        try:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(dump_frontmatter(meta, _body_text(meta)))
            return {**meta, "evaluation": evaluation}
        except FileExistsError:
            continue
    raise GameTheoryInputError("Could not allocate a new strategic analysis ID.")


def delete_game_analysis(space_dir: Path, analysis_id: str) -> None:
    path = _path(space_dir, analysis_id)
    if not path.is_file():
        raise KeyError(f"Unknown strategic analysis '{analysis_id}'.")
    path.unlink()
