"""Settings for the automated test suite."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-insecure-key-0123456789abcdef")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:5173")
os.environ.setdefault("DATABASE_URL", "postgres://routewise:routewise@localhost:5432/routewise")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("DJANGO_ADMIN_URL", "admin/")

from .base import *

ALLOWED_HOSTS = ["testserver", "localhost"]

# Each test gets an isolated in-memory cache so rate-limit counters never leak
# between tests.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Hashing speed is irrelevant to what the tests verify; Argon2 would only slow them down.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CELERY_TASK_ALWAYS_EAGER = True

# No collected static files outside production; serve straight from app directories.
WHITENOISE_AUTOREFRESH = True
WHITENOISE_USE_FINDERS = True
