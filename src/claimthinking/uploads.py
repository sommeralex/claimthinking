"""Upload rules shared by the web upload, the 'Add the PDF' action and the UI copy.

One place decides which files are accepted, how large they may be, and what a researcher is
told about each type. The browser checks the same rules first (``index.html`` ``accept`` and
``app.js`` ``UPLOAD_RULES``); a test keeps the three in sync. The server always re-checks,
because a browser check can be bypassed.
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import pdf_layout
from .dms import _append_dms_audit, extract_pdf_pages
from .doc_formats import IMAGE_SIGNATURES, IMAGE_SUFFIXES
from .models import PageText
from .utils import dump_frontmatter, normalize_for_quote_match, parse_frontmatter, sha256_bytes

# Suffix -> (short label, what happens to it). Wording is what the UI shows.
ALLOWED_UPLOAD_TYPES: Dict[str, Dict[str, str]] = {
    ".pdf": {
        "label": "PDF",
        "becomes": "Text is read page by page; the original PDF is kept for the reader. "
        "Scanned PDFs without a text layer give no text (no text recognition / OCR).",
    },
    ".docx": {
        "label": "Word",
        "becomes": "Text is split into sections at its headings; the original file is kept. "
        "Word has no fixed pages, so places are given as section numbers.",
    },
    ".tex": {"label": "LaTeX", "becomes": "Each \\section becomes one page."},
    ".md": {"label": "Markdown", "becomes": "The whole file becomes one page."},
    ".txt": {"label": "Plain text", "becomes": "The whole file becomes one page."},
    ".bib": {
        "label": "BibTeX",
        "becomes": "Only references and abstracts are imported, no full text.",
    },
    ".png": {"label": "Image", "becomes": "Kept as it is. Draw a box on it in the reader to add a note."},
    ".jpg": {"label": "Image", "becomes": "Kept as it is. Draw a box on it in the reader to add a note."},
    ".jpeg": {"label": "Image", "becomes": "Kept as it is. Draw a box on it in the reader to add a note."},
    ".webp": {"label": "Image", "becomes": "Kept as it is. Draw a box on it in the reader to add a note."},
}

# Refused with a specific hint instead of the generic "not supported".
REFUSED_WITH_HINT: Dict[str, str] = {
    ".doc": "old Word files (.doc) cannot be read. Open it in Word or LibreOffice and save it as .docx.",
    ".svg": "SVG images can contain scripts and are not accepted. Export it as PNG.",
}

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
# Files travel base64-encoded inside JSON (+33 %), plus a small envelope.
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES * 4 // 3 + 1024 * 1024
# A page with fewer visible characters than this counts as "no text" (scan, image-only page).
MIN_PAGE_TEXT_CHARS = 20


class UploadRejected(ValueError):
    """A file the server refuses, with a plain-language reason and an HTTP status."""

    def __init__(self, code: str, message: str, http_status: int) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _human_size(n: int) -> str:
    return f"{n / (1024 * 1024):.0f} MB" if n >= 1024 * 1024 else f"{max(1, n // 1024)} KB"


def check_upload(filename: str, data: bytes) -> str:
    """Return the normalized suffix of an accepted file, or raise UploadRejected."""
    suffix = Path(filename or "").suffix.lower()
    if suffix in REFUSED_WITH_HINT:
        raise UploadRejected("unsupported_type", f"'{filename}' was not added: {REFUSED_WITH_HINT[suffix]}", 415)
    if suffix not in ALLOWED_UPLOAD_TYPES:
        allowed = ", ".join(sorted(ALLOWED_UPLOAD_TYPES))
        shown = suffix or "no file extension"
        raise UploadRejected(
            "unsupported_type",
            f"'{filename}' was not added: {shown} files are not supported. Allowed: {allowed}.",
            415,
        )
    if not data:
        raise UploadRejected("empty", f"'{filename}' was not added: the file is empty.", 400)
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(
            "too_large",
            f"'{filename}' was not added: {_human_size(len(data))} is larger than the limit of "
            f"{_human_size(MAX_UPLOAD_BYTES)} per file.",
            413,
        )
    if suffix == ".pdf" and not data.lstrip()[:5].startswith(b"%PDF-"):
        raise UploadRejected(
            "not_a_pdf",
            f"'{filename}' was not added: it is named .pdf but is not a PDF file.",
            415,
        )
    if suffix in IMAGE_SIGNATURES and not IMAGE_SIGNATURES[suffix](data):
        raise UploadRejected(
            "not_an_image",
            f"'{filename}' was not added: it is named {suffix} but is not a {suffix[1:].upper()} image.",
            415,
        )
    if suffix == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise UploadRejected(
            "not_a_docx",
            f"'{filename}' was not added: it is named .docx but is not a Word document.",
            415,
        )
    return suffix


def pages_without_text(pages: Sequence[PageText]) -> List[int]:
    """Page numbers whose extracted text is (almost) empty."""
    return [p.page for p in pages if len(re.sub(r"\s+", "", p.text or "")) < MIN_PAGE_TEXT_CHARS]


def text_layer_warning(pages: Sequence[PageText]) -> str:
    """Plain-language warning when a PDF gave no or partial text, else ''."""
    if not pages:
        return "No pages could be read from this PDF."
    empty = pages_without_text(pages)
    if not empty:
        return ""
    if len(empty) == len(pages):
        return (
            "No text found on any page. This is probably a scan without a text layer. "
            "There is no text recognition (OCR) yet, so it cannot be searched or quoted. "
            "Run OCR first (for example with Adobe Acrobat or the free tool ocrmypdf) "
            "and upload the result."
        )
    listed = ", ".join(str(n) for n in empty[:12]) + (" …" if len(empty) > 12 else "")
    return (
        f"{len(empty)} of {len(pages)} pages have no text (pages {listed}). "
        "They are probably images or scans; their content cannot be searched or quoted."
    )


def unique_citation_key(papers_dir: Path, key: str) -> str:
    """Never overwrite an existing document: append -2, -3, ... when the key is taken."""
    base = re.sub(r"[^a-zA-Z0-9_-]", "_", key or "doc").strip("_") or "doc"
    candidate, n = base, 2
    while (papers_dir / f"{candidate}.md").exists() or (papers_dir / "_pdfs" / f"{candidate}.pdf").exists():
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def _quote_found(norm_quote: str, norm_pages: Sequence[str]) -> bool:
    return bool(norm_quote) and any(norm_quote in pg for pg in norm_pages)


def attach_pdf_to_paper(
    space_dir: Path,
    paper_file: Path,
    data: bytes,
    quotes: Sequence[str] = (),
    filename: str = "document.pdf",
    replace: bool = False,
) -> Dict[str, Any]:
    """Store a PDF for an existing document without changing its text.

    The archived page text stays the reference for quote checks (existing quotes were verified
    against it). The PDF is only added for viewing. To catch the wrong file, the PDF's own text
    is compared with the document's quoted claims and title.
    """
    check_upload(filename if filename.lower().endswith(".pdf") else f"{filename}.pdf", data)
    paper_file = Path(paper_file).resolve()
    papers_dir = (Path(space_dir) / "papers").resolve()
    if paper_file.parent != papers_dir:
        raise PermissionError(
            "This document belongs to another project (this is a merged project, which never "
            "changes its sources). Open the original project to add the PDF."
        )
    raw = paper_file.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    paper_id = str(meta.get("id") or paper_file.stem)
    if str(meta.get("source_format") or "").startswith("image/"):
        raise UploadRejected("image_document", f"'{paper_id}' is an image; a PDF cannot be added to it.", 400)
    pdfs_dir = papers_dir / "_pdfs"
    target = pdfs_dir / f"{paper_id}.pdf"
    existing_rel = str(meta.get("pdf_file") or "")
    if not replace and (target.exists() or (existing_rel and (papers_dir / existing_rel).exists())):
        raise FileExistsError(f"'{paper_id}' already has a PDF.")

    pdfs_dir.mkdir(parents=True, exist_ok=True)
    tmp = pdfs_dir / f".{paper_id}.upload.pdf"
    tmp.write_bytes(data)
    try:
        pages = extract_pdf_pages(tmp)
    except Exception as exc:  # corrupt or encrypted PDF
        tmp.unlink(missing_ok=True)
        raise ValueError(f"The PDF could not be read ({exc.__class__.__name__}). Is it damaged or password-protected?") from exc

    norm_pages = [normalize_for_quote_match(p.text).lower() for p in pages]
    checked = [q for q in quotes if normalize_for_quote_match(q)]
    found = sum(1 for q in checked if _quote_found(normalize_for_quote_match(q).lower(), norm_pages))
    title = normalize_for_quote_match(str(meta.get("title") or "")).lower()
    title_found = bool(title) and any(title[:60] in pg for pg in norm_pages[:3])

    warnings: List[str] = []
    layer = text_layer_warning(pages)
    if layer:
        warnings.append(layer)
    if checked and found == 0:
        warnings.append(
            f"None of the {len(checked)} quotes of this document appear in this PDF. "
            "Check that it is the right file."
        )
    elif not checked and title and not title_found and len(pages_without_text(pages)) < len(pages):
        warnings.append("The document title was not found on the first pages of this PDF. Check that it is the right file.")

    shutil.move(str(tmp), str(target))
    pdf_sha = sha256_bytes(data)
    meta["pdf_file"] = f"_pdfs/{paper_id}.pdf"
    meta["pdf_sha256"] = pdf_sha
    meta["pdf_added_at"] = datetime.now(timezone.utc).isoformat()
    paper_file.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    _append_dms_audit(
        vault_dir=Path(space_dir),
        action="ATTACH_PDF",
        record_id=paper_id,
        tlp=str(meta.get("tlp") or ""),
        sha256=pdf_sha,
        details={"pdf_pages": len(pages), "quotes_checked": len(checked), "quotes_found": found},
    )
    return {
        "id": paper_id,
        "pdf_pages": len(pages),
        "quotes_checked": len(checked),
        "quotes_found": found,
        "title_found": title_found,
        "warnings": warnings,
    }


_HASH_LINE = re.compile(r"^(?:sha256|pdf_sha256):\s*['\"]?([0-9a-f]{64})", re.M)


def _frontmatter_head(md_file: Path) -> str:
    """Only the YAML block: document bodies can be megabytes long."""
    lines: List[str] = []
    with md_file.open(encoding="utf-8", errors="replace") as fh:
        first = fh.readline()
        if first.strip() != "---":
            return ""
        for line in fh:
            if line.strip() == "---":
                break
            lines.append(line)
    return "".join(lines)


def find_document_by_hash(papers_dir: Path, sha256: str) -> Optional[Path]:
    """The document file in this project whose source (or added PDF) has exactly these bytes.

    Uploading the same file twice, or trying again after the answer was lost on the way
    back, must not create a second copy.
    """
    if not sha256 or not Path(papers_dir).is_dir():
        return None
    for md in sorted(Path(papers_dir).glob("*.md")):
        try:
            if sha256 in _HASH_LINE.findall(_frontmatter_head(md)):
                return md
        except OSError:
            continue
    return None


def describe_existing(md_file: Path, suffix: str) -> Dict[str, Any]:
    """Result row for a file that is already in the project (nothing new was written)."""
    meta, body = parse_frontmatter(Path(md_file).read_text(encoding="utf-8", errors="replace"))
    paper_id = str(meta.get("id") or Path(md_file).stem)
    pages = len(re.findall(r"^## Page \d+", body, re.M)) or 1
    has_pdf = bool(meta.get("pdf_file")) or (Path(md_file).parent / "_pdfs" / f"{paper_id}.pdf").exists()
    return {
        "status": "ok",
        "already_present": True,
        "id": paper_id,
        "title": str(meta.get("title") or paper_id),
        "kind": ALLOWED_UPLOAD_TYPES[suffix]["label"],
        "pages": pages,
        "pages_without_text": [],
        "has_pdf": has_pdf,
        "warnings": [
            f"This exact file is already in this project as '{paper_id}'. Nothing was added twice."
        ],
    }


def describe_ingested(doc: Any, suffix: str, renamed_from: Optional[str] = None) -> Dict[str, Any]:
    """Per-file result row for the upload response."""
    pages = list(getattr(doc, "pages", []) or [])
    warnings: List[str] = []
    if suffix == ".pdf":
        w = text_layer_warning(pages)
        if w:
            warnings.append(w)
        elif not pdf_layout.available():
            warnings.append(
                "Paragraphs were not recognised, so a hypothesis can point to a page of this PDF but not to a "
                "paragraph. The program part 'pypdfium2' is missing. Install Claimthinking again as described in "
                "Settings; PDFs you add after that have paragraphs."
            )
    elif suffix in IMAGE_SUFFIXES:
        warnings.append("An image has no text to quote. Open it in the reader and draw a box on it to add a note.")
    elif not any((p.text or "").strip() for p in pages):
        warnings.append("The file contains no text.")
    if suffix == ".bib":
        warnings.append("Reference and abstract only, no full text. Add the PDF to read and quote the paper.")
    if renamed_from:
        warnings.append(f"A document with the ID '{renamed_from}' already existed, so this one was saved as '{doc.id}'. Nothing was overwritten.")
    return {
        "status": "ok",
        "id": doc.id,
        "title": doc.title,
        "kind": ALLOWED_UPLOAD_TYPES[suffix]["label"],
        "pages": len(pages),
        "pages_without_text": pages_without_text(pages),
        "has_pdf": bool(getattr(doc, "pdf_path", "")),
        "warnings": warnings,
    }
