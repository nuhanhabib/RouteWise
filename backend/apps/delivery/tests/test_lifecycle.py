"""Shipment state machine rules, exercised through the service layer."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Role
from apps.audit.models import AuditAction, AuditLog
from apps.delivery import services
from apps.delivery.models import AttemptOutcome, FailureReason, ShipmentStatus

pytestmark = pytest.mark.django_db


@pytest.fixture
def dispatcher(org_a, make_user):
    return make_user(org_a, role=Role.DISPATCHER)


def _assign(shipment, rider, actor):
    return services.assign_rider(shipment=shipment, rider=rider, actor=actor, request=None)


def test_full_happy_path(org_a, dispatcher, make_rider, make_shipment):
    rider = make_rider(org_a)
    shipment = make_shipment(org_a)

    shipment = _assign(shipment, rider, dispatcher)
    assert shipment.status == ShipmentStatus.ASSIGNED
    assert shipment.assigned_at is not None

    shipment = services.start_delivery(shipment=shipment, actor=dispatcher, request=None)
    assert shipment.status == ShipmentStatus.OUT_FOR_DELIVERY

    attempt = services.record_attempt(
        shipment=shipment, outcome=AttemptOutcome.DELIVERED, actor=dispatcher, request=None
    )
    shipment.refresh_from_db()
    assert shipment.status == ShipmentStatus.DELIVERED
    assert shipment.delivered_at == attempt.attempted_at
    assert attempt.rider == rider

    actions = list(AuditLog.objects.values_list("action", flat=True).order_by("id"))
    assert actions == [
        AuditAction.SHIPMENT_ASSIGNED,
        AuditAction.SHIPMENT_STATUS_CHANGED,
        AuditAction.SHIPMENT_ATTEMPT_RECORDED,
        AuditAction.SHIPMENT_STATUS_CHANGED,
    ]


def test_failed_attempt_requires_a_reason(org_a, dispatcher, make_rider, make_shipment):
    shipment = make_shipment(org_a, rider=make_rider(org_a), status=ShipmentStatus.OUT_FOR_DELIVERY)
    with pytest.raises(ValidationError):
        services.record_attempt(
            shipment=shipment, outcome=AttemptOutcome.FAILED, actor=dispatcher, request=None
        )


def test_failed_shipment_can_be_reassigned(org_a, dispatcher, make_rider, make_shipment):
    first, second = make_rider(org_a), make_rider(org_a)
    shipment = make_shipment(org_a, rider=first, status=ShipmentStatus.OUT_FOR_DELIVERY)
    services.record_attempt(
        shipment=shipment,
        outcome=AttemptOutcome.FAILED,
        failure_reason=FailureReason.TRAFFIC,
        actor=dispatcher,
        request=None,
    )
    shipment.refresh_from_db()
    assert shipment.status == ShipmentStatus.FAILED

    shipment = _assign(shipment, second, dispatcher)
    assert shipment.status == ShipmentStatus.ASSIGNED
    entry = AuditLog.objects.filter(action=AuditAction.SHIPMENT_ASSIGNED).latest("id")
    assert entry.changes["rider"] == {"from": first.full_name, "to": second.full_name}


@pytest.mark.parametrize(
    ("status", "operation"),
    [
        (ShipmentStatus.PENDING, "start"),
        (ShipmentStatus.PENDING, "attempt"),
        (ShipmentStatus.DELIVERED, "assign"),
        (ShipmentStatus.DELIVERED, "cancel"),
        (ShipmentStatus.CANCELLED, "assign"),
        (ShipmentStatus.OUT_FOR_DELIVERY, "cancel"),
        (ShipmentStatus.OUT_FOR_DELIVERY, "assign"),
    ],
)
def test_invalid_transitions_are_rejected(
    status, operation, org_a, dispatcher, make_rider, make_shipment
):
    rider = make_rider(org_a)
    needs_rider = status not in (ShipmentStatus.PENDING, ShipmentStatus.CANCELLED)
    shipment = make_shipment(org_a, status=status, rider=rider if needs_rider else None)
    calls = {
        "start": lambda: services.start_delivery(shipment=shipment, actor=dispatcher, request=None),
        "attempt": lambda: services.record_attempt(
            shipment=shipment, outcome=AttemptOutcome.DELIVERED, actor=dispatcher, request=None
        ),
        "assign": lambda: _assign(shipment, rider, dispatcher),
        "cancel": lambda: services.cancel_shipment(
            shipment=shipment, actor=dispatcher, request=None
        ),
    }
    with pytest.raises(services.InvalidTransition):
        calls[operation]()
    shipment.refresh_from_db()
    assert shipment.status == status


def test_rider_at_capacity_cannot_take_more(org_a, dispatcher, make_rider, make_shipment):
    rider = make_rider(org_a, max_active_shipments=1)
    make_shipment(org_a, rider=rider)
    with pytest.raises(ValidationError, match="capacity"):
        _assign(make_shipment(org_a), rider, dispatcher)


def test_delivered_shipments_do_not_count_toward_load(org_a, dispatcher, make_rider, make_shipment):
    rider = make_rider(org_a, max_active_shipments=1)
    make_shipment(org_a, rider=rider, status=ShipmentStatus.DELIVERED)
    assert _assign(make_shipment(org_a), rider, dispatcher).status == ShipmentStatus.ASSIGNED


def test_inactive_rider_cannot_be_assigned(org_a, dispatcher, make_rider, make_shipment):
    with pytest.raises(ValidationError, match="inactive"):
        _assign(make_shipment(org_a), make_rider(org_a, is_active=False), dispatcher)


def test_attempt_cannot_be_in_the_future(org_a, dispatcher, make_rider, make_shipment):
    shipment = make_shipment(org_a, rider=make_rider(org_a), status=ShipmentStatus.OUT_FOR_DELIVERY)
    with pytest.raises(ValidationError):
        services.record_attempt(
            shipment=shipment,
            outcome=AttemptOutcome.DELIVERED,
            attempted_at=timezone.now() + timedelta(hours=1),
            actor=dispatcher,
            request=None,
        )


def test_late_delivery_is_flagged(org_a, make_rider, make_shipment):
    now = timezone.now()
    shipment = make_shipment(
        org_a,
        rider=make_rider(org_a),
        status=ShipmentStatus.DELIVERED,
        promised_by=now - timedelta(hours=1),
        delivered_at=now,
    )
    assert shipment.is_late


def test_tracking_codes_avoid_ambiguous_characters():
    for _ in range(200):
        code = services.new_tracking_code()
        assert code.startswith("RW-") and len(code) == 11
        assert not set(code[3:]) & set("0O1I")
