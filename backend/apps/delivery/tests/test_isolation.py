"""Riders, shipments and delivery attempts never cross organization boundaries."""

import pytest
from django.urls import reverse

from apps.accounts.models import Role
from apps.delivery.models import Rider, Shipment, ShipmentStatus

pytestmark = pytest.mark.django_db


@pytest.fixture
def dispatcher_a(org_a, make_user):
    return make_user(org_a, role=Role.DISPATCHER)


@pytest.fixture
def rider_b(org_b, make_rider):
    return make_rider(org_b, full_name="Other Company Rider")


@pytest.fixture
def shipment_b(org_b, make_shipment, rider_b):
    return make_shipment(org_b, rider=rider_b, status=ShipmentStatus.OUT_FOR_DELIVERY)


def test_rider_list_excludes_other_organizations(
    auth_client, dispatcher_a, org_a, make_rider, rider_b
):
    own = make_rider(org_a)
    rows = auth_client(dispatcher_a).get(reverse("rider-list")).json()["results"]
    assert [row["id"] for row in rows] == [own.pk]


def test_cannot_read_or_edit_another_organizations_rider(auth_client, dispatcher_a, rider_b):
    client = auth_client(dispatcher_a)
    assert client.get(reverse("rider-detail", args=[rider_b.pk])).status_code == 404
    response = client.patch(
        reverse("rider-detail", args=[rider_b.pk]), {"is_active": False}, format="json"
    )
    assert response.status_code == 404
    assert Rider.objects.get(pk=rider_b.pk).is_active


def test_shipment_list_excludes_other_organizations(
    auth_client, dispatcher_a, org_a, make_shipment, shipment_b
):
    own = make_shipment(org_a)
    rows = auth_client(dispatcher_a).get(reverse("shipment-list")).json()["results"]
    assert [row["id"] for row in rows] == [own.pk]


def test_filtering_by_another_organizations_rider_returns_nothing(
    auth_client, dispatcher_a, rider_b, shipment_b
):
    rows = (
        auth_client(dispatcher_a)
        .get(reverse("shipment-list"), {"rider": rider_b.pk})
        .json()["results"]
    )
    assert rows == []


@pytest.mark.parametrize("action", ["assign", "start", "cancel", "attempts"])
def test_cannot_act_on_another_organizations_shipment(
    action, auth_client, dispatcher_a, shipment_b, rider_b
):
    client = auth_client(dispatcher_a)
    payload = {"rider": rider_b.pk, "outcome": "delivered"}
    response = client.post(
        reverse(f"shipment-{action}", args=[shipment_b.pk]), payload, format="json"
    )
    assert response.status_code == 404
    shipment_b.refresh_from_db()
    assert shipment_b.status == ShipmentStatus.OUT_FOR_DELIVERY
    assert not shipment_b.attempts.exists()


def test_cannot_read_another_organizations_shipment_or_its_attempts(
    auth_client, dispatcher_a, shipment_b
):
    assert (
        auth_client(dispatcher_a).get(reverse("shipment-detail", args=[shipment_b.pk])).status_code
        == 404
    )


def test_cannot_assign_another_organizations_rider(
    auth_client, dispatcher_a, org_a, make_shipment, rider_b
):
    shipment = make_shipment(org_a)
    response = auth_client(dispatcher_a).post(
        reverse("shipment-assign", args=[shipment.pk]), {"rider": rider_b.pk}, format="json"
    )
    assert response.status_code == 400
    assert "rider" in response.json()
    assert "Other Company" not in str(response.json())
    shipment.refresh_from_db()
    assert shipment.rider_id is None


def test_organization_in_payload_is_ignored(auth_client, dispatcher_a, org_b, gulshan, dhanmondi):
    from apps.delivery.tests.test_api import shipment_payload

    response = auth_client(dispatcher_a).post(
        reverse("shipment-list"),
        shipment_payload(gulshan, dhanmondi, organization=org_b.pk),
        format="json",
    )
    assert (
        Shipment.objects.get(pk=response.json()["id"]).organization_id
        == dispatcher_a.organization_id
    )


def test_same_phone_may_exist_in_two_organizations(auth_client, dispatcher_a, rider_b, gulshan):
    response = auth_client(dispatcher_a).post(
        reverse("rider-list"),
        {
            "full_name": "A",
            "phone": rider_b.phone,
            "vehicle_type": "bicycle",
            "home_zone": gulshan.pk,
        },
        format="json",
    )
    assert response.status_code == 201
