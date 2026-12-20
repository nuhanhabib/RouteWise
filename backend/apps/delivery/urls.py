from rest_framework.routers import DefaultRouter

from .views import RiderViewSet, ShipmentViewSet, ZoneViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("zones", ZoneViewSet, basename="zone")
router.register("riders", RiderViewSet, basename="rider")
router.register("shipments", ShipmentViewSet, basename="shipment")

urlpatterns = router.urls
