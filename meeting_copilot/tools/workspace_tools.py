"""Domain-specific ADK tools with strict schemas, guided errors, and HITL gates."""

from __future__ import annotations

import logging
from typing import Any

from google.adk.tools import FunctionTool
from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from meeting_copilot.config import RUNTIME_CONFIG
from meeting_copilot.observability.logging_config import log_structured_event
from meeting_copilot.observability.tracing import traced_span
from meeting_copilot.schemas import (
    RecapDistributionRequest,
    TrackerUpdateBatchRequest,
)
from meeting_copilot.storage.store import get_store
from meeting_copilot.tools.voice_linter import audit_human_voice_and_traceability

logger = logging.getLogger("meeting_copilot.tools")


def requires_tracker_write_confirmation(
    meeting_id: str,
    program_name: str,
    updates: list[dict[str, Any]],
) -> bool:
  """Policy predicate requiring explicit human approval before tracker writes.

  Enforces human-in-the-loop confirmation whenever any tracker mutation touches
  high-priority items, changes status to Blocked/At Risk/Complete, or modifies
  any tracked due date or owner (i.e., any non-empty tracker write batch).

  Args:
    meeting_id: Identifier of the meeting triggering tracker updates.
    program_name: Target program whose tracker will be updated.
    updates: Candidate tracker mutation records.

  Returns:
    True when explicit human confirmation must pause execution before writing.
  """
  del meeting_id, program_name
  if not updates:
    return False
  high_impact_statuses = {"Blocked", "At Risk", "Complete", "On Track", "Open"}
  for mutation in updates:
    if (
        mutation.get("priority") == "High"
        or mutation.get("new_status") in high_impact_statuses
        or bool(mutation.get("due_date"))
    ):
      return True
  return len(updates) > 0


def fetch_calendar_meeting_context(meeting_query: str) -> dict[str, Any]:
  """Retrieves calendar invite metadata, attendees, agenda, and links for a meeting.

  Call this first during pre-meeting preparation to anchor the meeting scope,
  series ID, guest list, and posted agenda before gathering emails or chats.

  Args:
    meeting_query: Exact meeting ID (e.g., 'mtg-atlas-sync-2026-03-19') or a
      partial meeting title or program name (e.g., 'Atlas Launch').

  Returns:
    Dictionary containing 'status' ('ok' or 'error') and either the structured
    'meeting' payload (meeting_id, series_id, program_name, title, meeting_date,
    organizer, attendees, agenda, url) or a guided error message with valid IDs.
  """
  with traced_span("tool.fetch_calendar_meeting_context", query=meeting_query):
    try:
      if not meeting_query or not meeting_query.strip():
        return {
            "status": "error",
            "error_code": "INVALID_MEETING_QUERY",
            "error_message": "meeting_query cannot be empty.",
            "recovery_guidance": (
                "Ask the user for the meeting title or meeting_id, or pick from: "
                + ", ".join(get_store().list_meeting_ids())
            ),
        }
      meeting = get_store().find_meeting(meeting_query)
      if meeting is None:
        return {
            "status": "error",
            "error_code": "MEETING_NOT_FOUND",
            "error_message": f"No calendar meeting matched '{meeting_query}'.",
            "recovery_guidance": (
                "Confirm the exact meeting title or date with the user. "
                "Known meetings: " + ", ".join(get_store().list_meeting_ids())
            ),
        }
      return {"status": "ok", "meeting": meeting}
    except Exception as exc:
      log_structured_event(
          logger,
          event_type="tool_exception",
          message="Calendar lookup failed",
          level=logging.ERROR,
          tool_name="fetch_calendar_meeting_context",
          error=str(exc),
      )
      return {
          "status": "error",
          "error_code": "CALENDAR_STORAGE_ERROR",
          "error_message": "Failed to read calendar store.",
          "recovery_guidance": (
              "Inform the user calendar context is temporarily unavailable and "
              "ask them to paste the meeting agenda directly."
          ),
      }


def fetch_prior_meeting_notes(
    series_id: str, limit: int = 3
) -> dict[str, Any]:
  """Retrieves recent notes and unresolved commitments for a meeting series.

  Call this after `fetch_calendar_meeting_context` using the returned
  `series_id` to check what the previous sessions decided and carried over.

  Args:
    series_id: Recurring meeting series identifier (e.g., 'series-atlas-weekly').
    limit: Maximum number of prior session notes to return (between 1 and 10).

  Returns:
    Dictionary with 'status', 'series_id', and 'notes' list (each containing
    note_id, meeting_date, summary, open_commitments, and url), or guided error.
  """
  with traced_span("tool.fetch_prior_meeting_notes", series_id=series_id):
    try:
      if not series_id or not series_id.strip():
        return {
            "status": "error",
            "error_code": "MISSING_SERIES_ID",
            "error_message": "series_id is required.",
            "recovery_guidance": (
                "Call fetch_calendar_meeting_context first to retrieve the "
                "meeting's series_id, then retry."
            ),
        }
      if limit < 1 or limit > 10:
        return {
            "status": "error",
            "error_code": "INVALID_LIMIT",
            "error_message": f"limit={limit} is outside the allowed range 1..10.",
            "recovery_guidance": "Retry with limit between 1 and 10 (default 3).",
        }
      notes = get_store().get_prior_notes(series_id, limit=limit)
      return {
          "status": "ok",
          "series_id": series_id,
          "count": len(notes),
          "notes": notes,
      }
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "NOTES_LOOKUP_FAILED",
          "error_message": f"Could not load prior notes: {exc}",
          "recovery_guidance": (
              "Note the gap under Watch Points and proceed using invite, email, "
              "chat, and tracker sources."
          ),
      }


def fetch_related_email_threads(
    program_name: str, since_date: str = ""
) -> dict[str, Any]:
  """Retrieves recent program-scoped email threads for decisions and updates.

  Call this during pre-meeting research to check whether previously open
  commitments were resolved, delayed, or escalated over email since the last sync.

  Args:
    program_name: Name of the project or program (e.g., 'Atlas Launch').
    since_date: Optional ISO date filter (YYYY-MM-DD) returning threads on or
      after this date. Leave empty to return all recent threads.

  Returns:
    Dictionary with 'status', 'program_name', and 'threads' list (thread_id,
    sent_date, sender, subject, snippet, url), or a guided error payload.
  """
  with traced_span(
      "tool.fetch_related_email_threads",
      program_name=program_name,
      since_date=since_date,
  ):
    try:
      if not program_name or not program_name.strip():
        return {
            "status": "error",
            "error_code": "MISSING_PROGRAM_NAME",
            "error_message": "program_name is required to filter emails.",
            "recovery_guidance": (
                "Pass the program_name returned by fetch_calendar_meeting_context."
            ),
        }
      threads = get_store().get_emails(program_name, since_date=since_date)
      return {
          "status": "ok",
          "program_name": program_name,
          "count": len(threads),
          "threads": threads,
      }
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "EMAIL_LOOKUP_FAILED",
          "error_message": f"Email retrieval failed: {exc}",
          "recovery_guidance": (
              "Record email as unavailable in the brief's citations and continue "
              "with chat and tracker sources."
          ),
      }


def fetch_team_chat_updates(
    program_name: str, since_date: str = ""
) -> dict[str, Any]:
  """Retrieves recent team chat messages tied to the target program.

  Call this during pre-meeting prep to catch fast-moving status updates,
  escalation heads-ups, and runbook links posted after the last session.

  Args:
    program_name: Name of the project or program (e.g., 'Atlas Launch').
    since_date: Optional ISO date filter (YYYY-MM-DD) returning messages on or
      after this date. Leave empty to return all recent program messages.

  Returns:
    Dictionary with 'status', 'program_name', and 'messages' list (message_id,
    sent_date, channel, sender, text, url), or a guided error payload.
  """
  with traced_span(
      "tool.fetch_team_chat_updates",
      program_name=program_name,
      since_date=since_date,
  ):
    try:
      if not program_name or not program_name.strip():
        return {
            "status": "error",
            "error_code": "MISSING_PROGRAM_NAME",
            "error_message": "program_name is required to fetch team chat updates.",
            "recovery_guidance": (
                "Pass the exact program_name from fetch_calendar_meeting_context."
            ),
        }
      messages = get_store().get_chat_updates(
          program_name, since_date=since_date
      )
      return {
          "status": "ok",
          "program_name": program_name,
          "count": len(messages),
          "messages": messages,
      }
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "CHAT_LOOKUP_FAILED",
          "error_message": f"Team chat retrieval failed: {exc}",
          "recovery_guidance": (
              "Proceed with calendar, email, and tracker data and inform the "
              "user that chat history was unavailable."
          ),
      }


def fetch_project_tracker_items(
    program_name: str, status_filter: str = ""
) -> dict[str, Any]:
  """Retrieves current milestone and action-item rows from the project tracker.

  Call this during both pre-meeting prep (to verify stale/blocked items) and
  post-meeting follow-up (to diff proposed tracker changes against live rows).

  Args:
    program_name: Program name to query in the tracker (e.g., 'Atlas Launch').
    status_filter: Optional exact status filter ('Open', 'On Track', 'At Risk',
      'Blocked', or 'Complete'). Leave empty to return all rows.

  Returns:
    Dictionary with 'status', 'program_name', and 'items' list (item_id, title,
    owner, due_date, status, priority, latest_note, source_id, url).
  """
  with traced_span(
      "tool.fetch_project_tracker_items",
      program_name=program_name,
      status_filter=status_filter,
  ):
    valid_statuses = {"", "open", "on track", "at risk", "blocked", "complete"}
    if status_filter.strip().lower() not in valid_statuses:
      return {
          "status": "error",
          "error_code": "INVALID_STATUS_FILTER",
          "error_message": f"Unsupported status_filter '{status_filter}'.",
          "recovery_guidance": (
              "Retry with one of: '', 'Open', 'On Track', 'At Risk', 'Blocked', "
              "or 'Complete'."
          ),
      }
    try:
      items = get_store().get_tracker_items(
          program_name, status_filter=status_filter
      )
      return {
          "status": "ok",
          "program_name": program_name,
          "count": len(items),
          "items": items,
      }
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "TRACKER_READ_FAILED",
          "error_message": f"Tracker query failed: {exc}",
          "recovery_guidance": (
              "Ask the user to confirm the tracker program name or paste the "
              "relevant rows directly."
          ),
      }


def lint_human_voice_and_traceability(draft_text: str) -> dict[str, Any]:
  """Audits a meeting brief or notes draft for AI clichés, relative dates, and citations.

  Call this inside the quality critique loop before finalizing post-meeting
  notes so output sounds like a sharp human colleague and remains fully traceable.

  Args:
    draft_text: Full Markdown or plain-text draft to evaluate.

  Returns:
    Dictionary containing 'status' ('ok') and 'report' (passed, score 0-100,
    ai_cliches_found, relative_date_phrases_found, missing_traceability_lines,
    and actionable rewrite suggestions).
  """
  with traced_span("tool.lint_human_voice_and_traceability"):
    try:
      report = audit_human_voice_and_traceability(draft_text)
      return {"status": "ok", "report": report}
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "VOICE_LINT_FAILED",
          "error_message": f"Voice lint audit failed: {exc}",
          "recovery_guidance": (
              "Pass plain Markdown text as draft_text and retry the audit."
          ),
      }


def approve_notes_draft(
    quality_score: int, summary_note: str, tool_context: ToolContext
) -> dict[str, Any]:
  """Signals that post-meeting notes passed human-voice and traceability review.

  Call this ONLY after `lint_human_voice_and_traceability` returns `passed=True`
  with `score >= 90`. Sets `tool_context.actions.escalate = True` to exit the
  refinement loop cleanly.

  Args:
    quality_score: Numeric audit score (0-100) from the voice linter.
    summary_note: One-sentence explanation confirming all checks passed.
    tool_context: ADK tool execution context used to escalate out of LoopAgent.

  Returns:
    Dictionary confirming loop exit, or a guided error if score < 90.
  """
  with traced_span(
      "tool.approve_notes_draft", quality_score=quality_score
  ):
    try:
      if quality_score < 90:
        return {
            "status": "error",
            "error_code": "QUALITY_THRESHOLD_NOT_MET",
            "error_message": (
                f"Cannot approve draft with quality_score={quality_score} (< 90)."
            ),
            "recovery_guidance": (
                "Return concrete rewrite feedback to notes_drafter instead of "
                "calling approve_notes_draft."
            ),
        }
      tool_context.state["notes_quality_score"] = quality_score
      tool_context.actions.escalate = True
      return {
          "status": "approved",
          "quality_score": quality_score,
          "summary_note": summary_note,
      }
    except Exception as exc:
      return {
          "status": "error",
          "error_code": "APPROVAL_ESCALATION_FAILED",
          "error_message": f"Failed to escalate approved draft: {exc}",
          "recovery_guidance": (
              "Verify quality_score is an integer (0-100) and retry."
          ),
      }


def propose_and_apply_tracker_updates(
    meeting_id: str,
    program_name: str,
    updates: list[dict[str, Any]],
    tool_context: ToolContext,
) -> dict[str, Any]:
  """Validates and applies human-approved updates to the persistent project tracker.

  Wrapped with ADK human-in-the-loop confirmation (`require_confirmation`). Never
  mutates the database unless schema validation passes AND human confirmation is
  explicitly granted.

  Args:
    meeting_id: Source meeting ID justifying these updates.
    program_name: Target program name in the tracker (e.g., 'Atlas Launch').
    updates: List of mutation dicts, each requiring item_id, title, owner,
      due_date (YYYY-MM-DD), new_status, priority, rationale, and source_id.
    tool_context: ADK tool execution context carrying confirmation state.

  Returns:
    Dictionary with 'status' ('applied', 'cancelled', or 'error'), applied
    update summaries with URLs, or guided error recovery instructions.
  """
  with traced_span(
      "tool.propose_and_apply_tracker_updates",
      meeting_id=meeting_id,
      program_name=program_name,
      update_count=len(updates) if isinstance(updates, list) else 0,
  ):
    try:
      validated = TrackerUpdateBatchRequest(
          meeting_id=meeting_id,
          program_name=program_name,
          updates=updates,
      )
    except ValidationError as exc:
      return {
          "status": "error",
          "error_code": "SCHEMA_VALIDATION_FAILED",
          "error_message": f"Invalid tracker update payload: {exc.errors()}",
          "recovery_guidance": (
              "Fix missing/invalid fields (due_date must be YYYY-MM-DD; "
              "new_status must be Open/On Track/At Risk/Blocked/Complete) and "
              "retry."
          ),
      }

    if len(validated.updates) > RUNTIME_CONFIG.max_tracker_updates_per_call:
      return {
          "status": "error",
          "error_code": "BATCH_LIMIT_EXCEEDED",
          "error_message": (
              f"Refused {len(validated.updates)} updates; max allowed per call "
              f"is {RUNTIME_CONFIG.max_tracker_updates_per_call}."
          ),
          "recovery_guidance": (
              "Split tracker updates into smaller batches and request human "
              "confirmation for each batch."
          ),
      }

    confirmation = getattr(tool_context, "tool_confirmation", None)
    if confirmation is None or not getattr(confirmation, "confirmed", False):
      return {
          "status": "cancelled",
          "meeting_id": validated.meeting_id,
          "message": (
              "Tracker update was not confirmed by a human reviewer. Zero rows "
              "were modified."
          ),
      }

    applied = get_store().upsert_tracker_items(
        validated.program_name,
        [u.model_dump() for u in validated.updates],
    )
    return {
        "status": "applied",
        "meeting_id": validated.meeting_id,
        "program_name": validated.program_name,
        "applied_count": len(applied),
        "applied_updates": applied,
    }


def publish_meeting_recap_draft(
    meeting_id: str,
    channel: str,
    recipients: list[str],
    subject: str,
    body_markdown: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
  """Saves or publishes a human-approved meeting recap draft to a target channel.

  Always gated by `require_confirmation=True` and recipient domain allow-listing
  so recaps cannot be distributed externally or without explicit human sign-off.

  Args:
    meeting_id: Meeting identifier associated with this recap.
    channel: Target delivery channel ('email_draft', 'doc_entry', or
      'chat_summary').
    recipients: List of recipient email addresses (must match allowed domains).
    subject: Concise subject or heading line for the recap.
    body_markdown: Finalized, human-voice Markdown recap text.
    tool_context: ADK tool execution context carrying confirmation state.

  Returns:
    Dictionary with 'status' ('published', 'cancelled', or 'error') and the
    persisted recap_id, or guided error recovery instructions.
  """
  with traced_span(
      "tool.publish_meeting_recap_draft",
      meeting_id=meeting_id,
      channel=channel,
  ):
    try:
      validated = RecapDistributionRequest(
          meeting_id=meeting_id,
          channel=channel,
          recipients=recipients,
          subject=subject,
          body_markdown=body_markdown,
      )
    except ValidationError as exc:
      return {
          "status": "error",
          "error_code": "INVALID_RECAP_REQUEST",
          "error_message": f"Recap payload failed validation: {exc.errors()}",
          "recovery_guidance": (
              "Verify channel is email_draft/doc_entry/chat_summary and all "
              "recipients are valid emails, then retry."
          ),
      }

    disallowed = [
        addr
        for addr in validated.recipients
        if addr.split("@")[-1] not in RUNTIME_CONFIG.allowed_recipient_domains
    ]
    if disallowed:
      return {
          "status": "error",
          "error_code": "RECIPIENT_DOMAIN_BLOCKED",
          "error_message": (
              f"Blocked recipients outside allowed domains: {disallowed}"
          ),
          "recovery_guidance": (
              "Remove external recipients or ask the user to verify the "
              "allowed domain list before retrying."
          ),
      }

    confirmation = getattr(tool_context, "tool_confirmation", None)
    if confirmation is None or not getattr(confirmation, "confirmed", False):
      return {
          "status": "cancelled",
          "meeting_id": validated.meeting_id,
          "message": (
              "Recap publication was not confirmed by the user. Nothing was "
              "sent or saved."
          ),
      }

    recap_id = get_store().save_recap_draft(
        meeting_id=validated.meeting_id,
        channel=validated.channel,
        recipients=validated.recipients,
        subject=validated.subject,
        body_markdown=validated.body_markdown,
    )
    return {
        "status": "published",
        "recap_id": recap_id,
        "meeting_id": validated.meeting_id,
        "channel": validated.channel,
        "recipient_count": len(validated.recipients),
    }


TRACKER_UPDATE_TOOL = FunctionTool(
    func=propose_and_apply_tracker_updates,
    require_confirmation=requires_tracker_write_confirmation,
)

PUBLISH_RECAP_TOOL = FunctionTool(
    func=publish_meeting_recap_draft,
    require_confirmation=True,
)
