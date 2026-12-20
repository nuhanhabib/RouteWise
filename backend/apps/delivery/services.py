"""Business rules for riders and the shipment lifecycle.

A shipment's status may only change along these paths:

- pending -> assigned (a rider is assigned)
- assigned -> assigned (reassigned to another rider)
- assigned -> out_for_delivery (the rider sets off)
- out_for_delivery -> delivered or failed (an attempt is recorded)
- failed -> assigned (reassigned for another try)
- pending, assigned or failed -> cancelled

Every change runs in a transaction with the shipment row locked and writes an audit
entry, so the audit log and the data can never disagree.
"""

import secrets
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Organization, User
from apps.audit.models import AuditAction
from apps.audit.services import record_event
from apps.core import cache_versions

from .geo import estimate_road_distance_km
from .models import (
    ACTIVE_STATUSES,
    AttemptOutcome,
    DeliveryAttempt,
    Rider,
    Shipment,
    ShipmentStatus,
    Zone,
)

TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # No 0/O or 1/I to misread.
TRACKING_LENGTH = 8


class InvalidTransition(ValidationError):
    pass


def riders_with_load(organization_id: int) -> QuerySet[Rider]:
    """Riders annotated with how many active shipments each is carrying."""
    # Aggregated queries drop Meta.ordering, so order explicitly for stable pagination.
    return (
        Rider.objects.filter(organization_id=organization_id)
        .annotate(active_load=Count("shipments", filter=Q(shipments__status__in=ACTIVE_STATUSES)))
        .order_by("full_name", "id")
    )


def estimate_distance(pickup: Zone, dropoff: Zone) -> Decimal:
    return estimate_road_distance_km(
        float(pickup.latitude),
        float(pickup.longitude),
        float(dropoff.latitude),
        float(dropoff.longitude),
    )


def new_tracking_code() -> str:
    suffix = "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(TRACKING_LENGTH))
    return f"RW-{suffix}"


# --- Riders -------------------------------------------------------------------------


def create_rider(
    *, organization: Organization, actor: User, request: HttpRequest | None, **fields: Any
) -> Rider:
    with transaction.atomic():
        rider = Rider.objects.create(organization=organization, **fields)
        record_event(
            organization=organization,
            actor=actor,
            action=AuditAction.RIDER_CREATED,
            target=rider,
            request=request,
        )
    return rider


def update_rider(
    *, rider: Rider, actor: User, request: HttpRequest | None, **changes: Any
) -> Rider:
    with transaction.atomic():
        rider = Rider.objects.select_for_update().get(pk=rider.pk)
        diff = {}
        for field, value in changes.items():
            current = getattr(rider, field)
            if current != value:
                diff[field] = {"from": _plain(current), "to": _plain(value)}
                setattr(rider, field, value)
        if diff:
            rider.save()
            record_event(
                organization=rider.organization,
                actor=actor,
                action=AuditAction.RIDER_UPDATED,
                target=rider,
                changes=diff,
                request=request,
            )
    return rider


# --- Shipments ----------------------------------------------------------------------


def create_shipment(
    *,
    organization: Organization,
    actor: User,
    request: HttpRequest | None,
    pickup_zone: Zone,
    dropoff_zone: Zone,
    distance_km: Decimal | None = None,
    **fields: Any,
) -> Shipment:
    distance = distance_km or estimate_distance(pickup_zone, dropoff_zone)
    # Tracking codes have 32^8 combinations, so a collision is vanishingly rare; the
    # unique constraint is the real guarantee and a retry handles the rare clash.
    for _ in range(5):
        try:
            with transaction.atomic():
                shipment = Shipment.objects.create(
                    organization=organization,
                    tracking_code=new_tracking_code(),
                    pickup_zone=pickup_zone,
                    dropoff_zone=dropoff_zone,
                    distance_km=distance,
                    created_by=actor,
                    **fields,
                )
                record_event(
                    organization=organization,
                    actor=actor,
                    action=AuditAction.SHIPMENT_CREATED,
                    target=shipment,
                    request=request,
                )
                return shipment
        except IntegrityError as exc:
            if "tracking_code_unique_per_org" not in str(exc):
                raise
    raise RuntimeError("Could not generate a unique tracking code.")


def assign_rider(
    *, shipment: Shipment, rider: Rider, actor: User, request: HttpRequest | None
) -> Shipment:
    with transaction.atomic():
        shipment = _lock(shipment)
        _require_status(
            shipment,
            {ShipmentStatus.PENDING, ShipmentStatus.ASSIGNED, ShipmentStatus.FAILED},
            "assign a rider to",
        )
        if rider.organization_id != shipment.organization_id:
            # Views validate this already; re-checking keeps the rule true for any caller.
            raise ValidationError({"rider": ["Rider not found."]})
        if not rider.is_active:
            raise ValidationError({"rider": ["This rider is inactive."]})
        if shipment.rider_id == rider.pk and shipment.status == ShipmentStatus.ASSIGNED:
            return shipment

        # Lock the rider so two dispatchers cannot overload them at the same moment.
        rider = Rider.objects.select_for_update().get(pk=rider.pk)
        load = Shipment.objects.filter(rider=rider, status__in=ACTIVE_STATUSES).count()
        if load >= rider.max_active_shipments:
            raise ValidationError(
                {"rider": [f"{rider.full_name} is at capacity ({load} active shipments)."]}
            )

        previous_rider = shipment.rider
        previous_status = shipment.status
        shipment.rider = rider
        shipment.status = ShipmentStatus.ASSIGNED
        shipment.assigned_at = timezone.now()
        shipment.save(update_fields=["rider", "status", "assigned_at", "updated_at"])
        record_event(
            organization=shipment.organization,
            actor=actor,
            action=AuditAction.SHIPMENT_ASSIGNED,
            target=shipment,
            changes={
                "rider": {
                    "from": previous_rider.full_name if previous_rider else None,
                    "to": rider.full_name,
                },
                "status": {"from": previous_status, "to": ShipmentStatus.ASSIGNED},
            },
            request=request,
        )
    return shipment


def start_delivery(*, shipment: Shipment, actor: User, request: HttpRequest | None) -> Shipment:
    with transaction.atomic():
        shipment = _lock(shipment)
        _require_status(shipment, {ShipmentStatus.ASSIGNED}, "start delivery for")
        _change_status(shipment, ShipmentStatus.OUT_FOR_DELIVERY, actor, request)
    return shipment


def cancel_shipment(*, shipment: Shipment, actor: User, request: HttpRequest | None) -> Shipment:
    with transaction.atomic():
        shipment = _lock(shipment)
        _require_status(
            shipment,
            {ShipmentStatus.PENDING, ShipmentStatus.ASSIGNED, ShipmentStatus.FAILED},
            "cancel",
        )
        _change_status(shipment, ShipmentStatus.CANCELLED, actor, request)
    return shipment


def record_attempt(
    *,
    shipment: Shipment,
    outcome: AttemptOutcome,
    actor: User,
    request: HttpRequest | None,
    failure_reason: str = "",
    notes: str = "",
    attempted_at: datetime | None = None,
) -> DeliveryAttempt:
    with transaction.atomic():
        shipment = _lock(shipment)
        _require_status(shipment, {ShipmentStatus.OUT_FOR_DELIVERY}, "record an attempt for")
        if outcome == AttemptOutcome.FAILED and not failure_reason:
            raise ValidationError({"failure_reason": ["Give a reason for the failed attempt."]})
        if outcome == AttemptOutcome.DELIVERED:
            failure_reason = ""
        when = attempted_at or timezone.now()
        if when > timezone.now():
            raise ValidationError({"attempted_at": ["An attempt cannot be in the future."]})

        if shipment.rider is None:  # Prevented by a database constraint; fail closed anyway.
            raise InvalidTransition({"status": ["Shipment has no rider."]})
        cache_versions.bump("analytics", shipment.organization_id)
        attempt = DeliveryAttempt.objects.create(
            organization_id=shipment.organization_id,
            shipment=shipment,
            rider=shipment.rider,
            attempted_at=when,
            outcome=outcome,
            failure_reason=failure_reason,
            notes=notes,
            recorded_by=actor,
        )
        record_event(
            organization=shipment.organization,
            actor=actor,
            action=AuditAction.SHIPMENT_ATTEMPT_RECORDED,
            target=shipment,
            changes={"outcome": outcome, "failure_reason": failure_reason},
            request=request,
        )
        if outcome == AttemptOutcome.DELIVERED:
            shipment.delivered_at = when
            _change_status(shipment, ShipmentStatus.DELIVERED, actor, request)
        else:
            _change_status(shipment, ShipmentStatus.FAILED, actor, request)
    return attempt


def _lock(shipment: Shipment) -> Shipment:
    return (
        Shipment.objects.select_for_update(of=("self",))
        .select_related("organization", "rider")
        .get(pk=shipment.pk)
    )


def _require_status(shipment: Shipment, allowed: set[ShipmentStatus], verb: str) -> None:
    if shipment.status not in allowed:
        label = ShipmentStatus(shipment.status).label.lower()
        raise InvalidTransition({"status": [f"Cannot {verb} a shipment that is {label}."]})


def _change_status(
    shipment: Shipment, status: ShipmentStatus, actor: User, request: HttpRequest | None
) -> None:
    previous = shipment.status
    # Delivered, failed and cancelled shipments all feed the analytics aggregates.
    cache_versions.bump("analytics", shipment.organization_id)
    shipment.status = status
    shipment.save(update_fields=["status", "delivered_at", "updated_at"])
    record_event(
        organization=shipment.organization,
        actor=actor,
        action=AuditAction.SHIPMENT_STATUS_CHANGED,
        target=shipment,
        changes={"status": {"from": previous, "to": status}},
        request=request,
    )


def _plain(value: Any) -> Any:
    """Make a model field value JSON-friendly for the audit log."""
    if isinstance(value, Zone):
        return value.name
    if isinstance(value, Decimal):
        return str(value)
    return value
