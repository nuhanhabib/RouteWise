import importlib
import sys

import pytest
from django.urls import reverse

from apps.core.network import client_ip


class TestHealth:
    def test_liveness(self, api_client):
        response = api_client.get(reverse("health-live"))
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_liveness_answers_platform_probes_on_any_host(self, client):
        response = client.get("/api/health/", HTTP_HOST="10.0.0.12:8000")
        assert response.status_code == 200

    def test_other_endpoints_still_reject_unknown_hosts(self, client):
        assert client.get("/api/health/ready/", HTTP_HOST="evil.example").status_code == 400

    @pytest.mark.django_db
    def test_readiness_reports_dependencies(self, api_client):
        response = api_client.get(reverse("health-ready"))
        assert response.status_code == 200
        assert response.json()["checks"] == {"database": True, "cache": True}


class TestSecurityHeaders:
    @pytest.mark.django_db
    def test_api_responses_carry_security_headers(self, api_client):
        response = api_client.get(reverse("health-ready"))
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["X-Frame-Options"] == "DENY"
        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "default-src 'none'" in response["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
        assert "camera=()" in response["Permissions-Policy"]

    def test_unknown_routes_return_json_404_not_a_debug_page(self, api_client):
        response = api_client.get("/api/does-not-exist/")
        assert response.status_code == 404
        assert response["Content-Type"] == "application/json"
        assert response.json() == {"detail": "Not found."}

    def test_api_does_not_expose_browsable_html(self, api_client):
        response = api_client.get(reverse("auth-csrf"), HTTP_ACCEPT="text/html")
        assert response["Content-Type"] == "application/json"


class TestCors:
    def test_allows_only_the_configured_frontend_origin(self, api_client):
        allowed = api_client.get(reverse("auth-csrf"), HTTP_ORIGIN="http://localhost:5173")
        assert allowed["Access-Control-Allow-Origin"] == "http://localhost:5173"
        assert allowed["Access-Control-Allow-Credentials"] == "true"

        denied = api_client.get(reverse("auth-csrf"), HTTP_ORIGIN="https://evil.example")
        assert "Access-Control-Allow-Origin" not in denied


class TestClientIp:
    def test_ignores_forwarded_header_when_no_proxies_are_trusted(self, rf):
        request = rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.2.3.4")
        assert client_ip(request) == "10.0.0.1"

    def test_reads_the_hop_added_by_the_trusted_proxy(self, rf, settings):
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        request = rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9")
        # The left-most value is client-controlled; only the proxy's hop is trusted.
        assert client_ip(request) == "203.0.113.9"


class TestProductionSettings:
    @pytest.fixture
    def prod_settings(self, monkeypatch):
        monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 64)
        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.routewise.example")
        monkeypatch.setenv("FRONTEND_ORIGIN", "https://routewise.example")
        monkeypatch.setenv("DATABASE_URL", "postgres://u:p@db.example:5432/routewise")
        monkeypatch.setenv("REDIS_URL", "rediss://cache.example:6379/0")
        monkeypatch.delenv("DJANGO_ADMIN_URL", raising=False)

        def load():
            sys.modules.pop("config.settings.prod", None)
            sys.modules.pop("config.settings.base", None)
            return importlib.import_module("config.settings.prod")

        yield load
        sys.modules.pop("config.settings.prod", None)
        sys.modules.pop("config.settings.base", None)

    def test_hardened_defaults(self, prod_settings):
        prod = prod_settings()
        assert prod.DEBUG is False
        assert prod.ALLOWED_HOSTS == ["api.routewise.example"]
        assert prod.SECURE_SSL_REDIRECT is True
        assert prod.SECURE_HSTS_SECONDS >= 31536000
        assert prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE
        assert prod.REFRESH_COOKIE["secure"] is True
        assert prod.CORS_ALLOWED_ORIGINS == ["https://routewise.example"]
        assert prod.ADMIN_URL == ""

    def test_refuses_wildcard_hosts(self, prod_settings, monkeypatch):
        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "*")
        with pytest.raises(RuntimeError, match="ALLOWED_HOSTS"):
            prod_settings()

    def test_refuses_short_secret_key(self, prod_settings, monkeypatch):
        monkeypatch.setenv("DJANGO_SECRET_KEY", "short")
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            prod_settings()


def test_admin_pages_get_a_csp_that_allows_their_own_assets(client):
    response = client.get("/admin/login/")
    assert "default-src 'self'" in response["Content-Security-Policy"]
