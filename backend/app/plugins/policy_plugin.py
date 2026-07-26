"""Grounds the agent in the NimbusMart knowledge base via the hybrid
retriever, and records citations on the session so the UI can show sources."""
from semantic_kernel.functions import kernel_function  # The marker that turns a normal method into a tool the AI can call.
from app.rag.retriever import get_retriever  # Gives us the search engine over the knowledge-base documents.
from app.session import ChatSession  # The object holding this conversation's state.


class PolicyPlugin:  # The tool that lets the agent look things up in company documents.
    def __init__(self, session: ChatSession) -> None:  # Runs when the plugin is created, once per conversation turn.
        self._session = session  # Keeps a link to the session so we can record which sources we used.

    @kernel_function(  # Exposes the method below as a tool the model can choose to call.
        description=(  # The explanation the model reads when deciding whether this tool fits the question.
            "Search NimbusMart policies, FAQs, product specs, and troubleshooting "
            "guides for information relevant to the customer's question."
        )
    )
    async def search(self, query: str) -> str:  # Searches the knowledge base; "async" means it can wait on the network without freezing the server.
        hits = await get_retriever().search(query)  # Runs the hybrid search and waits for the best matching chunks.
        if not hits:  # If nothing relevant was found...
            return "NO_MATCH"  # ...return this exact signal, which the instructions tell the agent to admit rather than guess.
        for hit in hits:  # Go through each matching chunk one at a time.
            self._session.citations.append({"source": hit.source, "section": hit.section})  # Record where it came from so the UI can show the source.
        return "\n\n".join(f"[{hit.source} § {hit.section}]\n{hit.text}" for hit in hits)  # Stitches the chunks into one labelled block of text for the model to read.
