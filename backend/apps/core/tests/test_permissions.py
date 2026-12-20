import pytest
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.core.permissions import IsAdmin, IsDispatcherOrAdmin, ReadOnlyOrDispatcher

pytestmark = pytest.mark.django_db

factory = APIRequestFactory()


def _allowed(permission_class, user, method="get") -> bool:
    class Probe(APIView):
        permission_classes = [permission_class]

        def get(self, request):
            return Response()

        post = get

    request = getattr(factory, method)("/")
    if user is not None:
        force_authenticate(request, user=user)
    return Probe.as_view()(request).status_code == 200


@pytest.mark.parametrize(
    ("permission", "role", "method", "expected"),
    [
        (IsAdmin, Role.ADMIN, "get", True),
        (IsAdmin, Role.DISPATCHER, "get", False),
        (IsDispatcherOrAdmin, Role.DISPATCHER, "post", True),
        (IsDispatcherOrAdmin, Role.VIEWER, "get", False),
        (ReadOnlyOrDispatcher, Role.VIEWER, "get", True),
        (ReadOnlyOrDispatcher, Role.VIEWER, "post", False),
        (ReadOnlyOrDispatcher, Role.DISPATCHER, "post", True),
    ],
)
def test_role_matrix(permission, role, method, expected, org_a, make_user):
    assert _allowed(permission, make_user(org_a, role=role), method) is expected


@pytest.mark.parametrize("permission", [IsAdmin, IsDispatcherOrAdmin, ReadOnlyOrDispatcher])
def test_anonymous_is_always_rejected(permission):
    assert _allowed(permission, None) is False


def test_inactive_admin_is_rejected(org_a, make_user):
    assert _allowed(IsAdmin, make_user(org_a, role=Role.ADMIN, is_active=False)) is False
