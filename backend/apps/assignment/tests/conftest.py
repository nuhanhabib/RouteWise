from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import Organization
from apps.delivery.models import Rider, Shipment, ShipmentStatus, Zone


@pytest.fixture
def gulshan(db) -> Zone:
    return Zone.objects.get(slug="gulshan")


@pytest.fixture
def dhanmondi(db) -> Zone:
    return Zone.objects.get(slug="dhanmondi")


@pytest.fixture
def make_rider(db, gulshan) -> Callable[..., Rider]:
    counter = {"n": 0}

    def _make(organization: Organization, **fields) -> Rider:
        counter["n"] += 1
        defaults = {
            "full_name": f"Rider {counter['n']}",
            "phone": f"0171{counter['n']:07d}",
            "home_zone": gulshan,
        }
        return Rider.objects.create(organization=organization, **{**defaults, **fields})

    return _make


@pytest.fixture
def make_shipment(db, gulshan, dhanmondi) -> Callable[..., Shipment]:
    counter = {"n": 0}

    def _make(organization: Organization, **fields) -> Shipment:
        counter["n"] += 1
        defaults = {
            "tracking_code": f"RW-TEST{counter['n']:04d}",
            "recipient_name": "Nusrat Jahan",
            "recipient_phone": "01812345678",
            "delivery_address": "House 12, Road 5, Dhanmondi",
            "pickup_zone": gulshan,
            "dropoff_zone": dhanmondi,
            "distance_km": Decimal("6.5"),
            "promised_by": timezone.now() + timedelta(hours=4),
        }
        if fields.get("rider") is not None and "status" not in fields:
            fields["status"] = ShipmentStatus.ASSIGNED
        return Shipment.objects.create(organization=organization, **{**defaults, **fields})

    return _make
