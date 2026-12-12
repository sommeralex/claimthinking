#!/usr/bin/env python3
"""Build the Home replay from a staged demo vault and the recorded round-one AI run."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from record_demo_ai_run import SPACE, VAULT, round1_copy

from review_demo_case import review_inputs, validate_result

from claimthinking.hypothesis_provenance import resolve_source_refs
from claimthinking.linter import lint_vault
from claimthinking.methods import evaluate_methods
from claimthinking.models import TLPLevel, VerificationStatus
from claimthinking.replay import REPLAY_PATH
from claimthinking.spaces import load_space_vault
from claimthinking.utils import dump_frontmatter, parse_frontmatter

SPACE_DIR = VAULT / "spaces" / SPACE
OUT = VAULT / REPLAY_PATH


def prepare_hypotheses(root, recording=None):
    """Stage arguments in the flat form supported by both vault frontmatter readers."""
    directory = root / "spaces" / SPACE / "hypotheses"
    for path in directory.glob("*.md"):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        argument = meta.pop("toulmin", None)
        if isinstance(argument, dict):
            meta.update(argument)
        if recording is not None and path.stem == "H-101":
            reconstruct_first_h101(meta, recording)
        path.write_text(dump_frontmatter(meta, body), encoding="utf-8")


def reconstruct_first_h101(meta, recording):
    """H-102 has an archived version. Only the prompt preserves H-101's early inputs."""
    prompt = "\n".join(message["content"] for message in recording["messages"])
    recorded_fields = (
        f'[H-101] Hypothesis: {meta["title"]}\n'
        f'Statement: {meta["statement"]}\n'
        f'Would be wrong if: {meta["falsification_criterion"]}'
    )
    if recorded_fields not in prompt:
        raise ValueError("The round-one H-101 fields no longer match the recorded prompt.")
    if meta["version"] != 1:
        raise ValueError("Use the archived first version of H-101 when its history is available.")
    meta["status"] = "untested"
    meta["counter_evidence_checked"] = False
    meta.pop("counter_evidence_checked_at", None)
    meta["rebuttal"] = ""
    meta["change_note"] = "Round-one wording from the recorded prompt. The earlier card is only partly preserved."


def snapshot(root):
    # Loading the isolated space runs the verbatim verifier before the linter and comparison.
    vault, _, _ = load_space_vault(root, SPACE)
    for items in (vault.papers, vault.hypotheses, vault.claims):
        if any(item.tlp != TLPLevel.CLEAR for item in items.values()):
            raise ValueError("The public replay requires TLP:CLEAR demo items.")
    papers = {}
    for key, paper in sorted(vault.papers.items()):
        meta, _ = parse_frontmatter(Path(paper.file_path).read_text(encoding="utf-8"))
        papers[key] = {
            "title": paper.title,
            "added_by": meta["added_by"],
            "added_at": str(meta["added_at"]),
            "sha256": paper.sha256,
            "pages": {str(page.page): page.text for page in paper.pages},
        }
    claims = {}
    for key, claim in sorted(vault.claims.items()):
        proof = claim.verification
        if proof is None or proof.status != VerificationStatus.VERIFIED or proof.matched_page != claim.page:
            raise ValueError(f"{key} must have a verified quote on the cited page.")
        claims[key] = {
            "title": claim.title,
            "source": claim.source,
            "page": claim.page,
            "quote": claim.quote,
            "status": claim.status.value,
            "verified": True,
            "approved_by": claim.provenance.approved_by,
            "approved_at": str(claim.provenance.approved_at),
        }
    hypotheses = {
        key: {
            "title": hyp.title,
            "statement": hyp.statement,
            "status": hyp.status.value,
            "author": hyp.author,
            "created_at": hyp.created_at,
            "last_edited_by": hyp.last_edited_by,
            "updated_at": hyp.updated_at,
            "version": hyp.version,
            "change_note": hyp.change_note,
            "falsification_criterion": hyp.falsification_criterion,
            "source_refs": resolve_source_refs(hyp.source_refs, vault.papers),
        }
        for key, hyp in sorted(vault.hypotheses.items())
    }
    ach = vault.get_ach_matrix(SPACE)
    methods = evaluate_methods(vault)
    lint = lint_vault(vault)
    del lint["summary"]["z3_available"]
    return {
        "counts": {"documents": len(papers), "hypotheses": len(hypotheses), "verified_quotes": len(claims)},
        "papers": papers,
        "claims": claims,
        "hypotheses": hypotheses,
        "linter": lint,
        "comparison": {
            "ranking": ach["ranking"],
            "links": [
                {"claim": row["claim_id"], "hypothesis": key, "relation": relation}
                for row in ach["rows"] if row["verified"] and row["status"] == "approved"
                for key, relation in row["cells"].items() if relation != "neutral"
            ],
        },
        "methods": [
            {key: method.get(key) for key in ("id", "name", "status", "term", "firings")}
            for method in methods["methods"] if method["fired"]
        ],
    }


def build_replay():
    recording = json.loads((SPACE_DIR / "replay/ai_run_round1.json").read_text(encoding="utf-8"))
    if not recording["model_on_this_computer"] or recording["unusable_answer"]:
        raise ValueError("The replay needs a usable recorded run on this computer.")
    proposals = {}
    for proposal in recording["proposals_after_check"]:
        if proposal["tlp"] != TLPLevel.CLEAR.value or proposal["hypothesis_id"]:
            raise ValueError("Only public, unadopted AI proposals belong in this replay.")
        proposals[proposal["id"]] = {
            key: proposal[key] for key in ("title", "statement", "falsification_criterion", "cited_claims", "requested_by")
        }
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        first = round1_copy(tmp)
        prepare_hypotheses(first, recording)
        first_round = snapshot(first)
        for key in ("hypotheses", "claims"):
            if set(first_round[key]) != set(recording["inputs"][key]):
                raise ValueError(f"Round-one {key} must match the recorded inputs.")
        # The model added proposals only. Run the same engine checks before adding round two.
        ai_round = snapshot(first)
        ai_round["counts"]["proposals"] = len(proposals)
        final = tmp / "final"
        staged_space = final / "spaces" / SPACE
        staged_space.mkdir(parents=True)
        for folder in ("papers", "claims", "hypotheses"):
            shutil.copytree(SPACE_DIR / folder, staged_space / folder)
        for name in ("space.json", "maxims.md"):
            shutil.copyfile(SPACE_DIR / name, staged_space / name)
        prepare_hypotheses(final)
        second_round = snapshot(final)
    replay = {
        "version": 1,
        "subject": "Demo Freight Ltd",
        "stages": {"first_round": first_round, "ai_run": ai_round, "second_round": second_round},
        "recorded_run": {
            **{key: recording[key] for key in ("model", "model_digest", "provider", "recorded_at", "hardware", "seconds")},
            "proposals": proposals,
        },
        # Editorial reading of a recorded proposal in light of a verified quote. This is
        # deliberately outside the comparison matrix and never becomes a vault link.
        "proposal_review": {"proposal": "P-003", "quote": "C-104"},
    }

    review = json.loads((SPACE_DIR / "replay/ai_review_round2.json").read_text(encoding="utf-8"))
    inputs = review_inputs(replay)
    if json.loads(review["messages"][1]["content"]) != inputs:
        raise ValueError("The recorded review does not match the evidence.")
    if validate_result(inputs, review["raw_answer"]) != review["result"]:
        raise ValueError("The recorded quote IDs do not match the model output.")
    replay["recorded_review"] = {key: review[key] for key in
                                 ("model", "model_digest", "recorded_at", "hardware", "seconds", "result")}
    return replay


if __name__ == "__main__":
    OUT.write_text(json.dumps(build_replay(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(VAULT.parent.parent)}")
