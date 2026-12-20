from django.contrib import admin

from .models import AssignmentDecision


@admin.register(AssignmentDecision)
class AssignmentDecisionAdmin(admin.ModelAdmin[AssignmentDecision]):
    list_display = ["created_at", "organization", "shipment", "chosen_rider", "is_override"]
    list_filter = ["organization", "is_override", "override_reason"]
    raw_id_fields = ["shipment", "chosen_rider", "recommended_rider", "decided_by"]
    list_select_related = ["organization", "shipment", "chosen_rider"]
