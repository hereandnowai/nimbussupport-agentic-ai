"""Builds (or rebuilds) the persistent Chroma collection from the markdown
knowledge base: chunk -> embed in batches -> upsert with citation metadata."""
import asyncio  # Lets us run "async" code (work that waits on the network) from a normal script.
from typing import cast  # Tells the type checker to treat a value as a certain type; changes nothing at runtime.
import chromadb  # The vector database that stores our embeddings on disk.
from chromadb.api.types import Embeddings  # The type name Chroma uses for a list of vectors.
from app.config import CHROMA_DIR, COLLECTION_NAME, DOCUMENTS_DIR  # Where the database lives, what to name the collection, and where the docs are.
from app.kernel_setup import azure_embedding  # Builds the connection to the model that turns text into vectors.
from app.rag.chunking import chunk_all  # Our own function that cuts the markdown files into chunks.

EMBED_BATCH_SIZE = 16  # Send 16 chunks per request, so we don't overload the embedding API.


async def run_ingest() -> int:  # Does the whole indexing job and returns how many chunks were stored.
    chunks = chunk_all(DOCUMENTS_DIR)  # Reads and splits every markdown document into small pieces.
    if not chunks:  # If the documents folder was empty or missing...
        raise RuntimeError(f"No markdown documents found in {DOCUMENTS_DIR}")  # ...stop with a clear error instead of building an empty index.

    embedder = azure_embedding()  # Opens the connection to the embedding model.
    vectors: list[list[float]] = []  # Starts an empty list to collect one number-vector per chunk.
    for i in range(0, len(chunks), EMBED_BATCH_SIZE):  # Step through the chunks 16 at a time.
        batch = [c.text for c in chunks[i : i + EMBED_BATCH_SIZE]]  # Pull out the raw text of the next 16 chunks.
        batch_vectors = await embedder.generate_embeddings(batch)  # Ask the model to turn that batch into vectors, waiting for the reply.
        vectors.extend(v.tolist() for v in batch_vectors)  # Convert each vector to a plain Python list and add it to the collection.

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))  # Opens (or creates) the on-disk vector database.
    client.delete_collection(COLLECTION_NAME) if COLLECTION_NAME in {c.name for c in client.list_collections()} else None  # Deletes any previous version of the collection so we start clean.
    collection = client.create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})  # Creates a fresh collection that compares vectors by cosine similarity.

    collection.add(  # Stores everything in the database in one go.
        ids=[f"{c.source}::{c.chunk_index}" for c in chunks],  # A unique id per chunk, combining filename and position.
        embeddings=cast(Embeddings, vectors),  # The number-vectors that make similarity search possible.
        documents=[c.text for c in chunks],  # The original text, so we can show it back to the model later.
        metadatas=[{"source": c.source, "section": c.section, "chunk_index": c.chunk_index} for c in chunks],  # Extra facts per chunk, used for citations.
    )
    return len(chunks)  # Reports how many chunks were indexed.


def main() -> None:  # The entry point when you run this file from the command line.
    count = asyncio.run(run_ingest())  # Runs the async indexing job and waits for it to finish.
    print(f"Ingested {count} chunks into '{COLLECTION_NAME}' at {CHROMA_DIR}")  # Prints a summary so you can see it worked.


if __name__ == "__main__":  # True only when this file is run directly, not imported.
    main()  # Kicks off the indexing job.
