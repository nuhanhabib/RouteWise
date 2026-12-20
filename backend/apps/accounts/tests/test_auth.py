import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework.throttling import SimpleRateThrottle
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from apps.accounts.models import Role, User
from apps.audit.models import AuditAction, AuditLog
from conftest import DEFAULT_PASSWORD

COOKIE = settings.REFRESH_COOKIE["name"]

pytestmark = pytest.mark.django_db


def _csrf(client) -> str:
    return client.get(reverse("auth-csrf")).json()["csrfToken"]


def _login(client, email, password=DEFAULT_PASSWORD):
    token = _csrf(client)
    return client.post(
        reverse("auth-login"),
        {"email": email, "password": password},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )


class TestLogin:
    def test_returns_access_token_and_sets_httponly_refresh_cookie(
        self, csrf_client, org_a, make_user
    ):
        user = make_user(org_a, role=Role.DISPATCHER)

        response = _login(csrf_client, user.email)

        assert response.status_code == 200
        body = response.json()
        assert body["access"]
        assert body["user"]["email"] == user.email
        assert body["user"]["role"] == "dispatcher"
        assert body["user"]["organization"]["id"] == org_a.id
        assert "refresh" not in body, "the refresh token must only travel in the cookie"

        cookie = response.cookies[COOKIE]
        assert cookie["httponly"]
        assert cookie["path"] == "/api/auth/"
        assert cookie["samesite"] == "Strict"

    def test_email_is_case_insensitive(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        assert _login(csrf_client, user.email.upper()).status_code == 200

    def test_wrong_password_is_rejected_with_generic_message(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        response = _login(csrf_client, user.email, password="wrong-password-123")
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password."
        assert COOKIE not in response.cookies

    def test_unknown_email_gets_the_same_message(self, csrf_client, db):
        response = _login(csrf_client, "nobody@example.com")
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password."

    def test_inactive_user_cannot_sign_in(self, csrf_client, org_a, make_user):
        user = make_user(org_a, is_active=False)
        assert _login(csrf_client, user.email).status_code == 401

    def test_superuser_without_organization_cannot_use_the_api(self, csrf_client, db):
        User.objects.create_superuser(
            email="ops@example.com", password=DEFAULT_PASSWORD, full_name="Ops"
        )
        assert _login(csrf_client, "ops@example.com").status_code == 401

    def test_requires_csrf_token(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        response = csrf_client.post(
            reverse("auth-login"),
            {"email": user.email, "password": DEFAULT_PASSWORD},
            format="json",
        )
        assert response.status_code == 403
        assert "CSRF" in response.json()["detail"]

    def test_successful_sign_in_is_audited(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        _login(csrf_client, user.email)
        entry = AuditLog.objects.get(action=AuditAction.LOGIN)
        assert entry.organization == org_a
        assert entry.actor == user

    def test_rejects_malformed_input(self, csrf_client, db):
        token = _csrf(csrf_client)
        response = csrf_client.post(
            reverse("auth-login"),
            {"email": "not-an-email", "password": ""},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        assert response.status_code == 400
        assert set(response.json()) == {"email", "password"}


class TestLoginRateLimit:
    def test_repeated_failures_for_one_account_are_throttled(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        statuses = [
            _login(csrf_client, user.email, password=f"wrong-{i}").status_code for i in range(6)
        ]
        assert statuses[:5] == [401] * 5
        assert statuses[5] == 429

    def test_a_valid_token_does_not_bypass_the_ip_limit(
        self, csrf_client, org_a, make_user, monkeypatch
    ):
        # DRF reads rates once at import, so patch the class attribute directly.
        rates = {**SimpleRateThrottle.THROTTLE_RATES, "login_ip": "1/min"}
        monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)
        attacker = make_user(org_a)
        access = _login(csrf_client, attacker.email).json()["access"]
        csrf_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = _login(csrf_client, "victim@example.com", password="guess")
        assert response.status_code == 429


class TestRefresh:
    def test_rotates_the_refresh_cookie_and_blacklists_the_old_one(
        self, csrf_client, org_a, make_user
    ):
        user = make_user(org_a)
        old_refresh = _login(csrf_client, user.email).cookies[COOKIE].value

        response = csrf_client.post(reverse("auth-refresh"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))

        assert response.status_code == 200
        assert response.json()["access"]
        assert response.json()["user"]["id"] == user.id
        new_refresh = response.cookies[COOKIE].value
        assert new_refresh and new_refresh != old_refresh
        assert BlacklistedToken.objects.filter(token__token=old_refresh).exists()

    def test_replaying_a_rotated_refresh_token_fails(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        old_refresh = _login(csrf_client, user.email).cookies[COOKIE].value
        csrf_client.post(reverse("auth-refresh"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))

        csrf_client.cookies[COOKIE] = old_refresh
        response = csrf_client.post(reverse("auth-refresh"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))
        assert response.status_code == 401

    def test_without_cookie_returns_401(self, csrf_client, db):
        response = csrf_client.post(reverse("auth-refresh"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))
        assert response.status_code == 401

    def test_requires_csrf_token(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        _login(csrf_client, user.email)
        assert csrf_client.post(reverse("auth-refresh")).status_code == 403

    def test_deactivated_user_cannot_refresh(self, csrf_client, org_a, make_user):
        user = make_user(org_a)
        _login(csrf_client, user.email)
        User.objects.filter(pk=user.pk).update(is_active=False)

        response = csrf_client.post(reverse("auth-refresh"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))
        assert response.status_code == 401


class TestLogout:
    def test_blacklists_the_refresh_token_and_clears_the_cookie(
        self, csrf_client, org_a, make_user
    ):
        user = make_user(org_a)
        refresh = _login(csrf_client, user.email).cookies[COOKIE].value

        response = csrf_client.post(reverse("auth-logout"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))

        assert response.status_code == 204
        assert response.cookies[COOKIE].value == ""
        assert BlacklistedToken.objects.filter(token__token=refresh).exists()

    def test_is_safe_to_call_when_not_signed_in(self, csrf_client, db):
        response = csrf_client.post(reverse("auth-logout"), HTTP_X_CSRFTOKEN=_csrf(csrf_client))
        assert response.status_code == 204


class TestMe:
    def test_returns_the_current_user(self, auth_client, org_a, make_user):
        user = make_user(org_a, role=Role.ADMIN)
        response = auth_client(user).get(reverse("auth-me"))
        assert response.status_code == 200
        assert response.json()["email"] == user.email
        assert "password" not in response.json()

    def test_requires_authentication(self, api_client, db):
        assert api_client.get(reverse("auth-me")).status_code == 401

    def test_rejects_a_tampered_token(self, api_client, org_a, make_user, auth_client):
        user = make_user(org_a)
        good = auth_client(user)._credentials["HTTP_AUTHORIZATION"]
        api_client.credentials(HTTP_AUTHORIZATION=good[:-2] + "xx")
        assert api_client.get(reverse("auth-me")).status_code == 401
