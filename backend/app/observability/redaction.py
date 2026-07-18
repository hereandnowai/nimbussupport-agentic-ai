"""Defense-in-depth: scrub anything card-number-like from span attributes
before they leave the process — on top of the guardrail that already blocks
card data at the tool boundary. Runs as a span processor in the pipeline."""
import re
from opentelemetry.sdk.trace import SpanProcessor

# 13–19 digits, optionally split by spaces/dashes (Visa/MC/Amex-ish).
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")


class RedactingSpanProcessor(SpanProcessor):
    def on_start(self, span, parent_context=None) -> None:  # noqa: D401
        pass

    def on_end(self, span) -> None:
        try:
            attrs = getattr(span, "_attributes", None)
            if not attrs:
                return
            for key, value in list(attrs.items()):
                if isinstance(value, str) and _CARD.search(value):
                    attrs[key] = _CARD.sub("[REDACTED]", value)
        except Exception:
            # Telemetry must never break the app — swallow anything unexpected.
            pass

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
