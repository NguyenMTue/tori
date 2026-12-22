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

### Uploaded product photos

The API needs ImageMagick (`magick`, or the ImageMagick 6 `convert` command) and
an existing writable directory outside the source tree. For local development,
create the directory yourself and set `TORI_PRODUCT_PHOTO_DIR` to its absolute
path before starting the API. PNG and JPEG uploads are limited to 8 MiB and
4096 × 4096 input pixels; the API re-encodes them as metadata-free JPEGs.

In `compose.prod.yaml`, add `TORI_PRODUCT_PHOTO_DIR: /var/lib/tori/product-photos`
to the API service's environment and mount a persistent volume there (for example,
`tori_product_photos:/var/lib/tori/product-photos`, with `tori_product_photos:`
under top-level `volumes`). Make the mount writable by the API service UID and
include ImageMagick in the API image. Point every API replica at the same storage
and configure the reverse proxy to allow 8 MiB request bodies on photo uploads.
Back up and restore the volume with PostgreSQL. Do not delete retired files:
past orders may still reference them. A failed database commit can leave an
unreferenced file; verify against the database before cleaning up any file.
