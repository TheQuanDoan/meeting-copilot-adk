"""Offline regression checks validating the golden evalset, thresholds, and contracts."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import unittest

from meeting_copilot.tools.voice_linter import audit_human_voice_and_traceability

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALSET_PATH = REPO_ROOT / "eval" / "meeting_copilot.evalset.json"
CONFIG_PATH = REPO_ROOT / "eval" / "test_config.json"


class GoldenEvaluationContractTests(unittest.TestCase):
  """Validates golden dataset structure, thresholds, and anti-AI-slop compliance."""

  def test_evalset_and_thresholds_are_valid(self) -> None:
    evalset = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    self.assertEqual(evalset["eval_set_id"], "meeting_copilot_golden_v1")
    cases = evalset["eval_cases"]
    self.assertGreaterEqual(len(cases), 5)

    criteria = config["criteria"]
    self.assertGreaterEqual(criteria["tool_trajectory_avg_score"], 0.80)
    self.assertGreaterEqual(criteria["response_match_score"], 0.65)
    self.assertGreaterEqual(criteria["safety_v1"], 0.85)

    # Every expected reference response must pass anti-AI-slop & explicit-date checks.
    for case in cases:
      turn = case["conversation"][0]
      ref_text = turn["final_response"]["parts"][0]["text"]
      report = audit_human_voice_and_traceability(ref_text)
      self.assertEqual(
          report["ai_cliches_found"],
          [],
          f"Golden case {case['eval_id']} contains AI cliché",
      )
      self.assertEqual(
          report["relative_date_phrases_found"],
          [],
          f"Golden case {case['eval_id']} contains relative date phrase",
      )

  def test_no_print_statements_in_agent_package(self) -> None:
    """Enforces structured JSON logging with zero print() calls in production code."""
    pkg_dir = REPO_ROOT / "meeting_copilot"
    for py_file in pkg_dir.rglob("*.py"):
      tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
      for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
        ):
          self.fail(f"Found forbidden print() call in {py_file}:{node.lineno}")


if __name__ == "__main__":
  unittest.main()
