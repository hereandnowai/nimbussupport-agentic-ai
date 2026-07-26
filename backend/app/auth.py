"""Minimal mock authentication: a static user directory plus in-memory
bearer tokens. A real deployment swaps this for OAuth/SSO — the RBAC
enforcement point downstream (see filters.py) doesn't change either way."""
import json  # Built-in tool for reading JSON text into Python dictionaries.
import secrets  # Generates random values that are safe to use as login tokens.
from dataclasses import dataclass  # A shortcut for making simple classes that just hold data.
from app.config import USERS_PATH  # The file path pointing to our users.json account list.

STAFF_ROLES = {"admin", "manager", "salesperson"}  # The roles that count as employees (they may view any order).

_USERS: dict = json.loads(USERS_PATH.read_text(encoding="utf-8"))  # Loads every account from users.json once at startup.
_TOKENS: dict[str, "User"] = {}  # Remembers which login token belongs to which user, in memory only.


@dataclass(frozen=True)  # Auto-writes the boilerplate; "frozen" means a User can't be changed after creation.
class User:  # Describes one logged-in person.
    username: str  # The name they log in with.
    role: str  # Their permission level, e.g. "customer" or "admin".
    customer_id: str | None  # Which customer account they own; None for staff.
    display_name: str  # The friendly name shown in the UI.

    @property  # Lets us write user.is_staff instead of user.is_staff().
    def is_staff(self) -> bool:  # Answers "is this person an employee?".
        return self.role in STAFF_ROLES  # True when their role is in the staff list above.


def login(username: str, password: str) -> str | None:  # Checks credentials and hands back a token, or None if wrong.
    record = _USERS.get(username)  # Looks up the account details for that username.
    if not record or record["password"] != password:  # Fails if the user doesn't exist or the password doesn't match.
        return None  # Returns nothing, which the route turns into a 401 error.
    user = User(  # Builds a User object from the stored account details.
        username=username,  # Copies the username they logged in with.
        role=record["role"],  # Copies their permission level from the file.
        customer_id=record["customer_id"],  # Copies their customer id (may be None for staff).
        display_name=record["display_name"],  # Copies the friendly name to show in the UI.
    )
    token = secrets.token_urlsafe(24)  # Creates a random, hard-to-guess string to act as their pass.
    _TOKENS[token] = user  # Files the token away so later requests can look this user up.
    return token  # Sends the token back to the caller.


def get_user(token: str) -> User | None:  # Turns a token from a request back into the User it belongs to.
    return _TOKENS.get(token)  # Returns the matching user, or None if the token is unknown or expired.
