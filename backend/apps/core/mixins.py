from typing import Any

from django.db.models import QuerySet
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import GenericAPIView
from rest_framework.serializers import BaseSerializer


def organization_id_of(user: object) -> int:
    """Return the organization of an authenticated member, failing closed otherwise."""
    organization_id = getattr(user, "organization_id", None)
    if organization_id is None:
        # Permission classes should already have rejected this request; this guards
        # against a view that forgot them.
        raise PermissionDenied("Request has no organization context.")
    return int(organization_id)


class OrganizationScopedMixin(GenericAPIView[Any]):
    """Confine a view's queryset to the requesting user's organization.

    Every view that exposes tenant data must use this mixin. Objects from another
    organization are filtered out before lookup, so requesting one by ID returns 404
    rather than 403 and does not reveal that the object exists.
    """

    organization_field = "organization"

    def get_queryset(self) -> QuerySet[Any]:
        queryset = super().get_queryset()
        organization_id = organization_id_of(self.request.user)
        return queryset.filter(**{f"{self.organization_field}_id": organization_id})

    def perform_create(self, serializer: BaseSerializer[Any]) -> None:
        organization_id = organization_id_of(self.request.user)
        serializer.save(**{f"{self.organization_field}_id": organization_id})
