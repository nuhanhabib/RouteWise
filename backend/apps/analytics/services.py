"""Delivery performance aggregates for one organization over a date range.

Every figure is computed by the database with grouped aggregates, so the number of
queries is fixed (ten) no matter how many shipments are in the range. Results are
cached per organization; see ``summary``.

Definitions used throughout:

- A delivery is **on time** when it was delivered at or before its promised time,
  and **late** otherwise.
- **Average delay** is the mean lateness of late deliveries only. Averaging over all
  deliveries would mostly measure how many were on time, which the on-time rate
  already shows.
- Days, hours and date ranges are in Dhaka time.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.db.models import (
    Avg,
    Count,
    DurationField,
    Exists,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
)
from django.db.models.functions import ExtractHour, TruncDate

from apps.assignment.models import AssignmentDecision
from apps.core import cache_versions
from apps.delivery.models import (
    AttemptOutcome,
    DeliveryAttempt,
    FailureReason,
    Shipment,
    ShipmentStatus,
    Zone,
)

DHAKA = ZoneInfo("Asia/Dhaka")
CACHE_NAMESPACE = "analytics"
# Even without writes, "today" keeps changing, so cached results also expire on a timer.
CACHE_TIMEOUT_SECONDS = 15 * 60
# Hour cells with fewer deliveries than this are flagged as too small to trust.
MIN_CELL_SAMPLE = 5

LATE = Q(delivered_at__gt=F("promised_by"))
DELAY = ExpressionWrapper(F("delivered_at") - F("promised_by"), output_field=DurationField())


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date  # Inclusive.

    @property
    def start_at(self) -> datetime:
        return datetime.combine(self.start, time.min, tzinfo=DHAKA)

    @property
    def end_before(self) -> datetime:
        return datetime.combine(self.end + timedelta(days=1), time.min, tzinfo=DHAKA)

    def days(self) -> list[date]:
        return [self.start + timedelta(days=n) for n in range((self.end - self.start).days + 1)]


def summary(organization_id: int, period: DateRange) -> dict[str, Any]:
    """The full analytics payload, served from cache when nothing has changed.

    The cache key carries the organization's analytics version, which delivery and
    assignment code bump after every change that affects these numbers.
    """
    version = cache_versions.current(CACHE_NAMESPACE, organization_id)
    key = f"analytics:v1:{organization_id}:{version}:{period.start}:{period.end}"
    cached: dict[str, Any] | None = cache.get(key)
    if cached is not None:
        return cached
    result = compute_summary(organization_id, period)
    cache.set(key, result, CACHE_TIMEOUT_SECONDS)
    return result


def compute_summary(organization_id: int, period: DateRange) -> dict[str, Any]:
    delivered = _delivered(organization_id, period)
    failed = _failed_attempts(organization_id, period)
    return {
        "period": {"start": period.start.isoformat(), "end": period.end.isoformat()},
        "totals": _totals(delivered, failed),
        "daily": _daily(delivered, period),
        "by_zone": _by_zone(delivered, failed),
        "heatmap": _heatmap(delivered),
        "delay_reasons": _delay_reasons(failed),
        "assignments": _assignments(organization_id, period, delivered),
    }


def _delivered(organization_id: int, period: DateRange) -> QuerySet[Shipment]:
    return Shipment.objects.filter(
        organization_id=organization_id,
        status=ShipmentStatus.DELIVERED,
        delivered_at__gte=period.start_at,
        delivered_at__lt=period.end_before,
    )


def _failed_attempts(organization_id: int, period: DateRange) -> QuerySet[DeliveryAttempt]:
    return DeliveryAttempt.objects.filter(
        organization_id=organization_id,
        outcome=AttemptOutcome.FAILED,
        attempted_at__gte=period.start_at,
        attempted_at__lt=period.end_before,
    )


def _totals(delivered: QuerySet[Shipment], failed: QuerySet[DeliveryAttempt]) -> dict[str, Any]:
    row = delivered.aggregate(
        delivered=Count("id"), late=Count("id", filter=LATE), avg_delay=Avg(DELAY, filter=LATE)
    )
    return {
        "delivered": row["delivered"],
        "on_time": row["delivered"] - row["late"],
        "late": row["late"],
        "on_time_rate": _rate(row["delivered"] - row["late"], row["delivered"]),
        "avg_delay_minutes": _minutes(row["avg_delay"]),
        "failed_attempts": failed.count(),
    }


def _daily(delivered: QuerySet[Shipment], period: DateRange) -> list[dict[str, Any]]:
    rows = {
        row["day"]: row
        for row in delivered.annotate(day=TruncDate("delivered_at", tzinfo=DHAKA))
        .values("day")
        .annotate(delivered=Count("id"), late=Count("id", filter=LATE))
    }
    series = []
    for day in period.days():  # Fill empty days so the chart's x-axis is continuous.
        row = rows.get(day, {"delivered": 0, "late": 0})
        series.append(
            {
                "date": day.isoformat(),
                "delivered": row["delivered"],
                "late": row["late"],
                "on_time_rate": _rate(row["delivered"] - row["late"], row["delivered"]),
            }
        )
    return series


def _by_zone(
    delivered: QuerySet[Shipment], failed: QuerySet[DeliveryAttempt]
) -> list[dict[str, Any]]:
    stats: dict[int, dict[str, Any]] = {
        row["dropoff_zone_id"]: dict(row)
        for row in delivered.values("dropoff_zone_id").annotate(
            delivered=Count("id"), late=Count("id", filter=LATE), avg_delay=Avg(DELAY, filter=LATE)
        )
    }
    failures = {
        row["shipment__dropoff_zone_id"]: row["n"]
        for row in failed.values("shipment__dropoff_zone_id").annotate(n=Count("id"))
    }
    zones = []
    for zone in Zone.objects.order_by("name").values("id", "name"):
        row = stats.get(zone["id"], {"delivered": 0, "late": 0, "avg_delay": None})
        zones.append(
            {
                "zone": zone,
                "delivered": row["delivered"],
                "late": row["late"],
                "on_time_rate": _rate(row["delivered"] - row["late"], row["delivered"]),
                "avg_delay_minutes": _minutes(row["avg_delay"]),
                "failed_attempts": failures.get(zone["id"], 0),
            }
        )
    return zones


def _heatmap(delivered: QuerySet[Shipment]) -> list[dict[str, Any]]:
    """Late rate by drop-off zone and the Dhaka hour of the promised time.

    Bucketing by promised hour, not delivery hour, matters: late parcels are delivered
    later by definition, so grouping by delivery hour would pile them into the evening
    columns and exaggerate late-night lateness.
    Empty cells are omitted.
    """
    rows = (
        delivered.annotate(hour=ExtractHour("promised_by", tzinfo=DHAKA))
        .values("dropoff_zone_id", "hour")
        .annotate(delivered=Count("id"), late=Count("id", filter=LATE))
        .order_by("dropoff_zone_id", "hour")
    )
    return [
        {
            "zone_id": row["dropoff_zone_id"],
            "hour": row["hour"],
            "delivered": row["delivered"],
            "late": row["late"],
            "late_rate": _rate(row["late"], row["delivered"]),
            "small_sample": row["delivered"] < MIN_CELL_SAMPLE,
        }
        for row in rows
    ]


def _delay_reasons(failed: QuerySet[DeliveryAttempt]) -> list[dict[str, Any]]:
    labels = dict(FailureReason.choices)
    rows = failed.values("failure_reason").annotate(n=Count("id")).order_by("-n", "failure_reason")
    total = sum(row["n"] for row in rows)
    return [
        {
            "reason": row["failure_reason"],
            "label": labels.get(row["failure_reason"], row["failure_reason"]),
            "count": row["n"],
            "share": _rate(row["n"], total),
        }
        for row in rows
    ]


def _assignments(
    organization_id: int, period: DateRange, delivered: QuerySet[Shipment]
) -> dict[str, Any]:
    """How often dispatchers override the ranking, and how each kind of decision performs."""
    decisions = AssignmentDecision.objects.filter(
        organization_id=organization_id,
        created_at__gte=period.start_at,
        created_at__lt=period.end_before,
    ).aggregate(total=Count("id"), overrides=Count("id", filter=Q(is_override=True)))
    overridden = Exists(
        AssignmentDecision.objects.filter(shipment=OuterRef("pk"), is_override=True)
    )
    outcome = delivered.annotate(overridden=overridden).aggregate(
        override_delivered=Count("id", filter=Q(overridden=True)),
        override_late=Count("id", filter=Q(overridden=True) & LATE),
        accepted_delivered=Count("id", filter=Q(overridden=False)),
        accepted_late=Count("id", filter=Q(overridden=False) & LATE),
    )
    return {
        "decisions": decisions["total"],
        "overrides": decisions["overrides"],
        "override_rate": _rate(decisions["overrides"], decisions["total"]),
        "on_time_rate_when_overridden": _rate(
            outcome["override_delivered"] - outcome["override_late"],
            outcome["override_delivered"],
        ),
        "on_time_rate_when_accepted": _rate(
            outcome["accepted_delivered"] - outcome["accepted_late"],
            outcome["accepted_delivered"],
        ),
    }


def _rate(part: int, whole: int) -> float | None:
    """A share between 0 and 1, or None when there is nothing to measure."""
    return round(part / whole, 4) if whole else None


def _minutes(duration: timedelta | None) -> float | None:
    return round(duration.total_seconds() / 60, 1) if duration is not None else None
