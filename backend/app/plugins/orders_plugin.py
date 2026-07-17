"""Native order lookup — a stand-in for a real orders microservice/database
call. Swap the JSON read for an HTTP call or DB query without touching the
kernel_function signatures below. Ownership (which customer may see which
order) is enforced upstream by the guardrail filter, not here — this plugin
assumes it's only ever called for an order the caller is allowed to see."""
from semantic_kernel.functions import kernel_function
from app.orders_data import ORDERS


class OrdersPlugin:
    @kernel_function(description="Get the status, items, and tracking info for an order by its order id")
    def status(self, order_id: str) -> str:
        order = ORDERS.get(order_id.upper())
        if not order:
            return "not found"
        tracking = order["tracking"] or "not yet available"
        return (
            f"status={order['status']}; items={', '.join(order['items'])}; "
            f"placed_on={order['placed_on']}; tracking={tracking}"
        )

    @kernel_function(description="Get the refund amount owed on an order, in US dollars (0 if none is due)")
    def refund_amount(self, order_id: str) -> float:
        order = ORDERS.get(order_id.upper())
        return order["refund_due_usd"] if order else 0.0
