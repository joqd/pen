import secrets

from django.conf import settings
from rest_framework.permissions import BasePermission


class HasBotToken(BasePermission):
    """Allows access only when the X-Bot-Token header matches settings.BOT_API_TOKEN."""

    message = 'Invalid or missing bot token.'

    def has_permission(self, request, view):
        expected = getattr(settings, 'BOT_API_TOKEN', '')
        provided = request.headers.get('X-Bot-Token', '')
        if not expected or not provided:
            return False
        return secrets.compare_digest(provided, expected)
