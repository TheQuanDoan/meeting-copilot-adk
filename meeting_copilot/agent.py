"""Root ADK multi-agent orchestration, compaction, session/memory wiring, and App."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.apps import App, EventsCompactionConfig, ResumabilityConfig
from google.adk.memory import InMemoryMemoryService, VertexAiMemoryBankService
from google.adk.plugins import (
    ContextFilterPlugin,
    LoggingPlugin,
    ReflectAndRetryToolPlugin,
)
from google.adk.runners import Runner
from google.adk.sessions import (
    DatabaseSessionService,
    SqliteSessionService,
    VertexAiSessionService,
)
from google.adk.tools import FunctionTool
from google.genai import types

from meeting_copilot.config import MODEL_CONFIG, RUNTIME_CONFIG
from meeting_copilot.observability.logging_config import configure_structured_logging
from meeting_copilot.observability.tracing import configure_tracing
from meeting_copilot.plugins import (
    AgentOpsPolicyPlugin,
    AsyncMemoryConsolidationPlugin,
)
from meeting_copilot.prompts import (
    CALENDAR_NOTES_GATHERER_INSTRUCTION,
    COMMS_SIGNAL_GATHERER_INSTRUCTION,
    COORDINATOR_INSTRUCTION,
    GLOBAL_CONSTITUTION,
    HUMAN_VOICE_CRITIC_INSTRUCTION,
    NOTES_DRAFTER_INSTRUCTION,
    PREP_BRIEF_SYNTHESIZER_INSTRUCTION,
    TRACKER_EXECUTOR_INSTRUCTION,
    TRACKER_STATE_GATHERER_INSTRUCTION,
)
from meeting_copilot.schemas import MeetingPrepBrief
from meeting_copilot.tools.workspace_tools import (
    approve_notes_draft,
    fetch_calendar_meeting_context,
    fetch_prior_meeting_notes,
    fetch_project_tracker_items,
    fetch_related_email_threads,
    fetch_team_chat_updates,
    lint_human_voice_and_traceability,
    propose_and_apply_tracker_updates,
    publish_meeting_recap_draft,
    requires_tracker_write_confirmation,
)

# Initialize structured JSON logging and OpenTelemetry tracing at module load.
configure_structured_logging()
configure_tracing()


def _build_generate_content_config(
    *, temperature: float = 0.2
) -> types.GenerateContentConfig:
  """Builds retry-hardened Gemini generation config with explicit safety settings."""
  return types.GenerateContentConfig(
      temperature=temperature,
      http_options=types.HttpOptions(
          retry_options=types.HttpRetryOptions(
              attempts=MODEL_CONFIG.retry_attempts,
              initial_delay=MODEL_CONFIG.retry_initial_delay_seconds,
          )
      ),
      safety_settings=[
          types.SafetySetting(
              category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
              threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
          ),
          types.SafetySetting(
              category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
              threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
          ),
          types.SafetySetting(
              category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
              threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
          ),
      ],
  )


# ---------------------------------------------------------------------------
# 1. Pre-Meeting Prep Workflow (Parallel Fan-Out -> Pro Schema Synthesis)
# ---------------------------------------------------------------------------

calendar_and_notes_gatherer = LlmAgent(
    name="calendar_and_notes_gatherer",
    model=MODEL_CONFIG.fast_model,
    description="Fetches calendar invite metadata and prior series notes.",
    instruction=CALENDAR_NOTES_GATHERER_INSTRUCTION,
    generate_content_config=_build_generate_content_config(temperature=0.1),
    tools=[fetch_calendar_meeting_context, fetch_prior_meeting_notes],
    output_key="calendar_notes_context",
)

comms_signal_gatherer = LlmAgent(
    name="comms_signal_gatherer",
    model=MODEL_CONFIG.fast_model,
    description="Fetches recent program-scoped email threads and team chat signals.",
    instruction=COMMS_SIGNAL_GATHERER_INSTRUCTION,
    generate_content_config=_build_generate_content_config(temperature=0.1),
    tools=[fetch_related_email_threads, fetch_team_chat_updates],
    output_key="comms_context",
)

tracker_state_gatherer = LlmAgent(
    name="tracker_state_gatherer",
    model=MODEL_CONFIG.fast_model,
    description="Fetches current project tracker milestones, owners, and blockers.",
    instruction=TRACKER_STATE_GATHERER_INSTRUCTION,
    generate_content_config=_build_generate_content_config(temperature=0.1),
    tools=[fetch_project_tracker_items],
    output_key="tracker_context",
)

context_gatherer_fanout = ParallelAgent(
    name="context_gatherer_fanout",
    description="Concurrently gathers calendar, prior notes, email, chat, and tracker state.",
    sub_agents=[
        calendar_and_notes_gatherer,
        comms_signal_gatherer,
        tracker_state_gatherer,
    ],
)

prep_brief_synthesizer = LlmAgent(
    name="prep_brief_synthesizer",
    model=MODEL_CONFIG.reasoning_model,
    description="Synthesizes gathered meeting context into a strict MeetingPrepBrief JSON schema.",
    instruction=PREP_BRIEF_SYNTHESIZER_INSTRUCTION,
    include_contents="none",
    generate_content_config=_build_generate_content_config(temperature=0.2),
    output_schema=MeetingPrepBrief,
    output_key="prep_brief",
)

pre_meeting_prep_pipeline = SequentialAgent(
    name="pre_meeting_prep_pipeline",
    description="Runs parallel context gathering followed by executive pre-meeting brief synthesis.",
    sub_agents=[context_gatherer_fanout, prep_brief_synthesizer],
)


# ---------------------------------------------------------------------------
# 2. Post-Meeting Follow-Up Workflow (Generator-Critic Loop -> HITL Executor)
# ---------------------------------------------------------------------------

notes_drafter = LlmAgent(
    name="notes_drafter",
    model=MODEL_CONFIG.reasoning_model,
    description="Drafts human-sounding, traceable meeting notes and candidate tracker updates.",
    instruction=NOTES_DRAFTER_INSTRUCTION,
    generate_content_config=_build_generate_content_config(temperature=0.3),
    tools=[fetch_project_tracker_items],
    output_key="draft_notes",
)

human_voice_critic = LlmAgent(
    name="human_voice_critic",
    model=MODEL_CONFIG.fast_model,
    description="Audits draft notes for AI clichés, relative dates, and missing source citations.",
    instruction=HUMAN_VOICE_CRITIC_INSTRUCTION,
    include_contents="none",
    generate_content_config=_build_generate_content_config(temperature=0.0),
    tools=[lint_human_voice_and_traceability, approve_notes_draft],
    output_key="voice_critic_feedback",
)

notes_refinement_loop = LoopAgent(
    name="notes_refinement_loop",
    description="Iteratively refines meeting notes until they sound human and pass traceability checks.",
    sub_agents=[notes_drafter, human_voice_critic],
    max_iterations=2,
)

tracker_and_recap_executor = LlmAgent(
    name="tracker_and_recap_executor",
    model=MODEL_CONFIG.fast_model,
    description="Executes human-confirmed tracker mutations and recap publication drafts.",
    instruction=TRACKER_EXECUTOR_INSTRUCTION,
    include_contents="none",
    generate_content_config=_build_generate_content_config(temperature=0.1),
    tools=[
        FunctionTool(
            func=propose_and_apply_tracker_updates,
            require_confirmation=requires_tracker_write_confirmation,
        ),
        FunctionTool(
            func=publish_meeting_recap_draft,
            require_confirmation=True,
        ),
    ],
    output_key="execution_result",
)

post_meeting_followup_pipeline = SequentialAgent(
    name="post_meeting_followup_pipeline",
    description="Refines human-sounding notes via generator-critic loop, then executes HITL-gated writes.",
    sub_agents=[notes_refinement_loop, tracker_and_recap_executor],
)


# ---------------------------------------------------------------------------
# 3. Root Coordinator & ADK App (Compaction + Resumability + Policy Plugins)
# ---------------------------------------------------------------------------

root_agent = LlmAgent(
    name="meeting_copilot_coordinator",
    model=MODEL_CONFIG.fast_model,
    description="Coordinates pre-meeting prep briefings and post-meeting notes/tracker updates.",
    global_instruction=GLOBAL_CONSTITUTION,
    instruction=COORDINATOR_INSTRUCTION,
    generate_content_config=_build_generate_content_config(temperature=0.1),
    sub_agents=[pre_meeting_prep_pipeline, post_meeting_followup_pipeline],
)


def build_plugins() -> list[Any]:
  """Builds the full AgentOps plugin stack wired into both App and Runner."""
  return [
      AgentOpsPolicyPlugin(),
      AsyncMemoryConsolidationPlugin(),
      ContextFilterPlugin(num_invocations_to_keep=8),
      ReflectAndRetryToolPlugin(
          max_retries=2, throw_exception_if_retry_exceeded=False
      ),
      LoggingPlugin(),
  ]


app = App(
    name=RUNTIME_CONFIG.app_name,
    root_agent=root_agent,
    plugins=build_plugins(),
    resumability_config=ResumabilityConfig(is_resumable=True),
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=RUNTIME_CONFIG.compaction_interval,
        overlap_size=RUNTIME_CONFIG.compaction_overlap_size,
        token_threshold=RUNTIME_CONFIG.compaction_token_threshold,
        event_retention_size=RUNTIME_CONFIG.compaction_event_retention,
    ),
)


def build_session_service() -> Any:
  """Selects persistent session backend (Vertex AI, Cloud SQL/Postgres, or SQLite)."""
  backend = RUNTIME_CONFIG.session_backend.lower()
  if backend == "vertex" and RUNTIME_CONFIG.gcp_project_id:
    return VertexAiSessionService(
        project=RUNTIME_CONFIG.gcp_project_id,
        location=RUNTIME_CONFIG.gcp_location,
        agent_engine_id=RUNTIME_CONFIG.agent_engine_id or None,
    )
  if backend == "database" and RUNTIME_CONFIG.session_db_url:
    return DatabaseSessionService(db_url=RUNTIME_CONFIG.session_db_url)
  return SqliteSessionService(db_path=RUNTIME_CONFIG.sqlite_db_path)


def build_memory_service() -> Any:
  """Selects Vertex AI Memory Bank in production or local memory service in dev."""
  if (
      RUNTIME_CONFIG.session_backend.lower() == "vertex"
      and RUNTIME_CONFIG.gcp_project_id
      and RUNTIME_CONFIG.agent_engine_id
  ):
    return VertexAiMemoryBankService(
        project=RUNTIME_CONFIG.gcp_project_id,
        location=RUNTIME_CONFIG.gcp_location,
        agent_engine_id=RUNTIME_CONFIG.agent_engine_id,
    )
  return InMemoryMemoryService()


def build_runner() -> Runner:
  """Creates a production-wired ADK Runner with persistent sessions and async memory."""
  return Runner(
      app=app,
      session_service=build_session_service(),
      memory_service=build_memory_service(),
  )
