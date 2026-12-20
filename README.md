# RouteWise

Dispatch and delivery-delay risk for courier companies in Dhaka.

> **Status: complete.** Accounts and roles, the audit log, Dhaka zones, riders,
> shipments, the delay-risk engine, ranked rider assignment with logged overrides,
> analytics with CSV export, a synthetic data seed, end-to-end tests, deployment
> configuration for free tiers and a final security audit
> ([docs/security-audit.md](docs/security-audit.md)).

## The problem

Courier teams in Dhaka promise delivery windows that traffic routinely breaks. Gulshan
at 6 pm is not Gulshan at 11 am, a rider already carrying twelve parcels will be late on
the thirteenth, and a dispatcher juggling hundreds of shipments cannot weigh all of that
by hand. RouteWise scores each shipment's risk of running late, explains why, and ranks
the riders best placed to deliver it, so dispatchers can act before a delivery slips
rather than after.

## Data notice

**All data used with this project is synthetic.** The `seed_demo` command invents every
rider, recipient, phone number, address and delivery outcome. No real customer, rider
or company data is included or required. The seeded organization's name ends in
"(synthetic data)" so it is never mistaken for a real company.

## Screenshots

_Screenshots will be added once the main screens are built._

## Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>React + MUI SPA"]

    subgraph Frontend host
        SPA["Static assets<br/>+ /api rewrite"]
    end

    subgraph Backend host
        API["Django + DRF<br/>(gunicorn)"]
        Worker["Celery worker"]
    end

    DB[("PostgreSQL")]
    Cache[("Redis<br/>cache, rate limits,<br/>task queue")]

    Browser -->|"HTTPS, same origin"| SPA
    SPA -->|"/api/* proxied"| API
    API --> DB
    API --> Cache
    Worker --> DB
    Worker --> Cache
```

The browser only ever talks to one origin. In development the Vite dev server proxies
`/api` to Django; in production the frontend host does the same with a rewrite rule.
Keeping the API on the same origin as the app lets the refresh-token cookie use
`SameSite=Strict`, which is the strongest cookie protection available.

### Repository layout

```
backend/
  config/            Django project: settings (base, dev, prod, test), URLs, Celery
  apps/core/         Shared plumbing: permissions, tenant scoping, rate limits, headers
  apps/accounts/     Organizations, users, roles, authentication endpoints
  apps/audit/        Append-only audit log
  apps/delivery/     Zones, riders, shipments, delivery attempts and their lifecycle
  apps/risk/         Pure delay-risk engine and the code that feeds it real data
  apps/assignment/   Pure rider ranking, recommendations and the assignment decision log
  apps/analytics/    Cached performance aggregates and streamed CSV export
frontend/
  src/api/           Fetch wrapper with in-memory token and silent refresh
  src/auth/          Auth context, route guards, role types
  src/pages/         Screens
docker/              Local database bootstrap
.github/workflows/   CI
```

## How the risk score works

Every shipment that is still in progress (pending, assigned, out for delivery or failed)
gets a delay-risk score from 0 to 100, recalculated each time it is viewed. Delivered and
cancelled shipments are not scored.

The engine lives in [`backend/apps/risk/engine.py`](backend/apps/risk/engine.py). It is a
pure Python module with no database, framework or clock access, so it can be read and
tested on its own, and a test fails if anyone adds such a dependency.

Five factors each get an *intensity* between 0 (no risk) and 1 (maximum risk). Each has
a fixed weight, and the weights add up to 100. A factor contributes intensity times weight
points, and the score is the sum, so the breakdown shown in the UI always adds up to the
score.

| Factor            | Weight | No risk                                 | Full risk                                   |
| ----------------- | -----: | --------------------------------------- | ------------------------------------------- |
| Promised window   |     25 | 2 hours or more to spare after travel   | No time left, or already overdue            |
| Zone congestion   |     25 | Empty roads                             | Drop-off zone at its worst hour             |
| Distance          |     20 | 2 km or less                            | 20 km or more                               |
| Rider history     |     15 | Every recent delivery on time           | Half or more of recent deliveries late      |
| Rider load        |     15 | No other active shipments               | At the rider's maximum                      |

How each factor is worked out:

- **Promised window.** Expected travel time is distance divided by speed, plus 15
  minutes for parking and hand-over. Speed is 25 km/h on empty roads, falling to 10 km/h
  in gridlock. The spare time left after that drives the risk down linearly from full
  (no spare time) to zero (two hours spare).
- **Zone congestion.** A 24-hour traffic profile for Dhaka (morning peak around 9:00,
  evening peak around 18:00) is multiplied by a factor for the drop-off zone, from 1.0
  for Motijheel down to 0.6 for Uttara. The current Dhaka hour is used, since the score
  describes the parcel as it would travel now.
- **Distance.** Rises linearly between 2 km and 20 km.
- **Rider history.** The rider's on-time rate over the last 60 days, where on time means
  delivered at or before the promised time. Riders with little history are pulled toward
  a typical 85% rate, as if they had ten extra deliveries at that rate, so one bad day
  does not condemn a new rider.
- **Rider load.** Active shipments (assigned or out for delivery) divided by the rider's
  maximum.

When no rider is assigned, the two rider factors assume a typical rider (half-full load,
85% on time) and say so in their explanations.

Levels: **low** below 35, **medium** 35 to 64, **high** 65 and above.

Every factor returns a plain-English explanation, for example "Heavy traffic expected in
Motijheel around 09:00." or "18 of 25 recent deliveries on time.", and the shipment page
shows them as a breakdown with the largest contributors first.

The rider statistics for a whole page of shipments are fetched in a single aggregate
query, and tests pin the number of queries so this stays true.

The congestion profile, zone factors and thresholds are reasoned estimates, not values
fitted to real traffic data. They are named constants at the top of the engine so they
can be tuned, or replaced by figures learned from delivery history later.

## How riders are ranked

When a dispatcher assigns a shipment, every active rider with a free slot is ranked by a
fit score from 0 to 100 (higher is better). The ranking lives in
[`backend/apps/assignment/ranking.py`](backend/apps/assignment/ranking.py), which is
pure like the risk engine.

| Component            | Weight | Full points when                                       |
| -------------------- | -----: | ------------------------------------------------------ |
| Projected delay risk |     60 | The shipment's risk with this rider would be 0         |
| Proximity to pickup  |     25 | The rider's home zone is the pickup zone (0 at 15 km+) |
| Spare capacity       |     15 | The rider would still have every slot free             |

- **Projected delay risk** runs the risk engine as if the shipment were already assigned
  to that rider, so the rider's on-time history and load count alongside traffic,
  distance and the promised window.
- **Proximity** uses the rider's home zone, because live rider locations are not tracked.
- **Spare capacity** spreads work across the team, so the most reliable rider is not
  handed every parcel until they reach their limit.

Riders at capacity are left out (the dialog says how many). Ties go to the lower
projected risk, then alphabetical order. Each rider in the list shows one sentence per
component, for example "Based in Mirpur, about 8.2 km from pickup in Gulshan."

**Accepting or overriding.** The top rider is pre-selected. Choosing anyone else is an
override and needs a reason (knows the area, already nearby, customer request, balancing
workload, vehicle suits the parcel, or other) plus an optional note. The server
recomputes the ranking at the moment of assignment rather than trusting what the browser
showed, and decides there whether the choice is an override.

Every assignment, accepted or overridden, is stored as an `AssignmentDecision` with the
recommended rider, the chosen rider's rank and score, the reason, and a snapshot of the
top five. Overrides also get their own audit log entry ("Recommendation overridden") that
names both riders and the reason. Keeping accepted decisions too makes it possible to
measure how often dispatchers disagree with the ranking, and whether overrides deliver
later or earlier.

## Analytics

The Analytics page, open to every member, covers the last 7, 30 or 90 days:

- **Headline figures:** on-time rate, deliveries, average delay, failed attempts and how
  often dispatchers overrode the recommended rider.
- **On-time rate by day**, with days that had no deliveries shown as gaps rather than 0%.
- **Late deliveries by zone**, worst first, with average delay in the tooltip.
- **Late rate by zone and hour** as a heatmap. It is a real HTML table, so screen readers
  get every number. Cells with fewer than five deliveries are hatched, so a single late
  parcel does not read as a 100% problem hour.
- **Top delay reasons** from failed delivery attempts.
- **Recommendations versus overrides:** the on-time rate of shipments whose rider was
  recommended compared with those where a dispatcher overrode the ranking.

Definitions: a delivery is *on time* if delivered at or before its promised time.
*Average delay* covers late deliveries only; averaging over everything would mostly
repeat the on-time rate. Days and hours are Dhaka time.

**Efficient queries.** Every figure is a grouped aggregate computed by Postgres, so the
summary always takes ten queries however much data there is (a test enforces this).
Two indexes support the range scans: shipments by organization, status and delivery time,
and by organization and promised time.

**Caching with invalidation.** The summary is cached in Redis per organization and date
range. Each organization has a version number in the cache key. Recording an attempt,
changing a shipment's status or assigning a rider bumps that organization's version
after the database transaction commits, which makes every older cached result
unreachable at once. Bumping only after the commit prevents another request from caching
numbers that are about to be rolled back. Results also expire after 15 minutes, because
"the last 30 days" moves even when nothing is written.

**CSV export.** "Export CSV" downloads every shipment promised in the period, with zones,
rider, Dhaka-time timestamps, minutes late and attempt counts. Rows are streamed from a
single query, so large exports do not load into memory. Cells that start with `=`, `+`,
`-` or `@` are prefixed with an apostrophe so spreadsheet apps cannot run them as
formulas. Exports are limited to 10 per user per minute.

The charting library is only downloaded when someone opens the Analytics page.

## Running locally with Docker

Requirements: Docker with the Compose plugin.

```bash
cp .env.example .env
# Edit .env: set DJANGO_SECRET_KEY to a long random string and change both passwords.
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # one way to make a key

make up          # or: docker compose up -d --build
make demo-org    # creates one admin, one dispatcher and one viewer
```

`make demo-org` creates an empty organization. For one full of history, seed it instead:

```bash
make seed        # or: docker compose exec backend python manage.py seed_demo
```

Either command prints three sign-ins (admin, dispatcher, viewer) and their generated
passwords once. Then open <http://localhost:5173> and sign in.

| Service  | URL                              | Notes                                   |
| -------- | -------------------------------- | --------------------------------------- |
| Frontend | http://localhost:5173            | Vite dev server with hot reload         |
| API      | http://localhost:8000/api/       | Usually reached through the frontend    |
| Admin    | http://localhost:8000/admin/     | Needs a superuser: `createsuperuser`    |
| Postgres | 127.0.0.1:5432                   | Bound to localhost only                 |

All published ports are bound to `127.0.0.1`, so nothing in the stack is reachable from
other machines on your network.

## Synthetic data

`python manage.py seed_demo` creates a new organization with 40 riders and 5,000
shipments over the last 60 days, in about two seconds. It is seeded, so the same options
always produce the same data. Options: `--shipments`, `--days`, `--riders`, `--seed`,
`--slug`, and `--password-env NAME` to set all three demo passwords from an environment
variable (used by the end-to-end tests). It refuses to touch an organization that already
exists.

The generator ([`backend/apps/delivery/synthetic.py`](backend/apps/delivery/synthetic.py))
aims for plausible Dhaka patterns rather than precise ones:

- Orders cluster in late morning and early evening, arrive between 07:00 and midnight,
  and drop on Fridays, the main weekly holiday, when traffic is also lighter.
- Drop-offs favour dense residential areas; pickups come from merchant hubs (Tejgaon,
  Motijheel, Gulshan, Mirpur, Dhanmondi).
- Each rider has a hidden reliability. A parcel is more likely to be late with heavier
  traffic at its promised hour (using the risk engine's congestion profile, squared,
  because gridlock costs far more than moderate traffic), a longer route, a less reliable
  rider or a tight window.
- Some late parcels get a failed attempt first, with a reason that fits the hour; about
  4% fail outright and 2% are cancelled. About 12% of assignments are overrides.
- A batch of open shipments is promised later today, so dispatch screens have work.

The default run comes out at about 72% on time, with late parcels averaging about 45
minutes late. Rush hours (08:00 to 09:00, 17:00 to 18:00) are close to 40% late against
about 22% at midday. The old city and business districts fare worst, Uttara and
Bashundhara best. Tests pin these properties so changes to the generator cannot quietly
make the data implausible.

## Running the tests

With the stack running:

```bash
make test        # backend (pytest) and frontend (Vitest)
make lint        # ruff, mypy, ESLint and tsc
```

Without Docker, the backend needs Python 3.12, PostgreSQL and Redis on localhost:

```bash
cd backend
pip install -r requirements/dev.txt
pytest                      # uses config.settings.test
```

```bash
cd frontend
npm ci
npm test
```

End-to-end tests drive Chromium through four flows against the real API and the
production build: a dispatcher taking a shipment from creation to delivery; an override
that needs a reason and shows up in the admin's audit log; a viewer who can read
everything, export CSV, but is refused (in the UI and by the API) when trying to write;
and a session that survives a reload, keeps its refresh token out of reach of scripts,
and ends on sign-out.

```bash
cd frontend
npx playwright install chromium   # first time only
npm run test:e2e                  # starts Django and `vite preview` itself
```

They need Postgres and Redis on localhost (set `DATABASE_URL` and `REDIS_URL`) and seed a
fresh organization named `e2e-<timestamp>` on every run, so they never depend on old
data.

CI runs all of this on every push and pull request, including the end-to-end tests, plus `pip-audit`, `npm audit`, a
production-settings `check --deploy`, a source-map check on the build, and a gitleaks
scan of the full git history.

## API overview

| Method      | Path                     | Who                  | Purpose                                   |
| ----------- | ------------------------ | -------------------- | ----------------------------------------- |
| GET         | `/api/health/`           | anyone               | Liveness                                  |
| GET         | `/api/health/ready/`     | anyone               | Database and cache reachable              |
| GET         | `/api/auth/csrf/`        | anyone               | CSRF token for the auth endpoints         |
| POST        | `/api/auth/login/`       | anyone (rate-limited)| Returns access token, sets refresh cookie |
| POST        | `/api/auth/refresh/`     | refresh cookie       | New access token, rotated cookie          |
| POST        | `/api/auth/logout/`      | refresh cookie       | Revokes the refresh token                 |
| GET         | `/api/auth/me/`          | any member           | Current user                              |
| GET         | `/api/organization/`     | any member           | Current organization                      |
| GET, POST   | `/api/users/`            | admin                | List or add members                       |
| GET, PATCH  | `/api/users/{id}/`       | admin                | View or change name, role, active status  |
| GET         | `/api/audit-logs/`       | admin                | Audit trail, filter with `?action=`       |
| GET         | `/api/zones/`            | any member           | Dhaka delivery zones                      |
| GET         | `/api/riders/`           | any member           | Riders with current load; `?active=`, `?search=` |
| POST        | `/api/riders/`           | dispatcher, admin    | Add a rider                               |
| GET, PATCH  | `/api/riders/{id}/`      | read: any; edit: dispatcher, admin | View or edit a rider        |
| GET         | `/api/shipments/`        | any member           | Includes risk score and level; `?status=`, `?dropoff_zone=`, `?rider=`, `?search=`, `?ordering=` |
| POST        | `/api/shipments/`        | dispatcher, admin    | Create; distance is estimated if omitted  |
| GET         | `/api/shipments/{id}/`   | any member           | Detail with attempts and risk breakdown   |
| GET         | `/api/shipments/{id}/recommendations/` | any member | Ranked riders with explanations |
| GET         | `/api/analytics/summary/` | any member          | Performance for `?from=` to `?to=` (YYYY-MM-DD, default last 30 days, at most 366) |
| GET         | `/api/analytics/export/`  | any member (10/min) | The same period's shipments as streamed CSV |
| POST        | `/api/shipments/{id}/assign/`   | dispatcher, admin | Assign; `override_reason` required unless choosing the top rider |
| POST        | `/api/shipments/{id}/start/`    | dispatcher, admin | Mark out for delivery               |
| POST        | `/api/shipments/{id}/attempts/` | dispatcher, admin | Record a delivered or failed attempt |
| POST        | `/api/shipments/{id}/cancel/`   | dispatcher, admin | Cancel                              |

List endpoints return 25 rows per page; clients may pass `?page_size=` up to 100.

## Design decisions

**One organization per user.** Each user belongs to exactly one courier company. This
keeps every permission check a simple comparison and makes cross-tenant leaks much
harder to introduce. Supporting people who work for several companies would need a
membership table; that can be added later without changing the scoping rule.

**Tenant scoping in one place.** Every view that touches company data inherits
`OrganizationScopedMixin`, which filters the query by the user's organization before
any lookup and stamps new records with it. A request for another company's record
returns 404, not 403, so it does not even confirm the record exists. The organization
is never taken from the request body.

**Roles are checked on the server, every request.** The access token only identifies
the user. Their role is read from the database on each request, so demoting or
deactivating someone takes effect immediately, not when their token expires. The UI
hides what a role cannot do, but that is a convenience; the API enforces it.

**Where the tokens live.** The short-lived access token (10 minutes) is kept in
JavaScript memory only, never in `localStorage`. The refresh token (7 days) is in an
`httpOnly`, `Secure`, `SameSite=Strict` cookie limited to `/api/auth/`, so scripts cannot
read it and the browser never sends it to other endpoints. Refresh tokens rotate on every
use and the old one is blacklisted, so a stolen refresh token stops working as soon as
the real user refreshes. Because the auth endpoints act on a cookie, they also require
a CSRF token.

**Rate limits that cannot be sidestepped.** Sign-in is limited both per IP address and
per account (with the email hashed in the cache key). The per-IP limit applies even if
the request carries a valid token, so an attacker with their own account cannot use it
to bypass the limit while guessing someone else's password. Write requests are limited
per user. Counters live in Redis, so limits hold across multiple app processes.

**Zones are shared reference data.** Gulshan is the same place for every courier
company, so the twelve Dhaka zones are one shared table loaded by a data migration,
readable by everyone and editable by no one through the API. Riders, shipments and
attempts are tenant data and carry an organization. Attempts copy their shipment's
organization so they can be scoped and aggregated without a join.

**An explicit shipment lifecycle.** A shipment moves pending, assigned, out for
delivery, then delivered or failed; failed shipments can be reassigned and retried, and
anything not yet out for delivery can be cancelled. The rules live in one service
module, the frontend mirrors them only to decide which buttons to show, and a database
constraint guarantees that any shipment past "pending" has a rider. Assigning a rider
locks their row and checks their capacity, so two dispatchers cannot overload the same
rider at the same moment.

**Distances are estimated, then overridable.** Without a measured distance, the API
estimates one from the zone centroids (straight-line distance times 1.35 for Dhaka's
road network, at least 1.5 km). Dispatchers can enter the real figure instead.

**Business rules in services, not views.** Changing a role or deactivating a user goes
through `apps/accounts/services.py`, which enforces rules such as "an organization must
keep at least one active admin" (using row locks so two admins cannot demote each other
at the same moment) and writes the audit entry in the same transaction.

**An audit log that cannot be edited.** Audit rows refuse updates and deletes at the
model level, the admin site is read-only, and the API exposes no write endpoints. Each
entry keeps a copy of the actor's email so history stays readable.

**Pinned, minimal dependencies.** Python and npm dependencies are pinned to exact
versions and audited in CI. Packages are added only when a feature needs them.

## Security measures

The full audit, item by item with evidence, is in
[docs/security-audit.md](docs/security-audit.md). In summary:

- Secrets only in environment variables; `.env` is git-ignored and only `.env.example`
  with placeholder values is committed. CI scans the full git history with gitleaks.
- Separate `dev`, `prod` and `test` settings. Production forces `DEBUG=False`, refuses
  to start without an explicit host list or with a short secret key, and enables HTTPS
  redirects, HSTS and secure cookies.
- Role-based permissions enforced by the API, with tests for each role.
- Passwords hashed with Argon2 (PBKDF2 remains available so older hashes still verify),
  with Django's password-strength validators.
- All input validated by DRF serializers. The API returns JSON only. ESLint forbids
  `dangerouslySetInnerHTML` in the frontend.
- Rate limits on sign-in, token refresh and all write requests.
- CORS allows only the configured frontend origin; CSRF protection on cookie-based
  endpoints.
- Security headers: HSTS, Content-Security-Policy, X-Content-Type-Options,
  X-Frame-Options, Referrer-Policy, Permissions-Policy and Cross-Origin-Opener-Policy.
- The app connects to Postgres as a dedicated non-superuser role. In production,
  migrations run as the owner role and requests as a role that can only read and write
  rows, and cannot edit or delete audit entries. The database port is bound to localhost
  in development.
- Unknown URLs return a JSON 404, never a debug page. Production builds ship no source
  maps, and the Docker images exclude `.git`, `.env` and backup files.
- Tests prove that users cannot read or change another organization's members, audit
  entries, riders, shipments or delivery attempts, or assign another organization's
  rider. Other tests pin the number of database queries on list endpoints so N+1
  regressions fail CI.

## Environment variables

| Variable                   | Required         | Default             | Purpose                                                                 |
| -------------------------- | ---------------- | ------------------- | ----------------------------------------------------------------------- |
| `DJANGO_SETTINGS_MODULE`   | yes              | `config.settings.prod` in the image | `config.settings.dev`, `.prod` or `.test`                |
| `DJANGO_SECRET_KEY`        | yes              |                     | Signing key; at least 50 characters in production                       |
| `DJANGO_ALLOWED_HOSTS`     | yes (prod)       | dev: localhost      | Comma-separated hostnames the API answers to                            |
| `DJANGO_ADMIN_URL`         | no               | empty (disabled)    | Path for the Django admin, for example `ops-7f3a/`                      |
| `DATABASE_URL`             | yes              |                     | Postgres connection URL; add `?sslmode=require` for hosted databases    |
| `DB_CONN_MAX_AGE`          | no               | `60`                | Seconds to keep database connections open                               |
| `REDIS_URL`                | yes              |                     | Redis for cache and rate limits (`rediss://` for TLS)                   |
| `CELERY_BROKER_URL`        | no               | `REDIS_URL`         | Redis for background jobs                                               |
| `FRONTEND_ORIGIN`          | yes              |                     | The one origin allowed by CORS and CSRF                                 |
| `JWT_ACCESS_TOKEN_MINUTES` | no               | `10`                | Access-token lifetime                                                   |
| `JWT_REFRESH_TOKEN_DAYS`   | no               | `7`                 | Refresh-token lifetime                                                  |
| `JWT_SIGNING_KEY`          | no               | `DJANGO_SECRET_KEY` | Separate key so tokens can be rotated independently                     |
| `REFRESH_COOKIE_SAMESITE`  | no               | `Strict`            | Only change if the frontend cannot proxy `/api`                         |
| `NUM_PROXIES`              | no               | `0`                 | Trusted proxies in front of the app, for client-IP detection            |
| `THROTTLE_LOGIN_IP`        | no               | `20/min`            | Sign-in attempts per IP                                                 |
| `THROTTLE_LOGIN_EMAIL`     | no               | `5/min`             | Sign-in attempts per account                                            |
| `THROTTLE_TOKEN_REFRESH`   | no               | `30/min`            | Refresh and sign-out calls per IP                                       |
| `THROTTLE_WRITES`          | no               | `120/min`           | Write requests per user                                                 |
| `THROTTLE_EXPORTS`         | no               | `10/min`            | CSV exports per user                                                    |
| `SECURE_HSTS_SECONDS`      | no               | `31536000`          | HSTS max-age in production                                              |
| `SECURE_HSTS_PRELOAD`      | no               | `false`             | Opt in only once the domain is final                                    |
| `POSTGRES_PASSWORD`        | Compose only     |                     | Superuser password for the local database container                     |
| `APP_DB_NAME`, `APP_DB_USER`, `APP_DB_PASSWORD` | Compose only | | The least-privilege role the app uses locally                 |
| `VITE_API_PROXY_TARGET`    | no               | `http://localhost:8000` | Where the Vite dev server forwards `/api`                           |

Deployment adds `DATABASE_MIGRATION_URL`, `RUN_MIGRATIONS`, `WEB_CONCURRENCY` and
`PORT`; [docs/deployment.md](docs/deployment.md) lists every variable per service.

## Deployment

The API deploys to Render from `render.yaml`, the database to Neon, Redis to Upstash and
the frontend to Vercel from `frontend/vercel.json`, all on free tiers. The step-by-step
guide, including the least-privilege database role, is in
[docs/deployment.md](docs/deployment.md).

## Known limitations and next steps

- One organization per user (see design decisions).
- Shipment details cannot be edited after creation yet; cancel and recreate instead.
- Zone centroids are approximate and distance estimates ignore actual routes.
- Proximity uses each rider's home zone, not their live position.
- If the ranking shifts between opening the dialog and confirming (for example, the hour
  changes or another dispatcher assigns a parcel), the server may ask for an override
  reason even though the dispatcher picked the rider shown as top. The dialog then shows
  that message and the dispatcher can reopen it to see the fresh ranking.
- There is no self-service password reset yet; admins set a temporary password when
  adding a member.
- Signing in from two tabs at exactly the same moment can sign one of them out, because
  refresh tokens rotate on every use. The client already deduplicates refreshes within a
  tab.
- Risk scores are computed on request rather than stored, so the shipment list cannot
  yet be sorted or filtered by risk.
- Analytics count only what the app records. A parcel delivered late without a failed
  attempt has no recorded reason, so it does not appear in "Top delay reasons".
- Seeded history has no audit log entries; the audit log starts with real activity.
- Render's free tier sleeps when idle, so the first request after a quiet period is
  slow, and it has no background worker; see the deployment guide for running the
  token clean-up without one.
- See the residual risks in [docs/security-audit.md](docs/security-audit.md): inline
  styles allowed by the CSP, coarse per-IP limits behind the Vercel proxy, and no
  password reset or MFA yet.
