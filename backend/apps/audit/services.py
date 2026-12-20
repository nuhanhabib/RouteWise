from typing import TYPE_CHECKING, Any

from django.db import models
from django.http import HttpRequest

from apps.core.network import client_ip

from .models import AuditAction, AuditLog

if TYPE_CHECKING:
    from apps.accounts.models import Organization, User


def record_event(
    *,
    organization: "Organization",
    action: AuditAction,
    actor: "User | None" = None,
    target: models.Model | None = None,
    changes: dict[str, Any] | None = None,
    request: HttpRequest | None = None,
) -> AuditLog:
    """Append an entry to the organization's audit log.

    Call this inside the same transaction as the change it describes, so a rolled-back
    change never leaves a misleading log entry behind.
    """
    target_fields = {}
    if target is not None:
        target_fields = {
            "target_type": target._meta.model_name or "",
            "target_id": str(target.pk),
            "target_label": str(target)[:200],
        }
    return AuditLog.objects.create(
        organization=organization,
        actor=actor,
        actor_email=actor.email if actor else "",
        action=action,
        **target_fields,
        changes=changes or {},
        ip_address=client_ip(request) if request is not None else None,
    )
