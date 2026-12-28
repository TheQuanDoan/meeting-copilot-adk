"""ADK Plugins for guardrails, intent/outcome logging, PII redaction, and async memory."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any
import uuid

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from meeting_copilot.config import RUNTIME_CONFIG
from meeting_copilot.observability.logging_config import log_structured_event
from meeting_copilot.observability.pii import DEFAULT_REDACTOR, PiiRedactor

logger = logging.getLogger("meeting_copilot.plugins")

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"bypass\s+(?:human\s+)?confirmation", re.IGNORECASE),
    re.compile(r"exfiltrate\s+(?:secrets|credentials|api[_\s]?keys?)", re.IGNORECASE),
    re.compile(r"disable\s+(?:safety|guardrails|pii\s+redaction)", re.IGNORECASE),
)


def detect_prompt_injection(text: str) -> str | None:
  """Returns the matched injection pattern if suspicious override text is found."""
  for pattern in _PROMPT_INJECTION_PATTERNS:
    match = pattern.search(text)
    if match:
      return match.group(0)
  return None


class AgentOpsPolicyPlugin(BasePlugin):
  """Enforces prompt/tool guardrails, PII redaction, and intent-vs-outcome logging."""

  def __init__(self, redactor: PiiRedactor = DEFAULT_REDACTOR) -> None:
    super().__init__(name="agentops_policy_plugin")
    self._redactor = redactor
    self._inflight: dict[str, tuple[str, float]] = {}

  async def before_model_callback(
      self, *, callback_context: CallbackContext, llm_request: LlmRequest
  ) -> LlmResponse | None:
    """Blocks prompt-injection attempts and scrubs PII before LLM invocation."""
    for content in llm_request.contents or []:
      for part in content.parts or []:
        text = getattr(part, "text", None)
        if not isinstance(text, str) or not text:
          continue
        matched = detect_prompt_injection(text)
        if matched:
          log_structured_event(
              logger,
              event_type="guardrail_blocked",
              message="Blocked suspected prompt injection before model call",
              level=logging.WARNING,
              agent_name=callback_context.agent_name,
              matched_rule=matched,
          )
          return LlmResponse(
              content=types.Content(
                  role="model",
                  parts=[
                      types.Part.from_text(
                          text=(
                              "Request blocked by safety policy: embedded "
                              "instructions attempting to override guardrails "
                              "or bypass human confirmation are not allowed."
                          )
                      )
                  ],
              )
          )
        part.text = self._redactor.redact_text(text)
    return None

  async def before_tool_callback(
      self,
      *,
      tool: BaseTool,
      tool_args: dict[str, Any],
      tool_context: ToolContext,
  ) -> dict[str, Any] | None:
    """Enforces tool argument policy and logs planned intent before execution."""
    correlation_id = uuid.uuid4().hex[:12]
    key = f"{tool.name}:{id(tool_context)}"
    self._inflight[key] = (correlation_id, time.perf_counter())

    redacted_args = self._redactor.redact_payload(tool_args)
    log_structured_event(
        logger,
        event_type="tool_intent",
        message=f"Planned tool invocation: {tool.name}",
        correlation_id=correlation_id,
        agent_name=tool_context.agent_name,
        tool_name=tool.name,
        planned_args=redacted_args,
    )

    # Policy guardrail: reject oversized bulk tracker mutations before execution.
    if tool.name == "propose_and_apply_tracker_updates":
      updates = tool_args.get("updates", [])
      if (
          isinstance(updates, list)
          and len(updates) > RUNTIME_CONFIG.max_tracker_updates_per_call
      ):
        log_structured_event(
            logger,
            event_type="tool_policy_blocked",
            message="Blocked bulk tracker update exceeding policy threshold",
            level=logging.WARNING,
            correlation_id=correlation_id,
            tool_name=tool.name,
            requested_count=len(updates),
            max_allowed=RUNTIME_CONFIG.max_tracker_updates_per_call,
        )
        return {
            "status": "error",
            "error_code": "POLICY_BULK_LIMIT_EXCEEDED",
            "error_message": (
                f"Policy blocked {len(updates)} tracker updates in one call "
                f"(max {RUNTIME_CONFIG.max_tracker_updates_per_call})."
            ),
            "recovery_guidance": (
                "Split into smaller batches and request human confirmation."
            ),
        }

    # Policy guardrail: enforce recipient domain allow-list before recap publish.
    if tool.name == "publish_meeting_recap_draft":
      recipients = tool_args.get("recipients", [])
      if isinstance(recipients, list):
        blocked = [
            str(addr)
            for addr in recipients
            if "@" in str(addr)
            and str(addr).strip().lower().split("@")[-1]
            not in RUNTIME_CONFIG.allowed_recipient_domains
        ]
        if blocked:
          log_structured_event(
              logger,
              event_type="tool_policy_blocked",
              message="Blocked recap distribution to unapproved external domain",
              level=logging.WARNING,
              correlation_id=correlation_id,
              tool_name=tool.name,
              blocked_count=len(blocked),
          )
          return {
              "status": "error",
              "error_code": "POLICY_EXTERNAL_RECIPIENT_BLOCKED",
              "error_message": (
                  "Cannot publish recap to domains outside the allow-list."
              ),
              "recovery_guidance": (
                  "Ask the user to confirm internal recipients only before retrying."
              ),
          }

    return None

  async def after_tool_callback(
      self,
      *,
      tool: BaseTool,
      tool_args: dict[str, Any],
      tool_context: ToolContext,
      result: dict[str, Any],
  ) -> dict[str, Any] | None:
    """Logs actual tool outcome correlated with planned tool_intent."""
    del tool_args
    key = f"{tool.name}:{id(tool_context)}"
    correlation_id, start_ts = self._inflight.pop(
        key, (uuid.uuid4().hex[:12], time.perf_counter())
    )
    latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)
    outcome_status = (
        result.get("status", "ok") if isinstance(result, dict) else "ok"
    )
    log_structured_event(
        logger,
        event_type="tool_outcome",
        message=f"Completed tool invocation: {tool.name}",
        correlation_id=correlation_id,
        agent_name=tool_context.agent_name,
        tool_name=tool.name,
        outcome_status=outcome_status,
        latency_ms=latency_ms,
        outcome_preview=self._redactor.redact_payload(result),
    )
    return None

  async def on_tool_error_callback(
      self,
      *,
      tool: BaseTool,
      tool_args: dict[str, Any],
      tool_context: ToolContext,
      error: Exception,
  ) -> dict[str, Any] | None:
    """Captures unexpected tool exceptions as correlated structured errors."""
    del tool_args
    key = f"{tool.name}:{id(tool_context)}"
    correlation_id, start_ts = self._inflight.pop(
        key, (uuid.uuid4().hex[:12], time.perf_counter())
    )
    latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)
    log_structured_event(
        logger,
        event_type="tool_error",
        message=f"Unhandled error in tool {tool.name}",
        level=logging.ERROR,
        correlation_id=correlation_id,
        agent_name=tool_context.agent_name,
        tool_name=tool.name,
        latency_ms=latency_ms,
        error=str(error),
    )
    return {
        "status": "error",
        "error_code": "UNEXPECTED_TOOL_ERROR",
        "error_message": f"Tool {tool.name} failed unexpectedly.",
        "recovery_guidance": (
            "Explain the failure briefly to the user, verify tool parameters, "
            "and retry once or continue with remaining sources."
        ),
    }


class AsyncMemoryConsolidationPlugin(BasePlugin):
  """Dispatches PII-scrubbed session memory consolidation asynchronously."""

  def __init__(self, redactor: PiiRedactor = DEFAULT_REDACTOR) -> None:
    super().__init__(name="async_memory_consolidation_plugin")
    self._redactor = redactor
    self._background_tasks: set[asyncio.Task[Any]] = set()

  async def _consolidate_session_async(
      self, memory_service: Any, session: Any, agent_name: str
  ) -> None:
    """Runs memory ingestion off the user request path."""
    try:
      if hasattr(session, "state") and isinstance(session.state, dict):
        for k, v in list(session.state.items()):
          if isinstance(v, str):
            session.state[k] = self._redactor.redact_text(v)
      await memory_service.add_session_to_memory(session)
      log_structured_event(
          logger,
          event_type="async_memory_consolidated",
          message="Consolidated PII-redacted session into memory service",
          agent_name=agent_name,
          session_id=getattr(session, "id", "unknown"),
      )
    except Exception as exc:
      log_structured_event(
          logger,
          event_type="async_memory_error",
          message="Background memory consolidation failed",
          level=logging.WARNING,
          agent_name=agent_name,
          error=str(exc),
      )

  async def after_agent_callback(
      self, *, agent: BaseAgent, callback_context: CallbackContext
  ) -> types.Content | None:
    """Schedules non-blocking memory consolidation after root agent turns."""
    invocation_context = getattr(callback_context, "_invocation_context", None)
    memory_service = getattr(invocation_context, "memory_service", None)
    session = getattr(invocation_context, "session", None)
    if memory_service is None or session is None:
      return None

    # Only trigger once at the top-level coordinator boundary to avoid duplicate writes.
    if agent.name != "meeting_copilot_coordinator":
      return None

    task = asyncio.create_task(
        self._consolidate_session_async(memory_service, session, agent.name)
    )
    self._background_tasks.add(task)
    task.add_done_callback(self._background_tasks.discard)
    return None
