# Deploy on Render — step by step

Prerequisites: a GitHub account, and the Supabase / Resend / Paystack / OpenAI accounts from `docs/DEPLOYMENT.md`.

1. **Supabase tables** – Supabase → SQL Editor → paste `supabase/migrations/0001_init.sql` → Run.
2. **Connection string** – Supabase → Project Settings → Database → *Transaction pooler* (port 6543). URL-encode special characters in the password (`@` → `%40`).
3. **Push to GitHub** (private repo):
   `git init && git add . && git commit -m "AIR OMEGA" && git branch -M main && git remote add origin <your-repo-url> && git push -u origin main`
   (`.env` is git-ignored – never commit it.)
4. **Render** → New + → Web Service → connect the repo, then set:
   Name `air-omega` · Region Frankfurt · Runtime Python 3 · Build `pip install -r requirements.txt` ·
   Start `python scripts/migrate.py; gunicorn wsgi:app -c gunicorn.conf.py` · Health Check Path `/healthz` · Instance Starter.
   (Shortcut: New + → Blueprint → select the repo; it reads `render.yaml`.)
5. **Environment** → Add from .env → paste your filled `.env`, plus `PYTHON_VERSION=3.12.3`, `WEB_CONCURRENCY=2`, `OMEGA_ENV=production`.
6. Deploy. Copy the service URL (`https://air-omega-xxxx.onrender.com`) → set `BASE_URL` to it → Save (redeploys).
7. **Paystack** → Settings → API Keys & Webhooks → Webhook URL `https://<your-url>/billing/webhook`.
8. **Resend** → verify your domain; set `RESEND_FROM` to an address on it.
9. Test: `/healthz` → sign up → code arrives → chat → upgrade with a Paystack test card → plan activates.
