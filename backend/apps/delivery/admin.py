from django.contrib import admin

from .models import DeliveryAttempt, Rider, Shipment, Zone


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin[Zone]):
    list_display = ["name", "latitude", "longitude"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Rider)
class RiderAdmin(admin.ModelAdmin[Rider]):
    list_display = ["full_name", "organization", "phone", "vehicle_type", "is_active"]
    list_filter = ["organization", "vehicle_type", "is_active"]
    list_select_related = ["organization"]
    search_fields = ["full_name", "phone"]


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin[Shipment]):
    list_display = ["tracking_code", "organization", "status", "dropoff_zone", "promised_by"]
    list_filter = ["organization", "status"]
    list_select_related = ["organization", "dropoff_zone"]
    search_fields = ["tracking_code", "recipient_name"]
    raw_id_fields = ["rider", "created_by"]


@admin.register(DeliveryAttempt)
class DeliveryAttemptAdmin(admin.ModelAdmin[DeliveryAttempt]):
    list_display = ["shipment", "rider", "outcome", "failure_reason", "attempted_at"]
    list_filter = ["outcome", "failure_reason"]
    raw_id_fields = ["shipment", "rider", "recorded_by"]
