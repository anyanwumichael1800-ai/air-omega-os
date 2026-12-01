# Changelog

## 8.0.0 — Server edition (rebuild of the single-user OMEGA OS 7.x)
**Added** Supabase/Postgres storage · pgvector long-term memory with fact extraction, hybrid search, summaries and document RAG ·
e-mail verification and password reset via Resend · Paystack billing with verified callback + signed webhook · per-user quotas with refunds ·
streaming chat (SSE) and tool use · multi-provider model router with fallback · memory management, export and erasure endpoints ·
migration, import, backfill and operator scripts · Docker / Fly.io / gunicorn deployment · 56-test suite.
**Changed** System prompt cut from ≈5,000 to ≈900 tokens (lower cost per message, fewer false “perfect memory / no cutoff” claims) ·
UI patched for verification, Paystack, persistent conversations and logout.
**Removed** PayPal · host-level endpoints (code runner, screenshots, e-mail, smart-home, agent tasks) · client-trusted Google login ·
Video Studio / Dubbing (moved out of the hardened build) · all JSON/SQLite stores and personal data.
**Fixed** unverified payment upgrade · shared memory between users · unsalted password hashes · XSS in markdown rendering ·
broken double-rendering of markdown images.
