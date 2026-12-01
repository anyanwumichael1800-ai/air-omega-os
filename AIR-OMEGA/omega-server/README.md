# AIR OMEGA Server

A multi-user AI assistant you can host yourself: chat with **long-term memory**, image generation,
voice, vision/webcam analysis, document knowledge base, accounts with **e-mail verification (Resend)**,
and paid plans through **Paystack** — all data stored in **Supabase** (Postgres + pgvector).

```
Browser (single-file UI)  ──►  Flask API (gunicorn)  ──►  Supabase Postgres  (users, chats, memory, payments)
                                   │                  ──►  Supabase Storage   (generated images/audio, optional)
                                   ├──► OpenAI / Anthropic / Groq / OpenRouter   (chat, vision, images, TTS, embeddings)
                                   ├──► Resend     (verification + reset + receipt e-mails)
                                   └──► Paystack   (checkout, verified callback, signed webhook)
```

## Features
| Area | What you get |
|---|---|
| **Memory** | Every message stored forever per user · automatic fact extraction after each reply · hybrid semantic + keyword recall (pgvector + full-text) · rolling summaries for long chats · document knowledge base (PDF/DOCX/TXT) · export / erase-everything endpoints |
| **AI engine** | Model router with automatic fallback (OpenAI → Anthropic → Groq → OpenRouter) · streaming (SSE) · tool use: web search, calculator, date/time, remember/recall/forget, image generation · background “missions” |
| **Accounts** | Sign-up with 6-digit e-mail code **and** link · argon2id passwords · server-side revocable sessions · password reset · delete-my-account · brute-force throttling |
| **Billing** | Paystack hosted checkout (card, bank transfer, USSD) · amount + currency verified server-side · idempotent activation · HMAC-SHA512 webhook · receipts by e-mail · time stacking on renewals |
| **Metering** | Per-user rolling-24h quotas for chat / images / voice / vision / uploads · automatic refund when the AI provider fails |
| **Media** | Image studio (generate, variations, gallery, analyse) · text-to-speech · “sing” · webcam vision modes |

## Quick start (local)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # fill DATABASE_URL (Supabase), OPENAI_API_KEY, RESEND_API_KEY, PAYSTACK_SECRET_KEY, SECRET_KEY
python scripts/migrate.py       # creates every table in Supabase
python run.py                   # http://127.0.0.1:5000
```
Production deployment (Docker / Fly.io / any PaaS): see **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

## Tests
```bash
export TEST_DATABASE_URL=postgresql://user@host/db_with_pgvector   # a throw-away database
pytest -q
```
56 tests run against a real Postgres + pgvector (AI, Resend and Paystack are replaced by scripted fakes).

## Documentation
* [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) – Supabase, Resend, Paystack setup, go-live checklist
* [docs/RENDER.md](docs/RENDER.md) – step-by-step Render deployment
* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) – how memory, billing and the AI loop work
* [docs/API.md](docs/API.md) – every endpoint
* [docs/SECURITY.md](docs/SECURITY.md) – threat model and what was fixed from the previous build
* [docs/SELLING.md](docs/SELLING.md) – pricing, licensing and launch checklist (for the seller)
* [CHANGELOG.md](CHANGELOG.md)

## Project layout
```
omega/            application package (auth, billing, usage, memory/, ai/, routes/, templates/)
supabase/migrations/   SQL schema (idempotent)
scripts/          migrate · import_legacy · backfill_embeddings · grant_plan
tests/            pytest suite
extras/           NOT part of the hardened release (EduAI app, Chrome extension) – see extras/README.md
```
