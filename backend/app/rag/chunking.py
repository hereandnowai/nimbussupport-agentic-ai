"""Markdown-aware chunking: split on headers first (so a chunk never straddles
two unrelated sections), then bound each section to a token-friendly size with
overlap so context isn't lost at a chunk boundary."""
from dataclasses import dataclass  # A shortcut for making simple classes that just hold data.
from pathlib import Path  # A friendly way to build and handle file paths.
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter  # Ready-made helpers for cutting text into pieces.

HEADERS_TO_SPLIT_ON = [("#", "h1"), ("##", "h2")]  # Split documents at "#" and "##" headings, labelling each level.

_char_splitter = RecursiveCharacterTextSplitter(  # The second-stage splitter that keeps pieces from getting too long.
    chunk_size=700,  # Aim for roughly 700 characters per piece.
    chunk_overlap=100,  # Repeat 100 characters between neighbours so a sentence isn't cut in half.
    separators=["\n\n", "\n", ". ", " "],  # Prefer to cut at paragraph breaks, then lines, then sentences, then spaces.
)


@dataclass  # Auto-writes the constructor and other boilerplate for this class.
class Chunk:  # One small, searchable piece of a document.
    text: str  # The piece of text itself.
    source: str  # The filename it came from, used for citations.
    section: str  # The heading it sat under, also used for citations.
    chunk_index: int  # Its position in the overall list, which makes each chunk's id unique.


def chunk_document(path: Path) -> list[Chunk]:  # Turns one markdown file into a list of chunks.
    raw = path.read_text(encoding="utf-8")  # Reads the whole file into a single string.
    header_splitter = MarkdownHeaderTextSplitter(HEADERS_TO_SPLIT_ON, strip_headers=False)  # Sets up the heading splitter, keeping headings in the text.
    sections = header_splitter.split_text(raw)  # Breaks the document into sections, one per heading.

    chunks: list[Chunk] = []  # Starts an empty list to collect the finished chunks.
    for section in sections:  # Work through each heading-based section in turn.
        section_title = section.metadata.get("h2") or section.metadata.get("h1") or path.stem  # Prefers the closest heading, falling back to the filename.
        for piece in _char_splitter.split_text(section.page_content):  # Cut long sections into 700-character pieces.
            chunks.append(  # Add each piece to our growing list.
                Chunk(text=piece, source=path.name, section=section_title, chunk_index=len(chunks))  # Tags it with its source, section, and running position number.
            )
    return chunks  # Hands back every chunk from this one file.


def chunk_all(documents_dir: Path) -> list[Chunk]:  # Chunks every markdown file in a folder.
    all_chunks: list[Chunk] = []  # Starts an empty list for chunks from all files combined.
    for path in sorted(documents_dir.glob("*.md")):  # Finds every .md file, sorted so results stay in a predictable order.
        all_chunks.extend(chunk_document(path))  # Chunks that file and adds its pieces to the combined list.
    return all_chunks  # Returns the full knowledge base, ready to be embedded.
