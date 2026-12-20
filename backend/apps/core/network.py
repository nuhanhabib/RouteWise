from django.conf import settings
from django.http import HttpRequest


def client_ip(request: HttpRequest) -> str | None:
    """Best-effort client IP, trusting only the configured number of proxies.

    Mirrors DRF's throttle logic so audit logs and rate limits agree on who the
    client is.
    """
    num_proxies: int = settings.REST_FRAMEWORK.get("NUM_PROXIES", 0) or 0
    remote_addr = request.META.get("REMOTE_ADDR")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if num_proxies > 0 and forwarded:
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if hops:
            return hops[-min(num_proxies, len(hops))]
    return remote_addr
