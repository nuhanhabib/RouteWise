from datetime import date, datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.accounts.models import Organization, User
from apps.analytics.services import DateRange, compute_summary
from apps.assignment.models import AssignmentDecision
from apps.delivery.models import DeliveryAttempt, Rider, Shipment, ShipmentStatus, Zone
from apps.delivery.synthetic import ZoneInfoLite, build_plan

DHAKA = ZoneInfo("Asia/Dhaka")
TODAY = date(2026, 12, 20)
NOW = datetime(2026, 12, 20, 8, 30, tzinfo=ZoneInfo("UTC"))  # 14:30 in Dhaka.


@pytest.fixture
def zones(db):
    return [
        ZoneInfoLite(z.pk, z.slug, float(z.latitude), float(z.longitude))
        for z in Zone.objects.all()
    ]


def plan(zones, **overrides):
    options = {"shipments": 1500, "days": 30, "riders": 15, "today": TODAY, "now": NOW, "seed": 7}
    return build_plan(zones=zones, **{**options, **overrides})


class TestGenerator:
    def test_is_deterministic_for_a_seed(self, zones):
        first, second = plan(zones), plan(zones)
        assert [s.tracking_code for s in first.shipments] == [
            s.tracking_code for s in second.shipments
        ]
        assert [s.delivered_at for s in first.shipments] == [
            s.delivered_at for s in second.shipments
        ]
        assert plan(zones, seed=8).shipments[0].promised_by != first.shipments[0].promised_by

    def test_produces_the_requested_volume_with_unique_codes(self, zones):
        result = plan(zones)
        assert len(result.shipments) == 1500
        assert len(result.riders) == 15
        assert len({s.tracking_code for s in result.shipments}) == 1500
        assert len({r.phone for r in result.riders}) == 15

    def test_every_shipment_is_internally_consistent(self, zones):
        local_now = NOW.astimezone(DHAKA)
        for s in plan(zones).shipments:
            assert s.created_at < s.promised_by
            assert s.created_at.astimezone(DHAKA).hour >= 7, "orders arrive during the day"
            if s.status == "delivered":
                assert s.rider_index is not None and s.assigned_at is not None
                assert s.created_at < s.assigned_at < s.delivered_at <= local_now
                assert s.attempts[-1].outcome == "delivered"
                assert s.attempts[-1].attempted_at == s.delivered_at
            elif s.status == "failed":
                assert s.attempts and all(
                    a.outcome == "failed" and a.failure_reason for a in s.attempts
                )
            elif s.status in ("cancelled", "pending"):
                assert s.rider_index is None and not s.attempts and not s.overridden
            else:  # Open work for today.
                assert s.rider_index is not None
                assert s.promised_by > local_now

    def test_history_falls_inside_the_requested_window(self, zones):
        history = [
            s for s in plan(zones).shipments if s.status in ("delivered", "failed", "cancelled")
        ]
        days = {s.promised_by.astimezone(DHAKA).date() for s in history}
        assert min(days) >= TODAY - timedelta(days=30)
        assert max(days) < TODAY

    def test_leaves_open_work_for_today(self, zones):
        statuses = {s.status for s in plan(zones).shipments if s.promised_by > NOW}
        assert {"pending", "assigned"} <= statuses

    def test_rush_hours_are_later_than_quiet_hours(self, zones):
        delivered = [s for s in plan(zones, shipments=5000).shipments if s.status == "delivered"]

        def late_rate(hours):
            group = [s for s in delivered if s.promised_by.astimezone(DHAKA).hour in hours]
            return sum(s.delivered_at > s.promised_by for s in group) / len(group)

        assert late_rate({8, 9, 17, 18}) > late_rate({12, 13, 14, 15}) + 0.08

    def test_overall_on_time_rate_is_plausible(self, zones):
        delivered = [s for s in plan(zones, shipments=5000).shipments if s.status == "delivered"]
        on_time = sum(s.delivered_at <= s.promised_by for s in delivered) / len(delivered)
        assert 0.6 < on_time < 0.85


@pytest.mark.django_db
class TestCommand:
    def run(self, *args):
        out = StringIO()
        call_command(
            "seed_demo",
            "--slug",
            "seed-test",
            "--shipments",
            "400",
            "--days",
            "14",
            "--riders",
            "8",
            *args,
            stdout=out,
        )
        return out.getvalue()

    def test_creates_an_organization_full_of_consistent_data(self):
        output = self.run()

        organization = Organization.objects.get(slug="seed-test")
        assert "synthetic" in organization.name.lower()
        assert "All of this data is synthetic." in output
        assert User.objects.filter(organization=organization).count() == 3
        assert Rider.objects.filter(organization=organization).count() == 8
        assert Shipment.objects.filter(organization=organization).count() == 400
        assert DeliveryAttempt.objects.filter(organization=organization).exists()
        decisions = AssignmentDecision.objects.filter(organization=organization)
        assert decisions.exists()
        assert not decisions.filter(is_override=True, override_reason="").exists()
        # Historical timestamps survive bulk_create instead of all reading "now".
        assert Shipment.objects.filter(
            organization=organization, created_at__lt=timezone.now() - timedelta(days=3)
        ).exists()

    def test_seeded_data_drives_the_analytics(self):
        self.run()
        organization = Organization.objects.get(slug="seed-test")
        today = timezone.localdate()
        summary = compute_summary(organization.id, DateRange(today - timedelta(days=14), today))
        assert summary["totals"]["delivered"] > 300
        assert summary["delay_reasons"]
        assert summary["assignments"]["overrides"] > 0

    def test_open_shipments_have_live_risk_scores(self, auth_client):
        from django.urls import reverse

        self.run()
        viewer = User.objects.get(email="viewer@seed-test.example.com")
        rows = (
            auth_client(viewer)
            .get(reverse("shipment-list"), {"status": "pending,assigned"})
            .json()["results"]
        )
        assert rows and all(row["risk"] is not None for row in rows)

    def test_password_from_environment(self, monkeypatch):
        monkeypatch.setenv("SEED_TEST_PASSWORD", "a-shared-test-password")
        output = self.run("--password-env", "SEED_TEST_PASSWORD")
        assert "a-shared-test-password" not in output
        user = User.objects.get(email="admin@seed-test.example.com")
        assert user.check_password("a-shared-test-password")

    def test_rejects_a_short_environment_password(self, monkeypatch):
        monkeypatch.setenv("SEED_TEST_PASSWORD", "short")
        with pytest.raises(CommandError, match="at least 10"):
            self.run("--password-env", "SEED_TEST_PASSWORD")

    def test_refuses_to_reuse_an_existing_organization(self):
        Organization.objects.create(name="Taken", slug="seed-test")
        with pytest.raises(CommandError, match="already exists"):
            self.run()
        assert not Shipment.objects.exists()

    def test_cancelled_shipments_never_have_a_rider(self):
        self.run()
        assert not Shipment.objects.filter(
            status=ShipmentStatus.CANCELLED, rider__isnull=False
        ).exists()
