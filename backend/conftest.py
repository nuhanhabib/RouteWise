from collections.abc import Callable

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Organization, Role, User

DEFAULT_PASSWORD = "correct-horse-battery-42"


@pytest.fixture(autouse=True)
def _clear_cache():
    """Rate-limit counters live in the cache; start every test from zero."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def csrf_client() -> APIClient:
    """A client that enforces CSRF exactly like a browser-facing deployment would."""
    return APIClient(enforce_csrf_checks=True)


@pytest.fixture
def org_a(db) -> Organization:
    return Organization.objects.create(name="Gulshan Express", slug="gulshan-express")


@pytest.fixture
def org_b(db) -> Organization:
    return Organization.objects.create(name="Mirpur Couriers", slug="mirpur-couriers")


@pytest.fixture
def make_user(db) -> Callable[..., User]:
    counter = {"n": 0}

    def _make(
        organization: Organization,
        role: str = Role.VIEWER,
        email: str | None = None,
        password: str = DEFAULT_PASSWORD,
        **extra,
    ) -> User:
        counter["n"] += 1
        return User.objects.create_user(
            email=email or f"user{counter['n']}@{organization.slug}.example.com",
            password=password,
            full_name=extra.pop("full_name", f"User {counter['n']}"),
            organization=organization,
            role=role,
            **extra,
        )

    return _make


@pytest.fixture
def auth_client() -> Callable[[User], APIClient]:
    """Return an API client authenticated with a real access token for the given user."""

    def _client(user: User) -> APIClient:
        client = APIClient()
        token = RefreshToken.for_user(user).access_token
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    return _client
