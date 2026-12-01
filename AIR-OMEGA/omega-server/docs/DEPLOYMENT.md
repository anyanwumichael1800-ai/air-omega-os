# Deployment guide

## 1. Supabase (database)
1. Create a project at supabase.com (pick a region near your users; for Nigeria **eu-west** or **af-south** are good).
2. **Database → Extensions** – confirm `vector` is enabled (the migration also does this).
3. **Project Settings → Database → Connection string → Transaction pooler** (port **6543**). Put it in `DATABASE_URL`.
   The app disables prepared statements so it works with Supabase's pgBouncer.
4. Create the tables: `python scripts/migrate.py`.
   *If that fails through the pooler*, open **SQL Editor**, paste `supabase/migrations/0001_init.sql`, run it.
5. (Optional, recommended) **Storage → New bucket** `omega-media` → *Public*. Set `SUPABASE_URL` and
   `SUPABASE_SERVICE_ROLE_KEY`. Without this, images are saved on the server's disk (lost on redeploy on most PaaS).
6. Every table has Row-Level Security enabled with no policies, so the public `anon` key can read nothing.
   Only your server (database owner connection) can. **Never put the service-role key or DB password in the browser.**

## 2. Resend (verification e-mails)
1. resend.com → **Domains → Add domain** → add the DNS records (SPF, DKIM) → wait for “Verified”.
2. **API Keys → Create** → `RESEND_API_KEY`.
3. `RESEND_FROM="AIR OMEGA <no-reply@your-domain.com>"`.
   (`onboarding@resend.dev` only delivers to the e-mail that owns the Resend account — fine for first tests only.)

## 3. Paystack (payments)
1. Dashboard → **Settings → API Keys & Webhooks**. Copy the secret and public keys. Start with **test** keys (`sk_test_…`).
2. Set **Webhook URL** to `https://YOUR-DOMAIN/billing/webhook`.
3. `PAYSTACK_CURRENCY` must be a currency enabled on your account (NGN by default).
4. Prices live in `omega/plans.py` (or `PLAN_PRICES_JSON`, in **kobo/cents**).
5. Test with Paystack's test cards, then switch to `sk_live_…`.
The customer is returned to `BASE_URL/billing/callback`; the app **verifies the transaction with Paystack** before
granting anything. The webhook is a second, independent confirmation. Either one activates the plan exactly once.

## 4. AI providers
Set at least `OPENAI_API_KEY` (chat, vision, images, voice and embeddings). Optional fallbacks: `ANTHROPIC_API_KEY`,
`GROQ_API_KEY`, `OPENROUTER_API_KEY`. Order is controlled by `OMEGA_MODEL_CHAIN`. Set a **spending limit** in each
provider dashboard — it is your hard stop if something goes wrong.

## 5. Run it
**Docker**
```bash
docker compose up -d --build        # reads .env, runs migrations, serves on :8080
```
**Fly.io**
```bash
fly launch --no-deploy --copy-config
fly secrets import < .env
fly deploy
```
Put it behind HTTPS (Fly/Render/Railway do this for you; on a VPS use Caddy or nginx). `BASE_URL` must be the public https URL.

## 6. Go-live checklist
- [ ] `OMEGA_ENV=production`, `SECRET_KEY` ≥ 48 random chars, `BASE_URL` is https
- [ ] `python scripts/migrate.py` succeeded; `/healthz` returns `{"db": true}`
- [ ] Sign up with a real address → code arrives → verified → logged in
- [ ] Chat works; send two messages, open a **new** conversation, ask something from the first — memory recalled
- [ ] Paystack **test** payment upgrades the account; the e-mail receipt arrives
- [ ] Paystack webhook shows “200” in the dashboard's webhook log
- [ ] Provider spending limits set; Paystack live keys swapped in
- [ ] Make yourself admin / comp a customer: `python scripts/grant_plan.py --email you@x.com --plan yearly`
- [ ] Publish your own Terms of Service and Privacy Policy (the app stores chat history and sends text to AI vendors)

## Environment variables
See `.env.example` — every variable is documented inline.

## Operations
* Logs go to stdout. `/healthz` is the health check.
* Backups: Supabase takes daily backups on paid plans; enable Point-in-Time Recovery for production.
* Migrating from the old build: `python scripts/import_legacy.py --users users.json --memory memory.json --owner <username>`
  then `python scripts/backfill_embeddings.py` to add semantic search to imported history.
