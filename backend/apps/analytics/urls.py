from django.urls import path

from .views import AnalyticsSummaryView, ShipmentExportView

urlpatterns = [
    path("analytics/summary/", AnalyticsSummaryView.as_view(), name="analytics-summary"),
    path("analytics/export/", ShipmentExportView.as_view(), name="analytics-export"),
]
