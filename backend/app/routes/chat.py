"""POST /api/chat/stream — sends the user's message to the NimbusSupport
agent and streams the reply back as Server-Sent Events: `token` chunks as
they're generated, `tool_call` events the moment a plugin fires, then a
final `citations` event and a `done` sentinel. Requires a bearer token from
POST /api/login — the resolved user drives RBAC in the guardrail filter."""
import json
import logging
from fastapi import APIRouter, Header, HTTPException
from semantic_kernel.connectors.ai.open_ai.exceptions.content_filter_ai_exception import (
    ContentFilterAIException,
)
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.agent import build_agent
from app.auth import User, get_user
from app.session import get_session

router = APIRouter()


class ChatRequest(BaseModel):
    conversation_id: str
    message: str


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def _stream(request: ChatRequest, user: User):
    session = get_session(request.conversation_id)
    session.user = user
    session.start_turn()
    agent = build_agent(session)

    emitted_tool_calls = 0
    try:
        async for chunk in agent.invoke_stream(messages=request.message, thread=session.thread):
            while emitted_tool_calls < len(session.tool_calls):
                yield _sse("tool_call", session.tool_calls[emitted_tool_calls])
                emitted_tool_calls += 1
            session.thread = chunk.thread
            text = str(chunk.content)
            if text:
                yield _sse("token", {"text": text})
    except ContentFilterAIException:  # Azure's own jailbreak/content shield refused the request
        logging.getLogger("uvicorn.error").warning("content filter triggered for user %s", user.username)
        yield _sse("error", {"message": "I can't help with that request."})
        return
    except Exception:  # surface a failure to the UI instead of a silently dropped stream —
        # but never leak framework internals; the real traceback goes to the server log
        logging.getLogger("uvicorn.error").exception("chat stream failed")
        yield _sse("error", {"message": "Sorry — something went wrong while answering. Please try again."})
        return

    while emitted_tool_calls < len(session.tool_calls):
        yield _sse("tool_call", session.tool_calls[emitted_tool_calls])
        emitted_tool_calls += 1
    yield _sse("citations", {"citations": session.citations})
    yield _sse("done", {})


def _require_user(authorization: str | None) -> User:
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = get_user(token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    return user


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return StreamingResponse(_stream(request, user), media_type="text/event-stream")
