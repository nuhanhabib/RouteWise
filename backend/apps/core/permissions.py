"""Role-based permissions, enforced on the server for every request.

The UI hides actions a role cannot take, but that is only a convenience. These classes
are what actually decide whether a request is allowed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

    from apps.accounts.models import User


def _member(request: Request) -> User | None:
    """Return the authenticated user if they belong to an organization."""
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return None
    if getattr(user, "organization_id", None) is None:
        return None
    return user


def current_member(request: Request) -> User:
    """The signed-in organization member, for views already guarded by these permissions."""
    user = _member(request)
    if user is None:
        raise NotAuthenticated()
    return user


class IsOrganizationMember(BasePermission):
    """Authenticated, active, and attached to an organization. The default for all views."""

    message = "You must belong to an organization to use this resource."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return _member(request) is not None


class IsAdmin(IsOrganizationMember):
    message = "Only organization admins can perform this action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = _member(request)
        return user is not None and user.role == Role.ADMIN


class IsDispatcherOrAdmin(IsOrganizationMember):
    message = "Only dispatchers and admins can perform this action."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = _member(request)
        return user is not None and user.role in (Role.ADMIN, Role.DISPATCHER)


class ReadOnlyOrDispatcher(IsOrganizationMember):
    """Any member may read; only dispatchers and admins may write."""

    message = "Viewers have read-only access."

    def has_permission(self, request: Request, view: APIView) -> bool:
        user = _member(request)
        if user is None:
            return False
        if request.method in SAFE_METHODS:
            return True
        return user.role in (Role.ADMIN, Role.DISPATCHER)
