"""Unit tests for anti-AI-slop voice linting, PII redaction, and structured logging."""

from __future__ import annotations

import io
import json
import logging
import unittest

from meeting_copilot.observability.logging_config import (
    PiiScrubbingFilter,
    StructuredJsonFormatter,
    log_structured_event,
)
from meeting_copilot.observability.pii import PiiRedactor
from meeting_copilot.tools.voice_linter import audit_human_voice_and_traceability


class VoiceLinterTests(unittest.TestCase):
  """Verifies human-voice enforcement, explicit dates, and citation checks."""

  def test_clean_human_traceable_notes_pass_with_perfect_score(self) -> None:
    clean_notes = (
        "TL;DR: API load testing finished on 2026-03-17 (mail-atlas-901); "
        "partner CSV security sign-off moved to 2026-03-24 (TRK-102).\n"
        "- Sam Patel completed staging load tests at 99.96% success rate on "
        "2026-03-17 (mail-atlas-901, TRK-101).\n"
        "- Riley Brooks rescheduled security review to 2026-03-23 due to "
        "reviewer OOO (mail-atlas-902, TRK-102).\n"
        "- Casey Lin posted the rollback runbook and needs a secondary on-call "
        "owner by 2026-03-21 (chat-atlas-401, TRK-104)."
    )
    report = audit_human_voice_and_traceability(clean_notes)
    self.assertTrue(report["passed"])
    self.assertEqual(report["score"], 100)
    self.assertEqual(report["ai_cliches_found"], [])
    self.assertEqual(report["relative_date_phrases_found"], [])
    self.assertEqual(report["missing_traceability_lines"], [])

  def test_robotic_ai_cliches_and_relative_dates_are_flagged(self) -> None:
    sloppy_notes = (
        "In conclusion, it is worth noting we should delve into a holistic "
        "tapestry to foster alignment.\n"
        "- We made great progress today and will check back next week.\n"
        "- Follow up tomorrow on the export issue."
    )
    report = audit_human_voice_and_traceability(sloppy_notes)
    self.assertFalse(report["passed"])
    self.assertLess(report["score"], 70)
    self.assertIn("delve", report["ai_cliches_found"])
    self.assertIn("foster alignment", report["ai_cliches_found"])
    self.assertIn("today", report["relative_date_phrases_found"])
    self.assertIn("next week", report["relative_date_phrases_found"])
    self.assertEqual(len(report["missing_traceability_lines"]), 2)


class PiiAndLoggingTests(unittest.TestCase):
  """Verifies active PII scrubbing in payloads and JSON logs."""

  def test_pii_redactor_scrubs_emails_phones_ssns_and_tokens(self) -> None:
    redactor = PiiRedactor(enable_cloud_dlp=False)
    raw = (
        "Contact jane.doe@acme-example.com at 555-234-5678, SSN 123-45-6789, "
        "Authorization: Bearer super_secret_token_999"
    )
    scrubbed = redactor.redact_text(raw)
    self.assertNotIn("jane.doe@acme-example.com", scrubbed)
    self.assertNotIn("555-234-5678", scrubbed)
    self.assertNotIn("123-45-6789", scrubbed)
    self.assertNotIn("super_secret_token_999", scrubbed)
    self.assertIn("[REDACTED_EMAIL]", scrubbed)
    self.assertIn("[REDACTED_PHONE]", scrubbed)
    self.assertIn("[REDACTED_SSN]", scrubbed)
    self.assertIn("[REDACTED_BEARER_TOKEN]", scrubbed)

  def test_structured_json_logger_emits_correlated_redacted_json(self) -> None:
    stream = io.StringIO()
    test_logger = logging.getLogger("meeting_copilot.test_json")
    test_logger.handlers.clear()
    test_logger.setLevel(logging.INFO)
    test_logger.propagate = False
    handler = logging.StreamHandler(stream)
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(PiiScrubbingFilter())
    test_logger.addHandler(handler)

    log_structured_event(
        test_logger,
        event_type="tool_intent",
        message="Planned recap for sam.patel@acme-example.com",
        correlation_id="corr-1234",
        tool_name="publish_meeting_recap_draft",
        planned_args={"recipients": ["sam.patel@acme-example.com"]},
    )

    output = stream.getvalue().strip()
    parsed = json.loads(output)
    self.assertEqual(parsed["event_type"], "tool_intent")
    self.assertEqual(parsed["correlation_id"], "corr-1234")
    self.assertNotIn("sam.patel@acme-example.com", output)
    self.assertIn("[REDACTED_EMAIL]", parsed["message"])


if __name__ == "__main__":
  unittest.main()
