import pytest
from django.urls import reverse

from apps.accounts.models import Role
from apps.audit.models import AuditAction, AuditLog
from apps.audit.services import record_event

pytestmark = pytest.mark.django_db


def test_entries_cannot_be_modified(org_a, make_user):
    actor = make_user(org_a, role=Role.ADMIN)
    entry = record_event(organization=org_a, actor=actor, action=AuditAction.USER_UPDATED)
    entry.action = AuditAction.LOGIN
    with pytest.raises(ValueError, match="immutable"):
        entry.save()


def test_entries_cannot_be_deleted(org_a, make_user):
    actor = make_user(org_a, role=Role.ADMIN)
    entry = record_event(organization=org_a, actor=actor, action=AuditAction.USER_UPDATED)
    with pytest.raises(ValueError, match="cannot be deleted"):
        entry.delete()
    assert AuditLog.objects.filter(pk=entry.pk).exists()


def test_records_target_and_client_ip(org_a, make_user, rf):
    actor = make_user(org_a, role=Role.ADMIN)
    target = make_user(org_a)
    request = rf.get("/", REMOTE_ADDR="203.0.113.7")

    entry = record_event(
        organization=org_a,
        actor=actor,
        action=AuditAction.USER_UPDATED,
        target=target,
        request=request,
    )

    assert entry.target_type == "user"
    assert entry.target_id == str(target.pk)
    assert entry.target_label == target.email
    assert entry.ip_address == "203.0.113.7"
    assert entry.actor_email == actor.email


@pytest.mark.parametrize("role", [Role.DISPATCHER, Role.VIEWER])
def test_only_admins_can_read_the_audit_log(role, auth_client, org_a, make_user):
    user = make_user(org_a, role=role)
    assert auth_client(user).get(reverse("audit-log-list")).status_code == 403


def test_audit_log_is_read_only_over_the_api(auth_client, org_a, make_user):
    admin = make_user(org_a, role=Role.ADMIN)
    response = auth_client(admin).post(reverse("audit-log-list"), {}, format="json")
    assert response.status_code == 405


def test_filters_by_action(auth_client, org_a, make_user):
    admin = make_user(org_a, role=Role.ADMIN)
    record_event(organization=org_a, actor=admin, action=AuditAction.LOGIN)
    record_event(organization=org_a, actor=admin, action=AuditAction.USER_CREATED)

    response = auth_client(admin).get(reverse("audit-log-list"), {"action": "user.created"})

    assert [row["action"] for row in response.json()["results"]] == ["user.created"]
