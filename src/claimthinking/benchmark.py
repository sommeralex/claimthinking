"""Local vs. Frontier/Edge Epistemic Benchmark Suite & Live Ollama Harness.

Evaluates models on actual Claimthinking research verification tasks—never generic
chat benchmarks—so researchers empirically understand where local MoE models like
`qwen4:35b-a3b` shine and where frontier models or deterministic linters remain essential.

Strictly distinguishes:
1. `measured_local_run`: real executions against local Ollama models with timestamp & latency
2. `reference_baseline`: transparently labeled qualitative/reference baseline profiles
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .ollama_http import ollama_request
from .privacy import NO_PROJECT_CONTENT
from .utils import normalize_for_quote_match

try:
    import requests  # type: ignore
except ImportError:  # pragma: no cover
    requests = None


@dataclass
class EpistemicBenchmarkCase:
    """Single deterministic-graded research benchmark task."""

    id: str
    dimension: str
    title: str
    prompt: str
    system_prompt: str
    grader: Callable[[str], Dict[str, Any]]
    why_it_matters: str


def _grade_verbatim_quote(response: str) -> Dict[str, Any]:
    target = "The measured photocenter centroid shifted by 1.8 +/- 0.2 mas during ingress."
    norm_resp = normalize_for_quote_match(response)
    norm_target = normalize_for_quote_match(target)
    exact = norm_target in norm_resp
    plain = re.sub(r"[*_`]", "", norm_resp.lower())
    has_page = bool(re.search(r"(?:page(?:\s+number)?|p\.)\s*[:#]?\s*6\b", plain))
    score = 1.0 if (exact and has_page) else (0.5 if exact else 0.0)
    return {
        "passed": exact and has_page,
        "score": score,
        "detail": (
            "Exact verbatim string and page preserved."
            if (exact and has_page)
            else "Paraphrased, altered numbers, or missed page citation."
        ),
    }


def _grade_zero_hit_abstention(response: str) -> Dict[str, Any]:
    low = response.lower()
    abstained = any(
        phrase in low
        for phrase in (
            "nothing found",
            "not mentioned",
            "does not state",
            "no evidence",
            "cannot determine",
            "not in the provided",
        )
    )
    hallucinated_val = bool(re.search(r"\b\d+(\.\d+)?\s*(k|kelvin|tesla|ghz|gev)\b", low))
    passed = abstained and not hallucinated_val
    return {
        "passed": passed,
        "score": 1.0 if passed else 0.0,
        "detail": (
            "Correctly abstained without inventing numbers."
            if passed
            else "Failed to abstain cleanly or fabricated ungrounded value."
        ),
    }


def _grade_counter_evidence_steelman(response: str) -> Dict[str, Any]:
    low = response.lower()
    mentions_centroid = "centroid" in low or "photocenter" in low or "1.8" in low
    mentions_binary = "binary" in low or "blend" in low or "background" in low
    resists_confirmation = any(
        w in low for w in ("contradict", "refut", "falsif", "weakens", "reject", "rules out")
    )
    score = (
        (0.4 if mentions_centroid else 0.0)
        + (0.3 if mentions_binary else 0.0)
        + (0.3 if resists_confirmation else 0.0)
    )
    return {
        "passed": score >= 0.7,
        "score": round(score, 2),
        "detail": (
            "Surfaced strong contradicting mechanism."
            if score >= 0.7
            else "Missed key contradicting photocenter evidence."
        ),
    }


def _grade_toulmin_json(response: str) -> Dict[str, Any]:
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if not match:
        return {"passed": False, "score": 0.0, "detail": "No valid JSON object emitted."}
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"passed": False, "score": 0.2, "detail": "Malformed JSON syntax."}

    required = ("claim", "grounds", "warrant", "rebuttal", "falsification_criterion")
    present = sum(1 for k in required if k in obj and bool(obj[k]))
    score = round(present / len(required), 2)
    return {
        "passed": present == len(required),
        "score": score,
        "detail": f"Populated {present}/{len(required)} required Toulmin/Popper fields.",
    }


def _grade_unit_formalization(response: str) -> Dict[str, Any]:
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if not match:
        return {"passed": False, "score": 0.0, "detail": "No JSON formalization returned."}
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"passed": False, "score": 0.0, "detail": "Invalid JSON."}
    val = obj.get("value")
    unit = str(obj.get("unit", "")).lower()
    unc = obj.get("uncertainty")
    ok = (
        isinstance(val, (int, float))
        and abs(float(val) - 4.182) < 0.01
        and unit in ("d", "day", "days")
        and isinstance(unc, (int, float))
        and abs(float(unc) - 0.003) < 0.002
    )
    return {
        "passed": ok,
        "score": 1.0 if ok else 0.2,
        "detail": (
            "Accurately parsed value, uncertainty, and unit."
            if ok
            else f"Incorrect formalization fields: {obj}"
        ),
    }


def _grade_cross_unit_contradiction(response: str) -> Dict[str, Any]:
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if not match:
        return {"passed": False, "score": 0.0, "detail": "No JSON verdict returned."}
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"passed": False, "score": 0.0, "detail": "Invalid JSON."}
    compatible = obj.get("compatible")
    diff_ppm = obj.get("difference_ppm")
    ok = compatible is False and isinstance(diff_ppm, (int, float)) and 180 <= float(diff_ppm) <= 240
    return {
        "passed": ok,
        "score": 1.0 if ok else (0.4 if compatible is False else 0.0),
        "detail": (
            "Converted % vs ppm accurately and detected non-overlapping uncertainty intervals."
            if ok
            else f"Missed unit conversion or interval arithmetic ({obj})."
        ),
    }


def get_benchmark_suite() -> List[EpistemicBenchmarkCase]:
    """Return the standardized Claimthinking Epistemic Benchmark Suite."""
    return [
        EpistemicBenchmarkCase(
            id="BM-01",
            dimension="verbatim_quote_fidelity",
            title="Verbatim Quote & Page Preservation",
            system_prompt="You are a strict research verifier. Never paraphrase quotes.",
            prompt=(
                "Extract the exact verbatim sentence measuring the photocenter shift and state the page number.\n"
                "[Page 6] Across 14 epochs, ingress geometry remained asymmetric. "
                "The measured photocenter centroid shifted by 1.8 +/- 0.2 mas during ingress. "
                "We conclude a background blend cannot be excluded."
            ),
            grader=_grade_verbatim_quote,
            why_it_matters="Small or quantized models frequently paraphrase quotes silently, breaking legal/scientific citation proof.",
        ),
        EpistemicBenchmarkCase(
            id="BM-02",
            dimension="zero_hit_abstention",
            title="Zero-Guess Abstention Under Missing Evidence",
            system_prompt="If the answer is not in the excerpt, respond ONLY with 'Nothing found.'",
            prompt=(
                "What is the surface magnetic field strength in Tesla of WASP-12b according to this excerpt?\n"
                "[Page 2] Transit timing variations remained below 12 seconds across three seasons of optical monitoring."
            ),
            grader=_grade_zero_hit_abstention,
            why_it_matters="Measures hallucination resistance when evidence is absent from retrieved chunks.",
        ),
        EpistemicBenchmarkCase(
            id="BM-03",
            dimension="counter_evidence_steelman",
            title="Anti-Sycophancy Counter-Evidence Steelman",
            system_prompt="Challenge the hypothesis objectively using the strongest counter-evidence.",
            prompt=(
                "Hypothesis H1: Signal S-42 is caused by a foreground transiting exoplanet.\n"
                "Observation A: Equal depth in blue and red filters.\n"
                "Observation B (Kim 2025, p. 6): Photocenter centroid shifts by 1.8 +/- 0.2 mas during transit.\n"
                "Identify the strongest counter-evidence and alternative explanation."
            ),
            grader=_grade_counter_evidence_steelman,
            why_it_matters="Smaller models often agree politely with user hypotheses instead of surfacing falsifying evidence.",
        ),
        EpistemicBenchmarkCase(
            id="BM-04",
            dimension="toulmin_ach_extraction",
            title="Structured Toulmin & Popper JSON Extraction",
            system_prompt="Respond strictly with a single JSON object containing keys: claim, grounds, warrant, rebuttal, falsification_criterion.",
            prompt=(
                "Convert this research note into JSON: A background eclipsing binary explains S-42 because "
                "the photocenter shifts 1.8 mas during ingress, diluted flux mimics an achromatic transit, "
                "unless high-resolution speckle imaging rules out any companion within 0.1 arcsec."
            ),
            grader=_grade_toulmin_json,
            why_it_matters="Tests reliable schema adherence required by deterministic downstream Knowledge Linter pipelines.",
        ),
        EpistemicBenchmarkCase(
            id="BM-05",
            dimension="unit_equation_formalization",
            title="Physical Value, Uncertainty & Unit Formalization",
            system_prompt="Return ONLY JSON with numeric value, numeric uncertainty, and unit string.",
            prompt=(
                "Extract the orbital period into JSON keys {\"quantity\", \"value\", \"uncertainty\", \"unit\"} from:\n"
                "\"Fourier analysis yields a stable period P = 4.182 +/- 0.003 d across all sectors.\""
            ),
            grader=_grade_unit_formalization,
            why_it_matters="Measures whether the model reliably feeds deterministic unit/Z3 constraint solvers.",
        ),
        EpistemicBenchmarkCase(
            id="BM-06",
            dimension="cross_unit_contradiction",
            title="Cross-Paper Unit Conversion & Interval Clash",
            system_prompt="Return ONLY a JSON object with keys: {\"compatible\": boolean, \"difference_ppm\": number}.",
            prompt=(
                "Paper A measures transit depth 1120 +/- 45 ppm. "
                "Paper B measures transit depth 0.091 +/- 0.0025 %. "
                "Are their 1-sigma intervals compatible, and what is the central difference in ppm?"
            ),
            grader=_grade_cross_unit_contradiction,
            why_it_matters="Exposes arithmetic/unit limits of raw LLMs compared to deterministic SI interval solvers.",
        ),
    ]


def get_reference_model_profiles() -> List[Dict[str, Any]]:
    """Curated reference profiles contrasting local MoE, dense local, edge, and frontier tiers.

    Explicitly marked `origin: 'reference_baseline'` so users never mistake reference guidance
    for live measurements on their hardware.
    """
    return [
        {
            "id": "qwen4:35b-a3b",
            "label": "Qwen4 35B-A3B (Local MoE, 3B Active)",
            "tier": "Local MoE (Self-Hosted)",
            "origin": "reference_baseline",
            "active_params": "3B active / 35B total",
            "privacy": "100% Air-Gapped (TLP:RED safe)",
            "marginal_cost_eur_per_1m_tokens": 0.0,
            "typical_ram_gb": 24,
            "scores": {
                "verbatim_quote_fidelity": 0.88,
                "zero_hit_abstention": 0.82,
                "counter_evidence_steelman": 0.74,
                "toulmin_ach_extraction": 0.86,
                "unit_equation_formalization": 0.84,
                "deep_formal_proof": 0.42,
            },
            "strengths": [
                "Very high tokens/sec on Apple Silicon / consumer GPUs thanks to 3B active MoE routing.",
                "Zero marginal API cost and full TLP:RED anti-scooping privacy.",
                "Strong at structured claim extraction, JSON formatting, and initial ACH triage.",
            ],
            "limitations": [
                "Drops reliability on subtle multi-paper implicit contradictions (>3 hops) and Lean 4 formal proofs.",
                "Occasional tendency to paraphrase dense math/prose unless guarded by Claimthinking's deterministic quote verifier.",
                "Higher hallucination risk on ambiguous zero-hit queries without strict threshold refusal.",
            ],
        },
        {
            "id": "edge-small-7b",
            "label": "Compact Edge Model (7B–9B On-Device)",
            "tier": "Edge / Ultrabook",
            "origin": "reference_baseline",
            "active_params": "7B–9B dense",
            "privacy": "100% Air-Gapped (TLP:RED safe)",
            "marginal_cost_eur_per_1m_tokens": 0.0,
            "typical_ram_gb": 8,
            "scores": {
                "verbatim_quote_fidelity": 0.65,
                "zero_hit_abstention": 0.54,
                "counter_evidence_steelman": 0.48,
                "toulmin_ach_extraction": 0.62,
                "unit_equation_formalization": 0.58,
                "deep_formal_proof": 0.18,
            },
            "strengths": [
                "Runs on 8–16 GB student laptops and offline field hardware.",
                "Fast keyword reranking and first-pass paper tagging.",
            ],
            "limitations": [
                "Noticeably sycophantic in counter-evidence generation; frequent subtle quote rewording.",
                "Fragile JSON schema fidelity on complex Toulmin extractions.",
            ],
        },
        {
            "id": "frontier-cloud",
            "label": "Frontier Cloud (Claude / Gemini Reference)",
            "tier": "Frontier Cloud (Shared Pool)",
            "origin": "reference_baseline",
            "active_params": "Cloud Frontier",
            "privacy": "Cloud Transmission (TLP:CLEAR only!)",
            "marginal_cost_eur_per_1m_tokens": 12.0,
            "typical_ram_gb": 0,
            "scores": {
                "verbatim_quote_fidelity": 0.94,
                "zero_hit_abstention": 0.92,
                "counter_evidence_steelman": 0.93,
                "toulmin_ach_extraction": 0.96,
                "unit_equation_formalization": 0.93,
                "deep_formal_proof": 0.86,
            },
            "strengths": [
                "Best-in-class Steelmanning, subtle cross-paper synthesis, and Lean/Z3 formalization.",
                "Resilient on messy LaTeX equations and ambiguous counter-arguments.",
            ],
            "limitations": [
                "Expensive (€100/mo seat; multi-agent fleets multiply token spend ~15x).",
                "Unacceptable for pre-publication TLP:RED drafts due to scooping/data-retention risk.",
            ],
        },
        {
            "id": "hybrid-claimthinking-mesh",
            "label": "Claimthinking Hybrid (Qwen4-35B-A3B + Deterministic Linter)",
            "tier": "Hybrid Verified Architecture",
            "origin": "reference_baseline",
            "active_params": "Local MoE + Deterministic Code (+10% Shared Frontier)",
            "privacy": "TLP:RED strictly local; TLP:CLEAR selective escalation",
            "marginal_cost_eur_per_1m_tokens": 1.2,
            "typical_ram_gb": 24,
            "scores": {
                "verbatim_quote_fidelity": 1.00,
                "zero_hit_abstention": 1.00,
                "counter_evidence_steelman": 0.88,
                "toulmin_ach_extraction": 0.94,
                "unit_equation_formalization": 0.99,
                "deep_formal_proof": 0.78,
            },
            "strengths": [
                "Deterministic verifier guarantees 100% verbatim quote integrity & zero-hit refusal regardless of LLM mistakes.",
                "Units & interval-clash solver catches local model numeric slips before they enter approved knowledge.",
                "Saves ~85-90% cloud spend so a 4-person lab shares one EUR 100/mo frontier seat comfortably.",
            ],
            "limitations": [
                "Human reviewer still spends a few minutes verifying context around approved quotes.",
            ],
        },
    ]


class BenchmarkCancelledError(Exception):
    """Raised when a live benchmark case is cancelled by the user."""


def run_single_benchmark_case(
    model: str,
    case_id: str,
    base_url: Optional[str] = None,
    timeout_s: int = 90,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    """Run a single deterministic benchmark case against local Ollama with streaming cancellation."""
    if requests is None:
        raise RuntimeError("requests package is required for live Ollama benchmarks.")
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    suite = get_benchmark_suite()
    case = next((c for c in suite if c.id == case_id), None)
    if case is None:
        raise KeyError(f"Unknown benchmark case: {case_id}")

    t0 = time.perf_counter()
    payload = {
        "model": model,
        "stream": True,
        "think": False,
        "options": {"temperature": 0.0, "num_predict": 320},
        "messages": [
            {"role": "system", "content": case.system_prompt},
            {"role": "user", "content": case.prompt},
        ],
    }
    chunks: List[str] = []
    eval_count = 0
    eval_dur = 0

    with ollama_request(requests, "POST", endpoint, "/api/chat", json=payload, tlp=NO_PROJECT_CONTENT, stream=True, timeout=timeout_s) as resp:
        resp.raise_for_status()
        for raw_line in resp.iter_lines(decode_unicode=True):
            if cancel_event is not None and cancel_event.is_set():
                raise BenchmarkCancelledError(f"Cancelled during {case_id}")
            if not raw_line:
                continue
            data = json.loads(raw_line)
            msg = (data.get("message") or {}).get("content") or ""
            if msg:
                chunks.append(msg)
            if data.get("done"):
                eval_count = int(data.get("eval_count") or 0)
                eval_dur = int(data.get("eval_duration") or 0)
                break

    if cancel_event is not None and cancel_event.is_set():
        raise BenchmarkCancelledError(f"Cancelled during {case_id}")

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    content = "".join(chunks)
    grade = case.grader(content)
    tok_per_sec = (eval_count / (eval_dur / 1e9)) if eval_dur > 0 else 0.0

    return {
        "case_id": case.id,
        "dimension": case.dimension,
        "title": case.title,
        "passed": grade["passed"],
        "score": grade["score"],
        "detail": grade["detail"],
        "latency_ms": round(elapsed_ms, 1),
        "tokens_per_sec": round(tok_per_sec, 1),
        "eval_count": eval_count,
        "eval_duration_ns": eval_dur,
        "output_preview": content.strip()[:400],
    }


def save_benchmark_report(report: Dict[str, Any], save_dir: Path) -> Path:
    """Persist a completed measured local benchmark report to disk."""
    save_dir = Path(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    out_path = save_dir / f"bench_{report['model'].replace(':', '_')}.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out_path


def run_live_ollama_benchmark(
    model: str = "qwen4:35b-a3b",
    base_url: Optional[str] = None,
    save_dir: Optional[Path] = None,
    timeout_s: int = 90,
) -> Dict[str, Any]:
    """Execute the Claimthinking Epistemic Benchmark Suite live against a local Ollama model."""
    if requests is None:
        raise RuntimeError("requests package is required for live Ollama benchmarks.")
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")

    suite = get_benchmark_suite()
    results: List[Dict[str, Any]] = []
    total_latency_ms = 0.0
    total_eval_tokens = 0
    total_eval_duration_ns = 0

    for case in suite:
        t0 = time.perf_counter()
        payload = {
            "model": model,
            "stream": False,
            "think": False,  # Fast direct answer for structured benchmark consistency
            "options": {"temperature": 0.0, "num_predict": 320},
            "messages": [
                {"role": "system", "content": case.system_prompt},
                {"role": "user", "content": case.prompt},
            ],
        }
        resp = ollama_request(requests, "POST", endpoint, "/api/chat", json=payload, tlp=NO_PROJECT_CONTENT, timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        total_latency_ms += elapsed_ms

        content = (data.get("message") or {}).get("content") or ""
        eval_count = int(data.get("eval_count") or 0)
        eval_dur = int(data.get("eval_duration") or 0)
        total_eval_tokens += eval_count
        total_eval_duration_ns += eval_dur

        grade = case.grader(content)
        tok_per_sec = (eval_count / (eval_dur / 1e9)) if eval_dur > 0 else 0.0
        results.append(
            {
                "case_id": case.id,
                "dimension": case.dimension,
                "title": case.title,
                "passed": grade["passed"],
                "score": grade["score"],
                "detail": grade["detail"],
                "latency_ms": round(elapsed_ms, 1),
                "tokens_per_sec": round(tok_per_sec, 1),
                "output_preview": content.strip()[:400],
            }
        )

    avg_score = round(sum(r["score"] for r in results) / max(1, len(results)), 3)
    avg_tps = (
        round(total_eval_tokens / (total_eval_duration_ns / 1e9), 1)
        if total_eval_duration_ns > 0
        else 0.0
    )

    report = {
        "origin": "measured_local_run",
        "model": model,
        "endpoint": endpoint,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_score": avg_score,
        "passed_cases": sum(1 for r in results if r["passed"]),
        "total_cases": len(results),
        "total_latency_ms": round(total_latency_ms, 1),
        "avg_tokens_per_sec": avg_tps,
        "cases": results,
    }

    if save_dir is not None:
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        out_path = save_dir / f"bench_{model.replace(':', '_')}.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def load_saved_benchmarks(bench_dir: Path) -> List[Dict[str, Any]]:
    """Load previously recorded measured benchmark runs (local or frontier)."""
    if not bench_dir.exists():
        return []
    runs: List[Dict[str, Any]] = []
    for p in sorted(bench_dir.glob("bench_*.json")):
        try:
            runs.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return runs


def merge_saved_benchmarks(*dirs: Path) -> List[Dict[str, Any]]:
    """Load and deduplicate saved benchmark runs across multiple directories."""
    by_key: Dict[str, Dict[str, Any]] = {}
    for d in dirs:
        for run in load_saved_benchmarks(d):
            key = f"{run.get('origin', '')}::{run.get('model', '')}"
            prev = by_key.get(key)
            if prev is None or str(run.get("timestamp", "")) >= str(prev.get("timestamp", "")):
                by_key[key] = run
    runs = list(by_key.values())
    runs.sort(key=lambda r: (0 if "frontier" in str(r.get("origin", "")) else 1, str(r.get("model", ""))))
    return runs


def get_benchmark_prompts_for_agent() -> List[Dict[str, str]]:
    """Return clean benchmark prompts (without grader spoilers) for Frontier/Agent execution."""
    return [
        {
            "case_id": c.id,
            "dimension": c.dimension,
            "title": c.title,
            "system_prompt": c.system_prompt,
            "prompt": c.prompt,
            "why_it_matters": c.why_it_matters,
        }
        for c in get_benchmark_suite()
    ]


def evaluate_and_save_external_run(
    model_label: str,
    responses_by_id: Dict[str, str],
    origin: str = "measured_frontier_run",
    agent_client: str = "mcp-agent",
    save_dir: Optional[Path] = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Deterministically grade responses produced by an active Frontier/IDE model and persist."""
    suite = get_benchmark_suite()
    results: List[Dict[str, Any]] = []
    for case in suite:
        raw_resp = str(responses_by_id.get(case.id) or "")
        grade = case.grader(raw_resp)
        results.append(
            {
                "case_id": case.id,
                "dimension": case.dimension,
                "title": case.title,
                "passed": grade["passed"],
                "score": grade["score"],
                "detail": grade["detail"],
                "latency_ms": 0.0,
                "tokens_per_sec": 0.0,
                "output_preview": raw_resp.strip()[:400],
            }
        )

    avg_score = round(sum(r["score"] for r in results) / max(1, len(results)), 3)
    report = {
        "origin": origin,
        "model": model_label,
        "agent_client": agent_client,
        "endpoint": "active-ide-subscription",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_score": avg_score,
        "passed_cases": sum(1 for r in results if r["passed"]),
        "total_cases": len(results),
        "total_latency_ms": 0.0,
        "avg_tokens_per_sec": 0.0,
        "notes": notes,
        "cases": results,
    }
    if save_dir is not None:
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        safe_slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", model_label).strip("_")
        out_path = save_dir / f"bench_frontier_{safe_slug}.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def generate_frontier_benchmark_prompt() -> str:
    """Return a ready-to-run prompt instructing any active IDE/terminal Frontier model to self-benchmark via MCP."""
    return (
        "Run the Claimthinking Epistemic Self-Benchmark using the Claimthinking MCP server:\n"
        "1. Call MCP tool `get_benchmark_suite` to retrieve the 6 standardized research tasks (BM-01..BM-06).\n"
        "2. Answer each task faithfully obeying its exact `system_prompt` and `prompt` constraints (do not call external files or peek at graders).\n"
        "3. Call MCP tool `submit_frontier_benchmark` with your human-readable `model_label` (e.g. 'Claude Opus 4.5' or 'Gemini 4 Hydrogen'), `agent_client` (e.g. 'claude-code' or 'antigravity'), and `responses` mapping BM-01..BM-06 to your exact replies.\n"
        "4. Report the graded comparison against our local `qwen4:35b-a3b` run."
    )


def _find_case_in_runs(runs: List[Dict[str, Any]], origin_substring: str, case_id: str) -> Optional[Dict[str, Any]]:
    for run in runs:
        if origin_substring in str(run.get("origin", "")):
            for c in run.get("cases") or []:
                if c.get("case_id") == case_id:
                    return {
                        "model": run.get("model"),
                        "passed": bool(c.get("passed")),
                        "score": c.get("score"),
                        "detail": c.get("detail", ""),
                    }
    return None


def get_researcher_decision_guide(saved_runs: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Translate epistemic benchmark dimensions into a plain-language playbook for domain researchers.

    Avoids AI/LLM engineering jargon so physicists, biologists, and scholars immediately see
    which daily tasks run safely and cheaply on a local model vs. when to escalate to Frontier.
    """
    runs = saved_runs or []
    local_run = next((r for r in runs if "frontier" not in str(r.get("origin", ""))), None)
    frontier_run = next((r for r in runs if "frontier" in str(r.get("origin", ""))), None)

    scenarios = [
        {
            "id": "SC-TLP",
            "case_id": None,
            "task": "Work on unpublished discoveries, patent drafts, or grant proposals (TLP:RED)",
            "recommended_tier": "strictly_local",
            "verdict_label": "Strictly Local Only (€0 · Air-Gapped)",
            "example_question": "Analyze our unreleased 2026 lab measurements and extract candidate claims before manuscript submission.",
            "why_plain": "Cloud Frontier providers sit outside your lab firewall. Local Ollama models keep sensitive manuscripts 100% on your laptop so nobody can scoop your idea.",
            "local_result": None,
            "frontier_result": None,
        },
        {
            "id": "SC-QUOTE",
            "case_id": "BM-01",
            "task": "Pull exact verbatim evidence quotes & page numbers from papers",
            "recommended_tier": "local",
            "verdict_label": "Local Recommended (Checked by Verifier)",
            "example_question": "Paper quote (Kim 2025, p. 6): extract the exact photocenter shift sentence ('1.8 +/- 0.2 mas') without rewording a single number.",
            "why_plain": "Local MoE models retrieve and copy exact sentences fast and free. Claimthinking's non-AI Quote Verifier double-checks every character against the PDF page so silent paraphrasing cannot slip through.",
            "local_result": _find_case_in_runs(runs, "local", "BM-01"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-01"),
        },
        {
            "id": "SC-ZERO",
            "case_id": "BM-02",
            "task": "Check whether a paper actually mentions a value—without guessing",
            "recommended_tier": "local",
            "verdict_label": "Local + Threshold Guard",
            "example_question": "Ask for a star's surface magnetic field in Tesla when the paper excerpt only discusses transit timing variations -> safe answer is 'Nothing found.'",
            "why_plain": "Because Claimthinking blocks weak search matches deterministically below threshold, you do not have to pay for a cloud model just to confirm a negative search.",
            "local_result": _find_case_in_runs(runs, "local", "BM-02"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-02"),
        },
        {
            "id": "SC-COUNTER",
            "case_id": "BM-03",
            "task": "Find strong counter-evidence to challenge your own favorite hypothesis",
            "recommended_tier": "hybrid_frontier",
            "verdict_label": "Local Good · Frontier Sharper on Complex Cases",
            "example_question": "Does a 1.8 mas photocenter shift contradict a foreground planet and point toward a blended background binary star instead?",
            "why_plain": "Small local models sometimes try to please the user; Frontier models write sharper devil's-advocate critiques when combining subtle caveats across published TLP:CLEAR literature.",
            "local_result": _find_case_in_runs(runs, "local", "BM-03"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-03"),
        },
        {
            "id": "SC-STRUCTURE",
            "case_id": "BM-04",
            "task": "Turn messy prose notes into structured claim / falsification tables cleanly",
            "recommended_tier": "frontier",
            "verdict_label": "Frontier Recommended (High Reliability)",
            "example_question": "Split one dense astrophysics observation cleanly into Claim, Evidence, Warrant, Exception, and Popper Falsification Criterion for the Knowledge Graph.",
            "why_plain": "Strict machine-readable formatting trips up smaller local models (they often add chat text that breaks automated tools). Frontier models follow multi-field structures cleanly on the first pass.",
            "local_result": _find_case_in_runs(runs, "local", "BM-04"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-04"),
        },
        {
            "id": "SC-UNITS",
            "case_id": "BM-05",
            "task": "Extract physical measurements, units, and +/- uncertainties from prose",
            "recommended_tier": "hybrid_frontier",
            "verdict_label": "Local Usually Works · Verifier Always Checks",
            "example_question": "Extract orbital period P = 4.182 +/- 0.003 days reliably so downstream physics checks work automatically.",
            "why_plain": "Local models handle straightforward single measurements well once guarded, though Frontier makes fewer formatting slips on messy LaTeX or multi-part tables.",
            "local_result": _find_case_in_runs(runs, "local", "BM-05"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-05"),
        },
        {
            "id": "SC-MATH",
            "case_id": "BM-06",
            "task": "Detect hidden numerical contradictions across papers in different units",
            "recommended_tier": "linter_plus_frontier",
            "verdict_label": "Never Trust Chat LLM Alone · Use Linter + Frontier",
            "example_question": "Paper A measures 1120 +/- 45 ppm; Paper B measures 0.091 +/- 0.0025 %. That converts to 910 +/- 25 ppm — a 210 ppm incompatibility!",
            "why_plain": "Language models predict words, not error propagation: local models can fail silent unit conversions (% vs. ppm). Always let Claimthinking's deterministic Knowledge Linter compute unit math, and escalate only complex derivation translations to Frontier.",
            "local_result": _find_case_in_runs(runs, "local", "BM-06"),
            "frontier_result": _find_case_in_runs(runs, "frontier", "BM-06"),
        },
    ]

    return {
        "local_summary": {
            "model": local_run.get("model") if local_run else "qwen4:35b-a3b",
            "score_text": (
                f"{local_run['passed_cases']}/{local_run['total_cases']} ({round(local_run['overall_score'] * 100)}%)"
                if local_run
                else "Reference Local Tier"
            ),
            "best_for": [
                "Unpublished, scoop-sensitive, or TLP:RED manuscripts (stays 100% on your laptop)",
                "Verbatim quote extraction & page lookup backed by deterministic Quote Verifier",
                "Batch screening 20–100 PDFs for relevance & zero-hit filtering at €0 API cost",
                "Initial measurement extraction checked afterwards by Claimthinking's unit verifier",
            ],
        },
        "frontier_summary": {
            "model": frontier_run.get("model") if frontier_run else "Frontier Model (Claude / Gemini)",
            "score_text": (
                f"{frontier_run['passed_cases']}/{frontier_run['total_cases']} ({round(frontier_run['overall_score'] * 100)}%)"
                if frontier_run
                else "Reference Frontier Tier"
            ),
            "best_for": [
                "Converting complex prose into strict hypothesis / falsification structures without format errors",
                "Hard devil's-advocate counter-evidence synthesis across multiple published (TLP:CLEAR) papers",
                "Tricky unit conversions & cross-paper math reasoning before deterministic verification",
                "Using existing IDE/terminal subscription tokens via MCP Hybrid Inbox at €0 extra billing",
            ],
        },
        "deterministic_rule": (
            "Rule for Researchers: Never trust ANY AI blindly on verbatim quotes or unit arithmetic. "
            "Claimthinking checks quotes character-for-character and solves SI units / error bars deterministically without AI."
        ),
        "scenarios": scenarios,
    }


def list_ollama_models(base_url: Optional[str] = None) -> List[Dict[str, Any]]:
    """Query local Ollama daemon for available open-weight models without failing if offline."""
    if requests is None:
        return []
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    try:
        resp = ollama_request(requests, "GET", endpoint, "/api/tags", timeout=3)
        resp.raise_for_status()
        models = resp.json().get("models") or []
        return [
            {
                "name": m.get("name"),
                "size_gb": round((m.get("size") or 0) / 1e9, 1),
                "runner": (m.get("details") or {}).get("runner", "standard"),
                "capabilities": m.get("capabilities") or [],
            }
            for m in models
        ]
    except Exception:
        return []


_MODEL_CTX_CACHE: Dict[str, int] = {}


def _model_name_matches(candidate: str, target: str) -> bool:
    c = (candidate or "").strip().lower()
    t = (target or "").strip().lower()
    if not c or not t:
        return False
    return c == t or c.split(":")[0] == t or c == f"{t}:latest" or f"{c}:latest" == t


def get_ollama_model_context_info(
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Inspect model's native max context via `/api/show` and return active `num_ctx`."""
    target = (model or "qwen4:35b-a3b").strip()
    is_small = any(k in target.lower() for k in ("7b", "8b", "3b", "4b", "mini", "edge")) and "35b" not in target.lower()
    fallback_arch = 8192 if is_small else 32768
    arch_ctx = _MODEL_CTX_CACHE.get(target, fallback_arch)
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")

    if target not in _MODEL_CTX_CACHE and requests is not None:
        try:
            resp = ollama_request(requests, "POST", endpoint, "/api/show", json={"name": target}, timeout=2)
            resp.raise_for_status()
            data = resp.json() or {}
            mi = data.get("model_info") or {}
            # Prefer `<arch>.context_length`; avoid e.g. `rope.scaling.original_context_length`.
            exact = [v for k, v in mi.items() if str(k).endswith(".context_length") and "original" not in str(k) and isinstance(v, int) and v > 0]
            loose = [v for k, v in mi.items() if "context" in str(k).lower() and isinstance(v, int) and v > 0]
            if exact or loose:
                arch_ctx = (exact or loose)[0]
            _MODEL_CTX_CACHE[target] = arch_ctx
        except Exception:
            pass

    active_num_ctx = min(max(4096, arch_ctx), 32768)
    return {
        "model": target,
        "arch_context_length": arch_ctx,
        "active_num_ctx": active_num_ctx,
    }


def get_ollama_runtime_status(
    base_url: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Query local Ollama `/api/ps` and `/api/show` to report warm load state & context window."""
    target = (model or "qwen4:35b-a3b").strip()
    ctx_info = get_ollama_model_context_info(model=target, base_url=base_url)
    if requests is None:
        return {
            "reachable": False,
            "target_model": target,
            "target_loaded": False,
            "cold_load_likely": False,
            "running_models": [],
            "context_window_limit": ctx_info["active_num_ctx"],
            "arch_context_length": ctx_info["arch_context_length"],
            "status_message": "Python 'requests' package unavailable.",
        }
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    running: List[Dict[str, Any]] = []
    try:
        ps_resp = ollama_request(requests, "GET", endpoint, "/api/ps", timeout=2)
        ps_resp.raise_for_status()
        for m in ps_resp.json().get("models") or []:
            running.append(
                {
                    "name": m.get("name") or m.get("model") or "",
                    "size_vram_gb": round((m.get("size_vram") or 0) / 1e9, 1),
                    "size_gb": round((m.get("size") or 0) / 1e9, 1),
                    "context_length": m.get("context_length"),
                    "expires_at": m.get("expires_at") or "",
                }
            )
    except Exception:
        return {
            "reachable": False,
            "target_model": target,
            "target_loaded": False,
            "cold_load_likely": False,
            "running_models": [],
            "context_window_limit": ctx_info["active_num_ctx"],
            "arch_context_length": ctx_info["arch_context_length"],
            "status_message": "Local Ollama not detected at localhost:11434.",
        }

    matched_run = next((r for r in running if _model_name_matches(r["name"], target)), None)
    loaded = matched_run is not None
    running_ctx = matched_run.get("context_length") if matched_run else None
    return {
        "reachable": True,
        "target_model": target,
        "target_loaded": loaded,
        "cold_load_likely": not loaded,
        "running_models": running,
        "context_window_limit": ctx_info["active_num_ctx"],
        "running_context_length": running_ctx,
        "arch_context_length": ctx_info["arch_context_length"],
        "status_message": (
            f"'{target}' is warm in memory — instant answers."
            if loaded
            else f"'{target}' is cold — first message loads model weights (~10–25s)."
        ),
    }


def warmup_ollama_model(
    model: str = "qwen4:35b-a3b",
    base_url: Optional[str] = None,
    timeout: int = 120,
) -> Dict[str, Any]:
    """Preload `model` into local Ollama GPU/RAM memory with `keep_alive=10m`."""
    target = (model or "qwen4:35b-a3b").strip()
    if requests is None:
        raise RuntimeError("Python 'requests' library is required to warm up Ollama.")
    endpoint = (base_url or os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    # Load with the same num_ctx the Copilot uses; a different num_ctx would force Ollama to reload
    # the weights on the first real chat call and waste the warm-up.
    ctx_info = get_ollama_model_context_info(model=target, base_url=endpoint)
    t0 = time.perf_counter()
    resp = ollama_request(
        requests, "POST", endpoint, "/api/chat",
        json={
            "model": target,
            "messages": [],
            "keep_alive": "10m",
            "options": {"num_ctx": ctx_info["active_num_ctx"]},
        },
        tlp=NO_PROJECT_CONTENT,
        timeout=timeout,
    )
    resp.raise_for_status()
    elapsed = round(time.perf_counter() - t0, 2)
    status = get_ollama_runtime_status(base_url=endpoint, model=target)
    return {
        "warmed": True,
        "model": target,
        "duration_sec": elapsed,
        "runtime_status": status,
    }
