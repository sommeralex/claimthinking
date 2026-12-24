"""Core domain models for Claimthinking.

All knowledge artifacts use human-readable plain-text files as the single source
of truth, compliant with DMS standards (ISO 15489, OAIS, Dublin Core, W3C PROV-O)
and Traffic Light Protocol (TLP) confidentiality classifications.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class TLPLevel(str, Enum):
    """FIRST Traffic Light Protocol confidentiality classification."""

    RED = "TLP:RED"       # Strictly private / unpublished; localhost & local models only
    AMBER = "TLP:AMBER"   # Research group / trusted lab scope
    GREEN = "TLP:GREEN"   # Collaborator / preprint-ready scope
    CLEAR = "TLP:CLEAR"   # Public / published open literature

    @property
    def allows_cloud_llm(self) -> bool:
        """Only TLP:CLEAR may leave this computer without a recorded decision (`places.decide`)."""
        return self == TLPLevel.CLEAR

    @property
    def allows_external_api(self) -> bool:
        """The same rule as for AI: only public items go to an optional external service."""
        return self == TLPLevel.CLEAR


class ApprovalStatus(str, Enum):
    """Lifecycle status of extracted claims and candidate rules."""

    CANDIDATE = "candidate"
    APPROVED = "approved"
    REJECTED = "rejected"


class HypothesisStatus(str, Enum):
    """Epistemic status of a hypothesis."""

    OPEN = "open"
    SUPPORTED = "supported"
    CONTESTED = "contested"
    REFUTED = "refuted"
    UNTESTED = "untested"


class EdgeType(str, Enum):
    """Fixed semantic edge types in the epistemic knowledge graph."""

    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    REQUIRES = "requires"
    MEASURES = "measures"
    CITES = "cites"
    GENERALIZES = "generalizes"
    REBUTS = "rebuts"
    QUALIFIES = "qualifies"


class VerificationStatus(str, Enum):
    """Deterministic verification outcome for a verbatim quote."""

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    MISMATCH = "mismatch"
    MISSING_SOURCE = "missing_source"


@dataclass
class ToulminStructure:
    """Structured Toulmin argumentation model for a hypothesis."""

    claim: str = ""
    grounds: List[str] = field(default_factory=list)
    warrant: str = ""
    backing: str = ""
    qualifier: str = ""
    rebuttal: str = ""


@dataclass
class ProvenanceRecord:
    """W3C PROV-O inspired audit metadata."""

    was_derived_from: str = ""
    source_sha256: str = ""
    locator: str = ""
    was_generated_by: str = "human"
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    ingested_at: Optional[str] = None


@dataclass
class DMSMetadata:
    """Dublin Core + OAIS archival metadata for an ingested document."""

    record_id: str
    title: str
    creators: List[str] = field(default_factory=list)
    year: Optional[int] = None
    date: str = ""
    identifier: str = ""          # DOI, arXiv ID, or URI
    source_format: str = "markdown"
    language: str = "en"
    rights: str = "unknown"
    tlp: TLPLevel = TLPLevel.CLEAR
    oais_stage: str = "AIP"       # SIP -> AIP -> DIP
    sha256: str = ""
    file_path: str = ""
    bibtex: str = ""


@dataclass
class PageText:
    """Canonical page-indexed text extracted from a source document."""

    page: int
    text: str


@dataclass
class PaperDocument:
    """Normalized scholarly document stored in the vault."""

    id: str                       # Citation key, e.g., vega2023
    title: str
    authors: List[str]
    year: int
    venue: str = ""
    doi: str = ""
    arxiv_id: str = ""
    tlp: TLPLevel = TLPLevel.CLEAR
    abstract: str = ""
    sha256: str = ""
    source_type: str = "journal"
    tags: List[str] = field(default_factory=list)
    pages: List[PageText] = field(default_factory=list)
    raw_markdown: str = ""
    file_path: str = ""
    pdf_path: str = ""
    # MIME type of the file the text came from (see doc_formats.py) and, for images and Word
    # files, the stored original next to the Markdown record.
    source_format: str = ""
    original_path: str = ""
    origin_project: str = ""
    provenance: ProvenanceRecord = field(default_factory=ProvenanceRecord)

    def to_dublin_core(self) -> Dict[str, Any]:
        """Export Dublin Core metadata dictionary."""
        return {
            "dc:identifier": self.doi or self.arxiv_id or self.id,
            "dc:title": self.title,
            "dc:creator": self.authors,
            "dc:date": str(self.year),
            "dc:source": self.venue,
            "dc:type": self.source_type,
            "dcterms:accessRights": self.tlp.value,
            "dcterms:hasFormat": "text/markdown",
            "oais:packageType": "AIP",
            "oais:fixitySha256": self.sha256,
        }


@dataclass
class QuoteVerificationResult:
    """Result of deterministic verbatim verification against source text."""

    status: VerificationStatus
    citation_key: str
    page: Optional[int]
    quote: str
    matched_page: Optional[int] = None
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    similarity: float = 0.0
    context_excerpt: str = ""
    reason: str = ""


@dataclass
class Claim:
    """Single factual statement extracted from a source with verbatim proof."""

    id: str
    title: str
    source: str                   # Citation key matching PaperDocument.id
    page: Optional[int]
    quote: str
    statement: str
    kind: str = "empirical"       # empirical | law | assumption | method | observation
    status: ApprovalStatus = ApprovalStatus.CANDIDATE
    tlp: TLPLevel = TLPLevel.CLEAR
    supports: List[str] = field(default_factory=list)
    contradicts: List[str] = field(default_factory=list)
    requires: List[str] = field(default_factory=list)
    measures: List[str] = field(default_factory=list)
    quantity: str = ""            # Optional measured quantity name (e.g., transit_depth)
    value: Optional[float] = None
    uncertainty: Optional[float] = None
    unit: str = ""
    comparator: str = "approx"    # approx | eq | lt | le | gt | ge
    verification: Optional[QuoteVerificationResult] = None
    provenance: ProvenanceRecord = field(default_factory=ProvenanceRecord)
    file_path: str = ""
    origin_project: str = ""


@dataclass
class Hypothesis:
    """Testable scientific hypothesis with Popper falsification and Toulmin fields."""

    id: str
    title: str
    statement: str
    status: HypothesisStatus = HypothesisStatus.OPEN
    tlp: TLPLevel = TLPLevel.CLEAR
    falsification_criterion: str = ""
    counter_evidence_checked: bool = False
    counter_evidence_checked_at: Optional[str] = None
    toulmin: ToulminStructure = field(default_factory=ToulminStructure)
    supporting_claims: List[str] = field(default_factory=list)
    contradicting_claims: List[str] = field(default_factory=list)
    neutral_claims: List[str] = field(default_factory=list)
    depends_on: List[str] = field(default_factory=list)
    conflicts_with: List[str] = field(default_factory=list)
    competing_group: str = ""
    tags: List[str] = field(default_factory=list)
    file_path: str = ""
    raw_body: str = ""
    origin_project: str = ""
    readonly_ref: bool = False
    # Provenance (who, when, on what basis, which earlier versions exist).
    author: str = ""
    last_edited_by: str = ""
    created_at: str = ""
    updated_at: str = ""
    version: int = 1
    change_note: str = ""
    author_context: str = ""
    source_refs: List[str] = field(default_factory=list)   # "[[PAPER]] p.4 ¶3 — note" locators
    derived_from: List[str] = field(default_factory=list)  # hypothesis IDs this one was cloned/derived from
    history_dir: str = ""                                    # where earlier versions are kept


@dataclass
class GraphNode:
    """Unified node representation in the epistemic knowledge graph."""

    id: str
    label: str
    node_type: str                # paper | claim | hypothesis | concept | maxim
    status: str = ""
    tlp: str = TLPLevel.CLEAR.value
    year: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    """Typed directed edge in the epistemic knowledge graph."""

    source: str
    target: str
    edge_type: EdgeType
    status: str = "approved"
    evidence_id: Optional[str] = None


@dataclass
class LinterIssue:
    """Single deterministic finding emitted by the Knowledge Linter."""

    code: str
    severity: str                 # error | warning | info
    category: str                 # provenance | shacl | units | constraints | privacy | falsification
    target_id: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
