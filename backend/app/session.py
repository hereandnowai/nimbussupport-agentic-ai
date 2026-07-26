"""Per-conversation state: the SK thread (so follow-ups have memory), the
logged-in user (so the guardrail filter can enforce RBAC), plus the
citations/tool-calls the current turn has produced so far, which the
streaming route drains and forwards to the UI as they happen."""
from dataclasses import dataclass, field  # Shortcuts for data-holding classes; "field" sets up per-object defaults.
from typing import Any  # A placeholder type meaning "any kind of value".
from app.auth import User  # Our own class describing a logged-in person.


@dataclass  # Auto-writes the constructor and other boilerplate for this class.
class ChatSession:  # Everything we remember about one ongoing conversation.
    conversation_id: str  # The unique id the frontend uses to identify this chat.
    user: User | None = None  # Who is chatting; None until they log in.
    thread: Any = None  # Semantic Kernel's memory of the earlier messages in this chat.
    citations: list[dict] = field(default_factory=list)  # Sources used in the current turn; starts as a fresh empty list per session.
    tool_calls: list[dict] = field(default_factory=list)  # Record of which tools ran this turn; also a fresh list per session.

    def start_turn(self) -> None:  # Called at the beginning of each new user message.
        self.citations = []  # Clears last turn's sources so the UI only shows current ones.
        self.tool_calls = []  # Clears last turn's tool records for the same reason.


_SESSIONS: dict[str, ChatSession] = {}  # In-memory store mapping conversation ids to their sessions.


def get_session(conversation_id: str) -> ChatSession:  # Fetches the session for a chat, creating it the first time.
    if conversation_id not in _SESSIONS:  # Checks whether we've seen this conversation before.
        _SESSIONS[conversation_id] = ChatSession(conversation_id=conversation_id)  # If not, make a brand-new empty session for it.
    return _SESSIONS[conversation_id]  # Returns the existing (or just-created) session.
