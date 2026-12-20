# syntax=docker/dockerfile:1

# --- Build stage: compile wheels so the runtime image needs no compilers ---
FROM python:3.12-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY requirements/ requirements/
ARG REQUIREMENTS=base
RUN pip wheel --wheel-dir /wheels -r requirements/${REQUIREMENTS}.txt

# --- Runtime stage ---
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    PORT=8000

RUN groupadd --system app && useradd --system --gid app --home /app app
WORKDIR /app

COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels /wheels/* && rm -rf /wheels

COPY --chown=app:app . .

# collectstatic needs settings to import; these placeholders exist only for this step
# and are never present in the running container.
RUN DJANGO_SECRET_KEY=build-only-placeholder-value-that-is-long-enough-for-checks-0000 \
    DJANGO_ALLOWED_HOSTS=localhost \
    FRONTEND_ORIGIN=http://localhost \
    DATABASE_URL=postgres://build:build@localhost:5432/build \
    REDIS_URL=redis://localhost:6379/0 \
    python manage.py collectstatic --noinput

USER app
EXPOSE 8000

CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT} --workers ${WEB_CONCURRENCY:-2} --access-logfile - --forwarded-allow-ips='*'"]
