"""FastAPI server exposing the Meeting Prep & Follow-Up Copilot over HTTP."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException
from google.genai import types
from pydantic import BaseModel, Field

from meeting_copilot.agent import build_runner
from meeting_copilot.config import RUNTIME_CONFIG
from meeting_copilot.observability.logging_config import (
    configure_structured_logging,
    log_structured_event,
)
from meeting_copilot.observability.pii import DEFAULT_REDACTOR
from meeting_copilot.observability.tracing import configure_tracing, traced_span

logger = configure_structured_logging()
configure_tracing()

api = FastAPI(title="Meeting Prep & Follow-Up Copilot", version="1.0.0")
_runner = build_runner()


class AgentTurnRequest(BaseModel):
  """Incoming HTTP request for pre-meeting prep or post-meeting follow-up."""

  user_id: str = Field(min_length=2, max_length=120)
  session_id: str = Field(min_length=2, max_length=120)
  message: str = Field(min_length=3, max_length=12000)


class AgentTurnResponse(BaseModel):
  """Structured HTTP response from a Meeting Copilot invocation."""

  session_id: str
  reply: str
  pending_confirmation: bool = False


async def _background_consolidate_memory(user_id: str, session_id: str) -> None:
  """BackgroundTask hook ensuring session memory consolidates off the hot path."""
  try:
    session = await _runner.session_service.get_session(
        app_name=RUNTIME_CONFIG.app_name,
        user_id=user_id,
        session_id=session_id,
    )
    if session is not None and _runner.memory_service is not None:
      await _runner.memory_service.add_session_to_memory(session)
  except Exception as exc:
    log_structured_event(
        logger,
        event_type="http_background_memory_error",
        message="FastAPI background memory consolidation failed",
        level=logging.WARNING,
        session_id=session_id,
        error=str(exc),
    )


@api.get("/health")
async def health_check() -> dict[str, str]:
  """Readiness probe endpoint for Cloud Run."""
  return {"status": "ok", "app": RUNTIME_CONFIG.app_name}


@api.post("/invoke", response_model=AgentTurnResponse)
async def invoke_copilot(
    payload: AgentTurnRequest, background_tasks: BackgroundTasks
) -> AgentTurnResponse:
  """Runs one turn of the Meeting Prep & Follow-Up Copilot."""
  with traced_span("http.invoke_copilot", session_id=payload.session_id):
    try:
      existing = await _runner.session_service.get_session(
          app_name=RUNTIME_CONFIG.app_name,
          user_id=payload.user_id,
          session_id=payload.session_id,
      )
      if existing is None:
        await _runner.session_service.create_session(
            app_name=RUNTIME_CONFIG.app_name,
            user_id=payload.user_id,
            session_id=payload.session_id,
        )

      user_content = types.Content(
          role="user",
          parts=[
              types.Part.from_text(
                  text=DEFAULT_REDACTOR.redact_text(payload.message)
              )
          ],
      )

      final_chunks: list[str] = []
      pending_confirmation = False
      async for event in _runner.run_async(
          user_id=payload.user_id,
          session_id=payload.session_id,
          new_message=user_content,
      ):
        if getattr(event, "actions", None) and getattr(
            event.actions, "requested_tool_confirmations", None
        ):
          pending_confirmation = True
        if event.content and event.content.parts:
          for part in event.content.parts:
            if getattr(part, "text", None):
              final_chunks.append(part.text)

      background_tasks.add_task(
          _background_consolidate_memory, payload.user_id, payload.session_id
      )
      return AgentTurnResponse(
          session_id=payload.session_id,
          reply="\n".join(final_chunks).strip(),
          pending_confirmation=pending_confirmation,
      )
    except Exception as exc:
      log_structured_event(
          logger,
          event_type="http_invoke_error",
          message="Meeting copilot request failed",
          level=logging.ERROR,
          session_id=payload.session_id,
          error=str(exc),
      )
      raise HTTPException(
          status_code=500, detail="Meeting Copilot failed to process request."
      ) from exc
