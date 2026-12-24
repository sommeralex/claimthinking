"""Document Management System (DMS) ingestion, normalization, and archival metadata.

Implements ISO 15489 records management principles, OAIS (ISO 14721) SIP -> AIP -> DIP
packaging, Dublin Core metadata export, BibTeX/CSL-JSON/RIS adapters, PDF/LaTeX text
extraction, mojibake repair, SHA-256 fixity verification, and Traffic Light Protocol (TLP)
confidentiality classification.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import pdf_layout
from .doc_formats import FORMATS_BY_SUFFIX, IMAGE_SUFFIXES
from .models import DMSMetadata, PageText, PaperDocument, ProvenanceRecord, TLPLevel
from .utils import dump_frontmatter, parse_frontmatter, repair_mojibake, sha256_bytes, sha256_text

try:
    from pypdf import PdfReader  # type: ignore
except ImportError:  # pragma: no cover
    PdfReader = None


def parse_tlp(raw: Any, default: TLPLevel = TLPLevel.RED) -> TLPLevel:
    """Normalize arbitrary TLP inputs ('RED', 'TLP:RED', etc.) to TLPLevel.

    A label that is missing or cannot be read counts as private: neither forgetting it nor a typing
    mistake may make a document public. `default` is for callers that know better, for example the
    level of the document a quote comes from.
    """
    if isinstance(raw, TLPLevel):
        return raw
    if not raw:
        return default
    norm = str(raw).strip().upper()
    if not norm.startswith("TLP:"):
        norm = f"TLP:{norm}"
    if norm == "TLP:WHITE":
        return TLPLevel.CLEAR  # its name before TLP 2.0
    for level in TLPLevel:
        if level.value == norm:
            return level
    return TLPLevel.RED


def extract_pdf_pages(pdf_path: Path) -> List[PageText]:
    """Text of every PDF page, paragraphs separated by a blank line (see `read_pdf`)."""
    return read_pdf(pdf_path)[0]


def read_pdf(pdf_path: Path) -> Tuple[List[PageText], str]:
    """Text of every PDF page, paragraphs separated by a blank line, and the tool that read it.

    Paragraphs and columns come from `pdf_layout` (pypdfium2). Without it, or when it cannot read
    the file, pypdf gives the words of the page as one paragraph.
    """
    if pdf_layout.available():
        try:
            found = pdf_layout.extract_paragraph_pages(Path(pdf_path))
            if any(found):
                pages = [PageText(page=n, text=repair_mojibake("\n\n".join(p))) for n, p in enumerate(found, start=1)]
                return pages, pdf_layout.engine_name()
        except Exception:  # damaged or encrypted: pypdf may still read it, or says what is wrong
            pass
    if PdfReader is None:
        raise RuntimeError(
            "pypdf is required to extract text from binary PDFs (pip install pypdf)."
        )
    reader = PdfReader(str(pdf_path))
    pages = []
    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        pages.append(PageText(page=idx, text=repair_mojibake(raw_text)))
    return pages, "pypdf, without paragraphs"


def extract_latex_sections(tex_path: Path) -> List[PageText]:
    """Extract formula-preserving pseudo-pages from an arXiv LaTeX source file."""
    raw = repair_mojibake(tex_path.read_text(encoding="utf-8", errors="replace"))
    # Strip comments while preserving escaped percent signs
    no_comments = re.sub(r"(?<!\\)%.*$", "", raw, flags=re.MULTILINE)
    chunks = re.split(r"(?=\\section\{)", no_comments)
    pages: List[PageText] = []
    for idx, chunk in enumerate([c.strip() for c in chunks if c.strip()], start=1):
        pages.append(PageText(page=idx, text=chunk))
    return pages or [PageText(page=1, text=no_comments)]


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# Style IDs of headings differ by Word's language ("Heading1", German "berschrift1", French
# "Titre1", Italian "Titolo1", Spanish "Ttulo1"); an outline level marks a heading in any language.
_HEADING_STYLE = re.compile(r"^(heading|berschrift|titre|titolo|ttulo|title|kop)\s*\d*$", re.I)
MAX_DOCX_XML_BYTES = 60 * 1024 * 1024


def extract_docx_sections(docx_path: Path) -> List[PageText]:
    """Split a Word (.docx) file into sections at its headings, paragraphs kept apart.

    Word files have no fixed pages (the page count depends on fonts and printer), so the
    locator is a section number, never a fake page number. Standard library only: a .docx is
    a ZIP archive with XML inside.
    """
    with zipfile.ZipFile(docx_path) as zf:
        try:
            info = zf.getinfo("word/document.xml")
        except KeyError as exc:
            raise ValueError("This is not a Word document (word/document.xml is missing).") from exc
        if info.file_size > MAX_DOCX_XML_BYTES:
            raise ValueError("The Word document's text is too large to read safely.")
        root = ET.fromstring(zf.read(info))
    body = root.find(f"{_W}body")
    if body is None:
        return []
    sections: List[List[str]] = [[]]
    for para in body.iter(f"{_W}p"):
        parts: List[str] = []
        for node in para.iter():
            if node.tag == f"{_W}t" and node.text:
                parts.append(node.text)
            elif node.tag == f"{_W}tab":
                parts.append("\t")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        text = repair_mojibake("".join(parts)).strip()
        if not text:
            continue
        ppr = para.find(f"{_W}pPr")
        style = ppr.find(f"{_W}pStyle") if ppr is not None else None
        style_id = style.get(f"{_W}val", "") if style is not None else ""
        is_heading = bool(_HEADING_STYLE.match(style_id)) or (
            ppr is not None and ppr.find(f"{_W}outlineLvl") is not None
        )
        if is_heading and any(sections[-1]):
            sections.append([])
        sections[-1].append(text)
    return [PageText(page=i, text="\n\n".join(chunk)) for i, chunk in enumerate((c for c in sections if c), start=1)]


def parse_bibtex_entries(bibtex_text: str) -> List[Dict[str, Any]]:
    """Lightweight deterministic BibTeX entry parser (stdlib-only)."""
    entries: List[Dict[str, Any]] = []
    pattern = re.compile(r"@(\w+)\s*\{\s*([^,]+)\s*,(.*?)\n\}", re.DOTALL)
    for match in pattern.finditer(repair_mojibake(bibtex_text)):
        entry_type = match.group(1).lower()
        citekey = match.group(2).strip()
        body = match.group(3)
        fields: Dict[str, Any] = {"type": entry_type, "id": citekey}
        for fmatch in re.finditer(
            r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))",
            body,
            re.DOTALL,
        ):
            fname = fmatch.group(1).lower()
            fval = fmatch.group(2) or fmatch.group(3) or fmatch.group(4) or ""
            fields[fname] = re.sub(r"\s+", " ", fval).strip()
        if "author" in fields and isinstance(fields["author"], str):
            fields["authors"] = [a.strip() for a in fields["author"].split(" and ") if a.strip()]
        if "year" in fields:
            try:
                fields["year"] = int(fields["year"])
            except ValueError:
                pass
        entries.append(fields)
    return entries


def export_csl_json(papers: List[PaperDocument]) -> List[Dict[str, Any]]:
    """Export vault papers as standard CSL-JSON (Citation Style Language)."""
    csl_items: List[Dict[str, Any]] = []
    for p in papers:
        authors = []
        for a in p.authors:
            parts = a.split(",") if "," in a else a.rsplit(" ", 1)
            if "," in a and len(parts) == 2:
                authors.append({"family": parts[0].strip(), "given": parts[1].strip()})
            elif len(parts) == 2:
                authors.append({"given": parts[0].strip(), "family": parts[1].strip()})
            else:
                authors.append({"literal": a.strip()})
        csl_items.append(
            {
                "id": p.id,
                "type": "article-journal" if p.source_type == "journal" else "manuscript",
                "title": p.title,
                "author": authors,
                "issued": {"date-parts": [[p.year]]},
                "container-title": p.venue,
                "DOI": p.doi or None,
                "note": f"TLP:{p.tlp.value}; sha256:{p.sha256}",
            }
        )
    return csl_items


def export_bibtex(papers: List[PaperDocument]) -> str:
    """Export vault papers as BibTeX."""
    blocks: List[str] = []
    for p in papers:
        author_str = " and ".join(p.authors) if p.authors else "Unknown"
        lines = [
            f"@article{{{p.id},",
            f"  title = {{{p.title}}},",
            f"  author = {{{author_str}}},",
            f"  year = {{{p.year}}},",
        ]
        if p.venue:
            lines.append(f"  journal = {{{p.venue}}},")
        if p.doi:
            lines.append(f"  doi = {{{p.doi}}},")
        if p.arxiv_id:
            lines.append(f"  eprint = {{{p.arxiv_id}}},")
        lines.append(f"  note = {{{p.tlp.value}}}")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def export_ris(papers: List[PaperDocument]) -> str:
    """Export vault papers in standard RIS format for Zotero/EndNote/Mendeley."""
    records: List[str] = []
    for p in papers:
        lines = ["TY  - JOUR", f"ID  - {p.id}", f"TI  - {p.title}"]
        for author in p.authors:
            lines.append(f"AU  - {author}")
        lines.append(f"PY  - {p.year}")
        if p.venue:
            lines.append(f"JO  - {p.venue}")
        if p.doi:
            lines.append(f"DO  - {p.doi}")
        if p.abstract:
            lines.append(f"AB  - {p.abstract}")
        lines.append(f"N1  - {p.tlp.value}; sha256:{p.sha256}")
        lines.append("ER  - ")
        records.append("\n".join(lines))
    return "\n\n".join(records)


def read_zotero_readonly(zotero_sqlite_path: Path, limit: int = 100) -> List[Dict[str, Any]]:
    """Read items from Zotero via a temporary read-only file copy to avoid locking Zotero."""
    if not zotero_sqlite_path.exists():
        raise FileNotFoundError(f"Zotero database not found: {zotero_sqlite_path}")

    with tempfile.TemporaryDirectory(prefix="ct_zotero_") as tmpdir:
        copy_path = Path(tmpdir) / "zotero_copy.sqlite"
        shutil.copy2(zotero_sqlite_path, copy_path)
        conn = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            query = """
                SELECT i.itemID, i.key, it.typeName,
                       MAX(CASE WHEN f.fieldName = 'title' THEN iv.value END) AS title,
                       MAX(CASE WHEN f.fieldName = 'date' THEN iv.value END) AS date,
                       MAX(CASE WHEN f.fieldName = 'DOI' THEN iv.value END) AS doi,
                       MAX(CASE WHEN f.fieldName = 'publicationTitle' THEN iv.value END) AS venue
                FROM items i
                JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
                LEFT JOIN itemData id ON i.itemID = id.itemID
                LEFT JOIN fields f ON id.fieldID = f.fieldID
                LEFT JOIN itemDataValues iv ON id.valueID = iv.valueID
                WHERE it.typeName NOT IN ('attachment', 'note', 'annotation')
                GROUP BY i.itemID, i.key, it.typeName
                LIMIT ?
            """
            rows = [dict(r) for r in conn.execute(query, (limit,)).fetchall()]
            return rows
        finally:
            conn.close()


def ingest_document_to_vault(
    vault_dir: Path,
    citation_key: str,
    title: str,
    authors: List[str],
    year: int,
    source_path: Optional[Path] = None,
    pages: Optional[List[PageText]] = None,
    venue: str = "",
    doi: str = "",
    arxiv_id: str = "",
    tlp: TLPLevel = TLPLevel.CLEAR,
    abstract: str = "",
    tags: Optional[List[str]] = None,
    source_format: str = "",
) -> PaperDocument:
    """Ingest a SIP (PDF, Word, LaTeX, image or text pages) into an OAIS-style AIP Markdown file.

    `source_format` names the format when only pages are given (e.g. a BibTeX entry); with a
    `source_path` the file's suffix decides.
    """
    extracted_pages: List[PageText] = list(pages or [])
    raw_sha = ""
    source_format = source_format or "text/markdown"

    original_rel = ""
    text_by = ""
    if source_path is not None:
        source_path = Path(source_path)
        raw_sha = sha256_bytes(source_path.read_bytes())
        suffix = source_path.suffix.lower()
        fmt = FORMATS_BY_SUFFIX.get(suffix)
        source_format = fmt.mime if fmt else "text/plain"
        if suffix == ".pdf":
            extracted_pages, text_by = read_pdf(source_path)
            pdfs_dir = vault_dir / "papers" / "_pdfs"
            pdfs_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, pdfs_dir / f"{citation_key}.pdf")
        elif suffix == ".tex":
            extracted_pages = extract_latex_sections(source_path)
        elif suffix == ".docx" or suffix in IMAGE_SUFFIXES:
            # Images have no text to quote; they are read through notes on regions (CT-052).
            extracted_pages = extract_docx_sections(source_path) if suffix == ".docx" else []
            files_dir = vault_dir / "papers" / "_files"
            files_dir.mkdir(parents=True, exist_ok=True)
            original_rel = f"_files/{citation_key}{'.jpg' if suffix == '.jpeg' else suffix}"
            shutil.copy2(source_path, vault_dir / "papers" / original_rel)
        else:
            txt = repair_mojibake(source_path.read_text(encoding="utf-8", errors="replace"))
            extracted_pages = [PageText(page=1, text=txt)]

    combined_text = "\n\n".join(p.text for p in extracted_pages)
    if not raw_sha:
        raw_sha = sha256_text(combined_text or title)

    now_iso = datetime.now(timezone.utc).isoformat()
    meta: Dict[str, Any] = {
        "id": citation_key,
        "type": "paper",
        "title": repair_mojibake(title),
        "authors": [repair_mojibake(a) for a in authors],
        "year": year,
        "venue": repair_mojibake(venue),
        "doi": doi,
        "arxiv_id": arxiv_id,
        "tlp": tlp.value,
        "source_format": source_format,
        "sha256": raw_sha,
        "ingested_at": now_iso,
        "oais_stage": "AIP",
        "tags": tags or [],
        "abstract": repair_mojibake(abstract),
    }
    if source_format == "application/pdf":
        meta["pdf_file"] = f"_pdfs/{citation_key}.pdf"
    if original_rel:
        meta["original_file"] = original_rel

    body_parts = [f"# {meta['title']}\n"]
    if abstract:
        body_parts.append(f"## Abstract\n\n{meta['abstract']}\n")
    for p in extracted_pages:
        body_parts.append(f"## Page {p.page}\n\n{p.text.strip()}\n")

    md_content = dump_frontmatter(meta, "\n".join(body_parts))
    papers_dir = vault_dir / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)
    out_file = papers_dir / f"{citation_key}.md"
    out_file.write_text(md_content, encoding="utf-8")

    # Append ISO 15489 provenance audit log entry
    _append_dms_audit(
        vault_dir=vault_dir,
        action="INGEST_AIP",
        record_id=citation_key,
        tlp=tlp.value,
        sha256=raw_sha,
        details={
            "source_format": source_format,
            "pages": len(extracted_pages),
            **({"text_by": text_by} if text_by else {}),
        },
    )

    return load_paper_markdown(out_file)


def load_paper_markdown(path: Path) -> PaperDocument:
    """Parse a vault `papers/*.md` file including page-indexed canonical sections."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    cid = str(meta.get("id") or path.stem)
    pages = _parse_pages_from_body(body)
    sha = str(meta.get("sha256") or sha256_text(body))
    pdf_path_str = ""
    raw_pdf_rel = str(meta.get("pdf_file") or f"_pdfs/{cid}.pdf")
    cand_pdf = (path.parent / raw_pdf_rel).resolve()
    if path.parent.resolve() in cand_pdf.parents and cand_pdf.exists() and cand_pdf.is_file():
        pdf_path_str = str(cand_pdf)
    original_path_str = ""
    raw_orig_rel = str(meta.get("original_file") or "")
    if raw_orig_rel:
        cand_orig = (path.parent / raw_orig_rel).resolve()
        if path.parent.resolve() in cand_orig.parents and cand_orig.is_file():
            original_path_str = str(cand_orig)
    return PaperDocument(
        id=cid,
        title=str(meta.get("title") or cid),
        authors=[str(a) for a in (meta.get("authors") or [])],
        year=int(meta.get("year") or 0),
        venue=str(meta.get("venue") or ""),
        doi=str(meta.get("doi") or ""),
        arxiv_id=str(meta.get("arxiv_id") or ""),
        tlp=parse_tlp(meta.get("tlp")),
        abstract=str(meta.get("abstract") or ""),
        sha256=sha,
        source_type=str(meta.get("source_type") or "journal"),
        tags=[str(t) for t in (meta.get("tags") or [])],
        pages=pages,
        raw_markdown=raw,
        file_path=str(path),
        pdf_path=pdf_path_str,
        source_format=str(meta.get("source_format") or ""),
        original_path=original_path_str,
        provenance=ProvenanceRecord(
            was_derived_from=str(meta.get("doi") or meta.get("arxiv_id") or path.name),
            source_sha256=sha,
            ingested_at=meta.get("ingested_at"),
        ),
    )


def _parse_pages_from_body(body: str) -> List[PageText]:
    """Split `## Page N` sections back into canonical PageText objects."""
    pattern = re.compile(r"^##\s+Page\s+(\d+)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(body))
    if not matches:
        clean = body.strip()
        return [PageText(page=1, text=clean)] if clean else []

    pages: List[PageText] = []
    for idx, m in enumerate(matches):
        page_num = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        chunk = body[start:end].strip()
        pages.append(PageText(page=page_num, text=chunk))
    return pages


def _append_dms_audit(
    vault_dir: Path,
    action: str,
    record_id: str,
    tlp: str,
    sha256: str,
    details: Dict[str, Any],
) -> None:
    audit_dir = vault_dir / ".claimthinking"
    audit_dir.mkdir(parents=True, exist_ok=True)
    log_path = audit_dir / "dms_audit.jsonl"
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "record_id": record_id,
        "tlp": tlp,
        "sha256": sha256,
        "details": details,
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_dms_manifest(papers: List[PaperDocument]) -> List[Dict[str, Any]]:
    """Build an ISO 15489 / Dublin Core DMS inventory manifest across all papers."""
    manifest: List[Dict[str, Any]] = []
    for p in papers:
        dms = DMSMetadata(
            record_id=p.id,
            title=p.title,
            creators=p.authors,
            year=p.year,
            date=str(p.year),
            identifier=p.doi or p.arxiv_id or p.id,
            source_format="text/markdown",
            rights=p.tlp.value,
            tlp=p.tlp,
            oais_stage="AIP",
            sha256=p.sha256,
            file_path=p.file_path,
        )
        manifest.append(
            {
                "record_id": dms.record_id,
                "title": dms.title,
                "creators": dms.creators,
                "year": dms.year,
                "identifier": dms.identifier,
                "tlp": dms.tlp.value,
                "oais_stage": dms.oais_stage,
                "sha256": dms.sha256,
                "pages": len(p.pages),
                "dublin_core": p.to_dublin_core(),
            }
        )
    return manifest
