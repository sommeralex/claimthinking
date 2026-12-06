"""Hypothesis provenance: document references, version history and the data behind the smart card.

Design notes
------------
* A hypothesis can point at documents at three levels of precision: the whole document
  (`[[PAPER]]`), a page (`[[PAPER]] p.4`) or one paragraph (`[[PAPER]] p.4 ¶3`). The locator is
  stored as one readable string in the YAML frontmatter (`source_refs`) so it survives the stdlib
  fallback YAML parser and stays Obsidian-friendly.
* A reference never stores quoted text. The text shown next to a reference is read from the
  archived page at display time, so a reference can never carry a fabricated quote. Word-for-word
  evidence stays the job of claims (which are verified against the page).
* Paragraph numbers follow the Document Reader: page text split on blank lines, counted from 1.
* Every save keeps the previous file as `hypotheses/_history/<ID>/v<NNN>.md` (plain text, never
  read as a live hypothesis because the vault loader only globs `hypotheses/*.md`).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from .utils import parse_frontmatter

_REF_RE = re.compile(
    r"^\s*\[\[(?P<paper>[^\]]+)\]\]"
    r"(?:\s*p\.?\s*(?P<page>\d+))?"
    r"(?:\s*¶\s*(?P<para>\d+))?"
    r"(?:\s*[—-]+\s*(?P<note>.*))?\s*$"
)


def parse_source_ref(raw: str) -> Optional[Dict[str, Any]]:
    """Parse `[[PAPER]] p.4 ¶3 — note`. Returns None for strings that are not a locator."""
    m = _REF_RE.match(str(raw or ""))
    if not m:
        return None
    page = int(m.group("page")) if m.group("page") else None
    para = int(m.group("para")) if m.group("para") and page else None
    return {
        "paper_id": m.group("paper").strip(),
        "page": page,
        "paragraph": para,
        "note": (m.group("note") or "").strip(),
        "level": "paragraph" if para else ("page" if page else "document"),
    }


def format_source_ref(paper_id: str, page: Any = None, paragraph: Any = None, note: str = "") -> str:
    paper_id = re.sub(r"[\[\]\n]", "", str(paper_id or "")).strip()
    if not paper_id:
        raise ValueError("A document reference needs a document ID.")
    out = f"[[{paper_id}]]"
    try:
        pg = int(page) if page not in (None, "") else None
    except (TypeError, ValueError):
        pg = None
    try:
        para = int(paragraph) if paragraph not in (None, "") else None
    except (TypeError, ValueError):
        para = None
    if pg and pg > 0:
        out += f" p.{pg}"
        if para and para > 0:
            out += f" ¶{para}"
    note = re.sub(r"\s+", " ", str(note or "")).strip()
    if note:
        out += f" — {note}"
    return out


def normalize_source_refs(values: Any) -> List[str]:
    """Accept strings or {paper_id, page, paragraph, note} dicts; return canonical locator strings."""
    if isinstance(values, str):
        values = [values]
    out: List[str] = []
    for v in values or []:
        if isinstance(v, dict):
            s = format_source_ref(v.get("paper_id"), v.get("page"), v.get("paragraph"), v.get("note") or "")
        else:
            parsed = parse_source_ref(str(v))
            if not parsed:
                continue
            s = format_source_ref(parsed["paper_id"], parsed["page"], parsed["paragraph"], parsed["note"])
        if s not in out:
            out.append(s)
    return out


def split_paragraphs(page_text: str) -> List[str]:
    """Same rule as the Document Reader (app.js): split on blank lines, drop empties."""
    return [p.strip() for p in re.split(r"\n{2,}", page_text or "") if p.strip()]


def resolve_source_refs(refs: List[str], papers: Dict[str, Any], excerpt_chars: int = 240) -> List[Dict[str, Any]]:
    """Attach document title and the archived text at the locator (read from the source, not stored)."""
    out: List[Dict[str, Any]] = []
    for raw in refs:
        r = parse_source_ref(raw)
        if not r:
            continue
        paper = papers.get(r["paper_id"])
        r["raw"] = raw
        r["found"] = paper is not None
        r["paper_title"] = getattr(paper, "title", "") if paper is not None else ""
        r["excerpt"] = ""
        r["locator_valid"] = paper is not None
        if paper is not None and r["page"]:
            page = next((pg for pg in paper.pages if pg.page == r["page"]), None)
            if page is None:
                r["locator_valid"] = False
            else:
                text = page.text or ""
                if r["paragraph"]:
                    paras = split_paragraphs(text)
                    if r["paragraph"] <= len(paras):
                        text = paras[r["paragraph"] - 1]
                    else:
                        r["locator_valid"] = False
                        text = ""
                text = re.sub(r"\s+", " ", text).strip()
                r["excerpt"] = text[:excerpt_chars] + ("…" if len(text) > excerpt_chars else "")
        out.append(r)
    return out


# ------------------------------------------------------------------ version history
def snapshot_previous_version(current_file: Path, hypothesis_id: str, version: int) -> Optional[Path]:
    """Copy the file as it is now into `_history/<ID>/v<NNN>.md` before it gets overwritten."""
    current_file = Path(current_file)
    if not current_file.exists():
        return None
    hist = current_file.parent / "_history" / hypothesis_id
    hist.mkdir(parents=True, exist_ok=True)
    target = hist / f"v{int(version):03d}.md"
    n = 1
    while target.exists():  # never overwrite history, even if version numbers were edited by hand
        target = hist / f"v{int(version):03d}-{n}.md"
        n += 1
    shutil.copy2(current_file, target)
    return target


_VERSION_FIELDS = (
    "title", "statement", "status", "tlp", "falsification_criterion", "author_context",
    "source_refs", "depends_on", "conflicts_with", "competing_group",
)


def _summarize(meta: Dict[str, Any], body: str, version: int, file_name: str) -> Dict[str, Any]:
    entry = {k: meta.get(k) for k in _VERSION_FIELDS}
    entry.update(
        version=version,
        file=file_name,
        author=str(meta.get("author") or ""),
        last_edited_by=str(meta.get("last_edited_by") or meta.get("author") or ""),
        updated_at=str(meta.get("updated_at") or ""),
        change_note=str(meta.get("change_note") or ""),
        notes=(body or "").strip()[:2000],
    )
    return entry


def list_versions(history_dir: str, current: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Oldest-first list of versions, ending with the current one. Each entry names changed fields."""
    versions: List[Dict[str, Any]] = []
    hist = Path(history_dir) if history_dir else None
    if hist and hist.is_dir():
        for f in sorted(hist.glob("v*.md")):
            try:
                meta, body = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            m = re.match(r"v(\d+)", f.stem)
            versions.append(_summarize(meta, body, int(m.group(1)) if m else len(versions) + 1, f.name))
    versions.append(dict(current, file="current"))
    prev: Optional[Dict[str, Any]] = None
    for v in versions:
        v["changed"] = [k for k in _VERSION_FIELDS if prev is not None and (prev.get(k) or None) != (v.get(k) or None)]
        prev = v
    return versions
