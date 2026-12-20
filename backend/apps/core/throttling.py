"""Rate limits backed by the shared cache (Redis in deployed environments)."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView


class WriteRateThrottle(UserRateThrottle):
    """Limit state-changing requests per user (or per IP when anonymous). Reads are free."""

    scope = "writes"

    def allow_request(self, request: Request, view: APIView) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return super().allow_request(request, view)


class _ClientIPThrottle(SimpleRateThrottle):
    """Always key on client IP, even if the request carries credentials.

    DRF's AnonRateThrottle skips authenticated requests, which would let anyone holding
    a valid token bypass the login limit while guessing someone else's password.
    """

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginIPThrottle(_ClientIPThrottle):
    scope = "login_ip"


class TokenRefreshThrottle(_ClientIPThrottle):
    scope = "token_refresh"


class LoginEmailThrottle(SimpleRateThrottle):
    """Limit attempts against a single account, regardless of how many IPs are used."""

    scope = "login_email"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        email = request.data.get("email") if hasattr(request.data, "get") else None
        if not isinstance(email, str) or not email.strip():
            return None
        # Hash the address so cache keys never contain personal data.
        digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}
