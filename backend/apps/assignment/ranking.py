"""Rank riders for a shipment. Pure: no database, framework or clock.

Each eligible rider gets a suitability score from 0 to 100 (higher is better), built
from three weighted components that add up to the score:

=====================  ======  ===================================================
Component              Weight  Full points when
=====================  ======  ===================================================
Projected delay risk     60    the shipment's risk with this rider would be 0
Proximity to pickup      25    the rider's home zone is the pickup zone
Spare capacity           15    the rider would still have every slot free
=====================  ======  ===================================================

Projected delay risk reuses the risk engine as if the shipment were already assigned
to the rider, so it captures the rider's on-time history and load alongside traffic,
distance and the promised window. Proximity uses the rider's home zone because live
rider locations are not tracked. Spare capacity spreads work across the team, so the
best rider is not handed every parcel until they reach their limit.

Riders already at capacity are not ranked. Ties go to the rider with the lower
projected risk, then alphabetically, so the ranking is deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from apps.delivery.geo import ROAD_FACTOR, haversine_km
from apps.risk.engine import RiderSnapshot, RiskAssessment, RiskInputs, assess

WEIGHT_RISK = 60
WEIGHT_PROXIMITY = 25
WEIGHT_CAPACITY = 15

# Beyond this road distance from home zone to pickup, proximity earns no points.
PROXIMITY_MAX_KM = 15.0


@dataclass(frozen=True)
class Candidate:
    rider_id: int
    full_name: str
    home_zone: str
    home_latitude: float
    home_longitude: float
    snapshot: RiderSnapshot


@dataclass(frozen=True)
class ShipmentContext:
    """The shipment as the risk engine sees it (without a rider), plus where it starts."""

    risk_inputs: RiskInputs
    pickup_zone: str
    pickup_latitude: float
    pickup_longitude: float


@dataclass(frozen=True)
class Component:
    key: str
    label: str
    weight: int
    points: float
    explanation: str


@dataclass(frozen=True)
class RankedRider:
    rank: int
    rider_id: int
    full_name: str
    home_zone: str
    score: int
    projected_risk: RiskAssessment
    components: tuple[Component, ...]


@dataclass(frozen=True)
class Ranking:
    riders: tuple[RankedRider, ...]
    unavailable: int
    """Active riders left out because they are at capacity."""

    @property
    def top(self) -> RankedRider | None:
        return self.riders[0] if self.riders else None


def rank_riders(shipment: ShipmentContext, candidates: list[Candidate]) -> Ranking:
    eligible = [c for c in candidates if c.snapshot.active_load < c.snapshot.capacity]
    scored = [_score(shipment, candidate) for candidate in eligible]
    scored.sort(key=lambda r: (-r[0], r[1].score, r[2].full_name.lower(), r[2].rider_id))
    riders = tuple(
        RankedRider(
            rank=position,
            rider_id=candidate.rider_id,
            full_name=candidate.full_name,
            home_zone=candidate.home_zone,
            score=score,
            projected_risk=risk,
            components=components,
        )
        for position, (score, risk, candidate, components) in enumerate(scored, start=1)
    )
    return Ranking(riders=riders, unavailable=len(candidates) - len(eligible))


def _score(
    shipment: ShipmentContext, candidate: Candidate
) -> tuple[int, RiskAssessment, Candidate, tuple[Component, ...]]:
    # Score the shipment as if this rider already carried it.
    loaded = replace(candidate.snapshot, active_load=candidate.snapshot.active_load + 1)
    risk = assess(replace(shipment.risk_inputs, rider=loaded))
    components = (
        _risk_component(risk),
        _proximity_component(shipment, candidate),
        _capacity_component(loaded),
    )
    score = max(0, min(100, round(sum(c.points for c in components))))
    return score, risk, candidate, components


def _risk_component(risk: RiskAssessment) -> Component:
    return Component(
        key="risk",
        label="Projected delay risk",
        weight=WEIGHT_RISK,
        points=round((1 - risk.score / 100) * WEIGHT_RISK, 1),
        explanation=f"Delay risk would be {risk.score} ({risk.level}) with this rider.",
    )


def _proximity_component(shipment: ShipmentContext, candidate: Candidate) -> Component:
    km = home_to_pickup_km(shipment, candidate)
    fraction = 1 - min(km / PROXIMITY_MAX_KM, 1.0)
    if candidate.home_zone == shipment.pickup_zone:
        explanation = f"Based in {candidate.home_zone}, the pickup zone."
    else:
        explanation = (
            f"Based in {candidate.home_zone}, about {km:.1f} km from pickup in "
            f"{shipment.pickup_zone}."
        )
    return Component(
        key="proximity",
        label="Proximity to pickup",
        weight=WEIGHT_PROXIMITY,
        points=round(fraction * WEIGHT_PROXIMITY, 1),
        explanation=explanation,
    )


def _capacity_component(loaded: RiderSnapshot) -> Component:
    spare = loaded.capacity - loaded.active_load
    fraction = max(spare, 0) / loaded.capacity
    return Component(
        key="capacity",
        label="Spare capacity",
        weight=WEIGHT_CAPACITY,
        points=round(fraction * WEIGHT_CAPACITY, 1),
        explanation=f"{spare} of {loaded.capacity} slots free after this shipment.",
    )


def home_to_pickup_km(shipment: ShipmentContext, candidate: Candidate) -> float:
    if candidate.home_zone == shipment.pickup_zone:
        return 0.0
    straight = haversine_km(
        candidate.home_latitude,
        candidate.home_longitude,
        shipment.pickup_latitude,
        shipment.pickup_longitude,
    )
    return straight * ROAD_FACTOR
