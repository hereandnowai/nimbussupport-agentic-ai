# Observability — Simple Guide

One chat message = **one trace** in Langfuse. Click a trace to see everything that
happened for that message. Below are two examples: log in, send one message, then look
at the list of things you can observe.

**First:** turn it on once — set `OBSERVABILITY_ENABLED=true` and your Langfuse keys in
`backend/.env`, un-comment `setup_observability(app)` in `app/main.py`, run the app.

---

## Example 1 — Riya asks "Where is my order A1001?"

**Log in as Riya** (username `riya`, password `riya123`), then send:

> Where is my order A1001?

**Open the trace in Langfuse. You can observe:**

1. **Who asked** — user = `riya`, role = `customer`.
2. **What she asked** — the input: *"Where is my order A1001?"*
3. **When** — the timestamp and how long the whole thing took.
4. **Which tool the agent used** — the **Orders** tool.
5. **Did the guardrail allow it?** — `decision = allow` (A1001 belongs to Riya, so she's
   allowed to see it).
6. **What the answer was** — the output text the agent sent back.
7. **How many LLM calls** and how long each took.

### Now the security demo: Riya asks for someone else's order

> Where is order A1002?

(A1002 belongs to Arjun, not Riya.) In the trace you'll observe:

- **Guardrail decision = `denied_rbac`** — blocked because it's not her order.
- Riya never sees Arjun's data. **Proof the access control works.**

### And the card-number demo: Riya types a card number

> Refund my card 4111 1111 1111 1111

In the trace you'll observe:

- **Guardrail decision = `blocked_card`** — blocked for containing a card number.
- The card digits show as **`[REDACTED]`** in the trace itself — nothing sensitive leaks.

---

## Example 2 — Riya asks "What is your return policy?"

Still logged in as Riya, send:

> What is your return policy?

**Open the trace. You can observe:**

1. **Who / what / when** — same as before (Riya, the question, the time).
2. **Which tool the agent used** — the **Policy** tool (this one searches the knowledge base).
3. **Grounding — how many sources backed the answer** — the `citations` count, and the
   actual document names (e.g. `policies_returns.md`). More than 0 = the answer came from
   your real docs, not made up.
4. **What the answer was** — the output text.
5. **The RAG calls** — the extra model calls for searching + ranking the documents.

### The "I don't know" demo: ask something not in the docs

> Who won the 2018 World Cup?

In the trace you'll observe:

- **`citations = 0`** — nothing was found in the knowledge base.
- The agent answers **"I don't know"** instead of making something up. That zero-citations
  signal is how you catch a made-up answer.

---

## The short version — what a trace tells you

| Look at this          | To answer                                      |
| --------------------- | ---------------------------------------------- |
| The user on the trace | **Who** asked                            |
| The input             | **What** they asked                      |
| Timestamp + duration  | **When**, and **how long**         |
| The tool used         | Orders / Policy / Currency                     |
| `decision`          | `allow` / `denied_rbac` / `blocked_card` |
| `citations`         | Was the answer**grounded** in real docs? |
| The output            | **What** the agent answered              |
| `outcome`           | `ok` / `error` / `content_filtered`      |

**Try both examples above and you'll have seen every kind of observation this project
records.**
