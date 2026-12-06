"""One table of document formats: what a file is, its short tag and how its parts are counted.

Uploads, the graph, the document list and the reader all read the format from here, so the
tag on a graph node ("PDF", "DOCX", "IMG", ...) always matches what was stored (CT-051).

`unit` says what the numbered parts of a document are called. Only PDFs have real pages;
Word and LaTeX files are split at headings into sections, and an image has no text parts at
all. The UI must never show a section number as if it were a printed page number.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, Optional

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class DocFormat:
    mime: str
    tag: str     # 2-4 letters shown on the graph node and in lists
    label: str   # plain name shown to researchers
    unit: str    # "page", "section" or "image"
    kind: str    # "text", "image" or "reference"

    def as_dict(self) -> Dict[str, str]:
        return asdict(self)


FORMATS_BY_SUFFIX: Dict[str, DocFormat] = {
    ".pdf": DocFormat("application/pdf", "PDF", "PDF", "page", "text"),
    ".docx": DocFormat(DOCX_MIME, "DOCX", "Word document", "section", "text"),
    ".tex": DocFormat("application/x-latex", "TEX", "LaTeX", "section", "text"),
    ".md": DocFormat("text/markdown", "MD", "Markdown", "page", "text"),
    ".txt": DocFormat("text/plain", "TXT", "Plain text", "page", "text"),
    ".bib": DocFormat("application/x-bibtex", "BIB", "BibTeX reference", "page", "reference"),
    ".png": DocFormat("image/png", "IMG", "Image (PNG)", "image", "image"),
    ".jpg": DocFormat("image/jpeg", "IMG", "Image (JPEG)", "image", "image"),
    ".jpeg": DocFormat("image/jpeg", "IMG", "Image (JPEG)", "image", "image"),
    ".webp": DocFormat("image/webp", "IMG", "Image (WebP)", "image", "image"),
}

IMAGE_SUFFIXES = tuple(s for s, f in FORMATS_BY_SUFFIX.items() if f.kind == "image")

# File signatures checked before an image is stored: a renamed file must never be served as an
# image. SVG is deliberately not accepted: it can carry scripts.
IMAGE_SIGNATURES = {
    ".png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    ".jpg": lambda b: b.startswith(b"\xff\xd8\xff"),
    ".jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    ".webp": lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}

_BY_MIME: Dict[str, DocFormat] = {}
for _fmt in FORMATS_BY_SUFFIX.values():
    _BY_MIME.setdefault(_fmt.mime, _fmt)
# Values written by older versions of the ingest code.
_BY_MIME["markdown"] = FORMATS_BY_SUFFIX[".md"]
_BY_MIME["text/x-markdown"] = FORMATS_BY_SUFFIX[".md"]


def format_for_suffix(suffix: str) -> Optional[DocFormat]:
    return FORMATS_BY_SUFFIX.get((suffix or "").lower())


def format_for_mime(mime: str) -> DocFormat:
    """The format recorded in a document's `source_format`; Markdown when nothing is recorded.

    Documents written by hand into `papers/` carry no `source_format`: they are Markdown files.
    """
    return _BY_MIME.get((mime or "").strip().lower(), FORMATS_BY_SUFFIX[".md"])


def describe_document_format(source_format: str, has_pdf: bool) -> Dict[str, str]:
    """What the graph node and the reader show for a document.

    A document whose original PDF is stored shows as PDF even if its text came first (a BibTeX
    entry or a note with "Add the PDF"): the PDF is what the researcher can open. Word and LaTeX
    keep their tag, because their text is counted in sections, not in the PDF's pages.
    """
    fmt = format_for_mime(source_format)
    if has_pdf and fmt.unit == "page":
        fmt = FORMATS_BY_SUFFIX[".pdf"]
    return fmt.as_dict()
