"""Central settings, loaded once from the repo-root .env (same vars the
day-9 through day-12 course activities already use — no new keys needed)."""
import os  # Lets us read environment variables (settings that live outside the code).
from dataclasses import dataclass  # A shortcut for making simple classes that just hold data.
from functools import lru_cache  # Remembers a function's result so it only ever runs once.
from pathlib import Path  # A friendly way to build and handle file/folder paths.
from dotenv import load_dotenv  # Loads secret values from a .env file into environment variables.

load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # Reads backend/.env so os.getenv below can find our API keys.

BACKEND_DIR = Path(__file__).resolve().parents[1]  # The absolute path of the "backend" folder (this file's grandparent).
CHROMA_DIR = BACKEND_DIR / "chroma_db"  # Folder where the vector database stores its files on disk.
DOCUMENTS_DIR = Path(__file__).resolve().parent / "data" / "documents"  # Folder holding the markdown knowledge-base documents.
ORDERS_PATH = Path(__file__).resolve().parent / "data" / "orders.json"  # File holding our fake order records.
USERS_PATH = Path(__file__).resolve().parent / "data" / "users.json"  # File holding our fake login accounts.
COLLECTION_NAME = "nimbusmart_support_kb"  # The name of the table/collection inside the vector database.


@dataclass(frozen=True)  # Auto-writes the class boilerplate; "frozen" makes the values read-only after creation.
class Settings:  # A small container holding every configuration value the app needs.
    azure_openai_api_key: str  # The secret password used to call Azure OpenAI.
    azure_openai_endpoint: str  # The web address of your Azure OpenAI resource.
    azure_openai_model: str  # Name of the chat model deployment (the "brain" that writes replies).
    azure_openai_api_version: str  # Which version of the Azure API we're speaking.
    azure_openai_embedding_model: str  # Name of the model that turns text into number vectors for search.
    cors_origins: tuple[str, ...] = (  # Which website addresses are allowed to call this backend from a browser.
        "http://localhost:5173",  # The default address of the React dev server.
        "http://localhost:5174",  # A backup port, used if 5173 is already taken.
        "http://localhost:5175",  # Another backup port, same reason.
    )


@lru_cache  # Makes this function run only the first time; later calls reuse the same Settings object.
def get_settings() -> Settings:  # The single function every other file calls to read configuration.
    return Settings(  # Builds the Settings container from environment variables.
        azure_openai_api_key=os.getenv("AZURE_OPENAI_API_KEY", ""),  # Reads the key, or an empty string if it's missing.
        azure_openai_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),  # Reads the endpoint URL, or empty if missing.
        azure_openai_model=os.getenv("AZURE_OPENAI_MODEL", ""),  # Reads the chat model name, or empty if missing.
        azure_openai_api_version=os.getenv("AZURE_OPENAI_API_VERSION", ""),  # Reads the API version, or empty if missing.
        azure_openai_embedding_model=os.getenv("AZURE_OPENAI_EMBEDDING_MODEL", ""),  # Reads the embedding model name, or empty if missing.
    )
