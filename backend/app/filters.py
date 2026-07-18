"""A FUNCTION_INVOCATION filter wraps every plugin call the agent makes:
it records a structured audit event (for the UI's tool-call trace), hard-
blocks any call whose arguments mention card data, and enforces RBAC on
order lookups — a customer may only see their own orders; staff roles
(admin/manager/salesperson) see all of them. All independent of whatever
the agent's own instructions say."""
from semantic_kernel import Kernel
from semantic_kernel.filters import FilterTypes
from semantic_kernel.functions import FunctionResult
from opentelemetry import trace
from app.auth import STAFF_ROLES
from app.orders_data import ORDERS
from app.session import ChatSession

_tracer = trace.get_tracer("nimbus.guardrail")

BLOCKED_KEYWORDS = ("card number", "cvv", "card_number", "creditcard")


def _block(context, message: str) -> None:
    # context.result must be a FunctionResult, not a plain string — the model
    # reads .value back as the tool's output.
    context.result = FunctionResult(function=context.function.metadata, value=message)


def register_guardrail_filter(kernel: Kernel, session: ChatSession) -> None:
    @kernel.filter(FilterTypes.FUNCTION_INVOCATION)
    async def guard(context, next):
        args = {k: str(v) for k, v in dict(context.arguments).items()}
        event = {
            "plugin": context.function.plugin_name,
            "function": context.function.name,
            "args": args,
            "blocked": False,
        }
        with _tracer.start_as_current_span("guardrail.check") as span:
            span.set_attribute("tool.plugin", context.function.plugin_name)
            span.set_attribute("tool.function", context.function.name)
            span.set_attribute("user.role", getattr(session.user, "role", "anon"))
            if any(keyword in str(args).lower() for keyword in BLOCKED_KEYWORDS):
                _block(context, "blocked: cannot process card details")
                event["blocked"] = True
                span.set_attribute("decision", "blocked_card")
                session.tool_calls.append(event)
                return
            if context.function.plugin_name == "Orders" and not _can_view_order(session, args.get("order_id", "")):
                _block(context, "access denied: this order does not belong to your account")
                event["blocked"] = True
                span.set_attribute("decision", "denied_rbac")
                session.tool_calls.append(event)
                return
            span.set_attribute("decision", "allow")
            try:
                await next(context)
            finally:
                session.tool_calls.append(event)  # record the call even if the function raised


def _can_view_order(session: ChatSession, order_id: str) -> bool:
    user = session.user
    if user is None:
        return False
    if user.role in STAFF_ROLES:
        return True
    order = ORDERS.get(order_id.upper())
    return bool(order) and order.get("customer_id") == user.customer_id
