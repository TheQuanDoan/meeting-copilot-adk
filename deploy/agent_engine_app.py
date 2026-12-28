"""Vertex AI Agent Engine deployment wrapper with Cloud Trace enabled."""

from __future__ import annotations

from vertexai.preview.reasoning_engines import AdkApp

from meeting_copilot.agent import root_agent

adk_app = AdkApp(
    agent=root_agent,
    enable_tracing=True,
)
