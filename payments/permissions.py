from django.conf import settings
from rest_framework.permissions import BasePermission


class PaymentAPIKeyPermission(BasePermission):
    """Require an API key only when PAYMENT_API_KEYS is configured.

    This keeps local tests/dev lightweight while allowing production deployments to
    lock the service behind a shared internal key or gateway-issued key.
    """

    def has_permission(self, request, view):
        configured_keys = getattr(settings, 'PAYMENT_API_KEYS', [])
        if not configured_keys:
            return True

        provided_key = request.headers.get('X-Payment-Api-Key')
        auth_header = request.headers.get('Authorization', '')
        if auth_header.lower().startswith('bearer '):
            provided_key = auth_header.split(' ', 1)[1].strip()

        return provided_key in configured_keys
