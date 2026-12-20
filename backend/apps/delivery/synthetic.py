"""Synthetic delivery history for demos and development. NOT REAL DATA.

Every name, phone number, address and delivery outcome produced here is invented.
The generator is seeded, so the same arguments always produce the same data.

The simulation aims to be plausible rather than precise:

- Order volume follows a business day: quiet before 9:00, busiest late morning and
  early evening. Fridays (the main weekly holiday in Bangladesh) see fewer orders and
  lighter traffic.
- Drop-offs lean toward dense residential and commercial areas; pickups come from a
  few merchant hubs.
- Each rider has a hidden reliability. Lateness becomes more likely with congestion at
  the delivery hour (the same profile the risk engine uses), longer routes, a less
  reliable rider and tighter promised windows.
- Late parcels are sometimes preceded by a failed attempt whose reason fits the
  situation (traffic at peak hours, "recipient unavailable" during office hours).
- Today's date holds a batch of open shipments so the dispatch screens have work in
  them.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from apps.risk.engine import congestion_index

from .geo import estimate_road_distance_km

DHAKA = ZoneInfo("Asia/Dhaka")

FIRST_NAMES = [
    "Abdul", "Afsana", "Anika", "Arif", "Ayesha", "Faisal", "Farhana", "Habib", "Imran",
    "Jamal", "Kamal", "Karim", "Laila", "Mahmud", "Mitu", "Nadia", "Nasrin", "Nusrat",
    "Rafiq", "Rahim", "Rashed", "Rubel", "Sabrina", "Sadia", "Shafiq", "Shamim", "Sumaiya",
    "Tanvir", "Tasnim", "Zahid",
]  # fmt: skip
LAST_NAMES = [
    "Ahmed", "Akter", "Alam", "Begum", "Chowdhury", "Haque", "Hasan", "Hossain", "Islam",
    "Kabir", "Khan", "Mahmud", "Miah", "Rahman", "Sarkar", "Siddique", "Talukder", "Uddin",
]  # fmt: skip

# Relative share of drop-offs per zone slug.
DROPOFF_WEIGHTS = {
    "gulshan": 12, "banani": 9, "dhanmondi": 12, "mirpur": 14, "uttara": 11,
    "mohammadpur": 9, "badda": 8, "bashundhara": 7, "motijheel": 5, "tejgaon": 5,
    "khilgaon": 5, "lalbagh": 3,
}  # fmt: skip
PICKUP_WEIGHTS = {"tejgaon": 30, "motijheel": 20, "gulshan": 20, "mirpur": 15, "dhanmondi": 15}

# Relative order volume by Dhaka hour of the promised delivery time.
HOURLY_VOLUME = [
    0, 0, 0, 0, 0, 0, 0, 1, 3, 6, 9, 10,  # 00-11
    9, 8, 8, 8, 9, 10, 9, 7, 5, 3, 1, 0,  # 12-23
]  # fmt: skip
FRIDAY_VOLUME = 0.55
FRIDAY_TRAFFIC = 0.6

VEHICLES = ["motorbike"] * 7 + ["bicycle"] * 2 + ["van"]


@dataclass(frozen=True)
class ZoneInfoLite:
    id: int
    slug: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class RiderPlan:
    full_name: str
    phone: str
    vehicle_type: str
    home_zone_id: int
    max_active_shipments: int
    reliability: float
    """Hidden 0-1 trait; higher means fewer late deliveries."""


@dataclass
class AttemptPlan:
    attempted_at: datetime
    outcome: str
    failure_reason: str = ""


@dataclass
class ShipmentPlan:
    tracking_code: str
    recipient_name: str
    recipient_phone: str
    delivery_address: str
    pickup_zone_id: int
    dropoff_zone_id: int
    distance_km: Decimal
    weight_kg: Decimal
    created_at: datetime
    promised_by: datetime
    status: str
    rider_index: int | None
    assigned_at: datetime | None
    delivered_at: datetime | None
    attempts: list[AttemptPlan] = field(default_factory=list)
    overridden: bool = False


@dataclass
class Plan:
    riders: list[RiderPlan]
    shipments: list[ShipmentPlan]


def build_plan(
    *,
    zones: list[ZoneInfoLite],
    shipments: int,
    days: int,
    riders: int,
    today: date,
    now: datetime,
    seed: int,
) -> Plan:
    rng = random.Random(seed)
    rider_plans = [_rider(rng, index, zones) for index in range(riders)]
    by_slug = {zone.slug: zone for zone in zones}
    open_count = min(60, max(shipments // 80, 1))
    history = [
        _historical(rng, index, by_slug, rider_plans, today, days)
        for index in range(shipments - open_count)
    ]
    current = [
        _open(rng, len(history) + index, by_slug, rider_plans, now) for index in range(open_count)
    ]
    return Plan(riders=rider_plans, shipments=history + current)


def _rider(rng: random.Random, index: int, zones: list[ZoneInfoLite]) -> RiderPlan:
    return RiderPlan(
        full_name=_person(rng),
        # 019 numbers with a running suffix: unique within the demo and not real.
        phone=f"0199{index:07d}",
        vehicle_type=rng.choice(VEHICLES),
        home_zone_id=rng.choice(zones).id,
        max_active_shipments=rng.choice([10, 12, 15, 15, 18, 20]),
        reliability=min(0.98, max(0.35, rng.gauss(0.75, 0.15))),
    )


def _historical(
    rng: random.Random,
    index: int,
    zones: dict[str, ZoneInfoLite],
    riders: list[RiderPlan],
    today: date,
    days: int,
) -> ShipmentPlan:
    day = _pick_day(rng, today, days)
    hour: int = _weighted(rng, list(range(24)), HOURLY_VOLUME)
    promised = datetime.combine(day, time(hour, rng.randrange(0, 60, 5)), tzinfo=DHAKA)
    plan = _base(rng, index, zones, promised)
    rider_index = rng.randrange(len(riders))
    rider = riders[rider_index]
    plan.rider_index = rider_index
    plan.assigned_at = plan.created_at + timedelta(minutes=rng.randint(5, 40))
    plan.overridden = rng.random() < 0.12

    roll = rng.random()
    if roll < 0.02:
        plan.status = "cancelled"
        plan.rider_index = None
        plan.assigned_at = None
        plan.overridden = False
        return plan

    dropoff = _zone_by_id(zones, plan.dropoff_zone_id)
    traffic = congestion_index(dropoff.slug, hour) * (FRIDAY_TRAFFIC if day.weekday() == 4 else 1)
    window_hours = (promised - plan.created_at).total_seconds() / 3600
    late_chance = _late_chance(traffic, float(plan.distance_km), rider.reliability, window_hours)

    if roll < 0.06:  # Never delivered: one or two failed attempts.
        plan.status = "failed"
        for n in range(rng.choice([1, 1, 2])):
            when = promised - timedelta(minutes=rng.randint(10, 60)) + timedelta(hours=3 * n)
            plan.attempts.append(AttemptPlan(when, "failed", _failure_reason(rng, hour, traffic)))
        return plan

    late = rng.random() < late_chance
    if late:
        delay = min(240, max(3, rng.lognormvariate(math.log(35), 0.7)))
        delivered = promised + timedelta(minutes=delay)
        if rng.random() < 0.35:
            failed_at = promised - timedelta(minutes=rng.randint(5, 45))
            plan.attempts.append(
                AttemptPlan(failed_at, "failed", _failure_reason(rng, hour, traffic))
            )
    else:
        # Somewhere between the earliest realistic arrival (20 minutes after
        # assignment) and the promise itself.
        earliest = (plan.assigned_at or plan.created_at) + timedelta(minutes=20)
        spare = int((promised - earliest).total_seconds() // 60)
        delivered = promised - timedelta(minutes=rng.randint(1, max(1, min(110, spare))))
    plan.status = "delivered"
    plan.delivered_at = delivered
    plan.attempts.append(AttemptPlan(delivered, "delivered"))
    return plan


def _open(
    rng: random.Random,
    index: int,
    zones: dict[str, ZoneInfoLite],
    riders: list[RiderPlan],
    now: datetime,
) -> ShipmentPlan:
    # Work in Dhaka time: the working-day rules below compare local hours.
    local_now = now.astimezone(DHAKA)
    promised = (local_now + timedelta(minutes=rng.randint(60, 8 * 60))).replace(
        second=0, microsecond=0
    )
    plan = _base(rng, index, zones, promised)
    plan.created_at = min(plan.created_at, local_now - timedelta(minutes=rng.randint(5, 90)))
    status = rng.choice(["pending"] * 4 + ["assigned"] * 4 + ["out_for_delivery"] * 2)
    plan.status = status
    if status != "pending":
        plan.rider_index = rng.randrange(len(riders))
        plan.assigned_at = plan.created_at + timedelta(minutes=rng.randint(1, 4))
        plan.overridden = rng.random() < 0.12
    return plan


def _base(
    rng: random.Random, index: int, zones: dict[str, ZoneInfoLite], promised: datetime
) -> ShipmentPlan:
    pickup = zones[_weighted(rng, list(PICKUP_WEIGHTS), list(PICKUP_WEIGHTS.values()))]
    dropoff = zones[_weighted(rng, list(DROPOFF_WEIGHTS), list(DROPOFF_WEIGHTS.values()))]
    distance = estimate_road_distance_km(
        pickup.latitude, pickup.longitude, dropoff.latitude, dropoff.longitude
    )
    # Real addresses are never generated: house and road numbers are random.
    address = (
        f"House {rng.randint(1, 120)}, Road {rng.randint(1, 40)}, "
        f"{dropoff.slug.replace('-', ' ').title()}"
    )
    # Orders arrive during the working day. One that would fall before 07:00 was placed
    # the previous evening instead, as merchants batch next-morning deliveries.
    created = promised - timedelta(minutes=rng.randint(90, 8 * 60))
    if created.hour < 7:
        evening = (promised - timedelta(days=1)).replace(hour=19, minute=0)
        created = evening + timedelta(minutes=rng.randint(0, 180))
    return ShipmentPlan(
        tracking_code=f"RW-S{index:07d}",
        recipient_name=_person(rng),
        recipient_phone=f"0188{rng.randint(0, 9_999_999):07d}",
        delivery_address=address,
        pickup_zone_id=pickup.id,
        dropoff_zone_id=dropoff.id,
        distance_km=distance,
        weight_kg=Decimal(str(round(min(25.0, rng.lognormvariate(0.2, 0.7)), 2))).max(
            Decimal("0.10")
        ),
        created_at=created,
        promised_by=promised,
        status="pending",
        rider_index=None,
        assigned_at=None,
        delivered_at=None,
    )


def _late_chance(
    traffic: float, distance_km: float, reliability: float, window_hours: float
) -> float:
    # Traffic is squared: moderate congestion costs little, gridlock costs a lot.
    chance = (
        0.50 * traffic**2
        + 0.006 * max(0.0, distance_km - 5)
        + 0.15 * (1 - reliability)
        + (0.05 if window_hours < 2.5 else 0.0)
    )
    return min(0.85, max(0.02, chance))


def _failure_reason(rng: random.Random, hour: int, traffic: float) -> str:
    weights = {
        "traffic": 1 + 6 * traffic,
        "recipient_unavailable": 4 if 9 <= hour <= 17 else 2,
        "wrong_address": 2,
        "vehicle_issue": 0.7,
        "weather": 0.6,
        "refused": 0.5,
        "other": 0.4,
    }
    return _weighted(rng, list(weights), list(weights.values()))


def _pick_day(rng: random.Random, today: date, days: int) -> date:
    while True:
        day = today - timedelta(days=rng.randint(1, days))
        if day.weekday() != 4 or rng.random() < FRIDAY_VOLUME:
            return day


def _person(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def _weighted[T](rng: random.Random, options: Sequence[T], weights: Sequence[float]) -> T:
    return rng.choices(options, weights=weights, k=1)[0]


def _zone_by_id(zones: dict[str, ZoneInfoLite], zone_id: int) -> ZoneInfoLite:
    return next(zone for zone in zones.values() if zone.id == zone_id)
