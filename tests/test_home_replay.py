"""The public demo replay must reproduce the archived evidence and the recorded proposals."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "examples/exoplanet_vault/spaces/analyst-subscription/replay/home_replay.json"


class HomeReplayTests(unittest.TestCase):
    def test_rebuild_matches_the_replay_with_and_without_optional_packages(self):
        expected = REPLAY.read_text(encoding="utf-8")
        for options in ([], ["-S"]):
            with self.subTest(python_options=options):
                rebuild = subprocess.run(
                    [sys.executable, *options, "-c",
                     "import json; import sys; sys.path.insert(0, 'scripts'); "
                     "from build_replay import build_replay; "
                     "print(json.dumps(build_replay(), indent=2, ensure_ascii=False))"],
                    cwd=ROOT, capture_output=True, text=True, check=True,
                )
                self.assertEqual(json.loads(rebuild.stdout), json.loads(expected))

    def test_round_two_evidence_changes_the_comparison_but_never_the_ai_input(self):
        replay = json.loads(REPLAY.read_text(encoding="utf-8"))
        stages = replay["stages"]
        first, ai, last = (stages[k] for k in ("first_round", "ai_run", "second_round"))
        self.assertEqual(first["hypotheses"]["H-101"]["status"], "untested")
        self.assertEqual(first["hypotheses"]["H-102"]["version"], 1)
        self.assertEqual(first["hypotheses"]["H-102"]["status"], "open")
        self.assertEqual(ai["claims"], first["claims"])
        self.assertEqual(ai["hypotheses"], first["hypotheses"])
        self.assertEqual(ai["methods"], first["methods"])
        self.assertNotEqual(ai["methods"], last["methods"])
        self.assertEqual(last["counts"], {"documents": 4, "hypotheses": 3, "verified_quotes": 7})
        self.assertEqual(last["hypotheses"]["H-101"]["status"], "contested")
        self.assertEqual(last["hypotheses"]["H-102"]["status"], "refuted")
        self.assertEqual(last["hypotheses"]["H-102"]["version"], 2)
        against_full_replacement = [
            link["claim"] for link in last["comparison"]["links"]
            if link["relation"] == "contradicts" and link["hypothesis"] == "H-102"
        ]
        self.assertEqual(against_full_replacement, ["C-104", "C-105", "C-107"])
        self.assertEqual(replay["proposal_review"], {"proposal": "P-003", "quote": "C-104"})
        self.assertIn("P-003", replay["recorded_run"]["proposals"])
        self.assertNotIn("P-003", last["hypotheses"])
        self.assertTrue(all(row["hypothesis_id"].startswith("H-") for row in last["comparison"]["ranking"]))
        self.assertTrue(last["claims"]["C-104"]["verified"])

    def test_local_review_cannot_copy_the_researchers_verdict_or_invent_ids(self):
        from unittest.mock import Mock, patch
        with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
            from review_demo_case import review, review_inputs, validate_result
        replay = json.loads(REPLAY.read_text(encoding="utf-8"))
        inputs = review_inputs(replay)
        self.assertEqual(set(inputs), {"statement", "test", "quotes"})
        self.assertEqual(set(inputs["quotes"]), {"C-103", "C-104", "C-105", "C-106", "C-107"})
        self.assertEqual(replay["recorded_review"]["result"],
                         {"counterexamples": ["C-104", "C-105"], "partial_success": ["C-103"]})
        for bad in (["C-999"], ["C-101"], ["C-103", "C-103"], ["C-104"], "C-105"):
            with self.assertRaises(ValueError):
                validate_result(inputs, json.dumps({"counterexamples": bad, "partial_success": ["C-104"]}))
        ask = Mock()
        with patch.dict("os.environ", OLLAMA_BASE_URL="https://off-device.invalid"):
            with self.assertRaises(ValueError):
                review(replay, "qwen4:35b-a3b", ask)
        ask.assert_not_called()
