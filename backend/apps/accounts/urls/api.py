from django.urls import URLPattern, URLResolver, path
from rest_framework.routers import DefaultRouter

from ..views.members import CurrentOrganizationView, MemberViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("users", MemberViewSet, basename="user")

urlpatterns: list[URLPattern | URLResolver] = [
    path("organization/", CurrentOrganizationView.as_view(), name="organization-current"),
    *router.urls,
]
