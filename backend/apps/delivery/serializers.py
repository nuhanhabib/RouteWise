import re
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.utils import timezone
from rest_framework import serializers

from .models import (
    AttemptOutcome,
    DeliveryAttempt,
    FailureReason,
    Rider,
    Shipment,
    VehicleType,
    Zone,
)

MAX_PROMISE_AHEAD = timedelta(days=14)


def normalize_bd_phone(value: str) -> str:
    """Store every number in the local 11-digit form, for example 01712345678."""
    digits = re.sub(r"[\s-]", "", value)
    digits = digits.removeprefix("+")
    if digits.startswith("88"):
        digits = digits[2:]
    if not re.fullmatch(r"01[3-9]\d{8}", digits):
        raise serializers.ValidationError(
            "Enter a Bangladeshi mobile number, for example 01712345678."
        )
    return digits


class ZoneSerializer(serializers.ModelSerializer[Zone]):
    class Meta:
        model = Zone
        fields = ["id", "name", "slug", "latitude", "longitude"]
        read_only_fields = fields


class ZoneRefSerializer(serializers.ModelSerializer[Zone]):
    class Meta:
        model = Zone
        fields = ["id", "name"]
        read_only_fields = fields


class RiderRefSerializer(serializers.ModelSerializer[Rider]):
    class Meta:
        model = Rider
        fields = ["id", "full_name"]
        read_only_fields = fields


class RiderSerializer(serializers.ModelSerializer[Rider]):
    home_zone = ZoneRefSerializer(read_only=True)
    active_load = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Rider
        fields = [
            "id",
            "full_name",
            "phone",
            "vehicle_type",
            "home_zone",
            "max_active_shipments",
            "active_load",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields


class RiderWriteSerializer(serializers.Serializer[None]):
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=20)
    vehicle_type = serializers.ChoiceField(choices=VehicleType.choices)
    home_zone = serializers.PrimaryKeyRelatedField(queryset=Zone.objects.all())
    max_active_shipments = serializers.IntegerField(min_value=1, max_value=60, required=False)
    is_active = serializers.BooleanField(required=False)

    def __init__(
        self, *args: Any, organization_id: int, rider_id: int | None = None, **kwargs: Any
    ):
        super().__init__(*args, **kwargs)
        self.organization_id = organization_id
        self.rider_id = rider_id

    def validate_full_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the rider's name.")
        return value

    def validate_phone(self, value: str) -> str:
        phone = normalize_bd_phone(value)
        clash = Rider.objects.filter(organization_id=self.organization_id, phone=phone)
        if self.rider_id is not None:
            clash = clash.exclude(pk=self.rider_id)
        if clash.exists():
            raise serializers.ValidationError("Another rider already uses this number.")
        return phone


class AttemptSerializer(serializers.ModelSerializer[DeliveryAttempt]):
    rider = RiderRefSerializer(read_only=True)
    outcome_label = serializers.CharField(source="get_outcome_display", read_only=True)
    failure_reason_label = serializers.CharField(
        source="get_failure_reason_display", read_only=True
    )

    class Meta:
        model = DeliveryAttempt
        fields = [
            "id",
            "rider",
            "attempted_at",
            "outcome",
            "outcome_label",
            "failure_reason",
            "failure_reason_label",
            "notes",
        ]
        read_only_fields = fields


class ShipmentListSerializer(serializers.ModelSerializer[Shipment]):
    """Expects ``risks`` in the context: a dict of shipment ID to risk data."""

    pickup_zone = ZoneRefSerializer(read_only=True)
    dropoff_zone = ZoneRefSerializer(read_only=True)
    rider = RiderRefSerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    is_late = serializers.BooleanField(read_only=True)
    risk = serializers.SerializerMethodField()

    class Meta:
        model = Shipment
        fields = [
            "id",
            "tracking_code",
            "recipient_name",
            "pickup_zone",
            "dropoff_zone",
            "distance_km",
            "promised_by",
            "status",
            "status_label",
            "rider",
            "delivered_at",
            "is_late",
            "risk",
            "created_at",
        ]
        read_only_fields = fields

    def get_risk(self, shipment: Shipment) -> dict[str, Any] | None:
        """Risk score for shipments still in progress; null once delivered or cancelled."""
        risks: dict[int, dict[str, Any]] = self.context.get("risks", {})
        return risks.get(shipment.pk)


class ShipmentDetailSerializer(ShipmentListSerializer):
    attempts = AttemptSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email", read_only=True, default=None
    )

    class Meta(ShipmentListSerializer.Meta):
        fields = [
            *ShipmentListSerializer.Meta.fields,
            "recipient_phone",
            "delivery_address",
            "weight_kg",
            "assigned_at",
            "created_by_email",
            "attempts",
        ]
        read_only_fields = fields


class ShipmentCreateSerializer(serializers.Serializer[None]):
    recipient_name = serializers.CharField(max_length=150)
    recipient_phone = serializers.CharField(max_length=20)
    delivery_address = serializers.CharField(max_length=300)
    pickup_zone = serializers.PrimaryKeyRelatedField(queryset=Zone.objects.all())
    dropoff_zone = serializers.PrimaryKeyRelatedField(queryset=Zone.objects.all())
    distance_km = serializers.DecimalField(
        max_digits=5,
        decimal_places=1,
        min_value=Decimal("0.1"),
        max_value=Decimal("150"),
        required=False,
    )
    weight_kg = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.01"),
        max_value=Decimal("500"),
        required=False,
    )
    promised_by = serializers.DateTimeField()

    def validate_recipient_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the recipient's name.")
        return value

    def validate_delivery_address(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter the delivery address.")
        return value

    def validate_recipient_phone(self, value: str) -> str:
        return normalize_bd_phone(value)

    def validate_promised_by(self, value: Any) -> Any:
        now = timezone.now()
        if value <= now:
            raise serializers.ValidationError("The promised time must be in the future.")
        if value > now + MAX_PROMISE_AHEAD:
            raise serializers.ValidationError("The promised time must be within 14 days.")
        return value


class AssignRiderSerializer(serializers.Serializer[None]):
    rider = serializers.PrimaryKeyRelatedField(queryset=Rider.objects.none())

    def __init__(self, *args: Any, organization_id: int, **kwargs: Any):
        super().__init__(*args, **kwargs)
        # Only this organization's riders are valid choices; any other ID reads as
        # "does not exist", so the response reveals nothing about other tenants.
        rider_field = self.fields["rider"]
        rider_field.queryset = Rider.objects.filter(organization_id=organization_id)  # type: ignore[attr-defined]


class AttemptCreateSerializer(serializers.Serializer[None]):
    outcome = serializers.ChoiceField(choices=AttemptOutcome.choices)
    failure_reason = serializers.ChoiceField(
        choices=FailureReason.choices, required=False, allow_blank=True
    )
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)
    attempted_at = serializers.DateTimeField(required=False)
