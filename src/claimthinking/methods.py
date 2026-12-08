"""Method map engine (CT-B85): which research methods fire for a project, and why.

The methods themselves are data (`method_catalog/methods/*.json`). This module holds the
triggers: fixed rules on facts in the vault. A trigger never uses a score and never depends on
the order of a list, so different projects bring up different methods (the failure Peacethinking's
review found as A9 is exactly a selection by fixed score and list order).

Every firing carries the concrete facts that made it fire ("H-001 and H-002 both answer the same
question"), what the method found, and the items it concerns, so the UI can explain itself.
No AI, no network: the result follows from the plain-text vault alone.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from .graph import ResearchVault, load_vault
from .linter import lint_vault
from .models import ApprovalStatus, HypothesisStatus, VerificationStatus
from .number_checks import check_reported_p, whole_number_mean_is_possible

CATALOG_DIR = Path(__file__).resolve().parent / "method_catalog" / "methods"
TASKS_FILE = CATALOG_DIR.parent / "tasks.json"
DEMO_VAULTS_DIR = Path(__file__).resolve().parents[2] / "examples"

KINDS = ("runs_by_itself", "guided", "overview")
STATUSES = ("built", "planned")
STEPS = ("collect", "hypotheses", "evidence", "check", "challenge")
NEXT_STEP_ACTIONS = (
    "edit_hypothesis",
    "open_hypothesis",
    "open_claim",
    "open_ach",
    "open_consequence",
    "combine",
    "show_findings",
    "new_rival_hypothesis",
)
TASK_FIELDS = ("id", "name", "short", "purpose")
REQUIRED_FIELDS = (
    "id", "name", "short", "kind", "status", "step", "task", "purpose", "when_to_use", "source",
    "feeds_into", "trigger", "fires_when", "next_step", "feature",
)

Firing = Dict[str, Any]


# --------------------------------------------------------------------------- facts


class _Facts:
    """Facts about one vault that several triggers need, computed once."""

    def __init__(self, vault: ResearchVault) -> None:
        self.vault = vault
        self.lint = lint_vault(vault)
        self.issues_by_code: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for issue in self.lint["issues"]:
            self.issues_by_code[issue["code"]].append(issue)
        # Which claims speak for / against which hypothesis, from both sides of the link.
        self.supports: Dict[str, Set[str]] = defaultdict(set)      # claim -> hypotheses
        self.contradicts: Dict[str, Set[str]] = defaultdict(set)   # claim -> hypotheses
        self.neutral: Dict[str, Set[str]] = defaultdict(set)       # claim -> hypotheses judged "says nothing"
        for cid, c in vault.claims.items():
            self.supports[cid].update(c.supports)
            self.contradicts[cid].update(c.contradicts)
        for hid, h in vault.hypotheses.items():
            for cid in h.supporting_claims:
                self.supports[cid].add(hid)
            for cid in h.contradicting_claims:
                self.contradicts[cid].add(hid)
            for cid in h.neutral_claims:
                self.neutral[cid].add(hid)
        self.groups: Dict[str, List[str]] = defaultdict(list)
        for hid, h in sorted(vault.hypotheses.items()):
            if h.competing_group.strip():
                self.groups[h.competing_group.strip()].append(hid)

    def claim_usable(self, cid: str) -> bool:
        c = self.vault.claims.get(cid)
        return c is not None and c.status != ApprovalStatus.REJECTED

    def claim_checked(self, cid: str) -> bool:
        c = self.vault.claims.get(cid)
        return (
            c is not None
            and c.status == ApprovalStatus.APPROVED
            and c.verification is not None
            and c.verification.status == VerificationStatus.VERIFIED
        )

    def competing(self) -> List[Tuple[str, List[str]]]:
        return [(g, hids) for g, hids in sorted(self.groups.items()) if len(hids) >= 2]


def _and(items: Sequence[str]) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _firing(targets: Sequence[str], why: str, found: str) -> Firing:
    return {"targets": list(targets), "why": why, "found": found}


def _hyp_issues(f: _Facts, code: str) -> List[str]:
    return sorted({i["target_id"] for i in f.issues_by_code.get(code, []) if i["target_id"] in f.vault.hypotheses})


# --------------------------------------------------------------------------- triggers


def _t_hypothesis_without_falsification(f: _Facts) -> List[Firing]:
    return [
        _firing([hid], f"{hid} does not say what would prove it wrong.", "No falsification condition recorded.")
        for hid in _hyp_issues(f, "POPPER-NO-FALSIFICATION")
    ]


def _t_hypothesis_never_challenged(f: _Facts) -> List[Firing]:
    return [
        _firing(
            [hid],
            f"Nobody has recorded a search for counter-evidence on {hid}.",
            f"{hid} stays marked untested until someone searches for what speaks against it.",
        )
        for hid in _hyp_issues(f, "ECHO-UNTESTED-HYPOTHESIS")
    ]


def _t_toulmin_incomplete(f: _Facts) -> List[Firing]:
    out = []
    for hid in _hyp_issues(f, "TOULMIN-INCOMPLETE"):
        t = f.vault.hypotheses[hid].toulmin
        missing = [name for name, val in (("warrant", t.warrant), ("rebuttal", t.rebuttal)) if not val.strip()]
        out.append(_firing([hid], f"{hid} has no {_and(missing)}.", f"Missing: {_and(missing)}."))
    return out


def _t_quote_not_verified(f: _Facts) -> List[Firing]:
    out = []
    for issue in f.issues_by_code.get("PROV-QUOTE-MISMATCH", []):
        c = f.vault.claims[issue["target_id"]]
        sim = (issue.get("details") or {}).get("similarity")
        closest = f" The closest text on the page matches {round(float(sim) * 100)} %." if sim else ""
        out.append(_firing([c.id], f"The quote of {c.id} was not found word for word on page {c.page or 1} of {c.source}.",
                           f"It does not count as evidence until the quote or the page is corrected.{closest}"))
    for issue in f.issues_by_code.get("PROV-EMPTY-QUOTE", []):
        cid = issue["target_id"]
        out.append(_firing([cid], f"{cid} is accepted but has no quote.", "It does not count as evidence without a quote."))
    for issue in f.issues_by_code.get("SHACL-MISSING-SOURCE", []):
        c = f.vault.claims[issue["target_id"]]
        out.append(_firing([c.id], f"{c.id} cites the document “{c.source}”, which is not in this project.",
                           "Its quote cannot be checked against a page."))
    return sorted(out, key=lambda x: x["targets"][0])


def _t_weak_evidence_link(f: _Facts) -> List[Firing]:
    out = []
    for hid in _hyp_issues(f, "SHACL-UNSUPPORTED-CLAIM"):
        out.append(_firing([hid], f"{hid} is marked supported, but no accepted quote speaks for it.",
                           "The status does not follow from the evidence."))
    for issue in f.issues_by_code.get("SHACL-REJECTED-DEPENDENCY", []):
        hid = issue["target_id"]
        cids = sorted(
            cid for cid in f.vault.hypotheses[hid].supporting_claims + f.vault.hypotheses[hid].contradicting_claims
            if cid in f.vault.claims and f.vault.claims[cid].status == ApprovalStatus.REJECTED
        )
        out.append(_firing([hid, *cids], f"{hid} is linked to {_and(cids)}, which a researcher rejected.",
                           "Remove the link or review the quote again."))
    # One firing per hypothesis and finding; the linter may report the same link twice.
    seen, unique = set(), []
    for item in out:
        key = (tuple(item["targets"]), item["why"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return sorted(unique, key=lambda x: x["targets"][0])


def _t_same_quantity_twice(f: _Facts) -> List[Firing]:
    # The facts are the quotes themselves (accepted, with a number for a named quantity), not the
    # linter's output: a number in a unit the check does not know still makes the check fire.
    by_qty: Dict[str, List[str]] = defaultdict(list)
    for cid, c in sorted(f.vault.claims.items()):
        if c.status == ApprovalStatus.APPROVED and c.quantity.strip() and c.value is not None:
            by_qty[c.quantity.strip()].append(cid)
    unknown_unit = {i["target_id"] for i in f.issues_by_code.get("UNIT-UNKNOWN", [])}
    intervals = f.lint.get("quantity_intervals") or {}
    out = []
    for qty, cids in sorted(by_qty.items()):
        if len(cids) < 2:
            continue
        odd = [cid for cid in cids if cid in unknown_unit]
        data = intervals.get(qty)
        if odd:
            found = f"The check does not know the unit of {_and(odd)}, so it cannot compare {'it' if len(odd) == 1 else 'them'}."
        elif data and not data["compatible"]:
            found = "The numbers contradict each other: at least one measurement is wrong or measures something different."
        else:
            found = "The numbers agree once converted to one unit."
        out.append(_firing(cids, f"{_and(cids)} {'both' if len(cids) == 2 else 'all'} give a number for “{qty.replace('_', ' ')}”.", found))
    return out


def _t_competing_hypotheses(f: _Facts) -> List[Firing]:
    out = []
    for group, hids in f.competing():
        ranking = f.vault.get_ach_matrix(group)["ranking"]
        best, worst = ranking[0], ranking[-1]
        found = (
            f"Fewest contradictions: {best['hypothesis_id']} ({best['contradictions']} checked quotes against it). "
            f"Most: {worst['hypothesis_id']} ({worst['contradictions']} against)."
            if best["contradictions"] != worst["contradictions"]
            else f"No checked quote tells them apart yet: each has {best['contradictions']} against it."
        )
        out.append(_firing(hids, f"{_and(hids)} {'both' if len(hids) == 2 else 'all'} answer the same question (competing group “{group}”).", found))
    return out


def _t_hypothesis_dependencies(f: _Facts) -> List[Firing]:
    out = []
    for hid, h in sorted(f.vault.hypotheses.items()):
        deps = sorted(set(h.depends_on))
        conf = sorted(set(h.conflicts_with))
        if not deps and not conf:
            continue
        parts = []
        if deps:
            parts.append(f"depends on {_and(deps)}")
        if conf:
            parts.append(f"conflicts with {_and(conf)}")
        found = f"If {_and(deps)} turned out wrong, {hid} would fall with it." if deps else f"{hid} and {_and(conf)} cannot both be right."
        out.append(_firing([hid, *deps, *conf], f"{hid} {' and '.join(parts)}.", found))
    return out


def _t_evidence_not_rated_against_all(f: _Facts) -> List[Firing]:
    out = []
    for group, hids in f.competing():
        members = set(hids)
        for cid in sorted(f.vault.claims):
            if not f.claim_usable(cid):
                continue
            rated = (f.supports[cid] | f.contradicts[cid] | f.neutral[cid]) & members
            linked = (f.supports[cid] | f.contradicts[cid]) & members
            unrated = sorted(members - rated)
            if not linked or not unrated:
                continue
            verbs = []
            if f.supports[cid] & members:
                verbs.append(f"speaks for {_and(sorted(f.supports[cid] & members))}")
            if f.contradicts[cid] & members:
                verbs.append(f"against {_and(sorted(f.contradicts[cid] & members))}")
            out.append(_firing(
                [cid, *unrated],
                f"{cid} {' and '.join(verbs)}, but has not been judged against {_and(unrated)}.",
                "Decide for each: speaks for it, against it, or says nothing about it.",
            ))
    return out


def _t_shared_evidence(f: _Facts) -> List[Firing]:
    out = []
    for group, hids in f.competing():
        standing = [h for h in hids if f.vault.hypotheses[h].status != HypothesisStatus.REFUTED]
        for a, b in combinations(standing, 2):
            shared = sorted(
                cid for cid in f.vault.claims
                if f.claim_usable(cid) and f.vault.claims[cid].status == ApprovalStatus.APPROVED
                and {a, b} <= f.supports[cid]
            )
            if shared:
                out.append(_firing(
                    [a, b, *shared],
                    f"{_and(shared)} {'supports' if len(shared) == 1 else 'support'} both {a} and {b}, and neither is refuted.",
                    "Either one explanation covers both, or these quotes cannot tell them apart.",
                ))
    return out


def _t_leading_hypothesis(f: _Facts) -> List[Firing]:
    return [
        _firing([hid], f"{hid} is marked supported.", "Before you build on it: what would most likely make it wrong?")
        for hid, h in sorted(f.vault.hypotheses.items())
        if h.status == HypothesisStatus.SUPPORTED
    ]


def _t_only_qualitative_evidence(f: _Facts) -> List[Firing]:
    out = []
    for hid in sorted(f.vault.hypotheses):
        linked = sorted(
            cid for cid in f.vault.claims
            if f.claim_usable(cid) and (hid in f.supports[cid] or hid in f.contradicts[cid])
        )
        if linked and all(f.vault.claims[cid].value is None for cid in linked):
            out.append(_firing(
                [hid, *linked],
                f"{'The only quote' if len(linked) == 1 else f'All {len(linked)} quotes'} linked to {hid} "
                f"({_and(linked)}) {'is' if len(linked) == 1 else 'are'} descriptive, with no number.",
                "Numbers cannot test it; tests on what the hypothesis must show can.",
            ))
    return out


def _t_diagnostic_evidence(f: _Facts) -> List[Firing]:
    out = []
    for group, hids in f.competing():
        members = set(hids)
        for cid in sorted(f.vault.claims):
            if not f.claim_checked(cid):
                continue
            pro = sorted(f.supports[cid] & members)
            con = sorted(f.contradicts[cid] & members)
            if pro and con:
                out.append(_firing(
                    [cid, *pro, *con],
                    f"{cid} speaks for {_and(pro)} and against {_and(con)}.",
                    "This quote tells the hypotheses apart, so it should move your belief most.",
                ))
    return out


def _standing_hyps(f: _Facts) -> List[str]:
    return [hid for hid, h in sorted(f.vault.hypotheses.items()) if h.status != HypothesisStatus.REFUTED]


def _t_single_hypothesis_question(f: _Facts) -> List[Firing]:
    out = []
    for hid in _standing_hyps(f):
        group = f.vault.hypotheses[hid].competing_group.strip()
        if group and len(f.groups.get(group, [])) >= 2:
            continue
        why = (f"{hid} is the only hypothesis for the question “{group}”." if group
               else f"{hid} does not belong to a competing group, so no other hypothesis answers its question.")
        out.append(_firing([hid], why, "With one explanation in view, every fitting quote looks like support. Write at least one rival."))
    return out


def _supporting_quotes(f: _Facts, hid: str) -> List[str]:
    return sorted(
        cid for cid in f.vault.claims
        if f.vault.claims[cid].status == ApprovalStatus.APPROVED and hid in f.supports[cid]
    )


def _t_single_source_support(f: _Facts) -> List[Firing]:
    out = []
    for hid in _standing_hyps(f):
        sup = _supporting_quotes(f, hid)
        sources = sorted({f.vault.claims[cid].source for cid in sup})
        if len(sources) != 1:
            continue
        why = (f"The only accepted quote that supports {hid} ({sup[0]}) comes from “{sources[0]}”." if len(sup) == 1
               else f"All {len(sup)} accepted quotes that support {hid} ({_and(sup)}) come from one document, “{sources[0]}”.")
        out.append(_firing([hid, *sup], why, "If that document is wrong, the support is gone. Look for support from another team, method or data set."))
    return out


def _t_only_supporting_evidence(f: _Facts) -> List[Firing]:
    out = []
    for hid in _standing_hyps(f):
        sup = sorted(cid for cid in f.vault.claims if f.claim_usable(cid) and hid in f.supports[cid])
        judged_other = any(
            f.claim_usable(cid) and (hid in f.contradicts[cid] or hid in f.neutral[cid]) for cid in f.vault.claims
        )
        if not sup or judged_other:
            continue
        out.append(_firing(
            [hid, *sup],
            f"{_and(sup)} {'speaks' if len(sup) == 1 else 'speak'} for {hid}, and no quote has been judged against it or as saying nothing about it.",
            "Write the strongest case against it, then look for a case it cannot explain.",
        ))
    return out


# Words that make a hypothesis claim a cause. Plain English phrases, matched as whole words; verb forms
# only, so a sentence about "the cause" or "a trigger" does not count as a causal claim.
CAUSAL_WORDS = re.compile(
    r"\b(caused by|causes|causing|leads? to|led to|drives|driven by|results? in|resulted in|produced by|produces"
    r"|triggered by|triggers|arises? from|due to|because of)\b",
    re.IGNORECASE,
)


def _t_causal_wording(f: _Facts) -> List[Firing]:
    out = []
    for hid in _standing_hyps(f):
        h = f.vault.hypotheses[hid]
        match = CAUSAL_WORDS.search(f"{h.statement} {h.title}")
        if match:
            out.append(_firing(
                [hid],
                f"{hid} claims a cause: it says “{match.group(0).lower()}”.",
                "Other causes could produce the same effect. Name them and the observation that tells them apart.",
            ))
    return out


# APA-style statistics, with optional degrees of freedom and a reported p-value.
_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
TEST_STATISTIC = re.compile(
    rf"(?<!\w)(?P<kind>t|F|r|z|χ2|χ²|chi2|chi-square)\s*"
    r"(?:\(\s*(?P<df>\d+(?:\.\d+)?)(?:\s*,\s*(?:(?P<n_label>N)\s*=?\s*)?(?P<second>\d+(?:\.\d+)?))?\s*\))?"
    rf"\s*=\s*(?P<value>[-−+]?{_NUMBER})\s*[,;]\s*p\s*(?P<operator><=|>=|=|<|>|≤|≥)\s*(?P<p>{_NUMBER})(?!\w)",
)
# Means with decimals and sample sizes, for example "M = 3.45 ... N = 28".
MEAN_VALUE = re.compile(r"(?:(?<!\w)M\s*=\s*|\b[Mm]ean\s*(?:=|of|was|is|:)\s*)([-−+]?(?:\d+\.\d+|\.\d+))(?!\w)")
SAMPLE_SIZE = re.compile(r"(?<!\w)[Nn]\s*=\s*(\d+(?:,\d{3})*)\b(?!\.\d)")


def _quotes(f: _Facts) -> List[Tuple[str, str]]:
    """Quotes that are accepted or still waiting for review (rejected ones are left out)."""
    return [(cid, c.quote or "") for cid, c in sorted(f.vault.claims.items()) if f.claim_usable(cid)]


def _t_reported_test_statistic(f: _Facts) -> List[Firing]:
    out = []
    for cid, quote in _quotes(f):
        for match in TEST_STATISTIC.finditer(quote):
            kind, df, second, n_label, value, operator, reported = match.group(
                "kind", "df", "second", "n_label", "value", "operator", "p",
            )
            # In chi-square reports, a labelled N is a sample size, not a second df.
            dfs = tuple(float(part) for part in (df, second if not n_label else None) if part)
            operator = {"<=": "≤", ">=": "≥"}.get(operator, operator)
            out.append(_firing(
                [cid],
                f"The quote of {cid} reports a test result: “{match.group(0)}”.",
                check_reported_p(kind, value.replace("−", "-"), dfs, operator, reported),
            ))
    return out


def _t_mean_with_sample_size(f: _Facts) -> List[Firing]:
    out = []
    for cid, quote in _quotes(f):
        means, sizes = MEAN_VALUE.findall(quote), SAMPLE_SIZE.findall(quote)
        if not means or not sizes:
            continue
        if len(means) != 1 or len(sizes) != 1:
            out.append(_firing([cid], f"The quote of {cid} reports several means or sample sizes.",
                               "Check which sample size belongs to which mean."))
            continue
        mean, size = means[0], int(sizes[0].replace(",", ""))
        if size < 1:
            found = "The sample size must be at least one."
        elif whole_number_mean_is_possible(mean.replace("−", "-"), size):
            found = "At this precision the mean could come from that many whole-number values."
        else:
            found = "At this precision the mean cannot come from that many whole-number values. Check the paper used whole numbers and gave the sample size for this mean."
        out.append(_firing(
            [cid],
            f"The quote of {cid} reports a mean of {mean} with a sample size of {size}.",
            found,
        ))
    return out


TRIGGERS: Dict[str, Callable[[_Facts], List[Firing]]] = {
    "hypothesis_without_falsification": _t_hypothesis_without_falsification,
    "hypothesis_never_challenged": _t_hypothesis_never_challenged,
    "toulmin_incomplete": _t_toulmin_incomplete,
    "quote_not_verified": _t_quote_not_verified,
    "weak_evidence_link": _t_weak_evidence_link,
    "same_quantity_twice": _t_same_quantity_twice,
    "competing_hypotheses": _t_competing_hypotheses,
    "hypothesis_dependencies": _t_hypothesis_dependencies,
    "evidence_not_rated_against_all": _t_evidence_not_rated_against_all,
    "shared_evidence": _t_shared_evidence,
    "leading_hypothesis": _t_leading_hypothesis,
    "only_qualitative_evidence": _t_only_qualitative_evidence,
    "diagnostic_evidence": _t_diagnostic_evidence,
    "single_hypothesis_question": _t_single_hypothesis_question,
    "single_source_support": _t_single_source_support,
    "only_supporting_evidence": _t_only_supporting_evidence,
    "causal_wording": _t_causal_wording,
    "reported_test_statistic": _t_reported_test_statistic,
    "mean_with_sample_size": _t_mean_with_sample_size,
}


# --------------------------------------------------------------------------- catalogue


def load_tasks(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The research tasks that group the methods (the hubs of the catalogue map), in reading order."""
    path = path or TASKS_FILE
    tasks = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    for t in tasks:
        missing = [k for k in TASK_FIELDS if not t.get(k)]
        if missing:
            raise ValueError(f"{path.name}: task {t.get('id')!r} misses fields {missing}")
        if t["id"] in seen:
            raise ValueError(f"{path.name}: task '{t['id']}' is listed twice")
        seen.add(t["id"])
    return tasks


def load_catalog(directory: Optional[Path] = None, tasks: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Read and validate the method definitions. Raises ValueError on any broken definition."""
    directory = directory or CATALOG_DIR
    task_ids = [t["id"] for t in (tasks if tasks is not None else load_tasks())]
    methods = []
    for path in sorted(directory.glob("*.json")):
        m = json.loads(path.read_text(encoding="utf-8"))
        missing = [k for k in REQUIRED_FIELDS if k not in m]
        if missing:
            raise ValueError(f"{path.name}: missing fields {missing}")
        if m["id"] != path.stem:
            raise ValueError(f"{path.name}: id '{m['id']}' must match the file name")
        if m["kind"] not in KINDS:
            raise ValueError(f"{path.name}: unknown kind '{m['kind']}'")
        if m["status"] not in STATUSES:
            raise ValueError(f"{path.name}: unknown status '{m['status']}'")
        if m["step"] not in STEPS:
            raise ValueError(f"{path.name}: unknown step '{m['step']}'")
        if m["task"] not in task_ids:
            raise ValueError(f"{path.name}: unknown task '{m['task']}' (one of {task_ids})")
        if m["trigger"] not in TRIGGERS:
            raise ValueError(f"{path.name}: unknown trigger '{m['trigger']}' (every method needs one)")
        if (m.get("next_step") or {}).get("action") not in NEXT_STEP_ACTIONS:
            raise ValueError(f"{path.name}: unknown next_step action")
        m.setdefault("source_checked", False)
        methods.append(m)
    ids = {m["id"] for m in methods}
    for m in methods:
        unknown = [t for t in m["feeds_into"] if t not in ids]
        if unknown:
            raise ValueError(f"{m['id']}: feeds_into unknown methods {unknown}")
    empty = [t for t in task_ids if not any(m["task"] == t for m in methods)]
    if empty:
        raise ValueError(f"tasks without any method: {empty}")
    _assert_no_cycle(methods)
    return methods


def _assert_no_cycle(methods: List[Dict[str, Any]]) -> None:
    graph = {m["id"]: list(m["feeds_into"]) for m in methods}
    state: Dict[str, int] = {}

    def visit(node: str, path: List[str]) -> None:
        if state.get(node) == 1:
            raise ValueError(f"feeds_into has a cycle: {' -> '.join(path + [node])}")
        if state.get(node) == 2:
            return
        state[node] = 1
        for nxt in graph[node]:
            visit(nxt, path + [node])
        state[node] = 2

    for node in sorted(graph):
        visit(node, [])


# --------------------------------------------------------------------------- evaluation


def evaluate_methods(vault: ResearchVault, catalog: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Which methods fire for this vault, with the facts behind each firing."""
    catalog = catalog if catalog is not None else load_catalog()
    facts = _Facts(vault)
    cache: Dict[str, List[Firing]] = {}
    methods = []
    for m in catalog:
        if m["trigger"] not in cache:
            cache[m["trigger"]] = TRIGGERS[m["trigger"]](facts)
        firings = cache[m["trigger"]]
        methods.append({**m, "fired": bool(firings), "fire_count": len(firings), "firings": firings})
    edges = [{"source": m["id"], "target": t} for m in catalog for t in m["feeds_into"]]
    fired = [m["id"] for m in methods if m["fired"]]
    return {
        "methods": methods,
        "edges": edges,
        "tasks": task_groups(catalog),
        "summary": {
            "total": len(methods),
            "fired": len(fired),
            "fired_ids": fired,
            "hypotheses": len(vault.hypotheses),
            "claims": len(vault.claims),
        },
    }


def task_groups(catalog: List[Dict[str, Any]], tasks: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Each research task with the ids of its methods, sorted by id (the hubs of the catalogue map)."""
    tasks = tasks if tasks is not None else load_tasks()
    return [
        {**t, "methods": sorted(m["id"] for m in catalog if m["task"] == t["id"])}
        for t in tasks
    ]


def firing_counts(vault_dirs: Sequence[Path], catalog: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """How often each method fires across several vaults. A method that never fires shows drift."""
    catalog = catalog if catalog is not None else load_catalog()
    counts = {m["id"]: {"vaults_fired": 0, "firings": 0} for m in catalog}
    names = []
    for d in vault_dirs:
        result = evaluate_methods(load_vault(Path(d)), catalog)
        names.append(Path(d).name)
        for m in result["methods"]:
            counts[m["id"]]["firings"] += m["fire_count"]
            counts[m["id"]]["vaults_fired"] += 1 if m["fired"] else 0
    return {
        "vaults": names,
        "counts": counts,
        "never_fired": sorted(mid for mid, c in counts.items() if c["firings"] == 0),
    }


def demo_vault_dirs() -> List[Path]:
    """The demo vaults shipped with the repository (empty in an installed package)."""
    if not DEMO_VAULTS_DIR.is_dir():
        return []
    return sorted(p for p in DEMO_VAULTS_DIR.iterdir() if (p / "hypotheses").is_dir())


@lru_cache(maxsize=1)
def demo_firing_counts() -> Optional[Dict[str, Any]]:
    """Firing counts over the shipped demo vaults, computed once per process."""
    dirs = demo_vault_dirs()
    return firing_counts(dirs) if dirs else None


def build_method_map(vault: ResearchVault) -> Dict[str, Any]:
    """Payload for the UI and the API: this project's firings plus the demo drift counts."""
    result = evaluate_methods(vault)
    result["demo"] = demo_firing_counts()
    return result
