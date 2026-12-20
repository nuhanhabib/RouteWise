"""A user must never read or change another organization's data.

Every endpoint that exposes tenant data should have a test here. Requests for another
organization's objects must return 404, which does not reveal that the object exists.
"""

import pytest
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.audit.models import AuditAction, AuditLog
from apps.audit.services import record_event

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_a(org_a, make_user):
    return make_user(org_a, role=Role.ADMIN)


@pytest.fixture
def admin_b(org_b, make_user):
    return make_user(org_b, role=Role.ADMIN)


@pytest.fixture
def member_b(org_b, make_user):
    return make_user(org_b, role=Role.VIEWER)


def test_member_list_excludes_other_organizations(auth_client, admin_a, member_b):
    response = auth_client(admin_a).get(reverse("user-list"))
    emails = {row["email"] for row in response.json()["results"]}
    assert emails == {admin_a.email}


def test_cannot_retrieve_member_of_another_organization(auth_client, admin_a, member_b):
    response = auth_client(admin_a).get(reverse("user-detail", args=[member_b.pk]))
    assert response.status_code == 404


def test_cannot_change_role_of_member_in_another_organization(auth_client, admin_a, member_b):
    response = auth_client(admin_a).patch(
        reverse("user-detail", args=[member_b.pk]), {"role": "admin"}, format="json"
    )
    assert response.status_code == 404
    member_b.refresh_from_db()
    assert member_b.role == Role.VIEWER


def test_cannot_deactivate_member_in_another_organization(auth_client, admin_a, member_b):
    response = auth_client(admin_a).patch(
        reverse("user-detail", args=[member_b.pk]), {"is_active": False}, format="json"
    )
    assert response.status_code == 404
    assert User.objects.get(pk=member_b.pk).is_active


def test_last_admin_rule_counts_only_own_organization(auth_client, admin_a, admin_b):
    """An admin in another org must not count toward this org's last-admin check."""
    response = auth_client(admin_a).patch(
        reverse("user-detail", args=[admin_a.pk]), {"role": "viewer"}, format="json"
    )
    assert response.status_code == 400


def test_organization_endpoint_returns_only_own_organization(auth_client, admin_a, org_a):
    response = auth_client(admin_a).get(reverse("organization-current"))
    assert response.json() == {"id": org_a.id, "name": org_a.name, "slug": org_a.slug}


def test_audit_log_excludes_other_organizations(auth_client, admin_a, admin_b, org_a, org_b):
    record_event(organization=org_a, actor=admin_a, action=AuditAction.USER_UPDATED)
    record_event(organization=org_b, actor=admin_b, action=AuditAction.USER_UPDATED)

    response = auth_client(admin_a).get(reverse("audit-log-list"))

    assert response.status_code == 200
    assert [row["actor_email"] for row in response.json()["results"]] == [admin_a.email]


def test_cannot_retrieve_audit_entry_of_another_organization(auth_client, admin_a, admin_b, org_b):
    entry = record_event(organization=org_b, actor=admin_b, action=AuditAction.USER_UPDATED)
    response = auth_client(admin_a).get(reverse("audit-log-detail", args=[entry.pk]))
    assert response.status_code == 404
    assert AuditLog.objects.filter(pk=entry.pk).exists()
