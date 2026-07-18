# Observability Layer — Change Record & Plan (Langfuse Cloud)

> **Status: FINAL PROPOSAL for review. Nothing has been built yet.**
> Decisions are locked: **Langfuse Cloud**, **100% capture**, **prompts +
> completions in full**, **no Prometheus/Grafana**. This is the exact record of
> every file created or modified. Approve, then we build.

---

## 1. What we're using and why

| Tool | Role | Analogy |
|------|------|---------|
| **OpenTelemetry** | The **pipe** — how the app emits telemetry and ships it out. No UI. | The postal system |
| **Langfuse Cloud** | The **destination + UI** — stores and shows every LLM call: prompt, completion, tokens, cost, tool calls, retrieved chunks, grouped by conversation. | A detailed diary of every AI conversation |

**Prometheus is dropped** — it only stores numbers, can't show prompts, and is an
ops tool for fleet metrics we don't need. Langfuse derives tokens & cost itself.

```
  NimbusSupport (Semantic Kernel — already speaks OpenTelemetry)
        │   OpenTelemetry (OTLP over HTTPS)
        ▼
   Langfuse Cloud  →  prompts · completions · tokens · cost · traces · sessions
```

## 2. The one idea that keeps this safe

**Instrument with the OTel API; wire the SDK in one place.**
The spans we add inside `filters.py`, `retriever.py`, `chat.py` are **no-ops that
cost nothing** until `main.py` calls `setup_observability()`. With
`OBSERVABILITY_ENABLED=false` everything is inert — **existing behavior never
changes; code is only wrapped, never rewritten.**

## 3. What you'll see in Langfuse for one question

*"Can I return my fridge?"* becomes a **trace**: the exact prompt sent to Azure,
the streamed completion, **token counts + $ cost**, each **tool call** (Orders,
Policy), the **retrieved chunks**, and the **guardrail decision** — all grouped
into a **session** per conversation.

## 4. NEW files (created — zero disturbance)

| File | Purpose | ~LOC |
|------|---------|------|
| `backend/app/observability/__init__.py` | exports `setup_observability` | 3 |
| `backend/app/observability/otel.py` | TracerProvider + OTLP exporter to Langfuse + auto-instrumentors + 100% sampler | ~55 |
| `backend/app/observability/redaction.py` | span processor that scrubs card/PII patterns before export | ~30 |

That's it — no `metrics.py`, no `docker-compose`, no Collector. Cloud handles storage + UI.

## 5. MODIFIED files (the exact touches)

> All changes are **insertions** (additive). No existing line is deleted or
> rewritten. Line numbers are the **current** anchors; later lines shift down.

| # | File | Where | Lines | What |
|---|------|-------|-------|------|
| A | `pyproject.toml` | after line 13 (deps) | +4 | OTel packages |
| B | `backend/.env.example` | end of file | +8 | Langfuse keys + flags |
| C | `app/main.py` | after 8, after 10 | +2 | import + `setup_observability(app)` |
| D | `app/filters.py` | after 12; inside `guard` 26–46 | ~+8 | guardrail span + decision attributes |
| E | `app/rag/retriever.py` | after 11; inside `search` 45–50 | ~+7 | `rag.search` span + attributes |
| F | `app/routes/chat.py` | after 16; inside `_stream` 34, 46–54 | ~+6 | `chat.turn` span + role + error status |

**Total edit to existing code: ~27 inserted lines across 6 files. Zero lines changed or removed.**
`config.py` is **not** touched.

---

### A · `pyproject.toml` — dependencies (insert after line 13)
```toml
    "opentelemetry-sdk>=1.27.0",
    "opentelemetry-exporter-otlp-proto-http>=1.27.0",
    "opentelemetry-instrumentation-fastapi>=0.48b0",
    "opentelemetry-instrumentation-httpx>=0.48b0",
```

### B · `backend/.env.example` — append (real keys go in `.env`, never here)
```
# ---- Observability (Langfuse Cloud via OpenTelemetry) ----
OBSERVABILITY_ENABLED=true
LANGFUSE_PUBLIC_KEY=pk-lf-xxxxxxxx
LANGFUSE_SECRET_KEY=sk-lf-xxxxxxxx
LANGFUSE_HOST=https://us.cloud.langfuse.com
OTEL_SERVICE_NAME=nimbussupport-backend
SEMANTICKERNEL_EXPERIMENTAL_GENAI_ENABLE_OTEL_DIAGNOSTICS=true
SEMANTICKERNEL_EXPERIMENTAL_GENAI_ENABLE_OTEL_DIAGNOSTICS_SENSITIVE=true
```
> `..._SENSITIVE=true` is what captures the actual prompts & completions. Safe
> here because (a) card data is already blocked at the guard, and (b) the
> redaction processor scrubs anything card-like before it leaves the app.

### C · `app/main.py`
- **After line 8** (imports): `from app.observability import setup_observability`
- **After line 10** (`app = FastAPI(...)`): `setup_observability(app)   # no-op unless enabled`

### D · `app/filters.py`  (the security signal — the demo highlight)
- **After line 12**:
  ```python
  from opentelemetry import trace
  _tracer = trace.get_tracer("nimbus.guardrail")
  ```
- **Inside `guard` (26–46)** — wrap the existing body in a span; at the decision
  points that already exist, tag the span (no logic changed):
  ```python
  with _tracer.start_as_current_span("guardrail.check") as span:
      span.set_attribute("tool.plugin", context.function.plugin_name)
      span.set_attribute("tool.function", context.function.name)
      span.set_attribute("user.role", getattr(session.user, "role", "anon"))
      # card block  → span.set_attribute("decision", "blocked_card")
      # rbac deny   → span.set_attribute("decision", "denied_rbac")
      # success     → span.set_attribute("decision", "allow")
  ```

### E · `app/rag/retriever.py`
- **After line 11**:
  ```python
  from opentelemetry import trace
  _tracer = trace.get_tracer("nimbus.rag")
  ```
- **Inside `search` (45–50)** — wrap in a span with retrieval details:
  ```python
  with _tracer.start_as_current_span("rag.search") as span:
      span.set_attribute("query.len", len(query))
      span.set_attribute("vector_top_n", VECTOR_TOP_N)
      span.set_attribute("bm25_top_n", BM25_TOP_N)
      span.set_attribute("final_k", top_k)
      # ... existing body unchanged ...
  ```

### F · `app/routes/chat.py`
- **After line 16**:
  ```python
  from opentelemetry import trace
  _tracer = trace.get_tracer("nimbus.chat")
  ```
- **Inside `_stream` (from line 34)** — open a `chat.turn` span carrying
  `conversation_id` and `user.role`; on the existing `except` branches (46–54)
  set the span's error status. Wraps existing code; changes none of it.

## 6. How `otel.py` talks to Langfuse (for your understanding)

- Builds the OTLP endpoint from `LANGFUSE_HOST` (`.../api/public/otel`).
- Authenticates with an `Authorization: Basic <base64(public:secret)>` header
  built from your two keys.
- **100% sampling** (`AlwaysOnSampler`) — every request fully recorded.
- `BatchSpanProcessor` → **non-blocking**: the request never waits on telemetry;
  if Langfuse is unreachable, the app degrades silently.
- Enables Semantic Kernel's GenAI diagnostics so **prompts, completions, and
  token counts** flow automatically — plus our three custom spans.

## 7. Security & privacy

- Real keys live only in `backend/.env` (**gitignored**); `.env.example` has
  placeholders. ⚠️ Rotate the secret key in Langfuse Settings if it was exposed.
- **Redaction span processor** scrubs card/PII patterns before export — defense
  in depth over the guard that already blocks card data.
- Span attributes use **`role`, never `username`/user-id** — no PII in labels.

## 8. Feature flag & rollback

- `OBSERVABILITY_ENABLED=false` → `setup_observability()` returns immediately;
  every instrumented line is a no-op. **Instant off switch.**
- Full rollback = delete `app/observability/` + the ~27 inserted lines. The app
  is byte-for-byte its current self.

## 9. Verification plan

1. **Flag off** → app boots and behaves identically (regression check).
2. **Flag on** → send one chat as `riya`:
   - a full **trace** appears in Langfuse within seconds (HTTP → agent → tool → Azure);
   - the **prompt + completion + token count + cost** are visible;
   - asking about someone else's order shows a **`guardrail.check` span with
     `decision=denied_rbac`**;
   - a returns question shows the **`rag.search` span** with the retrieved chunks.

## 10. Decisions — all resolved ✅

| Decision | Choice |
|----------|--------|
| Platform | **Langfuse Cloud** |
| Capture prompts/completions | **Yes, in full** |
| Sampling | **100%** |
| Prometheus / Grafana | **Dropped** |
| Self-host vs Cloud | **Cloud** |

**Ready to build on your green light.**
