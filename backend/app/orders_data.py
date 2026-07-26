"""Shared order records, loaded once — used by OrdersPlugin (native lookup)
and by the guardrail filter (RBAC ownership checks)."""
import json  # Python's built-in tool for reading JSON text into Python dictionaries.
from app.config import ORDERS_PATH  # The file path that points to our orders.json data file.

ORDERS: dict = json.loads(ORDERS_PATH.read_text(encoding="utf-8"))  # Reads orders.json once at startup and keeps it in memory as a dictionary.
