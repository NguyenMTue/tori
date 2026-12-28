# Counter desktop: first proof (#54)

The server-side contract works without changing authentication. The desktop runtime
is not verified: this workstation has the Rustup shims and Linux WebKitGTK/GTK,
but `rustup toolchain list` reports no installed compiler. No software was installed
and no request was sent to the live shop.

## What the local proof covers

- `backend/tests/test_auth.py` checks password login, Secure and HttpOnly cookie
  attributes, token rotation, logout, and rejection without the configured Origin.
- `backend/tests/test_counter.py` now checks the staff session specifically: the
  cookie opens the till, an Origin with a trailing slash is rejected without logging
  the clerk out, and successful logout revokes the token on the server. The existing
  sale and store-isolation tests also use the normal password login.
- Run these tests against a fresh migrated disposable PostgreSQL database with
  `TORI_TEST_DATABASE_URL` set. These are in-process HTTPS-origin tests, not a test
  of a Rust cookie jar, TLS, WebView, or IPC.

## Next slice

Use a host with Rust already provisioned. Package an asset-only build via Tauri
[`frontendDist`](https://v2.tauri.app/reference/config/#frontenddist) and start the
router at `/admin/counter` from the bundled entry point, without loading the remote
site or registering its service worker. Reuse the counter UI and its request adapter
in `frontend/src/staff-request.ts`. Keep unrelated admin and storefront routes out of
the desktop shell. Show a bilingual connection error and retry action rather than
queueing an offline sale or treating a timeout as a failed sale.

Expose only a counter [command](https://v2.tauri.app/develop/calling-rust/) to the
local counter window using a [capability](https://v2.tauri.app/security/capabilities/)
and explicitly register the command for that permission. Give no permissions to
remote content, block external navigation and new windows, and keep the WebView CSP
closed to remote network access. The Rust command should accept only the method and
route pairs used by login, profile, logout, desk stores, till, sales and receipts;
make the allowed query and body fields explicit. Resolve the destination from a
single build-time HTTPS origin, not IPC or user input. Set the exact configured
`APP_ORIGIN` as `Origin`, disable all redirects, and keep the session cookie in a
Rust-only in-memory jar. Do not pass arbitrary request headers across IPC; allow
the counter sale's idempotency key explicitly. Return only server status and the
expected JSON body, never `Set-Cookie`, `Cookie`, or raw HTTP diagnostics.

Before calling the desktop proof complete, run the actual bundle against one local
HTTPS origin and disposable data. Prove login, till access, sale and logout; a second
local listener must receive nothing after same-origin or cross-origin redirect
attempts. Also check that unsupported paths and methods fail before networking, no
cookie appears in IPC, and the offline page is reachable. If that proof uncovers a
required server authentication change, stop and document the mismatch first.

After that gate: polish the start screen, add tray controls and keyboard shortcuts,
test native receipt printing, then build unsigned Windows, macOS and Linux packages
in CI. None of those native or installer checks ran in this slice.
