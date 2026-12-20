"""Unit tests for the pure rider ranking. None of these touch the database."""

import random
from dataclasses import replace

import pytest

from apps.assignment.ranking import (
    WEIGHT_CAPACITY,
    WEIGHT_PROXIMITY,
    WEIGHT_RISK,
    Candidate,
    ShipmentContext,
    rank_riders,
)
from apps.risk.engine import RiderSnapshot, RiskInputs

GULSHAN = (23.7925, 90.4158)
MIRPUR = (23.8223, 90.3654)
UTTARA = (23.8759, 90.3795)

SHIPMENT = ShipmentContext(
    risk_inputs=RiskInputs(
        distance_km=8.0, dropoff_zone="dhanmondi", hour_of_day=11, minutes_until_promised=180
    ),
    pickup_zone="Gulshan",
    pickup_latitude=GULSHAN[0],
    pickup_longitude=GULSHAN[1],
)


def candidate(
    rider_id, name, zone="Gulshan", coords=GULSHAN, load=2, capacity=15, on_time=45, total=50
):
    return Candidate(
        rider_id=rider_id,
        full_name=name,
        home_zone=zone,
        home_latitude=coords[0],
        home_longitude=coords[1],
        snapshot=RiderSnapshot(
            active_load=load, capacity=capacity, on_time_deliveries=on_time, total_deliveries=total
        ),
    )


def component(ranked, key):
    return next(c for c in ranked.components if c.key == key)


def test_weights_sum_to_one_hundred():
    assert WEIGHT_RISK + WEIGHT_PROXIMITY + WEIGHT_CAPACITY == 100


def test_components_add_up_to_the_score():
    ranking = rank_riders(
        SHIPMENT, [candidate(1, "A"), candidate(2, "B", "Uttara", UTTARA, load=9)]
    )
    for rider in ranking.riders:
        assert abs(sum(c.points for c in rider.components) - rider.score) <= 0.5


def test_reliable_nearby_rider_beats_unreliable_distant_one():
    good = candidate(1, "Nearby Reliable", on_time=98, total=100)
    poor = candidate(2, "Distant Unreliable", "Uttara", UTTARA, on_time=50, total=100)
    ranking = rank_riders(SHIPMENT, [poor, good])
    assert [r.full_name for r in ranking.riders] == ["Nearby Reliable", "Distant Unreliable"]
    assert ranking.top is not None and ranking.top.rank == 1


def test_proximity_breaks_an_otherwise_even_contest():
    near = candidate(1, "Zed Near")
    far = candidate(2, "Amy Far", "Uttara", UTTARA)
    assert rank_riders(SHIPMENT, [far, near]).riders[0].full_name == "Zed Near"


def test_spare_capacity_spreads_the_work():
    busy = candidate(1, "Busy", load=13)
    free = candidate(2, "Free", load=0)
    ranking = rank_riders(SHIPMENT, [busy, free])
    assert ranking.riders[0].full_name == "Free"
    assert (
        component(ranking.riders[1], "capacity").explanation
        == "1 of 15 slots free after this shipment."
    )


def test_riders_at_capacity_are_excluded_and_counted():
    ranking = rank_riders(SHIPMENT, [candidate(1, "Full", load=15), candidate(2, "Open")])
    assert [r.full_name for r in ranking.riders] == ["Open"]
    assert ranking.unavailable == 1


def test_no_eligible_riders():
    ranking = rank_riders(SHIPMENT, [candidate(1, "Full", load=15, capacity=15)])
    assert ranking.riders == ()
    assert ranking.top is None


def test_projected_risk_counts_the_new_shipment_in_the_load():
    ranked = rank_riders(SHIPMENT, [candidate(1, "A", load=4, capacity=10)]).riders[0]
    load = next(f for f in ranked.projected_risk.factors if f.key == "load")
    assert load.explanation == "Carrying 5 of 10 active shipments."


def test_explanations_name_the_zones_and_distance():
    same = rank_riders(SHIPMENT, [candidate(1, "A")]).riders[0]
    other = rank_riders(SHIPMENT, [candidate(2, "B", "Mirpur", MIRPUR)]).riders[0]
    assert component(same, "proximity").explanation == "Based in Gulshan, the pickup zone."
    assert component(same, "proximity").points == WEIGHT_PROXIMITY
    assert component(other, "proximity").explanation.startswith("Based in Mirpur, about ")
    assert "from pickup in Gulshan." in component(other, "proximity").explanation
    assert component(same, "risk").explanation.startswith("Delay risk would be ")


def test_far_away_rider_gets_no_proximity_points():
    far = ShipmentContext(
        risk_inputs=SHIPMENT.risk_inputs,
        pickup_zone="Lalbagh",
        pickup_latitude=23.7189,
        pickup_longitude=90.3882,
    )
    ranked = rank_riders(far, [candidate(1, "A", "Uttara", UTTARA)]).riders[0]
    assert component(ranked, "proximity").points == 0


def test_ties_are_broken_deterministically_by_name_then_id():
    riders = [candidate(3, "bilal"), candidate(1, "Arif"), candidate(2, "Arif")]
    assert [r.rider_id for r in rank_riders(SHIPMENT, riders).riders] == [1, 2, 3]


def test_ranks_are_consecutive_and_scores_never_increase():
    rng = random.Random(4)
    zones = [("Gulshan", GULSHAN), ("Mirpur", MIRPUR), ("Uttara", UTTARA)]
    candidates = []
    for rider_id in range(1, 41):
        zone, coords = rng.choice(zones)
        total = rng.randint(0, 120)
        capacity = rng.randint(1, 20)
        candidates.append(
            candidate(
                rider_id,
                f"Rider {rider_id}",
                zone,
                coords,
                rng.randint(0, capacity),
                capacity,
                rng.randint(0, total),
                total,
            )
        )
    ranking = rank_riders(SHIPMENT, candidates)
    assert [r.rank for r in ranking.riders] == list(range(1, len(ranking.riders) + 1))
    scores = [r.score for r in ranking.riders]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= s <= 100 for s in scores)
    assert len(ranking.riders) + ranking.unavailable == 40


@pytest.mark.parametrize("hour", [3, 9, 18])
def test_time_of_day_shifts_risk_but_not_the_order_of_identical_riders(hour):
    shipment = replace(SHIPMENT, risk_inputs=replace(SHIPMENT.risk_inputs, hour_of_day=hour))
    ids = [r.rider_id for r in rank_riders(shipment, [candidate(2, "B"), candidate(1, "A")]).riders]
    assert ids == [1, 2]
