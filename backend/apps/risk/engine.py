"""Delivery-delay risk scoring.

This module is deliberately pure: plain data in, plain data out, no database, no Django,
no clock. That keeps every rule easy to read, to test exhaustively and to reuse (the
rider-ranking code scores the same shipment once per candidate rider).

How a score is built
--------------------
Five factors each produce an *intensity* between 0 (no risk) and 1 (maximum risk).
Each factor has a fixed weight, and the weights add up to 100. A factor contributes
``intensity * weight`` points, and the score is the sum of the contributions, so the
breakdown always adds up to the score shown to the user.

=====================  ======  =====================================================
Factor                 Weight  Full risk when
=====================  ======  =====================================================
Promised window          25    no time left beyond the expected travel time
Zone congestion          25    the drop-off zone at its worst hour of the day
Distance                 20    20 km or more
Rider history            15    half of the rider's recent deliveries were late
Rider load               15    the rider is at full capacity
=====================  ======  =====================================================

When no rider is assigned yet, the two rider factors use a typical rider (average load,
typical on-time rate) and say so in their explanation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# --- Weights (must sum to 100) -----------------------------------------------------------

WEIGHT_WINDOW = 25
WEIGHT_CONGESTION = 25
WEIGHT_DISTANCE = 20
WEIGHT_HISTORY = 15
WEIGHT_LOAD = 15

# --- Distance --------------------------------------------------------------------------

DISTANCE_SAFE_KM = 2.0  # Short hops carry no distance risk.
DISTANCE_MAX_KM = 20.0  # Beyond this, distance risk is at its maximum.

# --- Congestion ------------------------------------------------------------------------

# Relative traffic intensity in Dhaka by local hour (0-23). Morning and evening peaks
# follow office and school hours; late night is nearly free-flowing.
CONGESTION_BY_HOUR: tuple[float, ...] = (
    0.10, 0.05, 0.05, 0.05, 0.10, 0.20,  # 00-05
    0.35, 0.60, 0.90, 1.00, 0.85, 0.70,  # 06-11
    0.65, 0.65, 0.70, 0.75, 0.85, 0.95,  # 12-17
    1.00, 0.90, 0.70, 0.50, 0.30, 0.20,  # 18-23
)  # fmt: skip

# How congested each zone is relative to the city average. Business districts and the
# old city choke hardest; planned northern areas move more freely.
ZONE_CONGESTION: dict[str, float] = {
    "motijheel": 1.00,
    "tejgaon": 0.95,
    "lalbagh": 0.95,
    "gulshan": 0.90,
    "banani": 0.85,
    "mohammadpur": 0.85,
    "dhanmondi": 0.85,
    "mirpur": 0.80,
    "badda": 0.80,
    "khilgaon": 0.75,
    "bashundhara": 0.65,
    "uttara": 0.60,
}
DEFAULT_ZONE_CONGESTION = 0.80

# --- Travel time model (used by the promised-window factor) ----------------------------

FREE_FLOW_SPEED_KMH = 25.0
# At full congestion, speed drops by this fraction (25 km/h becomes 10 km/h).
CONGESTION_SPEED_PENALTY = 0.60
HANDLING_MINUTES = 15.0  # Parking, finding the door, handing over.
COMFORTABLE_SLACK_MINUTES = 120.0  # Two spare hours or more means no window risk.

# --- Rider factors ---------------------------------------------------------------------

TYPICAL_ON_TIME_RATE = 0.85
# Riders with few deliveries are pulled toward the typical rate, as if they had this
# many extra deliveries at that rate. Stops one bad day from condemning a new rider.
HISTORY_PRIOR_DELIVERIES = 10
WORST_ON_TIME_RATE = 0.50  # At or below this, history risk is at its maximum.
TYPICAL_LOAD_RATIO = 0.50

# --- Levels ----------------------------------------------------------------------------

MEDIUM_THRESHOLD = 35
HIGH_THRESHOLD = 65


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class RiderSnapshot:
    """What the engine needs to know about the rider carrying (or considered for) a parcel."""

    active_load: int
    capacity: int
    on_time_deliveries: int
    total_deliveries: int


@dataclass(frozen=True)
class RiskInputs:
    distance_km: float
    dropoff_zone: str
    """Zone slug, for example "gulshan"."""
    hour_of_day: int
    """Local Dhaka hour (0-23) when the parcel will be on the road."""
    minutes_until_promised: float
    """Negative if the promised time has already passed."""
    rider: RiderSnapshot | None = None


@dataclass(frozen=True)
class FactorContribution:
    key: str
    label: str
    weight: int
    intensity: float
    points: float
    explanation: str


@dataclass(frozen=True)
class RiskAssessment:
    score: int
    level: RiskLevel
    factors: tuple[FactorContribution, ...]


def assess(inputs: RiskInputs) -> RiskAssessment:
    """Score a shipment's risk of missing its promised delivery time."""
    _validate(inputs)
    congestion = congestion_index(inputs.dropoff_zone, inputs.hour_of_day)
    factors = (
        _window_factor(inputs, congestion),
        _congestion_factor(inputs, congestion),
        _distance_factor(inputs.distance_km),
        _history_factor(inputs.rider),
        _load_factor(inputs.rider),
    )
    raw = sum(factor.points for factor in factors)
    score = max(0, min(100, round(raw)))
    return RiskAssessment(score=score, level=level_for(score), factors=factors)


def level_for(score: int) -> RiskLevel:
    if score >= HIGH_THRESHOLD:
        return RiskLevel.HIGH
    if score >= MEDIUM_THRESHOLD:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def congestion_index(zone: str, hour: int) -> float:
    """Expected congestion from 0 (empty roads) to 1 (gridlock) in a zone at an hour."""
    return _clamp(CONGESTION_BY_HOUR[hour] * ZONE_CONGESTION.get(zone, DEFAULT_ZONE_CONGESTION))


def expected_travel_minutes(distance_km: float, congestion: float) -> float:
    speed = FREE_FLOW_SPEED_KMH * (1 - CONGESTION_SPEED_PENALTY * congestion)
    return distance_km / speed * 60 + HANDLING_MINUTES


def adjusted_on_time_rate(on_time: int, total: int) -> float:
    """On-time rate shrunk toward the typical rate when there is little history."""
    prior = HISTORY_PRIOR_DELIVERIES
    return (on_time + TYPICAL_ON_TIME_RATE * prior) / (total + prior)


# --- Factors ---------------------------------------------------------------------------


def _window_factor(inputs: RiskInputs, congestion: float) -> FactorContribution:
    travel = expected_travel_minutes(inputs.distance_km, congestion)
    slack = inputs.minutes_until_promised - travel
    if inputs.minutes_until_promised <= 0:
        intensity = 1.0
        explanation = "The promised time has already passed."
    else:
        intensity = _clamp(1 - slack / COMFORTABLE_SLACK_MINUTES)
        if slack <= 0:
            explanation = (
                f"About {_minutes(travel)} needed but only "
                f"{_minutes(inputs.minutes_until_promised)} left."
            )
        else:
            explanation = f"{_minutes(slack)} to spare after about {_minutes(travel)} of travel."
    return _contribution("window", "Promised window", WEIGHT_WINDOW, intensity, explanation)


def _congestion_factor(inputs: RiskInputs, congestion: float) -> FactorContribution:
    if congestion >= 0.75:
        severity = "heavy"
    elif congestion >= 0.45:
        severity = "moderate"
    else:
        severity = "light"
    zone = inputs.dropoff_zone.replace("-", " ").title()
    explanation = (
        f"{severity.capitalize()} traffic expected in {zone} around {inputs.hour_of_day:02d}:00."
    )
    return _contribution(
        "congestion", "Zone congestion", WEIGHT_CONGESTION, congestion, explanation
    )


def _distance_factor(distance_km: float) -> FactorContribution:
    intensity = _clamp((distance_km - DISTANCE_SAFE_KM) / (DISTANCE_MAX_KM - DISTANCE_SAFE_KM))
    explanation = f"{distance_km:.1f} km route."
    return _contribution("distance", "Distance", WEIGHT_DISTANCE, intensity, explanation)


def _history_factor(rider: RiderSnapshot | None) -> FactorContribution:
    if rider is None:
        rate = TYPICAL_ON_TIME_RATE
        explanation = f"No rider assigned; assumes a typical {rate:.0%} on-time rate."
    else:
        rate = adjusted_on_time_rate(rider.on_time_deliveries, rider.total_deliveries)
        if rider.total_deliveries == 0:
            explanation = "No recent deliveries; assumes a typical on-time rate."
        else:
            explanation = (
                f"{rider.on_time_deliveries} of {rider.total_deliveries} recent deliveries on time."
            )
    intensity = _clamp((1 - rate) / (1 - WORST_ON_TIME_RATE))
    return _contribution("history", "Rider history", WEIGHT_HISTORY, intensity, explanation)


def _load_factor(rider: RiderSnapshot | None) -> FactorContribution:
    if rider is None:
        intensity = TYPICAL_LOAD_RATIO
        explanation = "No rider assigned; assumes a half-full schedule."
    else:
        intensity = _clamp(rider.active_load / rider.capacity)
        explanation = f"Carrying {rider.active_load} of {rider.capacity} active shipments."
    return _contribution("load", "Rider load", WEIGHT_LOAD, intensity, explanation)


# --- Helpers ---------------------------------------------------------------------------


def _contribution(
    key: str, label: str, weight: int, intensity: float, explanation: str
) -> FactorContribution:
    intensity = round(_clamp(intensity), 3)
    return FactorContribution(
        key=key,
        label=label,
        weight=weight,
        intensity=intensity,
        points=round(intensity * weight, 1),
        explanation=explanation,
    )


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _minutes(value: float) -> str:
    minutes = max(0, round(value))
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def _validate(inputs: RiskInputs) -> None:
    if not 0 <= inputs.hour_of_day <= 23:
        raise ValueError("hour_of_day must be between 0 and 23.")
    if inputs.distance_km < 0:
        raise ValueError("distance_km cannot be negative.")
    if inputs.rider is not None:
        if inputs.rider.capacity <= 0:
            raise ValueError("Rider capacity must be positive.")
        if not 0 <= inputs.rider.on_time_deliveries <= inputs.rider.total_deliveries:
            raise ValueError("On-time deliveries must be between 0 and total deliveries.")
        if inputs.rider.active_load < 0:
            raise ValueError("Active load cannot be negative.")
