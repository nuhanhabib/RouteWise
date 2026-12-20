import logging

from celery import shared_task
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

logger = logging.getLogger(__name__)


@shared_task
def flush_expired_refresh_tokens() -> int:
    """Delete refresh tokens that have expired, along with their blacklist entries.

    Every sign-in and every refresh records a token. Expired tokens can never be used
    again, so keeping them only grows the table. Runs daily from Celery beat.
    """
    deleted, _ = OutstandingToken.objects.filter(expires_at__lte=timezone.now()).delete()
    logger.info("Flushed %d expired refresh token rows", deleted)
    return deleted
