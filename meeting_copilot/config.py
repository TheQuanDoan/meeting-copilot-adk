"""Configuration settings for the Meeting Prep & Follow-Up Copilot."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class ModelConfig:
  """Strategic model routing configuration (Flash for fast tasks, Pro for synthesis)."""

  fast_model: str = os.environ.get("MEETING_COPILOT_FAST_MODEL", "gemini-2.5-flash")
  reasoning_model: str = os.environ.get(
      "MEETING_COPILOT_REASONING_MODEL", "gemini-2.5-pro"
  )
  retry_attempts: int = int(os.environ.get("MEETING_COPILOT_RETRY_ATTEMPTS", "5"))
  retry_initial_delay_seconds: float = float(
      os.environ.get("MEETING_COPILOT_RETRY_DELAY", "1.0")
  )


@dataclass(frozen=True)
class RuntimeConfig:
  """Runtime, persistence, observability, and policy settings."""

  app_name: str = os.environ.get("MEETING_COPILOT_APP_NAME", "meeting_copilot")
  gcp_project_id: str = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
  gcp_location: str = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
  session_backend: str = os.environ.get("SESSION_BACKEND", "sqlite")
  session_db_url: str = os.environ.get("SESSION_DB_URL", "")
  sqlite_db_path: str = os.environ.get(
      "MEETING_COPILOT_DB_PATH", ".data/meeting_copilot.db"
  )
  agent_engine_id: str = os.environ.get("VERTEX_AGENT_ENGINE_ID", "")
  enable_cloud_trace: bool = (
      os.environ.get("ENABLE_CLOUD_TRACE", "false").lower() == "true"
  )
  enable_cloud_logging: bool = (
      os.environ.get("ENABLE_CLOUD_LOGGING", "false").lower() == "true"
  )
  enable_cloud_dlp: bool = (
      os.environ.get("ENABLE_CLOUD_DLP", "false").lower() == "true"
  )
  allowed_recipient_domains: tuple[str, ...] = tuple(
      d.strip().lower()
      for d in os.environ.get(
          "ALLOWED_RECIPIENT_DOMAINS", "acme-example.com,northstar-demo.org"
      ).split(",")
      if d.strip()
  )
  max_tracker_updates_per_call: int = int(
      os.environ.get("MAX_TRACKER_UPDATES_PER_CALL", "10")
  )
  compaction_interval: int = int(os.environ.get("COMPACTION_INTERVAL", "4"))
  compaction_overlap_size: int = int(os.environ.get("COMPACTION_OVERLAP", "1"))
  compaction_token_threshold: int = int(
      os.environ.get("COMPACTION_TOKEN_THRESHOLD", "12000")
  )
  compaction_event_retention: int = int(
      os.environ.get("COMPACTION_EVENT_RETENTION", "6")
  )


MODEL_CONFIG = ModelConfig()
RUNTIME_CONFIG = RuntimeConfig()
