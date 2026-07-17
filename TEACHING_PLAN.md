# NimbusSupport — Live-Build Teaching Plan

A step-by-step order for building the **backend** live in class, bottom-up, so
every file you type only depends on files that already exist. After each group
there's a **terminal checkpoint** — a one-line command that proves what you just
wrote actually works before you move on.

**Given to students up front (do not type live):**

- The whole `frontend/` folder
- The `backend/app/data/` folder (`orders.json`, `users.json`, `documents/`)

**You type live:** everything else in `backend/`.

> Run every backend command from inside the `backend/` folder:
> `cd backend`
> Each checkpoint uses `uv run …` so it executes inside the project's virtual environment.

---

## Phase 0 — Project setup (before any app code)

1. **Initialize the project**

   ```bash
   cd backend
   uv init
   uv python pin 3.13          # PyO3/pydantic-core have no wheels for 3.14 yet
   ```
2. **Add dependencies** (one line — explain each as it installs)

   ```bash
   uv add semantic-kernel fastapi uvicorn python-dotenv chromadb rank-bm25 langchain-text-splitters
   ```

   - `semantic-kernel` — the agent framework (kernel, plugins, filters)
   - `fastapi` + `uvicorn` — the web API and the server that runs it
   - `python-dotenv` — loads secrets from `.env`
   - `chromadb` — the vector database for RAG
   - `rank-bm25` — keyword search, the other half of hybrid retrieval
   - `langchain-text-splitters` — markdown-aware chunking
3. **Point VS Code at the project's environment** — do this NOW, the moment the
   `.venv` exists, so you never see red `Import "semantic_kernel..." could not be
   resolved` underlines while teaching.

   Create **`.vscode/settings.json`** at the project root with:

   ```json
   {
       "python-envs.defaultEnvManager": "ms-python.python:system",
       "python.defaultInterpreterPath": "${workspaceFolder}/backend/.venv/bin/python",
       "python.analysis.extraPaths": ["backend/.venv/lib/python3.13/site-packages"]
   }
   ```

   - `python.defaultInterpreterPath` — tells VS Code to run and type-check with
     the project's Python 3.13 venv, not the system Python.
   - `python.analysis.extraPaths` — tells Pylance exactly where the installed
     packages live, so `semantic_kernel`, `dotenv`, etc. resolve. **This is the
     line that clears the import errors.**

   Then reload the window: `Cmd+Shift+P` → **Developer: Reload Window**. The
   red underlines disappear. (The status bar, bottom-right, should read
   `3.13.x ('.venv')` — if it still shows another version, click it and pick
   `./backend/.venv/bin/python`.)

   > If you ever pin a different Python version, update `python3.13` in the
   > `extraPaths` line to match (e.g. `python3.12`).
4. **Create `backend/.env`** with your Azure OpenAI credentials:

   ```
   AZURE_OPENAI_API_KEY=...
   AZURE_OPENAI_ENDPOINT=https://....openai.azure.com/
   AZURE_OPENAI_MODEL=...
   AZURE_OPENAI_API_VERSION=...
   AZURE_OPENAI_EMBEDDING_MODEL=...
   ```
5. **Drop in the given `app/data/` folder** now, so later checkpoints can read it.

   ✅ **Checkpoint — environment is alive:**

   ```bash
   uv run python -c "print('env ok')"
   ```

---

## Phase 1 — Foundation: config & Azure connection

### 1. `app/config.py`

The single source of truth: file paths + settings loaded once from `.env`.
Everything else imports from here, so it comes first.

✅ **Checkpoint — settings load and paths resolve:**

```bash
uv run python -c "from app.config import get_settings, USERS_PATH; print(get_settings().azure_openai_endpoint or 'NO ENDPOINT'); print(USERS_PATH)"
```

*You should see your endpoint URL and the path to `users.json`. If the endpoint
is blank, the `.env` isn't being found.*

### 2. `app/kernel_setup.py`

Builds the Azure chat + embedding connectors and the Kernel factory.

✅ **Checkpoint — Azure credentials actually work:**

```bash
uv run python -c "from app.kernel_setup import build_kernel; print('kernel built:', build_kernel())"
```

*If this fails with "endpoint … input is empty" or an auth error, fix `.env`
before going further — nothing downstream can work without it.*

---

## Phase 2 — Identity & data (uses the given `data/` folder)

### 3. `app/auth.py`

Mock users, login, and bearer tokens. Reads `data/users.json`.

✅ **Checkpoint — login returns a token and resolves a user:**

```bash
uv run python -c "from app.auth import login, get_user; t=login('riya','riya123'); print('token:', t[:12], '…'); print(get_user(t))"
```

### 4. `app/orders_data.py`

Loads `data/orders.json` once, shared by the orders plugin and the RBAC filter.

✅ **Checkpoint — orders load, and each has a `customer_id` (needed for RBAC):**

```bash
uv run python -c "from app.orders_data import ORDERS; print(len(ORDERS), 'orders'); print('A1001 owner:', ORDERS['A1001']['customer_id'])"
```

### 5. `app/session.py`

Per-conversation state (thread memory, logged-in user, citations, tool calls).

✅ **Checkpoint — a session can be created and reset:**

```bash
uv run python -c "from app.session import get_session; s=get_session('demo'); s.start_turn(); print(s)"
```

---

## Phase 3 — The RAG pipeline (retrieve → rerank → ingest)

### 6. `app/rag/retriever_types.py`

The shared `Candidate` dataclass. Tiny, no dependencies — type it first so the
next two files can import it.

### 7. `app/rag/chunking.py`

Markdown-aware chunking: split on headers, then bound by size with overlap.

✅ **Checkpoint — the knowledge base chunks cleanly:**

```bash
uv run python -c "from app.rag.chunking import chunk_all; from app.config import DOCUMENTS_DIR; c=chunk_all(DOCUMENTS_DIR); print(len(c), 'chunks'); print('first:', c[0].source, '§', c[0].section)"
```

### 8. `app/rag/reranker.py`

LLM-based reranking of candidates (the "precise" second stage).

### 9. `app/rag/retriever.py`

Hybrid retrieval: dense (Chroma) + sparse (BM25) → RRF fusion → rerank.
*(No checkpoint yet — it needs the index, which we build in the next step.)*

### 10. `app/rag/ingest.py`

Chunks → embeds → writes the persistent Chroma collection.

✅ **Checkpoint — BUILD THE INDEX (run this once; ~30–60s):**

```bash
uv run python -m app.rag.ingest
```

*You should see `Ingested NN chunks into 'nimbusmart_support_kb'`.*

✅ **Checkpoint — retrieval returns real sources:**

```bash
uv run python -c "import asyncio; from app.rag.retriever import get_retriever; hits=asyncio.run(get_retriever().search('can I return opened earbuds?')); print([(h.source, h.section) for h in hits])"
```

*This is the whole RAG pipeline firing end-to-end — a great "it's alive" moment.*

---

## Phase 4 — The tools (plugins the agent can call)

### 11. `app/plugins/orders_plugin.py`

Native order lookup by ID.

✅ **Checkpoint:**

```bash
uv run python -c "from app.plugins.orders_plugin import OrdersPlugin; print(OrdersPlugin().status('A1001'))"
```

### 12. `app/plugins/currency_plugin.py`

Currency conversion (fixed demo rates).

✅ **Checkpoint:**

```bash
uv run python -c "from app.plugins.currency_plugin import CurrencyPlugin; print('USD→INR:', CurrencyPlugin().get_rate('USD','INR'))"
```

### 13. `app/plugins/policy_plugin.py`

Wraps the retriever as a tool and records citations on the session.

✅ **Checkpoint — it imports (behavior is tested through the agent later):**

```bash
uv run python -c "from app.plugins.policy_plugin import PolicyPlugin; print('policy plugin ok')"
```

---

## Phase 5 — Security & assembly

### 14. `app/filters.py` ⭐ (the security centerpiece)

The `FUNCTION_INVOCATION` filter: audit log + card-data block + RBAC on orders.
Spend time here — this is the file the whole RBAC story hangs on.

✅ **Checkpoint — it imports:**

```bash
uv run python -c "from app.filters import register_guardrail_filter; print('guardrail ok')"
```

### 15. `app/agent.py`

Assembles the agent: kernel + all three plugins + the guardrail filter +
the grounding instructions.

✅ **Checkpoint — a full agent builds for a logged-in user:**

```bash
uv run python -c "from app.session import get_session; from app.auth import login, get_user; from app.agent import build_agent; s=get_session('t'); s.user=get_user(login('riya','riya123')); print('agent:', build_agent(s).name)"
```

---

## Phase 6 — The web API

### 16. `app/routes/auth.py`

`POST /api/login`.

### 17. `app/routes/chat.py`

`POST /api/chat/stream` — the SSE streaming endpoint.

### 18. `app/main.py`

FastAPI entrypoint: CORS + wires both routers + `/api/health`.

✅ **Checkpoint — START THE SERVER:**

```bash
uv run uvicorn app.main:app --reload --port 8000
```

✅ **Checkpoint — in a SECOND terminal, confirm health + the index:**

```bash
curl -s http://localhost:8000/api/health
```

*Expect `{"status":"ok","knowledge_base_indexed":true}`. If `indexed` is
`false`, re-run the ingest step from Phase 3.*

✅ **Checkpoint — full RBAC proof from the terminal (great to show live):**

```bash
# log in as riya, then ask about her own order vs. someone else's
TOKEN=$(curl -s -X POST http://localhost:8000/api/login -H "Content-Type: application/json" -d '{"username":"riya","password":"riya123"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")

echo "--- her own order A1001 (allowed):"
curl -sN -X POST http://localhost:8000/api/chat/stream -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" -d '{"conversation_id":"c1","message":"status of order A1001?"}' | grep -E "blocked|token" | head

echo "--- someone else's order A1002 (denied):"
curl -sN -X POST http://localhost:8000/api/chat/stream -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" -d '{"conversation_id":"c2","message":"status of order A1002?"}' | grep -E "blocked" | head
```

---

## Phase 7 — Frontend (already given to students)

The frontend is pre-built. Students only run it:

```bash
cd frontend
npm install        # first time only
npm run dev        # opens http://localhost:5173
```

Or, from the project root, start **both** servers at once:

```bash
./start.sh
```

✅ **Final checkpoint:** open `http://localhost:5173`, sign in with a demo
account (click a card on the login screen), and run the questions in
[DEMO_QUESTIONS.md](DEMO_QUESTIONS.md).

---

## One-page build order (cheat sheet)

| #  | File                                   | Teaches           | Checkpoint                             |
| -- | -------------------------------------- | ----------------- | -------------------------------------- |
| 0  | `uv init` + `uv add …` + `.env` | project setup     | `python -c "print('env ok')"`        |
| 1  | `config.py`                          | settings & paths  | print endpoint                         |
| 2  | `kernel_setup.py`                    | Azure connectors  | `build_kernel()`                     |
| 3  | `auth.py`                            | login & tokens    | `login('riya',…)`                   |
| 4  | `orders_data.py`                     | order records     | print`customer_id`                   |
| 5  | `session.py`                         | per-turn state    | `get_session()`                      |
| 6  | `rag/retriever_types.py`             | shared type       | (imported next)                        |
| 7  | `rag/chunking.py`                    | chunking          | `chunk_all()` count                  |
| 8  | `rag/reranker.py`                    | LLM rerank        | (used by retriever)                    |
| 9  | `rag/retriever.py`                   | hybrid search     | (after ingest)                         |
| 10 | `rag/ingest.py`                      | build the index   | **run ingest** + search          |
| 11 | `plugins/orders_plugin.py`           | order tool        | `.status('A1001')`                   |
| 12 | `plugins/currency_plugin.py`         | currency tool     | `.get_rate()`                        |
| 13 | `plugins/policy_plugin.py`           | RAG tool          | import ok                              |
| 14 | `filters.py` ⭐                      | RBAC + guardrails | import ok                              |
| 15 | `agent.py`                           | assemble agent    | `build_agent()`                      |
| 16 | `routes/auth.py`                     | login endpoint    | (server)                               |
| 17 | `routes/chat.py`                     | streaming chat    | (server)                               |
| 18 | `main.py`                            | FastAPI app       | **run server** + `/api/health` |
| 19 | frontend (given)                       | run the UI        | open`:5173`                          |

**Golden rule of the order:** never type a file before the files it imports.
That's why config → kernel → data → RAG → plugins → filter → agent → routes →
main. Each checkpoint fails loudly if a step was skipped, so you never debug a
big pile of code at the end — you catch it one file at a time.
