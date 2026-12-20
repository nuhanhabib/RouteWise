from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.assignment.models import AssignmentDecision
from apps.audit.models import AuditAction, AuditLog
from apps.delivery.models import Rider, ShipmentStatus, Zone

pytestmark = pytest.mark.django_db


@pytest.fixture
def dispatcher(org_a, make_user):
    return make_user(org_a, role=Role.DISPATCHER)


@pytest.fixture
def riders(org_a, make_rider, make_shipment):
    """A strong nearby rider and a weaker distant one, so the ranking is unambiguous."""
    uttara = Zone.objects.get(slug="uttara")
    strong = make_rider(org_a, full_name="Strong Nearby")
    weak = make_rider(org_a, full_name="Weak Distant", home_zone=uttara)
    for index in range(12):
        promised = timezone.now() - timedelta(days=1, hours=index)
        make_shipment(
            org_a,
            rider=weak,
            status=ShipmentStatus.DELIVERED,
            promised_by=promised,
            delivered_at=promised + timedelta(hours=1),
        )
    return strong, weak


def recommendations(client, shipment):
    return client.get(reverse("shipment-recommendations", args=[shipment.pk]))


def assign(client, shipment, rider, **extra):
    return client.post(
        reverse("shipment-assign", args=[shipment.pk]), {"rider": rider.pk, **extra}, format="json"
    )


class TestRecommendations:
    def test_ranks_riders_with_explanations(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        strong, weak = riders
        body = recommendations(auth_client(dispatcher), make_shipment(org_a)).json()

        assert [r["rider"]["id"] for r in body["riders"]] == [strong.pk, weak.pk]
        top = body["riders"][0]
        assert top["recommended"] is True and top["rank"] == 1
        assert [c["key"] for c in top["components"]] == ["risk", "proximity", "capacity"]
        assert top["projected_risk"]["level"] in {"low", "medium", "high"}
        assert all(c["explanation"] for c in top["components"])
        assert body["riders"][1]["recommended"] is False

    def test_counts_riders_at_capacity_as_unavailable(
        self, auth_client, dispatcher, org_a, make_rider, make_shipment
    ):
        full = make_rider(org_a, max_active_shipments=1)
        make_shipment(org_a, rider=full)
        make_rider(org_a)
        body = recommendations(auth_client(dispatcher), make_shipment(org_a)).json()
        assert body["unavailable"] == 1
        assert full.pk not in [r["rider"]["id"] for r in body["riders"]]

    def test_inactive_riders_are_not_recommended(
        self, auth_client, dispatcher, org_a, make_rider, make_shipment
    ):
        make_rider(org_a, is_active=False)
        assert recommendations(auth_client(dispatcher), make_shipment(org_a)).json()["riders"] == []

    def test_current_rider_is_left_out_when_reassigning(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        strong, weak = riders
        shipment = make_shipment(org_a, rider=strong)
        ids = [
            r["rider"]["id"]
            for r in recommendations(auth_client(dispatcher), shipment).json()["riders"]
        ]
        assert ids == [weak.pk]

    def test_current_rider_can_retry_after_a_failure(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        strong, _ = riders
        shipment = make_shipment(org_a, rider=strong, status=ShipmentStatus.FAILED)
        ids = [
            r["rider"]["id"]
            for r in recommendations(auth_client(dispatcher), shipment).json()["riders"]
        ]
        assert strong.pk in ids

    def test_not_available_for_finished_shipments(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        shipment = make_shipment(org_a, rider=riders[0], status=ShipmentStatus.OUT_FOR_DELIVERY)
        assert recommendations(auth_client(dispatcher), shipment).status_code == 400

    def test_viewers_may_read_recommendations(
        self, auth_client, org_a, make_user, riders, make_shipment
    ):
        viewer = make_user(org_a, role=Role.VIEWER)
        assert recommendations(auth_client(viewer), make_shipment(org_a)).status_code == 200

    def test_query_count_does_not_grow_with_riders(
        self,
        auth_client,
        dispatcher,
        org_a,
        make_rider,
        make_shipment,
        django_assert_max_num_queries,
    ):
        for _ in range(25):
            make_rider(org_a)
        shipment = make_shipment(org_a)
        client = auth_client(dispatcher)
        # Auth user, shipment, riders with zones, rider statistics.
        with django_assert_max_num_queries(4):
            response = recommendations(client, shipment)
        assert len(response.json()["riders"]) == 25


class TestAcceptingTheRecommendation:
    def test_needs_no_reason_and_is_recorded_as_accepted(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        strong, _ = riders
        shipment = make_shipment(org_a)

        response = assign(auth_client(dispatcher), shipment, strong)

        assert response.status_code == 200
        decision = AssignmentDecision.objects.get(shipment=shipment)
        assert decision.is_override is False
        assert decision.chosen_rank == 1
        assert decision.recommended_rider == strong
        assert decision.decided_by == dispatcher
        assert decision.ranking_snapshot[0]["rider_id"] == strong.pk
        assert not AuditLog.objects.filter(action=AuditAction.ASSIGNMENT_OVERRIDDEN).exists()

    def test_a_reason_sent_with_an_accepted_pick_is_ignored(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        shipment = make_shipment(org_a)
        assign(
            auth_client(dispatcher), shipment, riders[0], override_reason="other", override_note="x"
        )
        decision = AssignmentDecision.objects.get(shipment=shipment)
        assert (decision.override_reason, decision.override_note) == ("", "")


class TestOverriding:
    def test_requires_a_reason(self, auth_client, dispatcher, org_a, riders, make_shipment):
        _, weak = riders
        shipment = make_shipment(org_a)

        response = assign(auth_client(dispatcher), shipment, weak)

        assert response.status_code == 400
        assert "override_reason" in response.json()
        shipment.refresh_from_db()
        assert shipment.rider_id is None
        assert not AssignmentDecision.objects.exists()

    def test_rejects_an_unknown_reason(self, auth_client, dispatcher, org_a, riders, make_shipment):
        response = assign(
            auth_client(dispatcher), make_shipment(org_a), riders[1], override_reason="because"
        )
        assert response.status_code == 400

    def test_is_assigned_logged_and_audited(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        strong, weak = riders
        shipment = make_shipment(org_a)

        response = assign(
            auth_client(dispatcher),
            shipment,
            weak,
            override_reason="knows_area",
            override_note="  Regular customer of his  ",
        )

        assert response.status_code == 200
        assert response.json()["rider"]["id"] == weak.pk
        decision = AssignmentDecision.objects.get(shipment=shipment)
        assert decision.is_override is True
        assert decision.chosen_rank == 2
        assert decision.recommended_rider == strong
        assert decision.override_reason == "knows_area"
        assert decision.override_note == "Regular customer of his"

        entry = AuditLog.objects.get(action=AuditAction.ASSIGNMENT_OVERRIDDEN)
        assert entry.actor == dispatcher
        assert entry.target_id == str(shipment.pk)
        assert entry.changes["recommended"]["rider"] == "Strong Nearby"
        assert entry.changes["chosen"] == {
            "rider": "Weak Distant",
            "rank": 2,
            "score": decision.chosen_score,
        }
        assert entry.changes["reason"] == "knows_area"
        # The ordinary assignment entry is still written alongside the override entry.
        assert AuditLog.objects.filter(action=AuditAction.SHIPMENT_ASSIGNED).count() == 1

    def test_capacity_rules_still_apply(
        self, auth_client, dispatcher, org_a, riders, make_rider, make_shipment
    ):
        full = make_rider(org_a, max_active_shipments=1)
        make_shipment(org_a, rider=full)
        response = assign(
            auth_client(dispatcher), make_shipment(org_a), full, override_reason="other"
        )
        assert response.status_code == 400
        assert "capacity" in response.json()["rider"][0]
        assert not AssignmentDecision.objects.filter(chosen_rider=full).exists()

    def test_resubmitting_the_current_rider_changes_nothing(
        self, auth_client, dispatcher, org_a, riders, make_shipment
    ):
        shipment = make_shipment(org_a, rider=riders[1])
        assert assign(auth_client(dispatcher), shipment, riders[1]).status_code == 200
        assert not AssignmentDecision.objects.exists()


class TestPermissionsAndIsolation:
    def test_viewers_cannot_assign(self, auth_client, org_a, make_user, riders, make_shipment):
        viewer = make_user(org_a, role=Role.VIEWER)
        assert assign(auth_client(viewer), make_shipment(org_a), riders[0]).status_code == 403

    def test_recommendations_never_include_another_organizations_riders(
        self, auth_client, dispatcher, org_a, org_b, make_rider, make_shipment
    ):
        own = make_rider(org_a)
        make_rider(org_b)
        ids = [
            r["rider"]["id"]
            for r in recommendations(auth_client(dispatcher), make_shipment(org_a)).json()["riders"]
        ]
        assert ids == [own.pk]

    def test_cannot_get_recommendations_for_another_organizations_shipment(
        self, auth_client, dispatcher, org_b, make_shipment
    ):
        assert recommendations(auth_client(dispatcher), make_shipment(org_b)).status_code == 404

    def test_cannot_assign_another_organizations_rider_even_as_an_override(
        self, auth_client, dispatcher, org_a, org_b, make_rider, make_shipment
    ):
        other = make_rider(org_b)
        make_rider(org_a)
        response = assign(
            auth_client(dispatcher), make_shipment(org_a), other, override_reason="other"
        )
        assert response.status_code == 400
        assert not Rider.objects.filter(pk=other.pk, shipments__isnull=False).exists()
