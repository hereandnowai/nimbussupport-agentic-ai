"""Assembles one NimbusSupport agent instance per turn: a kernel with all
three plugins registered, the guardrail filter attached, and instructions
that force grounded, cited, card-safe answers."""
from semantic_kernel.agents import ChatCompletionAgent  # The ready-made agent class that chats and decides when to call tools.
from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior  # Controls how freely the model may pick tools.
from app.filters import register_guardrail_filter  # Our safety check that wraps every tool call.
from app.kernel_setup import build_kernel  # Builds a kernel with the Azure chat model already attached.
from app.plugins.currency_plugin import CurrencyPlugin  # Tool for exchange rates and conversions.
from app.plugins.orders_plugin import OrdersPlugin  # Tool for looking up order status and refunds.
from app.plugins.policy_plugin import PolicyPlugin  # Tool for searching the policy/FAQ knowledge base.
from app.session import ChatSession  # The object holding this conversation's state.

INSTRUCTIONS = (  # The system prompt: the standing rules the agent must follow on every reply.
    "You are NimbusSupport, the customer-support copilot for NimbusMart, an online "
    "electronics retailer. Answer policy, product, and troubleshooting questions ONLY "
    "using the Policy search tool — if it returns NO_MATCH, say plainly that you don't "
    "have that information rather than guessing. Cite the source section you used in "
    "parentheses, e.g. (policies_returns.md). Use the Orders tool for order status and "
    "refund lookups, and the Currency tool to convert amounts between currencies. "
    "Never ask for, repeat, or process a card number, CVV, or PIN — refuse and explain "
    "that support never needs that information. Keep answers concise and friendly."
)


def build_agent(session: ChatSession) -> ChatCompletionAgent:  # Assembles a fully-equipped agent for one conversation.
    kernel = build_kernel()  # Starts with a kernel that already knows how to talk to the chat model.
    kernel.add_plugin(PolicyPlugin(session), "Policy")  # Registers the knowledge-base search tool under the name "Policy".
    kernel.add_plugin(OrdersPlugin(), "Orders")  # Registers the order-lookup tool under the name "Orders".
    kernel.add_plugin(CurrencyPlugin(), "Currency")  # Registers the currency tool under the name "Currency".
    register_guardrail_filter(kernel, session)  # Wraps every tool call in our safety and permission checks.

    return ChatCompletionAgent(  # Builds the agent object the chat route will stream answers from.
        kernel=kernel,  # Gives it the kernel holding the model, the tools, and the guardrail.
        name="NimbusSupport",  # A human-readable name for the agent.
        instructions=INSTRUCTIONS,  # The standing rules defined above.
        function_choice_behavior=FunctionChoiceBehavior.Auto(),  # Lets the model decide by itself which tools to call, and when.
    )
