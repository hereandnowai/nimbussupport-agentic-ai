"""Wires OpenTelemetry tracing to Langfuse Cloud — the single place the SDK is
initialized. Everything else in the app just calls the OTel API, which stays a
no-op until this runs. Guarded by OBSERVABILITY_ENABLED, so it's an instant
on/off switch that changes no application behavior when off."""
import base64  # Encodes text into the format HTTP basic authentication expects.
import os  # Lets us read environment variables (settings that live outside the code).

from opentelemetry import trace  # The tracing API that the rest of the app calls.
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter  # Sends finished traces to a server over HTTP.
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # Automatically traces every incoming web request.
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor  # Automatically traces outgoing HTTP calls, e.g. to Azure OpenAI.
from opentelemetry.sdk.resources import Resource  # Describes which service the traces came from.
from opentelemetry.sdk.trace import TracerProvider  # The engine that actually creates and manages trace records.
from opentelemetry.sdk.trace.export import BatchSpanProcessor  # Groups traces and sends them in the background.
from opentelemetry.sdk.trace.sampling import ALWAYS_ON  # A policy meaning "record every single request".

from app.observability.redaction import RedactingSpanProcessor  # Our own step that strips card numbers before export.

_INITIALISED = False  # Remembers whether setup has already run, so we never do it twice.


def _enabled() -> bool:  # Checks whether observability is switched on in the environment.
    return os.getenv("OBSERVABILITY_ENABLED", "false").lower() in ("1", "true", "yes")  # Accepts several friendly ways of saying yes; off by default.


def setup_observability(app) -> None:  # Turns tracing on for the whole application.
    """Called once from main.py. No-op unless enabled and Langfuse keys exist."""
    global _INITIALISED  # Says we intend to change the module-level flag above.
    if _INITIALISED or not _enabled():  # If we've already set up, or the feature is off...
        return  # ...do nothing at all and leave the app untouched.

    public = os.getenv("LANGFUSE_PUBLIC_KEY", "")  # Reads the Langfuse public key from the environment.
    secret = os.getenv("LANGFUSE_SECRET_KEY", "")  # Reads the matching secret key.
    if not (public and secret):  # If either key is missing...
        return  # no destination configured — stay inert

    host = os.getenv("LANGFUSE_HOST", "https://us.cloud.langfuse.com").rstrip("/")  # The Langfuse address, minus any trailing slash.
    auth = base64.b64encode(f"{public}:{secret}".encode()).decode()  # Combines both keys into the encoded string HTTP basic auth needs.

    resource = Resource.create(  # Labels every trace with which service produced it.
        {  # The label values themselves.
            "service.name": os.getenv("OTEL_SERVICE_NAME", "nimbussupport-backend"),  # The service name shown in Langfuse.
            "service.version": "0.1.0",  # The version of this backend, useful for comparing releases.
        }
    )
    # 100% sampling — every request is fully recorded (demo/teaching setting).
    provider = TracerProvider(resource=resource, sampler=ALWAYS_ON)  # Creates the tracing engine with those labels and that policy.
    exporter = OTLPSpanExporter(  # Sets up the sender that ships traces to Langfuse.
        endpoint=f"{host}/api/public/otel/v1/traces",  # The exact Langfuse address that accepts trace data.
        headers={"Authorization": f"Basic {auth}"},  # Attaches our encoded credentials to every upload.
    )
    provider.add_span_processor(RedactingSpanProcessor())      # scrub first…
    provider.add_span_processor(BatchSpanProcessor(exporter))  # …then export (async, non-blocking)
    trace.set_tracer_provider(provider)  # Installs this engine globally, so the app's tracing calls stop being no-ops.

    # Auto-capture the HTTP request span and the outbound calls to Azure OpenAI.
    # Skip /api/health (noisy probe) and the per-chunk ASGI send/receive spans
    # (SSE streaming otherwise floods the trace with dozens of "http send" rows).
    FastAPIInstrumentor.instrument_app(  # Switches on automatic tracing for incoming web requests.
        app, excluded_urls="api/health", exclude_spans=["send", "receive"]  # Our app, minus the health probe and the noisy streaming chunks.
    )
    HTTPXClientInstrumentor().instrument()  # Switches on automatic tracing for outgoing calls to Azure OpenAI.

    _INITIALISED = True  # Marks setup as done so a second call returns immediately.
