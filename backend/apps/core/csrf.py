from django.http import HttpRequest, HttpResponseBase
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework.exceptions import PermissionDenied


class _CsrfCheck(CsrfViewMiddleware):
    def _reject(self, request: HttpRequest, reason: str) -> HttpResponseBase:
        raise PermissionDenied(f"CSRF check failed: {reason}")


def enforce_csrf(request: HttpRequest) -> None:
    """Run Django's CSRF validation on a DRF view.

    DRF exempts its views from CSRF because header-based tokens are immune to it.
    The auth endpoints are different: they read or set the refresh cookie, so a forged
    cross-site request could otherwise act on it.
    """
    check = _CsrfCheck(lambda _request: HttpResponseBase())
    check.process_request(request)
    check.process_view(request, lambda _request: HttpResponseBase(), (), {})
