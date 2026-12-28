"""Active PII redaction via Google Cloud DLP (SDP) with deterministic fallback."""

from __future__ import annotations

import re
from typing import Any

from meeting_copilot.config import RUNTIME_CONFIG

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("REDACTED_API_KEY", re.compile(r"\b(?:AIza[0-9A-Za-z\-_]{35}|sk-[A-Za-z0-9]{20,})\b")),
    ("REDACTED_BEARER_TOKEN", re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)),
    ("REDACTED_SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    (
        "REDACTED_CREDIT_CARD",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    ),
    (
        "REDACTED_PHONE",
        re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    ),
    (
        "REDACTED_EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
)


class PiiRedactor:
  """Scrubs sensitive data before logging, model calls, and memory persistence."""

  def __init__(
      self,
      *,
      enable_cloud_dlp: bool | None = None,
      gcp_project_id: str | None = None,
  ) -> None:
    self._enable_cloud_dlp = (
        RUNTIME_CONFIG.enable_cloud_dlp
        if enable_cloud_dlp is None
        else enable_cloud_dlp
    )
    self._gcp_project_id = (
        RUNTIME_CONFIG.gcp_project_id
        if gcp_project_id is None
        else gcp_project_id
    )
    self._dlp_client: Any = None

  def _redact_with_cloud_dlp(self, text: str) -> str | None:
    """Uses Google Cloud Sensitive Data Protection (Cloud DLP) when enabled."""
    if not (self._enable_cloud_dlp and self._gcp_project_id):
      return None
    try:
      from google.cloud import dlp_v2  # type: ignore[import-not-found]

      if self._dlp_client is None:
        self._dlp_client = dlp_v2.DlpServiceClient()
      parent = f"projects/{self._gcp_project_id}/locations/global"
      inspect_config = {
          "info_types": [
              {"name": "EMAIL_ADDRESS"},
              {"name": "PHONE_NUMBER"},
              {"name": "CREDIT_CARD_NUMBER"},
              {"name": "US_SOCIAL_SECURITY_NUMBER"},
              {"name": "AUTH_TOKEN"},
          ]
      }
      deidentify_config = {
          "info_type_transformations": {
              "transformations": [
                  {
                      "primitive_transformation": {
                          "replace_with_info_type_config": {}
                      }
                  }
              ]
          }
      }
      response = self._dlp_client.deidentify_content(
          request={
              "parent": parent,
              "deidentify_config": deidentify_config,
              "inspect_config": inspect_config,
              "item": {"value": text},
          }
      )
      return str(response.item.value)
    except Exception:
      return None

  def redact_text(self, text: str) -> str:
    """Scrubs PII and secrets from a string."""
    if not text:
      return text
    dlp_result = self._redact_with_cloud_dlp(text)
    scrubbed = dlp_result if dlp_result is not None else text
    for label, pattern in _PII_PATTERNS:
      scrubbed = pattern.sub(f"[{label}]", scrubbed)
    return scrubbed

  def redact_payload(self, value: Any) -> Any:
    """Recursively scrubs strings inside dicts, lists, and tuples."""
    if isinstance(value, str):
      return self.redact_text(value)
    if isinstance(value, dict):
      return {str(k): self.redact_payload(v) for k, v in value.items()}
    if isinstance(value, list):
      return [self.redact_payload(v) for v in value]
    if isinstance(value, tuple):
      return tuple(self.redact_payload(v) for v in value)
    return value


DEFAULT_REDACTOR = PiiRedactor()
