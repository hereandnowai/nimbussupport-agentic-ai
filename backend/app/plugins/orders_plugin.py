"""Native order lookup — a stand-in for a real orders microservice/database
call. Swap the JSON read for an HTTP call or DB query without touching the
kernel_function signatures below. Ownership (which customer may see which
order) is enforced upstream by the guardrail filter, not here — this plugin
assumes it's only ever called for an order the caller is allowed to see."""
from semantic_kernel.functions import kernel_function  # The marker that turns a normal method into a tool the AI can call.
from app.orders_data import ORDERS  # The dictionary of all order records, loaded once from orders.json.


class OrdersPlugin:  # Groups the order-related tools the agent can use.
    @kernel_function(description="Get the status, items, and tracking info for an order by its order id")  # Exposes this method as a tool and tells the model what it does.
    def status(self, order_id: str) -> str:  # Finds one order and describes it in plain text.
        order = ORDERS.get(order_id.upper())  # Looks the order up, uppercasing the id so "a1001" also matches.
        if not order:  # If no order with that id exists...
            return "not found"  # ...tell the model plainly, so it can say so to the customer.
        tracking = order["tracking"] or "not yet available"  # Uses the tracking number, or a friendly message when it's empty.
        return (  # Builds one readable line the model can turn into a natural sentence.
            f"status={order['status']}; items={', '.join(order['items'])}; "  # Shows the delivery status and joins the item names with commas.
            f"placed_on={order['placed_on']}; tracking={tracking}"  # Adds the order date and the tracking value from above.
        )

    @kernel_function(description="Get the refund amount owed on an order, in US dollars (0 if none is due)")  # Exposes this second method as another tool.
    def refund_amount(self, order_id: str) -> float:  # Reports how much money is owed back on an order.
        order = ORDERS.get(order_id.upper())  # Looks up the order, again ignoring letter case.
        return order["refund_due_usd"] if order else 0.0  # Returns the stored refund amount, or 0.0 when the order isn't found.
