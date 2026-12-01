# Selling guide (for the seller)

## What a buyer is paying for
A working, documented, tested AI-assistant SaaS foundation: auth + e-mail verification, Paystack billing, quotas, long-term memory,
image/voice/vision, deploy files. It saves a developer roughly **4–8 weeks** of work (auth, payments, memory, hardening, tests, deploy).

## Price guidance (judgement, not market data — check live comparables on your marketplace before fixing a price)
| Licence | Suggested price | Includes |
|---|---|---|
| **Standard** – one production domain | **$199 – $299** | Source, docs, 30 days of fixes |
| **Extended / white-label** – rebrand, unlimited domains for the buyer's own business | **$499 – $599** | + setup call or deployment checklist support |
| **Agency / resale rights + installation** | **$799 – $1,000** | + you deploy it for them on their Supabase / Fly account, 60-90 days support |
What moves you toward the top of each band: a **live demo**, a 5-minute walkthrough video, screenshots, visible test results,
and a clear support promise. What pulls the price down: no demo, no support, buyer cannot see it working.
Running it yourself can be worth more than selling it: 100 paying users × ₦15,000/month = ₦1.5M/month before AI costs.

## Before you list it
- [ ] **Rotate every key from the old build** (OpenAI, Google). Never ship `users.json`, `memory.json`, `.env`, `.eduai_tokens.json`.
- [ ] Do the full live pass in `docs/DEPLOYMENT.md` (real Supabase + Resend + Paystack test mode + OpenAI). The automated tests use fakes for these
      vendors; a live pass is the proof you and your buyer need.
- [ ] Deploy a public demo (with your own spending limits) and record a short video.
- [ ] Write Terms of Service, Privacy Policy and a refund policy; replace the placeholder in `LICENSE`.
- [ ] Decide your support window and how buyers contact you.
- [ ] Choose a marketplace and confirm payout support for Nigeria (e.g. Selar, Gumroad, Lemon Squeezy, your own Paystack checkout page).

## Honest limits of this release (say them up front; it builds trust)
* Paid plans are **one-off period purchases** (7 / 30 / 365 days) that stack; automatic recurring subscriptions are not implemented yet.
* No admin dashboard yet — use `scripts/grant_plan.py` and the Supabase table editor.
* Video Studio and Dubbing from the old build are **not** included (they had no auth/quotas); EduAI is provided as a separate, un-hardened extra.
* Google sign-in is disabled until a proper OAuth flow is added.
* The web UI is a single large HTML file — fine to run and rebrand, harder to extend than a component-based front-end.

## Upsell ideas
Installation service · custom branding · extra studios (video/dubbing) as paid add-ons · EduAI as a second product · monthly maintenance.
