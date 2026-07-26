"""LLM-based reranking: cheap to run (one short call, no extra ML dependency
like a cross-encoder model), and a legitimate production technique — the same
idea LlamaIndex's LLMRerank and Cohere's Rerank API implement, just driven by
the chat model we already have a connection to."""
import re  # Python's pattern-matching tool for finding text that fits a shape.
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureChatPromptExecutionSettings  # The chat connector and its per-call options.
from semantic_kernel.contents import ChatHistory  # A container for the messages we send to the model.
from app.rag.retriever_types import Candidate  # Our own class describing one search result.

_PROMPT = """You are ranking search results for a customer-support question.

Question: {query}

Candidates:
{listing}

Reply with ONLY a comma-separated list of the candidate IDs, ordered from MOST to
LEAST relevant to answering the question. Include every ID exactly once. No other text."""


def _format_listing(candidates: list[Candidate]) -> str:  # Turns the candidate list into a numbered text block for the prompt.
    return "\n".join(f"[{c.id}] {c.text[:280].replace(chr(10), ' ')}" for c in candidates)  # One line each: the id plus the first 280 characters, with newlines flattened to spaces.


def _parse_order(raw: str, valid_ids: set[str]) -> list[str]:  # Reads the model's reply and extracts a clean, ordered list of ids.
    found = re.findall(r"[\w./-]+::\d+", raw)  # Pulls out everything shaped like "filename.md::7" from the reply.
    ordered = [i for i in found if i in valid_ids]  # Keeps only ids we actually sent, ignoring anything the model invented.
    seen = set(ordered)  # Notes which ids the model did rank, for a fast lookup below.
    ordered.extend(i for i in valid_ids if i not in seen)  # Appends any candidate the model dropped to the end, so none is lost.
    return ordered  # Returns the final ranking, best first.


async def llm_rerank(  # Asks the chat model to re-sort search results by true relevance.
    query: str, candidates: list[Candidate], chat_service: AzureChatCompletion, top_k: int = 4  # The question, the results to sort, the model connection, and how many to keep.
) -> list[Candidate]:  # Hands back the best few candidates, in ranked order.
    if not candidates:  # If there's nothing to rank...
        return []  # ...return an empty list right away.
    if len(candidates) <= top_k:  # If we already have few enough results to keep them all...
        return candidates  # ...skip the model call entirely and save time and money.

    history = ChatHistory()  # Creates an empty conversation to send to the model.
    history.add_user_message(_PROMPT.format(query=query, listing=_format_listing(candidates)))  # Fills the prompt template with the question and candidates, then adds it as our message.
    # Deliberately no temperature/max_tokens: some Azure deployments (reasoning
    # models) reject those params outright, and this task is short regardless.
    settings = AzureChatPromptExecutionSettings()  # Uses the model's default options rather than setting any of our own.

    reply = await chat_service.get_chat_message_content(history, settings)  # Sends the ranking request and waits for the model's answer.
    by_id = {c.id: c for c in candidates}  # Builds a lookup so we can get a candidate back from its id.
    order = _parse_order(str(reply) if reply else "", set(by_id))  # Turns the reply text into a clean list of ids (empty string if the model said nothing).
    return [by_id[i] for i in order[:top_k]]  # Converts the top few ids back into candidate objects and returns them.
