import csv
import io
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.analytics import services
from apps.analytics.export import safe_cell
from apps.assignment.models import AssignmentDecision
from apps.delivery import services as delivery
from apps.delivery.models import (
    AttemptOutcome,
    DeliveryAttempt,
    FailureReason,
    ShipmentStatus,
    Zone,
)

pytestmark = pytest.mark.django_db

DHAKA = ZoneInfo("Asia/Dhaka")


def dhaka(days_ago: int, hour: int, minute: int = 0) -> datetime:
    day = timezone.localdate() - timedelta(days=days_ago)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=DHAKA)


def last_week() -> services.DateRange:
    today = timezone.localdate()
    return services.DateRange(start=today - timedelta(days=6), end=today)


@pytest.fixture
def rider(org_a, make_rider):
    return make_rider(org_a)


@pytest.fixture
def deliver(org_a, rider, make_shipment, gulshan):
    """Create a delivered shipment promised at ``promised`` and delivered ``late_by`` later."""

    def _deliver(
        promised: datetime, late_by: int = -10, zone: Zone | None = None, organization=None
    ):
        return make_shipment(
            organization or org_a,
            rider=rider,
            status=ShipmentStatus.DELIVERED,
            dropoff_zone=zone or gulshan,
            promised_by=promised,
            delivered_at=promised + timedelta(minutes=late_by),
        )

    return _deliver


def fail_attempt(shipment, reason, when):
    return DeliveryAttempt.objects.create(
        organization_id=shipment.organization_id,
        shipment=shipment,
        rider=shipment.rider,
        attempted_at=when,
        outcome=AttemptOutcome.FAILED,
        failure_reason=reason,
    )


class TestTotals:
    def test_on_time_rate_and_average_delay_of_late_deliveries(self, org_a, deliver):
        for _ in range(3):
            deliver(dhaka(1, 11))
        deliver(dhaka(1, 12), late_by=30)
        deliver(dhaka(2, 18), late_by=90)

        totals = services.compute_summary(org_a.id, last_week())["totals"]

        assert totals["delivered"] == 5
        assert totals["on_time"] == 3 and totals["late"] == 2
        assert totals["on_time_rate"] == 0.6
        assert totals["avg_delay_minutes"] == 60.0

    def test_delivered_exactly_on_the_promise_counts_as_on_time(self, org_a, deliver):
        deliver(dhaka(1, 11), late_by=0)
        assert services.compute_summary(org_a.id, last_week())["totals"]["late"] == 0

    def test_empty_period_reports_no_rates_rather_than_zero(self, org_a):
        totals = services.compute_summary(org_a.id, last_week())["totals"]
        assert totals["delivered"] == 0
        assert totals["on_time_rate"] is None
        assert totals["avg_delay_minutes"] is None

    def test_only_counts_this_organizations_deliveries_in_the_period(
        self, org_a, org_b, deliver, make_rider, make_shipment, gulshan
    ):
        deliver(dhaka(1, 11))
        deliver(dhaka(30, 11))  # Outside the period.
        other_rider = make_rider(org_b)
        make_shipment(
            org_b,
            rider=other_rider,
            status=ShipmentStatus.DELIVERED,
            promised_by=dhaka(1, 11),
            delivered_at=dhaka(1, 12),
        )
        make_shipment(org_a, status=ShipmentStatus.PENDING)

        assert services.compute_summary(org_a.id, last_week())["totals"]["delivered"] == 1

    def test_counts_failed_attempts_in_the_period(self, org_a, rider, make_shipment):
        shipment = make_shipment(org_a, rider=rider, status=ShipmentStatus.FAILED)
        fail_attempt(shipment, FailureReason.TRAFFIC, dhaka(1, 9))
        fail_attempt(shipment, FailureReason.TRAFFIC, dhaka(20, 9))
        assert services.compute_summary(org_a.id, last_week())["totals"]["failed_attempts"] == 1


class TestBreakdowns:
    def test_daily_series_covers_every_day_including_empty_ones(self, org_a, deliver):
        deliver(dhaka(1, 11))
        deliver(dhaka(1, 15), late_by=20)

        daily = services.compute_summary(org_a.id, last_week())["daily"]

        assert len(daily) == 7
        yesterday = next(
            d for d in daily if d["date"] == (timezone.localdate() - timedelta(days=1)).isoformat()
        )
        assert (yesterday["delivered"], yesterday["late"], yesterday["on_time_rate"]) == (2, 1, 0.5)
        assert daily[0]["delivered"] == 0 and daily[0]["on_time_rate"] is None

    def test_days_follow_dhaka_time_not_utc(self, org_a, deliver):
        # 01:30 in Dhaka is still the previous day in UTC.
        deliver(dhaka(1, 1, 30))
        daily = services.compute_summary(org_a.id, last_week())["daily"]
        expected = (timezone.localdate() - timedelta(days=1)).isoformat()
        assert [d["date"] for d in daily if d["delivered"]] == [expected]

    def test_by_zone_lists_every_zone(self, org_a, deliver, dhanmondi, rider, make_shipment):
        deliver(dhaka(1, 11), zone=dhanmondi, late_by=40)
        failed = make_shipment(
            org_a, rider=rider, status=ShipmentStatus.FAILED, dropoff_zone=dhanmondi
        )
        fail_attempt(failed, FailureReason.WRONG_ADDRESS, dhaka(1, 10))

        zones = {
            z["zone"]["name"]: z for z in services.compute_summary(org_a.id, last_week())["by_zone"]
        }

        assert len(zones) == Zone.objects.count()
        assert zones["Dhanmondi"]["late"] == 1
        assert zones["Dhanmondi"]["avg_delay_minutes"] == 40.0
        assert zones["Dhanmondi"]["failed_attempts"] == 1
        assert zones["Uttara"]["delivered"] == 0 and zones["Uttara"]["on_time_rate"] is None

    def test_heatmap_buckets_by_dhaka_hour_and_flags_small_samples(self, org_a, deliver, gulshan):
        for _ in range(5):
            deliver(dhaka(1, 18, 10), late_by=-5)  # Delivered at 18:05 Dhaka time.
        deliver(dhaka(1, 18, 30), late_by=10)  # Delivered at 18:40.
        deliver(dhaka(2, 9, 0), late_by=10)

        cells = {
            (c["zone_id"], c["hour"]): c
            for c in services.compute_summary(org_a.id, last_week())["heatmap"]
        }

        evening = cells[(gulshan.id, 18)]
        assert (evening["delivered"], evening["late"], evening["small_sample"]) == (6, 1, False)
        assert cells[(gulshan.id, 9)]["small_sample"] is True
        assert cells[(gulshan.id, 9)]["late_rate"] == 1.0

    def test_delay_reasons_are_ranked_with_their_share(self, org_a, rider, make_shipment):
        shipment = make_shipment(org_a, rider=rider, status=ShipmentStatus.FAILED)
        for reason in [FailureReason.TRAFFIC] * 3 + [FailureReason.WEATHER]:
            fail_attempt(shipment, reason, dhaka(1, 10))

        reasons = services.compute_summary(org_a.id, last_week())["delay_reasons"]

        assert [(r["label"], r["count"], r["share"]) for r in reasons] == [
            ("Traffic congestion", 3, 0.75),
            ("Weather or waterlogging", 1, 0.25),
        ]

    def test_override_rate_and_outcomes(self, org_a, deliver, rider):
        accepted = deliver(dhaka(1, 11))
        overridden = deliver(dhaka(1, 12), late_by=30)
        for shipment, is_override in [(accepted, False), (overridden, True)]:
            AssignmentDecision.objects.create(
                organization=org_a,
                shipment=shipment,
                chosen_rider=rider,
                is_override=is_override,
                override_reason="other" if is_override else "",
            )

        assignments = services.compute_summary(org_a.id, last_week())["assignments"]

        assert assignments == {
            "decisions": 2,
            "overrides": 1,
            "override_rate": 0.5,
            "on_time_rate_when_overridden": 0.0,
            "on_time_rate_when_accepted": 1.0,
        }


class TestEfficiencyAndCaching:
    def test_query_count_is_fixed_regardless_of_volume(
        self, org_a, deliver, django_assert_max_num_queries
    ):
        for day in range(7):
            for hour in (9, 13, 18):
                deliver(dhaka(day, hour), late_by=15 if hour == 18 else -5)
        with django_assert_max_num_queries(10):
            services.compute_summary(org_a.id, last_week())

    def test_second_request_is_served_from_cache(self, org_a, deliver, django_assert_num_queries):
        deliver(dhaka(1, 11))
        services.summary(org_a.id, last_week())
        with django_assert_num_queries(0):
            services.summary(org_a.id, last_week())

    def test_recording_a_delivery_invalidates_the_cache(
        self, org_a, make_user, rider, make_shipment, django_capture_on_commit_callbacks
    ):
        before = services.summary(org_a.id, last_week())["totals"]["delivered"]
        shipment = make_shipment(org_a, rider=rider, status=ShipmentStatus.OUT_FOR_DELIVERY)
        dispatcher = make_user(org_a, role=Role.DISPATCHER)

        with django_capture_on_commit_callbacks(execute=True):
            delivery.record_attempt(
                shipment=shipment, outcome=AttemptOutcome.DELIVERED, actor=dispatcher, request=None
            )

        assert services.summary(org_a.id, last_week())["totals"]["delivered"] == before + 1

    def test_invalidation_is_per_organization(
        self, org_a, org_b, django_capture_on_commit_callbacks
    ):
        from apps.core import cache_versions

        version_b = cache_versions.current("analytics", org_b.id)
        with django_capture_on_commit_callbacks(execute=True):
            cache_versions.bump("analytics", org_a.id)
        assert cache_versions.current("analytics", org_b.id) == version_b
        assert cache_versions.current("analytics", org_a.id) == 2


class TestSummaryApi:
    def test_any_member_can_read_their_organizations_analytics(
        self, auth_client, org_a, make_user, deliver
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        deliver(dhaka(1, 11))
        response = auth_client(viewer).get(reverse("analytics-summary"))
        assert response.status_code == 200
        body = response.json()
        assert body["totals"]["delivered"] == 1
        assert len(body["daily"]) == 30
        assert set(body) == {
            "period",
            "totals",
            "daily",
            "by_zone",
            "heatmap",
            "delay_reasons",
            "assignments",
        }

    def test_accepts_an_explicit_range(self, auth_client, org_a, make_user):
        viewer = make_user(org_a, role=Role.VIEWER)
        end = timezone.localdate()
        start = end - timedelta(days=6)
        body = (
            auth_client(viewer).get(reverse("analytics-summary"), {"from": start, "to": end}).json()
        )
        assert body["period"] == {"start": start.isoformat(), "end": end.isoformat()}
        assert len(body["daily"]) == 7

    @pytest.mark.parametrize(
        "params",
        [
            {"from": "2026-05-10", "to": "2026-05-01"},
            {"to": "2999-01-01"},
            {"from": "2020-01-01", "to": "2022-01-01"},
            {"from": "not-a-date"},
        ],
    )
    def test_rejects_invalid_ranges(self, params, auth_client, org_a, make_user):
        viewer = make_user(org_a, role=Role.VIEWER)
        assert auth_client(viewer).get(reverse("analytics-summary"), params).status_code == 400

    def test_requires_authentication(self, api_client):
        assert api_client.get(reverse("analytics-summary")).status_code == 401

    def test_never_includes_another_organizations_data(
        self, auth_client, org_a, org_b, make_user, make_rider, make_shipment
    ):
        other = make_rider(org_b)
        make_shipment(
            org_b,
            rider=other,
            status=ShipmentStatus.DELIVERED,
            promised_by=dhaka(1, 11),
            delivered_at=dhaka(1, 12),
        )
        viewer = make_user(org_a, role=Role.VIEWER)
        body = auth_client(viewer).get(reverse("analytics-summary")).json()
        assert body["totals"]["delivered"] == 0
        assert all(cell["delivered"] == 0 for cell in body["by_zone"])
        assert body["heatmap"] == []


class TestExport:
    def _download(self, client, **params):
        response = client.get(reverse("analytics-export"), params)
        return response, list(
            csv.reader(io.StringIO(b"".join(response.streaming_content).decode()))
        )

    def test_streams_this_organizations_shipments_as_csv(
        self, auth_client, org_a, org_b, make_user, make_rider, make_shipment, deliver
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        shipment = deliver(dhaka(1, 11), late_by=25)
        make_shipment(org_b, promised_by=dhaka(1, 11))

        response, rows = self._download(auth_client(viewer))

        assert response.status_code == 200
        assert response["Content-Type"] == "text/csv"
        assert response["Content-Disposition"].startswith(
            'attachment; filename="routewise-shipments-'
        )
        assert rows[0][:3] == ["tracking_code", "status", "pickup_zone"]
        assert len(rows) == 2
        row = dict(zip(rows[0], rows[1], strict=True))
        assert row["tracking_code"] == shipment.tracking_code
        assert row["minutes_late"] == "25"
        assert row["delivered_at"].endswith("+06:00")

    def test_neutralises_spreadsheet_formulas(self, auth_client, org_a, make_user, make_shipment):
        viewer = make_user(org_a, role=Role.VIEWER)
        make_shipment(org_a, promised_by=dhaka(1, 11))
        from apps.delivery.models import Rider

        evil = Rider.objects.create(
            organization=org_a,
            full_name='=HYPERLINK("http://x")',
            phone="01700000009",
            home_zone=Zone.objects.first(),
        )
        make_shipment(org_a, rider=evil, promised_by=dhaka(1, 12))

        _, rows = self._download(auth_client(viewer))

        riders = [row[5] for row in rows[1:]]
        assert '\'=HYPERLINK("http://x")' in riders
        assert safe_cell("-5") == "'-5" and safe_cell(5) == 5 and safe_cell("Gulshan") == "Gulshan"

    def test_counts_attempts_per_shipment_in_one_query(
        self, auth_client, org_a, make_user, rider, make_shipment, django_assert_max_num_queries
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        for index in range(10):
            shipment = make_shipment(
                org_a,
                rider=rider,
                status=ShipmentStatus.FAILED,
                promised_by=dhaka(1, 10 + index % 5),
            )
            fail_attempt(shipment, FailureReason.TRAFFIC, dhaka(1, 9))
        client = auth_client(viewer)
        with django_assert_max_num_queries(3):
            _, rows = self._download(client)
        assert {row[11] for row in rows[1:]} == {"1"}

    def test_rejects_invalid_range(self, auth_client, org_a, make_user):
        viewer = make_user(org_a, role=Role.VIEWER)
        response = auth_client(viewer).get(
            reverse("analytics-export"), {"from": "2026-05-10", "to": "2026-05-01"}
        )
        assert response.status_code == 400


def test_date_range_boundaries_are_dhaka_midnights():
    period = services.DateRange(start=date(2026, 12, 1), end=date(2026, 12, 7))
    assert period.start_at.isoformat() == "2026-12-01T00:00:00+06:00"
    assert period.end_before.isoformat() == "2026-12-08T00:00:00+06:00"
    assert len(period.days()) == 7
