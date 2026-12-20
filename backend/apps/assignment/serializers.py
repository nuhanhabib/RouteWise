from typing import Any

from rest_framework import serializers

from apps.delivery.models import Rider

from .models import OverrideReason
from .ranking import Ranking


class AssignSerializer(serializers.Serializer[None]):
    rider = serializers.PrimaryKeyRelatedField(queryset=Rider.objects.none())
    override_reason = serializers.ChoiceField(
        choices=OverrideReason.choices, required=False, allow_blank=True
    )
    override_note = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def __init__(self, *args: Any, organization_id: int, **kwargs: Any):
        super().__init__(*args, **kwargs)
        # Only this organization's riders are valid; any other ID reads as "does not
        # exist", so the response reveals nothing about other tenants.
        self.fields["rider"].queryset = Rider.objects.filter(  # type: ignore[attr-defined]
            organization_id=organization_id
        )

    def validate_override_note(self, value: str) -> str:
        return value.strip()


def serialize_ranking(ranking: Ranking) -> dict[str, Any]:
    return {
        "unavailable": ranking.unavailable,
        "riders": [
            {
                "rank": rider.rank,
                "recommended": rider.rank == 1,
                "rider": {"id": rider.rider_id, "full_name": rider.full_name},
                "home_zone": rider.home_zone,
                "score": rider.score,
                "projected_risk": {
                    "score": rider.projected_risk.score,
                    "level": str(rider.projected_risk.level),
                },
                "components": [
                    {
                        "key": c.key,
                        "label": c.label,
                        "weight": c.weight,
                        "points": c.points,
                        "explanation": c.explanation,
                    }
                    for c in rider.components
                ],
            }
            for rider in ranking.riders
        ],
    }


OVERRIDE_REASONS = [{"value": value, "label": label} for value, label in OverrideReason.choices]
