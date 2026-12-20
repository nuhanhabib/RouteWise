"""Stream shipments as CSV without loading the whole result into memory."""

import csv
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.delivery.models import AttemptOutcome, Shipment

from .services import DateRange

HEADER = [
    "tracking_code",
    "status",
    "pickup_zone",
    "dropoff_zone",
    "distance_km",
    "rider",
    "created_at",
    "promised_by",
    "delivered_at",
    "minutes_late",
    "attempts",
    "failed_attempts",
]

# Spreadsheet apps treat cells starting with these characters as formulas. A recipient
# name such as "=HYPERLINK(...)" must not run when someone opens the export.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def shipments_for_export(organization_id: int, period: DateRange) -> QuerySet[Shipment]:
    """Shipments promised within the period, with everything a row needs in one query."""
    return (
        Shipment.objects.filter(
            organization_id=organization_id,
            promised_by__gte=period.start_at,
            promised_by__lt=period.end_before,
        )
        .select_related("pickup_zone", "dropoff_zone", "rider")
        .annotate(
            attempt_count=Count("attempts"),
            failed_count=Count("attempts", filter=Q(attempts__outcome=AttemptOutcome.FAILED)),
        )
        .order_by("promised_by", "id")
    )


def csv_rows(shipments: QuerySet[Shipment]) -> Iterator[str]:
    buffer = _LineBuffer()
    writer = csv.writer(buffer)
    writer.writerow(HEADER)
    yield buffer.take()
    for shipment in shipments.iterator(chunk_size=500):
        writer.writerow([safe_cell(value) for value in _row(shipment)])
        yield buffer.take()


def safe_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def _row(shipment: Any) -> list[Any]:
    minutes_late = None
    if shipment.delivered_at is not None and shipment.delivered_at > shipment.promised_by:
        minutes_late = round((shipment.delivered_at - shipment.promised_by).total_seconds() / 60)
    return [
        shipment.tracking_code,
        shipment.status,
        shipment.pickup_zone.name,
        shipment.dropoff_zone.name,
        shipment.distance_km,
        shipment.rider.full_name if shipment.rider else "",
        _local(shipment.created_at),
        _local(shipment.promised_by),
        _local(shipment.delivered_at),
        "" if minutes_late is None else minutes_late,
        shipment.attempt_count,
        shipment.failed_count,
    ]


def _local(moment: datetime | None) -> str:
    return timezone.localtime(moment).isoformat(timespec="minutes") if moment else ""


class _LineBuffer:
    """A write target for csv.writer that hands back what was written since last time."""

    def __init__(self) -> None:
        self._parts: list[str] = []

    def write(self, value: str) -> None:
        self._parts.append(value)

    def take(self) -> str:
        text = "".join(self._parts)
        self._parts.clear()
        return text
