# Meeting Prep & Follow-Up Copilot (`meeting-copilot-adk`)

A production-structured **Google ADK (Agent Development Kit)** multi-agent system built for program managers and delivery leads to prepare for upcoming syncs and convert post-meeting notes into clear, traceable, human-sounding notes and confirmed tracker updates.

## Problem & Solution

Preparing for recurring program syncs and cleaning up post-meeting follow-ups requires scanning calendars, prior notes, emails, team chats, and project trackers—and standard LLM summaries often sound robotic, invent dates, or silently overwrite trackers.

**Meeting Prep & Follow-Up Copilot** solves both halves in one resumable ADK application:
1. **Pre-Meeting Prep Mode (`pre_meeting_prep_pipeline`):** Concurrently gathers calendar invite context, prior series notes, email threads, team chat updates, and live tracker rows (`ParallelAgent`), then synthesizes a strict schema-validated `MeetingPrepBrief` (`gemini-2.5-pro`) covering what changed, open action items, watch points, and concrete topics to bring up—every item linked to a source ID/URL.
2. **Post-Meeting Follow-Up Mode (`post_meeting_followup_pipeline`):** Drafts plain-English, traceable notes and proposed tracker updates, runs a **Generator–Critic `LoopAgent`** backed by a deterministic anti-AI-slop & explicit-date linter (`lint_human_voice_and_traceability`), and pauses at **code-enforced Human-in-the-Loop (HITL) confirmation gates** before applying tracker updates or saving/publishing recaps.

## Architecture

```mermaid
flowchart LR
  User["User Request"] --> Policy["AgentOpsPolicyPlugin<br/>(Injection Guard + PII Redaction + Intent/Outcome Logs)"]
  Policy --> Coord["meeting_copilot_coordinator (Flash)"]
  Coord -- "Pre-Meeting Prep" --> FanOut["context_gatherer_fanout (ParallelAgent)"]
  FanOut --> Cal["calendar_and_notes_gatherer (Flash)"]
  FanOut --> Comms["comms_signal_gatherer (Flash)"]
  FanOut --> Trk["tracker_state_gatherer (Flash)"]
  Cal --> Synth["prep_brief_synthesizer (Pro + MeetingPrepBrief schema)"]
  Comms --> Synth
  Trk --> Synth
  Coord -- "Post-Meeting Follow-Up" --> Loop["notes_refinement_loop (LoopAgent)"]
  Loop --> Draft["notes_drafter (Pro)"]
  Draft --> Critic["human_voice_critic (Flash + Voice Linter)"]
  Critic -- "Revise" --> Draft
  Critic -- "Approved (escalate)" --> Exec["tracker_and_recap_executor (Flash)"]
  Exec --> HITL1["propose_and_apply_tracker_updates (HITL Gate)"]
  Exec --> HITL2["publish_meeting_recap_draft (HITL Gate)"]
  Coord -. "after_agent_callback" .-> AsyncMem["AsyncMemoryConsolidationPlugin<br/>(PII Scrub + asyncio.create_task)"]
```

## AgentOps Design Highlights

| Pillar | Implementation |
| :--- | :--- |
| **Tool & Interface Design** | 9 descriptive `verb_object` tools (`meeting_copilot/tools/workspace_tools.py`), full Google-style docstrings, strict Pydantic v2 schemas (`meeting_copilot/schemas.py`), structured guided error recovery + `ReflectAndRetryToolPlugin`. |
| **Context & Memory** | Constitution & state-templated prompts (`meeting_copilot/prompts.py`), `EventsCompactionConfig` + `ContextFilterPlugin` + `include_contents="none"`, persistent `VertexAiSessionService` / `DatabaseSessionService` / `SqliteSessionService`, and non-blocking `asyncio.create_task` memory consolidation (`AsyncMemoryConsolidationPlugin`). |
| **Orchestration & Logic** | Coordinator + `ParallelAgent` + `SequentialAgent` + `LoopAgent`, config-driven Flash/Pro routing (`meeting_copilot/config.py`), `AgentOpsPolicyPlugin` guardrails + Gemini safety settings, and code-enforced HITL `FunctionTool(..., require_confirmation=...)`. |
| **Observability & Tracing** | Structured JSON logging + `LoggingPlugin`, correlated `tool_intent` / `tool_outcome` / `tool_error` events, OpenTelemetry + `CloudTraceSpanExporter` + `AdkApp(enable_tracing=True)`, and Cloud DLP + regex PII redaction across logs, prompts, and memory. |
| **Infrastructure & CI/CD** | Golden evaluation dataset (`eval/meeting_copilot.evalset.json` + `eval/test_config.json` + `eval/run_eval.py`), Terraform IaC (`terraform/`), Dockerfile, Cloud Build (`cloudbuild.yaml`), GitHub Actions CI, and Secret Manager integration (`meeting_copilot/security/secrets.py`). |

## Quick Start

```bash
cp .env.example .env
pip install -e ".[dev]"

# Run offline unit & golden regression tests
make test

# Launch ADK Web UI with Cloud Trace enabled
make web

# Run ADK golden evaluation suite against thresholds
make eval
```

## Deployment (Cloud Run & Vertex AI Agent Engine)

Provision GCP APIs, least-privilege IAM, Secret Manager secrets, Cloud SQL Postgres, GCS bucket, and Cloud Run via Terraform:

```bash
cd terraform
terraform init
terraform apply -var="project_id=$GOOGLE_CLOUD_PROJECT" -var="container_image=$IMAGE_URI"
```

Or deploy directly via ADK CLI / Agent Engine:

```bash
# Deploy to Vertex AI Agent Engine with Cloud Trace
make deploy-agent-engine

# Deploy FastAPI server to Cloud Run with Secret Manager bindings
make deploy-cloud-run
```
