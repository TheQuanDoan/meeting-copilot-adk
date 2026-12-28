"""Runnable ADK evaluation script over the golden dataset with thresholds."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from google.adk.evaluation.agent_evaluator import AgentEvaluator
from google.adk.evaluation.eval_set import EvalSet

from meeting_copilot.agent import app

EVAL_DIR = Path(__file__).parent
EVALSET_PATH = EVAL_DIR / "meeting_copilot.evalset.json"
CONFIG_PATH = EVAL_DIR / "test_config.json"


async def run_golden_evaluation() -> None:
  """Executes ADK AgentEvaluator against the golden dataset and thresholds."""
  raw_evalset = json.loads(EVALSET_PATH.read_text(encoding="utf-8"))
  eval_set = EvalSet.model_validate(raw_evalset)
  eval_config = AgentEvaluator.find_config_for_test_file(str(EVALSET_PATH))

  await AgentEvaluator.evaluate_eval_set(
      agent_module=app,
      eval_set=eval_set,
      eval_config=eval_config,
      num_runs=1,
      print_detailed_results=True,
  )


if __name__ == "__main__":
  asyncio.run(run_golden_evaluation())
