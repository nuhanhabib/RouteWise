"""Per-organization cache versions for invalidating cached aggregates.

Cached results are stored under a key that includes the organization's current version
number. Bumping the version makes every older entry unreachable at once, so there is no
need to know or delete individual keys; the stale entries simply expire.
"""

from django.core.cache import cache
from django.db import transaction


def _key(namespace: str, organization_id: int) -> str:
    return f"version:{namespace}:{organization_id}"


def current(namespace: str, organization_id: int) -> int:
    return int(cache.get_or_set(_key(namespace, organization_id), 1, timeout=None) or 1)


def bump(namespace: str, organization_id: int) -> None:
    """Invalidate the namespace for this organization once the current transaction commits.

    Waiting for the commit matters: bumping earlier would let a concurrent request cache
    a result computed from data that is about to be rolled back or not yet visible.
    """

    def _bump() -> None:
        key = _key(namespace, organization_id)
        try:
            cache.incr(key)
        except ValueError:  # The key expired or was never set.
            cache.set(key, 2, timeout=None)

    transaction.on_commit(_bump)
