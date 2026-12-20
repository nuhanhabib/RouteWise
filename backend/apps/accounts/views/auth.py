"""Sign-in, token refresh and sign-out.

The access token is returned in the response body and kept only in the browser's
memory. The refresh token is set in an httpOnly cookie that scripts cannot read, so an
XSS bug cannot steal a long-lived credential. Because these endpoints act on a cookie,
they require a CSRF token, which the SPA fetches from the csrf endpoint first.
"""

import logging
from contextlib import suppress

from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.db import transaction
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.audit.models import AuditAction
from apps.audit.services import record_event
from apps.core.csrf import enforce_csrf
from apps.core.permissions import IsOrganizationMember, current_member
from apps.core.throttling import LoginEmailThrottle, LoginIPThrottle, TokenRefreshThrottle

from ..cookies import clear_refresh_cookie, read_refresh_cookie, set_refresh_cookie
from ..models import User
from ..serializers import LoginSerializer, UserSerializer

logger = logging.getLogger(__name__)

INVALID_CREDENTIALS = "Invalid email or password."


class CsrfTokenView(APIView):
    """Issue a CSRF token (and its cookie) for the cookie-based auth endpoints."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request: Request) -> Response:
        return Response({"csrfToken": get_token(request._request)})


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginEmailThrottle]

    def post(self, request: Request) -> Response:
        enforce_csrf(request._request)
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = authenticate(
            request._request, username=email, password=serializer.validated_data["password"]
        )
        # Inactive users are already rejected by authenticate(). Accounts without an
        # organization (admin-site superusers) get the same generic message so the
        # response never reveals which accounts exist.
        if not isinstance(user, User) or user.organization_id is None:
            logger.info("Failed sign-in attempt")
            return Response({"detail": INVALID_CREDENTIALS}, status=status.HTTP_401_UNAUTHORIZED)

        refresh = RefreshToken.for_user(user)
        with transaction.atomic():
            update_last_login(User, user)
            record_event(
                organization=user.organization,  # type: ignore[arg-type]
                actor=user,
                action=AuditAction.LOGIN,
                target=user,
                request=request._request,
            )

        response = Response(
            {"access": str(refresh.access_token), "user": UserSerializer(user).data},
            status=status.HTTP_200_OK,
        )
        set_refresh_cookie(response, str(refresh))
        return response


class TokenRefreshView(APIView):
    """Exchange the refresh cookie for a new access token and a rotated refresh cookie."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [TokenRefreshThrottle]

    def post(self, request: Request) -> Response:
        enforce_csrf(request._request)
        token = read_refresh_cookie(request._request)
        if not token:
            return Response({"detail": "Not signed in."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={"refresh": token})
        try:
            serializer.is_valid(raise_exception=True)
        except (AuthenticationFailed, TokenError, ValidationError):
            # Expired, blacklisted, malformed, or the user was deactivated.
            response = Response(
                {"detail": "Session expired. Please sign in again."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            clear_refresh_cookie(response)
            return response

        access = serializer.validated_data["access"]
        user = (
            User.objects.select_related("organization")
            .filter(pk=AccessToken(access)["user_id"], is_active=True)
            .first()
        )
        if user is None or user.organization_id is None:
            response = Response({"detail": "Not signed in."}, status=status.HTTP_401_UNAUTHORIZED)
            clear_refresh_cookie(response)
            return response

        response = Response({"access": access, "user": UserSerializer(user).data})
        set_refresh_cookie(response, serializer.validated_data["refresh"])
        return response


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [TokenRefreshThrottle]

    def post(self, request: Request) -> Response:
        enforce_csrf(request._request)
        token = read_refresh_cookie(request._request)
        if token:
            # An already-invalid token needs no blacklisting; clearing the cookie is enough.
            with suppress(TokenError):
                RefreshToken(token).blacklist()  # type: ignore[arg-type]
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class MeView(APIView):
    permission_classes = [IsOrganizationMember]

    def get(self, request: Request) -> Response:
        return Response(UserSerializer(current_member(request)).data)
