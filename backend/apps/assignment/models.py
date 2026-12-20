from django.conf import settings
from django.db import models


class OverrideReason(models.TextChoices):
    KNOWS_AREA = "knows_area", "Rider knows the area or customer"
    RIDER_NEARBY = "rider_nearby", "Rider is already nearby"
    CUSTOMER_REQUEST = "customer_request", "Customer or merchant request"
    BALANCE_WORKLOAD = "balance_workload", "Balancing workload"
    VEHICLE_FIT = "vehicle_fit", "Vehicle suits the parcel"
    OTHER = "other", "Other"


class AssignmentDecision(models.Model):
    """Every rider assignment, with what the system recommended at that moment.

    Keeping accepted recommendations as well as overrides makes it possible to measure
    how often dispatchers disagree with the ranking, and whether overridden shipments
    end up later or earlier than recommended ones.
    """

    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="+"
    )
    shipment = models.ForeignKey(
        "delivery.Shipment", on_delete=models.CASCADE, related_name="assignment_decisions"
    )
    chosen_rider = models.ForeignKey("delivery.Rider", on_delete=models.PROTECT, related_name="+")
    recommended_rider = models.ForeignKey(
        "delivery.Rider", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    chosen_rank = models.PositiveSmallIntegerField(null=True, blank=True)
    chosen_score = models.PositiveSmallIntegerField(null=True, blank=True)
    recommended_score = models.PositiveSmallIntegerField(null=True, blank=True)
    is_override = models.BooleanField(default=False)
    override_reason = models.CharField(max_length=30, choices=OverrideReason.choices, blank=True)
    override_note = models.CharField(max_length=300, blank=True)
    ranking_snapshot = models.JSONField(default=list, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["organization", "is_override"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_override=False, override_reason="")
                | (models.Q(is_override=True) & ~models.Q(override_reason="")),
                name="overrides_have_a_reason",
            ),
        ]

    def __str__(self) -> str:
        kind = "override" if self.is_override else "accepted"
        return f"{self.shipment_id} {kind} -> rider {self.chosen_rider_id}"
