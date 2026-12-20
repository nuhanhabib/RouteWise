import pytest
from django.urls import reverse

from apps.accounts.models import Role, User
from apps.audit.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

NEW_MEMBER = {
    "email": "rahim@gulshan-express.example.com",
    "full_name": "Rahim Uddin",
    "role": "dispatcher",
    "password": "a-long-unique-passphrase",
}


class TestRolePermissions:
    @pytest.mark.parametrize("role", [Role.DISPATCHER, Role.VIEWER])
    def test_non_admins_cannot_list_members(self, role, auth_client, org_a, make_user):
        user = make_user(org_a, role=role)
        assert auth_client(user).get(reverse("user-list")).status_code == 403

    @pytest.mark.parametrize("role", [Role.DISPATCHER, Role.VIEWER])
    def test_non_admins_cannot_create_members(self, role, auth_client, org_a, make_user):
        user = make_user(org_a, role=role)
        response = auth_client(user).post(reverse("user-list"), NEW_MEMBER, format="json")
        assert response.status_code == 403
        assert not User.objects.filter(email=NEW_MEMBER["email"]).exists()

    def test_viewer_cannot_promote_themselves(self, auth_client, org_a, make_user):
        viewer = make_user(org_a, role=Role.VIEWER)
        response = auth_client(viewer).patch(
            reverse("user-detail", args=[viewer.pk]), {"role": "admin"}, format="json"
        )
        assert response.status_code == 403
        viewer.refresh_from_db()
        assert viewer.role == Role.VIEWER

    def test_demoted_admin_loses_access_immediately(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        make_user(org_a, role=Role.ADMIN)
        client = auth_client(admin)
        User.objects.filter(pk=admin.pk).update(role=Role.VIEWER)
        # Roles are read from the database on each request, not trusted from the token.
        assert client.get(reverse("user-list")).status_code == 403


class TestAdminManagesMembers:
    def test_lists_members_of_own_organization(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        make_user(org_a, role=Role.VIEWER)
        response = auth_client(admin).get(reverse("user-list"))
        assert response.status_code == 200
        assert response.json()["count"] == 2

    def test_creates_member_in_own_organization(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).post(reverse("user-list"), NEW_MEMBER, format="json")

        assert response.status_code == 201
        created = User.objects.get(email=NEW_MEMBER["email"])
        assert created.organization == org_a
        assert created.role == Role.DISPATCHER
        assert created.check_password(NEW_MEMBER["password"])
        assert AuditLog.objects.filter(
            action=AuditAction.USER_CREATED, target_id=str(created.pk), actor=admin
        ).exists()

    def test_ignores_an_organization_supplied_by_the_client(
        self, auth_client, org_a, org_b, make_user
    ):
        admin = make_user(org_a, role=Role.ADMIN)
        payload = {**NEW_MEMBER, "organization": org_b.pk}
        auth_client(admin).post(reverse("user-list"), payload, format="json")
        assert User.objects.get(email=NEW_MEMBER["email"]).organization == org_a

    def test_rejects_weak_password(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).post(
            reverse("user-list"), {**NEW_MEMBER, "password": "12345678"}, format="json"
        )
        assert response.status_code == 400
        assert "password" in response.json()

    def test_rejects_duplicate_email_case_insensitively(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        make_user(org_a, email=NEW_MEMBER["email"])
        response = auth_client(admin).post(
            reverse("user-list"),
            {**NEW_MEMBER, "email": NEW_MEMBER["email"].upper()},
            format="json",
        )
        assert response.status_code == 400
        assert "email" in response.json()

    def test_role_change_is_audited_with_before_and_after(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        member = make_user(org_a, role=Role.VIEWER)

        response = auth_client(admin).patch(
            reverse("user-detail", args=[member.pk]), {"role": "dispatcher"}, format="json"
        )

        assert response.status_code == 200
        assert response.json()["role"] == "dispatcher"
        entry = AuditLog.objects.get(action=AuditAction.USER_ROLE_CHANGED)
        assert entry.changes == {"role": {"from": "viewer", "to": "dispatcher"}}
        assert entry.actor == admin
        assert entry.target_id == str(member.pk)

    def test_cannot_remove_the_last_admin(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).patch(
            reverse("user-detail", args=[admin.pk]), {"role": "viewer"}, format="json"
        )
        assert response.status_code == 400
        admin.refresh_from_db()
        assert admin.role == Role.ADMIN
        assert not AuditLog.objects.filter(action=AuditAction.USER_ROLE_CHANGED).exists()

    def test_can_step_down_when_another_admin_exists(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).patch(
            reverse("user-detail", args=[admin.pk]), {"role": "viewer"}, format="json"
        )
        assert response.status_code == 200

    def test_cannot_deactivate_self(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).patch(
            reverse("user-detail", args=[admin.pk]), {"is_active": False}, format="json"
        )
        assert response.status_code == 400

    def test_deactivation_is_audited_and_blocks_api_access(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        member = make_user(org_a, role=Role.DISPATCHER)
        member_client = auth_client(member)

        response = auth_client(admin).patch(
            reverse("user-detail", args=[member.pk]), {"is_active": False}, format="json"
        )

        assert response.status_code == 200
        assert AuditLog.objects.filter(action=AuditAction.USER_DEACTIVATED).exists()
        assert member_client.get(reverse("auth-me")).status_code == 401

    def test_put_is_not_allowed(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).put(
            reverse("user-detail", args=[admin.pk]), {"role": "admin"}, format="json"
        )
        assert response.status_code == 405

    def test_delete_is_not_allowed(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        member = make_user(org_a)
        response = auth_client(admin).delete(reverse("user-detail", args=[member.pk]))
        assert response.status_code == 405
        assert User.objects.filter(pk=member.pk).exists()
