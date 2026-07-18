"""Observability layer — OpenTelemetry tracing exported to Langfuse Cloud.
Additive and inert by default: instrumented code uses the OTel API (no-ops
until setup_observability wires the SDK), so nothing changes when disabled."""
from app.observability.otel import setup_observability

__all__ = ["setup_observability"]
