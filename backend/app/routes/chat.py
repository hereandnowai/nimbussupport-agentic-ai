"""POST /api/chat/stream — sends the user's message to the NimbusSupport
agent and streams the reply back as Server-Sent Events: `token` chunks as
they're generated, `tool_call` events the moment a plugin fires, then a
final `citations` event and a `done` sentinel. Requires a bearer token from
POST /api/login — the resolved user drives RBAC in the guardrail filter."""
import json  # Built-in tool for turning Python dictionaries into JSON text.
import logging  # Writes messages to the server log for developers to read.
from fastapi import APIRouter, Header, HTTPException  # Groups endpoints, reads request headers, and returns error codes.
from semantic_kernel.connectors.ai.open_ai.exceptions.content_filter_ai_exception import (  # The specific error Azure raises when its safety filter refuses a request.
    ContentFilterAIException,  # Imported on its own line because the path above is long.
)
from fastapi.responses import StreamingResponse  # Lets us send the reply piece by piece instead of all at once.
from pydantic import BaseModel  # Base class for describing and validating incoming data.
from opentelemetry import trace  # The tracing API used to record what happened during the turn.
from app.agent import build_agent  # Our own function that assembles the agent with its tools and guardrails.
from app.auth import User, get_user  # The user class and the lookup that turns a token back into a user.
from app.session import get_session  # Fetches (or creates) the memory for this conversation.

_tracer = trace.get_tracer("nimbus.chat")  # Creates a named recorder so chat turns show up in the trace view.

router = APIRouter()  # Creates the group that the endpoint below gets attached to.


class ChatRequest(BaseModel):  # Describes the JSON the browser must send to ask a question.
    conversation_id: str  # Which conversation this message belongs to, so follow-ups have memory.
    message: str  # What the user actually typed.


def _sse(event: str, data: dict) -> str:  # Formats one message in the Server-Sent Events wire format.
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"  # A name line, a JSON data line, then a blank line to mark the end.


def _set_output(span, root, text: str) -> None:  # Records the final answer text on the trace.
    # This span (per-observation view) + the root span (trace-list Output column).
    span.set_attribute("langfuse.observation.output", text)  # Attaches the answer to this turn's own trace record.
    if root is not None:  # If we were given the overall request record too...
        root.set_attribute("langfuse.trace.output", text)  # ...attach the answer there as well, so it shows in the trace list.


async def _stream(request: ChatRequest, user: User, root=None):  # Produces the reply piece by piece; each "yield" sends one piece to the browser.
    with _tracer.start_as_current_span("chat.turn") as span:  # Starts a trace record covering this whole conversation turn.
        span.set_attribute("conversation.id", request.conversation_id)  # Notes which conversation this is.
        span.set_attribute("user.role", getattr(user, "role", "anon"))  # Notes the caller's role, or "anon" if unknown.
        # Show the question & answer on this span too (per-observation view).
        span.set_attribute("langfuse.observation.input", request.message)  # Records the user's question on the trace.
        answer_parts: list[str] = []  # Collects the reply fragments so we can log the full answer at the end.

        session = get_session(request.conversation_id)  # Fetches this conversation's memory, creating it on the first message.
        session.user = user  # Records who's asking, which the guardrail uses for permission checks.
        session.start_turn()  # Clears last turn's citations and tool-call records.
        agent = build_agent(session)  # Builds a fresh agent wired to this session's tools and guardrails.

        emitted_tool_calls = 0  # Tracks how many tool-call events we've already sent to the browser.
        try:  # Run the agent, catching any failure so the browser isn't left hanging.
            async for chunk in agent.invoke_stream(messages=request.message, thread=session.thread):  # Receives the reply in small pieces as the model writes it.
                while emitted_tool_calls < len(session.tool_calls):  # If the guardrail logged new tool calls since we last checked...
                    yield _sse("tool_call", session.tool_calls[emitted_tool_calls])  # ...send each one to the UI right away.
                    emitted_tool_calls += 1  # Move the marker forward so we don't send it twice.
                session.thread = chunk.thread  # Saves the updated conversation memory for the next message.
                text = str(chunk.content)  # Pulls the text out of this piece of the reply.
                if text:  # Some pieces carry only tool activity and no text at all.
                    answer_parts.append(text)  # Keep the text for the full-answer log below.
                    yield _sse("token", {"text": text})  # Send the words to the browser so they appear as they're typed.
        except ContentFilterAIException:  # Azure's own jailbreak/content shield refused the request
            span.set_attribute("outcome", "content_filtered")  # Records in the trace why the turn ended.
            _set_output(span, root, "[blocked by content filter]")  # Notes the outcome instead of an answer.
            logging.getLogger("uvicorn.error").warning("content filter triggered for user %s", user.username)  # Logs it for the operators.
            yield _sse("error", {"message": "I can't help with that request."})  # Tells the user politely, without technical detail.
            return  # Ends the stream here.
        except Exception:  # surface a failure to the UI instead of a silently dropped stream —
            # but never leak framework internals; the real traceback goes to the server log
            span.set_attribute("outcome", "error")  # Records that something went wrong.
            _set_output(span, root, "[error]")  # Marks the trace's output as an error rather than an answer.
            logging.getLogger("uvicorn.error").exception("chat stream failed")  # Writes the full technical traceback to the server log only.
            yield _sse("error", {"message": "Sorry — something went wrong while answering. Please try again."})  # Shows the user a friendly apology.
            return  # Ends the stream here.

        span.set_attribute("outcome", "ok")  # Records that the turn finished successfully.
        span.set_attribute("tool_calls", len(session.tool_calls))  # Notes how many tools ended up being used.
        span.set_attribute("citations", len(session.citations))  # Notes how many sources were cited.
        _set_output(span, root, "".join(answer_parts))  # Joins every fragment into the full answer and records it.
        while emitted_tool_calls < len(session.tool_calls):  # Catches any tool calls that landed after the last text piece.
            yield _sse("tool_call", session.tool_calls[emitted_tool_calls])  # Sends each remaining one to the UI.
            emitted_tool_calls += 1  # Moves the marker forward.
        yield _sse("citations", {"citations": session.citations})  # Sends the list of sources so the UI can display them.
        yield _sse("done", {})  # Sends the final signal telling the browser the reply is complete.


def _require_user(authorization: str | None) -> User:  # Checks the request carries a valid login token.
    token = (authorization or "").removeprefix("Bearer ").strip()  # Strips the "Bearer " prefix to get the raw token.
    user = get_user(token) if token else None  # Looks the token up, but only if there was one.
    if not user:  # If the token was missing, unknown, or expired...
        raise HTTPException(status_code=401, detail="Login required")  # ...reject the request with 401 Unauthorized.
    return user  # Hands back the identified user.


@router.post("/chat/stream")  # Registers a POST endpoint at /chat/stream for sending a message.
async def chat_stream(request: ChatRequest, authorization: str | None = Header(default=None)):  # Runs on each message; FastAPI reads the body and the Authorization header for us.
    user = _require_user(authorization)  # Identifies the caller, or rejects the request outright.
    # Trace-level fields must be set on the ROOT (request) span so Langfuse shows
    # the question in the trace list and groups turns into a session.
    root = trace.get_current_span()  # Grabs the automatic trace record for this HTTP request.
    root.set_attribute("langfuse.trace.name", "NimbusSupport chat")  # Gives the trace a readable name in the dashboard.
    root.set_attribute("langfuse.session.id", request.conversation_id)  # Groups all turns of one conversation together.
    root.set_attribute("langfuse.user.id", user.username)  # Records who asked, so traces can be filtered by user.
    root.set_attribute("langfuse.trace.input", request.message)  # Records the question, so it shows in the trace list.
    return StreamingResponse(_stream(request, user, root), media_type="text/event-stream")  # Streams the generator's pieces to the browser as Server-Sent Events.
