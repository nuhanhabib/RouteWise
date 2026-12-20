from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

# The API only returns JSON, so it needs no resources at all.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# The Django admin serves its own scripts, styles and forms from this origin.
ADMIN_CSP = (
    "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'"
)
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=()"


class SecurityHeadersMiddleware:
    """Add headers that Django's SecurityMiddleware does not cover."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response
        self.admin_prefix = f"/{settings.ADMIN_URL}" if settings.ADMIN_URL else None

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        is_admin = self.admin_prefix is not None and request.path.startswith(self.admin_prefix)
        response.headers.setdefault("Content-Security-Policy", ADMIN_CSP if is_admin else API_CSP)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response


class LivenessProbeMiddleware:
    """Answer the liveness probe before Django validates the Host header.

    Hosting platforms often probe containers on an internal address that is not in
    ALLOWED_HOSTS; Django would reject that with a 400 and the platform would keep
    restarting a healthy app. The response says nothing beyond "the process is up".
    Readiness (which touches the database) still goes through every normal check.
    """

    PATH = "/api/health/"

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == self.PATH and request.method in ("GET", "HEAD"):
            response = JsonResponse({"status": "ok"})
            response.headers["Cache-Control"] = "no-store"
            return response
        return self.get_response(request)
