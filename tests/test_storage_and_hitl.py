"""Unit tests for persistent SQLite storage, tracker mutations, and HITL rules."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from meeting_copilot.storage.store import MeetingCopilotStore


class StoragePersistenceTests(unittest.TestCase):
  """Verifies synthetic seeding, lookups, and durable SQLite mutations."""

  def setUp(self) -> None:
    self._tmpdir = tempfile.TemporaryDirectory()
    self._db_path = str(Path(self._tmpdir.name) / "test_copilot.db")
    self._store = MeetingCopilotStore(db_path=self._db_path)

  def tearDown(self) -> None:
    self._tmpdir.cleanup()

  def test_meeting_series_and_comms_lookup(self) -> None:
    meeting = self._store.find_meeting("Atlas Launch")
    self.assertIsNotNone(meeting)
    assert meeting is not None
    self.assertEqual(meeting["meeting_id"], "mtg-atlas-sync-2026-03-19")
    notes = self._store.get_prior_notes(meeting["series_id"])
    self.assertEqual(len(notes), 1)
    emails = self._store.get_emails("Atlas Launch", since_date="2026-03-17")
    self.assertEqual(len(emails), 2)
    chats = self._store.get_chat_updates("Atlas Launch", since_date="2026-03-18")
    self.assertEqual(len(chats), 2)

  def test_tracker_upsert_persists_across_store_instances(self) -> None:
    applied = self._store.upsert_tracker_items(
        "Atlas Launch",
        [
            {
                "item_id": "TRK-101",
                "title": "Complete API gateway staging load tests",
                "owner": "Sam Patel",
                "due_date": "2026-03-17",
                "new_status": "Complete",
                "priority": "High",
                "rationale": "Passed at 99.96% success rate (mail-atlas-901).",
                "source_id": "mail-atlas-901",
            }
        ],
    )
    self.assertEqual(len(applied), 1)

    reopened = MeetingCopilotStore(db_path=self._db_path)
    completed = reopened.get_tracker_items(
        "Atlas Launch", status_filter="Complete"
    )
    self.assertEqual(len(completed), 1)
    self.assertEqual(completed[0]["item_id"], "TRK-101")

  def test_recap_draft_persists_with_id(self) -> None:
    recap_id = self._store.save_recap_draft(
        meeting_id="mtg-atlas-sync-2026-03-19",
        channel="email_draft",
        recipients=["sam.patel@acme-example.com"],
        subject="Atlas Launch Sync Notes — 2026-03-19",
        body_markdown="- TRK-101 marked Complete (mail-atlas-901).",
    )
    self.assertGreater(recap_id, 0)


if __name__ == "__main__":
  unittest.main()
