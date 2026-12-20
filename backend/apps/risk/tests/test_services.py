from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.delivery.models import ShipmentStatus
from apps.risk import services
from apps.risk.engine import RiderSnapshot

pytestmark = pytest.mark.django_db

DHAKA = ZoneInfo("Asia/Dhaka")


def delivered(make_shipment, org, rider, *, late: bool, days_ago: int = 1):
    promised = timezone.now() - timedelta(days=days_ago)
    return make_shipment(
        org,
        rider=rider,
        status=ShipmentStatus.DELIVERED,
        promised_by=promised,
        delivered_at=promised + timedelta(minutes=30 if late else -30),
    )


class TestRiderSnapshots:
    def test_counts_load_and_recent_on_time_record(
        self, org_a, make_rider, make_shipment, django_assert_num_queries
    ):
        rider = make_rider(org_a, max_active_shipments=12)
        make_shipment(org_a, rider=rider)
        make_shipment(org_a, rider=rider, status=ShipmentStatus.OUT_FOR_DELIVERY)
        make_shipment(org_a, rider=rider, status=ShipmentStatus.CANCELLED)
        for _ in range(3):
            delivered(make_shipment, org_a, rider, late=False)
        delivered(make_shipment, org_a, rider, late=True)
        delivered(make_shipment, org_a, rider, late=True, days_ago=90)  # Too old to count.

        with django_assert_num_queries(1):
            snapshots = services.rider_snapshots([rider.pk], timezone.now())

        assert snapshots[rider.pk] == RiderSnapshot(
            active_load=2, capacity=12, on_time_deliveries=3, total_deliveries=4
        )

    def test_one_query_for_many_riders(self, org_a, make_rider, django_assert_num_queries):
        riders = [make_rider(org_a) for _ in range(10)]
        with django_assert_num_queries(1):
            snapshots = services.rider_snapshots([r.pk for r in riders], timezone.now())
        assert len(snapshots) == 10

    def test_no_riders_means_no_query(self, django_assert_num_queries):
        with django_assert_num_queries(0):
            assert services.rider_snapshots([], timezone.now()) == {}


class TestAssessShipments:
    def test_only_shipments_in_progress_are_scored(self, org_a, make_rider, make_shipment):
        rider = make_rider(org_a)
        pending = make_shipment(org_a)
        failed = make_shipment(org_a, rider=rider, status=ShipmentStatus.FAILED)
        done = delivered(make_shipment, org_a, rider, late=False)
        cancelled = make_shipment(org_a, status=ShipmentStatus.CANCELLED)

        risks = services.assess_shipments([pending, failed, done, cancelled])

        assert set(risks) == {pending.pk, failed.pk}

    def test_uses_dhaka_local_hour_for_congestion(self, org_a, make_shipment):
        shipment = make_shipment(org_a)
        # 03:30 UTC is 09:30 in Dhaka, the morning peak.
        now = datetime(2026, 12, 21, 3, 30, tzinfo=ZoneInfo("UTC"))
        inputs = services.build_inputs(shipment, None, now)
        assert inputs.hour_of_day == 9

    def test_assigned_rider_changes_the_score(self, org_a, make_rider, make_shipment):
        reliable = make_rider(org_a)
        for _ in range(20):
            delivered(make_shipment, org_a, reliable, late=False)
        unassigned = make_shipment(org_a)
        assigned = make_shipment(org_a, rider=reliable)

        risks = services.assess_shipments([unassigned, assigned])

        history = {pk: next(f for f in a.factors if f.key == "history") for pk, a in risks.items()}
        assert history[assigned.pk].intensity < history[unassigned.pk].intensity

    def test_overdue_shipment_is_high_risk(self, org_a, make_rider, make_shipment):
        shipment = make_shipment(
            org_a,
            rider=make_rider(org_a),
            distance_km=Decimal("18"),
            promised_by=timezone.now() - timedelta(minutes=10),
        )
        assessment = services.assess_shipments([shipment])[shipment.pk]
        window = next(f for f in assessment.factors if f.key == "window")
        assert window.intensity == 1
        assert assessment.score >= 50


class TestApi:
    def test_list_includes_a_risk_summary_for_active_shipments_only(
        self, auth_client, org_a, make_user, make_rider, make_shipment
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        rider = make_rider(org_a)
        active = make_shipment(org_a, rider=rider)
        done = delivered(make_shipment, org_a, rider, late=False)

        rows = {
            row["id"]: row
            for row in auth_client(viewer).get(reverse("shipment-list")).json()["results"]
        }

        assert set(rows[active.pk]["risk"]) == {"score", "level"}
        assert rows[active.pk]["risk"]["level"] in {"low", "medium", "high"}
        assert rows[done.pk]["risk"] is None

    def test_detail_includes_the_factor_breakdown(
        self, auth_client, org_a, make_user, make_shipment
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        shipment = make_shipment(org_a)

        risk = (
            auth_client(viewer).get(reverse("shipment-detail", args=[shipment.pk])).json()["risk"]
        )

        keys = [factor["key"] for factor in risk["factors"]]
        assert keys == ["window", "congestion", "distance", "history", "load"]
        assert sum(factor["weight"] for factor in risk["factors"]) == 100
        assert abs(sum(factor["points"] for factor in risk["factors"]) - risk["score"]) <= 0.5
        assert all(factor["explanation"] for factor in risk["factors"])

    def test_actions_return_a_fresh_risk(
        self, auth_client, org_a, make_user, make_rider, make_shipment
    ):
        dispatcher = make_user(org_a, role=Role.DISPATCHER)
        shipment = make_shipment(org_a)
        rider = make_rider(org_a)

        body = (
            auth_client(dispatcher)
            .post(
                reverse("shipment-assign", args=[shipment.pk]), {"rider": rider.pk}, format="json"
            )
            .json()
        )

        load = next(f for f in body["risk"]["factors"] if f["key"] == "load")
        assert (
            load["explanation"] == f"Carrying 1 of {rider.max_active_shipments} active shipments."
        )

    def test_list_query_count_stays_flat_with_many_riders(
        self,
        auth_client,
        org_a,
        make_user,
        make_rider,
        make_shipment,
        django_assert_max_num_queries,
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        for _ in range(15):
            make_shipment(org_a, rider=make_rider(org_a))
        client = auth_client(viewer)
        # Auth user, count, page rows, one rider-statistics query.
        with django_assert_max_num_queries(4):
            client.get(reverse("shipment-list"))
