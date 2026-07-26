"""A FUNCTION_INVOCATION filter wraps every plugin call the agent makes:
it records a structured audit event (for the UI's tool-call trace), hard-
blocks any call whose arguments mention card data, and enforces RBAC on
order lookups — a customer may only see their own orders; staff roles
(admin/manager/salesperson) see all of them. All independent of whatever
the agent's own instructions say."""
from semantic_kernel import Kernel  # The Semantic Kernel engine that filters get attached to.
from semantic_kernel.filters import FilterTypes  # Names the kinds of events a filter can hook into.
from semantic_kernel.functions import FunctionResult  # The wrapper type a tool's return value must use.
from opentelemetry import trace  # The tracing API used to record each safety decision.
from app.auth import STAFF_ROLES  # The set of roles allowed to view any customer's order.
from app.orders_data import ORDERS  # All order records, used to check who owns which order.
from app.session import ChatSession  # The object holding this conversation's state.

_tracer = trace.get_tracer("nimbus.guardrail")  # Creates a named recorder so guardrail decisions show up in traces.

BLOCKED_KEYWORDS = ("card number", "cvv", "card_number", "creditcard")  # Words that signal payment-card data we must never handle.


def _block(context, message: str) -> None:  # Cancels a tool call and feeds an explanation back to the model instead.
    # context.result must be a FunctionResult, not a plain string — the model
    # reads .value back as the tool's output.
    context.result = FunctionResult(function=context.function.metadata, value=message)  # Sets the refusal message as the tool's result, so the real function never runs.


def register_guardrail_filter(kernel: Kernel, session: ChatSession) -> None:  # Attaches the safety check to a kernel for one conversation.
    @kernel.filter(FilterTypes.FUNCTION_INVOCATION)  # Registers the function below to run around every single tool call.
    async def guard(context, next):  # Receives the pending call, and "next" is how we let it proceed.
        args = {k: str(v) for k, v in dict(context.arguments).items()}  # Copies the call's arguments, turning every value into text for easy checking.
        event = {  # Builds the audit record the UI will display in its tool-call trace.
            "plugin": context.function.plugin_name,  # Which plugin was called, e.g. "Orders".
            "function": context.function.name,  # Which function inside it, e.g. "status".
            "args": args,  # The arguments the model chose to pass.
            "blocked": False,  # Assume it's allowed; we flip this to True if we stop it.
        }
        with _tracer.start_as_current_span("guardrail.check") as span:  # Starts a trace record covering this safety decision.
            span.set_attribute("tool.plugin", context.function.plugin_name)  # Notes the plugin name in the trace.
            span.set_attribute("tool.function", context.function.name)  # Notes the function name in the trace.
            span.set_attribute("user.role", getattr(session.user, "role", "anon"))  # Notes the caller's role, or "anon" if nobody is logged in.
            if any(keyword in str(args).lower() for keyword in BLOCKED_KEYWORDS):  # Checks whether any argument mentions card data.
                _block(context, "blocked: cannot process card details")  # Stops the call and explains why to the model.
                event["blocked"] = True  # Marks the audit record as blocked.
                span.set_attribute("decision", "blocked_card")  # Records the reason in the trace.
                session.tool_calls.append(event)  # Saves the record so the UI can show what was stopped.
                return  # Leaves without calling "next", so the real tool never runs.
            if context.function.plugin_name == "Orders" and not _can_view_order(session, args.get("order_id", "")):  # For order lookups, check the caller is actually allowed to see it.
                _block(context, "access denied: this order does not belong to your account")  # Stops the call with a clear refusal message.
                event["blocked"] = True  # Marks the audit record as blocked.
                span.set_attribute("decision", "denied_rbac")  # Records that permissions were the reason.
                session.tool_calls.append(event)  # Saves the record for the UI.
                return  # Leaves without running the real tool.
            span.set_attribute("decision", "allow")  # Records that this call passed every check.
            try:  # Run the real tool, but make sure we log it whatever happens.
                await next(context)  # Hands control on so the actual plugin function executes.
            finally:  # This block runs whether the tool succeeded or crashed.
                session.tool_calls.append(event)  # record the call even if the function raised


def _can_view_order(session: ChatSession, order_id: str) -> bool:  # Decides whether the current user may see a given order.
    user = session.user  # Gets whoever is logged in for this conversation.
    if user is None:  # If nobody is logged in...
        return False  # ...deny access outright.
    if user.role in STAFF_ROLES:  # Employees (admin, manager, salesperson)...
        return True  # ...may view every order.
    order = ORDERS.get(order_id.upper())  # Otherwise look the order up, ignoring letter case.
    return bool(order) and order.get("customer_id") == user.customer_id  # Allow it only if the order exists and belongs to this customer.
