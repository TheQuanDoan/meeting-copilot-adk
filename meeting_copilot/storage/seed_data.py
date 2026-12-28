"""Synthetic, clean-room sample dataset for local development and evaluation.

Contains zero real company, customer, or personal data.
"""

from __future__ import annotations

from typing import Any

SYNTHETIC_MEETINGS: list[dict[str, Any]] = [
    {
        "meeting_id": "mtg-atlas-sync-2026-03-19",
        "series_id": "series-atlas-weekly",
        "program_name": "Atlas Launch",
        "title": "Atlas Launch — Weekly Delivery Sync",
        "meeting_date": "2026-03-19",
        "start_time_utc": "2026-03-19T16:00:00Z",
        "organizer": "jordan.taylor@acme-example.com",
        "attendees": [
            "jordan.taylor@acme-example.com",
            "sam.patel@acme-example.com",
            "casey.lin@acme-example.com",
            "riley.brooks@northstar-demo.org",
        ],
        "agenda": (
            "1. Review API staging readiness (TRK-101)\n"
            "2. Confirm partner data export cutoff date (TRK-102)\n"
            "3. Sign off on rollout checklist owners (TRK-104)"
        ),
        "url": "https://calendar.acme-example.com/events/mtg-atlas-sync-2026-03-19",
    },
    {
        "meeting_id": "mtg-atlas-exec-2026-03-20",
        "series_id": "series-atlas-steering",
        "program_name": "Atlas Launch",
        "title": "Atlas Launch — Executive Steering Review",
        "meeting_date": "2026-03-20",
        "start_time_utc": "2026-03-20T18:00:00Z",
        "organizer": "jordan.taylor@acme-example.com",
        "attendees": [
            "jordan.taylor@acme-example.com",
            "morgan.chen@acme-example.com",
            "riley.brooks@northstar-demo.org",
        ],
        "agenda": "Confirm Q1 pilot launch readiness gate and staffing contingency.",
        "url": "https://calendar.acme-example.com/events/mtg-atlas-exec-2026-03-20",
    },
]

SYNTHETIC_PRIOR_NOTES: list[dict[str, Any]] = [
    {
        "note_id": "note-atlas-2026-03-12",
        "series_id": "series-atlas-weekly",
        "meeting_date": "2026-03-12",
        "summary": (
            "Agreed to freeze schema changes on 2026-03-13. Sam Patel committed to "
            "completing staging load tests by 2026-03-17 (TRK-101). Riley Brooks "
            "flagged that Northstar security review for the CSV export pipeline "
            "needed one extra sign-off (TRK-102)."
        ),
        "open_commitments": [
            "Sam Patel: Complete staging load tests for API gateway by 2026-03-17 (TRK-101)",
            "Riley Brooks: Obtain Northstar security sign-off on CSV export by 2026-03-18 (TRK-102)",
            "Casey Lin: Publish rollback runbook draft by 2026-03-18 (TRK-104)",
        ],
        "url": "https://docs.acme-example.com/notes/note-atlas-2026-03-12",
    },
]

SYNTHETIC_EMAILS: list[dict[str, Any]] = [
    {
        "thread_id": "mail-atlas-901",
        "program_name": "Atlas Launch",
        "sent_date": "2026-03-17",
        "sender": "sam.patel@acme-example.com",
        "subject": "Re: Atlas staging load test results",
        "snippet": (
            "Staging load test finished at 99.96% success rate with p95 latency at "
            "185ms. TRK-101 is ready to mark Complete. One caveat: batch webhook "
            "retries spiked when concurrency exceeded 400 req/s."
        ),
        "url": "https://mail.acme-example.com/threads/mail-atlas-901",
    },
    {
        "thread_id": "mail-atlas-902",
        "program_name": "Atlas Launch",
        "sent_date": "2026-03-18",
        "sender": "riley.brooks@northstar-demo.org",
        "subject": "Northstar CSV export security sign-off timing",
        "snippet": (
            "Security architecture review moved to 2026-03-23 due to reviewer OOO. "
            "That pushes TRK-102 target completion from 2026-03-18 to 2026-03-24 "
            "unless we split pilot ingestion into two phases."
        ),
        "url": "https://mail.acme-example.com/threads/mail-atlas-902",
    },
]

SYNTHETIC_CHAT_UPDATES: list[dict[str, Any]] = [
    {
        "message_id": "chat-atlas-401",
        "program_name": "Atlas Launch",
        "sent_date": "2026-03-18",
        "channel": "atlas-launch-warroom",
        "sender": "casey.lin@acme-example.com",
        "text": (
            "Rollback runbook draft is posted for review (TRK-104), still need "
            "an on-call secondary owner assigned before the 2026-03-25 launch gate."
        ),
        "url": "https://chat.acme-example.com/rooms/atlas-launch-warroom/chat-atlas-401",
    },
    {
        "message_id": "chat-atlas-402",
        "program_name": "Atlas Launch",
        "sent_date": "2026-03-18",
        "channel": "atlas-launch-warroom",
        "sender": "jordan.taylor@acme-example.com",
        "text": (
            "Heads-up: Morgan asked whether the TRK-102 slip affects our 2026-03-25 "
            "pilot go-live date. Let's align on a phased fallback option in the "
            "2026-03-19 sync before steering."
        ),
        "url": "https://chat.acme-example.com/rooms/atlas-launch-warroom/chat-atlas-402",
    },
]

SYNTHETIC_TRACKER_ITEMS: list[dict[str, Any]] = [
    {
        "item_id": "TRK-101",
        "program_name": "Atlas Launch",
        "title": "Complete API gateway staging load tests",
        "owner": "Sam Patel",
        "due_date": "2026-03-17",
        "status": "Open",
        "priority": "High",
        "latest_note": "Load test scheduled for 2026-03-16.",
        "source_id": "trk-sheet-atlas",
        "url": "https://sheets.acme-example.com/trackers/atlas#TRK-101",
    },
    {
        "item_id": "TRK-102",
        "program_name": "Atlas Launch",
        "title": "Obtain partner security sign-off on CSV export pipeline",
        "owner": "Riley Brooks",
        "due_date": "2026-03-18",
        "status": "At Risk",
        "priority": "High",
        "latest_note": "Waiting on security reviewer slot.",
        "source_id": "trk-sheet-atlas",
        "url": "https://sheets.acme-example.com/trackers/atlas#TRK-102",
    },
    {
        "item_id": "TRK-104",
        "program_name": "Atlas Launch",
        "title": "Finalize rollback runbook and assign on-call owners",
        "owner": "Casey Lin",
        "due_date": "2026-03-18",
        "status": "On Track",
        "priority": "Medium",
        "latest_note": "Draft in progress; secondary on-call owner TBD.",
        "source_id": "trk-sheet-atlas",
        "url": "https://sheets.acme-example.com/trackers/atlas#TRK-104",
    },
]
