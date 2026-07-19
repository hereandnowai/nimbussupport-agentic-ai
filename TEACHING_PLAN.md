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
   uv init --python 3.13       # PyO3/pydantic-core have no wheels for 3.14 yet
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
   `.venv` exists, so you never see red `Import "semantic_kernel..." could not be resolved` underlines while teaching.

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
   >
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

## Phase 8 — Observability (optional, add-on)

Add **Langfuse** tracing so you can *see inside* every request — the prompt, the
answer, tokens, cost, the RAG search, and the guardrail's decision. This is
**additive**: everything below is inert unless `OBSERVABILITY_ENABLED=true`, so
the app is unchanged when it's off. Build it *after* the app works — never
before, or you'll debug two things at once. Full change record:
[OBSERVABILITY_PLAN.md](OBSERVABILITY_PLAN.md).

**The idea:** instrument with the OpenTelemetry *API* (a no-op until wired), and
turn the SDK on in exactly one place (`main.py`). So the spans you add to
`filters.py`/`retriever.py`/`chat.py` cost nothing until `setup_observability()`
runs.

### 1. Install packages & get Langfuse keys
```bash
cd backend
uv add opentelemetry-sdk opentelemetry-exporter-otlp-proto-http \
       opentelemetry-instrumentation-fastapi opentelemetry-instrumentation-httpx
```
Create a free **Langfuse Cloud** project → copy the public + secret keys → add to
`backend/.env` (see the `# Observability` block in `.env.example`).

### 2. `app/observability/redaction.py`
A span processor that scrubs card-number-like patterns before anything leaves the
app. No dependencies — type it first.

### 3. `app/observability/otel.py`
The single place the SDK is wired: builds the tracer, points the OTLP exporter at
Langfuse (Basic-auth header from your keys), 100% sampling, auto-instruments
FastAPI + httpx, excludes `/api/health` and the streaming-chunk spans. Imports
`redaction`.

### 4. `app/observability/__init__.py`
One line: exports `setup_observability` so `main.py` can import it cleanly.

### 5. Wire it in — `main.py` (2 lines)
Import `setup_observability` and call `setup_observability(app)` right after the
FastAPI app is created.

✅ **Checkpoint — app still boots identically with it OFF and ON:**
```bash
OBSERVABILITY_ENABLED=false uv run uvicorn app.main:app --port 8000   # regression: unchanged
uv run uvicorn app.main:app --port 8000                              # ON (keys in .env)
```

### 6. Add the custom spans (the signal that matters)
- `filters.py` — a `guardrail.check` span tagging each decision (`allow` /
  `blocked_card` / `denied_rbac`) with the user's role.
- `rag/retriever.py` — a `rag.search` span with the retrieval details.
- `routes/chat.py` — a `chat.turn` span carrying the **question and answer** and
  the **session id**, so Langfuse shows readable conversations.

✅ **Checkpoint — send one chat, then look in Langfuse:**
```bash
# login + ask a question (see Phase 6's curl), then open Langfuse →
# Sessions → your conversation shows the question, the answer, tokens & cost;
# a "someone else's order" question shows guardrail.check = denied_rbac.
```

**Off-switch / rollback:** `OBSERVABILITY_ENABLED=false`, or delete
`app/observability/` + the inserted lines. The app is byte-for-byte its old self.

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
| — | **Phase 8 — Observability (optional add-on)** | | |
| 20 | `uv add …` OTel + Langfuse keys       | telemetry setup   | keys in `.env`                       |
| 21 | `observability/redaction.py`         | PII scrub         | (used by otel)                         |
| 22 | `observability/otel.py`              | wire SDK→Langfuse | (used by main)                         |
| 23 | `observability/__init__.py`          | export setup      | import ok                              |
| 24 | `main.py` (+2 lines)                  | turn it on        | boots on **and** off                   |
| 25 | spans in `filters`/`retriever`/`chat` | the real signals | trace in Langfuse                      |

**Golden rule of the order:** never type a file before the files it imports.
That's why config → kernel → data → RAG → plugins → filter → agent → routes →
main. Each checkpoint fails loudly if a step was skipped, so you never debug a
big pile of code at the end — you catch it one file at a time.

---

# Part 2 — The story of each file

> Picture NimbusSupport as a **support desk you're building from an empty room**.
> Each file hires a colleague or installs a station. Read top to bottom — it's
> the same order you type them, and the story only moves forward.

### 1 · `config.py` — the office keys & address book

The very first thing any office needs is to know *where things are* and *who it
banks with*. This file walks in, opens the `.env` envelope (`load_dotenv`), and
pins the important addresses to the wall: where the documents live, where orders
and users are filed, the name of the knowledge shelf. It bundles the Azure
secrets into one tidy `Settings` card, and `@lru_cache` means it reads that
envelope **once** and hands everyone the same copy forever. Nobody in the
building looks up an address any other way — they all ask config.

### 2 · `kernel_setup.py` — hiring the brain, wiring the phone line

Now we call Azure OpenAI and set up two phone lines: one to the **chat** model
(the thinker) and one to the **embedding** model (the translator that turns text
into meaning-numbers). `build_kernel()` is the desk we drop the chat line onto —
a bare Kernel with a brain attached, ready for tools to be added later. If the
credentials in config are wrong, this is where the phone won't dial — which is
why we test it early.

### 3 · `auth.py` — the reception desk

Every visitor needs a badge. Reception reads `users.json` into memory, and when
someone shows a username + password (`login`), it checks the book, and if they
match, prints them a **token** (a random badge number) and remembers who's
wearing it. `get_user` later reads a badge and says who it belongs to and their
**role**. That role — customer or staff — is the single fact the security guard
will lean on later. `STAFF_ROLES` is just the list of badges allowed everywhere.

### 4 · `orders_data.py` — the filing cabinet

A quiet little room: it opens `orders.json` once and keeps every order in a
drawer called `ORDERS`. Two colleagues will use it — the Orders tool (to read an
order) and the security guard (to check *whose* order it is). Nothing clever;
just the source of truth for order records.

### 5 · `session.py` — the notepad for each conversation

Conversations need memory. For every chat thread, this keeps a `ChatSession`
notepad: who's talking, the running thread so follow-ups remember context, and
two scratch lists — the **citations** and **tool calls** gathered *this turn*.
`start_turn()` wipes the scratch lines clean before each new question.
`get_session` fetches the right notepad (or starts a fresh one). This notepad is
how the deep parts of the system quietly report back to the screen.

### 6 · `rag/retriever_types.py` — a shared label

Tiny but necessary: one `Candidate` label (id, text, source, section, score) so
the librarian and the picky assistant can pass search results back and forth
without arguing about formats. Type it first so the next files can borrow it.

### 7 · `rag/chunking.py` — tearing the manuals into index cards

The policy manuals are too big to search whole, so this tears each one along its
**headings** first (so a card never mixes two topics), then trims each piece to
about **700 characters with 100 of overlap** — the overlap means a sentence
split across two cards still makes sense on both. Out comes a stack of neat,
self-contained index cards.

### 8 · `rag/reranker.py` — the picky assistant

Give this assistant a question and a short stack of candidate cards, and it asks
the chat model one blunt question: *"put these in order, most useful first."* It
reads the model's answer, keeps the order, and hands back the best few. It's the
quality filter that turns "roughly relevant" into "actually the right passage."

### 9 · `rag/retriever.py` — the librarian who searches two ways

The heart of RAG. Ask a question and the librarian runs **two searches at once**:
a **meaning** search (embeds your question, finds the 10 closest cards in
ChromaDB) and a **keyword** search (BM25, the 10 best word-matches). It blends
the two rankings with **RRF** (a fair way to merge two lists), keeps the top 8,
then hands them to the picky assistant to cut down to the **final 4**. Broad net,
then precise pick.

### 10 · `rag/ingest.py` — stocking the shelves (run once)

Before the librarian can find anything, the shelves must be stocked. This takes
the index cards from chunking, sends them to the embedding line in **batches of
16** to get their meaning-numbers, and files each one in ChromaDB with its text
and its **citation** (which file, which section). Run it once and the knowledge
base exists; re-run it whenever the manuals change.

### 11 · `plugins/orders_plugin.py` — the orders tool on the belt

A simple tool the agent can reach for: give it an order id and it opens the
filing cabinet and reads back the status, items, tracking, or the refund owed.
It trusts that *whether you're allowed to see this order* was already decided
upstream — its only job is to look it up.

### 12 · `plugins/currency_plugin.py` — the pocket calculator

Another belt tool: convert an amount between currencies (USD, INR, EUR, GBP).
The agent chains it after a refund lookup — "how much is that in rupees?" — by
calling `get_rate` then `convert`. Fixed demo rates today; a real exchange-rate
API tomorrow, same shape.

### 13 · `plugins/policy_plugin.py` — the policy tool (the door to RAG)

This is how the agent asks the library a question. It hands the query to the
librarian, and — importantly — jots every source it used onto the session
notepad as a **citation**, so the screen can show where the answer came from. If
the library finds nothing, it says `NO_MATCH` plainly, and the agent will admit
it doesn't know rather than guess.

### 14 · `filters.py` ⭐ — the security guard at the door

The most important colleague. This guard stands between the agent and **every**
tool, and checks each attempt *before* it runs: it writes the attempt in the
logbook (the trace you see on screen), **blocks** anything mentioning card
numbers or CVV outright, and enforces the rule that a customer may only open
**their own** orders while staff may open any. Because the guard is code — not a
polite instruction to the model — no amount of clever wording talks past them.

### 15 · `agent.py` — assembling the actual agent

Now we put the person together. Take a fresh kernel (brain), clip on all three
belt tools (Orders, Currency, Policy), post the security guard at the door, and
hand over the **rulebook** (the instructions: answer only from the tools, cite
your sources, never touch card data, say when you don't know). Auto tool-choice
means the agent decides for itself which tool a question needs. One assembled
NimbusSupport, ready per conversation.

### 16 · `routes/auth.py` — the login window

The first window customers reach: hand in username + password, and it asks
reception to check them and returns a badge (token) plus your name and role.
That badge rides along on every message afterwards.

### 17 · `routes/chat.py` — the chat window (and the live stream)

The main window. A message arrives with its badge; the window verifies it, wakes
the agent, and — this is the trick — **streams the answer back as it's written**.
Each token, each tool call, each citation is sent the instant it happens as a
Server-Sent Event, so the customer watches the reply appear live. If the content
shield or anything else trips, it sends a calm error instead of leaking the
machinery.

### 18 · `main.py` — opening the building

Finally, unlock the doors. This creates the FastAPI app, opens it to the
frontend (CORS), hangs both windows on the wall (the login and chat routers), and
adds a small `/api/health` peephole so you can check from outside whether the
knowledge shelves are stocked. Run it, and the support desk is open for business.

---

**The whole story in one breath:** config hands out the keys, the brain gets
hired and the shelves get stocked, reception badges the visitor, the agent picks
a tool, the guard checks it, the librarian finds the passage, and the answer
streams back through the window — live, cited, and only ever showing what the
visitor is allowed to see.

---

# Part 3 — The story of observability

> The support desk works. But nobody can *see* what happens inside a
> conversation once the door closes. So we install **CCTV** — cameras that
> record every step of every request, and send the footage to a control room
> (**Langfuse**) we can review any time. Nothing about how the desk *works*
> changes; we only add cameras. And there's a master switch — flip it off and
> the cameras simply aren't there.

### 19 · `observability/redaction.py` — the privacy blur on the lens

Before any footage leaves the building, this quietly blurs out anything that
looks like a card number — a privacy filter on the camera itself. Even though
the guard already blocks card data at the door, the camera promises never to
record it either. Belt and suspenders.

### 20 · `observability/otel.py` — the camera control room wiring

The one room where all the cameras are actually switched on and pointed at
Langfuse. It reads the master switch (`OBSERVABILITY_ENABLED`) — if it's off, it
does nothing and leaves. If it's on, it builds the feed: authenticates to
Langfuse with your keys, records **100%** of requests, auto-installs cameras on
the front door (FastAPI) and the outbound calls to the AI (httpx), and — to keep
the footage watchable — skips the boring health-check pings and the hundreds of
tiny streaming frames. The privacy blur is wired in first, so it scrubs before
anything is sent.

### 21 · `observability/__init__.py` — the one labelled switch

A single, clean handle — `setup_observability` — so the rest of the building can
flip the whole camera system on with one line, without knowing any of the wiring
behind the wall.

### The cameras themselves (added inside existing rooms)

These are just lenses clipped onto rooms that already exist — they see, they
don't change anything:

- **In `main.py`** — one line flips the master switch on as the building opens.
- **In `filters.py`** (the guard) — a camera on the security desk that records
  every decision: *allowed*, *blocked (card)*, or *denied (not your order)*.
  This is the footage a compliance team actually wants.
- **In `rag/retriever.py`** (the librarian) — a camera that logs each search:
  how wide it cast the net, how many passages came back.
- **In `routes/chat.py`** (the chat window) — the main camera. It captures the
  **question** and the **final answer** as one clean clip, tagged with the
  conversation so the control room can replay a whole chat in order.

**What you gain:** open Langfuse and, for any question ever asked, replay exactly
what was said, what the AI read, what it answered, what it cost, and every guard
decision along the way — the difference between *"the AI did something weird"*
and *"here's precisely what it did, and why."* And because it's all just cameras
behind a switch, flipping `OBSERVABILITY_ENABLED=false` returns the desk to
exactly how it ran before — no cameras, no change.
