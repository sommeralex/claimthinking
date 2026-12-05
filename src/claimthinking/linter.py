"""Deterministic Knowledge Linter (zero AI): provenance, SHACL rules, units, constraints, TLP privacy.

Evaluates an entire ResearchVault deterministically without LLM calls. Supports optional
pySHACL / Z3 integration when available, while providing self-contained pure-Python
verification across all rules.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List

from .graph import ResearchVault
from .models import (
    ApprovalStatus,
    HypothesisStatus,
    LinterIssue,
    TLPLevel,
    VerificationStatus,
)
from .units import CanonicalInterval, analyze_quantity_consistency, to_canonical_interval

try:
    import z3  # type: ignore
except ImportError:  # pragma: no cover
    z3 = None


def lint_vault(vault: ResearchVault) -> Dict[str, Any]:
    """Run all deterministic Knowledge Linter checks across the vault."""
    issues: List[LinterIssue] = []

    issues.extend(_check_claim_provenance(vault))
    issues.extend(_check_hypothesis_shacl_and_falsification(vault))
    issues.extend(_check_tlp_privacy_firewall(vault))
    unit_issues, interval_groups = _check_units_and_numeric_constraints(vault)
    issues.extend(unit_issues)

    error_count = sum(1 for i in issues if i.severity == "error")
    warn_count = sum(1 for i in issues if i.severity == "warning")
    info_count = sum(1 for i in issues if i.severity == "info")

    # Compute deterministic health score (100 minus weighted penalties)
    score = max(0, 100 - error_count * 18 - warn_count * 6 - info_count * 2)

    return {
        "healthy": error_count == 0,
        "score": score,
        "summary": {
            "errors": error_count,
            "warnings": warn_count,
            "info": info_count,
            "total_issues": len(issues),
            "papers": len(vault.papers),
            "claims": len(vault.claims),
            "hypotheses": len(vault.hypotheses),
            "z3_available": z3 is not None,
        },
        "issues": [
            {
                "code": i.code,
                "severity": i.severity,
                "category": i.category,
                "target_id": i.target_id,
                "message": i.message,
                "details": i.details,
            }
            for i in issues
        ],
        "quantity_intervals": interval_groups,
    }


def _check_claim_provenance(vault: ResearchVault) -> List[LinterIssue]:
    issues: List[LinterIssue] = []
    for cid, c in sorted(vault.claims.items()):
        if not c.source or c.source not in vault.papers:
            issues.append(
                LinterIssue(
                    code="SHACL-MISSING-SOURCE",
                    severity="error" if c.status == ApprovalStatus.APPROVED else "warning",
                    category="shacl",
                    target_id=cid,
                    message=f"Claim '{cid}' cites unknown paper '{c.source}'.",
                )
            )
        if c.status == ApprovalStatus.APPROVED:
            if not c.quote.strip():
                issues.append(
                    LinterIssue(
                        code="PROV-EMPTY-QUOTE",
                        severity="error",
                        category="provenance",
                        target_id=cid,
                        message=f"Approved claim '{cid}' lacks a verbatim quote.",
                    )
                )
            elif c.verification and c.verification.status != VerificationStatus.VERIFIED:
                issues.append(
                    LinterIssue(
                        code="PROV-QUOTE-MISMATCH",
                        severity="error",
                        category="provenance",
                        target_id=cid,
                        message=(
                            f"Approved claim '{cid}' failed verbatim quote verification: "
                            f"{c.verification.reason}"
                        ),
                        details={
                            "status": c.verification.status.value,
                            "similarity": c.verification.similarity,
                            "matched_page": c.verification.matched_page,
                        },
                    )
                )
        elif c.status == ApprovalStatus.CANDIDATE:
            issues.append(
                LinterIssue(
                    code="SHACL-PENDING-CANDIDATE",
                    severity="info",
                    category="shacl",
                    target_id=cid,
                    message=f"Claim '{cid}' is still a candidate awaiting human approval.",
                )
            )
    return issues


def _check_hypothesis_shacl_and_falsification(vault: ResearchVault) -> List[LinterIssue]:
    issues: List[LinterIssue] = []
    for hid, h in sorted(vault.hypotheses.items()):
        if not h.falsification_criterion.strip():
            issues.append(
                LinterIssue(
                    code="POPPER-NO-FALSIFICATION",
                    severity="error",
                    category="falsification",
                    target_id=hid,
                    message=(
                        f"Hypothesis '{hid}' violates Popper rule: missing mandatory "
                        "falsification_criterion."
                    ),
                )
            )
        if not h.counter_evidence_checked:
            issues.append(
                LinterIssue(
                    code="ECHO-UNTESTED-HYPOTHESIS",
                    severity="warning",
                    category="falsification",
                    target_id=hid,
                    message=(
                        f"Hypothesis '{hid}' has never been searched for counter-evidence "
                        "and must remain marked UNTESTED."
                    ),
                )
            )
        if not h.toulmin.warrant.strip() or not h.toulmin.rebuttal.strip():
            issues.append(
                LinterIssue(
                    code="TOULMIN-INCOMPLETE",
                    severity="info",
                    category="shacl",
                    target_id=hid,
                    message=f"Hypothesis '{hid}' is missing Toulmin warrant or rebuttal field.",
                )
            )

        # Ensure no hypothesis relies on rejected claims
        for cid in h.supporting_claims + h.contradicting_claims:
            claim = vault.claims.get(cid)
            if claim and claim.status == ApprovalStatus.REJECTED:
                issues.append(
                    LinterIssue(
                        code="SHACL-REJECTED-DEPENDENCY",
                        severity="error",
                        category="shacl",
                        target_id=hid,
                        message=(
                            f"Hypothesis '{hid}' links to rejected claim '{cid}'."
                        ),
                    )
                )

        if h.status == HypothesisStatus.SUPPORTED:
            approved_sup = [
                cid
                for cid in h.supporting_claims
                if cid in vault.claims and vault.claims[cid].status == ApprovalStatus.APPROVED
            ]
            if not approved_sup:
                issues.append(
                    LinterIssue(
                        code="SHACL-UNSUPPORTED-CLAIM",
                        severity="error",
                        category="shacl",
                        target_id=hid,
                        message=(
                            f"Hypothesis '{hid}' is marked 'supported' without any approved "
                            "supporting claims."
                        ),
                    )
                )
    return issues


def _check_tlp_privacy_firewall(vault: ResearchVault) -> List[LinterIssue]:
    """Detect TLP downgrade leaks (e.g., public TLP:CLEAR hypothesis citing TLP:RED source)."""
    issues: List[LinterIssue] = []
    rank = {
        TLPLevel.CLEAR: 0,
        TLPLevel.GREEN: 1,
        TLPLevel.AMBER: 2,
        TLPLevel.RED: 3,
    }
    for cid, c in sorted(vault.claims.items()):
        paper = vault.papers.get(c.source)
        if paper and rank[c.tlp] < rank[paper.tlp]:
            issues.append(
                LinterIssue(
                    code="TLP-CLAIM-LEAK",
                    severity="error",
                    category="privacy",
                    target_id=cid,
                    message=(
                        f"Confidentiality leak risk: claim '{cid}' ({c.tlp.value}) derives from "
                        f"stricter source '{paper.id}' ({paper.tlp.value})."
                    ),
                )
            )
    for hid, h in sorted(vault.hypotheses.items()):
        for cid in h.supporting_claims + h.contradicting_claims:
            c = vault.claims.get(cid)
            if c and rank[h.tlp] < rank[c.tlp]:
                issues.append(
                    LinterIssue(
                        code="TLP-HYPOTHESIS-LEAK",
                        severity="error",
                        category="privacy",
                        target_id=hid,
                        message=(
                            f"Confidentiality leak risk: hypothesis '{hid}' ({h.tlp.value}) links "
                            f"to stricter claim '{cid}' ({c.tlp.value})."
                        ),
                    )
                )
    return issues


def _check_units_and_numeric_constraints(
    vault: ResearchVault,
) -> tuple[List[LinterIssue], Dict[str, Any]]:
    issues: List[LinterIssue] = []
    by_quantity: Dict[str, List[CanonicalInterval]] = defaultdict(list)

    for cid, c in sorted(vault.claims.items()):
        if c.status != ApprovalStatus.APPROVED:
            continue
        if not c.quantity or c.value is None:
            continue
        iv, err = to_canonical_interval(
            claim_id=c.id,
            source=c.source,
            quantity=c.quantity,
            value=c.value,
            uncertainty=c.uncertainty,
            unit=c.unit,
            comparator=c.comparator,
        )
        if err:
            issues.append(
                LinterIssue(
                    code="UNIT-UNKNOWN",
                    severity="warning",
                    category="units",
                    target_id=cid,
                    message=err,
                )
            )
            continue
        if iv is not None:
            by_quantity[c.quantity].append(iv)

    interval_payload: Dict[str, Any] = {}
    for qty, ivs in sorted(by_quantity.items()):
        analysis = analyze_quantity_consistency(ivs)
        if not analysis["compatible"]:
            for conflict in analysis["conflicts"]:
                ctype = conflict["type"]
                issues.append(
                    LinterIssue(
                        code="UNIT-DIMENSION-MISMATCH"
                        if ctype == "dimension_mismatch"
                        else "Z3-INTERVAL-CONTRADICTION",
                        severity="error",
                        category="units" if ctype == "dimension_mismatch" else "constraints",
                        target_id=qty,
                        message=str(conflict["message"]),
                        details=conflict,
                    )
                )

        # Serialize intervals for visual interval clash plotting
        interval_payload[qty] = {
            "compatible": analysis["compatible"],
            "dimensions": analysis["dimensions"],
            "conflicts": analysis["conflicts"],
            "measurements": [
                {
                    "claim_id": iv.claim_id,
                    "source": iv.source,
                    "raw_value": iv.raw_value,
                    "raw_uncertainty": iv.raw_uncertainty,
                    "raw_unit": iv.raw_unit,
                    "dimension": iv.dimension,
                    "canonical_value": iv.canonical_value,
                    "canonical_uncertainty": iv.canonical_uncertainty,
                    "low": None if iv.low == float("-inf") else iv.low,
                    "high": None if iv.high == float("inf") else iv.high,
                    "comparator": iv.comparator,
                }
                for iv in ivs
            ],
        }

    return issues, interval_payload


def export_shacl_shapes_ttl() -> str:
    """Emit W3C SHACL Turtle shapes matching Claimthinking's graph constraints."""
    return """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix ct: <https://claimthinking.org/ontology#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

ct:ApprovedClaimShape a sh:NodeShape ;
  sh:targetClass ct:ApprovedClaim ;
  sh:property [
    sh:path ct:verbatimQuote ;
    sh:minCount 1 ;
    sh:datatype xsd:string ;
    sh:message "Every approved claim must preserve a verbatim source quote." ;
  ] ;
  sh:property [
    sh:path prov:wasDerivedFrom ;
    sh:minCount 1 ;
    sh:message "Every approved claim must link to an archived PaperDocument." ;
  ] .

ct:HypothesisShape a sh:NodeShape ;
  sh:targetClass ct:Hypothesis ;
  sh:property [
    sh:path ct:falsificationCriterion ;
    sh:minCount 1 ;
    sh:message "Popper rule: every hypothesis requires a falsification criterion." ;
  ] .
"""
