from datetime import date, timedelta
from typing import Any

from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.core.mixins import organization_id_of

from . import export, services

DEFAULT_DAYS = 30
MAX_DAYS = 366


class PeriodSerializer(serializers.Serializer[None]):
    """``from`` and ``to`` as YYYY-MM-DD in Dhaka time, both inclusive. Defaults to 30 days."""

    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        today = timezone.localdate()
        end: date = attrs.get("end") or today
        start: date = attrs.get("start") or end - timedelta(days=DEFAULT_DAYS - 1)
        if start > end:
            raise serializers.ValidationError({"from": ["Must be on or before 'to'."]})
        if end > today:
            raise serializers.ValidationError({"to": ["Cannot be in the future."]})
        if (end - start).days + 1 > MAX_DAYS:
            raise serializers.ValidationError({"from": [f"Choose at most {MAX_DAYS} days."]})
        return {"period": services.DateRange(start=start, end=end)}


def _period(request: Request) -> services.DateRange:
    params = request.query_params
    data = {k: v for k, v in {"start": params.get("from"), "end": params.get("to")}.items() if v}
    serializer = PeriodSerializer(data=data)
    serializer.is_valid(raise_exception=True)
    period: services.DateRange = serializer.validated_data["period"]
    return period


class AnalyticsSummaryView(APIView):
    """Delivery performance for the caller's organization. Any member may read it."""

    def get(self, request: Request) -> Response:
        period = _period(request)
        return Response(services.summary(organization_id_of(request.user), period))


class CSVRenderer(BaseRenderer):
    """Lets clients ask for text/csv. Error payloads still go out as JSON text."""

    media_type = "text/csv"
    format = "csv"
    charset = "utf-8"

    def render(
        self, data: Any, accepted_media_type: Any = None, renderer_context: Any = None
    ) -> bytes:
        return JSONRenderer().render(data)


class ExportRateThrottle(UserRateThrottle):
    scope = "exports"


class ShipmentExportView(APIView):
    """Download the period's shipments as CSV, streamed row by row."""

    renderer_classes = [JSONRenderer, CSVRenderer]
    throttle_classes = [ExportRateThrottle]

    def get(self, request: Request) -> StreamingHttpResponse:
        period = _period(request)
        shipments = export.shipments_for_export(organization_id_of(request.user), period)
        response = StreamingHttpResponse(export.csv_rows(shipments), content_type="text/csv")
        filename = f"routewise-shipments-{period.start}-to-{period.end}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        return response
