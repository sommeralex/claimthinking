"""Ask local Qwen to find counterexamples in the fictional year-one evidence."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from record_demo_ai_run import hardware, model_digest
from claimthinking.ai_providers import ask_model, ollama_endpoint
from claimthinking.models import TLPLevel


def review_inputs(replay):
    first = replay["stages"]["first_round"]
    last = replay["stages"]["second_round"]
    hypothesis = first["hypotheses"]["H-102"]
    quotes = {key: claim["quote"] for key, claim in last["claims"].items()
              if key not in first["claims"] and claim["verified"] and claim["status"] == "approved"}
    return {"statement": hypothesis["statement"], "test": hypothesis["falsification_criterion"], "quotes": quotes}


def review(replay, model, ask=ask_model):
    if ollama_endpoint() not in ("http://127.0.0.1:11434", "http://localhost:11434"):
        raise ValueError("This demo requires Ollama on http://127.0.0.1:11434.")
    inputs = review_inputs(replay)
    messages = [
        {"role": "system", "content": "Review a fictional business hypothesis. Return JSON only, "
         'like {"counterexamples":["C-123"],"partial_success":["C-456"]}. '
         "Select only quote IDs that directly meet the stated falsification test as counterexamples. "
         "Separately select IDs showing useful performance on a limited task as partial_success. "
         "Omit indirect evidence. Use empty arrays if needed. Do not infer causation."},
        {"role": "user", "content": json.dumps(inputs, ensure_ascii=False)},
    ]
    started = datetime.now(timezone.utc).isoformat()
    reply = ask(messages, tlp=TLPLevel.CLEAR, model=model, max_tokens=200, temperature=0, json_output=True)
    if not reply.endpoint_is_local:
        raise ValueError("Expected a local review.")
    result = validate_result(inputs, reply.text)
    return dict(model=reply.model, recorded_at=started, seconds=reply.seconds, messages=messages,
                result=result, raw_answer=reply.text, usage=reply.usage)


def validate_result(inputs, raw_answer):
    result = json.loads(raw_answer)
    if not isinstance(result, dict) or set(result) != {"counterexamples", "partial_success"}:
        raise ValueError("Unexpected review response.")
    seen = set()
    for ids in result.values():
        if not isinstance(ids, list):
            raise ValueError("Expected a list of quote IDs.")
        for key in ids:
            if not isinstance(key, str) or key not in inputs["quotes"] or key in seen:
                raise ValueError("Unknown or repeated quote ID.")
            seen.add(key)
    return result


if __name__ == "__main__":
    from build_replay import build_replay
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # Rebuild from both rounds to enforce CLEAR labels and recheck all page matches.
    run = review(build_replay(), "qwen4:35b-a3b")
    run.update(hardware=hardware(), model_digest=model_digest(run["model"]))
    args.out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(run["result"])
