from django.db import IntegrityError
from django.http import Http404
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied as DRFPermissionDenied
from rest_framework.views import exception_handler

from .responses import api_response


def payment_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None:
        message = 'Request failed.'
        data = response.data
        if isinstance(response.data, dict) and 'detail' in response.data:
            message = str(response.data['detail'])
        elif isinstance(response.data, list):
            message = 'Validation error.'
        elif isinstance(response.data, dict):
            message = 'Validation error.'
        return api_response(status_bool=False, status_code=response.status_code, message=message, data=data)

    if isinstance(exc, IntegrityError):
        return api_response(
            status_bool=False,
            status_code=status.HTTP_409_CONFLICT,
            message='A record with these values already exists.',
            data={'detail': str(exc)},
        )

    if isinstance(exc, (Http404,)):
        return api_response(status_bool=False, status_code=status.HTTP_404_NOT_FOUND, message='Not found.', data={})

    if isinstance(exc, (DjangoPermissionDenied, DRFPermissionDenied)):
        return api_response(status_bool=False, status_code=status.HTTP_403_FORBIDDEN, message='Permission denied.', data={})

    if isinstance(exc, APIException):
        return api_response(status_bool=False, status_code=exc.status_code, message=str(exc.detail), data={'detail': exc.detail})

    return None
