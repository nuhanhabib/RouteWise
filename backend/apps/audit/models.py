from typing import Any

from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    LOGIN = "auth.login", "Signed in"
    USER_CREATED = "user.created", "User created"
    USER_UPDATED = "user.updated", "User updated"
    USER_ROLE_CHANGED = "user.role_changed", "Role changed"
    USER_DEACTIVATED = "user.deactivated", "User deactivated"
    USER_REACTIVATED = "user.reactivated", "User reactivated"
    RIDER_CREATED = "rider.created", "Rider created"
    RIDER_UPDATED = "rider.updated", "Rider updated"
    SHIPMENT_CREATED = "shipment.created", "Shipment created"
    SHIPMENT_ASSIGNED = "shipment.assigned", "Rider assigned"
    ASSIGNMENT_OVERRIDDEN = "shipment.assignment_overridden", "Recommendation overridden"
    SHIPMENT_STATUS_CHANGED = "shipment.status_changed", "Shipment status changed"
    SHIPMENT_ATTEMPT_RECORDED = "shipment.attempt_recorded", "Delivery attempt recorded"


class AuditLog(models.Model):
    """An append-only record of an important action inside an organization.

    The actor's email is copied onto the row so the history stays readable even if the
    account is later removed.
    """

    organization = models.ForeignKey(
        "accounts.Organization", on_delete=models.PROTECT, related_name="audit_logs"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    actor_email = models.EmailField(blank=True)
    action = models.CharField(max_length=50, choices=AuditAction.choices)
    target_type = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_label = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["organization", "action", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} by {self.actor_email or 'system'}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            raise ValueError("Audit log entries are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ValueError("Audit log entries cannot be deleted.")
