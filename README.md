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

## Shopping assistant

Set `ANTHROPIC_API_KEY` in the backend process to enable Claude Haiku 5.5.
Without a key, the same panel offers the existing catalogue filter and staff
chat. The admin assistant switch (`GET`/`PATCH /api/admin/assistant`) pauses
new model requests without disabling the filter or staff inbox. Product pages
offer up to three questions whose answers are recorded for that product, and a
question box.

The assistant uses the public catalogue, current stock, recorded fit rules, and
a minimal view of the signed-in customer's own orders. It never receives account
or order contact fields or review text. Before sending a question the backend
removes phone numbers, email addresses (also spelled out), links, order codes,
street addresses, labelled or long identity, card and account numbers, and
announced names by pattern, and writes shop shorthand as clear values ("1tr5"
becomes 1.500.000 VND, "1m7" becomes 170 cm). Every other word reaches the
model, so a bare personal name can pass, and an unlabelled round number is read
as an amount; the panel asks people not to type private details. Conversation
text is not logged. The last six answered turns (filtered question, checked
answer, product slugs) are stored with the login or guest session, are filtered
again on every read, and are deleted with that session. A guest conversation
ends at sign-in and at sign-out: an answer that arrives later is dropped.
Follow-up requests re-read the recent products; neither the browser nor an old
turn can supply price evidence. The model can propose only an SKU that was read
in this turn, after a message that asks to add or buy; the proposal still needs
the customer's cart confirmation; there are no payment or order action tools.

The model makes at most four calls per turn within 20 seconds. PostgreSQL
reserves a conservative upper bound (US$0.024) for each turn and records the
spend per shop day and month. There is no spending cap by default; an admin can
set or remove a daily and a monthly cap, and switch the assistant off, at
`/admin/assistant`. Each account or guest session gets 30 admitted turns a day,
including timed-out and interrupted turns, and each network address can send 12
questions a minute. Complete calls settle from reported input, cache and output
usage; interrupted calls without final usage are charged their reservation.
Set a provider spending limit too if the same key is used outside Tori.

The cards are authoritative, and the model is told to leave numbers to them. A
streamed sentence that still states a price, a stock level or a size must match
the record, read in this turn, of the product it is said about; spelled-out
prices and advice on a size without a size-chart result never pass. Other
sentences are replaced by one note to check the card or ask staff. The check is
strict, so a true but unclear sentence can be replaced too. The visitor's own
budget passes only when worded as a limit ("no bike under 10 million"), never as
a price or a discount. Other facts, such as weight or material, are not checked.

Each turn records its result, tools, stop reasons, time, cost and thumbs up or
down, without the text or the person; admins see the newest 50 turns. A hash of
the turn and its session lets only that session rate it. For staff
help the panel shows the reason, the products, the customer's own last two
questions and the last answer. Nothing is attached until the customer ticks the
box, and they can still edit the message before sending it.

`backend/tests/assistant_eval.py` asks 120 questions through the real chat
route, each on a fresh database copy. From `backend/`, `PYTHONPATH=. uv run
--locked python tests/assistant_eval.py --fake` checks the questions and their
checks, and that swapped prices and invented stock or sizes are not shown,
without a key (it needs Docker, or `DATABASE_URL` for a server where it
may create databases). `--live` uses `ANTHROPIC_API_KEY` from the process,
costs real money, and stops before US$1.

## Deploy

On the Linux Compose host, allow inbound TCP 80 and 443. Set `TORI_SITE` to
the public hostname (for example, `<ip-with-dashes>.sslip.io`) and `APP_ORIGIN`
to its exact `https://` origin. Confirm the hostname resolves to the host before
deploying; Caddy obtains and renews the certificate automatically.

```sh
install -m 600 .env.prod.example .env.prod
# Edit .env.prod on the host; use the same random URL-safe password in both fields.
./deploy.sh <commit>
curl --fail "https://<hostname>/api/health"
```

Deploy builds the committed files, backs up PostgreSQL and migrates before
switching the API and storefront. If activation fails, it restarts the old
images. Use `./rollback.sh` to return to the previous release; it does not
downgrade the database. Keep migrations compatible with the running and prior
releases. Schedule maintenance for incompatible changes (including the populated
database upgrade to `0018` below). Handle PostgreSQL image upgrades separately.
Keep `.tori-deploy/` and the active and previous image tags for rollback.

Add this entry to the deployment user's crontab (replace the checkout path):

```cron
0 2 * * * cd /srv/tori && ./backup.sh
```

The same seven-file retention applies to daily and pre-deploy backups under
`.tori-deploy/backups/`. Keep protected off-host copies as well. Run
`./restore.sh <backup-file> <new-database>` to restore into a new database in
the same PostgreSQL instance without replacing the live database. Verify the
restore before deliberately switching the app to it; a failed restore can
leave an empty database with the requested name.

The API runs the exchange-rate task by default. Mail and payment have no
runnable delivery workers yet; this stack does not activate those integrations.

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
