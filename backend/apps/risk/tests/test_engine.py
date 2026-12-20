"""Unit tests for the pure risk engine. None of these touch the database."""

import ast
import random
from dataclasses import replace
from pathlib import Path

import pytest

from apps.risk import engine
from apps.risk.engine import RiderSnapshot, RiskInputs, RiskLevel, assess

CALM = RiskInputs(
    distance_km=1.0,
    dropoff_zone="uttara",
    hour_of_day=3,
    minutes_until_promised=600,
    rider=RiderSnapshot(active_load=0, capacity=15, on_time_deliveries=100, total_deliveries=100),
)
WORST = RiskInputs(
    distance_km=40.0,
    dropoff_zone="motijheel",
    hour_of_day=9,
    minutes_until_promised=-30,
    rider=RiderSnapshot(active_load=20, capacity=15, on_time_deliveries=0, total_deliveries=200),
)


def factor(assessment, key):
    return next(f for f in assessment.factors if f.key == key)


class TestStructure:
    def test_weights_sum_to_one_hundred(self):
        assert sum(f.weight for f in assess(CALM).factors) == 100

    def test_breakdown_adds_up_to_the_score(self):
        for inputs in (CALM, WORST, replace(CALM, rider=None)):
            result = assess(inputs)
            assert abs(sum(f.points for f in result.factors) - result.score) <= 0.5

    def test_every_factor_explains_itself(self):
        for f in assess(WORST).factors:
            assert f.label and f.explanation.endswith(".")

    def test_engine_has_no_django_or_database_dependencies(self):
        source = Path(engine.__file__).read_text()
        imported = {
            node.module if isinstance(node, ast.ImportFrom) else alias.name
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Import | ast.ImportFrom)
            for alias in node.names
        }
        assert not any(
            name and name.startswith(("django", "apps", "rest_framework")) for name in imported
        )


class TestBounds:
    def test_calm_shipment_scores_near_zero(self):
        result = assess(CALM)
        assert result.score <= 10
        assert result.level is RiskLevel.LOW

    def test_worst_case_scores_one_hundred(self):
        result = assess(WORST)
        assert result.score == 100
        assert result.level is RiskLevel.HIGH

    def test_randomized_inputs_always_stay_in_range(self):
        rng = random.Random(20261220)
        zones = [*engine.ZONE_CONGESTION, "unknown-zone"]
        for _ in range(2000):
            total = rng.randint(0, 300)
            inputs = RiskInputs(
                distance_km=rng.uniform(0, 60),
                dropoff_zone=rng.choice(zones),
                hour_of_day=rng.randint(0, 23),
                minutes_until_promised=rng.uniform(-300, 3000),
                rider=None
                if rng.random() < 0.2
                else RiderSnapshot(
                    active_load=rng.randint(0, 40),
                    capacity=rng.randint(1, 40),
                    on_time_deliveries=rng.randint(0, total),
                    total_deliveries=total,
                ),
            )
            result = assess(inputs)
            assert 0 <= result.score <= 100
            assert all(0 <= f.intensity <= 1 for f in result.factors)
            assert all(0 <= f.points <= f.weight for f in result.factors)


class TestLevels:
    @pytest.mark.parametrize(
        ("score", "level"),
        [(0, "low"), (34, "low"), (35, "medium"), (64, "medium"), (65, "high"), (100, "high")],
    )
    def test_thresholds(self, score, level):
        assert engine.level_for(score) == level


class TestDistance:
    @pytest.mark.parametrize(("km", "intensity"), [(0, 0), (2, 0), (11, 0.5), (20, 1), (35, 1)])
    def test_curve(self, km, intensity):
        assert factor(assess(replace(CALM, distance_km=km)), "distance").intensity == pytest.approx(
            intensity
        )

    def test_longer_routes_never_lower_the_score(self):
        scores = [
            assess(replace(WORST, minutes_until_promised=600, distance_km=km)).score
            for km in range(0, 30)
        ]
        assert scores == sorted(scores)


class TestCongestion:
    def test_rush_hour_is_worse_than_night(self):
        rush = factor(assess(replace(CALM, dropoff_zone="motijheel", hour_of_day=9)), "congestion")
        night = factor(assess(replace(CALM, dropoff_zone="motijheel", hour_of_day=3)), "congestion")
        assert rush.intensity == 1.0
        assert night.intensity == pytest.approx(0.05)
        assert rush.explanation == "Heavy traffic expected in Motijheel around 09:00."

    def test_business_districts_are_worse_than_planned_suburbs(self):
        assert engine.congestion_index("motijheel", 18) > engine.congestion_index("uttara", 18)

    def test_unknown_zone_uses_the_city_average(self):
        assert engine.congestion_index("somewhere", 9) == pytest.approx(
            engine.DEFAULT_ZONE_CONGESTION
        )

    def test_profile_covers_every_hour(self):
        assert len(engine.CONGESTION_BY_HOUR) == 24
        assert all(0 <= value <= 1 for value in engine.CONGESTION_BY_HOUR)


class TestWindow:
    def test_plenty_of_time_has_no_window_risk(self):
        assert factor(assess(replace(CALM, minutes_until_promised=600)), "window").intensity == 0

    def test_overdue_shipment_has_full_window_risk(self):
        window = factor(assess(replace(CALM, minutes_until_promised=-5)), "window")
        assert window.intensity == 1
        assert window.explanation == "The promised time has already passed."

    def test_less_time_than_travel_is_full_risk_and_says_so(self):
        inputs = replace(
            CALM, distance_km=15, dropoff_zone="motijheel", hour_of_day=9, minutes_until_promised=40
        )
        window = factor(assess(inputs), "window")
        assert window.intensity == 1
        assert "needed but only 40 min left" in window.explanation

    def test_risk_rises_as_the_deadline_approaches(self):
        intensities = [
            factor(assess(replace(CALM, minutes_until_promised=m)), "window").intensity
            for m in (300, 200, 120, 90, 60, 30)
        ]
        assert intensities == sorted(intensities)

    def test_congestion_slows_expected_travel(self):
        assert engine.expected_travel_minutes(10, 1.0) > engine.expected_travel_minutes(10, 0.0)
        # 10 km at free flow (25 km/h) is 24 minutes, plus 15 minutes handling.
        assert engine.expected_travel_minutes(10, 0.0) == pytest.approx(39)


class TestRiderHistory:
    def test_reliable_rider_has_low_history_risk(self):
        rider = RiderSnapshot(
            active_load=0, capacity=10, on_time_deliveries=190, total_deliveries=200
        )
        history = factor(assess(replace(CALM, rider=rider)), "history")
        assert history.intensity < 0.2
        assert history.explanation == "190 of 200 recent deliveries on time."

    def test_new_rider_is_not_condemned_by_one_late_delivery(self):
        newcomer = RiderSnapshot(
            active_load=0, capacity=10, on_time_deliveries=0, total_deliveries=1
        )
        veteran = RiderSnapshot(
            active_load=0, capacity=10, on_time_deliveries=0, total_deliveries=100
        )
        newcomer_risk = factor(assess(replace(CALM, rider=newcomer)), "history").intensity
        # A typical rider sits at 0.3; one late delivery nudges that, it does not max it out.
        assert newcomer_risk < 0.5
        assert factor(assess(replace(CALM, rider=veteran)), "history").intensity == 1

    def test_consistently_late_rider_reaches_full_risk(self):
        rider = RiderSnapshot(
            active_load=0, capacity=10, on_time_deliveries=40, total_deliveries=100
        )
        assert factor(assess(replace(CALM, rider=rider)), "history").intensity == 1

    def test_shrinkage_moves_toward_the_typical_rate(self):
        assert engine.adjusted_on_time_rate(0, 0) == pytest.approx(engine.TYPICAL_ON_TIME_RATE)
        assert engine.adjusted_on_time_rate(1000, 1000) > 0.99


class TestRiderLoad:
    @pytest.mark.parametrize(("load", "intensity"), [(0, 0), (5, 0.5), (10, 1), (14, 1)])
    def test_curve(self, load, intensity):
        rider = RiderSnapshot(
            active_load=load, capacity=10, on_time_deliveries=0, total_deliveries=0
        )
        assert factor(assess(replace(CALM, rider=rider)), "load").intensity == pytest.approx(
            intensity
        )


class TestUnassigned:
    def test_rider_factors_assume_a_typical_rider_and_say_so(self):
        result = assess(replace(CALM, rider=None))
        assert factor(result, "load").intensity == pytest.approx(engine.TYPICAL_LOAD_RATIO)
        assert "No rider assigned" in factor(result, "load").explanation
        assert "No rider assigned" in factor(result, "history").explanation

    def test_a_good_rider_scores_better_than_an_unknown_one(self):
        good = RiderSnapshot(
            active_load=1, capacity=15, on_time_deliveries=95, total_deliveries=100
        )
        assert assess(replace(CALM, rider=good)).score < assess(replace(CALM, rider=None)).score


class TestValidation:
    @pytest.mark.parametrize(
        "inputs",
        [
            replace(CALM, hour_of_day=24),
            replace(CALM, distance_km=-1),
            replace(CALM, rider=RiderSnapshot(0, 0, 0, 0)),
            replace(CALM, rider=RiderSnapshot(0, 10, 5, 3)),
            replace(CALM, rider=RiderSnapshot(-1, 10, 0, 0)),
        ],
    )
    def test_rejects_impossible_inputs(self, inputs):
        with pytest.raises(ValueError):
            assess(inputs)


def test_explanations_use_readable_durations():
    assert engine._minutes(45) == "45 min"
    assert engine._minutes(120) == "2 h"
    assert engine._minutes(135) == "2 h 15 min"
    assert engine._minutes(-3) == "0 min"
