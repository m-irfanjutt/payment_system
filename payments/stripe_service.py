from django.conf import settings
from rest_framework import status
import stripe


class StripeServiceError(Exception):
    def __init__(self, message, status_code=status.HTTP_400_BAD_REQUEST, data=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.data = data or {}


def configure_stripe():
    if not settings.STRIPE_SECRET_KEY:
        raise StripeServiceError('STRIPE_SECRET_KEY is not configured.', status.HTTP_500_INTERNAL_SERVER_ERROR)
    stripe.api_key = settings.STRIPE_SECRET_KEY
    if settings.STRIPE_API_VERSION:
        stripe.api_version = settings.STRIPE_API_VERSION


def stripe_object_to_dict(obj):
    if obj is None:
        return {}
    if hasattr(obj, 'to_dict_recursive'):
        return obj.to_dict_recursive()
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    return dict(obj)


def stripe_call(func, *args, **kwargs):
    configure_stripe()
    try:
        return func(*args, **kwargs)
    except stripe.error.InvalidRequestError as exc:
        raise StripeServiceError(str(exc), status.HTTP_400_BAD_REQUEST, getattr(exc, 'json_body', None)) from exc
    except stripe.error.AuthenticationError as exc:
        raise StripeServiceError('Stripe authentication failed. Check STRIPE_SECRET_KEY.', status.HTTP_401_UNAUTHORIZED) from exc
    except stripe.error.PermissionError as exc:
        raise StripeServiceError(str(exc), status.HTTP_403_FORBIDDEN, getattr(exc, 'json_body', None)) from exc
    except stripe.error.RateLimitError as exc:
        raise StripeServiceError('Stripe rate limit exceeded. Try again shortly.', status.HTTP_429_TOO_MANY_REQUESTS) from exc
    except stripe.error.APIConnectionError as exc:
        raise StripeServiceError('Could not connect to Stripe. Try again shortly.', status.HTTP_503_SERVICE_UNAVAILABLE) from exc
    except stripe.error.StripeError as exc:
        raise StripeServiceError(str(exc), status.HTTP_502_BAD_GATEWAY, getattr(exc, 'json_body', None)) from exc


def get_or_create_customer(project_user):
    if project_user.stripe_customer_id:
        return stripe_call(stripe.Customer.retrieve, project_user.stripe_customer_id)

    customer = stripe_call(
        stripe.Customer.create,
        email=project_user.email or None,
        name=project_user.name or None,
        metadata={
            'project_id': str(project_user.project_id),
            'project_slug': project_user.project.slug,
            'project_user_id': str(project_user.id),
            'external_user_id': project_user.external_user_id,
        },
    )
    project_user.stripe_customer_id = customer.id
    project_user.save(update_fields=['stripe_customer_id', 'updated_at'])
    return customer


def extract_payment_method_fields(payment_method):
    raw = stripe_object_to_dict(payment_method)
    card = raw.get('card') or {}
    us_bank = raw.get('us_bank_account') or {}
    return {
        'stripe_payment_method_id': raw.get('id', ''),
        'type': raw.get('type', ''),
        'billing_details': raw.get('billing_details') or {},
        'card_brand': card.get('brand') or '',
        'card_last4': card.get('last4') or '',
        'card_exp_month': card.get('exp_month'),
        'card_exp_year': card.get('exp_year'),
        'bank_name': us_bank.get('bank_name') or '',
        'bank_last4': us_bank.get('last4') or '',
        'raw': raw,
    }
