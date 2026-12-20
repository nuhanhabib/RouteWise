from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import Organization, Role, User

pytestmark = pytest.mark.django_db


def test_creates_one_member_per_role_with_random_passwords():
    out = StringIO()
    call_command("create_demo_org", "--slug", "demo", stdout=out)

    organization = Organization.objects.get(slug="demo")
    roles = set(User.objects.filter(organization=organization).values_list("role", flat=True))
    assert roles == {Role.ADMIN, Role.DISPATCHER, Role.VIEWER}

    passwords = [
        line.rsplit(" ", 1)[-1] for line in out.getvalue().splitlines() if "password:" in line
    ]
    assert len(set(passwords)) == 3
    admin = User.objects.get(email="admin@demo.example.com")
    assert admin.check_password(passwords[0])


def test_refuses_to_overwrite_an_existing_organization():
    Organization.objects.create(name="Demo", slug="demo")
    with pytest.raises(CommandError):
        call_command("create_demo_org", "--slug", "demo", stdout=StringIO())
