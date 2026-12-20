from typing import Any

from django.db.models import QuerySet
from rest_framework import mixins, status, viewsets
from rest_framework.generics import RetrieveAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.mixins import OrganizationScopedMixin, organization_id_of
from apps.core.permissions import IsAdmin, current_member

from ..models import Organization, User
from ..serializers import (
    MemberCreateSerializer,
    MemberUpdateSerializer,
    OrganizationSerializer,
    UserSerializer,
)
from ..services import create_member, update_member


class CurrentOrganizationView(RetrieveAPIView[Organization]):
    serializer_class = OrganizationSerializer

    def get_object(self) -> Organization:
        return Organization.objects.get(pk=organization_id_of(self.request.user))


class MemberViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet[User],
):
    """Admins manage the people in their organization.

    There is no delete: deactivating keeps the audit history intact and can be undone.
    """

    queryset = User.objects.select_related("organization")
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> QuerySet[Any]:
        queryset = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            queryset = queryset.filter(role=role)
        return queryset

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = MemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        actor = current_member(request)
        user = create_member(
            organization=actor.organization,  # type: ignore[arg-type]
            actor=actor,
            request=request._request,
            **serializer.validated_data,
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = MemberUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = update_member(
            user=target,
            actor=current_member(request),
            request=request._request,
            **serializer.validated_data,
        )
        user.refresh_from_db()
        return Response(UserSerializer(user).data)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not kwargs.get("partial"):
            return Response(
                {"detail": "Use PATCH to update a member."},
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        return self.partial_update(request, *args, **kwargs)
