# Deploying RouteWise on free tiers

This guide puts the API on **Render**, PostgreSQL on **Neon**, Redis on **Upstash** and
the frontend on **Vercel**. Each has a free tier that is enough for a demo. Railway works
for the API too (see the end).

```mermaid
flowchart LR
    U["Browser"] -->|HTTPS| V["Vercel<br/>static build + /api rewrite"]
    V -->|"/api/* (HTTPS)"| R["Render<br/>Django + gunicorn (Docker)"]
    R -->|"TLS, routewise_app role"| N[("Neon PostgreSQL")]
    R -->|"TLS (rediss://)"| UP[("Upstash Redis")]
```

The browser only ever talks to the Vercel domain. Vercel forwards `/api/*` to Render, so
the API is same-origin for the browser and the refresh-token cookie can stay
`SameSite=Strict`.

Pick regions close to Dhaka and to each other: Singapore on Render, AWS
`ap-southeast-1` (Singapore) on Neon and Upstash.

## 1. Neon (PostgreSQL)

1. Create a project in AWS Singapore. Neon creates a database (`neondb`) and an owner
   role (`neondb_owner`).
2. Copy the owner's connection string. This becomes `DATABASE_MIGRATION_URL` and is used
   only to run migrations. Keep `?sslmode=require` on the end.
3. Do **not** create the app role yet; the tables must exist first (step 3.4).

## 2. Upstash (Redis)

1. Create a Redis database in AWS Singapore with TLS enabled.
2. Copy the `rediss://` URL. This becomes `REDIS_URL`.

RouteWise uses Redis for the analytics cache and rate-limit counters, which costs a few
commands per request. The Celery worker is different: it polls Redis continuously and
would use up a free plan's command allowance quickly. That is why the worker is optional
(see step 5).

## 3. Render (API)

1. Generate a secret key and keep it somewhere safe:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(64))"
   ```

2. In Render, choose **New > Blueprint**, select this repository, and Render reads
   `render.yaml`. Fill in the values it asks for (see the table below). For the first
   deploy, set `DATABASE_URL` to the **owner** connection string as well; you will switch
   it in step 4.
3. Deploy. The container runs migrations (as the owner, via `DATABASE_MIGRATION_URL`)
   and then starts gunicorn. Check `https://<service>.onrender.com/api/health/ready/`
   returns `{"status": "ok", ...}`.
4. Create the least-privilege role. In Neon's SQL editor, as `neondb_owner`, run
   [`neon-app-role.sql`](neon-app-role.sql) after replacing the placeholder password.
   Then build its connection string (same host, user `routewise_app`, the new password,
   `?sslmode=require`) and set it as `DATABASE_URL` on Render. Redeploy.

   From now on, requests run as `routewise_app`, which can read and write rows but cannot
   create, alter or drop tables, and cannot edit or delete audit log entries. Only
   migrations use the owner role.

5. Optional: create demo data. Render's free plan has no shell, so run the seed from your
   own machine against Neon, using the owner connection string:

   ```bash
   cd backend
   DJANGO_SETTINGS_MODULE=config.settings.prod \
   DATABASE_URL='<owner connection string>' \
   REDIS_URL='<upstash url>' DJANGO_SECRET_KEY='<the secret key>' \
   DJANGO_ALLOWED_HOSTS=localhost FRONTEND_ORIGIN='<vercel url>' \
   python manage.py seed_demo
   ```

   It prints three sign-ins once; store them in a password manager. All seeded data is
   synthetic.

Render's free web services sleep after a period without traffic; the first request
afterwards takes several seconds while the container wakes.

## 4. Vercel (frontend)

1. Edit [`frontend/vercel.json`](../frontend/vercel.json) and replace
   `REPLACE-WITH-YOUR-API-HOST.onrender.com` with your Render hostname. Commit it. (The
   rewrite target is static configuration, so it lives in the file, not in an
   environment variable.)
2. In Vercel, import the repository and set **Root Directory** to `frontend`. Vercel
   reads the build settings from `vercel.json`. No environment variables are needed.
3. Deploy, then set `FRONTEND_ORIGIN` on Render to the Vercel URL (for example
   `https://routewise.vercel.app`) and redeploy the API.

`vercel.json` also sets the security headers (Content-Security-Policy, HSTS,
X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy). The
end-to-end tests run against the same headers, so a policy that would break the app
fails CI before it reaches Vercel.

## 5. Optional: the background worker

The worker runs one scheduled job: deleting expired refresh tokens once a day. Nothing
users see depends on it. Two ways to run it:

- **A Render worker** (paid): uncomment the worker block in `render.yaml`. Consider a
  separate Redis for its broker (`CELERY_BROKER_URL`) so polling does not eat into the
  Upstash allowance.
- **No worker:** run the same clean-up occasionally with
  `python manage.py flushexpiredtokens` (simplejwt's built-in command), for example from
  a scheduled GitHub Action or by hand.

## Environment variables

### Render (API)

| Variable | Required | Example or default | Notes |
|---|---|---|---|
| `DJANGO_SETTINGS_MODULE` | yes | `config.settings.prod` | Set by `render.yaml`. |
| `DJANGO_SECRET_KEY` | yes | 64+ random characters | Production refuses to start with fewer than 50. Never reuse the development value. |
| `DJANGO_ALLOWED_HOSTS` | yes | `routewise-api.onrender.com` | Comma-separated. Wildcards are refused. |
| `FRONTEND_ORIGIN` | yes | `https://routewise.vercel.app` | The only origin allowed by CORS and CSRF. No trailing slash. |
| `DATABASE_URL` | yes | `postgres://routewise_app:...@ep-xxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require` | The least-privilege role. |
| `DATABASE_MIGRATION_URL` | recommended | `postgres://neondb_owner:...@.../neondb?sslmode=require` | Used only by migrations at start-up. If unset, migrations use `DATABASE_URL`. |
| `RUN_MIGRATIONS` | no | `true` | Set `false` to skip migrations at start-up. |
| `REDIS_URL` | yes | `rediss://default:...@xxx.upstash.io:6379` | Cache and rate limits. |
| `CELERY_BROKER_URL` | no | `REDIS_URL` | Only used by the worker. |
| `NUM_PROXIES` | yes | `1` | Trusted proxies in front of gunicorn. See the note below. |
| `WEB_CONCURRENCY` | no | `2` | Gunicorn worker processes. Two fit the free plan's memory. |
| `DJANGO_ADMIN_URL` | no | empty (admin disabled) | Set to an unguessable path such as `ops-4f7a2c/` to enable the Django admin. |
| `JWT_SIGNING_KEY` | no | `DJANGO_SECRET_KEY` | A separate key lets you invalidate all sessions without rotating the secret key. |
| `JWT_ACCESS_TOKEN_MINUTES` | no | `10` | |
| `JWT_REFRESH_TOKEN_DAYS` | no | `7` | |
| `REFRESH_COOKIE_SAMESITE` | no | `Strict` | Only change if the frontend cannot proxy `/api`. |
| `SECURE_HSTS_SECONDS` | no | `31536000` | |
| `SECURE_HSTS_PRELOAD` | no | `false` | Opt in only once the domain is final; preloading is hard to undo. |
| `DB_CONN_MAX_AGE` | no | `60` | Seconds to reuse database connections. |
| `THROTTLE_LOGIN_IP`, `THROTTLE_LOGIN_EMAIL`, `THROTTLE_TOKEN_REFRESH`, `THROTTLE_WRITES`, `THROTTLE_EXPORTS` | no | `20/min`, `5/min`, `30/min`, `120/min`, `10/min` | Rate limits. |
| `PORT` | set by Render | | Gunicorn listens on it. |

**About `NUM_PROXIES`.** It tells the app how many entries at the end of
`X-Forwarded-For` were added by proxies it trusts, which decides the IP used for per-IP
rate limits and audit entries. Render's own proxy adds the address that connected to it,
so `1` is safe. Through the Vercel rewrite, that address is a Vercel edge node rather
than the user, so per-IP sign-in limits apply per edge node. A value of `2` would recover
the user's IP, but anyone calling the Render URL directly could then forge it. RouteWise
keeps `1` and relies on the per-account sign-in limit, which cannot be spoofed.

### Vercel (frontend)

None. The API location is in `vercel.json`, and the app calls `/api` on its own origin.

### Neon and Upstash

Nothing to configure beyond creating them; their connection strings go into Render.

## After deploying: checks

```bash
API=https://<service>.onrender.com
WEB=https://<project>.vercel.app

curl -s $API/api/health/ready/                     # {"status":"ok",...}
curl -sI $WEB/ | grep -iE 'content-security|strict-transport|x-frame'
curl -sI $WEB/api/health/ready/ | head -1          # 200 through the rewrite
curl -s  $API/api/does-not-exist/                  # {"detail":"Not found."}, no debug page
curl -sI $WEB/assets/ | head -1                    # no directory listing
```

Then sign in on the Vercel URL, reload the page (you should stay signed in), and sign
out.

## Railway instead of Render

Railway builds `backend/Dockerfile` directly. Create a service from the repository with
root directory `backend`, add the same environment variables, and set the health check
path to `/api/health/`. For the worker, add a second service from the same repository
with the start command `scripts/start-worker.sh`. Railway sets `PORT` itself.
