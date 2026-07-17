"""Assembles one NimbusSupport agent instance per turn: a kernel with all
three plugins registered, the guardrail filter attached, and instructions
that force grounded, cited, card-safe answers."""
from semantic_kernel.agents import ChatCompletionAgent
from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior
from app.filters import register_guardrail_filter
from app.kernel_setup import build_kernel
from app.plugins.currency_plugin import CurrencyPlugin
from app.plugins.orders_plugin import OrdersPlugin
from app.plugins.policy_plugin import PolicyPlugin
from app.session import ChatSession

INSTRUCTIONS = (
    "You are NimbusSupport, the customer-support copilot for NimbusMart, an online "
    "electronics retailer. Answer policy, product, and troubleshooting questions ONLY "
    "using the Policy search tool — if it returns NO_MATCH, say plainly that you don't "
    "have that information rather than guessing. Cite the source section you used in "
    "parentheses, e.g. (policies_returns.md). Use the Orders tool for order status and "
    "refund lookups, and the Currency tool to convert amounts between currencies. "
    "Never ask for, repeat, or process a card number, CVV, or PIN — refuse and explain "
    "that support never needs that information. Keep answers concise and friendly."
)


def build_agent(session: ChatSession) -> ChatCompletionAgent:
    kernel = build_kernel()
    kernel.add_plugin(PolicyPlugin(session), "Policy")
    kernel.add_plugin(OrdersPlugin(), "Orders")
    kernel.add_plugin(CurrencyPlugin(), "Currency")
    register_guardrail_filter(kernel, session)

    return ChatCompletionAgent(
        kernel=kernel,
        name="NimbusSupport",
        instructions=INSTRUCTIONS,
        function_choice_behavior=FunctionChoiceBehavior.Auto(),
    )
