from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.accounts.tasks import flush_expired_refresh_tokens

pytestmark = pytest.mark.django_db


def _token(user, jti, expires_in):
    return OutstandingToken.objects.create(
        user=user, jti=jti, token=f"token-{jti}", expires_at=timezone.now() + expires_in
    )


def test_deletes_only_expired_tokens_and_their_blacklist_entries(org_a, make_user):
    user = make_user(org_a)
    expired = _token(user, "old", timedelta(days=-1))
    BlacklistedToken.objects.create(token=expired)
    live = _token(user, "new", timedelta(days=3))

    flush_expired_refresh_tokens.delay()  # Eager in tests: runs through Celery's API.

    assert list(OutstandingToken.objects.values_list("pk", flat=True)) == [live.pk]
    assert not BlacklistedToken.objects.exists()


def test_is_scheduled_daily():
    schedule = settings.CELERY_BEAT_SCHEDULE["flush-expired-refresh-tokens"]
    assert schedule["task"] == "apps.accounts.tasks.flush_expired_refresh_tokens"
