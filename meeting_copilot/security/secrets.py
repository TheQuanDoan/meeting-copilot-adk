"""Secret injection via Google Cloud Secret Manager with env fallback for dev."""

from __future__ import annotations

import os

from meeting_copilot.config import RUNTIME_CONFIG


def fetch_secret_value(
    secret_name: str,
    *,
    env_var_fallback: str | None = None,
    version: str = "latest",
) -> str:
  """Retrieves a secret from Google Cloud Secret Manager or environment variable.

  Never hardcode API keys or credentials in source code. In production on Cloud
  Run or Vertex AI Agent Engine, secrets are mounted via Secret Manager or
  accessed via Application Default Credentials (ADC).

  Args:
    secret_name: Secret Manager secret ID (e.g., 'meeting-copilot-gemini-key').
    env_var_fallback: Optional environment variable name for local development.
    version: Secret version identifier, defaulting to 'latest'.

  Returns:
    The secret string value, or an empty string when using ADC without an API key.
  """
  if env_var_fallback:
    env_value = os.environ.get(env_var_fallback, "").strip()
    if env_value:
      return env_value

  project_id = RUNTIME_CONFIG.gcp_project_id
  if not project_id:
    return ""

  try:
    from google.cloud import secretmanager  # type: ignore[import-not-found]

    client = secretmanager.SecretManagerServiceClient()
    resource_name = (
        f"projects/{project_id}/secrets/{secret_name}/versions/{version}"
    )
    response = client.access_secret_version(request={"name": resource_name})
    return response.payload.data.decode("utf-8").strip()
  except Exception:
    return ""
