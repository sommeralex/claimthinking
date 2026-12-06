"""Notes (annotations) on documents: on a paragraph, a quoted passage or a region of an image.

A hypothesis says what might be true; a note only records what a researcher noticed at one
place in a document ("this axis is logarithmic", "compare with Fig. 3 in kim2025"). Notes do not
count as evidence and never change a hypothesis' status (CT-052).

Each note is one Markdown file `<project>/annotations/A-xxx.md`: the place it points at in flat
frontmatter fields, the note text as the body. Flat fields keep the file readable without PyYAML;
`to_web_annotation()` maps a note to the W3C Web Annotation model (TextQuoteSelector for text,
FragmentSelector `xywh=percent:` for image regions) for exchange with other annotation tools.

Rules enforced here, not in the browser:
- the document must exist in the project;
- a note is never less private than its document (the stricter level wins);
- a quoted passage is checked word for word against the archived text and the result is stored
  (`quote_found`), so an unchecked quote is always visible as such;
- an image region must lie inside the image.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .ai_providers import strictest_tlp
from .dms import _append_dms_audit, parse_tlp
from .models import TLPLevel
from .utils import dump_frontmatter, normalize_for_quote_match, parse_frontmatter

MAX_NOTE_CHARS = 5000
MAX_QUOTE_CHARS = 2000
_ID_RE = re.compile(r"A-\d{3,}")
_REGION_RE = re.compile(r"^xywh=percent:([0-9.]+),([0-9.]+),([0-9.]+),([0-9.]+)$")


def annotations_dir(space_dir: Path) -> Path:
    return Path(space_dir) / "annotations"


def _path_for(space_dir: Path, ann_id: str) -> Path:
    if not _ID_RE.fullmatch(ann_id or ""):
        raise KeyError(f"Unknown note '{ann_id}'.")
    return annotations_dir(space_dir) / f"{ann_id}.md"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_region(raw: str) -> str:
    """`xywh=percent:x,y,w,h` with the box inside the image, rounded to 0.01 %; else ValueError."""
    m = _REGION_RE.match(str(raw or "").strip())
    if not m:
        raise ValueError("The region must look like xywh=percent:x,y,w,h.")
    x, y, w, h = (round(float(v), 2) for v in m.groups())
    if w < 0.5 or h < 0.5:
        raise ValueError("The box is too small. Drag a larger box on the image.")
    if x < 0 or y < 0 or x + w > 100.01 or y + h > 100.01:
        raise ValueError("The box must lie inside the image.")
    return f"xywh=percent:{x:g},{y:g},{w:g},{h:g}"


def _page_text(paper: Any, page: Optional[int]) -> str:
    pages = list(getattr(paper, "pages", []) or [])
    if page is None:
        return "\n\n".join(p.text for p in pages)
    return next((p.text for p in pages if p.page == page), "")


def _paragraphs(text: str) -> List[str]:
    """Paragraphs as the reader shows them: split at blank lines."""
    return [p.strip() for p in re.split(r"\n{2,}", text or "") if p.strip()]


def _to_payload(meta: Dict[str, Any], body: str) -> Dict[str, Any]:
    def _int(v: Any) -> Optional[int]:
        try:
            return int(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None

    return {
        "id": str(meta.get("id") or ""),
        "source": str(meta.get("source") or ""),
        "page": _int(meta.get("page")),
        "paragraph": _int(meta.get("paragraph")),
        "exact": str(meta.get("exact") or ""),
        "region": str(meta.get("region") or ""),
        "quote_found": meta.get("quote_found") if isinstance(meta.get("quote_found"), bool) else None,
        "links": [str(x) for x in (meta.get("links") or []) if str(x).strip()],
        "tlp": parse_tlp(meta.get("tlp"), TLPLevel.RED).value,
        "note": body.strip(),
        "created_by": str(meta.get("created_by") or ""),
        "created_at": str(meta.get("created_at") or ""),
        "updated_by": str(meta.get("updated_by") or ""),
        "updated_at": str(meta.get("updated_at") or ""),
    }


def load_annotations(
    space_dir: Path, exclude_tlp_red: bool = False, paper_ids: Optional[Iterable[str]] = None
) -> List[Dict[str, Any]]:
    """All notes of a project, oldest first. Shareable exports pass exclude_tlp_red=True.

    With `paper_ids`, notes on documents that are not in that set are left out (a private
    document removed from an export takes its notes with it, even if a note's own level is lower).
    """
    folder = annotations_dir(space_dir)
    if not folder.is_dir():
        return []
    keep = set(paper_ids) if paper_ids is not None else None
    out: List[Dict[str, Any]] = []
    for path in sorted(folder.glob("A-*.md")):
        if not _ID_RE.fullmatch(path.stem):
            continue
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        ann = _to_payload(meta, body)
        if not ann["id"] or not ann["source"]:
            continue
        if exclude_tlp_red and ann["tlp"] == TLPLevel.RED.value:
            continue
        if keep is not None and ann["source"] not in keep:
            continue
        out.append(ann)
    return out


def _write(path: Path, ann: Dict[str, Any], exclusive: bool = False) -> None:
    meta: Dict[str, Any] = {"id": ann["id"], "type": "annotation", "motivation": "commenting", "source": ann["source"]}
    for key in ("page", "paragraph"):
        if ann.get(key) is not None:
            meta[key] = ann[key]
    if ann.get("exact"):
        meta["exact"] = ann["exact"]
        meta["quote_found"] = bool(ann.get("quote_found"))
    if ann.get("region"):
        meta["region"] = ann["region"]
    meta["links"] = list(ann.get("links") or [])
    meta["tlp"] = ann["tlp"]
    for key in ("created_by", "created_at", "updated_by", "updated_at"):
        if ann.get(key):
            meta[key] = ann[key]
    text = dump_frontmatter(meta, ann["note"].strip() + "\n")
    with path.open("x" if exclusive else "w", encoding="utf-8") as fh:
        fh.write(text)


def _check_links(vault: Any, links: Iterable[str]) -> List[str]:
    clean = []
    for hid in links or []:
        hid = str(hid).strip()
        if not hid:
            continue
        if hid not in getattr(vault, "hypotheses", {}):
            raise ValueError(f"Unknown hypothesis '{hid}'.")
        if hid not in clean:
            clean.append(hid)
    return clean


def _check_note(note: str) -> str:
    note = str(note or "").strip()
    if not note:
        raise ValueError("Write the note first.")
    if len(note) > MAX_NOTE_CHARS:
        raise ValueError(f"The note is longer than {MAX_NOTE_CHARS} characters.")
    return note


def create_annotation(
    space_dir: Path,
    vault: Any,
    *,
    source: str,
    note: str,
    page: Optional[int] = None,
    paragraph: Optional[int] = None,
    exact: str = "",
    region: str = "",
    links: Iterable[str] = (),
    tlp: Any = None,
    researcher: str = "",
) -> Dict[str, Any]:
    """Validate and store one note; returns it in payload form."""
    paper = getattr(vault, "papers", {}).get(source)
    if paper is None:
        raise KeyError(f"Unknown document '{source}'.")
    note = _check_note(note)
    is_image = str(getattr(paper, "source_format", "")).startswith("image/")
    ann: Dict[str, Any] = {"source": source, "note": note, "page": None, "paragraph": None, "exact": "", "region": ""}

    if region:
        if not is_image:
            raise ValueError("Boxes can only be drawn on images.")
        ann["region"] = normalize_region(region)
    elif not is_image:
        if page is not None:
            page = int(page)
            if not any(p.page == page for p in paper.pages):
                raise ValueError(f"'{source}' has no part {page}.")
            ann["page"] = page
        if paragraph is not None:
            if ann["page"] is None:
                raise ValueError("A paragraph needs its page or section.")
            paragraph = int(paragraph)
            if not 1 <= paragraph <= max(1, len(_paragraphs(_page_text(paper, ann["page"])))):
                raise ValueError(f"Part {ann['page']} has no paragraph {paragraph}.")
            ann["paragraph"] = paragraph
        # One line: selections from a PDF carry line breaks that only mean "end of a printed
        # line", and a single line stays readable in the file without PyYAML.
        exact = " ".join(str(exact or "").split())
        if exact:
            if len(exact) > MAX_QUOTE_CHARS:
                raise ValueError(f"The marked passage is longer than {MAX_QUOTE_CHARS} characters.")
            ann["exact"] = exact
            haystack = normalize_for_quote_match(_page_text(paper, ann["page"])).lower()
            ann["quote_found"] = bool(haystack) and normalize_for_quote_match(exact).lower() in haystack

    ann["links"] = _check_links(vault, links)
    doc_tlp = getattr(paper, "tlp", TLPLevel.RED)
    ann["tlp"] = strictest_tlp([doc_tlp, parse_tlp(tlp, doc_tlp)]).value
    ann["created_by"] = str(researcher or "researcher")
    ann["created_at"] = _now()

    folder = annotations_dir(space_dir)
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):  # two notes saved at the same moment must not get the same number
        nums = [int(m.group(1)) for p in folder.glob("A-*.md") if (m := re.fullmatch(r"A-(\d+)", p.stem))]
        ann["id"] = f"A-{(max(nums) + 1) if nums else 1:03d}"
        try:
            _write(folder / f"{ann['id']}.md", ann, exclusive=True)
            break
        except FileExistsError:
            continue
    else:  # pragma: no cover
        raise RuntimeError("Could not find a free note number.")
    _append_dms_audit(
        vault_dir=Path(space_dir),
        action="ANNOTATE",
        record_id=ann["id"],
        tlp=ann["tlp"],
        sha256="",
        details={"source": source, "page": ann["page"], "paragraph": ann["paragraph"], "region": ann["region"]},
    )
    return _to_payload(*parse_frontmatter((folder / f"{ann['id']}.md").read_text(encoding="utf-8")))


def update_annotation(
    space_dir: Path,
    vault: Any,
    ann_id: str,
    *,
    note: Optional[str] = None,
    links: Optional[Iterable[str]] = None,
    researcher: str = "",
) -> Dict[str, Any]:
    """Change the text or the linked hypotheses of a note. Its place never changes."""
    path = _path_for(space_dir, ann_id)
    if not path.is_file():
        raise KeyError(f"Unknown note '{ann_id}'.")
    ann = _to_payload(*parse_frontmatter(path.read_text(encoding="utf-8", errors="replace")))
    if note is not None:
        ann["note"] = _check_note(note)
    if links is not None:
        ann["links"] = _check_links(vault, links)
    ann["updated_by"] = str(researcher or "researcher")
    ann["updated_at"] = _now()
    _write(path, ann)
    _append_dms_audit(vault_dir=Path(space_dir), action="ANNOTATE_EDIT", record_id=ann_id, tlp=ann["tlp"], sha256="", details={})
    return ann


def delete_annotation(space_dir: Path, ann_id: str, researcher: str = "") -> None:
    """Remove a note. Git keeps the old file; the audit log records who removed it."""
    path = _path_for(space_dir, ann_id)
    if not path.is_file():
        raise KeyError(f"Unknown note '{ann_id}'.")
    ann = _to_payload(*parse_frontmatter(path.read_text(encoding="utf-8", errors="replace")))
    path.unlink()
    _append_dms_audit(
        vault_dir=Path(space_dir),
        action="ANNOTATE_DELETE",
        record_id=ann_id,
        tlp=ann["tlp"],
        sha256="",
        details={"by": str(researcher or "researcher")},
    )


def to_web_annotation(ann: Dict[str, Any], base_uri: str = "urn:claimthinking:") -> Dict[str, Any]:
    """The note in the W3C Web Annotation Data Model (JSON-LD)."""
    target: Dict[str, Any] = {"source": f"{base_uri}document:{ann['source']}"}
    selectors: List[Dict[str, Any]] = []
    if ann.get("region"):
        selectors.append({"type": "FragmentSelector", "conformsTo": "http://www.w3.org/TR/media-frags/", "value": ann["region"]})
    if ann.get("page") is not None:
        selectors.append({"type": "FragmentSelector", "value": f"page={ann['page']}"})
    if ann.get("exact"):
        selectors.append({"type": "TextQuoteSelector", "exact": ann["exact"]})
    if len(selectors) == 2:  # the page, refined by the quote inside it
        target["selector"] = {**selectors[0], "refinedBy": selectors[1]}
    elif selectors:
        target["selector"] = selectors[0]
    out: Dict[str, Any] = {
        "@context": "http://www.w3.org/ns/anno.jsonld",
        "id": f"{base_uri}annotation:{ann['id']}",
        "type": "Annotation",
        "motivation": "commenting",
        "body": {"type": "TextualBody", "value": ann["note"], "format": "text/markdown"},
        "target": target,
        "creator": ann.get("created_by") or "",
        "created": ann.get("created_at") or "",
    }
    if ann.get("paragraph") is not None:
        out["target"]["claimthinking:paragraph"] = ann["paragraph"]
    if ann.get("links"):
        out["body"] = [out["body"]] + [
            {"type": "SpecificResource", "purpose": "linking", "source": f"{base_uri}hypothesis:{h}"} for h in ann["links"]
        ]
    return out
