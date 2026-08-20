# The Instant Replay Room — Frontend

The referee-themed frontend for the **Scott Foster NBA Rule RAG** (see `../MVP.md`).
Describe a play → "Official Review" → citation-backed ruling stamped like an
instant-replay verdict.

## Stack

- Next.js 16 (App Router) + React 19 + TypeScript
- Tailwind CSS v4 (CSS-based `@theme` config in `src/app/globals.css`)
- Neobrutalist design language (thick ink borders, hard offset shadows, flat
  saturated color) inspired by [neobrutalism.dev](https://www.neobrutalism.dev/)
- Fonts: Anton (display) · Space Grotesk (body) · Space Mono (rule citations)

## Run it

```bash
pnpm install
pnpm db:setup   # Better Auth + billing/usage tables
pnpm dev        # http://localhost:3000
pnpm test
pnpm build      # production build + typecheck
```

## Authentication

Authentication is handled by Better Auth in the Next.js service. Email/password
accounts and database sessions are always enabled. Google sign-in is enabled
when both Google OAuth variables are present.

Required production variables on the Railway `frontend` service:

```text
DATABASE_URL=${{pgvector-controlled.DATABASE_URL}}
BETTER_AUTH_URL=https://ask-the-ref.com
BETTER_AUTH_SECRET=<32+ character random secret>
GOOGLE_CLIENT_ID=<Google OAuth web client ID>
GOOGLE_CLIENT_SECRET=<Google OAuth web client secret>
RULING_API_BASE_URL=<private or public backend origin>
RULING_API_INTERNAL_SECRET=<shared random secret>
ANONYMOUS_ID_SECRET=<separate random HMAC secret>
ANALYTICS_ADMIN_EMAILS=<comma-separated verified dashboard viewer emails>
ANALYTICS_TIME_ZONE=America/New_York
STRIPE_SECRET_KEY=<sk_test_... or sk_live_...>
STRIPE_WEBHOOK_SECRET=<whsec_...>
STRIPE_BASIC_PRICE_ID=<price_...>
STRIPE_PREMIUM_PRICE_ID=<price_...>
```

The Railway pre-deploy command runs `pnpm db:setup`, which safely creates or
updates Better Auth plus application billing/usage tables before each release. The Google OAuth
client must allow these origins and redirect URI:

```text
https://ask-the-ref.com
https://www.ask-the-ref.com
https://ask-the-ref.com/api/auth/callback/google
```

> **npm registry note:** public npm is unreachable on the Walmart network.
> This machine is configured to use
> `https://pypi.ci.artifacts.walmart.com/artifactory/api/npm/external-npm/`.

## Architecture

| File                              | Job                                                  |
| --------------------------------- | ---------------------------------------------------- |
| `src/app/page.tsx`                | Orchestrates the `input → reviewing → result` phases |
| `src/components/Scoreboard.tsx`   | Arena marquee header                                 |
| `src/components/ReviewConsole.tsx`| Play-description input + example plays               |
| `src/components/ReviewingOverlay.tsx`| The "Official Review in progress" sequence         |
| `src/components/RulingCard.tsx`   | The verdict stamp + full ruling breakdown            |
| `src/app/api/rulings/route.ts`    | Server-side quota gate and backend proxy              |
| `src/lib/usage.ts`                | Anonymous identity and atomic quota reservations      |
| `src/lib/billing.ts`              | Stripe customer, subscription, and webhook sync       |
| `src/app/pricing/page.tsx`        | Free, Basic, and Premium plans                         |
| `src/lib/types.ts`                | Response schema (mirrors the backend)                |

## Plans and usage enforcement

- Free (anonymous or signed-in): one completed prompt per rolling hour.
- Basic ($3.99/month): ten completed prompts per UTC calendar day.
- Premium ($5.99/month): no daily quota, with a 20-request/minute abuse guard.
- Premium uses the same model with an additional independent evidence-checking
  pass. The UI does not claim that it is a different model.

The browser calls same-origin `POST /api/rulings`. The handler validates a
Better Auth session or creates a random HttpOnly anonymous cookie, atomically
reserves quota in Postgres, and forwards approved requests to FastAPI. Failed
upstream requests release the reservation. Set `RULING_API_INTERNAL_SECRET` on
both services so callers cannot bypass the quota gateway by hitting FastAPI.

Anonymous identity is best-effort: clearing cookies or changing browsers creates
a new visitor. A deliberately loose, HMAC-hashed IP safeguard limits large-scale
cookie resets without using IP addresses as the primary identity.

## Stripe test-mode setup

Install and authenticate the official CLI:

```bash
brew install stripe/stripe-cli/stripe
stripe login
```

Create one product and monthly recurring Price for each paid plan, then place
the returned Price IDs in the frontend environment:

```bash
stripe products create \
  --name="AskTheRef Basic" \
  --description="Up to 10 citation-backed rulings per UTC day"

stripe prices create \
  -d product=prod_REPLACE \
  -d unit_amount=399 \
  -d currency=usd \
  -d "recurring[interval]=month" \
  -d lookup_key=asktheref_basic_monthly

stripe products create \
  --name="AskTheRef Premium" \
  --description="Unlimited daily rulings with an extra evidence-verification pass"

stripe prices create \
  -d product=prod_REPLACE \
  -d unit_amount=599 \
  -d currency=usd \
  -d "recurring[interval]=month" \
  -d lookup_key=asktheref_premium_monthly
```

Forward the subscription events used by the app and copy the printed `whsec_`
value into `STRIPE_WEBHOOK_SECRET`:

```bash
stripe listen \
  --events checkout.session.completed,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,invoice.payment_failed \
  --forward-to http://localhost:3000/api/stripe/webhook
```

Stripe Checkout is account-only. Webhooks, not the success redirect, grant or
remove access. The webhook handler verifies the raw-body signature and stores
processed event IDs for idempotency. Configure the Stripe customer portal to
allow plan switching, payment-method updates, invoice history, and cancellation.

Test-mode and live-mode products, Price IDs, API keys, and webhook signing
secrets are separate. Repeat the catalog and webhook setup in live mode at
launch; never put Stripe secrets in `NEXT_PUBLIC_` variables.

## Visit analytics

The Next.js service records consented browser pageviews and server-visible
automated requests in Postgres as one combined visit metric. A minimal
first-party cookie banner offers **Accept** and **No thanks**; declining prevents
browser visit storage. The cookie contains a
random identifier, and only its HMAC hash is stored. Raw IP addresses and raw
user-agent strings are not retained.

The private dashboard is available at `/admin/analytics`. Sign in with Better
Auth using a verified email listed in the comma-separated
`ANALYTICS_ADMIN_EMAILS` environment variable. Social-provider accounts carry
the provider's verification status; unverified password accounts are denied.
The dashboard supports preset ranges, local-time custom ranges, and all-time
totals. `ANALYTICS_TIME_ZONE` controls server-rendered date labels and defaults
to `America/New_York`.

Human uniqueness is best-effort: clearing the anonymous cookie or changing
browsers creates a new visitor. Automated requests are included in total visits
without being reported as a separate category.

Railway probes `/api/health`, which is excluded from analytics along with API
routes, static assets, browser prefetches, and the dashboard itself.

## Accessibility

- Visible keyboard focus rings, semantic landmarks, `aria-live` on the review
  status, and `prefers-reduced-motion` honored (all animation disabled).
- Responsive down to mobile.
