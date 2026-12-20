"""Feed real shipments and rider statistics into the pure risk engine."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from django.db.models import Count, F, Q
from django.utils import timezone

from apps.delivery.models import ACTIVE_STATUSES, Rider, Shipment, ShipmentStatus

from .engine import RiderSnapshot, RiskAssessment, RiskInputs, assess

# Only on-time performance this recent counts toward a rider's history.
HISTORY_WINDOW = timedelta(days=60)

# Delivered and cancelled shipments have no remaining risk to score.
SCORED_STATUSES = frozenset(
    {
        ShipmentStatus.PENDING,
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.FAILED,
    }
)


def rider_snapshots(rider_ids: Iterable[int], now: datetime) -> dict[int, RiderSnapshot]:
    """Current load and recent on-time record for each rider, in a single query.

    A delivery counts as on time when it was delivered at or before its promised time.
    """
    ids = set(rider_ids)
    if not ids:
        return {}
    since = now - HISTORY_WINDOW
    recent_delivered = Q(
        shipments__status=ShipmentStatus.DELIVERED, shipments__delivered_at__gte=since
    )
    rows = (
        Rider.objects.filter(pk__in=ids)
        .annotate(
            load=Count("shipments", filter=Q(shipments__status__in=ACTIVE_STATUSES)),
            delivered=Count("shipments", filter=recent_delivered),
            on_time=Count(
                "shipments",
                filter=recent_delivered
                & Q(shipments__delivered_at__lte=F("shipments__promised_by")),
            ),
        )
        .values("pk", "max_active_shipments", "load", "delivered", "on_time")
    )
    return {
        row["pk"]: RiderSnapshot(
            active_load=row["load"],
            capacity=row["max_active_shipments"],
            on_time_deliveries=row["on_time"],
            total_deliveries=row["delivered"],
        )
        for row in rows
    }


def build_inputs(shipment: Shipment, rider: RiderSnapshot | None, now: datetime) -> RiskInputs:
    """Describe a shipment to the engine.

    The parcel is assumed to be on the road now, so congestion uses the current Dhaka
    hour. Requires ``dropoff_zone`` to be loaded (select_related) to avoid extra queries.
    """
    return RiskInputs(
        distance_km=float(shipment.distance_km),
        dropoff_zone=shipment.dropoff_zone.slug,
        hour_of_day=timezone.localtime(now).hour,
        minutes_until_promised=(shipment.promised_by - now).total_seconds() / 60,
        rider=rider,
    )


def assess_shipments(
    shipments: Sequence[Shipment], now: datetime | None = None
) -> dict[int, RiskAssessment]:
    """Risk for every scoreable shipment in the batch, keyed by shipment ID."""
    now = now or timezone.now()
    scored = [shipment for shipment in shipments if shipment.status in SCORED_STATUSES]
    snapshots = rider_snapshots(
        (shipment.rider_id for shipment in scored if shipment.rider_id is not None), now
    )
    return {
        shipment.pk: assess(
            build_inputs(
                shipment,
                snapshots.get(shipment.rider_id) if shipment.rider_id else None,
                now,
            )
        )
        for shipment in scored
    }


def summary(assessment: RiskAssessment) -> dict[str, Any]:
    return {"score": assessment.score, "level": str(assessment.level)}


def detail(assessment: RiskAssessment) -> dict[str, Any]:
    return {
        **summary(assessment),
        "factors": [asdict(factor) for factor in assessment.factors],
    }
