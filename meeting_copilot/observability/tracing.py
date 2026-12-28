"""Distributed tracing setup with OpenTelemetry and Google Cloud Trace export."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from meeting_copilot.config import RUNTIME_CONFIG

_TRACER: Any = None


class _NoOpSpan:
  """Fallback context manager if OpenTelemetry SDK is absent in minimal tests."""

  def set_attribute(self, key: str, value: Any) -> None:
    del key, value

  def record_exception(self, exc: BaseException) -> None:
    del exc


def configure_tracing(
    *,
    service_name: str = "meeting-copilot-adk",
    enable_cloud_trace: bool | None = None,
) -> Any:
  """Configures OpenTelemetry TracerProvider with CloudTraceSpanExporter."""
  global _TRACER
  if _TRACER is not None:
    return _TRACER

  try:
    from opentelemetry import trace  # type: ignore[import-not-found]
    from opentelemetry.sdk.resources import Resource  # type: ignore[import-not-found]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-not-found]
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore[import-not-found]

    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name})
    )
    use_cloud = (
        RUNTIME_CONFIG.enable_cloud_trace
        if enable_cloud_trace is None
        else enable_cloud_trace
    )
    if use_cloud and RUNTIME_CONFIG.gcp_project_id:
      try:
        from opentelemetry.exporter.cloud_trace import (  # type: ignore[import-not-found]
            CloudTraceSpanExporter,
        )

        exporter = CloudTraceSpanExporter(
            project_id=RUNTIME_CONFIG.gcp_project_id
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
      except Exception:
        pass

    trace.set_tracer_provider(provider)
    _TRACER = trace.get_tracer(service_name)
  except ImportError:
    _TRACER = None

  return _TRACER


@contextmanager
def traced_span(name: str, **attributes: Any) -> Iterator[Any]:
  """Creates a linked OpenTelemetry span around tool and connector execution."""
  tracer = _TRACER or configure_tracing()
  if tracer is None:
    yield _NoOpSpan()
    return

  with tracer.start_as_current_span(name) as span:
    for key, value in attributes.items():
      if value is not None:
        span.set_attribute(f"meeting_copilot.{key}", str(value))
    yield span
