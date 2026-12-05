---
name: claimthinking-benchmark-frontier
description: >-
  Use this skill when the user asks to benchmark the currently active Frontier AI
  model against Claimthinking's standardized research tasks (`BM-01..BM-06`) and write
  graded results back into the Benchmark Observatory comparison.
---

# Claimthinking Frontier Self-Benchmark Procedure

Evaluate the active IDE/terminal Frontier agent deterministically against Claimthinking's standardized epistemic suite (`BM-01..BM-06`) without incurring extra API-key costs.

## Steps

1. **Fetch Standardized Tasks:** Call MCP tool `get_benchmark_suite` (or run `PYTHONPATH=src python3 -m claimthinking bench --frontier-prompt`). Do not read grader internals beforehand.
2. **Answer Faithfully:** Complete `BM-01` through `BM-06` obeying each case's exact `system_prompt` and `prompt` formatting constraints (including zero-guess abstention and strict JSON schema outputs).
3. **Submit Graded Report:** Call MCP tool `submit_frontier_benchmark` with:
   - `model_label`: human-readable active model name (e.g., `Gemini 4 Hydrogen`, `Claude Opus 4.5`)
   - `agent_client`: client identifier (e.g., `antigravity`, `claude-code`)
   - `responses`: JSON object mapping `"BM-01"`..`"BM-06"` to your exact replies
4. **Summarize for Domain Researchers:** Report both overall pass counts and concrete everyday research implications (when local Ollama models suffice vs. where Frontier escalation helps) consistently with [`get_researcher_decision_guide()`](../../../src/claimthinking/benchmark.py).
