"""Copy the demo vault for a test without local leftovers.

`claimthinking serve` without --vault opens examples/exoplanet_vault, so the working copy may hold
chat sessions, indices (.claimthinking/) and documents a researcher uploaded there. Tests must
run on the committed demo only, so these are left out of every test copy.
"""

import os
from pathlib import Path

# Tests give the same result with and without Ollama on the computer that runs them (CT-B60). Tests of
# search by meaning pass their own model. Import this module in every test that searches.
os.environ["CLAIMTHINKING_SEARCH_AI"] = "off"

# Fictional documents written for the demo. Add a new one here only on purpose.
KNOWN_DEMO_PAPERS = {
    "alonso2020.md",
    "chen2024.md",
    "kim2025.md",
    "lab_speckle2026.md",
    "park2026.md",
    "s42_campaign2026.md",  # fictional 14-page PDF, written by scripts/make_demo_pdf.py
    "s42_lightcurve.md",  # synthetic figure, drawn by scripts/make_demo_figure.py
    "vega2023.md",
    # Second demo project (CT-B94): a fictional company, spaces/analyst-subscription/papers.
    "demofreight_memo2024.md",
    "demofreight_aiplan2025.md",
    "demofreight_review2026.md",
    "demofreight_survey2026.md",
    # Third demo project (CT-B103): fictional Austrian BJR board decision.
    "alpenwerk_rfp2026.md",
    "alpenwerk_tco2026.md",
    "alpenwerk_audit2026.md",
}
_KNOWN_STEMS = {Path(n).stem for n in KNOWN_DEMO_PAPERS}


def demo_ignore(directory, names):
    """``shutil.copytree(..., ignore=demo_ignore)``: skip caches and uploaded documents."""
    here = Path(directory)
    skipped = {n for n in names if n == ".claimthinking"}
    if here.name == "papers":
        skipped |= {n for n in names if n.endswith(".md") and n not in KNOWN_DEMO_PAPERS}
    elif here.name in ("_pdfs", "_files") and here.parent.name == "papers":
        skipped |= {n for n in names if Path(n).stem not in _KNOWN_STEMS}
    return skipped
