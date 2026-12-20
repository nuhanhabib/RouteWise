from typing import Any

from django.db.models import Prefetch, Q, QuerySet
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from apps.assignment import services as assignment
from apps.assignment.serializers import AssignSerializer, serialize_ranking
from apps.core.mixins import OrganizationScopedMixin, organization_id_of
from apps.core.permissions import IsOrganizationMember, ReadOnlyOrDispatcher, current_member
from apps.risk import services as risk

from . import services
from .models import DeliveryAttempt, Rider, Shipment, ShipmentStatus, Zone
from .serializers import (
    AttemptCreateSerializer,
    AttemptSerializer,
    RiderSerializer,
    RiderWriteSerializer,
    ShipmentCreateSerializer,
    ShipmentDetailSerializer,
    ShipmentListSerializer,
    ZoneSerializer,
)

SHIPMENT_ORDERINGS = {"created_at", "-created_at", "promised_by", "-promised_by"}


class ZoneViewSet(viewsets.ReadOnlyModelViewSet[Zone]):
    """Dhaka delivery zones. Shared reference data, readable by every member."""

    queryset = Zone.objects.all()
    serializer_class = ZoneSerializer
    permission_classes = [IsOrganizationMember]
    pagination_class = None


class RiderViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet[Rider],
):
    """Every member can see riders; dispatchers and admins can add and edit them.

    Riders are deactivated rather than deleted so their delivery history stays intact.
    """

    serializer_class = RiderSerializer
    permission_classes = [ReadOnlyOrDispatcher]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> QuerySet[Any]:
        organization_id = organization_id_of(self.request.user)
        queryset = services.riders_with_load(organization_id).select_related("home_zone")
        params = self.request.query_params
        if params.get("active") in ("true", "false"):
            queryset = queryset.filter(is_active=params["active"] == "true")
        if search := params.get("search", "").strip():
            queryset = queryset.filter(Q(full_name__icontains=search) | Q(phone__contains=search))
        return queryset

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        actor = current_member(request)
        serializer = RiderWriteSerializer(
            data=request.data, organization_id=organization_id_of(actor)
        )
        serializer.is_valid(raise_exception=True)
        rider = services.create_rider(
            organization=actor.organization,  # type: ignore[arg-type]
            actor=actor,
            request=request._request,
            **serializer.validated_data,
        )
        return Response(self._read(rider.pk), status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        rider = self.get_object()
        serializer = RiderWriteSerializer(
            data=request.data,
            partial=True,
            organization_id=rider.organization_id,
            rider_id=rider.pk,
        )
        serializer.is_valid(raise_exception=True)
        services.update_rider(
            rider=rider,
            actor=current_member(request),
            request=request._request,
            **serializer.validated_data,
        )
        return Response(self._read(rider.pk))

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        if not kwargs.get("partial"):
            return Response(
                {"detail": "Use PATCH to update a rider."},
                status=status.HTTP_405_METHOD_NOT_ALLOWED,
            )
        return self.partial_update(request, *args, **kwargs)

    def _read(self, pk: int) -> dict[str, Any]:
        return dict(RiderSerializer(self.get_queryset().get(pk=pk)).data)


class ShipmentViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet[Shipment],
):
    """Shipments and their lifecycle. Viewers read; dispatchers and admins act."""

    queryset = Shipment.objects.select_related("pickup_zone", "dropoff_zone", "rider")
    permission_classes = [ReadOnlyOrDispatcher]

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        if self.action == "list":
            return ShipmentListSerializer
        return ShipmentDetailSerializer

    def get_queryset(self) -> QuerySet[Any]:
        queryset = super().get_queryset()
        if self.action == "list":
            return self._filter(queryset)
        if self.action == "recommendations":
            return queryset  # Zones are already joined; attempts are not needed.
        return self._with_detail_relations(queryset)

    @staticmethod
    def _with_detail_relations(queryset: QuerySet[Any]) -> QuerySet[Any]:
        return queryset.select_related("created_by").prefetch_related(
            Prefetch("attempts", queryset=DeliveryAttempt.objects.select_related("rider"))
        )

    def _filter(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        params = self.request.query_params
        if statuses := [s for s in params.get("status", "").split(",") if s]:
            queryset = queryset.filter(status__in=set(statuses) & set(ShipmentStatus.values))
        if (zone := params.get("dropoff_zone", "")).isdigit():
            queryset = queryset.filter(dropoff_zone_id=int(zone))
        if (rider := params.get("rider", "")).isdigit():
            queryset = queryset.filter(rider_id=int(rider))
        if search := params.get("search", "").strip():
            queryset = queryset.filter(
                Q(tracking_code__iexact=search) | Q(recipient_name__icontains=search)
            )
        if (ordering := params.get("ordering", "")) in SHIPMENT_ORDERINGS:
            queryset = queryset.order_by(ordering, "-id")
        return queryset

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        page = self.paginate_queryset(self.filter_queryset(self.get_queryset()))
        if page is None:  # Pagination is always configured; keep mypy and DRF happy.
            page = list(self.get_queryset())
        risks = {pk: risk.summary(a) for pk, a in risk.assess_shipments(page).items()}
        serializer = ShipmentListSerializer(page, many=True, context={"risks": risks})
        return self.get_paginated_response(serializer.data)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(self._serialize_detail(self.get_object()))

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = ShipmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        actor = current_member(request)
        shipment = services.create_shipment(
            organization=actor.organization,  # type: ignore[arg-type]
            actor=actor,
            request=request._request,
            **serializer.validated_data,
        )
        return Response(self._detail(shipment.pk), status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def recommendations(self, request: Request, pk: str | None = None) -> Response:
        """Active riders ranked for this shipment, best first, with the reasons."""
        ranking = assignment.recommend(self.get_object())
        return Response(serialize_ranking(ranking))

    @action(detail=True, methods=["post"])
    def assign(self, request: Request, pk: str | None = None) -> Response:
        """Assign a rider. Choosing anyone but the top recommendation needs a reason."""
        shipment = self.get_object()
        serializer = AssignSerializer(data=request.data, organization_id=shipment.organization_id)
        serializer.is_valid(raise_exception=True)
        assignment.assign(
            shipment=shipment,
            actor=current_member(request),
            request=request._request,
            **serializer.validated_data,
        )
        return Response(self._detail(shipment.pk))

    @action(detail=True, methods=["post"])
    def start(self, request: Request, pk: str | None = None) -> Response:
        shipment = self.get_object()
        services.start_delivery(
            shipment=shipment, actor=current_member(request), request=request._request
        )
        return Response(self._detail(shipment.pk))

    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        shipment = self.get_object()
        services.cancel_shipment(
            shipment=shipment, actor=current_member(request), request=request._request
        )
        return Response(self._detail(shipment.pk))

    @action(detail=True, methods=["post"])
    def attempts(self, request: Request, pk: str | None = None) -> Response:
        shipment = self.get_object()
        serializer = AttemptCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attempt = services.record_attempt(
            shipment=shipment,
            actor=current_member(request),
            request=request._request,
            **serializer.validated_data,
        )
        return Response(AttemptSerializer(attempt).data, status=status.HTTP_201_CREATED)

    def _detail(self, pk: int) -> dict[str, Any]:
        """Re-read a shipment after a change, with everything the detail view shows."""
        shipment = self._with_detail_relations(super().get_queryset()).get(pk=pk)
        return self._serialize_detail(shipment)

    @staticmethod
    def _serialize_detail(shipment: Shipment) -> dict[str, Any]:
        risks = {pk: risk.detail(a) for pk, a in risk.assess_shipments([shipment]).items()}
        return dict(ShipmentDetailSerializer(shipment, context={"risks": risks}).data)
