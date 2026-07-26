"""FastAPI entrypoint. Run with:
    uv run --python 3.13 uvicorn app.main:app --reload --port 8000
"""
from fastapi import FastAPI  # The web framework that turns Python functions into web endpoints.
from fastapi.middleware.cors import CORSMiddleware  # Lets a browser page on another address call this backend safely.
from app.config import COLLECTION_NAME, get_settings  # Our vector-database collection name and settings reader.
from app.routes.auth import router as auth_router  # The group of login-related endpoints.
from app.routes.chat import router as chat_router  # The group of chat-related endpoints.
from app.observability import setup_observability  # Turns on tracing/monitoring if it's switched on in .env.

app = FastAPI(title="NimbusMart Support Agent")  # Creates the web application object that serves all our endpoints.
setup_observability(app)  # Attaches tracing; does nothing unless OBSERVABILITY_ENABLED=true in .env.

app.add_middleware(  # Adds a layer that inspects every request before it reaches our code.
    CORSMiddleware,  # Specifically the cross-origin layer, so the React app is allowed to call us.
    allow_origins=list(get_settings().cors_origins),  # Only these website addresses may call this backend.
    allow_methods=["*"],  # Allow every HTTP method (GET, POST, and so on).
    allow_headers=["*"],  # Allow every request header, including our Authorization token.
)

app.include_router(auth_router, prefix="/api")  # Mounts the login endpoints under /api, e.g. /api/login.
app.include_router(chat_router, prefix="/api")  # Mounts the chat endpoints under /api, e.g. /api/chat/stream.


@app.get("/api/health")  # Registers a GET endpoint at /api/health for quick "is the server alive?" checks.
def health() -> dict:  # The function that runs whenever someone visits that address.
    from app.config import CHROMA_DIR  # Imported here (not at the top) so startup stays fast.
    import chromadb  # The vector-database library, also imported only when this check runs.

    try:  # Try to inspect the database; if anything goes wrong we don't want to crash.
        client = chromadb.PersistentClient(path=str(CHROMA_DIR))  # Opens the on-disk vector database.
        names = {c.name for c in client.list_collections()}  # Collects the names of every collection it contains.
        indexed = COLLECTION_NAME in names  # True if our knowledge-base collection has been built.
    except Exception:  # If the database is missing or unreadable for any reason...
        indexed = False  # ...just report that the knowledge base isn't ready.
    return {"status": "ok", "knowledge_base_indexed": indexed}  # Sends both facts back as JSON.
