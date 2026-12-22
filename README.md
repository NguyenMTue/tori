# Tori

Tori is a bilingual bicycle shop built with FastAPI, PostgreSQL and React.

Use Python 3.12, uv, Node.js 24, pnpm 12 and Docker Compose.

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

To load the source-backed catalogue with simulated store inventory locally, run
`uv run --locked python -m tori.demo` in `backend/` with `DATABASE_URL` exported.
Do not run the demo seed against production. People, orders, inventory quantities
and test reviews in fixtures are simulated, not live customer or store data.

The shop provides Vietnamese/VND and English/USD settings. Enable
`TORI_REFRESH_RATES=1` on one backend process after migrating the database.
It refreshes USD rates at startup and daily at 01:00 UTC. The storefront and
checkout read the same PostgreSQL rates and keep using the last stored rate
during an outage. The storefront shows the rate date and displays USD as
unavailable before the first successful refresh. The theme and language
settings persist in the browser.

## Deploy

[DEPLOY.md](DEPLOY.md) (Vietnamese) has every step from an empty Ubuntu server to
a running site, with keys, backups and restores.

`./deploy.sh <commit>` builds the committed files, backs up, migrates, and then
switches the API and storefront. If activation fails, it restarts the old images.
Deploying the active commit again only applies a changed `.env.prod`. The server
keeps the active and the previous release; `./rollback.sh` returns to the previous
one and does not downgrade the database. Keep migrations compatible with the
running and prior releases. Schedule maintenance for incompatible changes
(including the populated database upgrade to `0018` below). Handle PostgreSQL
image upgrades separately.

`./backup.sh` writes the database and the uploaded photos into one file under
`.tori-deploy/backups/` and keeps seven. `./restore.sh <backup> <new-database>`
rehearses a restore beside the live database. `./restore.sh <backup> --live`
replaces the live data and keeps the old database under a new name.

The API runs the exchange-rate task by default. The mail and payment workers
always run; without a key they stay idle. A worker that stops five times stays
idle and shows as unhealthy until the next deployment; the site is not affected.
An empty provider key leaves that feature off.

Actions are pinned by commit and images by digest. When you change a version,
change its pin in the same commit; `postgres` is pinned in `compose.yaml`,
`compose.prod.yaml`, `ci.yml` and `frontend/e2e/start-api.sh`.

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
