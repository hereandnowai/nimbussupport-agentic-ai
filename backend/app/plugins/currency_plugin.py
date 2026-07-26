"""Currency conversion via chained tool calls — the model calls Orders.
refund_amount, then Currency.get_rate, then Currency.convert on its own.
Rates are fixed for the demo; swap _RATES for a real FX API call
(e.g. exchangerate-api.com) in production without changing the tool shape."""
from semantic_kernel.functions import kernel_function  # The marker that turns a normal method into a tool the AI can call.

_RATES = {  # A small lookup table of fixed exchange rates for the demo.
    ("USD", "INR"): 83.5,  # One US dollar is worth 83.5 Indian rupees.
    ("USD", "EUR"): 0.92,  # One US dollar is worth 0.92 euros.
    ("USD", "GBP"): 0.79,  # One US dollar is worth 0.79 British pounds.
}


class CurrencyPlugin:  # Groups the currency-related tools the agent can use.
    @kernel_function(description="Get the exchange rate from one currency to another (supports USD, INR, EUR, GBP)")  # Exposes this method as a tool; the model reads this description to know when to use it.
    def get_rate(self, from_currency: str, to_currency: str) -> float:  # Looks up how much one unit of one currency is worth in another.
        pair = (from_currency.upper(), to_currency.upper())  # Uppercases both codes so "usd" and "USD" behave the same.
        if pair[0] == pair[1]:  # If both currencies are the same...
            return 1.0  # ...the rate is simply one-to-one.
        if pair in _RATES:  # If we know this exact pair (e.g. USD to INR)...
            return _RATES[pair]  # ...return the stored rate directly.
        reversed_pair = (pair[1], pair[0])  # Otherwise try the pair the other way round (e.g. INR to USD).
        if reversed_pair in _RATES:  # If we know the reverse direction...
            return round(1 / _RATES[reversed_pair], 4)  # ...flip it with division and round to 4 decimal places.
        return 1.0  # Unknown currency pair, so fall back to a safe one-to-one rate.

    @kernel_function(description="Convert an amount using a given exchange rate")  # Exposes this second method as another tool for the model.
    def convert(self, amount: float, rate: float) -> float:  # Multiplies a money amount by an exchange rate.
        return round(amount * rate, 2)  # Rounds to 2 decimal places, the way money is normally written.
