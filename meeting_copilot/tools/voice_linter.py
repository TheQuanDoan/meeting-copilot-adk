"""Deterministic linter ensuring notes sound human, concise, and traceable."""

from __future__ import annotations

import re
from typing import Any

AI_CLICHE_PHRASES: tuple[str, ...] = (
    "delve",
    "tapestry",
    "leverage synergies",
    "foster alignment",
    "holistic",
    "paramount",
    "underscore",
    "underscores",
    "streamline seamlessly",
    "in conclusion",
    "it is worth noting",
    "moving forward",
    "robust framework",
    "spearhead",
    "synergistic",
    "comprehensive overview",
    "testament to",
)

RELATIVE_DATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\btoday(?:'s)?\b", re.IGNORECASE),
    re.compile(r"\btomorrow(?:'s)?\b", re.IGNORECASE),
    re.compile(r"\byesterday(?:'s)?\b", re.IGNORECASE),
    re.compile(r"\bthis week\b", re.IGNORECASE),
    re.compile(r"\bnext week\b", re.IGNORECASE),
    re.compile(r"\blast week\b", re.IGNORECASE),
)

_CITATION_PATTERN = re.compile(
    r"(https?://\S+|\b(?:TRK-\d+|mtg-[a-z0-9-]+|note-[a-z0-9-]+|"
    r"mail-[a-z0-9-]+|chat-[a-z0-9-]+)\b)",
    re.IGNORECASE,
)


def audit_human_voice_and_traceability(draft_text: str) -> dict[str, Any]:
  """Scores meeting notes for natural human prose, explicit dates, and citations.

  Args:
    draft_text: Candidate Markdown or plain-text meeting brief/notes draft.

  Returns:
    Dictionary matching VoiceLintReport with passed flag, score (0-100),
    detected AI clichés, relative date phrases, untraceable action/decision
    bullets, and concrete rewrite suggestions.
  """
  if not draft_text or len(draft_text.strip()) < 20:
    return {
        "passed": False,
        "score": 0,
        "ai_cliches_found": [],
        "relative_date_phrases_found": [],
        "missing_traceability_lines": ["Draft text is empty or too short."],
        "suggestions": [
            "Provide a complete brief or meeting notes draft (>= 20 chars) "
            "before running the voice and traceability audit."
        ],
    }

  lower = draft_text.lower()
  cliches = [phrase for phrase in AI_CLICHE_PHRASES if phrase in lower]

  rel_dates: list[str] = []
  for pattern in RELATIVE_DATE_PATTERNS:
    for match in pattern.findall(draft_text):
      token = match.strip().lower()
      if token not in rel_dates:
        rel_dates.append(token)

  missing_citations: list[str] = []
  for raw_line in draft_text.splitlines():
    stripped = raw_line.strip()
    if not stripped.startswith(("- ", "* ")):
      continue
    if len(stripped) < 18:
      continue
    if not _CITATION_PATTERN.search(stripped):
      missing_citations.append(stripped[:120])

  score = 100
  score -= len(cliches) * 12
  score -= len(rel_dates) * 10
  score -= len(missing_citations) * 8
  score = max(0, min(100, score))

  suggestions: list[str] = []
  if cliches:
    suggestions.append(
        f"Replace AI-sounding clichés ({', '.join(cliches)}) with direct, "
        "plain-English verbs."
    )
  if rel_dates:
    suggestions.append(
        f"Replace relative dates ({', '.join(rel_dates)}) with explicit "
        "calendar dates (e.g., 2026-03-19)."
    )
  if missing_citations:
    suggestions.append(
        f"Add concrete source IDs or URLs to {len(missing_citations)} "
        "uncited bullet(s) so every claim is traceable."
    )

  passed = score >= 90 and not cliches and not rel_dates and not missing_citations
  return {
      "passed": passed,
      "score": score,
      "ai_cliches_found": cliches,
      "relative_date_phrases_found": rel_dates,
      "missing_traceability_lines": missing_citations,
      "suggestions": suggestions,
  }
