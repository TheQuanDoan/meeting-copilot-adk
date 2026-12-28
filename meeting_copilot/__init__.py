"""Meeting Prep & Follow-Up Copilot ADK package."""

from __future__ import annotations

import importlib
from typing import Any

__all__ = ["app", "build_runner", "root_agent"]


def __getattr__(name: str) -> Any:
  if name in __all__:
    agent_mod = importlib.import_module("meeting_copilot.agent")
    return getattr(agent_mod, name)
  raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
