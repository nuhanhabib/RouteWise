"""Local development settings. Never use these in a deployed environment."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "dev-only-insecure-key-0123456789abcdef")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:5173")
os.environ.setdefault("DJANGO_ADMIN_URL", "admin/")

from .base import *

DEBUG = True
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "backend"])

# Plain HTTP on localhost: Secure cookies would be dropped by some browsers.
REFRESH_COOKIE["secure"] = False

# No collected static files outside production; serve straight from app directories.
WHITENOISE_AUTOREFRESH = True
WHITENOISE_USE_FINDERS = True
