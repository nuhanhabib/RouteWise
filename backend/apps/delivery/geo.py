"""Distance estimates between Dhaka zones.

Zone centroids are approximate. Straight-line distance understates real travel on
Dhaka's road network, so it is scaled by a road factor. Dispatchers can override the
estimate with a measured distance when creating a shipment.
"""

import math
from decimal import ROUND_HALF_UP, Decimal

EARTH_RADIUS_KM = 6371.0
# Typical ratio of road distance to straight-line distance in a dense city grid.
ROAD_FACTOR = 1.35
# A delivery inside one zone still covers some ground.
MIN_DISTANCE_KM = Decimal("1.5")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def estimate_road_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> Decimal:
    straight = haversine_km(lat1, lon1, lat2, lon2)
    estimate = Decimal(str(straight * ROAD_FACTOR)).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return max(estimate, MIN_DISTANCE_KM)
