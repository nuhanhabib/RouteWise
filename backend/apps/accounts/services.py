"""Business rules for managing organization members.

Views call these functions instead of saving models directly, so every rule (for
example, an organization must always keep one active admin) and every audit entry
lives in one place.
"""

from django.db import transaction
from django.http import HttpRequest
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit.models import AuditAction
from apps.audit.services import record_event

from .models import Organization, Role, User


class LastAdminError(ValidationError):
    default_detail = "An organization must keep at least one active admin."


def create_member(
    *,
    organization: Organization,
    email: str,
    full_name: str,
    role: Role,
    password: str,
    actor: User,
    request: HttpRequest | None = None,
) -> User:
    with transaction.atomic():
        user = User.objects.create_user(
            email=email,
            password=password,
            full_name=full_name,
            role=role,
            organization=organization,
        )
        record_event(
            organization=organization,
            actor=actor,
            action=AuditAction.USER_CREATED,
            target=user,
            changes={"role": role},
            request=request,
        )
    return user


def update_member(
    *,
    user: User,
    actor: User,
    full_name: str | None = None,
    role: Role | None = None,
    is_active: bool | None = None,
    request: HttpRequest | None = None,
) -> User:
    """Apply profile, role and activation changes atomically, one audit entry per kind."""
    with transaction.atomic():
        # Lock the row so two admins editing the same member cannot interleave.
        user = User.objects.select_for_update().get(pk=user.pk)

        if full_name is not None and full_name != user.full_name:
            previous = user.full_name
            user.full_name = full_name
            user.save(update_fields=["full_name"])
            record_event(
                organization=_organization(user),
                actor=actor,
                action=AuditAction.USER_UPDATED,
                target=user,
                changes={"full_name": {"from": previous, "to": full_name}},
                request=request,
            )

        if role is not None and role != user.role:
            _change_role(user, role, actor, request)

        if is_active is not None and is_active != user.is_active:
            _set_active(user, is_active, actor, request)

    return user


def _change_role(user: User, role: Role, actor: User, request: HttpRequest | None) -> None:
    if user.role == Role.ADMIN:
        _ensure_another_active_admin(user)
    previous = user.role
    user.role = role
    user.save(update_fields=["role"])
    record_event(
        organization=_organization(user),
        actor=actor,
        action=AuditAction.USER_ROLE_CHANGED,
        target=user,
        changes={"role": {"from": previous, "to": role}},
        request=request,
    )


def _set_active(user: User, is_active: bool, actor: User, request: HttpRequest | None) -> None:
    if not is_active:
        if user.pk == actor.pk:
            raise ValidationError({"is_active": ["You cannot deactivate your own account."]})
        if user.role == Role.ADMIN:
            _ensure_another_active_admin(user)
    user.is_active = is_active
    user.save(update_fields=["is_active"])
    if not is_active:
        revoke_refresh_tokens(user)
    record_event(
        organization=_organization(user),
        actor=actor,
        action=AuditAction.USER_REACTIVATED if is_active else AuditAction.USER_DEACTIVATED,
        target=user,
        request=request,
    )


def _ensure_another_active_admin(user: User) -> None:
    # Locking the other admins' rows serialises concurrent demotions, so two admins
    # cannot demote each other at the same moment and leave the organization with none.
    other_admins = (
        User.objects.select_for_update()
        .filter(organization=_organization(user), role=Role.ADMIN, is_active=True)
        .exclude(pk=user.pk)
    )
    if not list(other_admins.values_list("pk", flat=True)):
        raise LastAdminError()


def revoke_refresh_tokens(user: User) -> None:
    """Blacklist every outstanding refresh token so the user is signed out everywhere."""
    for token in OutstandingToken.objects.filter(user=user).exclude(blacklistedtoken__isnull=False):
        BlacklistedToken.objects.get_or_create(token=token)


def _organization(user: User) -> Organization:
    if user.organization is None:
        raise ValueError("Organization members must have an organization.")
    return user.organization
