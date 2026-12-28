"""Strict Pydantic v2 schemas for tools, briefings, notes, and tracker updates."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


SourceType = Literal["calendar", "meet_notes", "email", "chat", "doc", "tracker"]
TrackerStatus = Literal["On Track", "At Risk", "Blocked", "Complete", "Open"]
PriorityLevel = Literal["High", "Medium", "Low"]
HealthStatus = Literal["Green", "Yellow", "Red"]


class SourceCitation(BaseModel):
  """Traceable pointer back to a concrete meeting artifact."""

  model_config = ConfigDict(extra="forbid")

  source_type: SourceType = Field(description="Origin channel of the evidence.")
  source_id: str = Field(
      min_length=2, max_length=128, description="Stable ID for traceability."
  )
  label: str = Field(
      min_length=2, max_length=160, description="Human-readable source label."
  )
  url: str = Field(
      min_length=4, max_length=500, description="Direct reference URL."
  )


class ActionItem(BaseModel):
  """Structured action item with explicit owner, calendar date, and source."""

  model_config = ConfigDict(extra="forbid")

  item_id: str = Field(min_length=2, max_length=64)
  title: str = Field(min_length=3, max_length=200)
  owner: str = Field(
      min_length=2,
      max_length=120,
      description="Named owner or '[TBD — needs owner]'.",
  )
  due_date: str = Field(
      pattern=r"^\d{4}-\d{2}-\d{2}$",
      description="Explicit ISO calendar date (YYYY-MM-DD).",
  )
  status: TrackerStatus = "Open"
  priority: PriorityLevel = "Medium"
  source: SourceCitation


class WatchPoint(BaseModel):
  """Risk, slippage, or tension point worth monitoring in the meeting."""

  model_config = ConfigDict(extra="forbid")

  summary: str = Field(min_length=5, max_length=280)
  impact: str = Field(min_length=5, max_length=240)
  owner: str = Field(min_length=2, max_length=120)
  source: SourceCitation


class MeetingPrepBrief(BaseModel):
  """Structured Pre-Meeting Prep Brief returned by the synthesizer agent."""

  model_config = ConfigDict(extra="forbid")

  meeting_id: str = Field(min_length=2, max_length=64)
  meeting_title: str = Field(min_length=3, max_length=200)
  meeting_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
  overall_health: HealthStatus
  bottom_line: str = Field(
      min_length=15,
      max_length=400,
      description="1-2 plain-English sentences on what matters walking in.",
  )
  what_changed_since_last_sync: list[str] = Field(min_length=1, max_length=6)
  open_action_items: list[ActionItem] = Field(default_factory=list)
  watch_points: list[WatchPoint] = Field(default_factory=list)
  topics_to_bring_up: list[str] = Field(min_length=1, max_length=5)
  citations: list[SourceCitation] = Field(min_length=1)


class TrackerUpdateMutation(BaseModel):
  """Single validated mutation proposed for the project tracker."""

  model_config = ConfigDict(extra="forbid")

  item_id: str = Field(min_length=2, max_length=64)
  title: str = Field(min_length=3, max_length=200)
  owner: str = Field(min_length=2, max_length=120)
  due_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
  new_status: TrackerStatus
  priority: PriorityLevel = "Medium"
  rationale: str = Field(
      min_length=5,
      max_length=300,
      description="Traceable reason from meeting notes justifying this change.",
  )
  source_id: str = Field(min_length=2, max_length=128)


class TrackerUpdateBatchRequest(BaseModel):
  """Validated request payload for proposing/applying tracker updates."""

  model_config = ConfigDict(extra="forbid")

  meeting_id: str = Field(min_length=2, max_length=64)
  program_name: str = Field(min_length=2, max_length=120)
  updates: list[TrackerUpdateMutation] = Field(min_length=1, max_length=10)


class PostMeetingNotesDraft(BaseModel):
  """Human-sounding, traceable post-meeting notes and proposed tracker changes."""

  model_config = ConfigDict(extra="forbid")

  meeting_id: str = Field(min_length=2, max_length=64)
  meeting_title: str = Field(min_length=3, max_length=200)
  meeting_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
  tldr: str = Field(min_length=15, max_length=350)
  decisions_made: list[str] = Field(default_factory=list)
  key_takeaways: list[str] = Field(min_length=1, max_length=8)
  action_items: list[ActionItem] = Field(default_factory=list)
  watch_points: list[WatchPoint] = Field(default_factory=list)
  proposed_tracker_updates: list[TrackerUpdateMutation] = Field(
      default_factory=list
  )
  citations: list[SourceCitation] = Field(min_length=1)


class RecapDistributionRequest(BaseModel):
  """Validated request for publishing a meeting recap draft."""

  model_config = ConfigDict(extra="forbid")

  meeting_id: str = Field(min_length=2, max_length=64)
  channel: Literal["email_draft", "doc_entry", "chat_summary"]
  recipients: list[str] = Field(min_length=1, max_length=25)
  subject: str = Field(min_length=3, max_length=180)
  body_markdown: str = Field(min_length=20, max_length=8000)

  @field_validator("recipients")
  @classmethod
  def validate_recipients(cls, values: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in values:
      addr = item.strip().lower()
      if "@" not in addr or "." not in addr.split("@")[-1]:
        raise ValueError(f"Invalid email address format: {item!r}")
      cleaned.append(addr)
    return cleaned


class VoiceLintReport(BaseModel):
  """Result of deterministic anti-AI-slop, date, and traceability checks."""

  model_config = ConfigDict(extra="forbid")

  passed: bool
  score: int = Field(ge=0, le=100)
  ai_cliches_found: list[str] = Field(default_factory=list)
  relative_date_phrases_found: list[str] = Field(default_factory=list)
  missing_traceability_lines: list[str] = Field(default_factory=list)
  suggestions: list[str] = Field(default_factory=list)
