---
name: claimthinking-epistemic-review
description: >-
  Use this skill when reviewing papers, validating scientific claims, testing
  hypotheses, or auditing a research vault with Claimthinking's deterministic tools
  and MCP server (`verify_quote`, `get_ach_matrix`, `lint_knowledge_graph`).
---

# Claimthinking Epistemic Review Workflow

Enforce zero-trust quote verification, Popper falsification, and Traffic Light Protocol (TLP) confidentiality before synthesizing any scientific claim.

## Steps

1. **Enforce TLP Firewall First:** Inspect paper and hypothesis classification (`TLP:RED`, `TLP:AMBER`, `TLP:GREEN`, `TLP:CLEAR`). Never transmit `TLP:RED` artifacts to cloud LLMs or external connectors (`Peacethinking`, `Quotethinking`).
2. **Verify Verbatim Quotes:** Call MCP tool `verify_quote` (or `src/claimthinking/verifier.py`) for every factual claim before approving (`candidate -> approved`). Refuse to paraphrase or fabricate missing text.
3. **Check Contradictions via ACH:** Call `get_ach_matrix` and rank hypotheses strictly by **fewest hard contradictions**, flagging unchallenged hypotheses without counter-evidence search as `untested`.
4. **Run Deterministic Knowledge Linter:** Call `lint_knowledge_graph` to catch SHACL rule violations, missing Popper `falsification_criterion` fields, SI unit/interval clashes, and TLP leaks.
5. **Separate Evidence from Synthesis:** Present verbatim sourced quotes separately from AI reasoning, returning *"Nothing found above the evidence threshold."* when no source passes threshold.
