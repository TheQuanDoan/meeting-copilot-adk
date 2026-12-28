"""Persistent SQLite data store for meetings, comms, trackers, and style memory."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from meeting_copilot.config import RUNTIME_CONFIG
from meeting_copilot.storage.seed_data import (
    SYNTHETIC_CHAT_UPDATES,
    SYNTHETIC_EMAILS,
    SYNTHETIC_MEETINGS,
    SYNTHETIC_PRIOR_NOTES,
    SYNTHETIC_TRACKER_ITEMS,
)


class MeetingCopilotStore:
  """SQLite-backed store keeping tracker items, recaps, and style prefs durable."""

  def __init__(self, db_path: str | None = None) -> None:
    resolved = db_path or RUNTIME_CONFIG.sqlite_db_path
    self._db_path = resolved
    if resolved != ":memory:":
      Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    self._init_schema()
    self._seed_if_empty()

  def _connect(self) -> sqlite3.Connection:
    conn = sqlite3.connect(self._db_path)
    conn.row_factory = sqlite3.Row
    return conn

  def _init_schema(self) -> None:
    with self._connect() as conn:
      conn.executescript(
          """
          CREATE TABLE IF NOT EXISTS meetings (
            meeting_id TEXT PRIMARY KEY,
            series_id TEXT NOT NULL,
            program_name TEXT NOT NULL,
            title TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            start_time_utc TEXT NOT NULL,
            organizer TEXT NOT NULL,
            attendees_json TEXT NOT NULL,
            agenda TEXT NOT NULL,
            url TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS prior_notes (
            note_id TEXT PRIMARY KEY,
            series_id TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            summary TEXT NOT NULL,
            open_commitments_json TEXT NOT NULL,
            url TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS emails (
            thread_id TEXT PRIMARY KEY,
            program_name TEXT NOT NULL,
            sent_date TEXT NOT NULL,
            sender TEXT NOT NULL,
            subject TEXT NOT NULL,
            snippet TEXT NOT NULL,
            url TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS chat_updates (
            message_id TEXT PRIMARY KEY,
            program_name TEXT NOT NULL,
            sent_date TEXT NOT NULL,
            channel TEXT NOT NULL,
            sender TEXT NOT NULL,
            text TEXT NOT NULL,
            url TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS tracker_items (
            item_id TEXT PRIMARY KEY,
            program_name TEXT NOT NULL,
            title TEXT NOT NULL,
            owner TEXT NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL,
            priority TEXT NOT NULL,
            latest_note TEXT NOT NULL,
            source_id TEXT NOT NULL,
            url TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS recap_drafts (
            recap_id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            recipients_json TEXT NOT NULL,
            subject TEXT NOT NULL,
            body_markdown TEXT NOT NULL,
            created_at TEXT NOT NULL
          );

          CREATE TABLE IF NOT EXISTS style_preferences (
            pref_key TEXT PRIMARY KEY,
            pref_value TEXT NOT NULL,
            updated_at TEXT NOT NULL
          );
          """
      )

  def _seed_if_empty(self) -> None:
    with self._connect() as conn:
      count = conn.execute("SELECT COUNT(*) FROM meetings").fetchone()[0]
      if count > 0:
        return
      now = datetime.now(timezone.utc).isoformat()
      for m in SYNTHETIC_MEETINGS:
        conn.execute(
            """
            INSERT INTO meetings
            (meeting_id, series_id, program_name, title, meeting_date,
             start_time_utc, organizer, attendees_json, agenda, url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                m["meeting_id"],
                m["series_id"],
                m["program_name"],
                m["title"],
                m["meeting_date"],
                m["start_time_utc"],
                m["organizer"],
                json.dumps(m["attendees"]),
                m["agenda"],
                m["url"],
            ),
        )
      for n in SYNTHETIC_PRIOR_NOTES:
        conn.execute(
            """
            INSERT INTO prior_notes
            (note_id, series_id, meeting_date, summary, open_commitments_json, url)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                n["note_id"],
                n["series_id"],
                n["meeting_date"],
                n["summary"],
                json.dumps(n["open_commitments"]),
                n["url"],
            ),
        )
      for e in SYNTHETIC_EMAILS:
        conn.execute(
            """
            INSERT INTO emails
            (thread_id, program_name, sent_date, sender, subject, snippet, url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                e["thread_id"],
                e["program_name"],
                e["sent_date"],
                e["sender"],
                e["subject"],
                e["snippet"],
                e["url"],
            ),
        )
      for c in SYNTHETIC_CHAT_UPDATES:
        conn.execute(
            """
            INSERT INTO chat_updates
            (message_id, program_name, sent_date, channel, sender, text, url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c["message_id"],
                c["program_name"],
                c["sent_date"],
                c["channel"],
                c["sender"],
                c["text"],
                c["url"],
            ),
        )
      for t in SYNTHETIC_TRACKER_ITEMS:
        conn.execute(
            """
            INSERT INTO tracker_items
            (item_id, program_name, title, owner, due_date, status, priority,
             latest_note, source_id, url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t["item_id"],
                t["program_name"],
                t["title"],
                t["owner"],
                t["due_date"],
                t["status"],
                t["priority"],
                t["latest_note"],
                t["source_id"],
                t["url"],
                now,
            ),
        )

  def find_meeting(self, query: str) -> dict[str, Any] | None:
    """Looks up a meeting by exact ID or case-insensitive title/program match."""
    q = query.strip()
    if not q:
      return None
    with self._connect() as conn:
      row = conn.execute(
          """
          SELECT * FROM meetings
          WHERE LOWER(meeting_id) = LOWER(?)
             OR LOWER(title) LIKE LOWER(?)
             OR LOWER(program_name) LIKE LOWER(?)
          ORDER BY meeting_date ASC
          LIMIT 1
          """,
          (q, f"%{q}%", f"%{q}%"),
      ).fetchone()
    if row is None:
      return None
    data = dict(row)
    data["attendees"] = json.loads(data.pop("attendees_json"))
    return data

  def list_meeting_ids(self) -> list[str]:
    """Returns all known meeting IDs for guided error recovery."""
    with self._connect() as conn:
      rows = conn.execute(
          "SELECT meeting_id, title FROM meetings ORDER BY meeting_date ASC"
      ).fetchall()
    return [f"{r['meeting_id']} ({r['title']})" for r in rows]

  def get_prior_notes(
      self, series_id: str, limit: int = 3
  ) -> list[dict[str, Any]]:
    """Retrieves recent notes for a recurring meeting series."""
    with self._connect() as conn:
      rows = conn.execute(
          """
          SELECT * FROM prior_notes
          WHERE LOWER(series_id) = LOWER(?)
          ORDER BY meeting_date DESC
          LIMIT ?
          """,
          (series_id.strip(), max(1, min(limit, 10))),
      ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
      d = dict(row)
      d["open_commitments"] = json.loads(d.pop("open_commitments_json"))
      results.append(d)
    return results

  def get_emails(
      self, program_name: str, since_date: str = ""
  ) -> list[dict[str, Any]]:
    """Retrieves program-scoped email threads on or after since_date."""
    with self._connect() as conn:
      if since_date:
        rows = conn.execute(
            """
            SELECT * FROM emails
            WHERE LOWER(program_name) LIKE LOWER(?)
              AND sent_date >= ?
            ORDER BY sent_date DESC
            """,
            (f"%{program_name.strip()}%", since_date),
        ).fetchall()
      else:
        rows = conn.execute(
            """
            SELECT * FROM emails
            WHERE LOWER(program_name) LIKE LOWER(?)
            ORDER BY sent_date DESC
            """,
            (f"%{program_name.strip()}%",),
        ).fetchall()
    return [dict(r) for r in rows]

  def get_chat_updates(
      self, program_name: str, since_date: str = ""
  ) -> list[dict[str, Any]]:
    """Retrieves program-scoped team chat updates on or after since_date."""
    with self._connect() as conn:
      if since_date:
        rows = conn.execute(
            """
            SELECT * FROM chat_updates
            WHERE LOWER(program_name) LIKE LOWER(?)
              AND sent_date >= ?
            ORDER BY sent_date DESC
            """,
            (f"%{program_name.strip()}%", since_date),
        ).fetchall()
      else:
        rows = conn.execute(
            """
            SELECT * FROM chat_updates
            WHERE LOWER(program_name) LIKE LOWER(?)
            ORDER BY sent_date DESC
            """,
            (f"%{program_name.strip()}%",),
        ).fetchall()
    return [dict(r) for r in rows]

  def get_tracker_items(
      self, program_name: str, status_filter: str = ""
  ) -> list[dict[str, Any]]:
    """Retrieves current tracker items for a program."""
    with self._connect() as conn:
      if status_filter:
        rows = conn.execute(
            """
            SELECT * FROM tracker_items
            WHERE LOWER(program_name) LIKE LOWER(?)
              AND LOWER(status) = LOWER(?)
            ORDER BY due_date ASC
            """,
            (f"%{program_name.strip()}%", status_filter.strip()),
        ).fetchall()
      else:
        rows = conn.execute(
            """
            SELECT * FROM tracker_items
            WHERE LOWER(program_name) LIKE LOWER(?)
            ORDER BY due_date ASC
            """,
            (f"%{program_name.strip()}%",),
        ).fetchall()
    return [dict(r) for r in rows]

  def upsert_tracker_items(
      self, program_name: str, mutations: list[dict[str, Any]]
  ) -> list[dict[str, Any]]:
    """Persists approved tracker item updates into SQLite."""
    now = datetime.now(timezone.utc).isoformat()
    applied: list[dict[str, Any]] = []
    with self._connect() as conn:
      for mut in mutations:
        item_id = mut["item_id"]
        url = (
            f"https://sheets.acme-example.com/trackers/"
            f"{program_name.lower().replace(' ', '-')}#{item_id}"
        )
        conn.execute(
            """
            INSERT INTO tracker_items
            (item_id, program_name, title, owner, due_date, status, priority,
             latest_note, source_id, url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
              title = excluded.title,
              owner = excluded.owner,
              due_date = excluded.due_date,
              status = excluded.status,
              priority = excluded.priority,
              latest_note = excluded.latest_note,
              source_id = excluded.source_id,
              updated_at = excluded.updated_at
            """,
            (
                item_id,
                program_name,
                mut["title"],
                mut["owner"],
                mut["due_date"],
                mut["new_status"],
                mut.get("priority", "Medium"),
                mut["rationale"],
                mut["source_id"],
                url,
                now,
            ),
        )
        applied.append({
            "item_id": item_id,
            "new_status": mut["new_status"],
            "owner": mut["owner"],
            "due_date": mut["due_date"],
            "url": url,
        })
    return applied

  def save_recap_draft(
      self,
      *,
      meeting_id: str,
      channel: str,
      recipients: list[str],
      subject: str,
      body_markdown: str,
  ) -> int:
    """Persists an approved meeting recap draft and returns its record ID."""
    now = datetime.now(timezone.utc).isoformat()
    with self._connect() as conn:
      cursor = conn.execute(
          """
          INSERT INTO recap_drafts
          (meeting_id, channel, recipients_json, subject, body_markdown, created_at)
          VALUES (?, ?, ?, ?, ?, ?)
          """,
          (
              meeting_id,
              channel,
              json.dumps(recipients),
              subject,
              body_markdown,
              now,
          ),
      )
      return int(cursor.lastrowid or 0)


_DEFAULT_STORE: MeetingCopilotStore | None = None


def get_store() -> MeetingCopilotStore:
  """Returns the process-wide SQLite store instance."""
  global _DEFAULT_STORE
  if _DEFAULT_STORE is None:
    _DEFAULT_STORE = MeetingCopilotStore()
  return _DEFAULT_STORE
