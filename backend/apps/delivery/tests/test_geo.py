from decimal import Decimal

import pytest

from apps.delivery.geo import MIN_DISTANCE_KM, ROAD_FACTOR, estimate_road_distance_km, haversine_km


def test_haversine_matches_a_known_distance():
    # Gulshan to Dhanmondi is roughly 6.5 km in a straight line.
    assert haversine_km(23.7925, 90.4158, 23.7465, 90.3760) == pytest.approx(6.6, abs=0.5)


def test_haversine_is_symmetric_and_zero_for_the_same_point():
    assert haversine_km(23.8, 90.4, 23.7, 90.3) == pytest.approx(
        haversine_km(23.7, 90.3, 23.8, 90.4)
    )
    assert haversine_km(23.8, 90.4, 23.8, 90.4) == 0


def test_road_estimate_applies_the_road_factor():
    straight = haversine_km(23.8759, 90.3795, 23.7330, 90.4172)  # Uttara to Motijheel
    estimate = estimate_road_distance_km(23.8759, 90.3795, 23.7330, 90.4172)
    assert float(estimate) == pytest.approx(straight * ROAD_FACTOR, abs=0.05)


def test_trips_within_one_zone_get_a_minimum_distance():
    assert estimate_road_distance_km(23.79, 90.41, 23.79, 90.41) == MIN_DISTANCE_KM
    assert isinstance(estimate_road_distance_km(23.79, 90.41, 23.79, 90.41), Decimal)
