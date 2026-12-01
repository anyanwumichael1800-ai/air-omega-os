# Architecture

## Request flow for one chat message
1. `POST /chat` (or `/chat/stream`) → session token → user loaded → **quota** consumed (atomic, advisory lock).
2. **Recall** (`omega/memory/recall.py`) builds the context in parallel budgets:
   * *core memories* – importance ≥ 0.8, always included (name, location, key preferences)
   * *relevant memories* – hybrid search (pgvector cosine + Postgres full-text, merged with reciprocal-rank fusion, re-ranked by importance & recency)
   * *earlier conversations* – best-matching past messages from other chats
   * *document excerpts* – best chunks from the user's uploaded files
   * *rolling summary* of the older part of this chat + the most recent turns that fit the token budget
3. System prompt (`omega/ai/prompts.py`, ≈900 tokens) + memory block + history → **LLMRouter** → model streams text and/or tool calls.
4. Tool loop (max 4 rounds): `web_search`, `calculate`, `get_datetime`, `remember`, `recall`, `forget`, `generate_image`.
5. Reply is stored, then **in the background**: both messages are embedded, an LLM extracts durable facts
   (add / update / delete, with a secret-scrubber), and old turns are folded into the summary once a chat grows long.

## Memory model (Supabase tables)
| Table | Purpose |
|---|---|
| `messages` | Full transcript forever; `embedding vector(1536)` + generated `tsvector` |
| `memories` | Distilled facts: kind, importance 0-1, embedding, access counters; near-duplicates are merged (cos ≥ 0.93) |
| `conversations` | Title + rolling `summary` + `summarized_upto` pointer |
| `documents` / `document_chunks` | Knowledge base: ~1,800-char overlapping chunks, embedded |
Search uses HNSW indexes (cosine) + GIN full-text; if embeddings are unavailable the system silently falls back to keyword search.
`hnsw.iterative_scan` is enabled when the server supports it (pgvector ≥ 0.8, which Supabase ships) so per-user filtering stays accurate.

Memory is **retrieval-based**: nothing is “forgotten” by size, but the model only sees what recall selects within the token
budgets (`MEMORY_CONTEXT_TOKENS`, `HISTORY_CONTEXT_TOKENS`). Users can list, edit, delete, export or erase everything via `/memory*`.

## Billing state machine
`payments.status`: `pending → success | failed | abandoned`. Activation runs inside one transaction with `SELECT … FOR UPDATE` on the
payment row, checks `status`, `amount` and `currency` against what we stored when the checkout was created, then extends
`users.tier_expires_at = greatest(now, current_expiry) + plan days`. Replayed webhooks or a callback racing a webhook are no-ops.

## Quotas
`usage_events` rows, counted over a rolling 24 h window per kind (`chat`, `image`, `tts`, `vision`, `upload`).
Limits per plan live in `omega/plans.py` (`FREE_LIMITS`, `PAID_LIMITS`). Failed AI calls delete their event (refund).

## Extending
* New model/provider: add to `OMEGA_MODEL_CHAIN` (OpenAI-compatible endpoints work via `OPENAI_BASE_URL`/OpenRouter).
* New tool: add a schema to `TOOLS` and a branch in `run_tool` (`omega/ai/tools.py`).
* New plan or price: edit `omega/plans.py`.
* Schema change: add `supabase/migrations/0002_*.sql`; `scripts/migrate.py` applies it once.
