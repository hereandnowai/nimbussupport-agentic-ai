# NimbusSupport — Agentic AI Customer-Support Copilot

> **HERE AND NOW AI** — _"AI is Good"_
> [hereandnowai.com](https://hereandnowai.com)

A teaching-grade, industry-pattern customer-support agent for a fictional
electronics retailer (NimbusMart). Built with **Semantic Kernel**, **FastAPI**,
and a **React + Vite** frontend, it demonstrates the security and retrieval
patterns real production AI agents rely on — role-based access control,
guardrails enforced in code, hybrid RAG, and full tool-call transparency.

---

## ✨ What it demonstrates

- **RBAC outside the prompt** — a Semantic Kernel `FUNCTION_INVOCATION` filter
  enforces "customers see only their own orders; staff see all," so prompt
  injection can't reach it.
- **Guardrails in code** — card data (numbers, CVV) is hard-blocked for every
  role, including admins.
- **Hybrid RAG** — dense vector search (Chroma) + sparse keyword search (BM25),
  fused with Reciprocal Rank Fusion, then narrowed by an LLM reranker.
- **Grounded, cited answers** — the agent answers only from the policy library
  and says "I don't know" rather than guessing.
- **Streaming transparency** — tokens, tool calls, and citations stream to the
  UI as Server-Sent Events; every tool call (including blocked ones) is shown.

## 🏗️ Architecture

```
frontend/   React + Vite chat UI (login, streaming chat, tool-call trace)
backend/    FastAPI + Semantic Kernel agent
  app/
    config.py         settings & paths
    kernel_setup.py   Azure OpenAI connectors + Kernel factory
    auth.py           mock users, tokens
    filters.py        ⭐ RBAC + card-data guardrail
    agent.py          assembles the agent (kernel + plugins + filter)
    plugins/          Orders, Currency, Policy (RAG) tools
    rag/              chunking → embed → hybrid retrieve → rerank
    routes/           /api/login, /api/chat/stream
    data/             orders.json, users.json, policy documents
```

## 🚀 Quick start

```bash
# 1. Backend deps + credentials
cd backend
uv sync
cp .env.example .env          # then fill in your Azure OpenAI keys

# 2. Build the knowledge base (once)
uv run python -m app.rag.ingest

# 3. Frontend deps
cd ../frontend
npm install
cp .env.example .env

# 4. Start both servers together (from project root)
cd ..
./start.sh                    # frontend :5173 · backend :8000
```

Open **http://localhost:5173** and sign in with a demo account (click a card on
the login screen — e.g. `riya` / `riya123`).

## 📚 Companion docs

- **[TEACHING_PLAN.md](TEACHING_PLAN.md)** — step-by-step live-build order with
  terminal checkpoints for each file.
- **[DEMO_QUESTIONS.md](DEMO_QUESTIONS.md)** — questions per role that showcase
  RBAC, guardrails, and RAG.

## 🔒 Configuration

Secrets live in `backend/.env` (Azure OpenAI credentials) and are **never**
committed — see `.env.example` for the required keys. Ports are configured in
`frontend/.env`.

---

## 📬 Contact

**HERE AND NOW AI** — building AI that is Good.
🌐 [hereandnowai.com](https://hereandnowai.com)

Licensed under the [MIT License](LICENSE).
