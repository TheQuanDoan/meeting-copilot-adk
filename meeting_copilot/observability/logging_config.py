"""Structured JSON logging with mandatory PII redaction and Cloud Logging support."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

from meeting_copilot.config import RUNTIME_CONFIG
from meeting_copilot.observability.pii import DEFAULT_REDACTOR, PiiRedactor


class PiiScrubbingFilter(logging.Filter):
  """Logging filter that scrubs PII from messages and structured extra fields."""

  def __init__(self, redactor: PiiRedactor = DEFAULT_REDACTOR) -> None:
    super().__init__()
    self._redactor = redactor

  def filter(self, record: logging.LogRecord) -> bool:
    if isinstance(record.msg, str):
      record.msg = self._redactor.redact_text(record.msg)
    if record.args:
      record.args = self._redactor.redact_payload(record.args)
    if hasattr(record, "structured_fields"):
      record.structured_fields = self._redactor.redact_payload(
          getattr(record, "structured_fields")
      )
    return True


class StructuredJsonFormatter(logging.Formatter):
  """Emits Cloud-Logging-compatible JSON records with rich metadata."""

  def format(self, record: logging.LogRecord) -> str:
    payload: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "severity": record.levelname,
        "logger": record.name,
        "message": record.getMessage(),
    }
    extra = getattr(record, "structured_fields", None)
    if isinstance(extra, dict):
      payload.update(extra)
    if record.exc_info:
      payload["exception"] = self.formatException(record.exc_info)
    return json.dumps(payload, default=str, sort_keys=True)


def configure_structured_logging(
    *,
    level: int = logging.INFO,
    enable_cloud_logging: bool | None = None,
) -> logging.Logger:
  """Configures structured JSON logging with PII scrubbing."""
  logger = logging.getLogger("meeting_copilot")
  logger.setLevel(level)
  logger.propagate = False

  if not logger.handlers:
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(StructuredJsonFormatter())
    stream_handler.addFilter(PiiScrubbingFilter())
    logger.addHandler(stream_handler)

    use_cloud = (
        RUNTIME_CONFIG.enable_cloud_logging
        if enable_cloud_logging is None
        else enable_cloud_logging
    )
    if use_cloud and RUNTIME_CONFIG.gcp_project_id:
      try:
        import google.cloud.logging  # type: ignore[import-not-found]

        client = google.cloud.logging.Client(
            project=RUNTIME_CONFIG.gcp_project_id
        )
        cloud_handler = client.get_default_handler()
        cloud_handler.addFilter(PiiScrubbingFilter())
        logger.addHandler(cloud_handler)
      except Exception:
        logger.warning(
            "Cloud Logging client unavailable; continuing with JSON stdout.",
            extra={"structured_fields": {"event_type": "logging_fallback"}},
        )

  return logger


def log_structured_event(
    logger: logging.Logger,
    *,
    event_type: str,
    message: str,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
  """Logs a structured, PII-redacted event with explicit metadata."""
  sanitized_fields = DEFAULT_REDACTOR.redact_payload(
      {"event_type": event_type, **fields}
  )
  logger.log(
      level,
      DEFAULT_REDACTOR.redact_text(message),
      extra={"structured_fields": sanitized_fields},
  )
