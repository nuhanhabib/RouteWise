from typing import Any

from django.db.models import QuerySet
from rest_framework import viewsets

from apps.core.mixins import OrganizationScopedMixin
from apps.core.permissions import IsAdmin

from .models import AuditAction, AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet[AuditLog]):
    """Admins can browse their organization's audit trail. Nothing here is writable."""

    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self) -> QuerySet[Any]:
        queryset = super().get_queryset()
        action = self.request.query_params.get("action")
        if action in AuditAction.values:
            queryset = queryset.filter(action=action)
        return queryset
