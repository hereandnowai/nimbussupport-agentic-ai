"""Shared result type so retriever.py and reranker.py don't need to import
each other."""
from dataclasses import dataclass  # A shortcut for making simple classes that just hold data.


@dataclass  # Tells Python to auto-write the boilerplate (constructor, printing, comparison) for this class.
class Candidate:  # One search result: a single chunk of a document that might answer the question.
    id: str  # Unique name for this chunk, e.g. "policies_returns.md::3".
    text: str  # The actual text content of the chunk.
    source: str  # Which document file this chunk came from.
    section: str  # Which heading/section inside that document it came from.
    score: float = 0.0  # How relevant this chunk is; defaults to 0.0 when not scored yet.
