# Tori

Tori is a bilingual bicycle shop built with FastAPI, PostgreSQL and React.

Use Python 3.12, uv, Node.js 24, pnpm 11 and Docker Compose.

```sh
cp .env.example .env
docker compose up -d --wait
set -a
. ./.env
set +a
(cd backend && uv run --locked alembic upgrade head)
(cd backend && uv run --locked uvicorn tori.main:app --reload)
```

In another terminal, run `cd frontend && pnpm install --frozen-lockfile && pnpm dev`.
Vite proxies `/api` to FastAPI. The health endpoint is `/api/health`.

Run backend checks from `backend/` with `uv run --locked ruff check .`,
`uv run --locked ruff format --check .`, `uv run --locked mypy tori tests migrations`
and `uv run --locked pytest`. Run the frontend type check and production
build from `frontend/` with `pnpm build`.

Run the database-backed tests only against a disposable migrated database by
setting `TORI_TEST_DATABASE_URL` and running `uv run --locked pytest` in
`backend/`. Google and Facebook sign-in tests inject local fake providers.

To load six fictional demo bikes locally, run `uv run --locked python -m tori.demo`
in `backend/` with `DATABASE_URL` exported. The API marks each demo bike.

The shop provides Vietnamese/VND and English/USD settings. Enable
`TORI_REFRESH_RATES=1` on one backend process after migrating the database.
It refreshes USD rates at startup and daily at 01:00 UTC. The storefront and
checkout read the same PostgreSQL rates and keep using the last stored rate
during an outage. The storefront shows the rate date and displays USD as
unavailable before the first successful refresh. The theme and language
settings persist in the browser.

## Stripe test payments

Tori only accepts Stripe test-mode credentials. In a [Stripe sandbox](https://docs.stripe.com/keys), get the secret test key (`sk_test_…`) and test publishable key (`pk_test_…`). Set `STRIPE_SECRET_KEY` for the API and worker, and `VITE_STRIPE_PUBLISHABLE_KEY` for Vite before starting it or building the frontend. Do not put the secret or webhook signing key in a `VITE_` variable or commit them. Leave `STRIPE_LOG` unset: Stripe debug output can include response data. Set `APP_ORIGIN` to the exact storefront origin so authentication can return customers to their order.

For local webhooks, authenticate the [Stripe CLI](https://docs.stripe.com/stripe-cli) to the same sandbox and keep this running:

```sh
stripe listen --forward-to http://127.0.0.1:8000/api/webhooks/stripe \
  --events checkout.session.completed,checkout.session.expired,payment_intent.succeeded,payment_intent.payment_failed,refund.created,refund.updated,refund.failed,charge.refunded,charge.dispute.created,charge.dispute.updated,charge.dispute.closed
```

Set the listener's `whsec_…` signing secret as `STRIPE_WEBHOOK_SECRET` for the API and restart it. For a remote sandbox endpoint, use that endpoint's signing secret instead of the CLI secret. Run the payment worker alongside the API, with the same database and Stripe test key:

```sh
(cd backend && uv run --locked python -m tori.worker)
```

The worker creates and expires sessions, reconciles payment events and sends refunds. Tori uses its own hold deadline; the worker explicitly expires open Stripe sessions when they can no longer be used. VND is sent as whole dong. Stripe enforces the account's settlement-currency minimum, including after conversion (for example, the equivalent of USD 0.50 for a USD settlement account).

Try these [test cards](https://docs.stripe.com/testing) in Stripe's payment form with a future expiry and any three-digit CVC: `4242 4242 4242 4242` succeeds, `4000 0000 0000 0002` declines, and `4000 0025 0000 3155` prompts for authentication. Use Stripe's test authentication dialog; never enter a real card.

## Withdrawn workshop fits

Pause checkout and workshop fulfilment when upgrading a populated database to
revision `0018`. Run the migration online so it can release affected pending
reservations and place a handover stop on paid bookings. Replaying an admin
withdrawal reconciles missing stops without changing the original timestamp.

To cancel affected work for shop fault, store staff can post the current
booking revision, a reason, and `confirmed_not_fitted: true` to
`/api/admin/bookings/{booking_id}/record-fit-remedy`. This works on booked or
checked-in work even after the scheduled start, reserves the service refund,
and leaves affected goods stopped until the customer accepts loose goods or
the shop removes the affected units from the order and records the removal.
If an installation has already started on checked-in work, submit the actual
`fitted_unit_ids` instead of `confirmed_not_fitted`. The halt records the fitted
units and reserves the service refund without marking the work completed or
clearing the handover stop. For mounted goods, staff must inspect them and
explicitly record `confirmed_safe_clearance: true` with the result before
handover. Loose consent does not change a completed service or a recorded no-show.

Cancelling the purchase still reserves the goods refund and quarantines the
linked host and attachment if fitting was recorded. This applies even when the
fit evidence remains valid. Loose units from the same lot still return to stock.
Handover clearance or recording removal does not certify disassembly or release
quarantined stock. There is no per-unit release action for this quarantine.
Actually fitted accessories with frozen fitted-return terms remain ineligible
for voluntary returns after clearance and collection. Faulty, wrong and wrongly
fitted goods remain eligible for claims and refunds.

## Local account mail

Account signup, password reset, guest order recovery and order claiming queue
email in the database outbox. The account integration tests drain it via
`deliver_mail(engine, FakeMailtrap())` and read the fake adapter's in-memory
messages. This adapter does not contact Mailtrap or expose an inbox endpoint.
Configure `APP_ORIGIN` to the exact first-party storefront origin used for both
email links and mutation checks. Link tokens live in the URL fragment and must
be submitted explicitly before they can be used.

## Browser tests

With Docker, Python 3.12 and uv available, run this from `frontend/` after
installing its locked dependencies.

```sh
pnpm test:e2e
```

The command installs Playwright's Chromium, builds the app, and starts a
disposable PostgreSQL container. It migrates and seeds the real API, then
runs the desktop and touch-phone projects. The container is removed at the
end. To use an existing disposable test database, set
`TORI_E2E_DATABASE_URL` before the run. Traces for failed tests are in
`frontend/test-results/` and can be opened with
`pnpm exec playwright show-trace <path-to-trace.zip>`.
