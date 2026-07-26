"""Defense-in-depth: scrub anything card-number-like from span attributes
before they leave the process — on top of the guardrail that already blocks
card data at the tool boundary. Runs as a span processor in the pipeline."""
import re  # Python's pattern-matching tool for finding text that fits a shape.
from opentelemetry.sdk.trace import SpanProcessor  # The base class for anything that inspects traces on their way out.

# 13–19 digits, optionally split by spaces/dashes (Visa/MC/Amex-ish).
#
# ---------------------------------------------------------------------------
# THE PATTERN, ONE PIECE AT A TIME:  r"\b(?:\d[ -]?){13,19}\b"
# ---------------------------------------------------------------------------
#   r"..."    The `r` means "raw" — keep the text exactly as typed. Without it,
#             Python would try to give backslashes its own special meaning
#             (e.g. \n = new line). Patterns are almost always written with `r`.
#
#   \b        "Word boundary" — the invisible edge where letters/digits stop and
#             something else begins (a space, a comma, the start of the line).
#             It matches a POSITION, not a character. It says "the number must
#             start here", so `abc4111111111111111` is NOT treated as a card.
#
#   (         Start of a group: "treat everything up to the `)` as ONE unit."
#             We need this because later we say "repeat this 13 to 19 times",
#             and we must be clear about WHAT gets repeated.
#
#   ?:        "Group it, but don't bother remembering what it matched."
#             A plain group also saves its text for you to look at later; we
#             never look, and saving costs a little time. Read `(?:` as simply
#             "start of a plain group."
#
#   \d        Exactly ONE digit: 0 1 2 3 4 5 6 7 8 9. Not two. Not any. One.
#
#   [ -]      Square brackets mean "pick any ONE character from this list."
#             The list holds two things: a space, and a dash.
#             Careful: a dash inside brackets usually means a range (`[a-z]` =
#             "a through z"), but here the dash is LAST, so it has nothing to
#             make a range with and just means a literal dash. Putting it last
#             is the standard trick for including a dash safely.
#             Why allow these? People write `4111 1111 1111 1111` and
#             `4111-1111-1111-1111`, not only one long blob of digits.
#
#   ?         Applies to the thing right before it: "zero or one of these."
#             So `[ -]?` means the space/dash MIGHT be there, or might not.
#             This is what lets `4111111111111111` match just as well.
#
#   )         End of the group. The unit is now:
#             "one digit, optionally followed by one space or dash."
#
#   {13,19}   Curly braces mean "how many times." At least 13, at most 19.
#             Those numbers aren't arbitrary: real cards are 13–19 digits —
#             Visa 13 or 16, Mastercard 16, Amex 15, some newer cards 19.
#             It counts REPEATS OF THE GROUP, and each repeat holds exactly one
#             digit, so it does come out to 13–19 digits with separators allowed
#             in between. It is also "greedy": it grabs the longest run it can.
#
#   \b        The closing fence. The digits must END at a clean edge too, so
#             `4111111111111111abc` does not count.
#
#   As one sentence: "Starting at a clean edge, find 13 to 19 digits in a row,
#   where each digit may be followed by a single space or dash, and the whole
#   thing must end at a clean edge as well."
#
# ---------------------------------------------------------------------------
# WALKING THROUGH A REAL STRING:  "my card is 4111 1111 1111 1111 thanks"
# ---------------------------------------------------------------------------
#   \b        Skips along until it finds an edge — lands right before the `4`.
#   \d        Takes `4`.
#   [ -]?     Looks for a space or dash. Next is `1`, so it takes nothing.
#             That's fine — this part is optional.
#   repeat    Takes `1`, `1`, `1` the same way.
#   [ -]?     After the 4th `1` there IS a space — takes it.
#   repeat    Keeps going digit by digit, swallowing each space it meets.
#   [ -]?     After the LAST `1` there is another space — being greedy, it
#             takes that one too. (See the note below; this is worth knowing.)
#   count     16 digits collected — inside the 13–19 window. OK.
#   \b        We are now sitting between that space and the `t` of `thanks`,
#             which is a clean edge. OK.
#   RESULT    Match found — and note it is "4111 1111 1111 1111 " WITH the
#             trailing space, because the last optional `[ -]?` grabbed it.
#             So the .sub() call below turns the sentence into
#             "my card is [REDACTED]thanks" — the space is eaten along with
#             the digits. Harmless for redaction, but a good reminder that
#             "optional and greedy" means "take it if it's there."
# ---------------------------------------------------------------------------
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")  # Prepares the card-number pattern once, so matching is fast.


class RedactingSpanProcessor(SpanProcessor):  # A trace step that erases card numbers before they're sent anywhere.
    def on_start(self, span, parent_context=None) -> None:  # Called when a trace record begins.  # noqa: D401
        pass  # Nothing to do at the start; we only clean up at the end.

    def on_end(self, span) -> None:  # Called when a trace record finishes, just before it's exported.
        try:  # Wrap everything, because monitoring must never crash the app.
            attrs = getattr(span, "_attributes", None)  # Grabs the record's stored key/value details.
            if not attrs:  # If there are no details to inspect...
                return  # ...there's nothing to clean.
            for key, value in list(attrs.items()):  # Look at every detail (on a copy, since we edit as we go).
                if isinstance(value, str) and _CARD.search(value):  # If it's text and looks like it contains a card number...
                    attrs[key] = _CARD.sub("[REDACTED]", value)  # ...replace the digits with a placeholder.
        except Exception:  # If anything at all goes wrong here...
            # Telemetry must never break the app — swallow anything unexpected.
            pass  # ...quietly ignore it and let the request carry on.

    def shutdown(self) -> None:  # Called when the app is closing down.
        pass  # We hold no resources, so there's nothing to clean up.

    def force_flush(self, timeout_millis: int = 30000) -> bool:  # Called when something asks for pending traces to be sent now.
        return True  # We buffer nothing, so we're always instantly "done".
