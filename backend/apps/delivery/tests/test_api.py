from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.audit.models import AuditAction, AuditLog
from apps.delivery.models import Rider, Shipment, ShipmentStatus, Zone

pytestmark = pytest.mark.django_db


@pytest.fixture
def dispatcher(org_a, make_user):
    return make_user(org_a, role=Role.DISPATCHER)


@pytest.fixture
def viewer(org_a, make_user):
    return make_user(org_a, role=Role.VIEWER)


def shipment_payload(pickup, dropoff, **overrides):
    return {
        "recipient_name": "Tanvir Ahmed",
        "recipient_phone": "+8801912345678",
        "delivery_address": "Flat 4B, Road 11, Banani",
        "pickup_zone": pickup.pk,
        "dropoff_zone": dropoff.pk,
        "promised_by": (timezone.now() + timedelta(hours=3)).isoformat(),
        **overrides,
    }


class TestZones:
    def test_any_member_can_list_the_dhaka_zones(self, auth_client, viewer):
        response = auth_client(viewer).get(reverse("zone-list"))
        names = {zone["name"] for zone in response.json()}
        assert {"Gulshan", "Mirpur", "Dhanmondi", "Uttara", "Motijheel"} <= names

    def test_zones_are_read_only(self, auth_client, org_a, make_user):
        admin = make_user(org_a, role=Role.ADMIN)
        response = auth_client(admin).post(reverse("zone-list"), {"name": "X"}, format="json")
        assert response.status_code == 405


class TestRiders:
    def test_dispatcher_adds_a_rider_with_normalized_phone(self, auth_client, dispatcher, gulshan):
        response = auth_client(dispatcher).post(
            reverse("rider-list"),
            {
                "full_name": " Shafiq Islam ",
                "phone": "+880 1711-000111",
                "vehicle_type": "motorbike",
                "home_zone": gulshan.pk,
            },
            format="json",
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["phone"] == "01711000111"
        assert body["full_name"] == "Shafiq Islam"
        assert body["home_zone"] == {"id": gulshan.pk, "name": "Gulshan"}
        assert body["active_load"] == 0
        assert AuditLog.objects.filter(action=AuditAction.RIDER_CREATED).exists()

    def test_rejects_invalid_and_duplicate_phones(
        self, auth_client, dispatcher, org_a, make_rider, gulshan
    ):
        make_rider(org_a, phone="01711000111")
        client = auth_client(dispatcher)
        base = {"full_name": "A", "vehicle_type": "bicycle", "home_zone": gulshan.pk}
        bad = client.post(reverse("rider-list"), {**base, "phone": "12345"}, format="json")
        dupe = client.post(reverse("rider-list"), {**base, "phone": "8801711000111"}, format="json")
        assert bad.status_code == dupe.status_code == 400
        assert "phone" in bad.json() and "phone" in dupe.json()

    def test_viewer_can_read_but_not_write(self, auth_client, viewer, org_a, make_rider, gulshan):
        rider = make_rider(org_a)
        client = auth_client(viewer)
        assert client.get(reverse("rider-list")).status_code == 200
        create = client.post(
            reverse("rider-list"),
            {
                "full_name": "A",
                "phone": "01711000999",
                "vehicle_type": "van",
                "home_zone": gulshan.pk,
            },
            format="json",
        )
        update = client.patch(
            reverse("rider-detail", args=[rider.pk]), {"is_active": False}, format="json"
        )
        assert create.status_code == update.status_code == 403

    def test_update_is_audited_with_a_diff(self, auth_client, dispatcher, org_a, make_rider):
        rider = make_rider(org_a, max_active_shipments=10)
        response = auth_client(dispatcher).patch(
            reverse("rider-detail", args=[rider.pk]),
            {"max_active_shipments": 12, "is_active": False},
            format="json",
        )
        assert response.status_code == 200
        entry = AuditLog.objects.get(action=AuditAction.RIDER_UPDATED)
        assert entry.changes == {
            "max_active_shipments": {"from": 10, "to": 12},
            "is_active": {"from": True, "to": False},
        }

    def test_list_reports_current_load_and_filters_by_activity(
        self, auth_client, viewer, org_a, make_rider, make_shipment
    ):
        busy = make_rider(org_a)
        make_rider(org_a, is_active=False)
        make_shipment(org_a, rider=busy)
        make_shipment(org_a, rider=busy, status=ShipmentStatus.DELIVERED)

        response = auth_client(viewer).get(reverse("rider-list"), {"active": "true"})

        rows = response.json()["results"]
        assert [row["id"] for row in rows] == [busy.pk]
        assert rows[0]["active_load"] == 1

    def test_riders_cannot_be_deleted(self, auth_client, org_a, make_user, make_rider):
        admin = make_user(org_a, role=Role.ADMIN)
        rider = make_rider(org_a)
        assert (
            auth_client(admin).delete(reverse("rider-detail", args=[rider.pk])).status_code == 405
        )
        assert Rider.objects.filter(pk=rider.pk).exists()


class TestShipments:
    def test_dispatcher_creates_shipment_with_estimated_distance(
        self, auth_client, dispatcher, gulshan, dhanmondi
    ):
        response = auth_client(dispatcher).post(
            reverse("shipment-list"), shipment_payload(gulshan, dhanmondi), format="json"
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["tracking_code"].startswith("RW-")
        assert body["status"] == "pending"
        assert body["recipient_phone"] == "01912345678"
        assert 7 < float(body["distance_km"]) < 11
        assert body["created_by_email"] == dispatcher.email
        assert Shipment.objects.get(pk=body["id"]).organization_id == dispatcher.organization_id

    def test_explicit_distance_overrides_the_estimate(
        self, auth_client, dispatcher, gulshan, dhanmondi
    ):
        response = auth_client(dispatcher).post(
            reverse("shipment-list"),
            shipment_payload(gulshan, dhanmondi, distance_km="12.3"),
            format="json",
        )
        assert response.json()["distance_km"] == "12.3"

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("promised_by", "2020-01-01T10:00:00Z"),
            ("recipient_phone", "555-1234"),
            ("recipient_name", "   "),
            ("distance_km", "0"),
            ("pickup_zone", 999999),
        ],
    )
    def test_validation(self, field, value, auth_client, dispatcher, gulshan, dhanmondi):
        response = auth_client(dispatcher).post(
            reverse("shipment-list"),
            shipment_payload(gulshan, dhanmondi, **{field: value}),
            format="json",
        )
        assert response.status_code == 400
        assert field in response.json()

    def test_viewer_cannot_create_or_act(
        self, auth_client, viewer, org_a, make_shipment, gulshan, dhanmondi
    ):
        client = auth_client(viewer)
        shipment = make_shipment(org_a)
        create = client.post(
            reverse("shipment-list"), shipment_payload(gulshan, dhanmondi), format="json"
        )
        cancel = client.post(reverse("shipment-cancel", args=[shipment.pk]))
        assert create.status_code == cancel.status_code == 403
        assert client.get(reverse("shipment-detail", args=[shipment.pk])).status_code == 200

    def test_lifecycle_through_the_api(
        self, auth_client, dispatcher, org_a, make_rider, make_shipment
    ):
        client = auth_client(dispatcher)
        rider = make_rider(org_a)
        shipment = make_shipment(org_a)

        assigned = client.post(
            reverse("shipment-assign", args=[shipment.pk]), {"rider": rider.pk}, format="json"
        )
        assert assigned.json()["rider"] == {"id": rider.pk, "full_name": rider.full_name}
        started = client.post(reverse("shipment-start", args=[shipment.pk]))
        assert started.json()["status"] == "out_for_delivery"
        attempt = client.post(
            reverse("shipment-attempts", args=[shipment.pk]),
            {
                "outcome": "failed",
                "failure_reason": "recipient_unavailable",
                "notes": "Gate locked",
            },
            format="json",
        )
        assert attempt.status_code == 201
        detail = client.get(reverse("shipment-detail", args=[shipment.pk])).json()
        assert detail["status"] == "failed"
        assert detail["attempts"][0]["failure_reason_label"] == "Recipient unavailable"
        assert detail["attempts"][0]["notes"] == "Gate locked"

    def test_invalid_transition_returns_400(self, auth_client, dispatcher, org_a, make_shipment):
        shipment = make_shipment(org_a)
        response = auth_client(dispatcher).post(reverse("shipment-start", args=[shipment.pk]))
        assert response.status_code == 400
        assert "pending" in response.json()["status"][0]

    def test_filters_and_search(
        self, auth_client, viewer, org_a, make_rider, make_shipment, gulshan
    ):
        rider = make_rider(org_a)
        assigned = make_shipment(org_a, rider=rider, recipient_name="Farhana Akter")
        make_shipment(org_a, dropoff_zone=gulshan)
        client = auth_client(viewer)

        def ids(**params):
            return [
                row["id"] for row in client.get(reverse("shipment-list"), params).json()["results"]
            ]

        assert ids(status="assigned") == [assigned.pk]
        assert ids(status="assigned,pending,bogus").__len__() == 2
        assert ids(rider=rider.pk) == [assigned.pk]
        assert ids(search="farhana") == [assigned.pk]
        assert ids(search=assigned.tracking_code.lower()) == [assigned.pk]
        assert len(ids(dropoff_zone=gulshan.pk)) == 1

    def test_list_query_count_does_not_grow_with_rows(
        self, auth_client, viewer, org_a, make_rider, make_shipment, django_assert_max_num_queries
    ):
        rider = make_rider(org_a)
        for _ in range(20):
            make_shipment(org_a, rider=rider)
        client = auth_client(viewer)
        # Auth user lookup, count, page of rows with zones and rider joined.
        with django_assert_max_num_queries(4):
            response = client.get(reverse("shipment-list"))
        assert response.json()["count"] == 20

    def test_rider_list_query_count_does_not_grow_with_rows(
        self, auth_client, viewer, org_a, make_rider, django_assert_max_num_queries
    ):
        for _ in range(15):
            make_rider(org_a)
        with django_assert_max_num_queries(4):
            auth_client(viewer).get(reverse("rider-list"))

    def test_zone_list_has_no_tenant_data(self, auth_client, viewer):
        assert Zone.objects.count() == len(auth_client(viewer).get(reverse("zone-list")).json())


def test_clients_can_request_larger_pages_up_to_a_cap(auth_client, org_a, make_user, make_rider):
    viewer = make_user(org_a, role=Role.VIEWER)
    for _ in range(30):
        make_rider(org_a)
    client = auth_client(viewer)
    assert len(client.get(reverse("rider-list"), {"page_size": 100}).json()["results"]) == 30
    assert len(client.get(reverse("rider-list")).json()["results"]) == 25
    for _ in range(80):
        make_rider(org_a)
    assert len(client.get(reverse("rider-list"), {"page_size": 500}).json()["results"]) == 100
