"""Recommend riders for a shipment and record each assignment decision."""

from datetime import datetime

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit.models import AuditAction
from apps.audit.services import record_event
from apps.core import cache_versions
from apps.delivery import services as delivery
from apps.delivery.models import Rider, Shipment, ShipmentStatus
from apps.risk.services import build_inputs, rider_snapshots

from .models import AssignmentDecision
from .ranking import Candidate, Ranking, ShipmentContext, rank_riders

ASSIGNABLE_STATUSES = frozenset(
    {ShipmentStatus.PENDING, ShipmentStatus.ASSIGNED, ShipmentStatus.FAILED}
)
SNAPSHOT_SIZE = 5


def recommend(shipment: Shipment, now: datetime | None = None) -> Ranking:
    """Rank this organization's active riders for the shipment.

    Runs two queries: the active riders with their home zones, and their statistics.
    Expects ``pickup_zone`` and ``dropoff_zone`` to be loaded on the shipment.
    """
    if shipment.status not in ASSIGNABLE_STATUSES:
        label = ShipmentStatus(shipment.status).label.lower()
        raise delivery.InvalidTransition(
            {"status": [f"Cannot recommend riders for a shipment that is {label}."]}
        )
    now = now or timezone.now()
    riders = Rider.objects.filter(
        organization_id=shipment.organization_id, is_active=True
    ).select_related("home_zone")
    if shipment.status == ShipmentStatus.ASSIGNED and shipment.rider_id is not None:
        # Already carrying it; recommending them again would be meaningless.
        riders = riders.exclude(pk=shipment.rider_id)
    riders_list = list(riders)
    snapshots = rider_snapshots([rider.pk for rider in riders_list], now)
    candidates = [
        Candidate(
            rider_id=rider.pk,
            full_name=rider.full_name,
            home_zone=rider.home_zone.name,
            home_latitude=float(rider.home_zone.latitude),
            home_longitude=float(rider.home_zone.longitude),
            snapshot=snapshots[rider.pk],
        )
        for rider in riders_list
    ]
    context = ShipmentContext(
        risk_inputs=build_inputs(shipment, None, now),
        pickup_zone=shipment.pickup_zone.name,
        pickup_latitude=float(shipment.pickup_zone.latitude),
        pickup_longitude=float(shipment.pickup_zone.longitude),
    )
    return rank_riders(context, candidates)


def assign(
    *,
    shipment: Shipment,
    rider: Rider,
    actor: User,
    request: HttpRequest | None,
    override_reason: str = "",
    override_note: str = "",
) -> Shipment:
    """Assign a rider, treating any choice other than the top recommendation as an override.

    The recommendation is recomputed here, at the moment of the decision, rather than
    trusted from the client. An override must give a reason; both outcomes are recorded.
    """
    with transaction.atomic():
        shipment = (
            Shipment.objects.select_for_update(of=("self",))
            .select_related("pickup_zone", "dropoff_zone", "organization")
            .get(pk=shipment.pk)
        )
        if shipment.status == ShipmentStatus.ASSIGNED and shipment.rider_id == rider.pk:
            return shipment  # Re-submitting the current assignment changes nothing.

        ranking = recommend(shipment)
        top = ranking.top
        chosen = next((r for r in ranking.riders if r.rider_id == rider.pk), None)
        is_override = top is not None and top.rider_id != rider.pk
        if is_override and not override_reason:
            raise ValidationError(
                {"override_reason": ["Give a reason for not choosing the recommended rider."]}
            )

        shipment = delivery.assign_rider(
            shipment=shipment, rider=rider, actor=actor, request=request
        )
        cache_versions.bump("analytics", shipment.organization_id)
        AssignmentDecision.objects.create(
            organization_id=shipment.organization_id,
            shipment=shipment,
            chosen_rider=rider,
            recommended_rider_id=top.rider_id if top else None,
            chosen_rank=chosen.rank if chosen else None,
            chosen_score=chosen.score if chosen else None,
            recommended_score=top.score if top else None,
            is_override=is_override,
            override_reason=override_reason if is_override else "",
            override_note=override_note if is_override else "",
            ranking_snapshot=[
                {"rider_id": r.rider_id, "rank": r.rank, "score": r.score}
                for r in ranking.riders[:SNAPSHOT_SIZE]
            ],
            decided_by=actor,
        )
        if is_override and top is not None:
            record_event(
                organization=shipment.organization,
                actor=actor,
                action=AuditAction.ASSIGNMENT_OVERRIDDEN,
                target=shipment,
                changes={
                    "recommended": {"rider": top.full_name, "score": top.score},
                    "chosen": {
                        "rider": rider.full_name,
                        "rank": chosen.rank if chosen else None,
                        "score": chosen.score if chosen else None,
                    },
                    "reason": override_reason,
                    "note": override_note,
                },
                request=request,
            )
    return shipment
