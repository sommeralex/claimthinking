#!/usr/bin/env python3
"""Record one real local-AI run on the fictional analyst-subscription demo project (CT-B93).

The Home replay may only show "the local AI proposed" if a local model really did, so this script
asks the model through the same path as "Generate hypotheses" (`synthesis.propose`) and writes the
whole run to a JSON file that the replay reads: inputs, prompt, raw answer, the proposals that
passed the deterministic check, model tag and digest, time and hardware.

The model sees only what existed after round 1 (researcher A's two documents, their two quotes,
H-101 and H-102 as first written). Its proposals are therefore predictions that the documents of
round 2 test later; the model never sees round 2.

Run (loads the model into memory on this computer; nothing leaves it):
    PYTHONPATH=src python3 scripts/record_demo_ai_run.py --model qwen4:35b-a3b
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from claimthinking import synthesis  # noqa: E402
from claimthinking.ai_providers import ask_model, ollama_endpoint  # noqa: E402
from claimthinking.spaces import load_space_vault  # noqa: E402
from claimthinking.utils import parse_frontmatter  # noqa: E402

VAULT = REPO / "examples" / "exoplanet_vault"
SPACE = "analyst-subscription"
ROUND1_HYPOTHESES = ["H-101", "H-102"]
ROUND1_CLAIMS = ["C-101", "C-102"]
OUT = VAULT / "spaces" / SPACE / "replay" / "ai_run_round1.json"


def round1_copy(tmp: Path) -> Path:
    """A copy of the project as it stood after round 1: only researcher A's documents and items."""
    src = VAULT / "spaces" / SPACE
    dst = tmp / "vault"
    (dst / "spaces").mkdir(parents=True)
    shutil.copytree(src, dst / "spaces" / SPACE, ignore=shutil.ignore_patterns("replay", "proposals", ".claimthinking"))
    space = dst / "spaces" / SPACE
    for paper in (space / "papers").glob("*.md"):
        meta, _ = parse_frontmatter(paper.read_text(encoding="utf-8"))
        if "researcher A" not in str(meta.get("added_by", "")):
            paper.unlink()
    for claim in (space / "claims").glob("*.md"):
        if claim.stem not in ROUND1_CLAIMS:
            claim.unlink()
    for hyp in (space / "hypotheses").glob("*.md"):
        if hyp.stem not in ROUND1_HYPOTHESES:
            hyp.unlink()
    # H-102 as first written (open), not the later refuted version.
    shutil.copy(space / "hypotheses" / "_history" / "H-102" / "v001.md", space / "hypotheses" / "H-102.md")
    (space / "proposals").mkdir(exist_ok=True)
    return dst


def model_digest(model: str) -> str:
    try:
        with urllib.request.urlopen(f"{ollama_endpoint()}/api/tags", timeout=5) as res:
            for m in json.load(res).get("models", []):
                if m.get("name") == model:
                    return str(m.get("digest", ""))
    except OSError:
        pass
    return ""


def hardware() -> str:
    parts = [platform.system(), platform.machine()]
    if platform.system() == "Darwin":
        for key in ("hw.model", "machdep.cpu.brand_string", "hw.memsize"):
            try:
                val = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True, timeout=5).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                val = ""
            if key == "hw.memsize" and val.isdigit():
                val = f"{int(val) // 2**30} GB RAM"
            if val:
                parts.append(val)
    return ", ".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="qwen4:35b-a3b")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    captured = {}

    def asker(messages, **kw):
        reply = ask_model(messages, **kw)
        captured.update(messages=messages, options=kw, reply=reply)
        return reply

    with tempfile.TemporaryDirectory() as tmp:
        root = round1_copy(Path(tmp))
        vault, _, space_dir = load_space_vault(root, SPACE)
        started = datetime.now(timezone.utc).isoformat()
        result = synthesis.propose(
            vault, space_dir, ROUND1_HYPOTHESES, ROUND1_CLAIMS,
            model=args.model, requested_by="Example researcher A (IT strategy, demo)", asker=asker,
        )
    reply = captured["reply"]
    record = {
        "what": "One real run of 'Generate hypotheses' on the fictional analyst-subscription demo, after round 1.",
        "recorded_at": started,
        "recorded_with": "scripts/record_demo_ai_run.py",
        "model": reply.model,
        "model_digest": model_digest(args.model),
        "provider": reply.provider,
        "model_on_this_computer": reply.endpoint_is_local,
        "hardware": hardware(),
        "seconds": round(reply.seconds, 1),
        "temperature": 0.3,
        "note": "Temperature 0.3: a new run can give other proposals. The replay shows this recorded run, not a new one.",
        "inputs": {"hypotheses": ROUND1_HYPOTHESES, "claims": ROUND1_CLAIMS, "documents_seen": "round 1 only"},
        "messages": captured["messages"],
        "raw_answer": reply.text,
        "usage": reply.usage,
        "proposals_after_check": result["proposals"],
        "unusable_answer": result["unusable_answer"],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(result['proposals'])} proposal(s) passed the check in {record['seconds']} s with {reply.model}. Wrote {out}")
    for p in result["proposals"]:
        print(f"- {p['title']}: {p['statement']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
