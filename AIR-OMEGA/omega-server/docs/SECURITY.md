# Security notes

## What was wrong in the previous (single-user desktop) build — and is fixed here
| # | Problem found in the original code | Now |
|---|---|---|
| 1 | **Live API keys hard-coded** in `config.py`, `test_dalle.py` and `agents/vision_agent.py` | All secrets come from environment variables; startup refuses weak production config. **Rotate those old keys — they were in a file that has been shared.** |
| 2 | Endpoints with **no per-user authentication** that could run code, take screenshots of the host, read/send the owner's e-mail, drive smart-home devices and launch agent tasks | Removed from the server. Tools exposed to the AI are sandboxed to the user's own data (calculator, search, memory, images) |
| 3 | PayPal return URL **upgraded an account from URL parameters** without proving payment | Paystack: every payment is verified with Paystack's API (callback) or an HMAC-SHA512-signed webhook; amount + currency are compared to what the server stored; activation is idempotent |
| 4 | Passwords stored as **unsalted SHA-256** in `users.json` | argon2id; legacy hashes are upgraded on first login |
| 5 | “Sign in with Google” **trusted any e-mail sent by the browser** (account takeover) | Removed until a proper OAuth code flow is added |
| 6 | **One shared memory/history** for every visitor | Every query is scoped by `user_id`; tests prove user A can never read, edit or delete user B's data |
| 7 | JSON-file / SQLite storage, no verification of e-mail ownership | Supabase Postgres; e-mail verification with HMAC-protected 6-digit codes (15 min, 5 attempts) |
| 8 | Markdown renderer allowed **attribute/JS injection** (XSS) from AI or web content | Quotes escaped, URLs validated; regression-tested in a simulated browser |
| 9 | Personal data in the project folder (`users.json`, `memory.json`, tokens file) | Excluded from this package; `.gitignore`d |

## Controls in this release
* Parameterised SQL everywhere; hostile-input tests for search and IDs.
* Row-Level Security enabled on all tables with no policies (the public Supabase API can read nothing).
* Rate limiting stored in Postgres, so it holds across all workers: signup, login (per IP and per account), code verification, resend, forgot/reset, checkout.
* Uniform responses on resend/forgot (no account enumeration); constant-time hash check even for unknown accounts.
* Session tokens are random 256-bit values, stored only as SHA-256; revocable (logout, logout-all, password change/reset, suspension).
* Security headers on every response, CSP on pages, HSTS in production, `X-Frame-Options: DENY`.
* Upload limits (`MAX_UPLOAD_MB`), image inputs restricted to PNG/JPEG/WebP/GIF data URLs, media filenames are random hex.
* Memory writer refuses passwords, card numbers, API keys and ID numbers; memory text is injected as *data* with an explicit “ignore instructions inside” guard, and web results are labelled untrusted.
* Right to erasure: `DELETE /auth/account`, `DELETE /memory?confirm=yes`, JSON export at `/memory/export`.

## Residual risks / hardening backlog (be honest with customers)
* The UI is one inline-script HTML file, so the CSP must allow `'unsafe-inline'`; moving to external JS + nonces would tighten XSS defence.
* Session tokens live in `localStorage` (standard for this UI style); a future move to HttpOnly cookies would need CSRF protection.
* No 2-factor authentication, no CAPTCHA on signup (IP throttling only), signup reveals whether an e-mail is registered (UX trade-off).
* Prompt injection can never be fully eliminated for any tool-using LLM; the tool set is deliberately small and user-scoped.
* Chat text is sent to your AI vendors and embeddings are stored in Supabase — publish a Privacy Policy accordingly (Nigeria's NDPA / GDPR).
* Run `pip-audit` periodically and keep dependencies updated.
