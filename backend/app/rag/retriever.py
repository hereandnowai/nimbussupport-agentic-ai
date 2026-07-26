"""Hybrid retrieval: dense vector search (Chroma) + sparse keyword search
(BM25), fused with Reciprocal Rank Fusion, then narrowed by an LLM reranker.
This is the two-stage "retrieve broad, rerank precise" pattern production RAG
systems use instead of trusting a single similarity metric."""
from functools import lru_cache  # Remembers a function's result so it only ever runs once.
import chromadb  # The vector database holding our embedded document chunks.
from rank_bm25 import BM25Okapi  # A classic keyword-matching search algorithm, no AI involved.
from app.config import CHROMA_DIR, COLLECTION_NAME  # Where the database lives and what our collection is called.
from opentelemetry import trace  # The tracing API used to record what happened during a search.
from app.kernel_setup import azure_chat, azure_embedding  # Connections to the chat model and the embedding model.
from app.rag.reranker import llm_rerank  # Our own function that asks the model to re-sort results.
from app.rag.retriever_types import Candidate  # Our own class describing one search result.

_tracer = trace.get_tracer("nimbus.rag")  # Creates a named recorder so search steps show up in the trace view.

RRF_K = 60  # A smoothing constant for rank fusion; 60 is the standard published value.
VECTOR_TOP_N = 10  # How many results to take from meaning-based vector search.
BM25_TOP_N = 10  # How many results to take from keyword search.
CANDIDATES_BEFORE_RERANK = 8  # How many merged results to hand to the reranker.
FINAL_TOP_K = 4  # How many results the agent finally gets to read.


def _tokenize(text: str) -> list[str]:  # Breaks text into individual words for keyword search.
    return text.lower().split()  # Lowercases everything, then splits on spaces.


class HybridRetriever:  # The search engine that combines both search styles.
    def __init__(self) -> None:  # Runs once when the retriever is first created.
        self._client = chromadb.PersistentClient(path=str(CHROMA_DIR))  # Opens the on-disk vector database.
        try:  # Try to open our collection; it only exists after ingest has run.
            self._collection = self._client.get_collection(COLLECTION_NAME)  # Grabs the collection of embedded chunks.
        except Exception as exc:  # Catches the case where the collection hasn't been built yet (chromadb raises its own error type).
            raise RuntimeError(  # Replaces the library's error with a clearer instruction.
                f"Collection '{COLLECTION_NAME}' not found — run `python scripts/ingest.py` first."  # Tells the developer exactly what to do.
            ) from exc  # Keeps the original error attached for debugging.
        self._embedder = azure_embedding()  # Opens the connection used to embed incoming questions.
        self._chat = azure_chat()  # Opens the chat connection the reranker will use.
        self._load_corpus()  # Pulls every chunk into memory so keyword search can work.

    def _load_corpus(self) -> None:  # Loads all stored chunks and prepares the keyword index.
        data = self._collection.get(include=["documents", "metadatas"])  # Fetches every chunk's text and its citation details.
        self._ids: list[str] = data["ids"]  # The unique id of each chunk, in order.
        self._documents: list[str] = data["documents"] or []  # The text of each chunk, or an empty list if there are none.
        self._metadatas: list[dict] = [dict(m) for m in data["metadatas"] or []]  # Source and section info per chunk, copied into plain dictionaries.
        self._bm25 = BM25Okapi([_tokenize(d) for d in self._documents])  # Builds the keyword index from the word lists of every chunk.
        self._id_to_index = {id_: i for i, id_ in enumerate(self._ids)}  # A lookup from chunk id back to its position in the lists above.

    async def search(self, query: str, top_k: int = FINAL_TOP_K) -> list[Candidate]:  # The main entry point: question in, best chunks out.
        with _tracer.start_as_current_span("rag.search") as span:  # Starts a timed trace record for this whole search.
            span.set_attribute("query.len", len(query))  # Records the question's length (not the text, to stay private).
            span.set_attribute("vector_top_n", VECTOR_TOP_N)  # Records how many vector results we asked for.
            span.set_attribute("bm25_top_n", BM25_TOP_N)  # Records how many keyword results we asked for.
            span.set_attribute("final_k", top_k)  # Records how many results we intend to return.
            vector_ranked = await self._vector_search(query)  # Runs meaning-based search and waits for the results.
            bm25_ranked = self._bm25_search(query)  # Runs keyword search, which is instant and local.
            fused_ids = self._reciprocal_rank_fusion([vector_ranked, bm25_ranked])  # Merges both ranked lists into one combined ranking.
            candidates = [self._to_candidate(id_) for id_ in fused_ids[:CANDIDATES_BEFORE_RERANK]]  # Turns the top 8 merged ids into full result objects.
            results = await llm_rerank(query, candidates, self._chat, top_k=top_k)  # Asks the model to pick and order the genuinely best few.
            span.set_attribute("candidates", len(candidates))  # Records how many candidates went into reranking.
            span.set_attribute("results", len(results))  # Records how many survived it.
            return results  # Hands the final chunks back to the Policy plugin.

    async def _vector_search(self, query: str) -> list[str]:  # Finds chunks with a similar meaning to the question.
        vector = (await self._embedder.generate_embeddings([query]))[0]  # Turns the question into a number-vector and takes the first (only) result.
        results = self._collection.query(query_embeddings=[vector.tolist()], n_results=VECTOR_TOP_N)  # Asks the database for the 10 nearest chunks.
        return results["ids"][0]  # Returns just their ids, for the one query we sent.

    def _bm25_search(self, query: str) -> list[str]:  # Finds chunks that share actual words with the question.
        scores = self._bm25.get_scores(_tokenize(query))  # Scores every chunk on keyword overlap.
        ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:BM25_TOP_N]  # Sorts positions by score, highest first, and keeps the top 10.
        return [self._ids[i] for i in ranked_indices]  # Converts those positions back into chunk ids.

    @staticmethod  # Marks this as a plain helper that doesn't need access to the object's data.
    def _reciprocal_rank_fusion(rankings: list[list[str]]) -> list[str]:  # Merges several ranked lists into one fair combined ranking.
        scores: dict[str, float] = {}  # Starts an empty tally of points per chunk id.
        for ranking in rankings:  # Go through each input list (vector results, then keyword results).
            for rank, id_ in enumerate(ranking):  # Walk down that list, tracking each item's position.
                scores[id_] = scores.get(id_, 0.0) + 1.0 / (RRF_K + rank + 1)  # Award points that shrink the further down the list an item sits.
        return sorted(scores, key=lambda id_: scores[id_], reverse=True)  # Returns all ids sorted by total points, highest first.

    def _to_candidate(self, id_: str) -> Candidate:  # Rebuilds a full result object from just a chunk id.
        i = self._id_to_index[id_]  # Finds that chunk's position in our in-memory lists.
        meta = self._metadatas[i]  # Grabs its source and section details.
        return Candidate(id=id_, text=self._documents[i], source=meta["source"], section=meta["section"])  # Packages the id, text, and citation info together.


@lru_cache  # Ensures the expensive retriever is built once and reused for every later search.
def get_retriever() -> HybridRetriever:  # The single function other files call to get the search engine.
    return HybridRetriever()  # Builds it on the first call; returns the cached one afterwards.
