"""Create a demo organization filled with SYNTHETIC delivery history.

    python manage.py seed_demo                      # 5,000 shipments over 60 days
    python manage.py seed_demo --shipments 500 --days 14 --slug small-demo
    DEMO_PASSWORD=... python manage.py seed_demo --password-env DEMO_PASSWORD

All data is invented; see apps/delivery/synthetic.py for how it is generated.
"""

import os
import random
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import models, transaction
from django.utils import timezone

from apps.accounts.models import Organization, Role, User
from apps.assignment.models import AssignmentDecision, OverrideReason
from apps.delivery.models import DeliveryAttempt, Rider, Shipment, Zone
from apps.delivery.synthetic import Plan, ZoneInfoLite, build_plan

BATCH_SIZE = 1000
MEMBERS = [
    (Role.ADMIN, "admin", "Demo Admin"),
    (Role.DISPATCHER, "dispatcher", "Demo Dispatcher"),
    (Role.VIEWER, "viewer", "Demo Viewer"),
]


class Command(BaseCommand):
    help = "Create a demo organization with synthetic riders, shipments and delivery attempts."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--name", default="Demo Couriers Dhaka (synthetic data)")
        parser.add_argument("--slug", default="demo-couriers")
        parser.add_argument("--shipments", type=int, default=5000)
        parser.add_argument("--days", type=int, default=60)
        parser.add_argument("--riders", type=int, default=40)
        parser.add_argument("--seed", type=int, default=20261220)
        parser.add_argument(
            "--password-env",
            help="Name of an environment variable holding the password for all three demo "
            "users (useful for automated tests). Random passwords are printed otherwise.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        self._validate(options)
        zones = [
            ZoneInfoLite(z.pk, z.slug, float(z.latitude), float(z.longitude))
            for z in Zone.objects.all()
        ]
        if not zones:
            raise CommandError("No zones found. Run migrations first.")

        now = timezone.now()
        plan = build_plan(
            zones=zones,
            shipments=options["shipments"],
            days=options["days"],
            riders=options["riders"],
            today=timezone.localdate(now),
            now=now,
            seed=options["seed"],
        )
        with transaction.atomic():
            organization = Organization.objects.create(name=options["name"], slug=options["slug"])
            credentials = self._create_members(organization, options.get("password_env"))
            dispatcher = next(user for user, _ in credentials if user.role == Role.DISPATCHER)
            self._write(organization, dispatcher, plan, options["seed"])

        self._report(organization, plan, credentials, bool(options.get("password_env")))

    def _validate(self, options: dict[str, Any]) -> None:
        if Organization.objects.filter(slug=options["slug"]).exists():
            raise CommandError(
                f"Organization '{options['slug']}' already exists. Choose another --slug."
            )
        if not 1 <= options["days"] <= 365:
            raise CommandError("--days must be between 1 and 365.")
        if options["shipments"] < 10 or options["riders"] < 1:
            raise CommandError("Use at least 10 shipments and 1 rider.")
        env_name = options.get("password_env")
        if env_name and len(os.environ.get(env_name, "")) < 10:
            raise CommandError(f"Environment variable {env_name} must hold at least 10 characters.")

    def _create_members(
        self, organization: Organization, password_env: str | None
    ) -> list[tuple[User, str]]:
        shared = os.environ[password_env] if password_env else None
        created = []
        for role, local_part, full_name in MEMBERS:
            password = shared or secrets.token_urlsafe(12)
            user = User.objects.create_user(
                email=f"{local_part}@{organization.slug}.example.com",
                password=password,
                full_name=full_name,
                role=role,
                organization=organization,
            )
            created.append((user, password))
        return created

    def _write(self, organization: Organization, dispatcher: User, plan: Plan, seed: int) -> None:
        rng = random.Random(seed + 1)
        riders = Rider.objects.bulk_create(
            Rider(
                organization=organization,
                full_name=r.full_name,
                phone=r.phone,
                vehicle_type=r.vehicle_type,
                home_zone_id=r.home_zone_id,
                max_active_shipments=r.max_active_shipments,
            )
            for r in plan.riders
        )
        with _keep_given_timestamps(Shipment, AssignmentDecision):
            shipments = Shipment.objects.bulk_create(
                (
                    Shipment(
                        organization=organization,
                        tracking_code=s.tracking_code,
                        recipient_name=s.recipient_name,
                        recipient_phone=s.recipient_phone,
                        delivery_address=s.delivery_address,
                        pickup_zone_id=s.pickup_zone_id,
                        dropoff_zone_id=s.dropoff_zone_id,
                        distance_km=s.distance_km,
                        weight_kg=s.weight_kg,
                        promised_by=s.promised_by,
                        status=s.status,
                        rider=riders[s.rider_index] if s.rider_index is not None else None,
                        assigned_at=s.assigned_at,
                        delivered_at=s.delivered_at,
                        created_by=dispatcher,
                        created_at=s.created_at,
                    )
                    for s in plan.shipments
                ),
                batch_size=BATCH_SIZE,
            )
            AssignmentDecision.objects.bulk_create(
                self._decisions(organization, dispatcher, plan, shipments, riders, rng),
                batch_size=BATCH_SIZE,
            )
        DeliveryAttempt.objects.bulk_create(
            (
                DeliveryAttempt(
                    organization=organization,
                    shipment=shipment,
                    rider=riders[s.rider_index],
                    attempted_at=attempt.attempted_at,
                    outcome=attempt.outcome,
                    failure_reason=attempt.failure_reason,
                    recorded_by=dispatcher,
                )
                for s, shipment in zip(plan.shipments, shipments, strict=True)
                if s.rider_index is not None
                for attempt in s.attempts
            ),
            batch_size=BATCH_SIZE,
        )

    @staticmethod
    def _decisions(
        organization: Organization,
        dispatcher: User,
        plan: Plan,
        shipments: list[Shipment],
        riders: list[Rider],
        rng: random.Random,
    ) -> Iterator[AssignmentDecision]:
        reasons = [value for value, _ in OverrideReason.choices]
        for s, shipment in zip(plan.shipments, shipments, strict=True):
            if s.rider_index is None or s.assigned_at is None:
                continue
            chosen = riders[s.rider_index]
            recommended = chosen
            if s.overridden and len(riders) > 1:
                recommended = rng.choice([r for r in riders if r.pk != chosen.pk])
            yield AssignmentDecision(
                organization=organization,
                shipment=shipment,
                chosen_rider=chosen,
                recommended_rider=recommended,
                chosen_rank=rng.randint(2, 5) if s.overridden else 1,
                is_override=s.overridden,
                override_reason=rng.choice(reasons) if s.overridden else "",
                decided_by=dispatcher,
                created_at=s.assigned_at,
            )

    def _report(
        self,
        organization: Organization,
        plan: Plan,
        credentials: list[tuple[User, str]],
        shared_password: bool,
    ) -> None:
        statuses: dict[str, int] = {}
        for shipment in plan.shipments:
            statuses[shipment.status] = statuses.get(shipment.status, 0) + 1
        self.stdout.write(self.style.SUCCESS(f"Created {organization.name}"))
        self.stdout.write(f"  {len(plan.riders)} riders, {len(plan.shipments)} shipments")
        self.stdout.write("  " + ", ".join(f"{k}: {v}" for k, v in sorted(statuses.items())))
        self.stdout.write(self.style.WARNING("All of this data is synthetic."))
        for user, password in credentials:
            shown = "(from environment)" if shared_password else password
            self.stdout.write(f"  {user.role:<10}  {user.email}  password: {shown}")
        if not shared_password:
            self.stdout.write(
                self.style.WARNING("Store these passwords now; they are not shown again.")
            )


@contextmanager
def _keep_given_timestamps(*model_classes: type[models.Model]) -> Iterator[None]:
    """Let bulk_create store historical ``created_at`` values.

    ``auto_now_add`` would otherwise stamp every synthetic row with the current time,
    which would make all history look like it was created today.
    """
    fields = [model._meta.get_field("created_at") for model in model_classes]
    previous = [field.auto_now_add for field in fields]  # type: ignore[union-attr]
    try:
        for field in fields:
            field.auto_now_add = False  # type: ignore[union-attr]
        yield
    finally:
        for field, value in zip(fields, previous, strict=True):
            field.auto_now_add = value  # type: ignore[union-attr]
