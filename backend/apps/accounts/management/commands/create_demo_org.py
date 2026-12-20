import secrets
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.accounts.models import Organization, Role, User

DEMO_MEMBERS = [
    (Role.ADMIN, "admin", "Demo Admin"),
    (Role.DISPATCHER, "dispatcher", "Demo Dispatcher"),
    (Role.VIEWER, "viewer", "Demo Viewer"),
]


class Command(BaseCommand):
    help = (
        "Create a demo organization with one admin, one dispatcher and one viewer. "
        "Passwords are generated randomly and printed once."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--name", default="Demo Couriers Dhaka")
        parser.add_argument("--slug", default="demo-couriers")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        slug: str = options["slug"]
        if Organization.objects.filter(slug=slug).exists():
            raise CommandError(f"Organization '{slug}' already exists.")

        organization = Organization.objects.create(name=options["name"], slug=slug)
        self.stdout.write(f"Created organization: {organization.name}")

        for role, local_part, full_name in DEMO_MEMBERS:
            email = f"{local_part}@{slug}.example.com"
            password = secrets.token_urlsafe(12)
            User.objects.create_user(
                email=email,
                password=password,
                full_name=full_name,
                role=role,
                organization=organization,
            )
            self.stdout.write(f"  {role:<10}  {email}  password: {password}")

        self.stdout.write(
            self.style.WARNING("Store these passwords now; they are not shown again.")
        )
