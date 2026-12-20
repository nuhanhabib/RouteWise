# Security audit

Audit of RouteWise against the project's security requirements, done at the end of the
build (December 2026). Each item lists how it is met and the evidence: a test, a CI
step, or a check run during the audit. "CI" means the GitHub Actions workflow in
`.github/workflows/ci.yml`, which runs on every pull request and every push to `main`.

**Result: all 12 requirements are met.** Residual risks and recommendations are listed
at the end.

## Requirements

### 1. No secrets in code — Met

- Every key and credential is read from environment variables
  (`backend/config/settings/base.py`). Only `.env.example`, with placeholder values, is
  committed; `.env` and `.env.*` are git-ignored, as are `*.pem`, `*.key`, SQL dumps,
  database files and Redis snapshots.
- The Docker build context excludes `.env` (`backend/.dockerignore`), so a local `.env`
  can never be baked into an image.
- **History scan before the first push:** a pattern scan for cloud keys, private keys,
  GitHub and Slack tokens, and URLs with embedded passwords was run over the full history
  before the first push and again during this audit. Its one match is the placeholder
  `change-me-app` in `.env.example`. No `.env`, key or dump file has ever been committed.
- **gitleaks** scans the full history in CI on every run (the `secrets` job) and has
  passed on every run since the first push.
- The development and test settings use clearly labelled insecure keys; production
  refuses to start with a secret key shorter than 50 characters.

### 2. `DEBUG=False` in production, separate settings, strict `ALLOWED_HOSTS` — Met

- Separate `base`, `dev`, `prod` and `test` settings modules. `prod.py` hard-codes
  `DEBUG = False` (it is not read from the environment), requires `DJANGO_ALLOWED_HOSTS`,
  and refuses to start if it is empty or contains `*`.
- Tests: `TestProductionSettings` in `apps/core/tests/test_security.py`.
- CI runs `manage.py check --deploy --fail-level WARNING` against production settings.
  The only silenced check is HSTS preload, which is deliberately opt-in.
- Audit check: under gunicorn with production settings, a request with an unknown
  `Host` gets 400, plain HTTP gets a 301 to HTTPS, and an unknown route returns
  `{"detail": "Not found."}` with no debug output.

### 3. Admin and dispatcher endpoints protected on the server — Met

- Every API view has a server-side permission class (`apps/core/permissions.py`):
  `IsAdmin` for member management and the audit log, `ReadOnlyOrDispatcher` for riders
  and shipments, `IsOrganizationMember` as the default for everything else.
- Roles are read from the database on every request, not trusted from the token, so a
  demotion takes effect immediately (`test_demoted_admin_loses_access_immediately`).
- Tests cover every role against every protected action (`test_permissions.py`,
  `test_members.py`, `delivery/tests/test_api.py`, `assignment/tests/test_api.py`), and
  the end-to-end suite checks that a viewer's direct API write is refused with 403.

### 4. Passwords hashed with Django's default (PBKDF2 or Argon2) — Met

- Argon2id is the first hasher; PBKDF2 remains as a fallback so older hashes still
  verify and are upgraded on next sign-in. Django's password validators enforce a
  minimum of 10 characters and reject common and all-numeric passwords.
- Tests: `test_production_hashes_passwords_with_argon2` and `test_argon2_hash_format`
  (the test settings use a fast hasher, so these pin the production choice explicitly).

### 5. Input validated by DRF serializers; no raw HTML rendering — Met

- Every write endpoint validates through a serializer: sign-in, members, riders,
  shipments, assignment (including override reasons), delivery attempts, and the
  analytics date range. Phone numbers are normalised, zones and riders are resolved only
  within the caller's organization, and the organization is never accepted from the
  request body.
- The API renders JSON only; the browsable HTML API is disabled.
- The frontend never renders HTML from data. ESLint forbids `dangerouslySetInnerHTML`
  (CI fails on any use), and an audit search found no `innerHTML`, `eval` or
  `new Function` anywhere.
- CSV export prefixes cells beginning with `=`, `+`, `-` or `@` so spreadsheets cannot
  execute them as formulas (`test_neutralises_spreadsheet_formulas`).

### 6. Rate limits on sign-in and write endpoints — Met

- Sign-in is limited per IP (20/min) and per account (5/min, keyed by a hash of the
  email). The per-IP limit applies even if the request carries a valid token.
- Token refresh and sign-out are limited per IP (30/min); every write is limited per user
  (120/min); CSV export is limited to 10/min per user. Counters live in Redis, so limits
  hold across processes.
- Tests: `TestLoginRateLimit` (including the token-bypass case) and
  `test_write_requests_are_rate_limited_but_reads_are_not`.

### 7. Strict CORS; CSRF protection where cookies are used — Met

- CORS allows exactly one origin, `FRONTEND_ORIGIN`, and only for `/api/`
  (`TestCors`). In production the browser reaches the API through the same origin via
  the Vercel rewrite, so CORS is a second line of defence.
- The cookie-based endpoints (sign-in, refresh, sign-out) enforce Django's CSRF check
  (`test_requires_csrf_token` for sign-in and refresh). The refresh cookie is
  `HttpOnly`, `Secure`, `SameSite=Strict` and scoped to `/api/auth/`; the CSRF cookie is
  `HttpOnly` too, because the token is delivered in a response body instead.
- Header-authenticated API calls carry no ambient credentials, so they need no CSRF
  token.

### 8. Security headers (HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy) — Met

- **API** (Django): HSTS one year with subdomains, a CSP of `default-src 'none'` (it only
  serves JSON), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`, Permissions-Policy and
  Cross-Origin-Opener-Policy. Audit check: all present on a production-settings response.
- **Frontend** (Vercel, `frontend/vercel.json`): the same set, with a CSP that allows
  scripts only from the app's own origin.
- The end-to-end tests run against the same frontend headers (`vite preview` reads them
  from `vercel.json`) and fail if any screen triggers a CSP violation. During the audit
  this test was confirmed to catch a deliberately broken policy.

### 9. Least-privilege database user; no public database port — Met, with one platform note

- Local development: the app connects as a non-superuser role created by
  `docker/postgres/init-app-user.sh`, and every port in Docker Compose is bound to
  `127.0.0.1`.
- Production: migrations run as Neon's owner role (`DATABASE_MIGRATION_URL`); requests
  run as `routewise_app` (`docs/neon-app-role.sql`), which can read and write rows only.
  It also cannot update or delete audit log entries.
- Audit check (a local copy of Neon's role setup): as `routewise_app`, inserting rows and
  audit entries succeeded; updating or deleting audit entries, creating, altering or
  dropping tables, and rolling back migrations were all denied by PostgreSQL. Seeding,
  analytics and the scheduled clean-up all ran normally under the restricted role.
- **Platform note:** Neon is a managed service whose endpoint is reachable over the
  internet by design; there is no port to close. Connections require TLS
  (`sslmode=require`) and a password, and the role is restricted as above. Neon's IP
  allow-list, available on paid plans, would narrow this further.

### 10. No debug pages, `.git`, source maps or backup files served — Met

- API: `DEBUG` is off and 404/500 responses are JSON. WhiteNoise serves only collected
  static files. The Django admin is disabled unless `DJANGO_ADMIN_URL` is set. Tests
  request `/.git/config`, `/.env`, `/manage.py`, a path-traversal attempt and
  `/backup.sql` and get JSON 404s (`test_sensitive_paths_are_never_served`).
- Frontend: Vite builds without source maps, and CI fails if any `.map` file appears in
  the build. Vercel serves only the build output, and an end-to-end test confirms stray
  paths fall back to the app shell and the bundle has no source-map reference.
- The Docker image excludes `.git`, `.env` and caches (`backend/.dockerignore`).
- During the audit a stray `dump.rdb` (a local Redis snapshot) appeared in the working
  tree. It was never committed, was deleted, and `*.rdb` is now ignored.

### 11. Unused packages removed; dependencies pinned and updated; no high or critical audit findings — Met

- An audit of imports found `factory-boy` unused; it was removed. Celery had been
  configured with no tasks; it now runs a daily clean-up of expired refresh tokens, so
  every runtime dependency is in use. `depcheck` reports no unused npm packages.
- All Python and npm dependencies are pinned to exact versions (`requirements/*.txt`,
  `package-lock.json`, exact versions in `package.json`).
- Updated to the latest compatible releases during the audit. Held back deliberately:
  Django stays on 5.2 LTS (the project targets Django 5; 5.2 is supported until April
  2028), mypy 2.4 and TypeScript 6 (the newest their type-checking plugins support), and
  `@types/node` 22 (matching the Node 22 runtime).
- `pip-audit`: no known vulnerabilities. `npm audit`: 0 vulnerabilities at any
  severity. Both run in CI and fail the build on findings (npm at high or above).

### 12. Tests prove a user cannot access another organization's data — Met

- 26 tests across five modules check tenant isolation: members, the current
  organization, the audit log, riders, shipments, delivery attempts, assignment and
  recommendations, analytics and CSV export. Requests for another organization's objects
  return 404, so their existence is not revealed; organization IDs in request bodies are
  ignored; and another organization's rider cannot be assigned, even with an override
  reason.
- Main files: `apps/accounts/tests/test_organization_isolation.py`,
  `apps/delivery/tests/test_isolation.py`, `TestPermissionsAndIsolation` in
  `apps/assignment/tests/test_api.py`, and the isolation tests in
  `apps/analytics/tests/test_analytics.py`.

## Residual risks and recommendations

These do not break any requirement, but are worth knowing:

1. **`style-src 'unsafe-inline'` in the frontend CSP.** MUI's styling engine (Emotion)
   injects `<style>` tags at runtime, which a static host cannot give a nonce. Scripts
   stay locked to `'self'`, so injected markup still cannot run code; the remaining risk
   is CSS injection, and the app never renders HTML from data. Moving to Emotion with a
   nonce would need server-rendered HTML.
2. **Per-IP limits behind the Vercel rewrite are per edge node.** Trusting Vercel's
   forwarded client IP would let anyone calling the Render URL directly forge it, so the
   app does not. The per-account sign-in limit is unaffected. Restricting the Render
   service to Vercel traffic (or a WAF in front) would allow per-user IP limits.
3. **An XSS bug could act as a signed-in user while the tab is open.** The access token
   lives in memory, never in storage, and the refresh token is out of reach of scripts,
   so a token cannot be stolen for later use; the strict script CSP makes injection hard
   in the first place.
4. **No password reset, MFA or sign-in alerts.** Admins set temporary passwords. For a
   real deployment, add email-based reset and MFA for admins.
5. **The Django admin, if enabled, uses session sign-in with no rate limit of its own.**
   It is off by default in production; keep it off, or put it behind an unguessable path
   and a network restriction.
6. **Expired-token clean-up needs the worker or a scheduled command.** Without either,
   the token table grows; this is housekeeping, not an exposure.
7. **Seeded demo accounts.** Passwords are random and printed once. Remove or deactivate
   the demo organization before using a deployment with real data.
