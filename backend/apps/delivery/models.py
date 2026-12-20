from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

# Bangladeshi mobile numbers: optional +88 country code, then 01, an operator digit 3-9,
# and eight more digits.
bd_phone_validator = RegexValidator(
    regex=r"^(\+?88)?01[3-9]\d{8}$",
    message="Enter a Bangladeshi mobile number, for example 01712345678.",
)


class Zone(models.Model):
    """A delivery area in Dhaka.

    Zones are shared reference data rather than tenant data: Gulshan is the same place
    for every courier company. Organizations cannot create or edit them through the API.
    """

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    latitude = models.DecimalField(max_digits=8, decimal_places=5)
    longitude = models.DecimalField(max_digits=8, decimal_places=5)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class VehicleType(models.TextChoices):
    BICYCLE = "bicycle", "Bicycle"
    MOTORBIKE = "motorbike", "Motorbike"
    VAN = "van", "Van"


class Rider(models.Model):
    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="riders"
    )
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=16, validators=[bd_phone_validator])
    vehicle_type = models.CharField(
        max_length=20, choices=VehicleType.choices, default=VehicleType.MOTORBIKE
    )
    home_zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="+")
    max_active_shipments = models.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(1), MaxValueValidator(60)]
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "phone"], name="rider_phone_unique_per_org"
            ),
        ]
        indexes = [models.Index(fields=["organization", "is_active"])]

    def __str__(self) -> str:
        return self.full_name


class ShipmentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ASSIGNED = "assigned", "Assigned"
    OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
    DELIVERED = "delivered", "Delivered"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


# Shipments still on a rider's plate; used for load and availability.
ACTIVE_STATUSES = (ShipmentStatus.ASSIGNED, ShipmentStatus.OUT_FOR_DELIVERY)
FINAL_STATUSES = (ShipmentStatus.DELIVERED, ShipmentStatus.CANCELLED)


class Shipment(models.Model):
    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="shipments"
    )
    tracking_code = models.CharField(max_length=20)
    recipient_name = models.CharField(max_length=150)
    recipient_phone = models.CharField(max_length=16, validators=[bd_phone_validator])
    delivery_address = models.CharField(max_length=300)
    pickup_zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="+")
    dropoff_zone = models.ForeignKey(Zone, on_delete=models.PROTECT, related_name="+")
    distance_km = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("0.1")), MaxValueValidator(Decimal("150"))],
    )
    weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("1.00"),
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("500"))],
    )
    promised_by = models.DateTimeField()
    status = models.CharField(
        max_length=20, choices=ShipmentStatus.choices, default=ShipmentStatus.PENDING
    )
    rider = models.ForeignKey(
        Rider, on_delete=models.PROTECT, null=True, blank=True, related_name="shipments"
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "tracking_code"], name="tracking_code_unique_per_org"
            ),
            models.CheckConstraint(
                condition=Q(rider__isnull=False)
                | Q(status__in=[ShipmentStatus.PENDING, ShipmentStatus.CANCELLED]),
                name="assigned_shipments_have_rider",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["organization", "dropoff_zone"]),
            models.Index(fields=["rider", "status"]),
            # Analytics scan delivered shipments by delivery time, exports by promise time.
            models.Index(fields=["organization", "status", "delivered_at"]),
            models.Index(fields=["organization", "promised_by"]),
        ]

    def __str__(self) -> str:
        return self.tracking_code

    @property
    def is_late(self) -> bool:
        if self.delivered_at is None:
            return False
        return self.delivered_at > self.promised_by


class AttemptOutcome(models.TextChoices):
    DELIVERED = "delivered", "Delivered"
    FAILED = "failed", "Failed"


class FailureReason(models.TextChoices):
    RECIPIENT_UNAVAILABLE = "recipient_unavailable", "Recipient unavailable"
    WRONG_ADDRESS = "wrong_address", "Wrong or incomplete address"
    TRAFFIC = "traffic", "Traffic congestion"
    VEHICLE_ISSUE = "vehicle_issue", "Vehicle breakdown"
    WEATHER = "weather", "Weather or waterlogging"
    REFUSED = "refused", "Recipient refused"
    OTHER = "other", "Other"


class DeliveryAttempt(models.Model):
    # Copied from the shipment so attempts can be scoped and aggregated per
    # organization without a join.
    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="+"
    )
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="attempts")
    rider = models.ForeignKey(Rider, on_delete=models.PROTECT, related_name="attempts")
    attempted_at = models.DateTimeField()
    outcome = models.CharField(max_length=20, choices=AttemptOutcome.choices)
    failure_reason = models.CharField(max_length=30, choices=FailureReason.choices, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["attempted_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(outcome=AttemptOutcome.DELIVERED, failure_reason="")
                | (Q(outcome=AttemptOutcome.FAILED) & ~Q(failure_reason="")),
                name="failed_attempts_have_reason",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "attempted_at"]),
            models.Index(fields=["rider", "attempted_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.shipment_id} {self.outcome} at {self.attempted_at:%Y-%m-%d %H:%M}"
